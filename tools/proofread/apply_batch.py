#!/usr/bin/env python3
"""Safely validate and atomically apply a proofreading diff patch for one batch.

Design goals:
  1. Never corrupt a .po file: all validations run in-memory before any file write.
  2. Never lose progress on quota exhaustion: each batch is self-contained,
     saved under tools/proofread/state/patches/<stage>/<batch>.jsonl and atomically
     recorded in progress.json (no per-batch git commit spam; use milestone
     checkpoints via `status.py checkpoint` after each 5h quota session).
  3. 100% aligned with tools/qa/run_all.py and tools/localizer/validators.py.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'localizer'))
import po_store  # noqa: E402
import validators  # noqa: E402

STATE_DIR = ROOT / 'tools' / 'proofread' / 'state'
BUILD_DIR = ROOT / 'build' / 'proofread'

BLOCKING_CODES = {
    'empty',
    'multiline_description',
    'width_error',
    'face_width_warn',
    'line_start_punct',
    'line_end_open',
    'unclosed_code',
    'split_code',
    'exfont_split',
    'curly_quote',
    'dup_punct',
    'missing_actor_code',
    'actor_code_literal',
    'actor_code_misplaced',
}


def atomic_write_text(path, text, encoding='utf-8'):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with open(tmp, 'w', encoding=encoding, newline='\n') as f:
        f.write(text)
    os.replace(tmp, path)


def atomic_write_json(path, data):
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def load_jsonl(path):
    items = []
    with open(path, 'r', encoding='utf-8') as f:
        for lineno, raw in enumerate(f, 1):
            line = raw.strip()
            if not line or line.startswith('#'):
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f'{path}:{lineno}: invalid JSON: {exc}') from exc
            items.append(obj)
    return items


def validate_candidate(item, new_msgstr):
    """Validate new_msgstr against every reference of item using repo QA rules."""
    errors = []
    warnings = []
    mid = item['msgid']

    if not isinstance(new_msgstr, str) or not new_msgstr.strip():
        return ['empty: 译文为空'], []

    # Check page overflow rule (AGENT.md 7.18): source <= 4 lines must not become > 4 lines
    src_lines = mid.count('\n') + 1
    dst_lines = new_msgstr.count('\n') + 1
    if src_lines <= 4 and dst_lines > 4:
        errors.append(f'page_overflow: 原文 {src_lines} 行，译文扩展为 {dst_lines} 行（禁止超过 4 行触发意外分页）')

    # Check bare \n / \N not followed by [
    if re.search(r'\\[nN](?!\[)', new_msgstr):
        errors.append('bare_name_code: 存在裸 \\n/\\N（后面未接 [...]）')

    # Validate against each ref context (face limit 36 vs 50, single-line desc, etc.)
    checked_profiles = set()
    for ref in item['refs']:
        profile = (ref['ctx'], bool(ref['has_face']))
        if profile in checked_profiles:
            continue
        checked_profiles.add(profile)
        res = validators.validate(mid, new_msgstr, ctx=ref['ctx'], has_face=bool(ref['has_face']))
        for iss in res['issues']:
            code = iss['code']
            msg = f"{code}: {iss['message']}"
            if code in BLOCKING_CODES or iss['severity'] == 'error':
                errors.append(msg)
            elif iss['severity'] == 'warning':
                warnings.append(msg)

    # Deduplicate messages while preserving order
    errors = list(dict.fromkeys(errors))
    warnings = list(dict.fromkeys(warnings))
    return errors, warnings


def apply_po_updates(file_updates, dry_run=False):
    """Apply {file_name: {seq: (expected_msgid, new_msgstr)}} atomically per file."""
    prepared = []
    for file_name, seq_map in sorted(file_updates.items()):
        path = Path(po_store.safe_file_path(file_name))
        encoding = po_store.detect_po_encoding(path)
        old_text = path.read_text(encoding='utf-8-sig', errors='replace')
        entries, parts = po_store.parse_entries(old_text)
        by_seq = {e['seq']: e for e in entries}
        changed_count = 0

        for seq, (expected_mid, new_msgstr) in seq_map.items():
            target = by_seq.get(seq)
            if target is None:
                raise RuntimeError(f'{file_name}#{seq}: entry not found in PO')
            if target['msgid'] != expected_mid:
                raise RuntimeError(f'{file_name}#{seq}: msgid mismatch (PO changed since batch prep)')
            if target['msgstr'] == new_msgstr:
                continue
            chunk = parts[target['part_index']]
            m = re.search(r'(?m)^msgstr ("(?:.*)(?:\n"(?:.*))*")', chunk)
            if not m:
                raise RuntimeError(f'{file_name}#{seq}: msgstr block not found')
            chunk = chunk[:m.start()] + po_store.format_msgstr(new_msgstr.split('\n')) + chunk[m.end():]
            parts[target['part_index']] = chunk
            changed_count += 1

        if changed_count > 0:
            prepared.append((path, ''.join(parts), changed_count, encoding))

    if not dry_run:
        for path, new_text, _, encoding in prepared:
            atomic_write_text(path, new_text, encoding=encoding)

    return [(p.name, cnt) for p, _, cnt, _ in prepared]


def main():
    ap = argparse.ArgumentParser(description='Validate and apply one batch diff patch.')
    ap.add_argument('--stage', choices=['stage1', 'stage2'], default='stage1')
    ap.add_argument('--batch', required=True, help='Batch ID, e.g. S1-0001')
    ap.add_argument('--patch', required=True, help='Path to patch JSONL (can be empty file for 0-change pass)')
    ap.add_argument('--model', default='', help='Model name used for this batch (for progress log)')
    ap.add_argument('--dry-run', action='store_true', help='Validate only without modifying PO or progress.json')
    ap.add_argument('--skip-invalid', action='store_true', help='Apply valid entries and dump invalid ones to rejected JSONL')
    ap.add_argument('--no-rebuild-index', action='store_true', help='Skip rebuilding localizer SQLite index (rebuild later)')
    args = ap.parse_args()

    batch_file = BUILD_DIR / 'batches' / args.stage / f'{args.batch}.jsonl'
    if not batch_file.is_file():
        print(f'ERROR: batch file not found: {batch_file}', file=sys.stderr)
        return 2

    patch_path = Path(args.patch)
    if not patch_path.is_file():
        print(f'ERROR: patch file not found: {patch_path}', file=sys.stderr)
        return 2

    batch_items = {it['id']: it for it in load_jsonl(batch_file)}
    patch_rows = load_jsonl(patch_path)

    valid_patches = {}
    rejected = []
    all_warnings = []

    for row in patch_rows:
        uid = row.get('id')
        new_msgstr = row.get('msgstr')
        if uid not in batch_items:
            rejected.append({'id': uid, 'errors': [f'unknown_id: {uid} 不在批次 {args.batch} 中'], 'row': row})
            continue
        item = batch_items[uid]
        if new_msgstr == item['msgstr']:
            continue
        errs, warns = validate_candidate(item, new_msgstr)
        if errs:
            rejected.append({
                'id': uid,
                'msgid': item['msgid'],
                'old_msgstr': item['msgstr'],
                'new_msgstr': new_msgstr,
                'errors': errs,
            })
        else:
            valid_patches[uid] = (item, new_msgstr, row.get('note', ''))
            if warns:
                all_warnings.append((uid, warns))

    if rejected:
        print(f'VALIDATION ERRORS in {args.batch}: {len(rejected)} item(s) failed:', file=sys.stderr)
        for r in rejected[:15]:
            print(f"  - {r['id']}: {'; '.join(r['errors'])}", file=sys.stderr)
        if not args.skip_invalid:
            print('ABORTED: zero files modified. Fix rejected entries or pass --skip-invalid.', file=sys.stderr)
            return 1
        rej_out = STATE_DIR / 'patches' / args.stage / f'{args.batch}.rejected.jsonl'
        if not args.dry_run:
            with open(rej_out, 'w', encoding='utf-8', newline='\n') as f:
                for r in rejected:
                    f.write(json.dumps(r, ensure_ascii=False) + '\n')
            print(f'Saved {len(rejected)} rejected entries to {rej_out}', file=sys.stderr)

    # Build per-file update map
    file_updates = {}
    touches_ldb_images = False
    for uid, (item, new_msgstr, _note) in valid_patches.items():
        for ref in item['refs']:
            fn = ref['file']
            if fn == 'RPG_RT.ldb.po' and ref['ctx'] in (
                'items.name', 'items.description', 'skills.name', 'skills.description'
            ):
                touches_ldb_images = True
            file_updates.setdefault(fn, {})[ref['seq']] = (item['msgid'], new_msgstr)

    changed_files = apply_po_updates(file_updates, dry_run=args.dry_run)
    total_refs_changed = sum(cnt for _, cnt in changed_files)

    print(f"[{'DRY-RUN' if args.dry_run else 'APPLIED'}] {args.stage}/{args.batch}: "
          f"{len(valid_patches)} unique item(s) -> {total_refs_changed} PO ref(s) across {len(changed_files)} file(s)"
          + (f", {len(rejected)} rejected" if rejected else ""))
    if all_warnings:
        print(f"  Warnings ({len(all_warnings)} items, non-blocking):")
        for uid, ws in all_warnings[:10]:
            print(f"    - {uid}: {'; '.join(ws)}")
    if touches_ldb_images:
        print("  NOTE: RPG_RT.ldb.po item/skill text changed; remember to check/rebuild menu images before release.")

    if args.dry_run:
        return 0

    # Persist normalized patch file into state/patches/<stage>/<batch>.jsonl
    saved_patch = STATE_DIR / 'patches' / args.stage / f'{args.batch}.jsonl'
    patch_lines = [
        json.dumps({'id': uid, 'msgstr': new_tr, **({'note': note} if note else {})}, ensure_ascii=False)
        for uid, (_, new_tr, note) in sorted(valid_patches.items())
    ]
    atomic_write_text(saved_patch, ('\n'.join(patch_lines) + '\n') if patch_lines else '')
    patch_sha = hashlib.sha256(saved_patch.read_bytes()).hexdigest()

    # Atomically update progress.json
    progress_path = STATE_DIR / 'progress.json'
    progress = json.loads(progress_path.read_text(encoding='utf-8'))
    progress.setdefault(args.stage, {})[args.batch] = {
        'status': 'applied_with_rejects' if rejected else 'applied',
        'model': args.model,
        'unique_changed': len(valid_patches),
        'refs_changed': total_refs_changed,
        'files_changed': len(changed_files),
        'rejected_count': len(rejected),
        'patch_sha256': patch_sha,
        'updated_at': time.strftime('%Y-%m-%dT%H:%M:%S'),
    }
    atomic_write_json(progress_path, progress)

    if not args.no_rebuild_index and total_refs_changed > 0:
        po_store.rebuild_index()

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
