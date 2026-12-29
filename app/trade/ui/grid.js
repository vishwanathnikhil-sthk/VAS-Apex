/* Line items (v2.10): drag to reorder, right-click and Shift+F10 row menu, type-ahead for products and HSN codes,
   add rows at the end of the table, and the Tools / Columns / Shortcuts controls of the Line Items card. */

/* ------------------------------------------------------------------ popovers (panels with their own controls) */
const POP = { el: null, btn: null, t: 0 };
function closePop(refocus = true) {
  if (!POP.el) return;
  POP.el.classList.add('hidden'); if (POP.btn) { POP.btn.setAttribute('aria-expanded', 'false'); if (refocus) POP.btn.focus(); }
  POP.el = POP.btn = null;
}
function togglePop(btn, el) {
  if (POP.el === el) return closePop();
  closePop(false); closeMenu(false);
  el.classList.remove('hidden'); POP.el = el; POP.btn = btn; POP.t = Date.now(); btn.setAttribute('aria-expanded', 'true');
  const r = btn.getBoundingClientRect(), W = el.offsetWidth, H = el.offsetHeight;
  let x = Math.min(r.right - W, innerWidth - W - 8), y = r.bottom + 6;
  if (y + H > innerHeight - 8) y = Math.max(8, r.top - H - 6);
  Object.assign(el.style, { left: Math.max(8, x) + 'px', top: y + 'px' });
  const f = el.querySelector('input,button,select'); if (f) f.focus({ preventScroll: true });
}
document.addEventListener('mousedown', e => { if (POP.el && !POP.el.contains(e.target) && !POP.btn.contains(e.target)) closePop(false); }, true);
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && POP.el) { e.preventDefault(); closePop(); }
  if (e.key === 'Tab' && POP.el && POP.el.contains(e.target)) {          // keep Tab inside the open panel
    const f = $$('input:not([disabled]),button:not([disabled]),select:not([disabled])', POP.el).filter(x => x.offsetParent);
    if (f.length && e.shiftKey && e.target === f[0]) { e.preventDefault(); f.at(-1).focus(); }
    else if (f.length && !e.shiftKey && e.target === f.at(-1)) { e.preventDefault(); f[0].focus(); }
  }
  if (e.key === '?' && !e.target.closest('input,textarea,select,[contenteditable]') && S.view === 'editor') { e.preventDefault(); togglePop($('#btnKeys'), $('#keysPanel')); }
});
document.addEventListener('scroll', e => { if (POP.el && !POP.el.contains(e.target) && Date.now() - POP.t > 400) closePop(false); }, true);
$('#btnCols').onclick = () => togglePop($('#btnCols'), $('#colPanel'));
$('#btnKeys').onclick = () => togglePop($('#btnKeys'), $('#keysPanel'));
$('#btnTools').onclick = () => popMenu($('#btnTools'), [
  { label: 'Clean text', icon: 'broom', hint: 'Tidy text pasted from Excel / Word: odd spaces, invisible characters, bullets', act: () => $('#btnClean').click() },
  { label: 'Auto HSN', icon: 'bolt', hint: 'Fill blank HSN / SAC codes from earlier quotations and the HSN master', act: () => $('#btnHsn').click() },
  '-',
  { label: S.compact ? 'Show full descriptions' : 'Compact rows', icon: 'rows', hint: 'Long descriptions as 3 lines / full', act: () => $('#btnCompact').click() },
], { alignRight: true });

/* ------------------------------------------------------------------ add rows at the end of the table */
$('#itemsTable').addEventListener('click', e => {
  const b = e.target.closest('[data-add]'); if (!b) return;
  (b.dataset.add === 'item' ? $('#btnAddItem') : $('#btnAddSec')).click();
  setTimeout(() => { const r = $$('#itemsTable tbody tr[data-i]').at(-1); const t = r && r.querySelector('[data-k="desc"]'); if (t) t.focus(); }, 0);
});

/* ------------------------------------------------------------------ right-click: our menu on the row number, amount and handle;
   the normal Cut / Copy / Paste menu stays inside the text boxes */
$('#itemsTable').addEventListener('contextmenu', e => {
  const tr = e.target.closest('tbody tr[data-i]'); if (!tr || e.target.closest('input,textarea')) return;
  if (document.body.classList.contains('ro-edit') || $('#view-editor').classList.contains('locked')) return;
  e.preventDefault(); rowMenu(+tr.dataset.i, { x: e.clientX, y: e.clientY });
});

/* ------------------------------------------------------------------ drag a row by its handle */
let DRAG = null;
$('#itemsTable').addEventListener('dragstart', e => {
  const g = e.target.closest('.rowgrip'); if (!g) return;
  const tr = g.closest('tr'); DRAG = +tr.dataset.i; tr.classList.add('dragging');
  e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', String(DRAG));
  e.dataTransfer.setDragImage(tr, 20, 20);
});
$('#itemsTable').addEventListener('dragover', e => {
  if (DRAG === null) return;
  const tr = e.target.closest('tbody tr[data-i]'); if (!tr) return;
  e.preventDefault();
  const r = tr.getBoundingClientRect(), after = e.clientY > r.top + r.height / 2;
  $$('#itemsTable tr.dropb, #itemsTable tr.dropa').forEach(x => x.classList.remove('dropb', 'dropa'));
  tr.classList.add(after ? 'dropa' : 'dropb');
});
$('#itemsTable').addEventListener('drop', e => {
  if (DRAG === null) return;
  const tr = e.target.closest('tbody tr[data-i]'); if (!tr) return;
  e.preventDefault();
  let to = +tr.dataset.i + (tr.classList.contains('dropa') ? 1 : 0);
  const it = S.q.items.splice(DRAG, 1)[0]; if (to > DRAG) to--;
  S.q.items.splice(to, 0, it); DRAG = null;
  setDirty(true); renderItems(); recalc();
});
$('#itemsTable').addEventListener('dragend', () => { DRAG = null; $$('#itemsTable tr.dragging, #itemsTable tr.dropb, #itemsTable tr.dropa').forEach(x => x.classList.remove('dragging', 'dropb', 'dropa')); });

