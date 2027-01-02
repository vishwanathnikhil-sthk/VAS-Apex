/* Apex – front end (vanilla JS, fully offline). docs.js adds Sales Orders, Masters and Number Series. */
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const INR = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const money = v => { const n = Number(v || 0); return INR.format(Number.isFinite(n) ? (n || 0) : 0); };   // never prints NaN (v3.0.0)
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const dfmt = d => { if (!d) return ''; const x = /^(\d{4})-(0[1-9]|1[0-2])-(\d\d)/.exec(String(d)); return x ? `${x[3]}-${MON[+x[2] - 1]}-${x[1]}` : esc(String(d).slice(0, 20)); };
const dtfmt = d => d ? dfmt(String(d)) + (/^\d{4}-\d\d-\d\d[T ]\d\d:\d\d/.test(String(d)) ? ' ' + String(d).slice(11, 16) : '') : '';
const todayISO = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); };
const addDays = (iso, n) => { if (!/^\d{4}-\d\d-\d\d/.test(iso || '')) return ''; const d = new Date(String(iso).slice(0, 10) + 'T00:00:00'); d.setDate(d.getDate() + Number(n || 0)); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); };
const clone = o => JSON.parse(JSON.stringify(o));
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

/* ------------------------------------------------------------------ API bridge */
const SAVING = new Map();      // what is being changed now: a second press on Save, Issue or Cancel gets the answer of the first, so it is done once
const CHANGES = /^(save|issue|amend|cancel|create|duplicate|revise|record|set|update|delete|approve|reject|release|add|attach|remove|restore|extend|resolve|handoff|bank|import_apply|master_import_apply|project_save|lead_to|tender_to)(_|$)/;
async function api(name, ...args) {
  const body = JSON.stringify(args), key = name + body;
  if (!CHANGES.test(name)) return _api(name, body);
  if (!SAVING.has(key)) SAVING.set(key, _api(name, body).finally(() => SAVING.delete(key)));
  return SAVING.get(key);
}
async function _api(name, body) {
  let r;
  try {
    r = await fetch('/api/' + name, { method: 'POST', headers: { 'X-CSRF': window.__TOKEN || '', 'Content-Type': 'application/json' }, body });
  } catch { return { ok: false, error: 'The main PC did not answer, so nothing was saved. Your entries are still here. Try again in a minute.' }; }
  if (r.status === 401) { location.href = '/sign-in'; return { ok: false, error: 'You were signed out.' }; }
  let d;
  try { d = await r.json(); } catch { return { ok: false, error: 'The main PC sent an answer that could not be read. Try again.' }; }
  if (!r.ok) return { ok: false, error: d.error || 'The main PC could not do this. Try again.' };
  if (d.files && window.apexFiles) window.apexFiles(d.files);
  if (d.note) setTimeout(() => toast(d.note, !d.ok), 50);
  return d;
}
// an API refusal has already been shown as a message: it needs no second, "uncaught" report (v3.0.0)
// browser mode: the session token comes as a <meta> tag (the Content-Security-Policy runs no inline script)
window.__TOKEN = window.__TOKEN || (document.querySelector('meta[name="apex-token"]') || {}).content || '';
window.addEventListener('unhandledrejection', ev => { if (ev.reason && ev.reason.resp) ev.preventDefault(); });
/* v5.2.2: no error is dropped silently. A failed call() has already shown its message on screen; anything else (a
   browser storage limit, an unexpected script error) is noted here and in the browser console for support. */
const UI_ERRORS = [];
function uiErr(e, where) {
  UI_ERRORS.push({ at: new Date().toISOString(), where, msg: String((e && e.message) || e).slice(0, 300), shown: !!(e && e.resp) });
  if (UI_ERRORS.length > 50) UI_ERRORS.shift();
  if (!(e && e.resp)) console.warn('Apex:', where, e);
}
async function call(name, ...args) {
  const w = CALL_WATCHERS.map(f => f(name, args)).filter(Boolean);
  try {
    return await _call(name, ...args);
  } catch (e) { w.forEach(x => x.fail && x.fail(e)); throw e; } finally { w.forEach(x => x.done && x.done()); }
}
async function _call(name, ...args) {
  const r = await api(name, ...args);
  if (r && !r.ok && String(r.error || '').startsWith('SIGNED_OUT:')) {
    r.error = r.error.slice(11);
    if (typeof showSignIn === 'function') { S.init.auth = Object.assign(S.init.auth || {}, { signed_in: false, me: null, remembered: false }); showSignIn('signin'); }
  }
  if (!r || !r.ok) { const e = new Error(r ? r.error : 'No response'); e.resp = r; if (!(r && r.conflict)) toast(e.message, true); throw e; }
  return r.data;
}
function toast(msg, err = false, ms = 3800) {
  $$('.toast').forEach(x => x.remove());
  const t = document.createElement('div'); t.className = 'toast' + (err ? ' err' : ''); t.textContent = msg; t.setAttribute('role', err ? 'alert' : 'status'); t.setAttribute('aria-live', err ? 'assertive' : 'polite');
  document.body.appendChild(t); setTimeout(() => t.remove(), err ? 7000 : ms);
}
let _dlgOpen = null;          // the answer function of the dialog on screen
function dialog(...a) { const p = _dialog(...a); runHooks('dialog:open'); return p; }
function _dialog(title, html, buttons = [{ label: 'OK', cls: 'primary', value: true }], opts = {}) {
  $('#dlg .modal').classList.toggle('small', !opts.wide);
  if (_dlgOpen) { const prev = _dlgOpen; _dlgOpen = null; prev(undefined); }   // a dialog replaced by another counts as cancelled
  return new Promise(res0 => {
    const res = v => { if (_dlgOpen === res) _dlgOpen = null; res0(v); };
    _dlgOpen = res;
    $('#dlgTitle').textContent = tc(title); $('#dlgBody').innerHTML = html; const f = $('#dlgFoot'); f.innerHTML = '';
    buttons.forEach(b => { const btn = document.createElement('button'); btn.className = 'btn ' + (b.cls || ''); btn.textContent = b.label;
      btn.onclick = () => { const inp = $('#dlgBody input,#dlgBody textarea'); const v = typeof b.value === 'function' ? b.value() : b.value; $('#dlg').classList.add('hidden'); res(b.value === '__input' ? (inp ? inp.value : '') : v); }; f.appendChild(btn); });
    $('#dlg').classList.remove('hidden'); const inp = $('#dlgBody input'); if (inp) setTimeout(() => inp.focus(), 50);
  });
}
/* answers the dialog on screen from inside it, as its buttons do */
function closeDialog(v) { $('#dlg').classList.add('hidden'); if (_dlgOpen) _dlgOpen(v); }
const confirmDlg = (title, msg, ok = 'OK', cls = 'primary') => dialog(title, `<p>${msg}</p>`, [{ label: 'Cancel', value: false }, { label: ok, cls, value: true }]);
const promptDlg = (title, label, val = '') => dialog(title, `<label class="f">${esc(label)}<input type="text" value="${esc(val)}"></label>`, [{ label: 'Cancel', value: null }, { label: 'OK', cls: 'primary', value: '__input' }]);
const readFileB64 = file => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });

/* ------------------------------------------------------------------ state */
const S = { init: null, rows: [], issues: [], customers: [], q: null, ver: 0, dirty: false, calc: null, view: 'register', imp: null, impResult: null, kind: 'quote', stash: {} };
/* v5.2.3: explicit hooks instead of re-defining functions. A layer adds to a step with onHook(step, fn); the step's
   own code runs runHooks(step) at a fixed point, so nothing wraps anything. Steps (in the order of the script tags):
   'editor:loaded', 'recalc:after', 'bill:header', 'orderview:rendered', 'nav:rendered', 'items:before', 'items:after',
   'dialog:open', 'preview:before' (may be async), 'preview:after', 'previewdoc:before', 'previewdoc:after';
   CALL_WATCHERS see every call() to the program. {first: true} puts a hook before the ones already added. */
const HOOKS = {};
function onHook(step, fn, opts = {}) { const l = HOOKS[step] = HOOKS[step] || []; if (opts.first) l.unshift(fn); else l.push(fn); }
function runHooks(step, ...a) { for (const f of HOOKS[step] || []) f(...a); }
async function runHooksAsync(step, ...a) { for (const f of HOOKS[step] || []) await f(...a); }
const CALL_WATCHERS = [];   // fn(name, args) -> null or { fail(e), done() }
window.afterEditorLoad = () => runHooks('editor:loaded');
window.afterRecalc = () => runHooks('recalc:after');
const VIEW_HOOKS = {};      // view name -> function run when the view opens (docs.js)
/* v5.2.1: explicit registration instead of wrapping functions. A layer adds the area a page belongs to
   (TAB_AREAS[page] = 'letter') and a check run before leaving the page on screen (LEAVE_GUARDS.push(async view => ok)). */
const TAB_AREAS = {};
const LEAVE_GUARDS = [];
const KIND_LABEL = { quote: 'Quotation', so: 'Sales Order', vq: 'Vendor RFQ / Quote', po: 'Vendor PO', pi: 'Proforma Invoice', inv: 'Tax Invoice', cn: 'Credit Note' };
const isVendorKind = k => k === 'vq' || k === 'po';
const isBillKind = k => k === 'pi' || k === 'inv' || k === 'cn';

/* ------------------------------------------------------------------ boot */
async function boot() {
  S.init = await call('init');
  applyTheme();
  if (!S.init.auth || !S.init.auth.signed_in) return showSignIn();      // users and roles (auth.js)
  $('#signin').classList.add('hidden'); document.body.classList.remove('signing');
  if (typeof stopFabric === 'function') stopFabric();
  if (typeof idleReset === 'function') idleReset();
  fillStatic();
  if (typeof can !== 'function' || can('quote')) await loadRegister();
  if (S.view === 'register' && !S.q) { S.view = 'home'; $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-home')); if (VIEW_HOOKS.home) VIEW_HOOKS.home(); }
  renderNav();
}
/* the line under the app bar: the entity's accent colour unless chosen otherwise (Settings › Company & Branding) */
function lineColour(e) {
  const m = e.appbar_line || 'accent';
  return m === 'none' ? 'transparent' : m === 'primary' ? (e.primary || '#191919') : m === 'custom' ? (e.appbar_line_custom || e.accent || '#D9551F') : (e.accent || '#D9551F');
}
function applyTheme() {
  const e = S.init.entities.find(x => x.id === S.init.last_entity) || S.init.entities[0];
  if (!e) return;
  // the app keeps the Apex navy and red on screen; each entity's colours go on its PDFs only
  document.documentElement.style.setProperty('--barline', lineColour(e));
  if (typeof winTint === 'function') winTint(true);          // the window's edge follows the screen (intro.js)
  $('#who').innerHTML = `${esc(S.init.user)}<br><span title="${esc(S.init.shared_folder)}">📁 ${esc(S.init.shared_folder)}</span>`;
  if (S.init.edition === 'test' && !$('#testBadge')) {
    document.body.classList.add('testmode');
    document.body.insertAdjacentHTML('beforeend', '<span id="testBadge" hidden></span>');   // the badge itself is drawn in the sub-tab bar
    document.title = 'Apex TEST';
  }
  // the app bar carries the Apex mark; each entity's own logo is used on its PDFs
}
function fillStatic() {
  const st = S.init.statuses;
  $('#fStatus').innerHTML = '<option value="">All Statuses</option>' + st.map(s => `<option>${s}</option>`).join('');
  $('#edStatus').innerHTML = st.map(s => `<option>${s}</option>`).join('');
  $('#fEntity').innerHTML = '<option value="">All companies</option>' + S.init.entities.map(e => `<option value="${esc(e.id)}">${esc(e.short)}</option>`).join('');
  $('#q_entity').innerHTML = S.init.entities.map(e => `<option value="${esc(e.id)}">${esc(e.short)} — ${esc(e.gstin)}</option>`).join('');
  $('#c_state').innerHTML = '<option value="">— select —</option>' + S.init.states.map(s => `<option value="${s.code}">${esc(s.name)} (${s.code})</option>`).join('');
  $('#p_deliver_state').innerHTML = $('#c_state').innerHTML;
  $('#b_ship_state').innerHTML = '<option value="">same as place of supply</option>' + S.init.states.map(s => `<option value="${s.code}">${esc(s.name)} (${s.code})</option>`).join('');
  $('#b_reason').innerHTML = (S.init.cn_reasons || []).map(r => `<option>${esc(r)}</option>`).join('');
  $('#termsTpl').innerHTML = S.init.terms.map((t, i) => `<option value="${i}">${esc(t.name)}</option>`).join('');
}

/* ------------------------------------------------------------------ navigation: main tabs + sub-tabs */
/* modules: each main tab is one module; its sub-tabs are the processes inside it */
const GROUPS = {
  home: [['home', 'Home']],
  sales: [['register', 'Quotations'], ['editor:quote', 'Quotation Editor'], ['orders', 'Sales Orders'], ['orderview', 'Sales Order'], ['editor:so', 'Order Editor'], ['masters:customer', 'Customers']],
  purchase: [['vqs', 'Vendor RFQs & Quotes'], ['editor:vq', 'RFQ / Quote Editor'], ['pos', 'Vendor POs'], ['editor:po', 'PO Editor'], ['masters:vendor', 'Vendors']],
  billing: [['bills:proforma', 'Proforma Invoices'], ['bills:invoice', 'Tax Invoices'], ['bills:ra_bill', 'RA Bills'], ['bills:credit_note', 'Credit Notes'], ['bills:receipt', 'Receipts From Customers'], ['billedit', 'Billing Editor']],
  insights: [['dashboard', 'Business Overview'], ['reports', 'Reports']],
  catalogue: [['masters:product', 'Products'], ['hsn:search', 'HSN / SAC Search'], ['hsn:master', 'HSN Rules']],
  settings: [['settings:company', 'Company & Branding'], ['settings:series', 'Document Numbering'], ['settings:defaults', 'Documents & PDF Defaults'], ['settings:rules', 'Rules & Limits'], ['settings:terms', 'Terms Templates'], ['settings:folder', 'Shared Folder'], ['settings:users', 'Users & Access']],
};
const NAV = { hsnTab: 'search', stTab: 'company', last: {} };
function currentTab() {
  const v = S.view;
  if (v === 'editor') return isBillKind(S.kind) ? 'billedit' : 'editor:' + S.kind;
  if (v === 'raedit' || v === 'rcedit') return 'billedit';
  if (v === 'bills') return 'bills:' + (typeof BL !== 'undefined' ? BL.kind : 'invoice');
  if (v === 'masters') return 'masters:' + (typeof DD !== 'undefined' ? DD.m : 'customer');
  if (v === 'hsn') return 'hsn:' + NAV.hsnTab;
  if (v === 'settings') return 'settings:' + NAV.stTab;
  return v;
}
const groupOf = tab => Object.keys(GROUPS).find(g => GROUPS[g].some(t => t[0] === tab)) || 'home';
function tabNote(k) {          // the open document's number next to its tab
  if (k === 'editor:quote') { const q = S.kind === 'quote' ? S.q : S.stash.quote; return q ? (q.quote_no || 'new') : ''; }
  if (k.startsWith('editor:')) { const kk = k.slice(7), q = S.kind === kk ? S.q : S.stash[kk]; return q ? (q.doc_no || 'new') : ''; }
  if (k === 'orderview') return typeof DD !== 'undefined' && DD.ov ? DD.ov.order.doc_no : '';
  if (k === 'billedit') return typeof billTabNote === 'function' ? billTabNote() : '';
  return '';
}
function renderNav() {
  const tab = currentTab(), g = groupOf(tab);
  NAV.last[g] = tab;
  $$('.nav button').forEach(b => b.classList.toggle('active', b.dataset.group === g));
  $('#subnav').innerHTML = GROUPS[g].map(([k, l]) => {
    const n = tabNote(k), off = (k === 'orderview' || k === 'billedit') && !n;
    return `<button data-tab="${k}" class="${k === tab ? 'active' : ''}"${off ? ' disabled title="Open an order from the list in Sales Orders first"' : ''}>${esc(l)}${n ? `<span class="tabno">${esc(n)}</span>` : ''}${(k.startsWith('editor') || k === 'billedit') && k === tab && S.dirty ? '<span class="tabdot">●</span>' : ''}</button>`;
  }).join('') + (S.init && S.init.edition === 'test' ? `<span class="testbanner" title="Test build: its own data folder (${esc(S.init.shared_folder || '')}), not your colleagues' shared folder. Every PDF is marked TEST BUILD.">⚠ TEST BUILD</span>` : '');
}
async function leaveEditorOk() {
  if (S.view !== 'editor' || !S.dirty) return true;
  const r = await dialog('Unsaved changes', `<p>This ${KIND_LABEL[S.kind].replace(/^[A-Z][a-z]+/, w => w.toLowerCase())} has unsaved changes.</p>`, [{ label: 'Stay', value: 'stay' }, { label: 'Discard', cls: 'danger', value: 'discard' }, { label: 'Save', cls: 'primary', value: 'save' }]);
  if (r === 'stay' || !r) return false;
  if (r === 'save') { try { await saveDoc(); } catch (e) { uiErr(e, 'app.leaveEditorOk'); return false; } }
  if (r === 'discard') { S.dirty = false; if (S.q && S.q.id) S.q._reload = true; else S.q = null; }
  return true;
}
async function openEditorKind(kind) {
  if (S.view === 'editor' && S.kind === kind) return;
  if (!(await leaveAnyEditorOk())) return;
  if (S.q && S.kind === kind) {
    if (S.q._reload) return reopenDoc(kind, S.q.id);
    return show('editor');
  }
  if (S.q) S.stash[S.kind] = S.q;                 // keep the other kind's document to come back to
  const st = S.stash[kind]; delete S.stash[kind];
  if (st && st.id) return reopenDoc(kind, st.id);  // re-read: always the latest
  if (isBillKind(kind)) return newBillDoc(kind);
  return { quote: () => newQuote(), so: () => newOrder(), vq: () => newVendor('vq'), po: () => newVendor('po') }[kind]();
}
function reopenDoc(kind, id) {
  if (isBillKind(kind)) return openBill(kind, id);
  return { quote: () => openQuote(id), so: () => openOrder(id), vq: () => openVendor('vq', id), po: () => openVendor('po', id) }[kind]();
}
async function goTab(tab) {
  const [base, sub] = tab.split(':');
  if (base === 'editor') return openEditorKind(sub);
  if (base === 'billedit') return openBillEditorTab();
  if (base === 'bills') { if (!(await leaveAnyEditorOk())) return; BL.kind = sub || BL.kind; }
  if (base === 'orderview') { if (typeof DD !== 'undefined' && DD.ov) return openOrderView(DD.ov.order.id); return toast('Open an order from the list in Sales Orders first'); }
  if (base === 'masters' && sub && typeof DD !== 'undefined') { DD.m = sub; $$('#mTabs button').forEach(x => x.classList.toggle('active', x.dataset.m === sub)); }
  if (!(await show(base))) return;
  if (base === 'hsn') setHsnTab(sub || NAV.hsnTab);
  if (base === 'settings') setStTab(sub || NAV.stTab);
  renderNav();
}
async function setHsnTab(t) { if (t !== 'master' && NAV.hsnTab === 'master' && !(await leaveHsnOk(''))) return; NAV.hsnTab = t; $('#hsnSearchCard').classList.toggle('hidden', t !== 'search'); $('#hsnMasterCard').classList.toggle('hidden', t !== 'master'); renderNav(); }
$('#subnav').addEventListener('click', ev => { const b = ev.target.closest('[data-tab]'); if (b && !b.disabled) goTab(b.dataset.tab); });
$$('.nav button').forEach(b => b.onclick = () => goTab(NAV.last[b.dataset.group] || GROUPS[b.dataset.group][0][0]));
$('#brandHome').onclick = () => goTab('home');

async function show(view) {
  for (const guard of LEAVE_GUARDS) if (!(await guard(view))) return false;
  if (view !== 'editor' && !(await leaveEditorOk())) return false;
  if (typeof leaveBillViewsOk === 'function' && !(await leaveBillViewsOk(view))) return false;
  if (!(await leaveHsnOk(view))) return false;
  if (view === 'editor' && !S.q) { await newQuote(); return true; }
  S.view = view;
  $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + view));
  if (view === 'register') loadRegister();
  if (view === 'settings') openSettings();
  if (view === 'hsn') openHsnTab();
  if (VIEW_HOOKS[view]) VIEW_HOOKS[view]();
  renderNav();
  window.scrollTo(0, 0);
  return true;
}

