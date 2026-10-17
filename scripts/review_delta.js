/* Portable draft editing for the existing HUMAN_REVIEW_DELTA_PACK. */
(function (root) {
  'use strict';
  const identity = ['receipt_sha256', 'position_id', 'case_id', 'execution_sha256',
    'answer_sha256', 'gold_sha256', 'item_kind', 'item_id', 'ai_status', 'ai_reason'];
  const editable = ['decision', 'custom_status', 'comment', 'reviewer_id', 'reviewed_at'];
  const unitId = row => JSON.stringify([row.position_id, row.item_kind, row.item_id]);

  function parseCSV(text) {
    text = text.replace(/^\uFEFF/, '');
    const rows = []; let row = [], field = '', quoted = false, closed = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (quoted) {
        if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
        else if (c === '"') { quoted = false; closed = true; }
        else field += c;
      } else if (c === ',' || c === '\n' || c === '\r') {
        row.push(field); field = ''; closed = false;
        if (c !== ',') {
          if (c === '\r' && text[i + 1] === '\n') i++;
          rows.push(row); row = [];
        }
      } else if (c === '"' && !field && !closed) quoted = true;
      else {
        if (closed || c === '"') throw Error('CSV 引号格式无效');
        field += c;
      }
    }
    if (quoted) throw Error('CSV 引号未闭合');
    if (field || row.length || closed) { row.push(field); rows.push(row); }
    const header = rows.shift();
    if (!header || new Set(header).size !== header.length ||
        [...identity, ...editable].some(k => !header.includes(k))) throw Error('CSV 表头不匹配');
    return rows.map(values => {
      if (values.length !== header.length) throw Error('CSV 列数不匹配');
      return Object.fromEntries(header.map((k, i) => [k, values[i]]));
    });
  }

  function validateRows(data, rows) {
    const expected = new Map(data.rows.map(r => [unitId(r), r]));
    if (rows.length !== expected.size) throw Error('评分单元数量不匹配');
    const next = {};
    for (const row of rows) {
      const original = expected.get(unitId(row));
      if (!original || identity.some(k => row[k] !== original[k])) throw Error('审核包、答案或 Gold 身份不匹配');
      if (Object.hasOwn(next, original.key)) throw Error('重复评分单元');
      if (editable.some(k => row[k] !== undefined && typeof row[k] !== 'string')) throw Error('审核字段类型无效');
      const statuses = row.item_kind === 'claim_role' ? ['', 'CRITICAL', 'ANCILLARY', 'STRUCTURAL', 'UNSURE'] :
        row.item_kind === 'gold_candidate' ? ['', 'APPROVE', 'REVISE', 'UNSURE'] : ['', 'PASS', 'PARTIAL', 'FAIL', 'UNSURE'];
      if (!['', 'agree', 'reject', 'custom'].includes(row.decision || '') ||
          !statuses.includes(row.custom_status || '') ||
          (row.decision === 'custom' && !row.custom_status)) throw Error('审核选择无效');
      next[original.key] = Object.fromEntries(editable.map(k => [k, row[k] || '']));
    }
    return next;
  }

  function toCSV(rows) {
    const fields = [...identity, ...editable];
    const quote = value => '"' + String(value ?? '').replaceAll('"', '""') + '"';
    return '\uFEFF' + [fields, ...rows.map(r => fields.map(k => r[k]))]
      .map(r => r.map(quote).join(',')).join('\r\n') + '\r\n';
  }
  const api = {parseCSV, validateRows, toCSV};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof document === 'undefined') return;
  root.ReviewDelta = api;
  for (const details of document.querySelectorAll('.lazy-section')) {
    details.addEventListener('toggle', () => {
      const frame = details.querySelector('iframe[data-src]');
      if (details.open && !frame.hasAttribute('src')) frame.src = frame.dataset.src;
    });
  }
  const data = JSON.parse(document.getElementById('review-data').textContent);
  const storage = 'citeweave-review-draft:' + data.receipt_sha256;
  const controls = [...document.querySelectorAll('.choice')];
  let choices = {};
  try {
    const saved = JSON.parse(localStorage.getItem(storage) || 'null');
    if (saved) choices = validateRows(data, saved);
  } catch (_) { /* Invalid local drafts never alter the receipt. */ }
  function restore() {
    for (const e of controls) {
      const row = choices[e.dataset.key] || {};
      for (const [selector, key] of [['.decision','decision'], ['.custom','custom_status'], ['.comment','comment']])
        e.querySelector(selector).value = row[key] || '';
    }
  }
  function currentRows() { return data.rows.map(r => ({...r, ...choices[r.key]})); }
  function save() {
    for (const e of controls) choices[e.dataset.key] = {...choices[e.dataset.key],
      decision:e.querySelector('.decision').value,
      custom_status:e.querySelector('.custom').value, comment:e.querySelector('.comment').value};
    try { localStorage.setItem(storage, JSON.stringify(currentRows())); } catch (_) { /* File mode may disable storage. */ }
    document.getElementById('saved').textContent = '仅本地草稿；没有正式 Human 导入';
  }
  function download(name, value, type) {
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([value], {type}));
    a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  restore();
  for (const e of controls) e.addEventListener('change', save);
  document.getElementById('export').onclick = () => {
    save(); download('review-decisions-draft.json', JSON.stringify({revision:'review-choice-draft-v1',
      receipt_sha256:data.receipt_sha256, formal_human_import:false, rows:currentRows()}, null, 2), 'application/json');
  };
  document.getElementById('export-csv').onclick = () => {
    save(); download('human-decisions-draft.csv', toCSV(currentRows()), 'text/csv;charset=utf-8');
  };
  document.getElementById('import').onchange = async event => {
    try {
      const file = event.target.files[0]; if (!file) return;
      const text = await file.text(); let rows;
      if (file.name.toLowerCase().endsWith('.csv')) rows = parseCSV(text);
      else {
        const draft = JSON.parse(text);
        if (draft.receipt_sha256 !== data.receipt_sha256 || draft.formal_human_import !== false ||
            !Array.isArray(draft.rows)) throw Error('审核包身份不匹配');
        rows = draft.rows;
      }
      const next = validateRows(data, rows); choices = next; restore(); save();
    } catch (error) { document.getElementById('saved').textContent = '导入拒绝：' + error.message; }
    event.target.value = '';
  };
  const articles = [...document.querySelectorAll('article')];
  function filter() {
    let shown = 0;
    for (const article of articles) {
      const visible = ['kind','status','quality','stage'].every(k =>
        !document.getElementById(k).value || article.dataset[k] === document.getElementById(k).value);
      article.classList.toggle('hidden', !visible); shown += visible;
    }
    document.getElementById('count').textContent = shown + '/' + articles.length;
  }
  for (const field of ['kind','status','quality','stage']) {
    const select = document.getElementById(field);
    for (const value of [...new Set(articles.map(a => a.dataset[field]))].sort()) {
      const option = document.createElement('option'); option.value = value; option.textContent = value; select.append(option);
    }
    select.onchange = filter;
  }
  filter();
})(typeof window !== 'undefined' ? window : globalThis);
