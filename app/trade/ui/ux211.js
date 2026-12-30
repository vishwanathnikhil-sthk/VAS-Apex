/* v2.11 screen behaviour that applies across the app:
   1. keyboard: ? (shortcuts anywhere), / (search), Ctrl+P (Print Preview), Enter in a row's last box (next row)
   2. registers: grey placeholder rows while loading, "nothing matches these filters" with Clear filters,
      and "could not read" with Try again
   3. checks beside the box as you leave it: GSTIN, HSN / SAC, quantity, rate (what was typed is never cleared)
   4. dates typed or picked, always shown as 07-Dec-2026 whatever the PC's regional settings
   5. Print Preview: the layout settings panel can be hidden (hidden by default on narrow windows) */

/* ================================================================== 1. keyboard */
const anyModalOpen = () => !!document.querySelector('.modal-bg:not(.hidden),#cmdk:not(.hidden)');
function showKeys() {
  const pick = ['#btnKeys', '#nameChip'].map(s => $(s)).find(b => b && b.offsetParent);
  const p = $('#keysPanel');
  if (pick) return togglePop(pick, p);
  togglePop(document.body, p);
}
function previewCurrent() {
  const btn = { editor: '#edPdf', raedit: '#raPreview', rcedit: '#rcPdf', orderview: '#ovPdf' }[S.view];
  const b = btn && $(btn);
  if (b && b.offsetParent && !b.disabled) return b.click();
  toast('Open a document to see its Print Preview');
}
document.addEventListener('keydown', e => {
  if (document.body.classList.contains('signing') || typeof me !== 'function' || !me()) return;
  const typing = e.target.closest && e.target.closest('input,textarea,select,[contenteditable]');
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'p') {
    e.preventDefault();
    if (!$('#pvModal').classList.contains('hidden')) return;     // already open
    if (!anyModalOpen()) previewCurrent();
    return;
  }
  if (typing || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === '?' && S.view !== 'editor' && !anyModalOpen()) { e.preventDefault(); showKeys(); }   // the editor's own handler covers it there
  if (e.key === '/' && !anyModalOpen()) { e.preventDefault(); openCmdk(); }
});
document.addEventListener('click', e => { if (e.target.closest('[data-nm="keys"]')) setTimeout(showKeys, 0); });

// Enter in the last box of a row: go to the next row's description; at the end of the table, add a row
$('#itemsTable').addEventListener('keydown', e => {
  if (e.key !== 'Enter' || e.altKey || e.ctrlKey || e.shiftKey || e.defaultPrevented) return;
  const el = e.target; if (el.tagName !== 'INPUT') return;
  const tr = el.closest('tbody tr[data-i]'); if (!tr || tr.classList.contains('sec')) return;
  if (document.body.classList.contains('ro-edit') || $('#view-editor').classList.contains('locked')) return;
  const boxes = $$('input[data-k],textarea[data-k]', tr).filter(x => x.offsetParent);
  if (boxes.at(-1) !== el) return;
  e.preventDefault();
  const i = +tr.dataset.i, rows = $$('#itemsTable tbody tr[data-i]'), pos = rows.indexOf(tr);
  for (let j = pos + 1; j < rows.length; j++) { const d = rows[j].querySelector('[data-k="desc"]'); if (d) { d.focus(); return; } }
  S.q.items.splice(i + 1, 0, blankItem()); setDirty(true); renderItems(); recalc();
  const n = $(`#itemsTable tbody tr[data-i="${i + 1}"] [data-k="desc"]`); if (n) n.focus();
});