/* ------------------------------------------------------------------ type-ahead (one combobox for products and HSN codes) */
const TA = { box: null, el: null, rows: [], at: -1, seq: 0 };
function taClose() { if (TA.box) TA.box.remove(); if (TA.el) { TA.el.setAttribute('aria-expanded', 'false'); TA.el.removeAttribute('aria-activedescendant'); } TA.box = TA.el = null; TA.rows = []; TA.at = -1; }
function taShow(el, rows, render, pick) {
  taClose(); if (!rows.length) return;
  const box = document.createElement('div'); box.className = 'tabox'; box.id = 'taList'; box.setAttribute('role', 'listbox');
  box.innerHTML = rows.map((r, k) => `<div class="taopt" role="option" id="ta${k}" data-k="${k}">${render(r)}</div>`).join('');
  document.body.appendChild(box);
  const b = el.getBoundingClientRect();
  Object.assign(box.style, { left: Math.min(b.left, innerWidth - box.offsetWidth - 8) + 'px', top: (b.bottom + 4 + box.offsetHeight > innerHeight ? b.top - box.offsetHeight - 4 : b.bottom + 4) + 'px' });
  Object.assign(TA, { box, el, rows, pick, at: -1 });
  el.setAttribute('aria-expanded', 'true'); el.setAttribute('aria-controls', 'taList');
  box.addEventListener('mousedown', e => { const o = e.target.closest('[data-k]'); if (o) { e.preventDefault(); taPick(+o.dataset.k); } });
}
function taMove(d) {
  if (!TA.box) return; TA.at = (TA.at + d + TA.rows.length) % TA.rows.length;
  $$('.taopt', TA.box).forEach((o, k) => o.setAttribute('aria-selected', k === TA.at));
  TA.el.setAttribute('aria-activedescendant', 'ta' + TA.at);
  const o = $('#ta' + TA.at); if (o) o.scrollIntoView({ block: 'nearest' });
}
function taPick(k) { const r = TA.rows[k], f = TA.pick, el = TA.el; taClose(); if (r && f) f(r, el); }
const taFetch = debounce(async (el, kind, q, seq) => {
  let rows = [];
  try {
    if (kind === 'desc') rows = (await call('product_search', q, 8)) || [];
    else { const r = await call('hsn_search', q, 8, false); rows = [...(r.team || []), ...(r.history || []), ...(r.official || [])].slice(0, 8); }
  } catch (e) { uiErr(e, 'grid.taPick'); return; }
  if (seq !== TA.seq || document.activeElement !== el) return;
  const i = +el.closest('tr').dataset.i;
  if (kind === 'desc') taShow(el, rows, r => `<b>${esc(r.desc)}</b><span class="tam">${esc([r.make, r.model].filter(Boolean).join(' · '))}${r.hsn ? ` · HSN ${esc(r.hsn)}` : ''}${r.last_sell ? ` · last ${money(r.last_sell.rate)}` : ''}</span>`,
    r => fillRowFromProduct(i, r));
  else taShow(el, rows, r => `<b class="code">${esc(r.code)}</b> <span class="tam">${esc((r.desc || '').slice(0, 90))}</span>`, r => {
    const row = S.q.items[i]; row.hsn = r.code; row.hsn_suggested = false; delete row.hsn_reason;
    setDirty(true); renderItems(); recalc();
    const n = $(`#itemsTable tbody tr[data-i="${i}"] [data-k="hsn"]`); if (n) n.focus();
  });
}, 220);
$('#itemsTable').addEventListener('input', e => {
  const el = e.target, k = el.dataset && el.dataset.k; if (k !== 'desc' && k !== 'hsn') return;
  const tr = el.closest('tbody tr[data-i]'); if (!tr || tr.classList.contains('sec')) return;
  const it = S.q.items[+tr.dataset.i], v = el.value.trim();
  // products: only while the first line of a new row is being typed; HSN: 2+ characters
  const ok = k === 'hsn' ? v.length >= 2 : (v.length >= 3 && v.length <= 60 && !v.includes('\n') && !it.rate && !it.model);
  if (!ok) { taClose(); return; }
  TA.seq++; taFetch(el, k, v, TA.seq);
});
$('#itemsTable').addEventListener('keydown', e => {
  if (!TA.box || e.target !== TA.el) return;
  if (e.key === 'ArrowDown' && !e.altKey) { e.preventDefault(); e.stopImmediatePropagation(); taMove(1); }
  else if (e.key === 'ArrowUp' && !e.altKey) { e.preventDefault(); e.stopImmediatePropagation(); taMove(-1); }
  else if (e.key === 'Enter' && TA.at >= 0 && !e.altKey) { e.preventDefault(); e.stopImmediatePropagation(); taPick(TA.at); }
  else if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); taClose(); }
}, true);
$('#itemsTable').addEventListener('focusout', () => setTimeout(() => { if (TA.el && document.activeElement !== TA.el) taClose(); }, 120));
document.addEventListener('scroll', e => { if (TA.box && !TA.box.contains(e.target)) taClose(); }, true);