/* ================================================================== REGISTER */
async function loadRegister() {
  try {
    const d = await call('list_quotes');
    S.rows = d.rows; S.issues = d.issues; S.customers = d.customers;
    $('#custList').innerHTML = S.customers.map(c => `<option value="${esc(c.name)}">`).join('');
    const fys = [...new Set(S.rows.map(r => r.fy).filter(Boolean))].sort().reverse();
    const cur = $('#fFY').value;
    $('#fFY').innerHTML = '<option value="">All Financial Years</option>' + fys.map(f => `<option value="${esc(f)}">FY 20${esc(f.replace('-', '–20'))}</option>`).join('');
    if (cur && fys.includes(cur)) $('#fFY').value = cur; else if (!cur && fys.length && $('#fFY').dataset.init !== '1') { $('#fFY').value = fys[0]; $('#fFY').dataset.init = '1'; }
    renderRegister();
  } catch (e) { uiErr(e, 'app.loadRegister'); /* toast already shown */ }
}
/* Title Case for labels (same rule as core/titlecase.py): short joining words stay lower case, abbreviations stay */
const TC_SMALL = new Set(['a', 'an', 'and', 'as', 'at', 'but', 'by', 'for', 'from', 'if', 'in', 'into', 'nor', 'of', 'on', 'or', 'per', 'the', 'to', 'vs', 'via', 'with', 'than']);
function tc(text) {
  let first = true;
  return String(text ?? '').split(' ').map(t => {
    if (!t) return t;
    const m = t.match(/^([(\[“"‘'/]*)(.*?)([)\]”"’'.,:;!?]*)$/); const [, pre, core, post] = m;
    let out = t;
    if (core && !/\d/.test(core) && !/\.\w/.test(core) && !/[A-Z]/.test(core.slice(1)) && !['e.g', 'u/s', 'i.e', 'etc', 'vs'].includes(core.toLowerCase())) {
      const parts = core.split(/([-/])/);
      out = pre + parts.map((p, i) => (p === '-' || p === '/' || !p) ? p :
        (TC_SMALL.has(p.toLowerCase()) && !((first && i === 0) || (pre && i === 0) || (i > 0 && '-/'.includes(parts[i - 1])))) ? p : p[0].toUpperCase() + p.slice(1)).join('') + post;
    }
    first = /[(:]$/.test(t) || ['–', '—', '/', '→', '·', '|', '&'].includes(t);
    return out;
  }).join(' ');
}
const stCls = s => 'st-' + String(s || 'Draft').replace(/[^A-Za-z]/g, '');
function filteredRows() {
  const q = $('#fSearch').value.trim().toLowerCase(), fy = $('#fFY').value, st = $('#fStatus').value, en = $('#fEntity').value, latest = $('#fLatest').checked;
  return S.rows.filter(r => (!fy || r.fy === fy) && (!st || r.status === st) && (!en || r.entity_id === en) && (!latest || r.latest) &&
    (!q || [r.quote_no, r.customer, r.subject, r.contact, r.created_by, r.po_ref].join(' ').toLowerCase().includes(q)));
}
function renderRegister() {
  const rows = filteredRows();
  const today = todayISO(), soon = addDays(today, 7);
  const open = rows.filter(r => ['Sent', 'Under Negotiation', 'On Hold'].includes(r.status) && !r.expired);
  const won = rows.filter(r => r.status === 'Won'), lost = rows.filter(r => r.status === 'Lost');
  const sum = a => a.reduce((s, r) => s + Number(r.grand_total || 0), 0);
  const winRate = won.length + lost.length ? Math.round(100 * won.length / (won.length + lost.length)) + '%' : '—';
  const expiring = open.filter(r => r.valid_until && r.valid_until >= today && r.valid_until <= soon).length;
  $('#kpis').innerHTML = [
    ['Quotations', rows.length], ['Open pipeline (sent, negotiating, on hold)', '₹ ' + money(sum(open))], ['Won value', '₹ ' + money(sum(won))],
    ['Win rate (won ÷ won + lost)', winRate], ['Open quotations expiring in 7 days', expiring]
  ].map(([l, v]) => `<div class="kpi"><div class="l">${esc(l)}</div><div class="v">${v}</div></div>`).join('');
  $('#regIssues').innerHTML = S.issues.length ? `<div class="alert warn"><b>Shared-folder checks:</b><ul>${S.issues.map(i => `<li>${esc(i)}</li>`).join('')}</ul></div>` : '';
  const ent = id => (S.init.entities.find(e => e.id === id) || {}).short || id;
  $('#regTable tbody').innerHTML = rows.map(r => {
    const expired = r.expired;
    return `<tr data-id="${esc(r.id)}">
      <td style="white-space:nowrap"><span class="qno" data-act="open">${esc(r.quote_no || '(no number)')}</span>${r.duplicate_no ? ' <span class="flag-dup" title="Same number exists twice">DUPLICATE No.</span>' : ''}${r.conflict_copy ? ' <span class="flag-dup">SYNC COPY</span>' : ''}</td>
      <td style="white-space:nowrap">${dfmt(r.date)}</td>
      <td>${esc(r.customer)}${r.contact ? `<div class="small muted">${esc(r.contact)}</div>` : ''}</td>
      <td title="${esc(r.subject)}" style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.subject)}</td>
      <td class="small" title="${esc(ent(r.entity_id))}">${esc(r.entity_id)}</td>
      <td class="num">${money(r.taxable)}</td><td class="num"><b>${money(r.grand_total)}</b></td>
      <td style="white-space:nowrap${expired ? ';color:var(--err);font-weight:600" title="Validity expired' : ''}">${dfmt(r.valid_until)}</td>
      <td><select class="status ${stCls(r.status)}" data-act="status">${S.init.statuses.map(s => `<option${s === r.status ? ' selected' : ''}>${s}</option>`).join('')}</select>${expired ? ' <span class="chip st-Expired" title="Past the validity date – revise or extend it">Expired</span>' : ''}
        ${r.po_ref ? `<div class="small muted">PO: ${esc(r.po_ref)}</div>` : ''}${r.lost_reason ? `<div class="small muted">${esc(r.lost_reason)}</div>` : ''}</td>
      <td class="small muted">${esc(r.created_by)}</td>
      <td class="act">
        <button class="btn sm" data-act="pdf" title="Open / re-export PDF">PDF</button>
        ${r.so_no ? `<button class="btn sm" data-act="so" title="Open the sales order made from this quotation">${esc(r.so_no.split('/').pop())} ›</button>` : (r.status === 'Won' ? '<button class="btn sm" data-act="toso" title="Create the sales order from this quotation">→ SO</button>' : '')}
        <button class="btn sm" data-act="revise" title="New revision">Revise</button>
        <button class="btn sm" data-act="dup" title="Copy as new quotation">Duplicate</button>
        <button class="iconbtn" data-act="more" title="More">⋯</button>
      </td></tr>`;
  }).join('');
  $('#regEmpty').classList.toggle('hidden', rows.length > 0);
}
['#fSearch', '#fFY', '#fStatus', '#fEntity', '#fLatest'].forEach(s => $(s).addEventListener('input', renderRegister));
$('#btnRefresh').onclick = loadRegister;
$('#btnNew').onclick = () => newQuote();
$('#btnCsv').onclick = async () => { const ids = filteredRows().map(r => r.id); if (!ids.length) return toast('Nothing to export'); const p = await call('export_register_csv', ids); toast('Register exported: ' + p); };
$('#regTable tbody').addEventListener('click', async ev => {
  const el = ev.target.closest('[data-act]'); if (!el || el.tagName === 'SELECT') return;
  const id = el.closest('tr').dataset.id, act = el.dataset.act;
  if (act === 'open') openQuote(id);
  if (act === 'toso') convertToOrder(id);
  if (act === 'so') { const r = S.rows.find(x => x.id === id); openOrderView(r.so_id); }
  if (act === 'pdf') { const r = await call('open_pdf', id); toast('PDF: ' + (r.path || r)); }
  if (act === 'revise') { const q = await call('revise_quote', id); loadIntoEditor(q, true, 'Revision of ' + (S.rows.find(r => r.id === id) || {}).quote_no); }
  if (act === 'dup') { const q = await call('duplicate_quote', id); loadIntoEditor(q, true, 'Copy (new number on save)'); }
  if (act === 'more') {
    const r = S.rows.find(x => x.id === id);
    const v = await dialog(r.quote_no, '<p>More actions for this quotation:</p>', [{ label: 'Close', value: null }, { label: 'Renumber', value: 'renum' }, { label: 'Delete', cls: 'danger', value: 'del' }]);
    if (v === 'renum' && await confirmDlg('Renumber', `Give <b>${esc(r.quote_no)}</b> the next free number? Use this to fix a duplicate number.`, 'Renumber')) { const s = await call('renumber_quote', id); toast('New number: ' + s.quote_no); loadRegister(); }
    if (v === 'del' && await confirmDlg('Delete quotation', `Delete <b>${esc(r.quote_no)}</b>? A backup copy is kept in the backups on the main PC.`, 'Delete', 'danger')) { await call('delete_quote', id); loadRegister(); }
  }
});
$('#regTable tbody').addEventListener('change', async ev => {
  const el = ev.target; if (el.dataset.act !== 'status') return;
  const id = el.closest('tr').dataset.id, st = el.value, extra = {};
  if (st === 'Won') { const v = await promptDlg('Marked as Won', 'Customer PO number / reference (optional)'); if (v === null) return renderRegister(); extra.po_ref = v; }
  if (st === 'Lost') { const v = await promptDlg('Marked as Lost', 'Reason (price, specs, timeline, competitor…) – optional'); if (v === null) return renderRegister(); extra.lost_reason = v; }
  if (st === 'Cancelled' || st === 'On Hold') { const v = await promptDlg('Marked as ' + st, (st === 'On Hold' ? 'Reason for hold' : 'Reason for cancellation') + ' (customer dropped the enquiry, project postponed…) – optional'); if (v === null) return renderRegister(); extra.lost_reason = v; }
  try { await call('set_status', id, st, extra); toast('Status updated'); } catch (e) { uiErr(e, 'app.onclick'); /* the message is already shown */ } finally { loadRegister(); }
});

/* ================================================================== EDITOR */
const TITLE_DEFAULTS = { sno: 'S.No', desc: 'Description', make: 'Make', model: 'Model', hsn: 'HSN/SAC', qty: 'Qty', unit: 'Unit', rate: 'Rate (₹)', disc: 'Disc %', gst: 'GST %', amount: 'Amount (₹)', cost: 'Cost (₹)', inst: 'Installation Rate (₹)', samt: 'Supply Amount (₹)', iamt: 'Installation Amount (₹)', gamt: 'GST Amount (₹)', tincl: 'Total incl. GST (₹)' };
const titleOf = tk => {
  const t = ((S.q.col_titles || {})[tk] || '').trim() || (S.init.app.col_titles || {})[tk] || TITLE_DEFAULTS[tk];
  if (tk === 'amount' && t === TITLE_DEFAULTS.amount && gstLines()) return 'Taxable Amount (₹)';
  if (tk === 'amount' && t === TITLE_DEFAULTS.amount && colShown('gst')) return 'Amount before GST (₹)';   // as printed beside a GST % column
  return tk === 'rate' && t === TITLE_DEFAULTS.rate && instShown() ? 'Supply Rate (₹)' : t;   // next to installation, plain 'Rate' is unclear
};
const instShown = () => !isVendorKind(S.kind) && colShown('inst');
const BILL_KINDS = ['pi', 'inv', 'cn'], BILL_LOCKED = ['hsn', 'unit', 'gst'];   // GST bills: always shown (and HSN/unit always printed)
const colLocked = c => BILL_KINDS.includes(S.kind) && BILL_LOCKED.includes(c);
const instRates = () => (S.q.items || []).filter(i => i.type !== 'section' && Number(String(i.inst_rate || 0).replace(/,/g, '')));
// installation rates are never hidden while lines carry them (they are in the totals); same rule as the PDF
const gstLines = () => !!S.q.gst_lines && !isVendorKind(S.kind);     // v2.17.3: GST worked out on every line
const colShown = c => colLocked(c) || (c === 'gst' && gstLines()) || (c === 'inst' && instRates().length > 0) || ((S.q.columns || {})[c] ?? colDefault(c));
const ITEM_COLS = () => {
  const ex = colShown('extras') ? (S.q.extra_headers || []).map((h, i) => ({ k: 'x' + i, tk: 'x' + i, cls: 'w-extra' })) : [];
  const all = [{ k: 'desc', tk: 'desc', cls: 'w-desc' }, { k: 'make', tk: 'make', cls: 'w-make', t: 'make' }, { k: 'model', tk: 'model', cls: 'w-model', t: 'model' }, ...ex, { k: 'hsn', tk: 'hsn', cls: 'w-hsn', t: 'hsn' },
  { k: 'qty', tk: 'qty', cls: 'w-qty', n: 1 }, { k: 'unit', tk: 'unit', cls: 'w-unit', t: 'unit' }, { k: 'rate', tk: 'rate', cls: 'w-rate', n: 1 },
  ...(instShown() ? [{ k: '_samt', tk: 'samt', cls: 'w-rate w-part', part: 'supply_amt' }, { k: 'inst_rate', tk: 'inst', cls: 'w-rate', n: 1 }, { k: '_iamt', tk: 'iamt', cls: 'w-rate w-part', part: 'inst_amt' }] : []),
  ...(S.kind === 'quote' && auth().margins ? [{ k: 'cost', tk: 'cost', cls: 'w-rate w-cost', n: 1 }] : []),
  { k: 'disc_pct', tk: 'disc', cls: 'w-pct', n: 1, t: 'disc' }, { k: 'gst_pct', tk: 'gst', cls: 'w-pct', n: 1, t: 'gst' }];
  return all.filter(c => !c.t || colShown(c.t));     // unticked columns disappear here too (their values are kept)
};
const COLW_KEY = 'untColWidths';
const colW = () => { try { return JSON.parse(localStorage.getItem(COLW_KEY) || '{}'); } catch (e) { uiErr(e, 'app.colW'); return {}; } };
const saveColW = m => { try { localStorage.setItem(COLW_KEY, JSON.stringify(m)); } catch (e) { uiErr(e, 'app.js:345'); } };
/* ---------- PDF font sizes: sections + per-column text rows */
const pdfKey = tk => tk.startsWith('x') ? 'extra' + tk.slice(1) : tk;
const builtinFs = k => ((S.init.font_sections || []).find(x => x.key === k) || {}).default || 8.6;
const teamFs = k => Number((S.init.app.font_sizes || {})[k]) || builtinFs(k);
// size used for a section of THIS quotation: its own value, else the team default, else built-in
function secFs(k) {
  const own = Number((S.q.font_sizes || {})[k]) || (k === 'table_header' ? Number(S.q.header_font_pt) : 0);
  return own || teamFs(k);
}
const smallCol = key => key === 'make' || key === 'model' || key.startsWith('extra');
const colDefFs = tk => secFs(smallCol(pdfKey(tk)) ? 'table_small' : 'table_text');
function fsOf(tk) { return Number((S.q.col_font_pt || {})[pdfKey(tk)]) || colDefFs(tk); }
const fmtPt = v => String(Math.round(v * 10) / 10);
function fsInput(attrs, v, changed, title) {
  return `<input type="number" class="fsin${changed ? ' changed' : ''}" ${attrs} min="6" max="24" step="0.1" value="${fmtPt(v)}" title="${esc(title)}"><span class="pt">pt</span>`;
}
function fsSelect(tk) {          // one box per column in the grey row (text rows only)
  const own = (S.q.col_font_pt || {})[pdfKey(tk)], w = S.calc && (S.calc.pdf_widths.columns || []).find(c => c.key === pdfKey(tk));
  return fsInput(`data-fs="${tk}"`, fsOf(tk), !!own, 'PDF font size of this column’s text rows (empty = default)') + `<span class="fsmm">${w ? w.mm + ' mm' : ''}</span>`;
}
function fontRow(cols) {
  return `<tr class="fsrow"><th class="w-ctl fslabel" title="PDF font size of each column's text">Aa</th><th class="w-sno">${fsSelect('sno')}</th>${cols.map(c => `<th class="${c.cls || ''}">${fsSelect(c.tk)}</th>`).join('')}<th class="w-amt">${fsSelect('amount')}</th></tr>`;
}
const hdrFs = () => secFs('table_header');
// a section size box: <span data-secfs="customer"></span> placeholders anywhere in the editor
function secBox(k, label) {
  const own = Number((S.q.font_sizes || {})[k]) || (k === 'table_header' && Number(S.q.header_font_pt));
  return `<label class="secfs-l">${label ? esc(label) + ' ' : ''}${fsInput(`data-sec="${k}"`, secFs(k), !!own, 'PDF font size (pt). Clear the box to go back to the default.')}</label>`;
}
function renderSecBoxes() {
  $$('[data-secfs]').forEach(el => { el.innerHTML = secBox(el.dataset.secfs, el.dataset.label || ''); });
  const list = $('#fontList');
  if (list) list.innerHTML = (S.init.font_sections || []).map(x => `<div class="fontrow"><span>${esc(x.label)}</span>${secBox(x.key)}</div>`).join('');
  // the sidebar font card stays folded unless this document has its own sizes
  const own = Object.keys((S.q && S.q.font_sizes) || {}).length, card = $('#fontCard');
  if (card && S.q && S.fontCardFor !== S.q) { card.open = own > 0; S.fontCardFor = S.q; }
  if ($('#fontCardNote')) $('#fontCardNote').textContent = own ? `${own} changed` : 'team defaults';
}
function fsBar() {
  $('#fsBar').innerHTML = `<span class="small muted" style="font-weight:700">PDF Font Size:</span>
    <span data-secfs="table_header" data-label="Header row"></span>
    <span data-secfs="table_text" data-label="Text columns"></span>
    <span data-secfs="table_small" data-label="Make / Model / extra columns"></span>
    <span class="small muted">· fine-tune each column in the grey row</span>`;
  renderSecBoxes();
}
function setSec(k, raw) {
  S.q.font_sizes = S.q.font_sizes || {};
  const v = Number(raw);
  if (k === 'table_header') delete S.q.header_font_pt;
  if (!raw || !(v >= 6 && v <= 24) || Math.abs(v - teamFs(k)) < 0.05) delete S.q.font_sizes[k]; else S.q.font_sizes[k] = Math.round(v * 10) / 10;
  setDirty(true);
}
document.addEventListener('change', ev => {
  const el = ev.target;
  if (el.dataset && el.dataset.sec !== undefined && S.view === 'editor') {
    setSec(el.dataset.sec, el.value);
    if (el.dataset.sec.startsWith('table_')) renderItems(); else renderSecBoxes();
    recalc();
  }
});
function paintFontRow() {   // refresh the 'mm' labels after a recalculation without rebuilding the table
  $$('#itemsTable [data-fs]').forEach(inp => {
    const w = S.calc && (S.calc.pdf_widths.columns || []).find(c => c.key === pdfKey(inp.dataset.fs));
    const lab = inp.parentElement.querySelector('.fsmm'); if (lab) lab.textContent = w ? `${w.mm} mm` : '';
  });
}
$('#itemsTable').addEventListener('change', ev => {
  const el = ev.target;
  if (el.dataset.fs !== undefined) {
    S.q.col_font_pt = S.q.col_font_pt || {};
    const key = pdfKey(el.dataset.fs), v = Number(el.value);
    if (!el.value || !(v >= 6 && v <= 24) || Math.abs(v - colDefFs(el.dataset.fs)) < 0.05) delete S.q.col_font_pt[key]; else S.q.col_font_pt[key] = Math.round(v * 10) / 10;
    setDirty(true); renderItems(); recalc();
  }
});
$('#btnFontReset') && ($('#btnFontReset').onclick = () => { S.q.font_sizes = {}; S.q.col_font_pt = {}; delete S.q.header_font_pt; setDirty(true); renderItems(); renderSecBoxes(); recalc(); toast('Font sizes reset to the defaults'); });
const PX_PER_PT = 1.6;      // on-screen preview scale for the PDF font sizes
// codes (model numbers) are shown in Roboto Mono at 93% of the column's size, like the PDF
function cellFont(tk) { return `font-size:${(fsOf(tk) * PX_PER_PT * (tk === 'model' ? 0.93 : 1)).toFixed(1)}px`; }
function thStyle(tk) { const w = colW()[tk]; return w ? ` style="width:${w}px;min-width:${w}px;max-width:${w}px"` : ''; }
function thInput(tk, extra) {
  if (tk === 'cost')        // internal: never printed, so not a renamable PDF title
    return `<span class="grip" data-grip="cost" title="Drag to resize · double-click to reset"></span><div class="thwrap thcost" title="Purchase cost per unit, for margin and approvals. Never printed or shown to the customer. Left blank, it takes the last price paid on a vendor PO."><span class="thcostl">Cost (₹)</span><span class="thint">Internal · not printed</span></div>`;
  const v = tk.startsWith('x') ? (S.q.extra_headers[+tk.slice(1)] ?? '') : titleOf(tk);
  return `<span class="grip" data-grip="${tk}" title="Drag to resize · double-click to reset"></span><div class="thwrap"><input class="thin" data-title="${tk}" value="${esc(v)}" style="font-size:${(hdrFs() * PX_PER_PT).toFixed(1)}px" title="Click to rename this column (printed in the PDF)">${extra ? `<button class="iconbtn thx" data-delcol="${tk.slice(1)}" title="Remove this column">✕</button>` : ''}</div>`;
}
async function newQuote(entity) { const q = await call('new_quote', entity || null); loadIntoEditor(q, false, 'New Quotation'); }
async function openQuote(id) { const q = await call('get_quote', id); loadIntoEditor(q, false); }
function setKind(kind) {
  S.kind = kind;
  document.body.dataset.kind = kind;
  // editor parts say which documents they belong to: data-kinds="quote so po"
  $$('[data-kinds]').forEach(el => el.classList.toggle('kind-off', !el.dataset.kinds.split(' ').includes(kind)));
  const V = isVendorKind(kind);
  $('#edKind').textContent = { quote: 'QUOTATION', so: 'SALES ORDER', vq: 'VENDOR QUOTATION', po: 'PURCHASE ORDER', pi: 'PROFORMA INVOICE', inv: 'TAX INVOICE', cn: 'CREDIT NOTE' }[kind];
  $('#edCardTitle').textContent = { quote: 'Quotation', so: 'Sales order', vq: 'Vendor quotation', po: 'Purchase order', pi: 'Proforma invoice', inv: 'Tax invoice', cn: 'Credit note' }[kind];
  $('#entLabel').textContent = kind === 'so' ? 'Executing Company (GSTIN and Bank)' : V ? 'Buying Company (Bill To)' : 'Issuing Company';
  $('#edBack').textContent = { quote: '← Register', so: '← Sales Orders', vq: '← Vendor Quotes', po: '← Vendor POs', pi: '← Proformas', inv: '← Tax Invoices', cn: '← Credit Notes' }[kind];
  $('#siteLabel').textContent = kind === 'inv' ? 'Ship To / Site Address (If Different)' : 'Site / Delivery Address (If Different)';
  $('#edStatus').classList.toggle('hidden', kind !== 'quote');
  $('#partyLabel').textContent = V ? 'Vendor' : 'Customer';
  $('#partyNameLabel').textContent = V ? 'Vendor / Company Name' : 'Customer / Company Name';
  $('#partyAddrLabel').textContent = V ? 'Address' : 'Billing Address';
  $('#partyGstLabel').textContent = V ? 'Vendor GSTIN' : 'Customer GSTIN';
  $('#partyStateLabel').textContent = V ? 'Vendor State' : 'Place of Supply (State)';
  $('#termsTitle').textContent = kind === 'po' ? 'Terms of purchase' : 'Terms & conditions';
  $('#custList').innerHTML = ((V ? S.vendors : S.customers) || []).map(c => `<option value="${esc(c.name)}">`).join('');
}
function loadIntoEditor(q, dirty, title, kind = 'quote') {
  // the document open before (another kind, saved) stays in the Open menu to come back to
  if (S.q && S.kind && S.kind !== kind && S.q.id && !S.q._reload && S.q !== q) S.stash[S.kind] = S.q;
  delete S.stash[kind];
  setKind(kind);
  q.col_titles = Object.assign({}, S.init.app.col_titles || {}, q.col_titles || {});
  if (q.col_titles.make === 'Make / Model') q.col_titles.make = 'Make';
  if (q.rupee_in_cells === undefined) q.rupee_in_cells = !!S.init.app.rupee_in_cells;
  q.col_widths_mm = q.col_widths_mm || {};
  q.paper = q.paper || 'A4';
  q.col_font_pt = q.col_font_pt || {};
  q.extra_headers = q.extra_headers || [];
  S.q = q; S.ver = q.version || 0; S.dirty = false; S.newTitle = title || ''; S.showFs = null;
  S.view = 'editor';
  $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-editor'));
  q.font_sizes = q.font_sizes || {};
  if (q.header_font_pt && !q.font_sizes.table_header) { q.font_sizes.table_header = q.header_font_pt; delete q.header_font_pt; }
  bindFields(); renderItems(); renderTerms(); renderSecBoxes(); setDirty(dirty); recalc(); window.scrollTo(0, 0);
  window.afterEditorLoad();
  renderNav();
}
const F = {  // field id -> [getter path]
  q_entity: 'entity_id', q_date: 'date', q_validity: 'validity_days', q_valid_until: 'valid_until', q_orientation: 'orientation',
  q_reference: 'reference', q_prepared_by: 'prepared_by', q_site_address: 'site_address', q_subject: 'subject', q_intro: 'intro',
  q_taxmode: 'tax_mode_override', q_notes: 'notes', q_odt: 'overall_discount_type', q_odv: 'overall_discount_value',
  c_name: 'customer.name', c_contact: 'customer.contact', c_designation: 'customer.designation', c_address: 'customer.address',
  c_gstin: 'customer.gstin', c_state: 'customer.state_code', c_phone: 'customer.phone', c_email: 'customer.email', q_round: 'round_off', q_status: 'status', q_rupee: 'rupee_in_cells', q_paper: 'paper',
  // sales order fields
  o_cust_po_no: 'cust_po_no', o_cust_po_date: 'cust_po_date', o_po_value: 'po_value', o_delivery_date: 'delivery_date', o_billing_contact: 'billing_contact',
  o_payment_terms: 'payment_terms', o_retention_pct: 'retention_pct', o_mob_adv_pct: 'mob_adv_pct', o_tds_it_pct: 'tds_it_pct', o_tds_gst_pct: 'tds_gst_pct', o_ld_clause: 'ld_clause', o_order_notes: 'order_notes', o_status: 'status',
  // vendor quote fields
  v_vendor_ref_no: 'vendor_ref_no', v_vendor_ref_date: 'vendor_ref_date', v_valid_until: 'valid_until', v_status: 'status',
  v_payment_terms: 'payment_terms', v_delivery_period: 'delivery_period', v_freight: 'freight', v_warranty: 'warranty',
  // vendor PO fields
  p_status: 'status', p_acceptance_date: 'acceptance_date', p_vendor_ref_no: 'vendor_ref_no', p_vendor_ref_date: 'vendor_ref_date',
  p_delivery_date: 'delivery_date', p_deliver_to: 'deliver_to', p_deliver_state: 'deliver_state', p_delivery_terms: 'delivery_terms',
  p_payment_terms: 'payment_terms', p_penalty: 'penalty', p_purpose: 'purpose',
  // billing (proforma, tax invoice, credit note)
  b_valid_until: 'valid_until', b_adv_mode: 'adv_mode', b_adv_value: 'adv_value', b_pay_days: 'pay_days', b_due_date: 'due_date',
  b_reverse_charge: 'reverse_charge', b_cust_po_no: 'cust_po_no', b_cust_po_date: 'cust_po_date', b_dc_refs: 'dc_refs', b_eway_bill: 'eway_bill',
  b_ship_state: 'ship_state', b_payment_terms: 'payment_terms', b_allow_excess: 'allow_excess', b_reason: 'reason', b_reason_text: 'reason_text'
};
const getP = (o, p) => p.split('.').reduce((a, k) => (a || {})[k], o);
const setP = (o, p, v) => { const ks = p.split('.'); let t = o; ks.slice(0, -1).forEach(k => { t[k] = t[k] || {}; t = t[k]; }); t[ks.at(-1)] = v; };
function bindFields() {
  if ($('#gstLinesBox')) $('#gstLinesBox').checked = !!(S.q && S.q.gst_lines);
  const q = S.q;
  for (const [id, p] of Object.entries(F)) {
    const el = document.getElementById(id); if (!el) continue;
    const v = getP(q, p);
    if (el.type === 'checkbox') el.checked = !!v; else el.value = v ?? '';
  }
  if (S.kind === 'quote') $('#edStatus').value = q.status || 'Draft';
  $$('.coltoggles input[data-col]').forEach(cb => { const c = cb.dataset.col; cb.checked = colShown(c); });
  if ($('#gstLinesBox')) $('#gstLinesBox').checked = !!S.q.gst_lines;
  paintColLocks();
  $('#extrasToggle').classList.toggle('hidden', !(q.extra_headers || []).length);
  $('#termsTpl').value = Math.max(0, S.init.terms.findIndex(t => t.name === q.terms_template));
  updateHeader(); checkGstin(false);
}
function paintColLocks() {                 // on GST bills HSN/SAC, Unit and GST % cannot be hidden
  $$('.coltoggles input[data-col]').forEach(cb => {
    const lk = colLocked(cb.dataset.col), lb = cb.closest('label');
    if (lk) cb.checked = true;
    if (lk) { cb.disabled = true; cb.dataset.lk = '1'; } else if (cb.dataset.lk) { cb.disabled = false; delete cb.dataset.lk; }
    lb.classList.toggle('locked', lk);
    lb.title = lk ? 'Always shown on GST bills (HSN/SAC and unit are always printed on them)' : '';
  });
  const n = $('.coltoggles .colnote');
  if (n) n.textContent = BILL_KINDS.includes(S.kind) ? 'HSN/SAC, Unit and GST % are always shown on GST bills. A hidden column keeps its values.' : 'Shown here and in the PDF. A hidden column keeps its values.';
}
function colDefault(c) {
  const it = (S.q.items || []).filter(i => i.type !== 'section');
  if (c === 'make' || c === 'model') return true;   // essential columns
  if (c === 'hsn') return it.some(i => (i.hsn || '').trim());
  if (c === 'disc') return it.some(i => Number(i.disc_pct || 0) || Number(i.disc_amt || 0));
  if (c === 'gst') return new Set(it.map(i => String(Number(i.gst_pct || 0)))).size > 1;
  if (c === 'inst') return it.some(i => Number(String(i.inst_rate || 0).replace(/,/g, '')));
  return true;
}
function updateHeader() {
  const q = S.q;
  if (S.view === 'editor') setTimeout(renderNav, 0);
  if (isVendorKind(S.kind)) { if (window.vendorHeader) window.vendorHeader(); return; }
  if (isBillKind(S.kind)) { if (window.billHeader) { window.billHeader(); runHooks('bill:header'); } return; }
  if (S.kind === 'so') {
    $('#edTitle').textContent = q.doc_no ? q.doc_no + (q.amendment ? `  (Amendment ${q.amendment})` : '') : (S.newTitle || 'New Sales Order');
    $('#edTitle').classList.toggle('code', !!q.doc_no);
    const st = q.status || 'Open'; $('#edStatusChip').className = 'chip so-' + st.replace(/\s/g, ''); $('#edStatusChip').textContent = st;
    $('#edAmend').disabled = !q.id; $('#edOrderView').disabled = !q.id;
    $('#edMeta').innerHTML = q.id ? `Created by <b>${esc(q.created_by || '')}</b> ${esc(dtfmt(q.created_at))}<br>Last saved by <b>${esc(q.updated_by || '')}</b> ${esc(dtfmt(q.updated_at))} · v${q.version}` : 'The order number is assigned from Settings › Document Numbering when you first save.';
    return;
  }
  $('#edTitle').textContent = q.quote_no ? q.quote_no : (S.newTitle || 'New Quotation');
  $('#edTitle').classList.toggle('code', !!q.quote_no);
  $('#edStatusChip').className = 'chip ' + stCls(q.status || 'Draft'); $('#edStatusChip').textContent = q.status || 'Draft';
  $('#edRevise').disabled = !q.id; $('#edDuplicate').disabled = !q.id; $('#edConvert').disabled = !q.id;
  $('#edMeta').innerHTML = q.id ? `Created by <b>${esc(q.created_by || '')}</b> ${esc(dtfmt(q.created_at))}<br>Last saved by <b>${esc(q.updated_by || '')}</b> ${esc(dtfmt(q.updated_at))} · v${q.version}${q.pdf ? `<br>PDF: ${esc(q.pdf)}` : ''}`
    : (q.base_no ? `Will be saved as the next revision of <b>${esc(q.base_no)}</b>.` : 'Quotation number is assigned automatically when you first save.');
}
/* What is typed while a save is on its way stays on screen and is still not saved. Call it with the document that is sent; what it
   gives back turns the saved document into the one to show, and says whether something was typed since. */
function whileSaving(d) {
  const sent = clone(d), rows = [...(d.items || [])], same = (a, b) => JSON.stringify(a) === JSON.stringify(b), group = x => !!x && typeof x === 'object' && !Array.isArray(x);
  const newer = (out, was, now) => {
    let typed = false;
    for (const k of new Set([...Object.keys(was), ...Object.keys(now)])) {
      if (k.startsWith('_') || same(was[k], now[k])) continue;
      if (group(out[k]) && group(was[k]) && group(now[k])) { typed = newer(out[k], was[k], now[k]) || typed; continue; }
      if (k in now) out[k] = now[k]; else delete out[k];
      typed = true;
    }
    return typed;
  };
  return saved => {
    const ids = (saved.items || []).map(x => x.line_id), typed = newer(saved, sent, d);
    if (saved.items === d.items && ids.length === rows.length) rows.forEach((x, i) => { if (ids[i] && !x.line_id) x.line_id = ids[i]; });
    if (d.terms && saved.terms) { d.terms.splice(0, d.terms.length, ...saved.terms); saved.terms = d.terms; }      // the boxes of the terms on screen write into this list
    return typed;
  };
}
function setDirty(d) { const ch = S.dirty !== d; S.dirty = d; $('#edDirty').classList.toggle('hidden', !d); if (ch && S.view === 'editor') renderNav(); }

document.addEventListener('input', ev => {
  const el = ev.target; if (S.view !== 'editor' || !S.q) return;
  const p = F[el.id]; if (!p) return;
  let v = el.type === 'checkbox' ? el.checked : el.value;
  if (el.id === 'c_gstin') v = v.toUpperCase();
  setP(S.q, p, v); setDirty(true);
  if (el.id === 'q_odt' || el.id === 'q_odv') delete S.q.overall_discount_share;      // typed here: it is for this document
  if (S.kind === 'quote' && (el.id === 'q_validity' || el.id === 'q_date')) { S.q.valid_until = addDays(S.q.date, S.q.validity_days); $('#q_valid_until').value = S.q.valid_until; }
  if (el.id === 'q_entity') { S.init.last_entity = v; applyTheme(); }

  if (['q_entity', 'c_state', 'q_taxmode', 'q_odt', 'q_odv', 'q_round', 'q_orientation', 'c_gstin', 'q_rupee', 'q_paper', 'p_deliver_state'].includes(el.id)) recalc();
  if (['o_status', 'v_status', 'p_status'].includes(el.id)) updateHeader();
  if (S.kind === 'inv' && (el.id === 'b_pay_days' || el.id === 'q_date')) { S.q.due_date = addDays(S.q.date, S.q.pay_days); $('#b_due_date').value = S.q.due_date; }
  if (isBillKind(S.kind) && ['b_adv_mode', 'b_adv_value'].includes(el.id)) window.afterRecalc();
});
$('#edStatus').onchange = () => { S.q.status = $('#edStatus').value; setDirty(true); updateHeader(); };
$('#c_gstin').addEventListener('change', () => checkGstin(true));
/* a name was chosen from the customer or vendor list. The first name fills what is still empty, and the state, which decides the GST and starts as our own.
   Another name brings its own details: nothing of the one before stays, the link to its record included */
function partyFrom(p, c, was) {
  const other = was.trim() && was.trim().toLowerCase() !== c.name.toLowerCase();
  if (other) delete p.master_id;
  ['contact', 'designation', 'address', 'gstin', 'state_code', 'phone', 'email'].forEach(k => { if (other || !p[k] || (k === 'state_code' && c[k])) p[k] = c[k] || ''; });
}
$('#c_name').addEventListener('focus', () => { $('#c_name').dataset.was = $('#c_name').value; });
$('#c_name').addEventListener('change', () => {
  const was = $('#c_name').dataset.was || ''; $('#c_name').dataset.was = $('#c_name').value;
  const c = ((isVendorKind(S.kind) ? S.vendors : S.customers) || []).find(x => x.name.toLowerCase() === $('#c_name').value.trim().toLowerCase());
  if (!c) { if (was.trim() !== $('#c_name').value.trim()) delete S.q.customer.master_id; return; }      // a name that is not on the list: found again by GSTIN or name when it is saved
  partyFrom(S.q.customer, c, was);
  bindFields(); recalc(); toast(isVendorKind(S.kind) ? 'Filled vendor details from the vendor list' : 'Filled customer details from an earlier quotation');
});
async function checkGstin(setState) {
  const g = (S.q.customer.gstin || '').trim(); const msg = $('#gstinMsg'), inp = $('#c_gstin');
  if (!g) { msg.textContent = ''; inp.classList.remove('bad'); return; }
  const r = await call('validate_gstin', g);
  if (!S.q || (S.q.customer.gstin || '').trim() !== g) return;      // typed again meanwhile: its own answer is on the way
  msg.textContent = r.ok ? '✓ ' + r.message : '⚠ ' + r.message; msg.style.color = r.ok ? 'var(--ok)' : 'var(--err)'; inp.classList.toggle('bad', !r.ok);
  if (setState && r.state_code) { S.q.customer.state_code = r.state_code; $('#c_state').value = r.state_code; recalc(); }
}
$('#gstLinesBox').onchange = () => { S.q.gst_lines = $('#gstLinesBox').checked; setDirty(true); renderItems(); recalc(); };
$$('.coltoggles input[data-col]').forEach(cb => cb.onchange = async () => {
  if (cb.dataset.col === 'inst' && !cb.checked && instRates().length) {
    // back to "installation included": fold the installation rate into the rate, or drop it
    const n = instRates().length;
    const how = await dialog('Turn off Supply + Installation?', `<p>${n} line${n > 1 ? 's have' : ' has'} an installation rate.</p>
      <p><b>Include it in the rate</b> adds each line's installation rate to its rate, so the totals stay the same and every line has one all-inclusive rate.</p>
      <p><b>Remove installation</b> clears the installation rates and lowers the totals.</p>`,
      [{ label: 'Cancel', value: '' }, { label: 'Remove installation', value: 'drop', cls: 'danger' }, { label: 'Include it in the rate', value: 'fold', cls: 'primary' }]);
    if (!how) { cb.checked = true; return; }
    instRates().forEach(i => {
      if (how === 'fold') { const r = Number(String(i.rate || 0).replace(/,/g, '')) + Number(String(i.inst_rate).replace(/,/g, '')); i.rate = String(Math.round(r * 100) / 100); }
      delete i.inst_rate;
    });
    toast(how === 'fold' ? `Installation included in the rate on ${n} line${n > 1 ? 's' : ''}` : `Installation removed from ${n} line${n > 1 ? 's' : ''}`);
  } S.q.columns = S.q.columns || {}; S.q.columns[cb.dataset.col] = cb.checked; setDirty(true); renderItems(); recalc(); });

/* ---------- items grid */
// font-size controls of the grid are folded away unless this document has its own table sizes
const hasOwnTableFs = () => Object.keys(S.q.font_sizes || {}).some(k => k.startsWith('table_')) || Object.keys(S.q.col_font_pt || {}).length > 0;
function renderItems(...a) { runHooks('items:before'); const r = _renderItems(...a); runHooks('items:after'); return r; }
function _renderItems() {
  const cols = ITEM_COLS();
  if (S.showFs === undefined || S.showFs === null) S.showFs = hasOwnTableFs();
  fsBar();
  $('#fsBar').classList.toggle('hidden', !S.showFs);
  $('#btnFonts').classList.toggle('primary', !!S.showFs);
  $('#itemsTable thead').innerHTML = (S.showFs ? fontRow(cols) : '') + `<tr class="titles"><th class="w-ctl"><span class="sr">Row actions</span></th><th class="w-sno"${thStyle('sno')}>${thInput('sno')}</th>${cols.map(c => `<th class="${c.cls || ''}${c.n ? ' n' : ''}"${thStyle(c.tk)}>${thInput(c.tk, c.tk.startsWith('x'))}</th>`).join('')}<th class="w-amt"${thStyle('amount')}>${thInput('amount')}</th>${gstLines() ? `<th class="w-rate n">${thInput('gamt')}</th><th class="w-rate n">${thInput('tincl')}</th>` : ''}</tr>`;
  let sno = 0;
  $('#itemsTable tbody').innerHTML = (S.q.items || []).map((it, i) => {
    // one drag handle and one ⋯ menu per row (also right-click, Shift+F10); both show when the row is pointed at or in use
    const ctl = `<td class="ctl"><span class="rowgrip" draggable="true" title="Drag to move · Alt+Shift+↑ / ↓">${icon('grip')}</span><button class="rowmore" tabindex="-1" data-a="menu" title="Row actions (right-click, Shift+F10)" aria-label="Row ${i + 1} actions" aria-haspopup="menu">${icon('more')}</button></td>`;
    if (it.type === 'section') { const sb = it.level === 2;
      return `<tr class="sec${sb ? ' sub' : ''}" data-i="${i}">${ctl}<td class="sno" title="${sb ? 'Sub-section' : 'Section'}">${sb ? '§§' : '§'}</td><td colspan="${cols.length + 1 + (gstLines() ? 2 : 0)}"><textarea data-k="desc" rows="1" placeholder="${sb ? 'Sub-section heading' : 'Section heading'}" aria-label="${sb ? 'Sub-section heading' : 'Section heading'}" style="${cellFont('desc')}">${esc(it.desc)}</textarea><select class="secline" data-secline="${i}" aria-label="Service line of this section" title="Service line of this section"><option value="">Service line: as above</option>${slineOpts(it.sline)}</select></td></tr>`; }
    sno++;
    return `<tr data-i="${i}">${ctl}<td class="sno" style="${cellFont('sno')}">${sno}</td>${cols.map(c => {
      let v = c.k.startsWith('x') ? ((it.extras || [])[+c.k.slice(1)] ?? '') : (it[c.k] ?? '');
      const fz = cellFont(c.tk);
      if (c.part) return `<td class="${c.cls} n" data-part="${c.part}" style="${fz}" title="Qty × ${c.part === 'supply_amt' ? 'Rate' : 'Installation rate'} (calculated)">—</td>`;
      if (c.k === 'desc') return `<td class="w-desc"><textarea data-k="desc" rows="1" style="${fz}" role="combobox" aria-autocomplete="list" aria-expanded="false">${esc(v)}</textarea></td>`;
      if (c.k === 'unit') return `<td class="${c.cls}"><input type="text" data-k="unit" list="unitList" value="${esc(v)}" style="${fz}"></td>`;
      if (c.k === 'hsn') return `<td class="${c.cls}"><input type="text" data-k="hsn" style="${fz}" class="${it.hsn_suggested ? 'sugg' : ''}" value="${esc(v)}" autocomplete="off" role="combobox" aria-autocomplete="list" aria-expanded="false" title="${esc(it.hsn_suggested ? 'Suggested: ' + (it.hsn_reason || '') + ' – please check' : 'Enter a code or words to search HSN / SAC')}"></td>`;
      return `<td class="${c.cls || ''}"><input type="text" data-k="${c.k}" class="${c.n ? 'n' : ''}${c.k === 'model' ? ' code' : ''}" value="${esc(v)}" style="${fz}"></td>`;
    }).join('')}<td class="amt" data-amt style="${cellFont('amount')}">—</td>${gstLines() ? `<td class="w-rate w-part n" data-part="gst_amt">—</td><td class="w-rate w-part n" data-part="total_incl_gst">—</td>` : ''}</tr>`;
  }).join('') || `<tr><td colspan="${cols.length + 3 + (gstLines() ? 2 : 0)}" class="empty">No items yet – import a BoQ, paste rows from Excel, or add an item below.</td></tr>`;
  $('#itemsTable tfoot').innerHTML = `<tr class="ghostrow"><td colspan="${cols.length + 3 + (gstLines() ? 2 : 0)}"><button class="ghostadd" data-add="item" data-need="@:E">${icon('plus')} Add Item <kbd>Alt+Enter</kbd></button><button class="ghostadd" data-add="section" data-need="@:E">${icon('plus')} Add Section</button></td></tr>`;
  if (!$('#unitList')) { const dl = document.createElement('datalist'); dl.id = 'unitList'; document.body.appendChild(dl); }
  $('#unitList').innerHTML = (S.init.app.units || []).map(u => `<option value="${esc(u)}">`).join('');
  $$('#itemsTable textarea').forEach(autoGrow);
  $('#itemsTable').classList.toggle('compact', !!S.compact);
  stickTitles();
  updateHsnBtn();
  paintAmounts(); paintRowWarnings();
}
// the column-title row sticks right under the font-size row: use its real height (0 when it is hidden),
// otherwise the titles slide over the first item row
function stickTitles() {
  const fs = $('#itemsTable thead tr.fsrow'), h = fs && fs.offsetParent ? fs.getBoundingClientRect().height : 0;
  $$('#itemsTable thead tr.titles th').forEach(th => { th.style.top = Math.round(h) + 'px'; });
}
window.addEventListener('resize', debounce(stickTitles, 150));
function updateHsnBtn() { $('#btnHsnOk').classList.toggle('hidden', !(S.q.items || []).some(i => i.hsn_suggested)); }

/* ---------- column resize (screen only) */
let drag = null;
$('#itemsTable').addEventListener('mousedown', ev => {
  const g = ev.target.closest('[data-grip]'); if (!g) return;
  ev.preventDefault(); const th = g.closest('th'); drag = { tk: g.dataset.grip, th, x: ev.clientX, w: th.getBoundingClientRect().width };
  document.body.style.cursor = 'col-resize';
});
document.addEventListener('mousemove', ev => {
  if (!drag) return; const w = Math.max(40, Math.round(drag.w + ev.clientX - drag.x));
  Object.assign(drag.th.style, { width: w + 'px', minWidth: w + 'px', maxWidth: w + 'px' }); drag.cur = w;
});
document.addEventListener('mouseup', () => {
  if (!drag) return; document.body.style.cursor = '';
  if (drag.cur) { const m = colW(); m[drag.tk] = drag.cur; saveColW(m); }
  drag = null; $$('#itemsTable textarea').forEach(autoGrow);
});
$('#itemsTable').addEventListener('dblclick', ev => {
  const g = ev.target.closest('[data-grip]'); if (!g) return; const m = colW(); delete m[g.dataset.grip]; saveColW(m); renderItems();
});
$('#btnFonts').onclick = () => { S.showFs = !S.showFs; renderItems(); };
/* keyboard: Alt+Enter = new item below, Arrow Up / Down = same column in the row above / below */
$('#itemsTable').addEventListener('keydown', ev => {
  const el = ev.target, tr = el.closest && el.closest('tbody tr[data-i]'); if (!tr) return;
  const i = +tr.dataset.i, k = el.dataset.k;
  if (document.body.classList.contains('ro-edit') || $('#view-editor').classList.contains('locked')) return;
  if (ev.altKey && ev.shiftKey && (ev.key === 'ArrowUp' || ev.key === 'ArrowDown')) { ev.preventDefault(); return rowAct(i, ev.key === 'ArrowUp' ? 'up' : 'down'); }
  if (ev.ctrlKey && ev.key === 'Delete') { ev.preventDefault(); return rowAct(i, 'del'); }
  if ((ev.shiftKey && ev.key === 'F10') || ev.key === 'ContextMenu') { ev.preventDefault(); return rowMenu(i, el); }
  if (ev.key === 'Enter' && ev.altKey) {
    ev.preventDefault(); S.q.items.splice(i + 1, 0, blankItem()); setDirty(true); renderItems(); recalc();
    const n = $(`#itemsTable tbody tr[data-i="${i + 1}"] [data-k="desc"]`); if (n) n.focus(); return;
  }
  // plain arrows in one-line boxes; Alt+arrows in a description box. Not in boxes with a drop-down list (Unit).
  const arrowOk = (el.tagName === 'INPUT' && !el.hasAttribute('list') && !ev.altKey) || (el.tagName === 'TEXTAREA' && ev.altKey);
  if ((ev.key === 'ArrowUp' || ev.key === 'ArrowDown') && arrowOk && k && !ev.shiftKey) {
    const rows = $$('#itemsTable tbody tr[data-i]'), pos = rows.indexOf(tr);
    for (let j = pos + (ev.key === 'ArrowDown' ? 1 : -1); j >= 0 && j < rows.length; j += (ev.key === 'ArrowDown' ? 1 : -1)) {
      const t = rows[j].querySelector(`[data-k="${k}"]`);
      if (t) { ev.preventDefault(); t.focus(); if (t.select) t.select(); return; }
    }
  }
});
/* rows with a warning from the calculation get a red edge and the message as a tooltip */
function paintRowWarnings() {
  const by = {};
  ((S.calc && S.calc.warnings) || []).forEach(w => { const m = /^Row (\d+): (.*)$/.exec(w); if (m) (by[+m[1] - 1] = by[+m[1] - 1] || []).push(m[2]); });
  $$('#itemsTable tbody tr[data-i]').forEach(tr => {
    const w = by[+tr.dataset.i], s = tr.querySelector('td.sno');
    tr.classList.toggle('warnrow', !!w);
    if (s) s.title = w ? '⚠ ' + w.join('\n⚠ ') : '';
  });
}
$('#btnCompact').onclick = () => { S.compact = !S.compact; $('#btnCompact').classList.toggle('primary', S.compact); renderItems(); };

/* ---------- auto HSN */
async function autoHsn(silent) {
  const sug = await call('suggest_hsn', S.q, true);
  sug.forEach(sg => { const it = S.q.items[sg.index]; if (it && !(it.hsn || '').trim()) { it.hsn = sg.hsn; it.hsn_suggested = true; it.hsn_reason = sg.reason; } });
  const blank = S.q.items.filter(i => i.type !== 'section' && !(i.hsn || '').trim()).length;
  if (sug.length) { setDirty(true); renderItems(); recalc(); }
  if (!silent || sug.length) toast(sug.length ? `Filled ${sug.length} HSN/SAC code${sug.length > 1 ? 's' : ''} (yellow = please check)${blank ? ` · ${blank} still blank` : ''}` : (blank ? `No match for ${blank} item(s) – search with 🔍 or add keywords in the HSN / SAC tab` : 'All items already have HSN/SAC codes'), false, 6000);
}
$('#btnHsn').onclick = () => autoHsn(false);
$('#btnHsnOk').onclick = () => { S.q.items.forEach(i => { if (i.hsn_suggested) { i.hsn_suggested = false; delete i.hsn_reason; } }); setDirty(true); renderItems(); };

/* ---------- PDF column widths */
$('#btnPdfW').onclick = async () => {
  await recalc(); const rep = S.calc.pdf_widths;
  const rows = rep.columns.filter(c => c.key !== 'desc').map(c => `<tr><td>${esc(c.title)} <span class="muted">(${c.pt} pt)</span></td><td><input type="number" step="0.5" min="5" data-w="${c.key}" value="${c.fixed ? esc(S.q.col_widths_mm[c.key]) : ''}" placeholder="auto ${c.mm}" style="width:110px"></td></tr>`).join('');
  const d = rep.columns.find(c => c.key === 'desc');
  const v = await dialog('PDF column widths (mm)', `<p class="small muted" style="margin-top:0">${rep.orientation === 'landscape' ? 'Landscape' : 'Portrait'} page, ${rep.page_width_mm} mm usable width. Leave blank for automatic. The Description column takes the remaining width (now ${d ? d.mm : '?'} mm).</p><table class="totals">${rows}</table>`,
    [{ label: 'Cancel', value: null }, { label: 'Reset All to Auto', value: 'reset' }, { label: 'Apply', cls: 'primary', value: 'ok' }]);
  if (v === 'reset') S.q.col_widths_mm = {};
  if (v === 'ok') { const m = {}; $$('#dlgBody [data-w]').forEach(i => { if (Number(i.value) > 0) m[i.dataset.w] = i.value; }); S.q.col_widths_mm = m; }
  if (v) { setDirty(true); await recalc(); const nd = S.calc.pdf_widths.columns.find(c => c.key === 'desc'); toast(`Description column is now ${nd ? nd.mm : '?'} mm wide`); }
};
function autoGrow(t) { t.style.height = '30px'; t.style.height = Math.max(30, t.scrollHeight + 2) + 'px'; }
function blankItem() { return { type: 'item', desc: '', make: '', model: '', hsn: '', qty: '1', unit: S.init.app.default_unit || 'Nos', rate: '', disc_pct: '', disc_amt: '', gst_pct: String(S.init.app.default_gst ?? 18), extras: (S.q.extra_headers || []).map(() => '') }; }
$('#btnAddItem').onclick = () => { S.q.items.push(blankItem()); setDirty(true); renderItems(); recalc(); const t = $$('#itemsTable tbody tr').at(-1); t && t.querySelector('textarea').focus(); };
$('#btnAddCol').onclick = async () => {
  const n = await promptDlg('Add column', 'Column title (e.g. Remarks, Work Type, SOR Ref)'); if (!n || !n.trim()) return;
  S.q.extra_headers = S.q.extra_headers || []; S.q.extra_headers.push(n.trim());
  S.q.items.forEach(i => { if (i.type !== 'section') { i.extras = i.extras || []; while (i.extras.length < S.q.extra_headers.length) i.extras.push(''); } });
  S.q.columns = S.q.columns || {}; S.q.columns.extras = true; setDirty(true); bindFields(); renderItems(); recalc();
};
$('#btnAddSec').onclick = () => { S.q.items.push({ type: 'section', desc: '' }); setDirty(true); renderItems(); recalc(); const t = $$('#itemsTable tbody tr').at(-1); t && t.querySelector('textarea').focus(); };
$('#itemsTable').addEventListener('input', ev => {
  const el = ev.target;
  if (el.dataset.title) {
    const tk = el.dataset.title;
    if (tk.startsWith('x')) S.q.extra_headers[+tk.slice(1)] = el.value;
    else { S.q.col_titles = S.q.col_titles || {}; S.q.col_titles[tk] = el.value; }
    setDirty(true); recalcSoon(); return;
  }
  const tr = el.closest('tr'); if (!tr || tr.dataset.i === undefined) return;
  const it = S.q.items[+tr.dataset.i], k = el.dataset.k;
  if (k.startsWith('x')) { it.extras = it.extras || []; it.extras[+k.slice(1)] = el.value; } else it[k] = el.value;
  if (k === 'hsn' && it.hsn_suggested) { it.hsn_suggested = false; delete it.hsn_reason; el.classList.remove('sugg'); el.title = ''; updateHsnBtn(); }
  if (el.tagName === 'TEXTAREA') autoGrow(el);
  setDirty(true); recalcSoon();
});
$('#itemsTable').addEventListener('click', async ev => {
  const dc = ev.target.closest('[data-delcol]');
  if (dc) {
    const k = +dc.dataset.delcol, name = S.q.extra_headers[k] || ('Column ' + (k + 1));
    const used = S.q.items.some(i => ((i.extras || [])[k] || '').trim());
    if (used && !await confirmDlg('Remove column', `Remove column “${esc(name)}” and its values from all rows?`, 'Remove', 'danger')) return;
    S.q.extra_headers.splice(k, 1); S.q.items.forEach(i => { if (i.extras) i.extras.splice(k, 1); });
    setDirty(true); bindFields(); renderItems(); recalc(); return;
  }
  const b = ev.target.closest('[data-a]'); if (!b) return;
  rowAct(+b.closest('tr').dataset.i, b.dataset.a, b);
});
/* every row action goes through here: the ⋯ menu, right-click, keyboard and drag all use it */
function rowAct(i, a, from) {
  const items = S.q.items, focusRow = j => setTimeout(() => { const n = $(`#itemsTable tbody tr[data-i="${j}"] [data-k="desc"]`); if (n) n.focus(); }, 0);
  if (a === 'menu') return rowMenu(i, from);
  if (a === 'hsnfind') return openHsnPick(i);
  if (a === 'prod') return openProductPick(i);
  if (a === 'up' && i > 0) { [items[i - 1], items[i]] = [items[i], items[i - 1]]; i--; }
  else if (a === 'down' && i < items.length - 1) { [items[i + 1], items[i]] = [items[i], items[i + 1]]; i++; }
  else if (a === 'ins') { items.splice(i + 1, 0, blankItem()); i++; }
  else if (a === 'inssec') { items.splice(i + 1, 0, { type: 'section', desc: '' }); i++; }
  else if (a === 'inssub') { items.splice(i + 1, 0, { type: 'section', desc: '', level: 2 }); i++; }
  else if (a === 'lvl') { const it = items[i]; if (it.level === 2) delete it.level; else it.level = 2; }
  else if (a === 'copy') { items.splice(i + 1, 0, clone(items[i])); i++; }
  else if (a === 'type') { const it = items[i]; if (it.type === 'section') { delete it.level; Object.assign(it, blankItem(), { desc: it.desc }); } else items[i] = { type: 'section', desc: it.desc }; }
  else if (a === 'del') {
    const gone = items.splice(i, 1)[0], at = i;
    setDirty(true); renderItems(); recalc();
    const name = (gone.desc || '').split('\n')[0].trim().slice(0, 40);
    undoToast(`Row ${at + 1} deleted${name ? ': ' + name : ''}`, () => { S.q.items.splice(at, 0, gone); setDirty(true); renderItems(); recalc(); focusRow(at); });
    return;
  } else return;
  setDirty(true); renderItems(); recalc(); focusRow(i);
}
function rowMenu(i, at) {
  const it = S.q.items[i], sec = it.type === 'section', last = S.q.items.length - 1;
  popMenu(at, [
    { label: 'Insert item below', icon: 'plus', key: 'Alt+Enter', act: () => rowAct(i, 'ins') },
    { label: 'Insert section below', icon: 'rows', act: () => rowAct(i, 'inssec') },
    { label: 'Insert sub-section below', icon: 'rows', act: () => rowAct(i, 'inssub') },
    { label: 'Duplicate row', icon: 'copy', act: () => rowAct(i, 'copy') },
    '-',
    !sec && { label: 'Fill from product list…', icon: 'box', act: () => rowAct(i, 'prod') },
    !sec && { label: 'Search HSN / SAC…', icon: 'search', act: () => rowAct(i, 'hsnfind') },
    { label: sec ? 'Make it an item' : 'Make it a section heading', icon: 'swap', act: () => rowAct(i, 'type') },
    sec && { label: it.level === 2 ? 'Make it a section' : 'Make it a sub-section', icon: 'swap', act: () => rowAct(i, 'lvl') },
    '-',
    { label: 'Move up', icon: 'up', key: 'Alt+Shift+↑', disabled: i === 0, act: () => rowAct(i, 'up') },
    { label: 'Move down', icon: 'down', key: 'Alt+Shift+↓', disabled: i === last, act: () => rowAct(i, 'down') },
    '-',
    { label: 'Delete row', icon: 'trash', danger: true, key: 'Ctrl+Del', act: () => rowAct(i, 'del') },
  ]);
}
$('#itemsTable').addEventListener('paste', ev => {
  const t = (ev.clipboardData || window.clipboardData).getData('text');
  if (t && (t.includes('\t') || t.trim().split('\n').length > 1)) { ev.preventDefault(); openImport(t); }
});

/* ---------- totals */
const recalcSoon = debounce(() => recalc(), 250);
async function recalc() {
  if (!S.q) return;
  const q = S.q, mine = S.calcNo = (S.calcNo || 0) + 1;
  let r; try { r = await call('compute', q); } catch (e) { uiErr(e, 'app.recalc'); return; }
  if (mine !== S.calcNo) return;                            // a later change is being calculated
  if (q !== S.q) return S.q ? recalc() : undefined;         // saved, or another document opened, while it was calculated
  S.calc = r; S.q.tax_mode = r.tax_mode;
  const chip = $('#taxChip'); chip.className = 'chip ' + (r.tax_mode === 'INTER' ? 'inter' : 'intra'); chip.textContent = r.tax_mode === 'INTER' ? 'IGST (Inter-State)' : 'CGST + SGST (Intra-State)';
  $('#q_orientation').options[0].textContent = `Auto → ${r.suggested_orientation === 'landscape' ? 'Landscape' : 'Portrait'} (${r.visible_columns} cols)`;
  const rows = [['Sub Total (before GST)', r.subtotal]];
  if (Number(r.line_discount)) rows.unshift(['Gross (before line discounts)', r.gross], ['Less: line discounts', -Number(r.line_discount)]);
  if (Number(r.overall_discount)) rows.push(['Less: special discount' + (S.q.overall_discount_type === 'amt' && S.q.overall_discount_share ? ` (part of ₹ ${money(S.q.overall_discount_value)} on ₹ ${money(S.q.overall_discount_share.on)})` : ''), -Number(r.overall_discount)], ['Taxable value', r.taxable]);
  r.tax_rows.forEach(t => rows.push([t.label + ` on ${money(t.taxable)}`, t.amount]));     // what each tax is charged on, as printed
  if (Number(r.round_off)) rows.push(['Round off', r.round_off]);
  $('#totalsTbl').innerHTML = rows.map(([l, v]) => `<tr><td>${esc(l)}</td><td class="v">${money(v)}</td></tr>`).join('') + `<tr class="gt"><td>Grand Total ₹</td><td class="v">${money(r.grand_total)}</td></tr>`;
  $('#totWords').textContent = r.words;
  const forced = r.tax_mode !== r.tax_mode_auto;
  const dcol = (r.pdf_widths.columns || []).find(c => c.key === 'desc');
  const narrow = dcol && dcol.mm < 60 ? `<div class="alert warn small">In the PDF the Description column is only <b>${dcol.mm} mm</b> wide (${r.pdf_widths.columns.length} columns on ${esc(r.pdf_widths.paper)} ${esc(r.pdf_widths.orientation)}). To give it more room: select a smaller font size for some columns (the “pt” row above the column titles), deselect columns under “Show in PDF”, set widths with “⇔ PDF column widths”, or choose Paper: A3.</div>` : '';
  $('#calcWarn').innerHTML = narrow + (r.tax_notes || []).map((n, i) => `<div class="alert ${forced && i === 0 ? 'err' : 'info'} small">${esc(n)}</div>`).join('') +
    (r.warnings.length ? `<div class="alert warn small"><ul>${r.warnings.slice(0, 8).map(w => `<li>${esc(w)}</li>`).join('')}</ul></div>` : '');
  $$('.coltoggles input').forEach(cb => { if (cb.dataset.col && (colLocked(cb.dataset.col) || !S.q.columns || S.q.columns[cb.dataset.col] === undefined)) cb.checked = colShown(cb.dataset.col); });
  paintColLocks();
  paintAmounts(); paintFontRow(); paintRowWarnings();
  window.afterRecalc();
}
function paintAmounts() {
  if (!S.calc) return;
  const by = {}; S.calc.lines.forEach(l => by[l.index] = l);
  $$('#itemsTable tbody tr[data-i]').forEach(tr => { const l = by[+tr.dataset.i]; const c = tr.querySelector('[data-amt]'); if (c && l && l.type === 'item') c.textContent = money(S.q.gst_lines && l.taxable ? l.taxable : l.net); tr.querySelectorAll('[data-part]').forEach(p => { p.textContent = l && l.type === 'item' ? money(l[p.dataset.part] || 0) : ''; }); });
}

/* ---------- terms (editor) */
function termsEditor(container, arr, onChange) {
  container.innerHTML = arr.map((t, i) => `<div class="term" data-i="${i}"><span class="num">${i + 1}.</span><textarea rows="2">${esc(t)}</textarea>
    <button class="iconbtn" data-a="up" title="Move up" aria-label="Move term ${i + 1} up">${icon('up')}</button><button class="iconbtn" data-a="down" title="Move down" aria-label="Move term ${i + 1} down">${icon('down')}</button><button class="iconbtn" data-a="del" title="Delete term" aria-label="Delete term ${i + 1}">${icon('trash')}</button></div>`).join('') || '<div class="muted small">No terms.</div>';
  $$('textarea', container).forEach(t => { autoGrow(t); t.oninput = () => { arr[+t.closest('.term').dataset.i] = t.value; autoGrow(t); onChange(); }; });
  $$('[data-a]', container).forEach(b => b.onclick = () => {
    const i = +b.closest('.term').dataset.i, a = b.dataset.a;
    if (a === 'up' && i > 0) [arr[i - 1], arr[i]] = [arr[i], arr[i - 1]];
    if (a === 'down' && i < arr.length - 1) [arr[i + 1], arr[i]] = [arr[i], arr[i + 1]];
    if (a === 'del') {
      const gone = arr.splice(i, 1)[0];
      undoToast(`Term ${i + 1} deleted`, () => { arr.splice(i, 0, gone); termsEditor(container, arr, onChange); onChange(); });
    }
    termsEditor(container, arr, onChange); onChange();
  });
}
function renderTerms() { S.q.terms = S.q.terms || []; termsEditor($('#termsList'), S.q.terms, () => setDirty(true)); }
$('#btnAddTerm').onclick = () => { S.q.terms.push(''); renderTerms(); setDirty(true); $$('#termsList textarea').at(-1).focus(); };
$('#btnLoadTerms').onclick = async () => {
  const t = S.init.terms[+$('#termsTpl').value]; if (!t) return;
  if (S.q.terms.length && !await confirmDlg('Load template', `Replace the current terms with “${esc(t.name)}”?`, 'Replace')) return;
  S.q.terms = clone(t.terms); S.q.terms_template = t.name; renderTerms(); setDirty(true);
};

/* ---------- save / pdf */
async function saveDoc(force = false) { return S.kind === 'so' ? saveOrder(force) : isVendorKind(S.kind) ? saveVendor(force) : isBillKind(S.kind) ? saveBill(force) : saveQuote(force); }
async function saveQuote(force = false) {
  try {
    const q = S.q, keep = whileSaving(q), saved = await call('save_quote', q, S.ver, force);
    if (S.q !== q) return saved;
    const typed = keep(saved);
    S.q = saved; S.ver = saved.version; setDirty(typed); bindFields(); updateHeader(); toast('Saved ' + saved.quote_no);
    loadRegister(); return saved;
  } catch (e) {
    if (e.resp && e.resp.conflict) {
      const v = await dialog('Changed by a colleague', `<p>${esc(e.message)}</p><p>Overwrite with your version, or reload theirs (your edits will be lost)?</p>`,
        [{ label: 'Cancel', value: null }, { label: 'Reload Theirs', value: 'reload' }, { label: 'Overwrite', cls: 'danger', value: 'over' }]);
      if (v === 'over') return saveQuote(true);
      if (v === 'reload') { await openQuote(S.q.id); }
    }
    throw e;
  }
}
$('#edSave').onclick = () => saveDoc().catch(() => {});
/* ---------- print preview (before the PDF is saved) */
let pvUrl = null;
/* A tax invoice / RA bill / credit note can be saved only after it is issued: before that the preview is a draft */
function pvGate(isTaxBill, doc) {
  const locked = isTaxBill && !(doc && doc.doc_no && doc.status !== 'Draft');
  $('#pvSave').classList.toggle('hidden', locked);
  $('#pvDraftNote').classList.toggle('hidden', !locked);
}
async function showPreview(...a) { await runHooksAsync('preview:before'); const r = await _showPreview(...a); runHooks('preview:after'); return r; }
async function _showPreview() {
  window.pvSaveOverride = null;
  pvGate(S.kind === 'inv' || S.kind === 'cn', S.q);
  const fr = $('#pvFrame'), st = $('#pvStatus');
  st.innerHTML = '<span class="spin"></span> Building preview…'; $('#pvModal').classList.remove('hidden');
  $('#pvPaper').value = S.q.paper || 'A4'; $('#pvOrient').value = S.q.orientation || 'auto';
  try {
    const r = await call('preview_pdf', S.q);
    if (r.images && r.images.length) {          // page pictures (always works)
      fr.classList.add('hidden'); fr.src = 'about:blank';
      $('#pvPages').innerHTML = r.images.map((u, i) => `<div class="pvpage"><img src="${u}" alt="Page ${i + 1}"><div class="pvno">Page ${i + 1} of ${r.images.length}</div></div>`).join('');
      applyZoom();
    } else {                                      // fallback: the PDF itself in the built-in viewer
      $('#pvPages').innerHTML = ''; fr.classList.remove('hidden');
      const bin = atob(r.b64), buf = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
      if (pvUrl) URL.revokeObjectURL(pvUrl);
      pvUrl = URL.createObjectURL(new Blob([buf], { type: 'application/pdf' }));
      fr.src = pvUrl + '#view=FitH&toolbar=1';
    }
    st.textContent = `${r.pages} page${r.pages > 1 ? 's' : ''} · ${r.paper} ${r.orientation} · font ${r.font}`;
  } catch (e) { uiErr(e, 'app.showPreview'); st.textContent = 'Preview failed: ' + e.message; }
}
function applyZoom() {
  const z = $('#pvZoom').value, imgs = $$('#pvPages img');
  imgs.forEach(im => { im.style.width = z === 'fit' ? '100%' : Math.round(im.naturalWidth / 1.7 * 1.333 * Number(z)) + 'px'; });
}
$('#pvZoom').onchange = applyZoom;
$('#pvPages').addEventListener('load', applyZoom, true);
['#pvPaper', '#pvOrient'].forEach(id => $(id).onchange = () => {
  S.q.paper = $('#pvPaper').value; S.q.orientation = $('#pvOrient').value;
  $('#q_paper').value = S.q.paper; $('#q_orientation').value = S.q.orientation; setDirty(true); recalc(); showPreview();
});
$$('#pvModal [data-pvclose]').forEach(b => b.onclick = () => { $('#pvModal').classList.add('hidden'); $('#pvFrame').src = 'about:blank'; });
$('#pvSave').onclick = () => { $('#pvModal').classList.add('hidden'); $('#pvFrame').src = 'about:blank'; const f = window.pvSaveOverride; window.pvSaveOverride = null; (f || exportPdf)(); };
$('#edPdf').onclick = () => showPreview();
async function exportPdf() {
  const b = $('#edPdf'); b.disabled = true; const old = b.innerHTML; b.innerHTML = '<span class="spin"></span> Generating…';
  try {
    if (!S.q.customer.name.trim() && !await confirmDlg('No ' + (isVendorKind(S.kind) ? 'vendor' : 'customer'), 'The name is empty. Export anyway?', 'Export')) return;
    if (!(S.q.items || []).some(i => i.type !== 'section') && !await confirmDlg('No items', 'There are no line items. Export anyway?', 'Export')) return;
    if (S.calc && S.calc.tax_mode !== S.calc.tax_mode_auto && !await confirmDlg('Verify GST type', esc((S.calc.tax_notes || [])[0] || 'Tax type is forced and differs from the automatic GST check.') + '<br><br>Export the PDF anyway?', 'Export anyway')) return;
    const saved = S.dirty || !S.q.id ? await saveDoc() : S.q;
    const r = isBillKind(S.kind) ? await call('export_bill_pdf', BKIND[S.kind], saved.id, true) : await call({ so: 'export_order_pdf', po: 'export_vendor_po_pdf' }[S.kind] || 'export_pdf', saved.id, true);
    S.q.pdf = r.path; updateHeader(); toast('PDF saved: ' + r.path, false, 6000);
  } catch (e) { uiErr(e, 'app.js:932'); } finally { b.disabled = false; b.innerHTML = old; }
}
$('#edBack').onclick = () => isBillKind(S.kind) ? goTab('bills:' + BKIND[S.kind]) : show({ so: 'orders', vq: 'vqs', po: 'pos' }[S.kind] || 'register');
$('#edRevise').onclick = async () => {
  if (S.dirty) { if (!await confirmDlg('Save first?', 'Save current changes before creating a revision?', 'Save')) return; await saveQuote(); }
  const q = await call('revise_quote', S.q.id); loadIntoEditor(q, true, 'Revision of ' + S.q.quote_no);
};
$('#edDuplicate').onclick = async () => { const q = await call('duplicate_quote', S.q.id); loadIntoEditor(q, true, 'Copy of ' + S.q.quote_no); };
document.addEventListener('keydown', ev => { if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 's' && S.view === 'editor') { ev.preventDefault(); const b = $('#edSave'); if (b.classList.contains('noperm') || b.disabled) return toast(typeof lockedOther === 'function' && lockedOther() ? 'Read only: a colleague has this document open' : 'This document is read only'); b.click(); } });
window.addEventListener('beforeunload', ev => { if (S.dirty) { ev.preventDefault(); ev.returnValue = ''; } });

/* ================================================================== IMPORT */
function openImport(pasteText) {
  S.imp = null; S.impResult = null; S.impFile = null;
  $('#impSource').classList.remove('hidden'); $('#impMap').classList.add('hidden'); $('#impResult').innerHTML = ''; $('#impStatus').textContent = '';
  ['#impCheck', '#impAppend', '#impReplace'].forEach(s => $(s).disabled = true); impWhy('');
  $('#impPaste').value = pasteText || ''; $('#impGst').value = S.init.app.default_gst ?? 18;
  $('#impModal').classList.remove('hidden');
  if (pasteText) readPaste();
}
$('#btnImport').onclick = () => openImport();
$$('#impModal [data-close]').forEach(b => b.onclick = () => $('#impModal').classList.add('hidden'));
$('#impDrop').onclick = () => $('#impFile').click();
$('#impDrop').ondragover = e => { e.preventDefault(); $('#impDrop').classList.add('over'); };
$('#impDrop').ondragleave = () => $('#impDrop').classList.remove('over');
$('#impDrop').ondrop = e => { e.preventDefault(); $('#impDrop').classList.remove('over'); if (e.dataTransfer.files[0]) readFile(e.dataTransfer.files[0]); };
$('#impFile').onchange = () => { if ($('#impFile').files[0]) readFile($('#impFile').files[0]); $('#impFile').value = ''; };
$('#impPasteGo').onclick = readPaste;
$('#impBack').onclick = () => { $('#impSource').classList.remove('hidden'); $('#impMap').classList.add('hidden'); };
async function readFile(file) {
  $('#impStatus').textContent = 'Reading ' + file.name + '…';
  try { const b64 = await readFileB64(file); S.impFile = { name: file.name, b64 }; showMapping(await call('import_file', file.name, b64, null), file.name); } catch (e) { uiErr(e, 'app.readFile'); $('#impStatus').textContent = ''; }
}
async function readPaste() {
  const t = $('#impPaste').value; if (!t.trim()) return toast('Paste some rows first');
  S.impFile = null;
  showMapping(await call('import_paste', t), 'pasted table');
}
function showMapping(p, label) {
  S.imp = p;
  p.over = {}; p.sel = new Set(); p.merges = (p.price_groups || []).map(g => g.slice());   // the person's row choices

  $('#impSource').classList.add('hidden'); $('#impMap').classList.remove('hidden');
  $('#impSheetWrap').classList.toggle('hidden', !(p.sheets || []).length);
  $('#impSheet').innerHTML = (p.sheets || []).map(s => `<option${s === p.sheet ? ' selected' : ''}>${esc(s)}</option>`).join('');
  $('#impHeader').innerHTML = '<option value="-1">No header row</option>' + p.rows.slice(0, 40).map((r, i) => `<option value="${i}">Row ${(p.src || [])[i] || i + 1}: ${esc(r.filter(Boolean).slice(0, 4).join(' | ').slice(0, 60))}</option>`).join('');
  $('#impHeader').value = p.header_row;
  $('#impStatus').textContent = `${label}: ${p.total_rows} rows × ${p.width} columns`;
  renderImpDoc(p); renderImpClean(p); renderMapTable(); runCheck();
}
/* what the clean-up fixed, and a cleaned copy of the file */
function renderImpClean(p) {
  const c = p.cleaned || {}, n = (k, one, many) => c[k] ? `${c[k]} ${c[k] === 1 ? one : many}` : '';
  const done = [n('blank_rows', 'blank row', 'blank rows') && n('blank_rows', 'blank row', 'blank rows') + ' removed',
    n('empty_cols', 'empty column', 'empty columns') && n('empty_cols', 'empty column', 'empty columns') + ' removed',
    n('tidied', 'cell', 'cells') && n('tidied', 'cell', 'cells') + ' with extra spaces or odd characters tidied',
    n('text_numbers', 'amount', 'amounts') && n('text_numbers', 'amount', 'amounts') + ' typed as text turned into numbers',
    n('merged_filled', 'merged cell', 'merged cells') && n('merged_filled', 'merged cell', 'merged cells') + ' filled down',
    (c.hidden_rows || c.hidden_cols) && `hidden ${[c.hidden_rows && c.hidden_rows + ' row' + (c.hidden_rows > 1 ? 's' : ''), c.hidden_cols && c.hidden_cols + ' column' + (c.hidden_cols > 1 ? 's' : '')].filter(Boolean).join(' and ')} left out`].filter(Boolean);
  const grp = (p.price_groups || []).length;
  $('#impClean').innerHTML = `<div class="impclean"><span class="ic-t">${icon('broom')} <b>${done.length ? 'Cleaned up:' : 'The sheet was already clean.'}</b> ${esc(done.join(' · '))}${grp ? `<br><b>${grp} price${grp > 1 ? 's' : ''} merged over several rows</b>: those rows are set to merge into one line each (see the tags below).` : ''}</span>
    <button class="btn sm" id="impSaveClean" title="Save the cleaned table as an Excel file and open it">${icon('download')} Save cleaned Excel</button></div>`;
  $('#impSaveClean').onclick = async () => { const f = await call('import_save_clean'); toast('Saved ' + f.split(/[\\/]/).pop()); };
}
function renderMapTable() {
  const p = S.imp, hr = p.header_row;
  const opts = S.init.targets.map(t => `<option value="${t.key}">${esc(t.label)}</option>`).join('');
  p.titles = p.titles || {};
  const hdr = c => (hr >= 0 && p.rows[hr] ? (p.rows[hr][c] || '').trim() : '');
  const allData = p.rows.map((r, i) => i).filter(i => i > hr);
  let h = `<thead><tr><th class="rk"><input type="checkbox" id="impSelAll" aria-label="Select all rows" title="Select all rows"></th><th></th>${p.mapping.map((m, c) => `<th><select data-c="${c}">${opts}</select></th>`).join('')}</tr>
    <tr class="titles"><th class="rk small muted">Becomes</th><th class="small muted" style="font-weight:600">PDF Title</th>${p.mapping.map((m, c) => `<th>${m === 'extra' ? `<input type="text" data-t="${c}" value="${esc(p.titles[c] ?? hdr(c))}" placeholder="Name this column">` : ''}</th>`).join('')}</tr></thead><tbody>`;
  p.rows.forEach((r, i) => {
    const data = i > hr, rn = (p.src || [])[i] || i + 1;
    h += `<tr class="${i === hr ? 'hdr' : (i < hr ? 'above' : '')}" data-ri="${i}"><td class="rk">${data ? `<input type="checkbox" data-sel="${i}" aria-label="Select row ${rn}"${p.sel.has(i) ? ' checked' : ''}><button class="rkchip" data-kind="${i}" aria-haspopup="menu" title="What this row becomes. Click to change it."></button>` : (i === hr ? '<span class="small muted">Header</span>' : '')}</td>
      <td class="rn" data-r="${i}" title="Row ${rn} in the file. Click to use it as the header row">${rn}</td>${r.map(v => `<td title="${esc(v)}">${esc(v)}</td>`).join('')}</tr>`;
  });
  $('#impTable').innerHTML = h + '</tbody>';
  const selAll = $('#impSelAll');
  selAll.checked = allData.length && allData.every(i => p.sel.has(i));
  selAll.onchange = () => { allData.forEach(i => selAll.checked ? p.sel.add(i) : p.sel.delete(i)); $$('#impTable [data-sel]').forEach(b => b.checked = selAll.checked); impSelBar(); };
  $$('#impTable [data-sel]').forEach(b => b.onclick = ev => {
    const i = +b.dataset.sel;
    if (ev.shiftKey && p.lastSel != null) {              // Shift+click: the whole range
      const [a, z] = [Math.min(p.lastSel, i), Math.max(p.lastSel, i)];
      allData.filter(x => x >= a && x <= z).forEach(x => b.checked ? p.sel.add(x) : p.sel.delete(x));
      $$('#impTable [data-sel]').forEach(x => x.checked = p.sel.has(+x.dataset.sel));
    } else b.checked ? p.sel.add(i) : p.sel.delete(i);
    p.lastSel = i; impSelBar();
  });
  $$('#impTable [data-kind]').forEach(c => c.onclick = () => {
    const i = +c.dataset.kind;
    if (!p.sel.has(i)) { p.sel = new Set([i]); $$('#impTable [data-sel]').forEach(x => x.checked = +x.dataset.sel === i); impSelBar(); }
    popMenu(c, impActions());
  });
  paintRowKinds(); impSelBar();
  $$('#impTable thead select').forEach(s => { s.value = p.mapping[+s.dataset.c]; s.onchange = () => { p.mapping[+s.dataset.c] = s.value; runCheck(); }; });
  $$('#impTable td.rn').forEach(td => td.onclick = () => setHeader(+td.dataset.r));
  $$('#impTable thead input[data-t]').forEach(inp => inp.oninput = () => { p.titles[+inp.dataset.t] = inp.value; });
  $$('#impTable thead select').forEach(s => s.addEventListener('change', () => renderMapTable()));
}
async function setHeader(hr) { S.imp.titles = {}; S.imp.header_row = hr; $('#impHeader').value = hr; S.imp.mapping = await call('import_header', hr); renderMapTable(); runCheck(); }
$('#impHeader').onchange = () => setHeader(+$('#impHeader').value);
// the document itself: PO details read from a PDF, and keeping the file with the order / quotation
function renderImpDoc(p) {
  const po = p.pdf && p.pdf.po, so = S.kind === 'so', vq = S.kind === 'vq';
  let h = p.pdf ? `<div class="alert info small">Read from a PDF (${p.pdf.pages} page${p.pdf.pages > 1 ? 's' : ''}). The columns were found from the table's layout – check the column names above the rows before importing.${p.pdf.truncated ? ` <b>Only the first ${p.pdf.read} pages were read.</b> Split the PDF and import the rest after this.` : ''}</div>` : '';
  if (so && po && (po.po_no || po.po_date || po.po_value)) {
    h += `<label class="impopt"><input type="checkbox" id="impUsePo" checked> Fill the order's PO details from the PDF (only empty fields):
      ${po.po_no ? `PO no. <b>${esc(po.po_no)}</b>` : ''}${po.po_date ? ` · date <b>${dfmt(po.po_date)}</b>` : ''}${po.po_value ? ` · value <b>₹ ${money(po.po_value)}</b>` : ''}${po.party_gstin ? ` · customer GSTIN <b>${esc(po.party_gstin)}</b>` : ''}</label>`;
  }
  if (S.impFile && (so || vq)) h += `<label class="impopt"><input type="checkbox" id="impKeep" checked> Keep <b>${esc(S.impFile.name)}</b> as the ${so ? "customer PO document of this order" : "vendor's quotation document"}</label>`;
  $('#impDoc').innerHTML = h;
}
$$('#impSel [data-imps]').forEach(b => b.onclick = () => impSet(b.dataset.imps));
$('#impSelClear').onclick = () => { S.imp.sel = new Set(); $$('#impTable [data-sel]').forEach(x => x.checked = false); $('#impSelAll').checked = false; impSelBar(); };
$('#impSheet').onchange = async () => showMapping(await call('import_sheet', $('#impSheet').value), $('#impSheet').value);
$('#impNoQty').onchange = () => runCheck(); $('#impGst').oninput = debounce(() => runCheck(), 300);
$('#impCheck').onclick = () => runCheck();
async function runCheck() {
  const p = S.imp; if (!p) return;
  const need = [['desc', 'Item / Description'], ['qty', 'Qty']].filter(([k]) => !p.mapping.includes(k)).map(([, l]) => l);
  if (need.length) {
    const why = `Choose the ${need.join(' and ')} column in the drop-downs above the table.`;
    $('#impResult').innerHTML = `<div class="alert warn"><b>Cannot import yet:</b> ${esc(why)}</div>`;
    impWhy(why);
    ['#impAppend', '#impReplace'].forEach(s => $(s).disabled = true); $('#impCheck').disabled = false; return;
  }
  impWhy('');
  const opts = { no_qty_rows: $('#impNoQty').value, default_gst: $('#impGst').value, tax_mode: (S.calc && S.calc.tax_mode) || 'INTRA',
    row_over: p.over || {}, merges: (p.merges || []).filter(g => g.length > 1) };
  let r; try { r = await call('import_apply', p.header_row, p.mapping, opts); } catch (e) { uiErr(e, 'app.runCheck'); impWhy('The check failed: ' + (e.message || 'see the message above') + '. Change the columns or the header row and try again.'); $('#impCheck').disabled = false; return; }
  S.impResult = r;
  paintRowKinds();
  const tc = r.totals_check; const errs = r.flags.filter(f => f.level === 'error').length, warns = r.flags.filter(f => f.level === 'warn').length;
  let h = `<div class="stats"><div class="stat"><b>${r.item_count}</b>line items</div><div class="stat"><b>${r.section_count - (r.sub_count || 0)}</b>sections</div><div class="stat"><b>${r.sub_count || 0}</b>sub-sections</div>
    ${r.deleted ? `<div class="stat"><b>${r.deleted}</b>rows deleted</div>` : ''}<div class="stat"><b>${r.removed.length}</b>total rows left out</div><div class="stat"><b>${warns}</b>warnings</div><div class="stat"><b>${errs}</b>errors</div></div>`;
  r.notes.forEach(n => h += `<div class="alert info">${esc(n)}</div>`);
  if (tc.found) h += tc.mismatch
    ? `<div class="alert err"><b>Totals mismatch:</b> some totals in the sheet don't match the app's calculation (app Sub Total ₹${esc(tc.app_subtotal)}, Grand Total ₹${esc(tc.app_grand_total)}). ${r.deleted ? `The sheet's totals still include the ${r.deleted} row${r.deleted > 1 ? 's' : ''} you deleted, so a difference is expected.` : 'Check the rows below before importing.'}</div>`
    : `<div class="alert ok"><b>Totals verified:</b> all ${tc.found} total rows in the sheet match the app's calculation.</div>`;
  const list = [...r.flags.map(f => `<div class="${f.level}">Row ${esc(f.row)}: ${esc(f.msg)}</div>`),
  ...tc.results.map(t => `<div class="${t.ok ? 'ok' : 'error'}">Row ${t.row} “${esc(t.label)}” = ${esc(t.sheet_value)} — ${esc(t.msg)}</div>`),
  ...r.removed.filter(x => !tc.results.find(t => t.row === x.row)).map(x => `<div class="info">Row ${x.row} removed (summary row): ${esc(x.label)}</div>`)];
  if (list.length) h += `<div class="flags">${list.join('')}</div>`;
  $('#impResult').innerHTML = h;
  $('#impCheck').disabled = false; $('#impAppend').disabled = !r.item_count; $('#impReplace').disabled = !r.item_count;
  impWhy(r.item_count ? (errs ? `${errs} row${errs > 1 ? 's have' : ' has'} errors: see the list below the table.` : '') : 'No line items found: check the header row and the Qty column.');
}
/* ---- row choices in the import table: delete, section, sub-section, item, merge into one line */
const IMP_KIND = { item: ['Item', ''], section: ['Section', 'sec'], sub: ['Sub-section', 'sub'], summary: ['Total row · left out', 'off'],
  del: ['Deleted', 'del'], append: ['Joined to the line above', 'off'], merged: ['Merged into 1 line', 'mrg'], blank: ['Empty', 'off'] };
function paintRowKinds() {
  const p = S.imp, r = S.impResult, k = (r && r.row_kinds) || {};
  const grpOf = {}; (p.merges || []).forEach((g, gi) => g.forEach(x => grpOf[x] = gi));
  $$('#impTable [data-kind]').forEach(c => {
    const i = +c.dataset.kind, kind = (p.over || {})[i] === 'del' ? 'del' : (k[i] || (r ? 'blank' : ''));
    const [lab, cls] = IMP_KIND[kind] || ['…', 'off'];
    c.textContent = lab; c.className = 'rkchip ' + cls + ((p.over || {})[i] ? ' set' : '');
    const tr = c.closest('tr');
    tr.classList.toggle('gone', kind === 'del');
    tr.classList.toggle('mrg', i in grpOf);
    if (i in grpOf) tr.style.setProperty('--g', ['#7C5CFC', '#0E9F6E', '#D97706', '#DB2777', '#0284C7'][grpOf[i] % 5]); else tr.style.removeProperty('--g');
  });
}
function impSelBar() {
  const p = S.imp, n = p.sel.size;
  $('#impSel').hidden = !n;
  if (!n) return;
  $('#impSelN').textContent = `${n} row${n > 1 ? 's' : ''} selected`;
  $('#impSelMerge').disabled = n < 2;
}
function impActions() {
  const n = S.imp.sel.size;
  return [
    { label: n > 1 ? `Delete ${n} rows` : 'Delete row', icon: 'trash', danger: true, act: () => impSet('del') },
    '-',
    { label: 'Make it a section', icon: 'rows', act: () => impSet('section') },
    { label: 'Make it a sub-section', icon: 'rows', act: () => impSet('sub') },
    { label: 'Make it an item', icon: 'box', act: () => impSet('item') },
    { label: 'Merge into one line (one price)', icon: 'merge', disabled: n < 2, act: () => impSet('merge') },
    '-',
    { label: 'Restore the imported data', icon: 'undo', act: () => impSet('reset') }];
}
function impSet(what) {
  const p = S.imp, sel = [...p.sel].sort((a, b) => a - b);
  if (!sel.length) return;
  p.merges = (p.merges || []).map(g => g.filter(x => !sel.includes(x))).filter(g => g.length > 1);   // a row is in one group at most
  sel.forEach(i => { if (what === 'reset' || what === 'merge') delete p.over[i]; else p.over[i] = what; });
  if (what === 'merge') p.merges.push(sel);
  p.sel = new Set(); $$('#impTable [data-sel]').forEach(x => x.checked = false); $('#impSelAll').checked = false;
  impSelBar(); runCheck();
  if (what === 'del') undoToast(`${sel.length} row${sel.length > 1 ? 's' : ''} deleted from the import`, () => { sel.forEach(i => delete p.over[i]); runCheck(); });
}
/* why the import buttons are greyed out, shown next to them (not only below the table, which may be out of view) */
function impWhy(t) {
  const el = $('#impWhy'); el.textContent = t; el.hidden = !t;
}
async function applyImport(mode) {
  const r = S.impResult; if (!r) return;
  if (r.totals_check.mismatch && !await confirmDlg('Totals mismatch', 'The sheet\'s own totals don\'t match the app\'s calculation (the app always uses Qty × Rate). Import anyway?', 'Import')) return;
  if (r.flags.some(f => f.level === 'error') && !await confirmDlg('Errors found', 'Some rows have errors (e.g. Excel formulas with no saved value). Import anyway and fix them by hand?', 'Import')) return;
  const items = r.items.map(i => { const o = clone(i); delete o.src_row; return o; });
  if (items.some(i => Number(i.inst_rate || 0))) S.q.columns = { ...(S.q.columns || {}), inst: true };   // the sheet had installation rates
  // titles typed in the mapper for extra columns (blank -> header text -> 'Column N')
  const exCols = S.imp.mapping.map((m, c) => m === 'extra' ? c : -1).filter(c => c >= 0);
  r.extra_headers = exCols.map((c, k) => ((S.imp.titles || {})[c] ?? '').trim() || (r.extra_headers[k] || '').replace(/^Col \d+$/, '') || ('Column ' + (k + 1)));
  if (mode === 'replace') { S.q.items = items; S.q.extra_headers = r.extra_headers; }
  else {
    const cur = S.q.extra_headers || [];
    if (r.extra_headers.length > cur.length) { S.q.extra_headers = r.extra_headers; S.q.items.forEach(i => { if (i.type !== 'section') i.extras = [...(i.extras || []), ...Array(r.extra_headers.length - (i.extras || []).length).fill('')]; }); }
    S.q.items.push(...items);
  }
  const po = S.imp.pdf && S.imp.pdf.po;
  if ($('#impUsePo') && $('#impUsePo').checked && po) {
    if (po.po_no && !S.q.cust_po_no) S.q.cust_po_no = po.po_no;
    if (po.po_date && !S.q.cust_po_date) S.q.cust_po_date = po.po_date;
    if (po.po_value && !S.q.po_value) S.q.po_value = po.po_value;
    if (po.party_gstin && !S.q.customer.gstin) { S.q.customer.gstin = po.party_gstin; S.q.customer.state_code = po.party_gstin.slice(0, 2); }
  }
  const keep = $('#impKeep') && $('#impKeep').checked && S.impFile;
  $('#impModal').classList.add('hidden'); setDirty(true); bindFields(); renderItems(); recalc();
  if (keep && window.keepImportedFile) window.keepImportedFile(S.impFile);
  toast(`Imported ${r.item_count} items${r.removed.length ? `, removed ${r.removed.length} summary rows` : ''}`);
  if ($('#impHsn').checked) setTimeout(() => autoHsn(true), 300);
}
$('#impReplace').onclick = async () => { if (S.q.items.length && !await confirmDlg('Replace items', `Replace the ${S.q.items.length} existing rows?`, 'Replace')) return; applyImport('replace'); };
$('#impAppend').onclick = () => applyImport('append');

/* ---------- clean pasted text */
$('#btnClean').onclick = async () => {
  const r = await call('clean_items', S.q.items);
  if (r.changed) { S.q.items = r.items; setDirty(true); renderItems(); recalc(); }
  toast(r.changed ? `Tidied text in ${r.changed} row(s)` : 'Text is already clean');
};

/* ================================================================== HSN / SAC */
function hsnFirstLine(it) {
  const lines = (it.desc || '').split('\n').map(x => x.trim()).filter(Boolean)
    .filter(x => !/^(makes?\s*[-:]|tower|block|floor|zone)/i.test(x));
  return (lines[0] || it.desc || '').replace(/[^\w\s&/-]/g, ' ').split(/\s+/).filter(Boolean).slice(0, 4).join(' ');
}
function hsnSearchBox(root, onPick) {
  root.innerHTML = `<div class="row" style="margin-bottom:10px"><input type="text" class="hs_q" placeholder="Enter an item (e.g. dome camera, fire alarm panel) or a code (e.g. 8525)" style="flex:1;min-width:320px"><button class="btn primary hs_go">Search</button></div><div class="hs_res"></div>`;
  const q = $('.hs_q', root), res = $('.hs_res', root);
  const run = async () => {
    const t = q.value.trim(); if (!t) { res.innerHTML = ''; return; }
    res.innerHTML = '<span class="spin"></span>';
    const d = await call('hsn_search', t, 150);
    const block = (title, rows, cols, note) => rows.length ? `<h4 class="hs_h">${title} <span class="muted">(${rows.length})</span></h4>${note ? `<div class="small muted" style="margin:-4px 0 6px">${note}</div>` : ''}
      <table class="tbl hs_tbl"><thead><tr>${cols.map(c => `<th>${c}</th>`).join('')}${onPick ? '<th></th>' : ''}</tr></thead><tbody>${rows.map(r => `<tr><td class="mono"><b>${esc(r.code)}</b></td><td>${esc(r.desc)}${r.make || r.model ? `<div class="muted">${esc([r.make, r.model].filter(Boolean).join(' / '))}</div>` : ''}${r.keywords ? `<div class="muted">keywords: ${esc(r.keywords)}</div>` : ''}</td>${r.quote_no !== undefined ? `<td class="muted">${esc(r.quote_no)}</td>` : ''}${onPick ? `<td><button class="btn sm primary" data-pick="${esc(r.code)}">Use</button></td>` : `<td><button class="iconbtn" data-copy="${esc(r.code)}" title="Copy code">⧉</button></td>`}</tr>`).join('')}</tbody></table>` : '';
    const html = block('Used in earlier quotations', d.history, ['Code', 'Item', 'Quotation'], 'Codes your team already used for this kind of item.')
      + block('HSN rules', d.team, ['Code', 'Description'])
      + block('Official GST list', d.official, ['Code', 'Description'], S.hsnStatus && S.hsnStatus.count ? '' : '');
    res.innerHTML = html || `<div class="empty">No codes found for “${esc(t)}”.${S.hsnStatus && S.hsnStatus.count ? '' : ' Import the official HSN/SAC list (HSN / SAC tab) to search every code.'}</div>`;
  };
  $('.hs_go', root).onclick = run;
  q.onkeydown = e => { if (e.key === 'Enter') run(); };
  res.onclick = e => {
    const p = e.target.closest('[data-pick]'); if (p && onPick) onPick(p.dataset.pick);
    const c = e.target.closest('[data-copy]'); if (c) { navigator.clipboard && navigator.clipboard.writeText(c.dataset.copy); toast('Copied ' + c.dataset.copy); }
  };
  return { set: v => { q.value = v; run(); }, focus: () => q.focus() };
}
async function refreshHsnStatus() {
  S.hsnStatus = await call('hsn_status');
  const st = S.hsnStatus;
  $('#hs_status').innerHTML = st.count
    ? `Official list: <b>${st.count.toLocaleString('en-IN')}</b> codes, imported from <b>${esc(st.filename || '')}</b> on ${esc(dtfmt(st.imported_at))} by ${esc(st.imported_by || '')}. Search works offline.`
    : `<b>Official list not imported yet.</b> 1) Click <b>GST Master Codes page ↗</b> and download the HSN / SAC code list (Excel). 2) Click <b>Import official HSN/SAC list…</b> and choose that file. It is saved on the main PC for everyone and searched offline. Until then, search shows codes from earlier quotations and the team master.`;
}
let hsMain = null;
async function openHsnTab() {
  if (!hsMain) hsMain = hsnSearchBox($('#hs_main'), null);
  if (!SE.hsnDirty) SE.hsn = clone(S.init.hsn || []); renderHsn(); await refreshHsnStatus(); hsMain.focus();
}
$('#hs_open1').onclick = () => call('open_link', 'mastercodes');
$('#hs_open2').onclick = () => call('open_link', 'gst_hsn_search');
$('#hs_import').onclick = () => $('#hs_file').click();
$('#hs_file').onchange = async () => {
  const f = $('#hs_file').files[0]; $('#hs_file').value = ''; if (!f) return;
  $('#hs_status').innerHTML = '<span class="spin"></span> Reading ' + esc(f.name) + '…';
  try { const r = await call('import_hsn_official', f.name, await readFileB64(f)); toast(`Imported ${r.count.toLocaleString('en-IN')} HSN/SAC codes`); } catch (e) { uiErr(e, 'app.js:1214'); }
  refreshHsnStatus();
};
let hsPick = null, pickRow = null;
async function openHsnPick(i) {
  pickRow = i; const it = S.q.items[i];
  if (!hsPick) hsPick = hsnSearchBox($('#hs_pick'), code => {
    const row = S.q.items[pickRow]; row.hsn = code; row.hsn_suggested = false; delete row.hsn_reason;
    $('#hsnModal').classList.add('hidden'); setDirty(true); renderItems(); recalc(); toast(`HSN ${code} set for row ${pickRow + 1}`);
  });
  const nameLine = (it.desc || '').split('\n').map(x => x.trim()).filter(x => x && !/^(makes?\s*[-:]|tower|block|floor|zone)/i.test(x))[0];
  $('#hm_title').textContent = 'HSN / SAC for: ' + (nameLine || 'row ' + (i + 1)).slice(0, 90);
  $('#hsnModal').classList.remove('hidden');
  if (!S.hsnStatus) S.hsnStatus = await call('hsn_status');
  hsPick.set(hsnFirstLine(it)); hsPick.focus();
}
$$('#hsnModal [data-hclose]').forEach(b => b.onclick = () => $('#hsnModal').classList.add('hidden'));

/* ================================================================== SETTINGS */
const SE = { ents: null, cur: 0, terms: null, tcur: 0 };
const ST_HOOKS = {};               // pane -> function that loads it (e.g. Document Numbering)
function setStTab(st) {          // Settings sub-tab: show its pane (the sub-tab bar does the navigation)
  NAV.stTab = st;
  if (ST_HOOKS[st]) ST_HOOKS[st]();
  $$('.settabs button').forEach(x => x.classList.toggle('active', x.dataset.st === st));
  $$('.st-pane').forEach(p => p.classList.toggle('hidden', p.id !== 'st-' + st));
  if (S.view === 'settings') renderNav();
}
$$('.settabs button').forEach(b => b.onclick = () => setStTab(b.dataset.st));
function openSettings() {
  SE.ents = clone(S.init.entities); SE.terms = clone(S.init.terms);
  SE.cur = Math.max(0, SE.ents.findIndex(e => e.id === S.init.last_entity));
  renderEntitySel(); loadEntityForm(); renderTplSel(); loadDefaults();
  $('#f_folder').value = S.init.shared_folder; $('#f_user').value = S.init.user;
  $('#f_browse').disabled = !S.init.native; $('#f_ver').textContent = 'Apex v' + S.init.version + (S.init.native ? '' : ' (browser mode)');
}
function renderEntitySel() { $('#s_entitySel').innerHTML = SE.ents.map((e, i) => `<option value="${i}">${esc(e.short)}</option>`).join(''); $('#s_entitySel').value = SE.cur; }
$('#s_entitySel').onchange = () => { SE.cur = +$('#s_entitySel').value; loadEntityForm(); };
const EF = { s_short: 'short', s_legal: 'legal_name', s_tally_company: 'tally_company', s_address: 'address', s_gstin: 'gstin', s_pan: 'pan', s_cin: 'cin', s_phone: 'phone', s_email: 'email', s_website: 'website', s_extra_id: 'extra_id', s_signatory: 'signatory', s_designation: 'designation', s_bank_acname: 'bank.account_name', s_bank_name: 'bank.name', s_bank_branch: 'bank.branch', s_bank_acc: 'bank.account', s_bank_ifsc: 'bank.ifsc', s_primary: 'primary', s_accent: 'accent', s_jurisdiction: 'jurisdiction', s_einvoice: 'einvoice' };
function loadEntityForm() {
  const e = SE.ents[SE.cur]; e.bank = e.bank || {};
  for (const [id, p] of Object.entries(EF)) { const el = document.getElementById(id); const v = getP(e, p); if (el.type === 'checkbox') el.checked = id === 's_einvoice' ? !!v : v !== false; else el.value = v ?? ''; }
  { const a = S.init.app || {}; $('#s_lineMode').value = a.appbar_line || 'red'; $('#s_lineCustom').value = a.appbar_line_custom || '#D9551F'; $('#s_lineCustomWrap').classList.toggle('hidden', $('#s_lineMode').value !== 'custom'); }
  showAsset('logo', e.logo); showAsset('signature', e.signature); $('#s_swatches').innerHTML = (e._cands || []).map(swatch).join('');
  previewColors(); sGstin(); sSigNote();
}
/* v5.2.3 (decision #9): who signs is decided later - until then the page says what is missing and where it prints */
function sSigNote() {
  const sig = $('#s_signatory').value.trim(), con = ['#s_phone', '#s_email', '#s_website'].some(id => $(id).value.trim());
  const notes = [];
  if (!sig) notes.push('<b>No authorised signatory yet.</b> Quotations and bills of this company print the signature block without a name until one is added here (name and designation). Authorised signatories for <i>letters</i> are added in Office › Letterhead.');
  if (!con) notes.push('<b>No phone, email or website yet.</b> The letterhead takes its addresses and contacts from here; add them so they print on letters.');
  $('#s_sigNote').innerHTML = notes.length ? `<div class="alert warn small">${notes.join('<br>')}</div>` : '';
  $('#s_sigNote').classList.toggle('hidden', !notes.length);
}
['#s_signatory', '#s_phone', '#s_email', '#s_website'].forEach(id => $(id).addEventListener('input', sSigNote));
function swatch(c) { return `<span class="swatch" style="background:${esc(c)}" data-c="${esc(c)}" title="${esc(c)}"></span>`; }
$('#s_swatches').onclick = ev => { const s = ev.target.closest('.swatch'); if (!s) return; const e = SE.ents[SE.cur]; if (ev.shiftKey) e.accent = s.dataset.c; else e.primary = s.dataset.c; loadEntityForm(); };
$('#st-company').addEventListener('input', ev => {
  const p = EF[ev.target.id]; if (!p) return; const e = SE.ents[SE.cur];
  let v = ev.target.type === 'checkbox' ? ev.target.checked : ev.target.value;
  if (['s_gstin', 's_pan', 's_cin', 's_bank_ifsc'].includes(ev.target.id)) v = v.toUpperCase();
  setP(e, p, v); if (ev.target.id === 's_short') renderEntitySel(); if (['s_primary', 's_accent'].includes(ev.target.id)) previewColors(); if (ev.target.id === 's_gstin') sGstin();
});
async function sGstin() { const g = $('#s_gstin').value.trim(); if (!g) { $('#s_gstinMsg').textContent = ''; return; } const r = await call('validate_gstin', g); $('#s_gstinMsg').textContent = (r.ok ? '✓ ' : '⚠ ') + r.message; $('#s_gstinMsg').style.color = r.ok ? 'var(--ok)' : 'var(--err)'; }
async function previewColors() {
  const e = SE.ents[SE.cur]; const r = await call('check_color', e.primary || '#191919');
  const pv = $('#s_preview'); pv.style.background = r.fixed; pv.style.color = '#fff'; pv.style.borderColor = e.accent || '#E67E22';
  $('#s_contrast').innerHTML = r.contrast_in >= 4.5 ? `<span style="color:var(--ok)">✓ White text contrast ${r.contrast_in}:1 (good)</span>`
    : `<span style="color:var(--warn)">Contrast ${esc(r.contrast_in)}:1 is too low for white text – it will be darkened automatically to <b>${esc(r.fixed)}</b> (${esc(r.contrast_fixed)}:1) on save.</span>`;
}
// one line colour for the whole app (v2.11): saved at once as an app setting, not per company
async function saveLine() {
  const app = { ...S.init.app, appbar_line: $('#s_lineMode').value, appbar_line_custom: $('#s_lineCustom').value };
  S.init.app = await call('save_app_settings', app); applyTheme();
}
$('#s_lineMode').onchange = () => { $('#s_lineCustomWrap').classList.toggle('hidden', $('#s_lineMode').value !== 'custom'); saveLine(); };
$('#s_lineCustom').onchange = saveLine;
$('#s_swap').onclick = () => { const e = SE.ents[SE.cur];[e.primary, e.accent] = [e.accent, e.primary]; loadEntityForm(); };
async function showAsset(kind, file) {
  const box = kind === 'logo' ? $('#s_logoBox') : $('#s_sigBox');
  if (!file) { box.innerHTML = `<span class="muted small">${kind === 'logo' ? 'No logo' : 'No signature / stamp'}</span>`; return; }
  const u = await call('get_asset', file).catch(() => '');
  box.innerHTML = u ? `<img src="${u}">` : '<span class="muted small">File missing</span>';
}
let assetKind = 'logo';
$('#s_logoBtn').onclick = () => { assetKind = 'logo'; $('#assetFile').click(); };
$('#s_sigBtn').onclick = () => { assetKind = 'signature'; $('#assetFile').click(); };
$('#s_logoClear').onclick = () => { SE.ents[SE.cur].logo = ''; loadEntityForm(); };
$('#s_sigClear').onclick = () => { SE.ents[SE.cur].signature = ''; loadEntityForm(); };
$('#assetFile').onchange = async () => {
  const f = $('#assetFile').files[0]; $('#assetFile').value = ''; if (!f) return;
  const e = SE.ents[SE.cur]; const r = await call('upload_asset', e.id, assetKind, f.name, await readFileB64(f));
  e[assetKind] = r.file;
  if (r.palette) { e.primary = r.palette.primary; e.accent = r.palette.accent; e._cands = r.palette.candidates; toast('Brand colours selected from the logo – fine-tune below, then Save.'); }
  loadEntityForm();
};
$('#s_addEntity').onclick = async () => {
  const id = await promptDlg('New company', 'Short code (e.g. KA, TN)'); if (!id) return;
  const code = id.trim().toUpperCase().replace(/[^A-Z0-9]/g, ''); if (SE.ents.some(e => e.id === code)) return toast('That code already exists', true);
  const base = clone(SE.ents[0]); Object.assign(base, { id: code, short: 'VijethaArc - ' + code, address: '', gstin: '', state_code: '', logo: base.logo, _cands: [] });
  SE.ents.push(base); SE.cur = SE.ents.length - 1; renderEntitySel(); loadEntityForm();
};
$('#s_delEntity').onclick = async () => {
  if (SE.ents.length < 2) return toast('At least one company is required', true);
  if (!await confirmDlg('Delete company', `Delete “${esc(SE.ents[SE.cur].short)}”? Existing quotations keep their data.`, 'Delete', 'danger')) return;
  SE.ents.splice(SE.cur, 1); SE.cur = 0; renderEntitySel(); loadEntityForm();
};
$('#s_saveEntity').onclick = async () => {
  const clean = SE.ents.map(e => { const o = clone(e); delete o._cands; return o; });
  const saved = await call('save_entities', clean); saved.forEach((e, i) => e._cands = SE.ents[i]._cands);
  SE.ents = saved; S.init.entities = clone(saved); fillStatic(); applyTheme(); loadEntityForm(); toast('Company settings saved for everyone');
};
/* terms templates */
function renderTplSel() { $('#t_sel').innerHTML = SE.terms.map((t, i) => `<option value="${i}">${esc(t.name)}</option>`).join(''); $('#t_sel').value = SE.tcur; renderTpl(); }
function renderTpl() { const t = SE.terms[SE.tcur]; if (!t) { $('#t_list').innerHTML = ''; return; } termsEditor($('#t_list'), t.terms, () => {}); }
$('#t_sel').onchange = () => { SE.tcur = +$('#t_sel').value; renderTpl(); };
$('#t_add').onclick = () => { SE.terms[SE.tcur].terms.push(''); renderTpl(); };
$('#t_new').onclick = async () => { const n = await promptDlg('New template', 'Template name'); if (!n) return; SE.terms.push({ name: n, terms: SE.terms.length ? clone(SE.terms[SE.tcur].terms) : [] }); SE.tcur = SE.terms.length - 1; renderTplSel(); };
$('#t_rename').onclick = async () => { const n = await promptDlg('Rename template', 'Template name', SE.terms[SE.tcur].name); if (!n) return; SE.terms[SE.tcur].name = n; renderTplSel(); };
$('#t_delete').onclick = async () => { if (SE.terms.length < 2) return toast('Keep at least one template', true); if (!await confirmDlg('Delete template', `Delete “${esc(SE.terms[SE.tcur].name)}”?`, 'Delete', 'danger')) return; SE.terms.splice(SE.tcur, 1); SE.tcur = 0; renderTplSel(); };
$('#t_save').onclick = async () => { SE.terms.forEach(t => t.terms = t.terms.filter(x => x.trim())); S.init.terms = clone(await call('save_terms', SE.terms)); fillStatic(); renderTpl(); toast('Templates saved'); };
/* HSN master */
function renderHsn() {
  const f = ($('#h_search').value || '').toLowerCase();
  $('#h_table tbody').innerHTML = SE.hsn.map((r, i) => (!f || (r.keywords + ' ' + r.hsn + ' ' + r.label).toLowerCase().includes(f)) ?
    `<tr data-i="${i}"><td><input type="text" data-h="keywords" value="${esc(r.keywords)}"></td><td><input type="text" data-h="hsn" value="${esc(r.hsn)}"></td><td><input type="text" data-h="label" value="${esc(r.label)}"></td><td><button class="iconbtn" data-hdel>✕</button></td></tr>` : '').join('');
}
$('#h_search').oninput = renderHsn;
function setHsnDirty(v) { SE.hsnDirty = v; const b = $('#h_save'); if (b) { b.classList.toggle('primary', true); b.textContent = v ? 'Save HSN master ● unsaved changes' : 'Save HSN master'; } }
$('#h_table').addEventListener('input', ev => { const el = ev.target; if (!el.dataset.h) return; SE.hsn[+el.closest('tr').dataset.i][el.dataset.h] = el.value; setHsnDirty(true); });
$('#h_table').addEventListener('click', ev => { if (!ev.target.closest('[data-hdel]')) return; SE.hsn.splice(+ev.target.closest('tr').dataset.i, 1); renderHsn(); setHsnDirty(true); });
$('#h_add').onclick = () => { SE.hsn.unshift({ keywords: '', hsn: '', label: '' }); $('#h_search').value = ''; renderHsn(); setHsnDirty(true); $('#h_table tbody input').focus(); };
// leaving HSN Rules with unsaved rule edits asks first
async function leaveHsnOk(target) {
  if (!SE.hsnDirty || (S.view === 'hsn' && target === 'hsn' && NAV.hsnTab === 'master')) return true;
  const r = await dialog('Unsaved HSN rules', '<p>You changed the HSN rules but did not save them.</p>', [{ label: 'Stay', value: 'stay' }, { label: 'Discard', cls: 'danger', value: 'discard' }, { label: 'Save', cls: 'primary', value: 'save' }]);
  if (r === 'stay' || !r) return false;
  if (r === 'save') { try { await saveHsnRules(); } catch (e) { uiErr(e, 'app.leaveHsnOk'); return false; } }
  if (r === 'discard') { SE.hsn = clone(S.init.hsn); setHsnDirty(false); }
  return true;
}
async function saveHsnRules() { SE.hsn = await call('save_hsn_master', SE.hsn); S.init.hsn = clone(SE.hsn); setHsnDirty(false); renderHsn(); toast('HSN master saved for everyone'); }
$('#h_reset').onclick = async () => { if (!await confirmDlg('Reset HSN master', 'Replace the whole list with the built-in rules? Your own rules will be lost.', 'Reset', 'danger')) return; SE.hsn = await call('reset_hsn_master'); S.init.hsn = clone(SE.hsn); setHsnDirty(false); renderHsn(); toast('HSN master reset'); };
$('#h_save').onclick = () => saveHsnRules().catch(() => {});
/* defaults */
function loadDefaults() { const a = S.init.app;
  $('#d_fonts').innerHTML = (S.init.font_sections || []).map(x => `<label class="f">${esc(x.label)}<input type="number" step="0.1" min="6" max="24" data-dfs="${x.key}" value="${(a.font_sizes || {})[x.key] ?? ''}" placeholder="${x.default}"></label>`).join('');
  loadDefCols(); $('#d_validity').value = a.validity_days; $('#d_gst').value = a.default_gst; $('#d_unit').value = a.default_unit; $('#d_tally_tol').value = a.tally_tolerance ?? 1; $('#d_margin').value = a.min_margin_pct ?? 10; $('#d_paydays').value = a.default_pay_days ?? 30; $('#d_ret').value = a.ra_retention_pct ?? 5; $('#d_mob').value = a.ra_mob_recovery_pct ?? 10; $('#d_cancel').value = (a.cancel_users || []).join(', '); $('#d_units').value = (a.units || []).join(', '); $('#d_intro').value = a.intro || ''; $('#d_round').checked = a.round_off !== false; $('#d_rupee').checked = !!a.rupee_in_cells;
  $('#d_gstrates').value = (a.gst_rates || []).join(', '); $('#d_appr_on').checked = a.appr_on !== false; $('#d_appr_margin').value = a.appr_quote_margin_pct ?? 15; $('#d_appr_so').value = a.appr_so_value ?? 2500000; $('#d_appr_po').value = a.appr_po_value ?? 500000; $('#d_appr_cn').checked = a.appr_cn !== false; $('#d_appr_vbill').checked = a.appr_vbill_match !== false; $('#d_appr_vbtol').value = a.appr_vbill_tol_pct ?? 1; $('#d_appr_vpay').value = a.appr_vpay_value ?? 100000; $('#d_appr_expense').value = a.appr_expense_value ?? 100000; $('#d_ap_days').value = a.ap_credit_days ?? 30; $('#d_exc_tally').value = a.exc_tally_days ?? 3; $('#d_exc_unbilled').value = a.exc_unbilled_days ?? 7;
  ownerOptions(a); }
$('#d_save').onclick = async () => {
  const a = Object.assign({}, S.init.app, { validity_days: +$('#d_validity').value || 30, default_gst: +$('#d_gst').value || 0, default_unit: $('#d_unit').value.trim() || 'Nos', tally_tolerance: Math.max(0, Number($('#d_tally_tol').value) || 0), default_pay_days: Math.max(0, Number($('#d_paydays').value) || 0), ra_retention_pct: Math.max(0, Number($('#d_ret').value) || 0), ra_mob_recovery_pct: Math.max(0, Number($('#d_mob').value) || 0), cancel_users: $('#d_cancel').value.split(',').map(s => s.trim()).filter(Boolean), units: $('#d_units').value.split(',').map(s => s.trim()).filter(Boolean), intro: $('#d_intro').value, round_off: $('#d_round').checked, rupee_in_cells: $('#d_rupee').checked, gst_rates: $('#d_gstrates').value.split(',').map(x => Number(x.trim())).filter(x => isFinite(x) && x >= 0 && x <= 100).sort((p, q) => p - q), exc_tally_days: Math.max(0, Number($('#d_exc_tally').value) || 0), appr_on: $('#d_appr_on').checked, appr_quote_margin_pct: $('#d_appr_margin').value.trim(), min_margin_pct: $('#d_appr_margin').value.trim(), appr_so_value: $('#d_appr_so').value.trim(), appr_po_value: $('#d_appr_po').value.trim(), appr_cn: $('#d_appr_cn').checked, appr_vbill_match: $('#d_appr_vbill').checked, appr_vbill_tol_pct: Math.max(0, Number($('#d_appr_vbtol').value) || 0), appr_vpay_value: $('#d_appr_vpay').value.trim(), appr_expense_value: $('#d_appr_expense').value.trim(), ap_credit_days: Math.max(0, Math.round(Number($('#d_ap_days').value) || 0)), exc_unbilled_days: Math.max(0, Number($('#d_exc_unbilled').value) || 0), owner_o2c: $('#d_owner_o2c').value, owner_p2p: $('#d_owner_p2p').value,
    font_sizes: Object.fromEntries($$('#d_fonts input').filter(i => Number(i.value) >= 6 && Number(i.value) <= 24).map(i => [i.dataset.dfs, Number(i.value)])) });
  S.init.app = await call('save_app_settings', a); toast('Settings saved');
};
$('#d_save2').onclick = () => $('#d_save').onclick();
/* default table columns (every new document) */
const DC_ORDER = ['sno', 'desc', 'make', 'model', '#extras', 'hsn', 'qty', 'unit', 'rate', 'disc', 'gst', 'amount'];
const DC_REQUIRED = ['sno', 'desc', 'qty', 'rate', 'amount'], DC_AUTO = ['hsn', 'disc', 'gst'];
const DC_AUTO_TXT = { hsn: 'when a line has a code', disc: 'when a line has a discount', gst: 'when GST rates differ' };
function loadDefCols() {
  const a = S.init.app;
  SE.dc = { titles: Object.assign({}, TITLE_DEFAULTS, a.col_titles || {}), shown: Object.assign({}, a.col_default_shown || {}), extras: [...(a.default_extra_cols || [])] };
  renderDefCols();
}
function renderDefCols() {
  const d = SE.dc, rows = [];
  for (const k of DC_ORDER) {
    if (k === '#extras') {
      d.extras.forEach((h, i) => rows.push(`<tr><td><span class="chip">Extra column</span></td><td><input type="text" data-dcx="${i}" value="${esc(h)}" placeholder="e.g. Remarks"></td><td class="small">Shown</td><td><button class="iconbtn" data-dcdel="${i}" title="Remove this column">✕</button></td></tr>`));
      continue;
    }
    const v = d.shown[k], opt = DC_REQUIRED.includes(k) ? '<span class="small muted">Always printed</span>'
      : `<select data-dcs="${k}">${DC_AUTO.includes(k) ? `<option value="auto"${v === undefined ? ' selected' : ''}>Automatic – ${DC_AUTO_TXT[k]}</option>` : ''}<option value="1"${v === true || (v === undefined && !DC_AUTO.includes(k)) ? ' selected' : ''}>Shown</option><option value="0"${v === false ? ' selected' : ''}>Hidden</option></select>`;
    rows.push(`<tr><td>${esc(TITLE_DEFAULTS[k])}</td><td><input type="text" data-dct="${k}" value="${esc(d.titles[k] || '')}" placeholder="${esc(TITLE_DEFAULTS[k])}"></td><td>${opt}</td><td></td></tr>`);
  }
  $('#dc_table tbody').innerHTML = rows.join('');
}
function readDefCols() {
  const d = SE.dc;
  $$('#dc_table [data-dct]').forEach(i => d.titles[i.dataset.dct] = i.value.trim() || TITLE_DEFAULTS[i.dataset.dct]);
  $$('#dc_table [data-dcx]').forEach(i => d.extras[+i.dataset.dcx] = i.value);
  $$('#dc_table [data-dcs]').forEach(s => { if (s.value === 'auto') delete d.shown[s.dataset.dcs]; else d.shown[s.dataset.dcs] = s.value === '1'; });
  return d;
}
async function saveDefCols(d) {
  const a = Object.assign({}, S.init.app, { col_titles: d.titles, col_default_shown: d.shown, default_extra_cols: d.extras.map(x => x.trim()).filter(Boolean) });
  S.init.app = await call('save_app_settings', a); toast('Default columns saved – new documents will use them');
}
$('#dc_table').addEventListener('click', ev => { const b = ev.target.closest('[data-dcdel]'); if (!b) return; readDefCols(); SE.dc.extras.splice(+b.dataset.dcdel, 1); renderDefCols(); });
$('#dc_add').onclick = () => { readDefCols(); SE.dc.extras.push(''); renderDefCols(); const x = $$('#dc_table [data-dcx]').at(-1); x && x.focus(); };
$('#dc_reset').onclick = async () => { if (!await confirmDlg('Reset default columns', 'Go back to the built-in column titles, automatic HSN / Disc % / GST %, and no extra columns?', 'Reset')) return; SE.dc = { titles: Object.assign({}, TITLE_DEFAULTS), shown: {}, extras: [] }; renderDefCols(); };
$('#dc_save').onclick = () => saveDefCols(readDefCols());
$('#btnDefCols').onclick = async () => {
  const q = S.q, cols = q.columns || {};
  const shown = Object.fromEntries(['make', 'model', 'hsn', 'unit', 'disc', 'gst'].filter(k => cols[k] !== undefined).map(k => [k, !!cols[k]]));
  const titles = Object.fromEntries(Object.keys(TITLE_DEFAULTS).map(k => [k, titleOf(k)]));
  const extras = cols.extras === false ? [] : (q.extra_headers || []).map(x => (x || '').trim()).filter(Boolean);
  const list = Object.keys(TITLE_DEFAULTS).filter(k => DC_REQUIRED.includes(k) || colShown(k)).map(k => esc(titles[k])).concat(extras.map(esc));
  if (!await confirmDlg('Use these columns as the default?', `Every <b>new</b> document will start with these columns:<br><b>${list.join(' · ')}</b><br><br>Documents already saved do not change. You can edit the defaults in Settings › Documents &amp; PDF Defaults.`, 'Use as Default')) return;
  SE.dc = { titles, shown, extras }; await saveDefCols(SE.dc);
};
/* folder */
$('#f_browse').onclick = async () => { const p = await call('browse_folder'); if (p) $('#f_folder').value = p; };
$('#f_open').onclick = () => call('open_data_folder', '');
$('#f_save').onclick = async () => {
  if (S.dirty && !await confirmDlg('Unsaved changes', 'Switching folders will discard unsaved changes in the open document. Continue?', 'Continue')) return;
  if (S.init.edition === 'test' && /onedrive|google ?drive|^\\\\/i.test($('#f_folder').value) &&
    !await confirmDlg('Test build', 'This is the TEST build. The folder you picked looks like a shared / cloud folder. Opening it re-arranges it into the v2.1 layout and stops older versions from using it. To test safely, copy the main PC into Documents and point the test build at the copy.<br><br>Use this folder anyway?', 'Use it anyway', 'danger')) return;
    await call('set_local', $('#f_folder').value, $('#f_user').value); S.q = null; S.dirty = false;
  S.stash = {}; await boot(); await goTab('settings:folder'); toast('Now using: ' + S.init.shared_folder);
};

/* ------------------------------------------------------------------ start */
function start() { boot().catch(e => { document.body.insertAdjacentHTML('afterbegin', `<div class="alert err" style="margin:10px">Could not start: ${esc(e.message)}</div>`); }); }
/* start() is called at the end of auth.js, the last script, so every part of the screen is loaded first */

$('#oNumbering').onclick = () => goTab('settings:series');

async function ownerOptions(a) {               // process owners: selected from the active users (v2.13)
  let us = [];
  if (typeof isAdmin === 'function' && isAdmin()) try { us = ((await call('list_users')).users || []).filter(u => u.active !== false); } catch (e) { uiErr(e, 'app.js:1426'); }
  for (const [id, cur] of [['#d_owner_o2c', a.owner_o2c], ['#d_owner_p2p', a.owner_p2p]]) {
    const sel = $(id); if (!sel) continue;
    sel.innerHTML = '<option value="">First Admin</option>' + us.map(u => `<option value="${esc(u.id)}">${esc(u.name)}</option>`).join('');
    sel.value = cur || '';
  }
}
