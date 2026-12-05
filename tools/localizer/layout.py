import re

import po_store
import validators

BRACKET_TITLE = re.compile(r'^[\[［].*[\]］]$')
DANGER_LABEL = re.compile(r'^危険度')
BULLET_LINE = re.compile(r'^(?:[・※](?!・)|[0-9]+[.)．、]|[①-⑳]|[○◆◇■□●★☆▲▼])')
FIELD_LINE = re.compile(r'^[A-Za-z][A-Za-z0-9 _-]*\s*:')
COLON_FIELD = re.compile(r'^[^\s\u3000]{1,12}\s*[：:]')
SPEAKER_TAG = re.compile(r'【.*?】')
TALENT = re.compile(r'タレント\s*「')
EXFONT_NON_K = re.compile(r'\$[A-JL-Za-jl-z]')
PURE_CTRL_LINE = re.compile(r'^(?:\\[<>\|\^\.!])+$')


def _lines(text):
    return [line for line in text.split('\n') if line.strip()]


def _is_speaker_lines(src, dst):
    if not src or not dst:
        return False
    m = SPEAKER_TAG.search(src[0])
    if not m:
        return False
    if po_store.CODE_TOKEN.sub('', src[0][m.end():]).strip():
        return False
    m2 = SPEAKER_TAG.search(dst[0])
    if not m2:
        return False
    return bool(po_store.CODE_TOKEN.sub('', dst[0][m2.end():]).strip())


def _is_field_lines(src, dst):
    src_fields = sum(bool(FIELD_LINE.match(line.strip())) for line in src)
    dst_fields = sum(bool(FIELD_LINE.match(line.strip())) for line in dst)
    return src_fields > dst_fields or (src_fields and len(src) > len(dst))


def _is_bullet_lines(src, dst):
    src_bullets = sum(bool(BULLET_LINE.match(line.strip())) for line in src)
    dst_bullets = sum(bool(BULLET_LINE.match(line.strip())) for line in dst)
    return src_bullets >= 2 and dst_bullets < src_bullets


def _is_class_fields(src):
    lines = [line.strip() for line in src]
    return (
        any(line.startswith('Class:') for line in lines) and
        any(line.startswith('Name ') for line in lines) and
        any(line.startswith('Type ') for line in lines)
    )


def _talent_merged(mid, src, dst):
    if not TALENT.search(mid) or len(src) < 2 or not dst:
        return False
    d0 = dst[0].strip()
    return '「' in d0 and not d0.endswith('」') and not d0.endswith('）')


def _is_colon_fields(src, dst):
    sf = sum(bool(COLON_FIELD.match(line.strip())) for line in src)
    df = sum(bool(COLON_FIELD.match(line.strip())) for line in dst)
    return sf >= 2 and df < sf


def _talent_overwide(mid, tr):
    if not TALENT.search(mid):
        return False
    return any(validators.cells(line) > 40 for line in _lines(tr))


def _is_speaker_colon(src, dst):
    if len(src) < 2 or not dst:
        return False
    s0 = src[0].strip()
    s1 = src[1].strip()
    if '：' in s0 or ':' in s0:
        return False
    s0_clean = po_store.CODE_TOKEN.sub('', s0).strip()
    if not s0_clean or len(s0_clean) > 14:
        return False
    if not (s0.startswith(r'\>') or s1.startswith('「')):
        return False
    d0 = dst[0].strip()
    return bool(re.match(r'^(?:\\>)?(?:\\c\[\d+\])?[^：:\n「『（【，。！？]{1,16}[：:].+', d0))


def _is_control_lines(src, dst):
    src_starts = sum(line.strip().startswith(r'\>') for line in src)
    dst_starts = sum(line.strip().startswith(r'\>') for line in dst)
    return src_starts > 0 and dst_starts < src_starts


def _is_space_art(mid, tr):
    has_ex = len(EXFONT_NON_K.findall(mid)) >= 3
    has_sp = len(re.findall(r'\u3000{4,}', mid)) >= 2 or bool(re.search(r'\u3000{6,}', mid))
    if not (has_ex or has_sp):
        return False
    s_lines = [l for l in mid.split('\n') if l.strip() and not PURE_CTRL_LINE.match(l.strip())]
    d_lines = [l for l in tr.split('\n') if l.strip() and not PURE_CTRL_LINE.match(l.strip())]
    if len(s_lines) != len(d_lines):
        return True
    s_sp = [l.count('\u3000') for l in s_lines]
    d_sp = [l.count('\u3000') for l in d_lines]
    return sum(abs(a - b) for a, b in zip(s_sp, d_sp)) >= 6


def _mid_fullwidth_spaces(lines):
    return sum(len(re.findall(r'\u3000+', l.lstrip(' \u3000'))) for l in lines)


