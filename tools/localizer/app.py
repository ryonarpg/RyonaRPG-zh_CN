import json
import os
import sys
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request

TOOLS_DIR = Path(__file__).resolve().parent.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import deploy_to_game
import image_store
import layout
import po_store
import preview
import qa_store
import update_check
import validators

app = Flask(__name__)
app.json.ensure_ascii = False


def entry_payload(file_name, block):
    entry = po_store.get_entry(file_name, block)
    face = validators.entry_face(file_name, block)
    check = validators.validate(entry['msgid'], entry['msgstr'], entry['ctx'], has_face=bool(face))
    issues = check['issues'] + layout.check_entry(entry['msgid'], entry['msgstr'])
    return {
        **entry,
        'face': face,
        'issues': issues,
        'metrics': check['metrics'],
        'pages': check['pages'],
        'display_msgstr': po_store.clean_for_display(entry['msgstr']),
        'source_preview': preview.render(entry['msgid'], face=face),
        'preview': preview.render(entry['msgstr'], face=face),
    }


@app.get('/')
def index():
    return render_template('index.html')


@app.get('/api/status')
def api_status():
    return jsonify(po_store.status())


@app.get('/api/search')
def api_search():
    q = request.args.get('q', '')
    mode = request.args.get('mode', 'both')
    try:
        return jsonify(po_store.search(q, mode))
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.get('/api/browse')
def api_browse():
    dim = request.args.get('dim', 'maps')
    group = request.args.get('group', '')
    try:
        offset = int(request.args.get('offset', '0'))
        limit = int(request.args.get('limit', '50'))
    except ValueError:
        return jsonify({'error': 'invalid offset or limit'}), 400
    try:
        return jsonify(po_store.browse(dim, group, offset, limit))
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.get('/api/issues')
def api_issues():
    severity = request.args.get('severity', '')
    code = request.args.get('code', '')
    force = request.args.get('refresh') == '1'
    try:
        offset = int(request.args.get('offset', '0'))
        limit = int(request.args.get('limit', '50'))
    except ValueError:
        return jsonify({'error': 'invalid offset or limit'}), 400
    try:
        return jsonify(qa_store.get_issues(severity, code, offset, limit, force))
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.get('/api/whitelist')
def api_whitelist():
    try:
        entries = qa_store.whitelist_entries()
        return jsonify({'entries': entries, 'total': len(entries)})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.post('/api/whitelist')
def api_whitelist_add():
    data = request.get_json(force=True)
    issue_id = data.get('id', '')
    note = data.get('note', '')
    try:
        entries = qa_store.add_whitelist(issue_id, note)
        return jsonify({'ok': True, 'entries': entries, 'total': len(entries)})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.post('/api/whitelist/remove')
def api_whitelist_remove():
    data = request.get_json(force=True)
    entry_id = data.get('id', '')
    try:
        entries = qa_store.remove_whitelist(entry_id)
        return jsonify({'ok': True, 'entries': entries, 'total': len(entries)})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.get('/api/entry')
def api_entry():
    file_name = request.args.get('file', '')
    block = request.args.get('block', '0')
    try:
        return jsonify(entry_payload(file_name, int(block)))
    except Exception as exc:
        return jsonify({'error': str(exc)}), 404


@app.post('/api/check')
def api_check():
    data = request.get_json(force=True)
    mid = data.get('msgid', '')
    tr = data.get('msgstr', '')
    ctx = data.get('ctx', '')
    file_name = data.get('file', '')
    block = data.get('block', 0)
    face = validators.entry_face(file_name, block) if file_name else ''
    check = validators.validate(mid, tr, ctx, has_face=bool(face))
    issues = check['issues'] + layout.check_entry(mid, tr)
    return jsonify({**check, 'issues': issues, 'face': face, 'preview': preview.render(tr, face=face)})


@app.post('/api/save')
def api_save():
    data = request.get_json(force=True)
    file_name = data.get('file', '')
    block = int(data.get('block', 0))
    tr = data.get('msgstr', '')
    mid = data.get('msgid', '')
    try:
        ctx = po_store.get_entry(file_name, block)['ctx']
    except Exception:
        ctx = ''
    face = validators.entry_face(file_name, block)
    check = validators.validate(mid, tr, ctx, has_face=bool(face))
    errors = [x for x in check['issues'] if x['severity'] == 'error']
    if errors:
        return jsonify({'error': '存在错误，未保存', 'issues': check['issues']}), 400
    try:
        po_store.save_entry(file_name, block, tr)
        qa_store.refresh_entry(file_name, block)
        return jsonify(entry_payload(file_name, block))
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.post('/api/reindex')
def api_reindex():
    try:
        n = po_store.rebuild_index()
        qa_store.invalidate()
        return jsonify({'ok': True, 'entries': n})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.get('/images')
