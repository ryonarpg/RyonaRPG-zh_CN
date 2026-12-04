import argparse
import glob
import gzip
import json
import os
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOL_DIR.parents[1]
DEFAULT_OUT = REPO_ROOT / 'tools' / 'qa' / 'face_messages.json.gz'
DEFAULT_EDB = TOOL_DIR / 'data' / 'RPG_RT.edb'
DEFAULT_DB = TOOL_DIR / 'data' / 'index.db'


def collect_face_lines(maps_dir, edb_path):
    """Collect non-empty lines of 10110 messages that have an active 10130 face."""
    face_by_file = {}
    if maps_dir and os.path.isdir(maps_dir):
        for p in sorted(glob.glob(os.path.join(maps_dir, '*.emu'))):
            po_name = os.path.basename(p).replace('.emu', '.po')
            tree = ET.parse(p)
            line_map = {}
            for ev in tree.getroot().findall('.//Event'):
                for page in ev.findall('./pages/EventPage'):
                    face = ''
                    for cmd in page.findall('./event_commands/EventCommand'):
                        code = cmd.findtext('code')
                        s = cmd.findtext('string') or ''
                        if code == '10130':
                            face = s.strip()
                        elif code == '10110' and s.strip() and face:
                            for ln in s.replace('\r\n', '\n').split('\n'):
                                key = ln.strip()
                                if key and key not in line_map:
                                    line_map[key] = face
            if line_map:
                face_by_file[po_name] = line_map

    if edb_path and os.path.isfile(edb_path):
        tree = ET.parse(edb_path)
        line_map = {}
        for ce in tree.getroot().findall('.//CommonEvent'):
            face = ''
            for cmd in ce.findall('./event_commands/EventCommand'):
                code = cmd.findtext('code')
                s = cmd.findtext('string') or ''
                if code == '10130':
                    face = s.strip()
                elif code == '10110' and s.strip() and face:
                    for ln in s.replace('\r\n', '\n').split('\n'):
                        key = ln.strip()
                        if key and key not in line_map:
                            line_map[key] = face
        if line_map:
            face_by_file['RPG_RT.ldb.common.po'] = line_map

    return face_by_file


def build(maps_dir, edb_path, db_path, out_path):
    face_by_file = collect_face_lines(maps_dir, edb_path)
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute('SELECT file, block, msgid FROM entries ORDER BY file, block').fetchall()
    finally:
        con.close()

    entries = {}
    total = 0
    for file_name, block, msgid in rows:
        fmap = face_by_file.get(file_name)
        if not fmap:
            continue
        face = ''
        for ln in msgid.split('\n'):
            face = fmap.get(ln.strip(), '')
            if face:
                break
        if face:
            entries.setdefault(file_name, {})[str(block)] = face
            total += 1

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    payload = {'entries': entries, 'total': total}
    with gzip.open(out_path, 'wt', encoding='utf-8', newline='\n') as f:
        json.dump(payload, f, ensure_ascii=False, separators=(',', ':'))
    return total


def main():
    parser = argparse.ArgumentParser(description='Build 10130 face-graphic message index')
    parser.add_argument('--maps-dir', default=os.path.join(os.environ.get('TEMP', ''), 'lcf_maps'))
    parser.add_argument('--edb', default=str(DEFAULT_EDB))
    parser.add_argument('--db', default=str(DEFAULT_DB))
    parser.add_argument('--out', default=str(DEFAULT_OUT))
    args = parser.parse_args()
    total = build(args.maps_dir, args.edb, args.db, args.out)
    print(f'Wrote {total} face-active entries to {args.out}')


if __name__ == '__main__':
    main()
