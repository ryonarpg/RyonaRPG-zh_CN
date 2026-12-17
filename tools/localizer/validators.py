from collections import Counter
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import unicodedata

import po_store

DEFAULT_FACE_MAP = Path(__file__).resolve().parents[1] / 'qa' / 'face_messages.json.gz'
_FACE_CACHE = None


def load_face_map(path=None):
    """Load the cached 10130 face-graphic message map keyed by file -> block."""
    global _FACE_CACHE
    if path is None and _FACE_CACHE is not None:
        return _FACE_CACHE
    target = Path(path or DEFAULT_FACE_MAP)
    if not target.is_file():
        data = {}
    else:
        with gzip.open(target, 'rt', encoding='utf-8') as f:
            raw = json.load(f)
        data = raw.get('entries', {}) if isinstance(raw, dict) else {}
    if path is None:
        _FACE_CACHE = data
    return data


def entry_face(file_name, block):
    """Return the active 10130 face graphic name for (file_name, block), if any."""
    return load_face_map().get(file_name, {}).get(str(block), '')

TOKEN = re.compile(
    r'\\[nN]\[\\[vV]\[\d+\]\]|\\[nN]\[\d+\]|\[\\[vV]\[\d+\]\]|'
    r'\\[A-Za-z]+\[\d+\]|\\[\\|.!<>^]|\\[A-Za-z]|\$[A-Za-z]'
)
BAD_START = set('，。、；：」』）】…')
BAD_END = set('「『（【')
KANA = re.compile(r'[\u3041-\u3096\u30a1-\u30fa\uff66-\uff9d]')
HPMP = re.compile(r'(?<![A-Za-z0-9\uff10-\uff19])(?:HP|MP|\uff28\uff30|\uff2d\uff30)(?![A-Za-z0-9\uff10-\uff19])', re.I)
HPMP_CN = re.compile(r'\u9b54\u6cd5\u503c|\u751f\u547d\u503c|\u4f53\u529b\u503c|\u8840\u91cf|\u6cd5\u529b\u503c')
LITERAL_ACTOR = re.compile(r'\[(?:10[0-9]|1[1-9][0-9]|20[0-9])\]')
LITERAL_VAR = re.compile(r'\[\\[vV]\[\d+\]\]')


def literal_actor_ids(text):
    out = []
    for m in LITERAL_ACTOR.finditer(text):
        i = m.start()
        if i >= 2 and text[i - 2] == '\\' and text[i - 1].isalpha():
            continue
        out.append(m.group(0))
    return out


def literal_var_tokens(text):
    out = []
    for m in LITERAL_VAR.finditer(text):
        i = m.start()
        if i >= 2 and text[i - 2] == '\\' and text[i - 1] in 'nN':
            continue
        out.append(m.group(0))
    return out


def char_width(ch):
    # EasyRPG's CJK bitmap font uses a full cell for U+2026 (East Asian Width A).
    return 2 if ch == '…' or unicodedata.east_asian_width(ch) in ('W', 'F') else 1


# The 65 playable actors in Core0165 have localized names up to five full cells.
# Count every occurrence, including party leader and indirect IDs with leading zeros.
NAME_PLACEHOLDER = '［角色名］'
NAME_TOKEN = re.compile(r'\\n\[(?:\\v\[\d+\]|(\d+))\]', re.I)


@lru_cache(maxsize=1)
def _actor_names(path, mtime_ns):
    entries, _ = po_store.parse_entries(path.read_text(encoding='utf-8-sig'))
    names = {}
    for entry in entries:
        if entry['ctx'] == 'actors.name':
            for comment in entry['comments']:
                match = re.fullmatch(r'#\. (?:ID )?(\d+)', comment)
                if match:
                    names[int(match[1])] = entry['msgstr']
    return names


def display_name(match):
    actor_id = int(match[1] or 0)
    if actor_id == 0:
        return NAME_PLACEHOLDER
    if actor_id > 65:
        # IDs 101+ store runtime text, not playable names.
        return ''
    path = Path(po_store.LANG_DIR) / 'RPG_RT.ldb.po'
    if not path.exists():
        return NAME_PLACEHOLDER
    return _actor_names(path, path.stat().st_mtime_ns).get(actor_id) or NAME_PLACEHOLDER


def token_width(tok):
    if tok[0] == '$':
        return 2
    if tok[0] == '\\':
        name = NAME_TOKEN.fullmatch(tok)
        if name:
            return sum(char_width(ch) for ch in display_name(name))
        return 0
    if tok[0] == '[':
        return 2
    return char_width(tok[0])


def cells(s):
    n = 0
    i = 0
    while i < len(s):
        m = TOKEN.match(s, i)
        if m:
            n += token_width(m.group(0))
            i = m.end()
            continue
        n += char_width(s[i])
        i += 1
    return n


def code_tokens(s):
    return TOKEN.findall(s)