def images_page():
    return render_template('images.html')


@app.get('/api/image/config')
def api_image_config():
    try:
        return jsonify(image_store.get_config())
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.post('/api/image/config')
def api_image_config_save():
    try:
        return jsonify(image_store.save_config(request.get_json(force=True)))
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.post('/api/image/pick')
def api_image_pick():
    data = request.get_json(force=True)
    kind = data.get('kind', 'dir')
    title = data.get('title', '选择路径')
    try:
        path = image_store.pick_path(kind, title)
        return jsonify({'path': path})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.get('/api/image/list')
def api_image_list():
    try:
        offset = int(request.args.get('offset', '0'))
        limit = int(request.args.get('limit', '100'))
        data = image_store.list_images(
            request.args.get('family', 'Menu'),
            request.args.get('q', ''), offset, limit)
        return jsonify(data)
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.get('/api/image/preview')
def api_image_preview():
    try:
        alpha = request.args.get('alpha', '1') != '0'
        data = image_store.preview_bytes(
            request.args.get('path', ''),
            request.args.get('side', 'override'), alpha)
        return Response(data, mimetype='image/png')
    except FileNotFoundError as exc:
        return jsonify({'error': str(exc)}), 404
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.get('/api/image/compare')
def api_image_compare():
    try:
        return jsonify(image_store.compare(request.args.get('path', '')))
    except FileNotFoundError as exc:
        return jsonify({'error': str(exc)}), 404
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.post('/api/image/export-edb')
def api_image_export_edb():
    try:
        return jsonify({'job_id': image_store.start_edb_export()})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.post('/api/image/generate')
def api_image_generate():
    data = request.get_json(force=True)
    try:
        job_id = image_store.start_job(
            data.get('family', 'Menu'),
            data.get('mode', 'check'),
            data.get('kind', 'all'))
        return jsonify({'job_id': job_id})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.get('/api/image/job/<job_id>')
def api_image_job(job_id):
    try:
        return jsonify(image_store.get_job(job_id))
    except FileNotFoundError as exc:
        return jsonify({'error': str(exc)}), 404


@app.get('/update')
def update_page():
    return render_template('update.html')


QA_DIR = TOOLS_DIR / 'qa'
MERGED_REPORT = '__merged__'
DEFAULT_REVIEW_REPORT = MERGED_REPORT
REVIEW_STATE_PATH = Path(po_store.DB_PATH).parent / 'review_state.json'


