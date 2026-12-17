import argparse
import gzip
import json
import os
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

import po_store

TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
DEFAULT_OUT = REPO_ROOT / 'tools' / 'qa' / 'face_messages.json.gz'
DEFAULT_EDB = TOOL_DIR / 'data' / 'RPG_RT.edb'


def choice_key(commands, start, indent, text):
    # A slash inside an option is literal. Same-level branches preserve it.
    labels = []
    for i in range(start, len(commands)):
        cmd = commands[i]
        if cmd.findtext('indent') != indent:
            continue
        code = cmd.findtext('code')
        if code == '20141':
            break
        if code == '20140' and cmd.findtext('parameters') != '4':
            labels.append(cmd.findtext('string') or '')
    if labels and '/'.join(labels) == text:
        return '\n'.join(labels)
    return text.replace('/', '\n')


def collect_messages(commands, result):
    """Match LcfTrans keys exactly: one 10110 plus its 20110 continuation lines."""
    face = ''
    i = 0
    while i < len(commands):
        cmd = commands[i]
        code = cmd.findtext('code')
        text = cmd.findtext('string') or ''
        i += 1
        if code == '10130':
            face = text.strip()
        elif code == '10110':
            lines = [text]
            while i < len(commands) and commands[i].findtext('code') == '20110':
                lines.append(commands[i].findtext('string') or '')
                i += 1
            key = '\n'.join(lines)
            if key.strip() and not result.get(key):
                result[key] = face
        elif code == '10140':
            key = choice_key(commands, i, cmd.findtext('indent'), text)
            if key.strip() and not result.get(key):
                result[key] = face


def read_messages(path, common=False):
    """Each event page / common event starts without a local face selection."""
    result = {}
    target = 'CommonEvent' if common else 'EventPage'
    for _, elem in ET.iterparse(path, events=('end',)):
        if elem.tag == target:
            collect_messages(elem.findall('./event_commands/EventCommand'), result)
            elem.clear()
        elif elem.tag in ('Actor', 'Item', 'Skill', 'Troop', 'Enemy', 'Animation', 'Chipset', 'Event'):
            elem.clear()
    return result


def source_rows(db_path):
    if db_path:
        with sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=ro', uri=True) as con:
            yield from con.execute("SELECT file, block, msgid FROM entries WHERE ctx = ''")
        return
    # Use current PO block numbers even when the editor index is stale.
    for path in map(Path, po_store.po_files()):
        if not path.name.startswith('Map') and path.name != 'RPG_RT.ldb.common.po':
            continue
        entries, _ = po_store.parse_entries(path.read_text(encoding='utf-8-sig'))
        for entry in entries:
            if not entry['ctx']:
                yield path.name, entry['seq'], entry['msgid']


def build(maps_dir, edb_path, db_path, out_path):
    rows = {}
    for file_name, block, msgid in source_rows(db_path):
        rows.setdefault(file_name, []).append((block, msgid))
    paths = sorted(Path(maps_dir).glob('*.emu'))
    common = 'RPG_RT.ldb.common.po'
    missing = set(rows) - {p.stem + '.po' for p in paths} - {common}
    if not paths or missing or not Path(edb_path).is_file():
        raise ValueError(f'Incomplete XML input: {len(missing)} missing maps, check --maps-dir and --edb')
    entries = {}
    for path in paths + [Path(edb_path)]:
        file_name = common if path == Path(edb_path) else path.stem + '.po'
        faces = read_messages(path, file_name == common)
        # A PO key shared by several events must fit the narrowest use.
        for block, msgid in rows.get(file_name, ()):
            face = faces.get(msgid)
            if face:
                entries.setdefault(file_name, {})[str(block)] = face
    total = sum(map(len, entries.values()))
    if not total:
        raise ValueError('No face messages matched. Check PO and XML inputs.')
    payload = {'entries': entries, 'total': total}
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    with out.open('wb') as stream, gzip.GzipFile(fileobj=stream, filename='', mode='wb', mtime=0) as gz:
        gz.write(raw.encode('utf-8'))
    return total


def main():
    parser = argparse.ArgumentParser(description='Build 10130 face-graphic message index')
    parser.add_argument('--maps-dir', default=os.path.join(os.environ.get('TEMP', ''), 'lcf_maps'))
    parser.add_argument('--edb', default=str(DEFAULT_EDB))
    parser.add_argument('--db', help='Use an existing editor index instead of reading current PO files')
    parser.add_argument('--out', default=str(DEFAULT_OUT))
    args = parser.parse_args()
    total = build(args.maps_dir, args.edb, args.db, args.out)
    print(f'Wrote {total} face-active entries to {args.out}')


if __name__ == '__main__':
    main()
