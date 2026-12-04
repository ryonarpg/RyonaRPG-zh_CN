const state = {
  offset: 0,
  limit: 50,
  total: 0,
  items: [],
  selectedId: '',
  currentItem: null,
  timer: null,
};

const el = (id) => document.getElementById(id);

async function api(url, opts) {
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || '请求失败');
  return data;
}

function renderPreviewStack(container, images) {
  container.innerHTML = '';
  (images || []).forEach((src) => {
    const img = document.createElement('img');
    img.src = src;
    container.appendChild(img);
  });
}

function renderIssues(issues, metrics) {
  const box = el('detailIssues');
  box.innerHTML = '';
  (issues || []).forEach((it) => {
    const div = document.createElement('div');
    div.className = `issue-pill ${it.severity || 'info'}`;
    div.textContent = `[${it.severity}] ${it.code}: ${it.message}`;
    box.appendChild(div);
  });
  const cells = (metrics || []).map((m) => `L${m.line}:${m.cells}`).join(' · ');
  el('liveMetrics').textContent = cells ? `（${cells}）` : '';
}

async function loadList() {
  const params = new URLSearchParams({
    report: el('reviewReport').value,
    category: el('reviewCategory').value,
    face: el('reviewFace').value,
    status: el('reviewDoneFilter').value,
    q: el('reviewSearch').value.trim(),
    offset: String(state.offset),
    limit: String(state.limit),
  });
  try {
    const data = await api(`/api/review/list?${params}`);
    state.total = data.total;
    state.items = data.items || [];
    el('reviewStatus').textContent =
      `待审阅 ${data.pending_count ?? 0} · 已完成 ${data.done_count ?? 0} · 共 ${data.total_all} 条`;
    el('reviewTotal').textContent = `${data.total} 条匹配`;

    const repSel = el('reviewReport');
    if (repSel.options.length === 0 && data.reports) {
      data.reports.forEach((r) => {
        const opt = document.createElement('option');
        opt.value = r;
        opt.textContent = r === '__merged__' ? '全部合并视图（去重最新）' : r;
        repSel.appendChild(opt);
      });
      if (data.report) repSel.value = data.report;
    }

    const sel = el('reviewCategory');
    const prevCat = sel.value;
    sel.innerHTML = '<option value="">全部类别</option>';
    if (data.categories) {
      data.categories.forEach((c) => {
        const opt = document.createElement('option');
        opt.value = c.code;
        opt.textContent = `${c.code} (${c.count})`;
        sel.appendChild(opt);
      });
      sel.value = prevCat;
    }

    const list = el('reviewList');
    list.innerHTML = '';
    data.items.forEach((it) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `review-item${it.id === state.selectedId ? ' active' : ''}`;
      btn.innerHTML = `
        <div class="review-item-head">
          <strong>${it.id}</strong>
          <span>${it.status === 'done' ? '<span class="badge done">已完成</span> ' : ''}${it.face ? `<span class="badge face">头像</span> ` : ''}${it.before_max}→${it.after_max}</span>
        </div>
        <div class="review-item-snippet"></div>
      `;
      btn.querySelector('.review-item-snippet').textContent = it.snippet || '(空)';
      btn.addEventListener('click', () => selectItem(it.id));
      list.appendChild(btn);
    });

    const page = Math.floor(state.offset / state.limit) + 1;
    const pages = Math.max(1, Math.ceil(data.total / state.limit));
    el('pageInfo').textContent = `${page} / ${pages}`;
    el('prevPage').disabled = state.offset <= 0;
    el('nextPage').disabled = state.offset + state.limit >= data.total;
  } catch (err) {
    el('reviewStatus').textContent = err.message;
  }
}

async function selectItem(id) {
  state.selectedId = id;
  document.querySelectorAll('.review-item').forEach((node) => {
    node.classList.toggle('active', node.querySelector('strong').textContent === id);
  });
  try {
    const params = new URLSearchParams({
      id,
      report: el('reviewReport').value,
    });
    const data = await api(`/api/review/item?${params}`);
    state.currentItem = data;
    el('reviewEmpty').classList.add('hidden');
    el('reviewMain').classList.remove('hidden');

    el('detailId').textContent = data.id;
    const bm = data.before_metrics || {};
    const am = data.after_metrics || {};
    el('detailMeta').textContent =
      `最大行宽: ${bm.max_cells ?? '?'} → ${am.max_cells ?? '?'} 单元 · 行数: ${bm.lines ?? '?'} → ${am.lines ?? '?'}`;

    const badges = el('detailBadges');
    badges.innerHTML = '';
    if (data.status === 'done') {
      const b = document.createElement('span');
      b.className = 'badge done';
      b.textContent = '已完成';
      badges.appendChild(b);
    }
    el('reopenBtn').classList.toggle('hidden', data.status !== 'done');
    if (data.face) {
      const b = document.createElement('span');
      b.className = 'badge face';
      b.textContent = `头像: ${data.face}`;
      badges.appendChild(b);
    }
    (data.categories || []).forEach((c) => {
      const b = document.createElement('span');
      b.className = 'badge';
      b.textContent = c;
      badges.appendChild(b);
    });

    el('detailSource').textContent = data.msgid;
    el('beforeText').textContent = data.before;
    el('afterEditor').value = data.current_msgstr;
    el('saveMsg').textContent = '';

    const srcCells = (data.source_metrics || []).map((m) => `L${m.line}:${m.cells}`).join(' · ');
    el('sourceMetrics').textContent = srcCells ? `（${srcCells}）` : '';
    const bCells = (bm.line_cells || []).map((c, idx) => `L${idx + 1}:${c}`).join(' · ');
    el('beforeMetrics').textContent = bCells ? `（${bCells}）` : '';

    renderPreviewStack(el('sourcePreview'), data.source_preview);
    renderPreviewStack(el('beforePreview'), data.before_preview);
    renderPreviewStack(el('afterPreview'), data.after_preview);
    renderIssues(data.issues, data.metrics);
  } catch (err) {
    el('saveMsg').textContent = err.message;
  }
}