def _load_review_state():
    if not REVIEW_STATE_PATH.is_file():
        return {}
    try:
        with open(REVIEW_STATE_PATH, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_review_state(state):
    REVIEW_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(REVIEW_STATE_PATH, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def _is_review_done(state, report_name, item_id, sources=None):
    if state.get(report_name, {}).get(item_id) == 'done':
        return True
    if report_name == MERGED_REPORT:
        if state.get(MERGED_REPORT, {}).get(item_id) == 'done':
            return True
        for src in (sources or ()):
            if state.get(src, {}).get(item_id) == 'done':
                return True
    return False


def _set_review_done(report_name, item_id, status='done'):
    state = _load_review_state()
    bucket = state.setdefault(report_name or DEFAULT_REVIEW_REPORT, {})
    if status == 'done':
        bucket[item_id] = 'done'
    else:
        bucket.pop(item_id, None)
        if report_name == MERGED_REPORT:
            for b in state.values():
                if isinstance(b, dict):
                    b.pop(item_id, None)
    _save_review_state(state)


def _available_review_reports():
    if not QA_DIR.is_dir():
        return []
    files = sorted(p.name for p in QA_DIR.glob('*changes*.json') if p.is_file())
    return ([MERGED_REPORT] + files) if files else []


def _load_merged_review_report():
    files = [p for p in sorted(QA_DIR.glob('*changes*.json')) if p.is_file()]
    if not files:
        raise FileNotFoundError(f'未找到任何变更报告：{QA_DIR}')
    loaded = []
    for p in files:
        with open(p, encoding='utf-8') as f:
            data = json.load(f)
        loaded.append((data.get('generated_at', ''), p.name, data))
    loaded.sort(key=lambda x: (x[0], x[1]))

    merged = {}
    for _, name, data in loaded:
        for ch in data.get('changes', []):
            cid = ch.get('id')
            if not cid:
                continue
            if cid not in merged:
                merged[cid] = {
                    **ch,
                    'categories': list(ch.get('categories', [])),
                    'rules': list(ch.get('rules', [])),
                    'sources': [name],
                }
            else:
                cur = merged[cid]
                for c in ch.get('categories', []):
                    if c not in cur['categories']:
                        cur['categories'].append(c)
                for r in ch.get('rules', []):
                    if r not in cur['rules']:
                        cur['rules'].append(r)
                if name not in cur['sources']:
                    cur['sources'].append(name)
                cur['after'] = ch.get('after', cur.get('after', ''))
                if 'after_metrics' in ch:
                    cur['after_metrics'] = ch['after_metrics']
                if 'issues_after' in ch:
                    cur['issues_after'] = ch['issues_after']
                if ch.get('face') and not cur.get('face'):
                    cur['face'] = ch['face']

    changes = list(merged.values())
    return MERGED_REPORT, {
        'schema_version': '1.0',
        'generated_at': loaded[-1][0],
        'summary': {'total_targets': len(changes), 'applied_changes': len(changes)},
        'changes': changes,
    }


def _load_review_report(name=None):
    report_name = (name or DEFAULT_REVIEW_REPORT).strip()
    if report_name == MERGED_REPORT:
        return _load_merged_review_report()
    if os.path.basename(report_name) != report_name or not report_name.endswith('.json'):
        raise ValueError('invalid report name')
    target = QA_DIR / report_name
    if not target.is_file():
        raise FileNotFoundError(f'未找到变更报告：{target}')
    with open(target, encoding='utf-8') as f:
        return report_name, json.load(f)


@app.get('/review')
def review_page():
    return render_template('review.html')


@app.get('/api/review/list')
def api_review_list():
    try:
        report_name, report = _load_review_report(request.args.get('report', '').strip() or None)
    except FileNotFoundError as exc:
        return jsonify({'error': str(exc)}), 404
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400

    changes = report.get('changes', [])
    all_state = _load_review_state()
    cat_counts = {}
    face_count = 0
    done_count = 0
    for ch in changes:
        if _is_review_done(all_state, report_name, ch['id'], ch.get('sources')):
            done_count += 1
        if ch.get('face'):
            face_count += 1
        for c in ch.get('categories', []):
            cat_counts[c] = cat_counts.get(c, 0) + 1

    category = request.args.get('category', '').strip()
    face_mode = request.args.get('face', 'all').strip()
    status_filter = request.args.get('status', 'pending').strip()
    q = request.args.get('q', '').strip().lower()
    try:
        offset = max(0, int(request.args.get('offset', '0')))
        limit = min(200, max(1, int(request.args.get('limit', '50'))))
    except ValueError:
        return jsonify({'error': 'invalid offset or limit'}), 400

    filtered = []
    for ch in changes:
        st = 'done' if _is_review_done(all_state, report_name, ch['id'], ch.get('sources')) else 'pending'
        if status_filter in ('pending', 'done') and st != status_filter:
            continue
        if category and category not in ch.get('categories', []):
            continue
        if face_mode == 'face' and not ch.get('face'):
            continue
        if face_mode == 'noface' and ch.get('face'):
            continue
        if q:
            hay = ' '.join((
                ch.get('id', ''), ch.get('msgid', ''),
                ch.get('before', ''), ch.get('after', ''),
                ch.get('face', ''),
            )).lower()
            if q not in hay:
                continue
        filtered.append({
            'id': ch['id'],
            'file': ch['file'],
            'block': ch['block'],
            'face': ch.get('face', ''),
            'status': st,
            'categories': ch.get('categories', []),
            'before_max': ch.get('before_metrics', {}).get('max_cells', 0),
            'after_max': ch.get('after_metrics', {}).get('max_cells', 0),
            'snippet': po_store.clean_for_display(ch.get('after', ''))[:100],
        })

    return jsonify({
        'report': report_name,
        'reports': _available_review_reports(),
        'summary': report.get('summary', {}),
        'generated_at': report.get('generated_at', ''),
        'total_all': len(changes),
        'done_count': done_count,
        'pending_count': len(changes) - done_count,
        'face_count': face_count,
        'categories': [{'code': k, 'count': v} for k, v in sorted(cat_counts.items(), key=lambda x: -x[1])],
        'total': len(filtered),
        'offset': offset,
        'limit': limit,
        'items': filtered[offset:offset + limit],
    })


@app.get('/api/review/item')
def api_review_item():
    item_id = request.args.get('id', '').strip()
    if not item_id:
        return jsonify({'error': 'missing id'}), 400
    try:
        report_name, report = _load_review_report(request.args.get('report', '').strip() or None)
    except Exception as exc:
        return jsonify({'error': str(exc)}), 404

    item = next((ch for ch in report.get('changes', []) if ch.get('id') == item_id), None)
    if not item:
        return jsonify({'error': f'未找到条目：{item_id}'}), 404

    all_state = _load_review_state()
    st = 'done' if _is_review_done(all_state, report_name, item_id, item.get('sources')) else 'pending'
    face = item.get('face', '')
    try:
        live = po_store.get_entry(item['file'], item['block'])
        current_msgstr = live['msgstr']
        ctx = live['ctx']
    except Exception:
        current_msgstr = item.get('after', '')
        ctx = item.get('ctx', '')

    check = validators.validate(item['msgid'], current_msgstr, ctx, has_face=bool(face))
    src_check = validators.validate(item['msgid'], item['msgid'], ctx, has_face=bool(face))
    issues = check['issues'] + layout.check_entry(item['msgid'], current_msgstr)
    return jsonify({
        **item,
        'status': st,
        'current_msgstr': current_msgstr,
        'issues': issues,
        'source_metrics': src_check['metrics'],
        'metrics': check['metrics'],
        'pages': check['pages'],
        'before_preview': preview.render(item['before'], face=face),
        'source_preview': preview.render(item['msgid'], face=face),
        'after_preview': preview.render(current_msgstr, face=face),
    })


@app.post('/api/review/save')
def api_review_save():
    data = request.get_json(force=True)
    file_name = data.get('file', '')
    block = int(data.get('block', 0))
    tr = data.get('msgstr', '')
    try:
        entry = po_store.get_entry(file_name, block)
    except Exception as exc:
        return jsonify({'error': str(exc)}), 404
    face = validators.entry_face(file_name, block)
    check = validators.validate(entry['msgid'], tr, entry['ctx'], has_face=bool(face))
    errors = [x for x in check['issues'] if x['severity'] == 'error']
    if errors:
        return jsonify({'error': '存在错误，未保存', 'issues': check['issues']}), 400
    try:
        po_store.save_entry(file_name, block, tr)
        qa_store.refresh_entry(file_name, block)
        report_name = (data.get('report') or DEFAULT_REVIEW_REPORT).strip()
        if data.get('mark_done', True):
            _set_review_done(report_name, f'{file_name}#{block}', 'done')
        issues = check['issues'] + layout.check_entry(entry['msgid'], tr)
        return jsonify({
            'ok': True,
            'status': 'done' if data.get('mark_done', True) else 'pending',
            'current_msgstr': tr,
            'issues': issues,
            'metrics': check['metrics'],
            'pages': check['pages'],
            'after_preview': preview.render(tr, face=face),
        })
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500


@app.post('/api/review/status')
def api_review_status():
    data = request.get_json(force=True)
    report_name = (data.get('report') or DEFAULT_REVIEW_REPORT).strip()
    item_id = (data.get('id') or '').strip()
    status = (data.get('status') or 'done').strip()
    if not item_id or status not in ('done', 'pending'):
        return jsonify({'error': 'invalid id or status'}), 400
    _set_review_done(report_name, item_id, status)
    return jsonify({'ok': True, 'id': item_id, 'status': status})


@app.post('/api/deploy')
def api_deploy():
    data = request.get_json(silent=True) or {}
    game_dir = (data.get('game_dir') or '').strip()
    if not game_dir:
        game_dir = image_store.load_config().get('game_dir', '')
    if not game_dir:
        return jsonify({'error': '请先选择游戏目录'}), 400
    try:
        return jsonify(deploy_to_game.deploy(game_dir, incremental=True))
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


@app.post('/api/update/check')
def api_update_check():
    data = request.get_json(force=True)
    game_dir = data.get('game_dir', '').strip()
    old_game_dir = data.get('old_game_dir', '').strip() or None
    if not game_dir:
        game_dir = image_store.load_config().get('game_dir', '')
    if not game_dir:
        return jsonify({'error': '请先设置新游戏目录'}), 400
    try:
        result = update_check.check(game_dir, old_game_dir)
        return jsonify(result)
    except Exception as exc:
        return jsonify({'error': str(exc)}), 400


if __name__ == '__main__':
    po_store.ensure_index()
    port = int(os.environ.get('RYONA_PORT', '5010'))
    app.run(host='127.0.0.1', port=port, debug=False, threaded=True)
