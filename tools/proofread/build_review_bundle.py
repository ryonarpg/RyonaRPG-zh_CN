#!/usr/bin/env python3
"""Build a net-diff review bundle (with surrounding context) comparing base ref vs HEAD,
and run comprehensive regression / glossary / control-code / layout audits.

Outputs (under build/proofread/review/, git-ignored):
  - net_changes.jsonl   : every net-changed PO entry with prev/next context & risk flags
  - flagged.jsonl       : subset with any static risk flag (for targeted LLM/human audit)
  - ldb_changes.jsonl   : all net changes in RPG_RT.ldb.po (database / menu image impact)
  - review_summary.md   : human-readable audit summary
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'localizer'))
import po_store  # noqa: E402
import validators  # noqa: E402

STATE_DIR = ROOT / 'tools' / 'proofread' / 'state'
REVIEW_DIR = ROOT / 'build' / 'proofread' / 'review'

# Locked glossary rules: (jp_substr, required_zh_any_of, forbidden_zh_list, note)
LOCKED_TERMS = [
    ('タイルパック', ['装甲贴片'], ['瓷砖包', '图块包', '瓦片包'], '术语: タイルパック=装甲贴片'),
    ('初心者', ['初心者'], ['新手馆'], '术语: 初心者之馆'),
    ('アラクネ', ['阿剌克涅'], ['阿拉克涅'], '术语: 阿剌克涅'),
    ('ファランクス', ['法兰克斯'], ['法朗克斯'], '术语: 法兰克斯'),
    ('ゲートクリスタル', ['门水晶'], ['传送门水晶'], '术语: 门水晶'),
    ('踊り子', ['舞娘'], ['舞者'], '术语: 踊り子=舞娘'),
    ('乳家畜', ['乳畜'], ['乳家畜'], '术语: 乳畜'),
    ('魔令嬢', ['魔千金'], ['魔令媛', '魔令娘'], '术语: 魔千金'),
    ('○リーパー', ['○梦貘人'], ['收割者', '利帕', '死神'], '术语: ○梦貘人'),
    ('ルミナス', ['露米娜丝'], ['鲁米纳斯', '露米娜斯'], '术语: 露米娜丝'),
    ('ドクケシソウ', ['解毒草'], ['毒消草', '毒罂粟草'], '术语: 解毒草'),
    ('カードキー', ['钥匙卡'], ['卡钥匙'], '术语: 钥匙卡'),
    ('はぐれメダル', ['离散奖章'], ['离散金属', '离散勋章'], '术语: 离散奖章'),
    ('シルバータスク', ['白银獠牙'], ['银之任务', '银牙'], '术语: 白银獠牙'),
    ('ディスプレイサローブ', ['移位长袍'], ['展示长袍'], '术语: 移位长袍'),
    ('聖女くん', ['圣女'], ['圣女君'], '术语: 聖女くん=圣女'),
]

# Files with preserved garbled / password / test text (docs/PRESERVED_JAPANESE.md)
PRESERVED_FILES = {
    'Map0094.po', 'Map0459.po', 'Map0963.po', 'Map0972.po', 'Map0974.po',
    'Map0976.po', 'Map0977.po', 'Map0978.po', 'Map0981.po', 'Map0991.po',
    'Map0994.po', 'Map0997.po', 'Map0998.po', 'Map1010.po', 'Map1016.po',
    'Map1017.po', 'Map1021.po', 'Map1024.po',
}

TRAD_OR_JP_KANJI = re.compile(r'[妳書國氣體劍槍補闘轉這裏為從與將對說時會來過還進經學機頭點開關問間]')
DAKUTEN_RE = re.compile(r'[ﾞ゛ﾟ゜]')
HALF_PUNCT_RE = re.compile(r'[!?,;:]')
HPMP_JP = validators.HPMP
HPMP_CN = validators.HPMP_CN
KANA_RE = validators.KANA


def git_show(ref, rel_path):
    res = subprocess.run(
        ['git', '-C', str(ROOT), 'show', f'{ref}:{rel_path}'],
        capture_output=True,
    )
    if res.returncode != 0:
        return None
    return res.stdout.decode('utf-8-sig', errors='replace')


def git_changed_po_files(base_ref):
    res = subprocess.run(
        ['git', '-C', str(ROOT), 'diff', '--name-only', f'{base_ref}..HEAD', '--', 'language/zh_CN'],
        capture_output=True, text=True, check=True,
    )
    return sorted(p.strip() for p in res.stdout.splitlines() if p.strip().endswith('.po'))


def load_patch_notes():
    """Map unique_id -> list of (stage, batch, note) and build (file, seq) -> notes."""
    uid_notes = defaultdict(list)
    for stage in ('stage1', 'stage2'):
        pdir = STATE_DIR / 'patches' / stage
        if not pdir.is_dir():
            continue
        for pfile in sorted(pdir.glob('*.jsonl')):
            if pfile.name.endswith('.rejected.jsonl'):
                continue
            bid = pfile.stem
            for line in pfile.read_text(encoding='utf-8').splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                uid_notes[row['id']].append(f"{bid}: {row.get('note', '')}")

    ref_notes = defaultdict(list)
    bdir = ROOT / 'build' / 'proofread' / 'batches' / 'stage1'
    if bdir.is_dir():
        for bfile in sorted(bdir.glob('*.jsonl')):
            for line in bfile.read_text(encoding='utf-8').splitlines():
                if not line.strip():
                    continue
                it = json.loads(line)
                notes = uid_notes.get(it['id'])
                if notes:
                    for ref in it['refs']:
                        ref_notes[(ref['file'], ref['seq'])].extend(notes)
    return ref_notes


def strip_ctrl_ws(s):
    return re.sub(r'[\s\u3000]+', '', validators.TOKEN.sub('', s))


def audit_change(fn, e_old, e_new, has_face):
    flags = []
    mid = e_new['msgid']
    old = e_old['msgstr']
    new = e_new['msgstr']
    ctx = e_new['ctx']

    # 1. Control code diff (exact multiset comparison)
    c_src = Counter(validators.code_tokens(mid))
    c_old = Counter(validators.code_tokens(old))
    c_new = Counter(validators.code_tokens(new))
    if c_old != c_new:
        lost = list((c_old - c_new).elements())
        added = list((c_new - c_old).elements())
        # Distinguish fixing a previously missing source code vs losing a source code
        lost_from_src = [x for x in lost if c_src[x] > c_new[x]]
        added_not_in_src = [x for x in added if c_new[x] > c_src[x]]
        if lost_from_src:
            flags.append(f"ctrl_lost_from_src:{','.join(lost_from_src)}")
        if added_not_in_src:
            flags.append(f"ctrl_added_not_in_src:{','.join(added_not_in_src)}")
        if '\\N[0]' in c_old and '\\N[0]' not in c_new:
            flags.append('n0_changed')

    # 2. Leading/trailing control or indent structure regression
    if old.startswith('\\>') != new.startswith('\\>'):
        flags.append('control_line_prefix_changed')
    if (mid.count('\\>') != new.count('\\>')):
        flags.append('gt_count_mismatch')

    # 3. Locked glossary check (regression or violation)
    for jp, reqs, forbs, desc in LOCKED_TERMS:
        if jp in mid:
            for fb in forbs:
                if fb in new:
                    flags.append(f'glossary_forbidden:{fb}({desc})')
            if any(r in old for r in reqs) and not any(r in new for r in reqs):
                flags.append(f'glossary_regression:{desc}')

    # 4. HP/MP regression
    if HPMP_JP.search(mid) and HPMP_CN.search(new) and not HPMP_CN.search(old):
        flags.append('hpmp_regression')

    # 5. Female protagonist honorific regression
    if re.search(r'\\N\[\\V\[6\]\](?:くん|さん)', mid) and re.search(r'\\N\[\\V\[6\]\](?:先生|君)', new):
        flags.append('protag_honorific_regression')

    # 6. Preserved file touched
    if fn in PRESERVED_FILES and old == mid and new != mid:
        flags.append('preserved_entry_modified')

    # 7. Newly introduced kana / dakuten / traditional chars
    if KANA_RE.search(new) and not KANA_RE.search(old):
        flags.append('new_kana_introduced')
    if DAKUTEN_RE.search(new) and not DAKUTEN_RE.search(old):
        flags.append('new_dakuten_introduced')
    if TRAD_OR_JP_KANJI.search(new) and not TRAD_OR_JP_KANJI.search(old):
        bad_ch = ''.join(sorted(set(TRAD_OR_JP_KANJI.findall(new)) - set(TRAD_OR_JP_KANJI.findall(old))))
        if bad_ch:
            flags.append(f'new_trad_kanji:{bad_ch}')

    # 8. Drastic length change (potential omission or hallucination)
    len_old = len(strip_ctrl_ws(old))
    len_new = len(strip_ctrl_ws(new))
    if len_old >= 12:
        ratio = len_new / len_old
        if ratio < 0.60:
            flags.append(f'length_shrink:{len_old}->{len_new}')
        elif ratio > 1.65:
            flags.append(f'length_expand:{len_old}->{len_new}')

    # 9. Line count / page regression
    src_lines = mid.count('\n') + 1
    old_lines = old.count('\n') + 1
    new_lines = new.count('\n') + 1
    if new_lines > 4 and old_lines <= 4:
        flags.append(f'page_overflow_new:{old_lines}->{new_lines}')
    if src_lines <= 4 and new_lines > 4:
        flags.append(f'page_overflow_src:{src_lines}->{new_lines}')

    # 10. Database item/skill change (impacts generated menu PNGs)
    if fn == 'RPG_RT.ldb.po' and ctx in ('items.name', 'items.description', 'skills.name', 'skills.description'):
        flags.append(f'ldb_image_impact:{ctx}')

    return flags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='main', help='Base git ref (default: main)')
    ap.add_argument('--ctx-window', type=int, default=2, help='Surrounding entries before/after (default: 2)')
    args = ap.parse_args()

    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    changed_files = git_changed_po_files(args.base)
    ref_notes = load_patch_notes()

    net_changes = []
    flagged = []
    ldb_changes = []
    flag_counts = Counter()
    group_counts = Counter()

    # Also track msgid -> set of msgstr across ALL current PO files to detect newly split duplicates
    all_msgid_map = defaultdict(set)
    for p_str in po_store.po_files():
        fn = Path(p_str).name
        if fn == 'RPG_RT.ldb.po':
            continue
        entries, _ = po_store.parse_entries(Path(p_str).read_text(encoding='utf-8-sig', errors='replace'))
        for e in entries:
            all_msgid_map[e['msgid']].add(e['msgstr'])

    for rel in changed_files:
        fn = Path(rel).name
        old_text = git_show(args.base, rel)
        new_text = (ROOT / rel).read_text(encoding='utf-8-sig', errors='replace')
        if old_text is None:
            continue
        old_entries, _ = po_store.parse_entries(old_text)
        new_entries, _ = po_store.parse_entries(new_text)
        if len(old_entries) != len(new_entries):
            print(f'WARNING: entry count mismatch in {fn}: {len(old_entries)} vs {len(new_entries)}', file=sys.stderr)
            continue

        group = 'maps' if fn.startswith('Map') else ('common' if 'common' in fn else ('lmt' if fn.startswith('RPG_RT.lmt') else 'database'))

        for i, (e_old, e_new) in enumerate(zip(old_entries, new_entries)):
            if e_old['msgstr'] == e_new['msgstr']:
                continue
            has_face = bool(validators.entry_face(fn, e_new['seq']))
            flags = audit_change(fn, e_old, e_new, has_face)
            if fn != 'RPG_RT.ldb.po' and len(all_msgid_map[e_new['msgid']]) > 1:
                flags.append(f'msgid_split:{len(all_msgid_map[e_new["msgid"]])}_variants')

            prev_ctx = [
                {'seq': new_entries[j]['seq'], 'jp': new_entries[j]['msgid'], 'zh': new_entries[j]['msgstr']}
                for j in range(max(0, i - args.ctx_window), i)
            ]
            next_ctx = [
                {'seq': new_entries[j]['seq'], 'jp': new_entries[j]['msgid'], 'zh': new_entries[j]['msgstr']}
                for j in range(i + 1, min(len(new_entries), i + 1 + args.ctx_window))
            ]

            rec = {
                'file': fn,
                'group': group,
                'seq': e_new['seq'],
                'ctx': e_new['ctx'],
                'has_face': has_face,
                'comments': e_new['comments'],
                'msgid': e_new['msgid'],
                'before': e_old['msgstr'],
                'after': e_new['msgstr'],
                'notes': ref_notes.get((fn, e_new['seq']), []),
                'flags': flags,
                'prev_context': prev_ctx,
                'next_context': next_ctx,
            }
            net_changes.append(rec)
            group_counts[group] += 1
            for fl in flags:
                flag_counts[fl.split(':')[0]] += 1
            if fn == 'RPG_RT.ldb.po':
                ldb_changes.append(rec)
            # Flagged excludes pure informational ldb_image_impact and harmless msgid_split
            real_risk = [f for f in flags if not f.startswith('ldb_image_impact:') and not f.startswith('msgid_split:')]
            if real_risk:
                flagged.append(rec)

    def write_jsonl(path, rows):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')

    write_jsonl(REVIEW_DIR / 'net_changes.jsonl', net_changes)
    write_jsonl(REVIEW_DIR / 'flagged.jsonl', flagged)
    write_jsonl(REVIEW_DIR / 'ldb_changes.jsonl', ldb_changes)

    # Write Markdown summary
    md = [
        f'# 方案 A 净修改审查汇总（`{args.base}..HEAD`）',
        '',
        f'- 涉及 PO 文件：**{len(changed_files)}** 个',
        f'- 净修改条目总数：**{len(net_changes)}** 条（{dict(group_counts)}）',
        f'- 静态风险命中条目：**{len(flagged)}** 条（已导出至 `build/proofread/review/flagged.jsonl`）',
        f'- 数据库 `RPG_RT.ldb.po` 净修改：**{len(ldb_changes)}** 条（已导出至 `build/proofread/review/ldb_changes.jsonl`）',
        '',
        '## 静态风险分类统计',
        '',
        '| 风险类型 | 命中数 |',
        '|---|---:|',
    ]
    for k, v in flag_counts.most_common():
        md.append(f'| `{k}` | {v} |')

    md += ['', '## 高风险条目明细（全部）', '']
    for r in flagged:
        md.append(f"### `{r['file']}#{r['seq']}` — {', '.join(r['flags'])}")
        md.append(f"- **原文**: `{r['msgid'].replace(chr(10), '⏎')}`")
        md.append(f"- **改前**: `{r['before'].replace(chr(10), '⏎')}`")
        md.append(f"- **改后**: `{r['after'].replace(chr(10), '⏎')}`")
        if r['notes']:
            md.append(f"- **说明**: {'; '.join(r['notes'])}")
        md.append('')

    (REVIEW_DIR / 'review_summary.md').write_text('\n'.join(md) + '\n', encoding='utf-8')

    print(f'Net changes: {len(net_changes)} entries across {len(changed_files)} files ({dict(group_counts)})')
    print(f'Static flagged (real risks): {len(flagged)}')
    print(f'LDB changes: {len(ldb_changes)}')
    print('Flag breakdown:', dict(flag_counts))


if __name__ == '__main__':
    main()