async function liveCheck() {
  if (!state.currentItem) return;
  try {
    const data = await api('/api/check', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        file: state.currentItem.file,
        block: state.currentItem.block,
        ctx: state.currentItem.ctx || '',
        msgid: state.currentItem.msgid,
        msgstr: el('afterEditor').value,
      }),
    });
    renderPreviewStack(el('afterPreview'), data.preview);
    renderIssues(data.issues, data.metrics);
  } catch (_) {}
}

async function advanceAfterComplete(completedId) {
  const idx = state.items.findIndex((x) => x.id === completedId);
  const nextCandidate = state.items[idx + 1] || state.items[idx - 1] || null;
  await loadList();
  if (el('reviewDoneFilter').value === 'pending') {
    const target = state.items.find((x) => nextCandidate && x.id === nextCandidate.id) || state.items[0];
    if (target) {
      await selectItem(target.id);
    } else {
      state.selectedId = '';
      state.currentItem = null;
      el('reviewMain').classList.add('hidden');
      el('reviewEmpty').classList.remove('hidden');
    }
  } else {
    await selectItem(completedId);
  }
}

async function saveCurrent(msgstr, markDone = true) {
  if (!state.currentItem) return;
  el('saveMsg').textContent = '保存中…';
  try {
    const data = await api('/api/review/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        report: el('reviewReport').value,
        file: state.currentItem.file,
        block: state.currentItem.block,
        msgstr,
        mark_done: markDone,
      }),
    });
    el('afterEditor').value = data.current_msgstr;
    renderPreviewStack(el('afterPreview'), data.after_preview);
    renderIssues(data.issues, data.metrics);
    el('saveMsg').textContent = markDone ? '已保存并标记完成' : '已回退并重新打开';
    await advanceAfterComplete(state.currentItem.id);
  } catch (err) {
    el('saveMsg').textContent = err.message;
  }
}

async function setStatus(status) {
  if (!state.currentItem) return;
  try {
    await api('/api/review/status', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        report: el('reviewReport').value,
        id: state.currentItem.id,
        status,
      }),
    });
    el('saveMsg').textContent = status === 'done' ? '已标记通过' : '已重新打开';
    await advanceAfterComplete(state.currentItem.id);
  } catch (err) {
    el('saveMsg').textContent = err.message;
  }
}

el('reviewReport').addEventListener('change', () => {
  state.offset = 0;
  el('reviewCategory').value = '';
  loadList();
});
el('reviewCategory').addEventListener('change', () => {
  state.offset = 0;
  loadList();
});
el('reviewFace').addEventListener('change', () => {
  state.offset = 0;
  loadList();
});
el('reviewDoneFilter').addEventListener('change', () => {
  state.offset = 0;
  loadList();
});
el('reviewSearch').addEventListener('input', () => {
  clearTimeout(state.timer);
  state.timer = setTimeout(() => {
    state.offset = 0;
    loadList();
  }, 220);
});
el('prevPage').addEventListener('click', () => {
  state.offset = Math.max(0, state.offset - state.limit);
  loadList();
});
el('nextPage').addEventListener('click', () => {
  if (state.offset + state.limit < state.total) {
    state.offset += state.limit;
    loadList();
  }
});
el('afterEditor').addEventListener('input', () => {
  clearTimeout(state.timer);
  state.timer = setTimeout(liveCheck, 180);
});
el('saveReviewBtn').addEventListener('click', () => saveCurrent(el('afterEditor').value, true));
el('approveBtn').addEventListener('click', () => setStatus('done'));
el('reopenBtn').addEventListener('click', () => setStatus('pending'));
el('revertBtn').addEventListener('click', () => {
  if (state.currentItem) saveCurrent(state.currentItem.before, false);
});

loadList();