/* ================================================================== 2. register states */
const REGSTATE = [
  { t: '#regTable', empty: '#regEmpty', data: () => S.rows, load: () => loadRegister(), api: n => n === 'list_quotes', noun: 'quotations',
    first: () => can('quote', 'E') ? 'No quotations yet. Click <b>New quotation</b> to create the first one, or press <kbd>Ctrl</kbd> <kbd>K</kbd> to find anything.' : 'No quotations yet.' },
  { t: '#oTable', empty: '#oEmpty', data: () => DD.orders, load: () => loadOrders(), api: n => n === 'list_orders', noun: 'sales orders',
    first: () => 'No sales orders yet. Create one from a won quotation (its <b>⋯</b> menu › <b>Create sales order</b>), import a customer PO, or click <b>New sales order</b>.' },
  { t: '#vqTable', empty: '#vqEmpty', data: () => PU.vqs, load: () => loadVqs(), api: (n, a) => n === 'list_vendor_docs' && a[0] === 'vendor_quote', noun: 'vendor RFQs or quotes',
    first: () => !can('vq', 'E') ? 'No vendor RFQs or quotes yet.' : 'No vendor RFQs or quotes yet. Click <b>From sales order…</b> to ask vendors for prices of its lines, or <b>New vendor RFQ</b> to record one.' },
  { t: '#poTable', empty: '#poEmpty', data: () => PU.pos, load: () => loadPos(), api: (n, a) => n === 'list_vendor_docs' && a[0] === 'vendor_po', noun: 'vendor POs',
    first: () => 'No vendor POs yet. Raise one from a sales order, from a vendor quote, or from the comparison of vendor quotes.' },
  { t: '#bTable', empty: '#bEmpty', data: () => BL.rows, load: () => loadBills(), api: (n, a) => n === 'list_bills' && a[0] === BL.kind && S.view === 'bills', noun: 'documents',
    first: null },
];
const colsOf = t => Math.max(1, $$(t + ' thead th').length);
function skeletonRows(R) {
  const tb = $(R.t + ' tbody'); if (!tb || tb.querySelector('tr[data-id]')) return;
  const n = colsOf(R.t);
  tb.innerHTML = Array.from({ length: 6 }, () => `<tr class="skel" aria-hidden="true">${'<td><span class="skbar"></span></td>'.repeat(n)}</tr>`).join('');
  tb.closest('table').setAttribute('aria-busy', 'true');
  const em = $(R.empty); if (em) em.classList.add('hidden');
}
function errorRow(R) {
  const tb = $(R.t + ' tbody'); if (!tb) return;
  tb.closest('table').removeAttribute('aria-busy');
  if (tb.querySelector('tr[data-id]')) return;                     // keep what was already showing
  tb.innerHTML = `<tr class="staterow"><td colspan="${colsOf(R.t)}"><div class="state err" role="alert">${icon('warn')}<div><b>Could not read the ${R.noun}.</b>
    <div class="small muted">The main PC may be off, or this PC may have lost the office network. Check both, then try again.</div></div>
    <button class="btn sm" data-retry="${R.t}">Try again</button></div></td></tr>`;
  const em = $(R.empty); if (em) em.classList.add('hidden');
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-retry]'); if (!b) return;
  const R = REGSTATE.find(x => x.t === b.dataset.retry); if (R) { $(R.t + ' tbody').innerHTML = ''; R.load(); }
});
CALL_WATCHERS.push((name, args) => {        // a register being read shows skeleton rows, and a clear row if it fails
  const R = REGSTATE.find(x => x.api(name, args));
  if (!R) return null;
  skeletonRows(R);
  return {
    fail: () => errorRow(R),
    done: () => setTimeout(() => { const tb = $(R.t + ' tbody'); if (!tb) return; tb.closest('table').removeAttribute('aria-busy'); $$('tr.skel', tb).forEach(x => x.remove()); }, 0),
  };
});
function clearFilters(R) {
  const card = $(R.t).closest('.card'), view = $(R.t).closest('.view');
  const box = (card && card.querySelector('.row')) || view;
  $$('input[type=text],input[type=search]', box).forEach(i => { if (i.value) { i.value = ''; i.dispatchEvent(new Event('input', { bubbles: true })); } });
  $$('select', box).forEach(s => { if (s.value && [...s.options].some(o => o.value === '')) { s.value = ''; s.dispatchEvent(new Event('change', { bubbles: true })); } });
  if (typeof REGF !== 'undefined') REGF.expiring = false;
  const st = card && card.querySelector('.fchips .fchip[data-v=""]'); if (st) st.click();
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-clearf]'); if (!b) return;
  const R = REGSTATE.find(x => x.t === b.dataset.clearf); if (R) clearFilters(R);
});
function paintEmpty(R) {
  const em = $(R.empty); if (!em || em.classList.contains('hidden')) return;
  const all = R.data() || [];
  let html;
  if (all.length) html = `<div class="state">${icon('search')}<div><b>No ${R.noun} match these filters.</b><div class="small muted">Change the search, year or status above, or clear them to see everything.</div></div><button class="btn sm" data-clearf="${R.t}">Clear filters</button></div>`;
  else if (R.first) html = `<div class="state first">${icon('doc')}<div>${R.first()}</div></div>`;
  else return;   // billing sets its own first-use text per document type
  if (em.dataset.painted !== html) { em.dataset.painted = html; em.innerHTML = html; }
}
for (const R of REGSTATE) {
  const em = $(R.empty); if (!em) continue;
  new MutationObserver(() => { if (em.innerHTML !== em.dataset.painted || !em.classList.contains('hidden')) paintEmpty(R); })
    .observe(em, { attributes: true, attributeFilter: ['class'], childList: true });
}

