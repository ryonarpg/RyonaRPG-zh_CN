#!/usr/bin/env python3
"""Prepare deduplicated, story-ordered batches for Plan A proofreading.

Outputs:
  - build/proofread/batches/stage1/S1-XXXX.jsonl   (git-ignored, reproducible inputs)
  - build/proofread/skipped.jsonl                  (git-ignored, auto-skipped entries)
  - tools/proofread/state/manifest.json            (git-tracked, batch index & checksums)
  - tools/proofread/state/progress.json            (git-tracked, created if missing)
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'localizer'))
import po_store  # noqa: E402
import validators  # noqa: E402

STATE_DIR = ROOT / 'tools' / 'proofread' / 'state'
BUILD_DIR = ROOT / 'build' / 'proofread'
BATCHES_DIR = BUILD_DIR / 'batches' / 'stage1'

# Garbled/cursed book pages documented in docs/PRESERVED_JAPANESE.md
GARBLED_FILES = {
    'Map0094.po', 'Map0963.po', 'Map0972.po', 'Map0974.po', 'Map0976.po',
    'Map0977.po', 'Map0978.po', 'Map0981.po', 'Map0991.po', 'Map0994.po',
    'Map0997.po', 'Map0998.po', 'Map1010.po', 'Map1016.po', 'Map1017.po',
    'Map1021.po', 'Map1024.po',
}
PASSWORD_FILES = {'Map0459.po'}

CTRL_RE = validators.TOKEN
PUNCT_NUM_RE = re.compile(r'^[\s\u3000\dA-Za-z０-９Ａ-Ｚａ-ｚ.,!?;:()\[\]{}<>「」『』【】（）・…ー～〜\-+*/=_%$#@&^|~`"\'、。！？；：]+$')
# Pure short sighs / moans / onomatopoeia (kana only, <= 6 chars)
SHORT_MOAN_RE = re.compile(r'^[あいうえおぁぃぅぇぉはひふへほふっんゎわをゃゅょ゛゜ー～〜、。！？…\u3000\s]+$')


def strip_ctrl(s):
    return CTRL_RE.sub('', s)


def should_skip(file_name, ctx, msgid, msgstr):
    """Return skip reason string or None if entry should be proofread."""
    clean_jp = strip_ctrl(msgid).strip()
    if not clean_jp:
        return 'control_only'
    if PUNCT_NUM_RE.fullmatch(clean_jp):
        return 'punct_or_ascii_only'
    # Preserved garbled text (when translation equals source and contains half-width kana / rare mojibake)
    if file_name in GARBLED_FILES and msgid == msgstr and len(clean_jp) >= 6:
        return 'preserved_garbled'
    # Map0459 kana password feedback (1-char per line kana)
    if file_name in PASSWORD_FILES and msgid == msgstr and re.fullmatch(r'[\u3041-\u3096\n\s]+', clean_jp):
        return 'preserved_password'
    # Pure short sighs/moans (<= 6 non-space chars)
    compact = re.sub(r'[\s\u3000]+', '', clean_jp)
    if len(compact) <= 6 and SHORT_MOAN_RE.fullmatch(compact):
        return 'short_moan_or_sigh'
    return None


def file_sort_key(path):
    bn = os.path.basename(path)
    # Order: Map0001..Map1444 -> RPG_RT.ldb.common.po -> RPG_RT.ldb.po -> RPG_RT.lmt.po -> others
    if bn.startswith('Map'):
        return (0, bn)
    if bn == 'RPG_RT.ldb.common.po':
        return (1, bn)
    if bn == 'RPG_RT.ldb.po':
        return (2, bn)
    if bn == 'RPG_RT.lmt.po':
        return (3, bn)
    return (4, bn)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description='Generate deduplicated story-ordered proofreading batches.')
    ap.add_argument('--max-items', type=int, default=200, help='Max entries per batch (default: 200)')
    ap.add_argument('--max-chars', type=int, default=14000, help='Max JP+ZH chars per batch (default: 14000)')
    ap.add_argument('--reset-progress', action='store_true', help='Reset progress.json even if it exists')
    args = ap.parse_args()

    po_paths = sorted(po_store.po_files(), key=file_sort_key)

    # Deduplicate by (scope, msgid) where scope separates database ctx from dialogue
    # so database items/skills/terms never collide with map dialogue.
    unique_items = []
    key_to_item = {}
    skipped = []
    total_entries = 0

    for path in po_paths:
        bn = os.path.basename(path)
        text = open(path, encoding='utf-8-sig', errors='replace').read()
        entries, _ = po_store.parse_entries(text)
        for e in entries:
            total_entries += 1
            ctx = e['ctx']
            mid = e['msgid']
            mstr = e['msgstr']
            has_face = bool(validators.entry_face(bn, e['seq']))

            reason = should_skip(bn, ctx, mid, mstr)
            if reason:
                skipped.append({
                    'file': bn,
                    'seq': e['seq'],
                    'ctx': ctx,
                    'reason': reason,
                    'msgid': mid,
                    'msgstr': mstr,
                })
                continue

            # Scope: keep database ctx distinct; dialogue/common events share dialogue scope
            if bn == 'RPG_RT.ldb.po':
                scope = f'ldb:{ctx}'
                group = 'database'
            elif bn == 'RPG_RT.lmt.po':
                scope = 'lmt'
                group = 'map_names'
            elif bn == 'RPG_RT.ldb.common.po':
                scope = 'dialogue'
                group = 'common'
            else:
                scope = 'dialogue'
                group = 'maps'

            dedup_key = (scope, mid)
            ref = {'file': bn, 'seq': e['seq'], 'ctx': ctx, 'has_face': has_face}

            if dedup_key in key_to_item:
                item = key_to_item[dedup_key]
                item['refs'].append(ref)
                if has_face:
                    item['has_face'] = True
                # Track if duplicate occurrences currently have divergent translations
                if mstr != item['msgstr']:
                    item['divergent'] = True
            else:
                uid = f'U{len(unique_items) + 1:05d}'
                item = {
                    'id': uid,
                    'group': group,
                    'scope': scope,
                    'first_file': bn,
                    'ctx': ctx,
                    'has_face': has_face,
                    'max_cells': 36 if has_face else 50,
                    'single_line': ctx in ('items.description', 'skills.description'),
                    'src_lines': mid.count('\n') + 1,
                    'msgid': mid,
                    'msgstr': mstr,
                    'refs': [ref],
                    'divergent': False,
                }
                key_to_item[dedup_key] = item
                unique_items.append(item)

    # Pack into story-ordered batches, never mixing different top-level groups
    BATCHES_DIR.mkdir(parents=True, exist_ok=True)
    for old in BATCHES_DIR.glob('*.jsonl'):
        old.unlink()

    batches_meta = []
    cur = []
    cur_chars = 0
    cur_group = None

    def flush_batch():
        nonlocal cur, cur_chars
        if not cur:
            return
        bid = f'S1-{len(batches_meta) + 1:04d}'
        bpath = BATCHES_DIR / f'{bid}.jsonl'
        with open(bpath, 'w', encoding='utf-8', newline='\n') as f:
            for it in cur:
                f.write(json.dumps(it, ensure_ascii=False) + '\n')
        files_in_batch = sorted({it['first_file'] for it in cur})
        jp_chars = sum(len(strip_ctrl(it['msgid']).strip()) for it in cur)
        zh_chars = sum(len(strip_ctrl(it['msgstr']).strip()) for it in cur)
        batches_meta.append({
            'batch_id': bid,
            'group': cur[0]['group'],
            'item_count': len(cur),
            'ref_count': sum(len(it['refs']) for it in cur),
            'face_items': sum(1 for it in cur if it['has_face']),
            'jp_chars': jp_chars,
            'zh_chars': zh_chars,
            'file_range': [files_in_batch[0], files_in_batch[-1]],
            'file_count': len(files_in_batch),
            'sha256': sha256_file(bpath),
        })
        cur = []
        cur_chars = 0

    for it in unique_items:
        item_chars = len(it['msgid']) + len(it['msgstr'])
        if cur and (
            it['group'] != cur_group
            or len(cur) >= args.max_items
            or (cur_chars + item_chars > args.max_chars and len(cur) >= 30)
        ):
            flush_batch()
        cur_group = it['group']
        cur.append(it)
        cur_chars += item_chars
    flush_batch()

    # Write skipped list
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    with open(BUILD_DIR / 'skipped.jsonl', 'w', encoding='utf-8', newline='\n') as f:
        for s in skipped:
            f.write(json.dumps(s, ensure_ascii=False) + '\n')

    skip_by_reason = {}
    for s in skipped:
        skip_by_reason[s['reason']] = skip_by_reason.get(s['reason'], 0) + 1

    manifest = {
        'plan': 'Plan A (Stage 1: Hydrogen full pass -> Stage 2: Neon Low/Medium polish)',
        'max_items_per_batch': args.max_items,
        'max_chars_per_batch': args.max_chars,
        'summary': {
            'total_po_entries': total_entries,
            'skipped_entries': len(skipped),
            'skip_by_reason': skip_by_reason,
            'unique_proofread_items': len(unique_items),
            'covered_po_refs': sum(len(it['refs']) for it in unique_items),
            'stage1_batch_count': len(batches_meta),
            'total_jp_chars': sum(b['jp_chars'] for b in batches_meta),
            'total_zh_chars': sum(b['zh_chars'] for b in batches_meta),
        },
        'stage1_batches': batches_meta,
    }
    atomic_write_json(STATE_DIR / 'manifest.json', manifest)

    # Create progress.json if missing or reset requested
    progress_path = STATE_DIR / 'progress.json'
    if args.reset_progress or not progress_path.exists():
        progress = {
            'stage1': {
                b['batch_id']: {'status': 'pending'}
                for b in batches_meta
            },
            'stage2': {},
        }
        atomic_write_json(progress_path, progress)

    # Ensure patch dirs exist
    (STATE_DIR / 'patches' / 'stage1').mkdir(parents=True, exist_ok=True)
    (STATE_DIR / 'patches' / 'stage2').mkdir(parents=True, exist_ok=True)

    s = manifest['summary']
    print(f"Prepared Plan A Stage 1 batches successfully:")
    print(f"  Total PO entries      : {s['total_po_entries']}")
    print(f"  Auto-skipped entries  : {s['skipped_entries']} {s['skip_by_reason']}")
    print(f"  Unique items to review: {s['unique_proofread_items']} (covers {s['covered_po_refs']} PO refs)")
    print(f"  Stage 1 batches       : {s['stage1_batch_count']} (max {args.max_items} items / {args.max_chars} chars)")
    print(f"  Clean JP / ZH chars   : {s['total_jp_chars']:,} / {s['total_zh_chars']:,}")


if __name__ == '__main__':
    main()
