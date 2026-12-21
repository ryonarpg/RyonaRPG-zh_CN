#!/usr/bin/env python3
"""Check Plan A proofreading progress, locate next pending batch, or prepare Stage 2."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'localizer'))
import po_store  # noqa: E402

STATE_DIR = ROOT / 'tools' / 'proofread' / 'state'
BUILD_DIR = ROOT / 'build' / 'proofread'


def load_state():
    manifest = json.loads((STATE_DIR / 'manifest.json').read_text(encoding='utf-8'))
    progress = json.loads((STATE_DIR / 'progress.json').read_text(encoding='utf-8'))
    return manifest, progress


def cmd_status(manifest, progress):
    s1_batches = manifest['stage1_batches']
    s1_prog = progress.get('stage1', {})

    counts = {'pending': 0, 'applied': 0, 'applied_with_rejects': 0}
    total_items = 0
    done_items = 0
    total_changed = 0
    total_refs_changed = 0
    next_pending = []

    for b in s1_batches:
        bid = b['batch_id']
        st = s1_prog.get(bid, {'status': 'pending'})
        status = st.get('status', 'pending')
        counts[status] = counts.get(status, 0) + 1
        total_items += b['item_count']
        if status in ('applied', 'applied_with_rejects'):
            done_items += b['item_count']
            total_changed += st.get('unique_changed', 0)
            total_refs_changed += st.get('refs_changed', 0)
        elif len(next_pending) < 5:
            next_pending.append(b)

    pct = (done_items / total_items * 100) if total_items else 0.0
    print('=== Plan A Proofreading Status ===')
    print(f"Stage 1 (Hydrogen): {counts['applied'] + counts['applied_with_rejects']}/{len(s1_batches)} batches "
          f"({done_items:,}/{total_items:,} items, {pct:.1f}%)")
    print(f"  applied={counts['applied']}, with_rejects={counts['applied_with_rejects']}, pending={counts['pending']}")
    print(f"  total edits applied: {total_changed:,} unique items -> {total_refs_changed:,} PO refs")

    if next_pending:
        print('\nNext pending Stage 1 batches:')
        for b in next_pending:
            print(f"  {b['batch_id']} [{b['group']:9s}] {b['item_count']:3d} items, "
                  f"JP={b['jp_chars']:5d}c, face={b['face_items']:2d}, "
                  f"files={b['file_range'][0]}..{b['file_range'][1]}")

    s2_prog = progress.get('stage2', {})
    if s2_prog:
        s2_done = sum(1 for v in s2_prog.values() if v.get('status') in ('applied', 'applied_with_rejects'))
        print(f"\nStage 2 (Neon): {s2_done}/{len(s2_prog)} batches applied")


def cmd_export_prompt(batch_id, stage):
    bfile = BUILD_DIR / 'batches' / stage / f'{batch_id}.jsonl'
    if not bfile.is_file():
        print(f'ERROR: {bfile} not found. Run prepare_batches.py first.', file=sys.stderr)
        return 2
    out = []
    with open(bfile, 'r', encoding='utf-8') as f:
        for line in f:
            it = json.loads(line)
            rec = {
                'id': it['id'],
                'file': it['first_file'],
                'jp': it['msgid'],
                'zh': it['msgstr'],
            }
            if it['has_face']:
                rec['max_cells'] = 36
            if it['single_line']:
                rec['single_line'] = True
            if it['ctx']:
                rec['ctx'] = it['ctx']
            out.append(json.dumps(rec, ensure_ascii=False))
    print('\n'.join(out))
    return 0


def cmd_checkpoint(manifest, progress, stage, dry_run=False):
    """Run full QA and create a single milestone git commit for all uncommitted applied batches."""
    # Check git status for language/zh_CN and tools/proofread/state
    st = subprocess.run(
        ['git', '-C', str(ROOT), 'status', '--porcelain', 'language/zh_CN', 'tools/proofread/state'],
        capture_output=True, text=True, check=True,
    )
    if not st.stdout.strip():
        print('Nothing to checkpoint: no uncommitted changes in language/zh_CN or tools/proofread/state.')
        return 0

    # Rebuild localizer index and run full QA gate
    print('Rebuilding localizer index...')
    po_store.rebuild_index()
    print('Running full QA gate (tools/qa/run_all.py)...')
    qa = subprocess.run([sys.executable, str(ROOT / 'tools' / 'qa' / 'run_all.py')], cwd=str(ROOT))
    if qa.returncode != 0:
        print('CHECKPOINT ABORTED: tools/qa/run_all.py failed. Fix QA issues before committing.', file=sys.stderr)
        return qa.returncode

    # Find newly applied batches since last commit via git status -uall on patches/
    diff_patches = subprocess.run(
        ['git', '-C', str(ROOT), 'status', '--porcelain', '-uall', f'tools/proofread/state/patches/{stage}'],
        capture_output=True, text=True, check=True,
    )
    batch_ids = []
    for line in diff_patches.stdout.splitlines():
        p = Path(line[3:].strip())
        if p.suffix == '.jsonl' and not p.name.endswith('.rejected.jsonl'):
            batch_ids.append(p.stem)
    batch_ids.sort()

    stage_prog = progress.get(stage, {})
    items_sum = sum(stage_prog.get(b, {}).get('unique_changed', 0) for b in batch_ids)
    refs_sum = sum(stage_prog.get(b, {}).get('refs_changed', 0) for b in batch_ids)

    if len(batch_ids) == 1:
        span = batch_ids[0]
    elif len(batch_ids) > 1:
        span = f'{batch_ids[0]}..{batch_ids[-1]} ({len(batch_ids)} batches)'
    else:
        span = 'milestone'
    msg = f'proofread({stage}): {span} ({items_sum} items / {refs_sum} refs)'

    if dry_run:
        print(f'[DRY-RUN] QA OK. Would commit: {msg}')
        return 0

    subprocess.run(
        ['git', '-C', str(ROOT), 'add', 'language/zh_CN', 'tools/proofread/state'],
        check=True,
    )
    subprocess.run(['git', '-C', str(ROOT), 'commit', '-m', msg], check=True)
    print(f'Checkpoint committed: {msg}')
    return 0


def main():
    ap = argparse.ArgumentParser(description='Plan A proofreading progress and helper CLI.')
    sub = ap.add_subparsers(dest='cmd')
    sub.add_parser('status', help='Show overall progress and next pending batches')
    p_exp = sub.add_parser('export', help='Print compact JSONL for a batch (for LLM input)')
    p_exp.add_argument('--stage', choices=['stage1', 'stage2'], default='stage1')
    p_exp.add_argument('--batch', required=True)
    p_ckpt = sub.add_parser('checkpoint', help='Run full QA and create one milestone git commit for accumulated batches')
    p_ckpt.add_argument('--stage', choices=['stage1', 'stage2'], default='stage1')
    p_ckpt.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    manifest, progress = load_state()
    if args.cmd == 'export':
        return cmd_export_prompt(args.batch, args.stage)
    if args.cmd == 'checkpoint':
        return cmd_checkpoint(manifest, progress, args.stage, dry_run=args.dry_run)
    cmd_status(manifest, progress)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