/* ================================================================== 3. checks beside the box */
const GST_CH = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
function gstinProblem(g) {
  g = (g || '').trim().toUpperCase(); if (!g) return '';
  if (g.length !== 15) return `A GSTIN has 15 characters; this has ${g.length}.`;
  if (!/^\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]$/.test(g)) return 'Not in the GSTIN pattern: 2-digit state code, 10-character PAN, entity number, Z, check character.';
  const st = +g.slice(0, 2); if (st < 1 || (st > 38 && st !== 97 && st !== 99)) return `${g.slice(0, 2)} is not a state code.`;
  let sum = 0;
  for (let i = 0; i < 14; i++) { const p = GST_CH.indexOf(g[i]) * (i % 2 ? 2 : 1); sum += Math.floor(p / 36) + (p % 36); }
  const chk = GST_CH[(36 - (sum % 36)) % 36];
  return chk === g[14] ? '' : `The last character should be ${chk}: check the number for a typing mistake.`;
}
const gstRates = () => ((S.init && S.init.app && S.init.app.gst_rates) || []).map(Number);
function paintGstList() { const dl = $('#gstRateList'); if (dl) { const h = gstRates().map(r => `<option value="${r}">`).join(''); if (dl.innerHTML !== h) dl.innerHTML = h; } }
const numOf = v => Number(String(v ?? '').replace(/[,\s₹]/g, ''));
const CHECKS = {
  gstin: v => gstinProblem(v),
  hsn: v => { v = String(v || '').trim(); if (!v) return ''; if (!/^\d+$/.test(v)) return 'HSN / SAC codes are digits only.'; return [4, 6, 8].includes(v.length) ? '' : `Use 4, 6 or 8 digits (this has ${v.length}).`; },
  qty: v => { if (String(v ?? '').trim() === '') return ''; const n = numOf(v); return !isFinite(n) ? 'Quantity must be a number.' : n <= 0 ? 'Quantity must be more than 0.' : ''; },
  gst_pct: v => {
    if (String(v ?? '').trim() === '') return '';
    const n = numOf(v), list = gstRates();
    if (!isFinite(n)) return 'GST % must be a number.';
    if (list.length && !list.includes(n)) return [12, 28].includes(n) ? `${n}% is no longer a GST rate (merged into 5% / 18% / 40% from 22-Sep-2025). Check the rate.` : `${n}% is not one of the GST rates in Settings (${list.join(', ')}).`;
    return '';
  },
  rate: v => { if (String(v ?? '').trim() === '') return ''; const n = numOf(v); return !isFinite(n) ? 'Rate must be a number (commas are fine).' : n < 0 ? 'Rate cannot be negative.' : ''; },
};
function checkKind(el) {
  if (!el || el.tagName !== 'INPUT') return null;
  const k = el.dataset.k || el.dataset.mf || '';
  if (/gstin$/i.test(el.id) || k === 'gstin') return 'gstin';
  if (k === 'hsn' || /_hsn$/.test(el.id)) return 'hsn';
  if (el.closest('#itemsTable') && (k === 'qty' || k === 'rate' || k === 'gst_pct')) return k;
  if (el.closest('#itemsTable') && k === 'inst_rate') return 'rate';
  return null;
}
function fieldCheck(el) {
  const kind = checkKind(el); if (!kind) return;
  const msg = CHECKS[kind](el.value);
  if (el.closest('#itemsTable')) {                     // in the table: a small note under the box, red outline
    const td = el.closest('td'); let n = td.querySelector(':scope > .ferr');
    el.classList.toggle('bad', !!msg);
    if (!msg) { if (n) n.remove(); el.removeAttribute('aria-invalid'); el.removeAttribute('aria-describedby'); return; }
    if (!n) { n = document.createElement('span'); n.className = 'ferr cellerr'; n.id = 'ce-' + Math.random().toString(36).slice(2); n.setAttribute('role', 'alert'); td.appendChild(n); }
    n.textContent = msg; el.setAttribute('aria-invalid', 'true'); el.setAttribute('aria-describedby', n.id);
    return;
  }
  el.classList.toggle('bad', !!msg);
  fieldError(el, msg);
  const side = el.id === 'c_gstin' ? $('#gstinMsg') : el.id === 's_gstin' ? $('#s_gstinMsg') : null;
  if (side && msg) side.textContent = '';
}
document.addEventListener('focusout', e => fieldCheck(e.target), true);
document.addEventListener('input', e => {                 // once wrong, the note goes as soon as it is right
  const el = e.target; if (el.getAttribute && el.getAttribute('aria-invalid') === 'true' && checkKind(el) && !CHECKS[checkKind(el)](el.value)) fieldCheck(el);
}, true);
onHook('items:after', () => {
  paintGstList();
  $$('#itemsTable input[data-k="gst_pct"]').forEach(el => el.setAttribute('list', 'gstRateList'));
  $$('#itemsTable input[data-k="hsn"],#itemsTable input[data-k="qty"],#itemsTable input[data-k="rate"],#itemsTable input[data-k="gst_pct"]').forEach(el => { if (el.value) fieldCheck(el); });
});