def _is_orphan_indent(src, dst):
    if len(dst) >= len(src):
        return False
    if not any(l.startswith('\u3000') for l in src[1:]):
        return False
    return _mid_fullwidth_spaces(dst) > _mid_fullwidth_spaces(src)


def _classify(mid, tr):
    src = _lines(mid)
    dst = _lines(tr)
    if _talent_merged(mid, src, dst):
        return 'talent_merge'
    if _talent_overwide(mid, tr):
        return 'talent_width'
    if len(src) > len(dst) and _is_class_fields(src):
        return 'class_fields'
    if _is_bullet_lines(src, dst):
        return 'bullet_lines'
    if len(src) > len(dst) and _is_field_lines(src, dst):
        return 'field_lines'
    if _is_colon_fields(src, dst):
        return 'colon_fields'
    if _is_control_lines(src, dst):
        return 'control_lines'
    if _is_speaker_lines(src, dst):
        return 'speaker_lines'
    if _is_speaker_colon(src, dst):
        return 'speaker_colon'
    if _is_space_art(mid, tr):
        return 'space_art'
    if _is_orphan_indent(src, dst):
        return 'orphan_indent'
    if len(src) <= len(dst):
        return None
    if not BRACKET_TITLE.match(src[0].strip()) or BRACKET_TITLE.match(dst[0].strip()):
        return None
    if len(src) > 1 and DANGER_LABEL.match(src[1].strip()):
        return 'danger_label'
    return 'bracket_title'


def check_entry(mid, tr):
    kind = _classify(mid, tr)
    if kind == 'danger_label':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_danger',
            'message': '原文的标题与危险度分成两行，译文被合并为一行',
            'line': 0,
        }]
    if kind == 'class_fields':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_class',
            'message': '原文的 Name/Class/Type 字段分行，译文被合并为一行',
            'line': 0,
        }]
    if kind == 'bullet_lines':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_bullet',
            'message': '原文的多条项目符号分行，译文被合并或丢失项目符号',
            'line': 0,
        }]
    if kind == 'field_lines':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_field',
            'message': '原文的字段标签与说明分行，译文被合并为一行',
            'line': 0,
        }]
    if kind == 'control_lines':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_control',
            'message': '原文的 \\> 控制行被合并，译文行首结构可能与原版不同',
            'line': 0,
        }]
    if kind == 'talent_merge':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_talent',
            'message': '选人天赋的标题行与说明行被合并为一行',
            'line': 0,
        }]
    if kind == 'talent_width':
        return [{
            'severity': 'warning',
            'code': 'layout_talent_width',
            'message': '选人天赋说明的译文行超过 40 半角单元，可能在头像旁的消息窗被裁切',
            'line': 0,
        }]
    if kind == 'colon_fields':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_colon',
            'message': '原文的多行冒号字段（标签：值）被合并',
            'line': 0,
        }]
    if kind == 'speaker_lines':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_speaker',
            'message': '原文的【说话人】标签独立成行，译文将其与台词合并',
            'line': 0,
        }]
    if kind == 'speaker_colon':
        return [{
            'severity': 'warning',
            'code': 'layout_speaker_colon',
            'message': '原文的独立说话人行被合并到台词并添加了冒号',
            'line': 0,
        }]
    if kind == 'bracket_title':
        return [{
            'severity': 'warning',
            'code': 'layout_merge_bracket',
            'message': '原文的方括号标题独立成行，译文将其与正文合并',
            'line': 0,
        }]
    if kind == 'space_art':
        return [{
            'severity': 'warning',
            'code': 'layout_space_art',
            'message': '原文含特殊空格对齐或 ExFont 图形排版，译文行数或缩进与原版差异较大',
            'line': 0,
        }]
    if kind == 'orphan_indent':
        return [{
            'severity': 'warning',
            'code': 'layout_orphan_indent',
            'message': '原文续行含行首全角缩进，译文合并换行后将缩进空格留在句中',
            'line': 0,
        }]
    return []


def scan(kind='all'):
    con = po_store.connect()
    try:
        po_store.init_db(con)
        rows = con.execute(
            'SELECT file, block, ctx, msgid, msgstr FROM entries ORDER BY file, block'
        ).fetchall()
    finally:
        con.close()

    findings = []
    for row in rows:
        found = _classify(row['msgid'], row['msgstr'])
        if not found:
            continue
        if kind != 'all' and found != kind:
            continue
        findings.append({
            'file': row['file'],
            'block': row['block'],
            'ctx': row['ctx'] or '',
            'kind': found,
            'source': row['msgid'],
            'translation': row['msgstr'],
        })
    return findings
