import json
import os
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'localizer'))
import po_store  # noqa: E402
import layout  # noqa: E402
import misalignment  # noqa: E402
import validators  # noqa: E402

BAD_START = set('，。、；：」』）】')
LANG = Path(po_store.LANG_DIR)


def cells(line):
    n = 0
    i = 0
    while i < len(line):
        m = po_store.CODE_TOKEN.match(line, i)
        if m:
            n += 2 if m.group(0).startswith('$') else 0
            i = m.end()
            continue
        n += 2 if unicodedata.east_asian_width(line[i]) in ('W', 'F') else 1
        i += 1
    return n


def main():
    total = empty = over50 = over46 = face_over36 = multiline_desc = line_start = split = curly = dup = bare_name = actor_literal = missing_actor = 0
    for path in po_store.po_files():
        file_name = path.rsplit(os.sep, 1)[-1]
        text = open(path, encoding='utf-8-sig', errors='replace').read()
        entries, _ = po_store.parse_entries(text)
        for e in entries:
            total += 1
            tr = e['msgstr']
            has_face = bool(validators.entry_face(file_name, e['seq']))
            if not tr.strip():
                empty += 1
            if e['ctx'] in ('items.description', 'skills.description') and '\n' in tr:
                multiline_desc += 1
                if cells(tr.replace('\n', '')) > 50:
                    over50 += 1
            if '“' in tr or '”' in tr:
                curly += 1
            if '。。' in tr or '，，' in tr:
                dup += 1
            if re.search(r'\\[nN](?!\[)', tr):
                bare_name += 1
            src_codes = validators.code_tokens(e['msgid'])
            dst_codes = validators.code_tokens(tr)
            if any(c.lower().startswith('\\n[') for c in src_codes) and not any(
                    c.lower().startswith('\\n[') for c in dst_codes):
                missing_actor += 1
            if set(validators.literal_actor_ids(tr)) - set(validators.literal_actor_ids(e['msgid'])):
                actor_literal += 1
            if re.search(r'(?<!\\)\$(?:\n|[ 　]+)[A-Za-z]', tr):
                split += 1

            lines = tr.split('\n')
            mi_lines = e['msgid'].split('\n')
            for i, line in enumerate(lines):
                if not line.strip():
                    continue
                c = cells(line)
                if c > 50:
                    over50 += 1
                elif c > 46:
                    over46 += 1
                if has_face and c > 36:
                    face_over36 += 1
                st = line.strip()
                if st and st[0] in BAD_START:
                    if not (e['ctx'] == 'actors.name' and e['msgid'].strip().startswith('、')):
                        line_start += 1
                elif i > 0 and st and st[0] in ('！', '？') and re.sub(r'[！？\u3000 」』]+', '', st):
                    prev_st = lines[i - 1].strip()
                    is_prev_speaker = prev_st.startswith('\\>') or bool(re.match(r'^(\\[cC]\[\d+\])?【[^】]+】(\\[cC]\[\d+\])?$', prev_st))
                    mi_same = i < len(mi_lines) and mi_lines[i].strip()[:1] in ('！', '？')
                    if not is_prev_speaker and not mi_same:
                        line_start += 1
                if i < len(lines) - 1:
                    nxt = lines[i + 1]
                    if re.search(r'\\[A-Za-z]+\[[^\]\n]*$', line):
                        split += 1
                    elif line.endswith('\\') and nxt.lstrip():
                        split += 1
                    elif re.search(r'\\[A-Za-z]+$', line) and nxt.lstrip().startswith('['):
                        split += 1

    manifest_path = LANG / '_img_manifest.json'
    manifest_count = 0
    missing_images = []
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        manifest_count = len(manifest.get('files', []))
        for rel in manifest.get('files', []):
            rel = rel.replace('\\', '/')
            if not (LANG / rel).exists():
                missing_images.append(rel)
    else:
        missing_images.append('_img_manifest.json')

    po_store.ensure_index()
    layout_findings = layout.scan('all')
    layout_counts = {}
    for item in layout_findings:
        layout_counts[item['kind']] = layout_counts.get(item['kind'], 0) + 1
    layout_danger = layout_counts.get('danger_label', 0)
    layout_class = layout_counts.get('class_fields', 0)
    layout_bullet = layout_counts.get('bullet_lines', 0)
    layout_field = layout_counts.get('field_lines', 0)
    layout_control = layout_counts.get('control_lines', 0)
    layout_speaker = layout_counts.get('speaker_lines', 0)
    layout_speaker_colon = layout_counts.get('speaker_colon', 0)
    layout_bracket = layout_counts.get('bracket_title', 0)
    layout_talent_merge = layout_counts.get('talent_merge', 0)
    layout_colon = layout_counts.get('colon_fields', 0)
    layout_space_art = layout_counts.get('space_art', 0)
    layout_orphan_indent = layout_counts.get('orphan_indent', 0)
    layout_talent = layout_counts.get('talent_width', 0)

    misalign = misalignment.scan()
    if misalign.get('skipped'):
        misalign_runs = misalign_short = misalign_singles = 0
        misalign_error = 1
        print('misalign skipped: %s' % misalign.get('reason', ''))
    else:
        misalign_runs = misalign['summary']['runs']
        misalign_short = misalign['summary']['short_runs']
        misalign_singles = misalign['summary']['singles']
        misalign_error = misalign_runs
        print('misalign_runs %d | short %d | singles %d' % (
            misalign_runs, misalign_short, misalign_singles))
        for run in misalign['runs'][:10]:
            print('MISALIGN_RUN %s #%s..#%s dir=%s flags=%d' % (
                run['file'], run['start_block'], run['end_block'],
                run['direction'], run['count']))

    print('entries %d' % total)
    print('empty %d | lines>46 %d | lines>50 %d | face_lines>36 %d | multiline_desc %d' % (
        empty, over46, over50, face_over36, multiline_desc))
    print('line_start %d | split_codes %d | bare_name_codes %d | missing_actor %d' % (
        line_start, split, bare_name, missing_actor))
    print('actor_code_literal %d' % actor_literal)
    print('curly_quotes %d | dup_punct %d' % (curly, dup))
    print('layout_merge_danger %d | class %d | bullet %d | field %d | colon %d | control %d | speaker %d | speaker_colon %d | bracket %d | space_art %d | orphan_indent %d | talent_merge %d | talent_width %d' %
          (layout_danger, layout_class, layout_bullet, layout_field, layout_colon,
           layout_control, layout_speaker, layout_speaker_colon, layout_bracket, layout_space_art, layout_orphan_indent, layout_talent_merge, layout_talent))
    print('manifest %d | missing_images %d' % (manifest_count, len(missing_images)))
    for rel in missing_images[:20]:
        print('MISSING_IMAGE', rel)

    errors = (empty + over50 + face_over36 + multiline_desc + line_start + split + bare_name + missing_actor + actor_literal +
              curly + dup + layout_danger + layout_class + layout_bullet +
              layout_field + layout_talent + len(missing_images) + misalign_error)
    if errors:
        print('QA FAILED: %d issue(s)' % errors)
        return 1
    print('QA OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