/* ================================================================== 4. dates: 07-Dec-2026 everywhere */
const NATIVE_VALUE = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
const MON3 = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
function isoOk(y, m, d) {
  if (y < 100) y += 2000;
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d || y < 1990 || y > 2100) return '';
  return `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}
function parseDate(t) {
  t = String(t || '').trim().toLowerCase(); if (!t) return '';
  if (t === 't' || t === 'today') return todayISO();
  let m;
  if ((m = t.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/))) return isoOk(+m[1], +m[2], +m[3]);
  if ((m = t.match(/^(\d{1,2})[\s\-./]*([a-z]{3,9})[\s\-./,]*(\d{2}|\d{4})?$/))) {
    const mi = MON3.indexOf(m[2].slice(0, 3)); if (mi < 0) return '';
    return isoOk(m[3] ? +m[3] : +todayISO().slice(0, 4), mi + 1, +m[1]);
  }
  if ((m = t.match(/^(\d{1,2})[\-./](\d{1,2})[\-./](\d{2}|\d{4})$/))) return isoOk(+m[3], +m[2], +m[1]);   // day first, as in India
  if ((m = t.match(/^(\d{1,2})[\-./](\d{1,2})$/))) return isoOk(+todayISO().slice(0, 4), +m[2], +m[1]);
  if ((m = t.match(/^(\d{2})(\d{2})(\d{4}|\d{2})$/))) return isoOk(+m[3], +m[2], +m[1]);
  return '';
}
function upgradeDate(inp) {
  if (inp.dataset.dfield) return;
  const iso = NATIVE_VALUE.get.call(inp);
  inp.type = 'text'; inp.dataset.dfield = '1'; inp.classList.add('dfield');
  inp.setAttribute('placeholder', inp.getAttribute('placeholder') || 'DD-Mon-YYYY');
  inp.setAttribute('autocomplete', 'off'); inp.setAttribute('spellcheck', 'false');
  if (!inp.title) inp.title = 'Enter a date (7 Dec, 07-12-2026, 07-Dec-2026, t for today) or select one';
  Object.defineProperty(inp, 'value', {
    configurable: true,
    get() { const raw = NATIVE_VALUE.get.call(this); return parseDate(raw) || ''; },
    set(v) { const p = parseDate(v); NATIVE_VALUE.set.call(this, p ? dfmt(p) : (v || '')); },
  });
  if (iso) inp.value = iso;
  const wrap = document.createElement('span'); wrap.className = 'dwrap';
  inp.replaceWith(wrap); wrap.appendChild(inp);
  const pick = document.createElement('input'); pick.type = 'date'; pick.tabIndex = -1; pick.className = 'dpick'; pick.setAttribute('aria-hidden', 'true');
  const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'dbtn'; btn.tabIndex = -1; btn.setAttribute('aria-label', 'Select a date'); btn.title = 'Select a date';
  btn.innerHTML = '<svg class="uic" viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5.5" width="16" height="14" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/></svg>';
  wrap.append(btn, pick);
  btn.onclick = () => {
    if (inp.disabled || inp.readOnly) return;
    NATIVE_VALUE.set.call(pick, inp.value || todayISO());
    if (inp.min) pick.min = inp.min; if (inp.max) pick.max = inp.max;
    try { pick.showPicker(); } catch (e) { uiErr(e, 'ux211.onclick'); pick.focus(); pick.click(); }
  };
  pick.addEventListener('change', () => {
    const v = NATIVE_VALUE.get.call(pick); if (!v) return;
    inp.value = v; inp.dispatchEvent(new Event('input', { bubbles: true })); inp.dispatchEvent(new Event('change', { bubbles: true })); inp.focus();
  });
  inp.addEventListener('blur', () => {
    const raw = NATIVE_VALUE.get.call(inp), p = parseDate(raw);
    if (p) { if (raw !== dfmt(p)) { NATIVE_VALUE.set.call(inp, dfmt(p)); } fieldError(inp, ''); inp.classList.remove('bad'); }
    else if (raw.trim()) { inp.classList.add('bad'); fieldError(inp, 'Not a date. Enter it like 07-Dec-2026 or 7/12/2026, or use the calendar.'); }
    else { fieldError(inp, ''); inp.classList.remove('bad'); }
  });
  // disabled / read-only follow the box
  new MutationObserver(() => { btn.disabled = inp.disabled || inp.readOnly; }).observe(inp, { attributes: true, attributeFilter: ['disabled', 'readonly'] });
  btn.disabled = inp.disabled || inp.readOnly;
  inp.addEventListener('keydown', e => { if (e.altKey && e.key === 'ArrowDown') { e.preventDefault(); btn.click(); } });      // the calendar from the keyboard, as in a list
}
const upgradeDates = root => { if (root.matches && root.matches('input[type=date]:not(.dpick)')) upgradeDate(root); root.querySelectorAll && root.querySelectorAll('input[type=date]:not(.dpick)').forEach(upgradeDate); };
upgradeDates(document.body);
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => { if (n.nodeType === 1) upgradeDates(n); }))).observe(document.body, { childList: true, subtree: true });
// dialogs read their date boxes synchronously right after building them: upgrade before they read
onHook('dialog:open', () => upgradeDates($('#dlgBody')));

/* ================================================================== 5. Print Preview: layout panel can be hidden */
const PVS = { open: innerWidth >= 1000 };
function paintPvSide() {
  const m = $('#pvModal'), has = m.classList.contains('withside') || m.classList.contains('sidecollapsed');
  $('#pvSideBtn').classList.toggle('hidden', !has);
  if (!has) return;
  m.classList.toggle('withside', PVS.open); m.classList.toggle('sidecollapsed', !PVS.open);
  $('#pvSide').classList.toggle('hidden', !PVS.open);
  $('#pvSideBtn').setAttribute('aria-expanded', String(PVS.open));
  $('#pvSideBtn').classList.toggle('on', PVS.open);
}
$('#pvSideBtn').onclick = () => { PVS.open = !PVS.open; paintPvSide(); };
function fitNarrow() { const z = $('#pvZoom'); if (innerWidth < 1100 && z && z.value === '1' && !z.dataset.userset) { z.value = 'fit'; z.dispatchEvent(new Event('change', { bubbles: true })); } }
$('#pvZoom').addEventListener('change', e => { if (e.isTrusted) e.target.dataset.userset = '1'; });
// these run before the layout panel's own (studio.js) steps, as they did when they wrapped them
onHook('preview:before', () => { if (innerWidth < 1000) PVS.open = false; fitNarrow(); $('#pvModal').classList.remove('sidecollapsed'); }, { first: true });
onHook('preview:after', paintPvSide);
onHook('previewdoc:before', () => { $('#pvModal').classList.remove('sidecollapsed'); fitNarrow(); }, { first: true });
onHook('previewdoc:after', paintPvSide);

/* reports: Enter in the search box runs the report */
$('#rpCust').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('#rpRun').click(); } });

/* reports: before a report is run, say what to do instead of an empty box */
function reportHint() {
  if (S.view !== 'reports') return;
  const tb = $('#repTable tbody'); if (!tb || $('#repTable thead').children.length || tb.children.length) return;
  tb.innerHTML = `<tr class="staterow"><td><div class="state first">${icon('doc')}<div><b>Select a report</b> from the bar at the top, choose the period, then click <b>Run report</b>.<div class="small muted">Excel and CSV download the report that is showing.</div></div></div></td></tr>`;
}
onHook('nav:rendered', () => setTimeout(reportHint, 0));

/* v2.12: "unsaved changes" shows as a dot on the Save button instead of its own line in the page head */
for (const [flag, btn] of [['#edDirty', '#edSave'], ['#raDirty', '#raSave'], ['#rcDirty', '#rcSave']]) {
  const f = $(flag), b = $(btn); if (!f || !b) continue;
  const paint = () => {
    const on = !f.classList.contains('hidden');
    b.classList.toggle('unsaved', on);
    b.setAttribute('aria-label', on ? 'Save (unsaved changes)' : 'Save');
    b.title = on ? 'Unsaved changes: click or press Ctrl+S to save' : 'Save (Ctrl+S)';
  };
  new MutationObserver(paint).observe(f, { attributes: true, attributeFilter: ['class'] }); paint();
}