def validate(mid, tr, ctx='', has_face=False):
    issues = []
    metrics = []

    def add(severity, code, message, line=0):
        issues.append({
            'severity': severity,
            'code': code,
            'message': message,
            'line': line,
        })

    if not tr.strip():
        add('error', 'empty', '译文为空', 0)
        return {'issues': issues, 'metrics': metrics, 'pages': 1, 'lines': []}

    is_single_line_desc = ctx in ('items.description', 'skills.description')
    if is_single_line_desc and '\n' in tr:
        add('error', 'multiline_description', '说明栏为单行显示，不能包含换行符', 0)

    lines = tr.split('\n')
    mid_lines = mid.split('\n')
    if is_single_line_desc and '\n' in tr:
        joined_cells = cells(tr.replace('\n', ''))
        if joined_cells > 50:
            add('error', 'width_error', '单行说明拼接后 %d 单元，超过 50 上限' % joined_cells, 0)
        elif joined_cells > 46:
            add('warning', 'width_warn', '单行说明拼接后 %d 单元，超过 46 建议值（仍在 50 内）' % joined_cells, 0)
    for i, line in enumerate(lines, 1):
        c = cells(line)
        metrics.append({'line': i, 'cells': c, 'text': line})
        st = line.strip()
        if not st:
            continue
        if c > 50:
            add('error', 'width_error', '第 %d 行 %d 单元，超过 50 上限' % (i, c), i)
        elif has_face and c > 36:
            add('warning', 'face_width_warn', '带头像消息第 %d 行 %d 单元，超过 36 单元上限' % (i, c), i)
        elif c > 46:
            add('warning', 'width_warn', '第 %d 行 %d 单元，超过 46 建议值（仍在 50 内）' % (i, c), i)
        if st and st[0] in BAD_START:
            if st[0] == '…':
                add('info', 'line_start_ellipsis', '第 %d 行以省略号开头' % i, i)
            elif not (ctx == 'actors.name' and st[0] == '、'):
                add('error', 'line_start_punct', '第 %d 行以标点开头：%s' % (i, st[0]), i)
        elif i > 1 and st and st[0] in ('！', '？') and re.sub(r'[！？\u3000 」』]+', '', st):
            prev_st = lines[i - 2].strip()
            is_prev_speaker = prev_st.startswith('\\>') or bool(re.match(r'^(\\[cC]\[\d+\])?【[^】]+】(\\[cC]\[\d+\])?$', prev_st))
            mid_same = i - 1 < len(mid_lines) and mid_lines[i - 1].strip()[:1] in ('！', '？')
            if not is_prev_speaker and not mid_same:
                add('error', 'line_start_punct', '第 %d 行以标点开头：%s' % (i, st[0]), i)
        if st and st[-1] in BAD_END:
            add('error', 'line_end_open', '第 %d 行以开引号/括号结尾：%s' % (i, st[-1]), i)
        if re.search(r'\\[A-Za-z]+\[[^\]\n]*$', line):
            add('error', 'unclosed_code', '第 %d 行控制符未闭合：%s' % (i, line[-24:]), i)
        if i < len(lines) and (
            line.endswith('\\') or re.search(r'\\[A-Za-z]+$', line)
        ) and lines[i].lstrip().startswith('['):
            add('error', 'split_code', '第 %d 行控制符跨行断开，下一行以 [ 开头' % i, i)
    if '。。' in tr or '，，' in tr:
        add('warning', 'dup_punct', '存在重复标点 。。 或 ，，', 0)
    if '“' in tr or '”' in tr:
        add('warning', 'curly_quote', '建议将弯引号统一为「」', 0)
    if re.search(r'(?<!\\)\$(?:\n|[ 　]+)[A-Za-z]', tr):
        add('error', 'exfont_split', 'ExFont 控制符 $x 被换行/空格拆开', 0)
    if KANA.search(tr):
        add('warning', 'kana', '译文含日文假名，请确认是否为有意保留', 0)
    if HPMP.search(mid) and HPMP_CN.search(tr):
        add('warning', 'hpmp_chinese', '译文把 HP/MP 译成了中文，建议保留 HP/MP', 0)

    src_codes = code_tokens(mid)
    dst_codes = code_tokens(tr)
    src_set = set(src_codes)
    dst_set = set(dst_codes)
    for code in sorted(dst_set - src_set):
        add('warning', 'extra_code', '译文出现源文没有的控制符：%s' % code, 0)
    if any(code.lower().startswith('\\n[') for code in src_codes) and not any(
            code.lower().startswith('\\n[') for code in dst_codes):
        add('warning', 'missing_actor_code', '源文含角色名控制符 \\n[...] / \\N[...]，译文未保留', 0)
    missing_counts = Counter(src_codes) - Counter(dst_codes)
    critical_missing = []
    for code, count in sorted(missing_counts.items()):
        low = code.lower()
        if not (low.startswith('\\n[') or low.startswith('\\v[') or code.startswith('$')):
            continue
        # Skip cases where a broken source code (e.g. \n[\v[6]) was fixed into \n[\v[6]]
        if any(code in extra and extra != code for extra in (dst_set - src_set)):
            continue
        critical_missing.append(f'{code}×{count}' if count > 1 else code)
    if critical_missing:
        add('warning', 'missing_code', '译文缺失关键控制符：%s' % ', '.join(critical_missing), 0)
    src_literals = set(literal_actor_ids(mid))
    for literal in sorted(set(literal_actor_ids(tr)) - src_literals):
        add('warning', 'actor_code_literal', '译文含未转义的角色名/文字列编号：%s' % literal, 0)
    if re.search(r'\\[nN](?!\[)', tr) and re.search(r'\[\\[vV]\[', tr):
        add('warning', 'actor_code_misplaced', '可能有角色名控制符错位：\\n/\\N 后未接 [...]，而后面出现 [\\v...]', 0)
    src_literal_vars = set(literal_var_tokens(mid))
    for literal in sorted(set(literal_var_tokens(tr)) - src_literal_vars):
        add('warning', 'unbound_var', '存在源文没有的未绑定 [\\v...] 字面文本：%s' % literal, 0)

    pages = max(1, (len(lines) + 3) // 4)
    return {'issues': issues, 'metrics': metrics, 'pages': pages, 'lines': lines}
