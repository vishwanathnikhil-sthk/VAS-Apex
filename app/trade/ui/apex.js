/* Apex: what its own modules add to the pages that came from Compass. Loaded last.
   Projects, Accounts and the office pages are Apex's own. They open in the same window, under the same sidebar. */
const AX = { path: '/projects', pages: {}, title: '' };
const AX_ICON = {
  projects: { o: '<path class="o" d="M4 6h9M8 12h9M12 18h8"/>', f: '<path class="f" d="M4 6h9M8 12h9M12 18h8"/>', d: '' },
  accounts: { o: '<path class="o" d="M5 3h12a2 2 0 0 1 2 2v16H7a2 2 0 0 1-2-2zM5 18a2 2 0 0 1 2-2h12"/>', f: '<path class="f" d="M5 3h12a2 2 0 0 1 2 2v13H7a2 2 0 0 0-2 1z"/>', d: '<path class="d" d="M9 7h6M9 11h6"/>' },
};
Object.assign(VI, AX_ICON);
(() => {
  const P = {
    'apex:/projects': ['All Projects', 'jobs | sites'], 'apex:/timeline': ['Timeline', 'gantt | schedule'], 'apex:/workspace': ['My Workspace', 'my work | my tasks | to do | snags | follow-up | reminders'], 'apex:/orders': ['Goods Receipts', 'receive | material | GRN | delivery'], 'apex:/expenses': ['Site Expenses', 'claims | reimbursement | travel | petty cash'], 'apex:/subcontractors': ['Subcontractors', 'work orders | labour | retention | measurement'], 'apex:/team': ['Team Tasks', 'assign | delegate | productivity | recurring | kpi'],
    'apex:/accounts': ['Profit And Loss', 'results | profit and loss | P&L'], 'apex:/accounts/sheet': ['Balance Sheet', ''], 'apex:/accounts/trial': ['Trial Balance', 'ledger'],
    'apex:/accounts/entries': ['Day Book', 'entries | journal | voucher'], 'apex:/accounts/bank': ['Bank Reconciliation', 'bank reconciliation | BRS | bank book'], 'apex:/payments': ['Payments Register', 'other payments | rent | salary | tax'], 'apex:/receipts': ['Receipts Register', 'money received | capital | loan | interest'], 'apex:/accounts/chart': ['Chart Of Accounts', 'ledger list'],
    'apex:/accounts/ages': ['Ageing Analysis', 'who owes what | ageing'], 'apex:/accounts/gst': ['GST And TDS', 'GSTR-3B'], 'apex:/accounts/vendors': ['Vendor Tax Details', 'MSME | Udyam | reverse charge | RCM | TDS rate'], 'apex:/cash': ['Cash Flow Forecast', 'cash flow'], 'apex:/accounts/close': ['Month-End Closing', 'month close | lock'],
    'apex:/users': ['Users', 'people | roles | passwords'], 'apex:/pcs': ['PCs', 'join code | computers'], 'apex:/system': ['Backups And Error Log', 'system | restore'], 'apex:/settings': ['Projects And Accounts Settings', 'holidays | limits'],
  };
  Object.assign(PAGE_NAMES, P);
  const cat = (c, d, tabs) => ({ c, d, pages: tabs.map(t => [PAGE_NAMES[t][0], t]) });
  NAV3.unshift( { g: 'projects', name: 'Projects', icon: 'projects', cats: [cat('Delivery', 'Projects from order to handover', ['apex:/projects', 'apex:/subcontractors', 'apex:/expenses', 'apex:/timeline', 'apex:/orders', 'apex:/team', 'apex:/workspace'])] });
  NAV3.splice(NAV3.findIndex(m => m.g === 'insights'), 0, { g: 'accounts', name: 'Accounts', icon: 'accounts', cats: [cat('Books', 'The accounts by service line',
    ['apex:/accounts', 'apex:/accounts/sheet', 'apex:/accounts/trial', 'apex:/accounts/entries', 'apex:/payments', 'apex:/receipts', 'apex:/accounts/bank', 'apex:/accounts/chart', 'apex:/accounts/ages', 'apex:/accounts/gst', 'apex:/accounts/vendors', 'apex:/cash', 'apex:/accounts/close'])] });
  NAV3.find(m => m.g === 'settings').cats.push(cat('Office', 'People, PCs and backups', ['apex:/users', 'apex:/pcs', 'apex:/system', 'apex:/settings']));
  // pages of Compass that Apex does another way
  const gone = new Set(['settings:users', 'settings:folder', 'settings:backup', 'settings:atlas', 'handoffs', 'bankrec', '#rep:no_project']);
  NAV3.forEach(m => { m.cats.forEach(c => { c.pages = c.pages.filter(p => !gone.has(p[1])); }); m.cats = m.cats.filter(c => c.pages.length); });
  gone.forEach(t => { const b = document.querySelector(`.settabs [data-st="${t.split(':')[1]}"]`); if (b && t.startsWith('settings:')) b.remove(); });
  GROUPS.projects = [['apex:/projects', 'All Projects']];
})();
/* which page of Apex's own is on screen */
const _currentTab_ax = currentTab;
currentTab = function () { return S.view === 'apex' ? 'apex:' + AX.tab : _currentTab_ax(); };
const _canTab_ax = canTab;
canTab = function (t) { if (!t.startsWith('apex:')) return _canTab_ax(t); const p = t.slice(5).split(/[?#]/)[0], all = (S.init || {}).apex || []; return !!me() && (all.includes(p) || !PAGE_NAMES['apex:' + p] && all.some(x => p.startsWith(x + '/'))); };
const _goTab_ax = goTab;
goTab = async function (tab) {
  if (!tab.startsWith('apex:')) return _goTab_ax(tab);
  return axOpen(tab.slice(5));
};
/* the sidebar entry that an address belongs to: /projects/3/plan is under All Projects */
function axTabOf(path) {
  const p = path.split(/[?#]/)[0], all = S.init.apex || [], more = { '/tasks': '/projects', '/extra': '/projects', '/accounts/ledger': '/accounts/trial', '/accounts/journal': '/accounts/entries' };
  for (const [k, v] of Object.entries(more)) if (p.startsWith(k)) return v;
  return all.filter(x => p === x || p.startsWith(x + '/')).sort((a, b) => b.length - a.length)[0] || AX.tab || '/projects';
}
async function axOpen(path) {
  if (!/^\/(?![\/\\])[^\\\u0000-\u001f\u007f]*$/.test(String(path || ''))) return toast('That address is not part of Apex.', true);      // an address of Apex itself and nothing else
  if (S.view === 'apex' && !(await axLeave())) return;      // from one page in the frame to another
  const was = AX.tab; AX.tab = axTabOf(path);
  if (!(await show('apex'))) { AX.tab = was; return; }
  const f = $('#apexFrame'); f.contentWindow.location.replace(path);
  renderNav();
}
/* called by the page inside the frame when it opens, and for a link that leads to a sales, purchase or billing page */
window.apexShown = path => { if (S.view !== 'apex') return; AX.path = path; const t = axTabOf(path); if (t !== AX.tab) { AX.tab = t; renderNav(); } };
window.apexGo = async what => {
  const [kind, id] = String(what).split(':');
  if (kind === 'page') return goPage(what.slice(5));
  try { await (typeof openAny === 'function' ? openAny(kind, id) : OPENER[kind](id)); } catch (e) { toast(String(e.message || e), true); }
};
async function axLeave() {              // a form half filled inside the frame
  const w = $('#apexFrame').contentWindow, ask = new w.Event('beforeunload', { cancelable: true }); w.dispatchEvent(ask);
  if (!ask.defaultPrevented || w.axLeft) return true;
  const ok = await confirmDlg('Leave this page?', 'Your entries on it are not saved.', 'Leave');
  if (ok) { w.axLeft = true; w.location.replace('about:blank'); }      // asked once, also when the next page asks again at once
  return ok;
}
LEAVE_GUARDS.push(async view => S.view !== 'apex' || view === 'apex' || axLeave());
/* inside the Apex program: its own title bar buttons, drawn as Compass draws them. Apex tells the window by message. */
const winTell = (what, arg) => { if (window.chrome && window.chrome.webview) window.chrome.webview.postMessage(['apex', JSON.stringify([what, arg || '']), '']); };
v5WinInit = () => {
  if (V5W.on || document.documentElement.dataset.window !== 'own') return;
  V5W.on = true; document.body.classList.add('v5frameless'); document.documentElement.classList.add('v5frameless', 'v5region');
  const box = document.createElement('div'); box.id = 'v5Win'; box.className = 'v5win'; box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'Window');
  box.innerHTML = `<button type="button" data-w="min" aria-label="Minimise" title="Minimise">${v5svg(V5WI.min)}</button><button type="button" data-w="max" aria-label="Full size or smaller" title="Full size or smaller">${v5svg(V5WI.max)}</button><button type="button" class="v5wx" data-w="close" aria-label="Close" title="Close">${v5svg(V5WI.x)}</button>`;
  document.body.appendChild(box);
  box.addEventListener('click', async e => {
    const b = e.target.closest('[data-w]'); if (!b) return;
    if (b.dataset.w === 'close' && !(await leaveAnyEditorOk())) return;
    winTell(b.dataset.w);
  });
  for (const d of ['n', 'ne', 'nw']) {       // the top edge and corners; Windows keeps the others
    const h = document.createElement('div'); let from = null; h.className = 'v5edge v5e-' + d; h.setAttribute('aria-hidden', 'true'); document.body.appendChild(h);
    h.addEventListener('pointerdown', e => { if (e.button || V5W.max) return; from = [e.screenX, e.screenY]; h.setPointerCapture(e.pointerId); winTell('grab'); });
    h.addEventListener('pointermove', e => { if (from) winTell('pull', [d, e.screenX - from[0], e.screenY - from[1]]); });
    ['pointerup', 'pointercancel'].forEach(n => h.addEventListener(n, () => { from = null; }));
  }
};
/* the window's own size tells whether it is full size: then the edges do not pull, and the button shows the way back */
const winFull = () => {
  if (!V5W.on || document.documentElement.dataset.window !== 'own') return;
  V5W.max = window.outerWidth >= screen.availWidth - 1 && window.outerHeight >= screen.availHeight - 1; document.body.classList.toggle('v5max', V5W.max);
  const b = document.querySelector('#v5Win [data-w="max"]'); if (b) { b.innerHTML = v5svg(V5W.max ? V5WI.rest : V5WI.max); b.title = V5W.max ? 'Smaller' : 'Full size'; b.setAttribute('aria-label', b.title); }
};
addEventListener('resize', winFull); setTimeout(winFull, 1500);
/* a finished PDF opens over the page; anything else is saved through the window's own save box */
window.apexFiles = files => {
  files.forEach(f => {
    if (!/^\/(?!\/)/.test(String(f.url || ''))) return;        // only this Apex's own files
    if (f.type !== 'application/pdf') { const a = document.createElement('a'); a.href = f.url; a.download = f.name; document.body.appendChild(a); a.click(); a.remove(); return; }
    let b = $('#axPaper');
    if (!b) {
      b = document.createElement('dialog'); b.id = 'axPaper'; b.setAttribute('aria-labelledby', 'axPaperH');
      b.innerHTML = '<div class="axhead"><h2 id="axPaperH"></h2><a class="btn" id="axSave">Save a copy</a><button type="button" class="btn primary" id="axShut">Close</button></div><iframe title="PDF"></iframe>';
      document.body.appendChild(b); $('#axShut').onclick = () => b.close(); b.addEventListener('close', () => { b.querySelector('iframe').src = 'about:blank'; });
    }
    $('#axPaperH').textContent = f.name; $('#axSave').href = f.url + (f.url.includes('?') ? '&' : '?') + 'save=1'; b.querySelector('iframe').src = f.url + '#navpanes=0'; if (!b.open) b.showModal();
  });
};
window.sentenceWords = sentence;
/* a challan, goods received note, debit note, vendor bill, vendor payment or cost sheet that a colleague has open: it can be read, and is changed only by them */
const _applyPerms_ax = applyPerms;
applyPerms = function () {
  _applyPerms_ax();
  const v = $('#view-' + S.view), mine = LK_MORE[S.view], other = !!mine && lockedOther();
  $$('[data-axheld]').forEach(e => { if (!other || e.parentElement !== v) { e.inert = false; e.removeAttribute('data-axheld'); } });
  $$('.axheldbar').forEach(b => { if (!other || b.parentElement !== v) b.remove(); });
  if (!other || !v) return;
  if (!v.querySelector('.axheldbar')) v.insertAdjacentHTML('afterbegin', `<div class="axheldbar" role="status">🔒 Currently being edited by <b>${esc(LK.other.by)}</b>. You can read it here, so nothing is overwritten. <button type="button" class="btn sm" id="lkAgain">Check again</button></div>`);
  [...v.children].forEach(e => { if (!e.classList.contains('axheldbar')) { e.inert = true; e.setAttribute('data-axheld', ''); } });
};
/* a payment to a vendor: how much TDS to be deducted now, from the vendor's tax details and the bills of this year */
const _renderVP_ax = renderVP;
renderVP = function () {
  _renderVP_ax();
  const d = AP.vp; let b = $('#axTds');
  if (!b) { b = document.createElement('div'); b.id = 'axTds'; b.className = 'axtds'; b.setAttribute('role', 'status'); $('#vpBills').insertAdjacentElement('afterend', b); }
  b.hidden = true; if (!vpEditable() || !d.vendor.name) return;
  const asked = d.vendor.name;
  fetch('/accounts/tds-now?vendor=' + encodeURIComponent(asked), { credentials: 'same-origin' }).then(r => r.ok ? r.json() : { known: false }).then(t => {
    if (!t.known || AP.vp !== d || d.vendor.name !== asked) return;
    const need = Number(t.amount), first = (d._open || []).find(x => num(x.balance) > 0);
    if (!t.checked) b.innerHTML = 'The tax details of this vendor are not checked yet. <button type="button" class="btn sm" data-axtds="card">Check Them</button>';
    else if (!t.kind) return;
    else if (!need) b.textContent = `TDS on ${t.kind.toLowerCase()}: no deduction due now.`;
    else b.innerHTML = `TDS to be deducted now: <b>₹ ${esc(t.show)}</b> (${esc(t.kind)}, ${esc(t.pct)}%). ${first ? '<button type="button" class="btn sm" data-axtds="use">Use It</button>' : 'Enter it when the bill is booked.'}`;
    b.hidden = false;
    b.onclick = e => {
      const x = e.target.closest('[data-axtds]'); if (!x) return;
      if (x.dataset.axtds === 'card') return axOpen('/accounts/vendors?q=' + encodeURIComponent(asked));
      let left = need; const ahead = Math.max(0, vpTotals().advance); d.tds_kind = t.kind; d.allocations = d.allocations || [];
      for (const r of d._open || []) {
        let a = d.allocations.find(y => y.bill_id === r.id); if (!a) { a = { bill_id: r.id, amount: '', tds: '' }; d.allocations.push(a); }
        const cut = Math.min(left, num(r.balance)); a.tds = cut > 0 ? String(r2(cut)) : ''; left -= cut;
        if (num(a.amount) + num(a.tds) > num(r.balance)) a.amount = String(r2(num(r.balance) - num(a.tds)));
      }
      d.allocations = d.allocations.filter(a => num(a.amount) || num(a.tds)); if (num(d.amount)) d.amount = String(r2(d.allocations.reduce((s, a) => s + num(a.amount), 0) + ahead));
      AP.vpDirty = true; renderVP();
    };
  }).catch(e => uiErr(e, 'apex.tds'));
};
/* a page of the government's site is opened by the person, in their own browser */
[['#hs_open1', 'https://einvoice1.gst.gov.in/Others/MasterCodes'], ['#hs_open2', 'https://services.gst.gov.in/services/searchhsnsac']].forEach(([b, a]) => { const e = $(b); if (!e) return; e.title = 'Copies the address, for your browser'; e.onclick = async () => { try { await navigator.clipboard.writeText(a); toast('Address copied. Paste it in your browser.'); } catch (x) { toast('Open this in your browser: ' + a, false, 12000); } }; });
/* sign-in, people and the window belong to Apex */
switchUser = async () => { if (!(await leaveAnyEditorOk())) return; if (typeof releaseLock === 'function') releaseLock(); const f = document.createElement('form'); f.method = 'post'; f.action = '/sign-out'; f.innerHTML = `<input name="csrf" value="${esc(window.__TOKEN)}">`; document.body.appendChild(f); f.submit(); };
changeMyPin = () => axOpen('/password');
showSignIn = () => { location.href = '/sign-in'; };
idleReset = () => {};

/* ================================================================== service line: one field on a document, and one on each section of a mixed job */
function slineOpts(v) { return Object.entries((S.init || {}).lines || {}).map(([k, n]) => `<option value="${k}"${k === v ? ' selected' : ''}>${esc(n)}</option>`).join(''); }
function costOpts() {
  const by = {}; (S.init.costs || []).forEach(([c, n, g]) => (by[g] = by[g] || []).push(`<option value="${c}">${esc(n)}</option>`));
  return Object.entries(by).map(([g, o]) => `<optgroup label="${esc(g)}">${o.join('')}</optgroup>`).join('');
}
const _bindFields_ax = bindFields;
bindFields = function (...a) {
  const r = _bindFields_ax.apply(this, a), s = $('#q_sline');
  if (s && S.q) { s.innerHTML = '<option value="">Choose</option>' + slineOpts(S.q.sline); s.value = S.q.sline || ''; s.disabled = !!(S.q.so_id && S.kind !== 'so' && S.kind !== 'po' && S.kind !== 'vq') && !!S.q.sline; }
  return r;
};
$('#q_sline').addEventListener('change', e => { S.q.sline = e.target.value; setDirty(true); });
$('#itemsTable').addEventListener('change', e => { const s = e.target.closest('[data-secline]'); if (s) { const it = S.q.items[+s.dataset.secline]; if (s.value) it.sline = s.value; else delete it.sline; setDirty(true); } });

/* ================================================================== from a project to its documents */
const _apexGo_ax = window.apexGo;
window.apexGo = async (what, more) => {
  const k = what.indexOf(':'); if (k < 0) return _apexGo_ax(what);
  const kind = what.slice(0, k), id = what.slice(k + 1);
  try {
    if (kind === 'ra') {
      if (!(await leaveAnyEditorOk())) return axBack();
      const d = await call('bill_from_order', 'ra_bill', id);
      d.items.forEach(it => { if (it.type !== 'section' && more && more[it.so_line]) it.qty = more[it.so_line]; });
      loadRa(d, true); return toast('The measured quantities are filled in. Check them, then Save and Issue.', false, 6000);
    }
    if (kind === 'so') return await orderForProject((more || {}).project);
    if (kind === 'po') {
      if (!(await leaveAnyEditorOk())) return axBack();
      await ensureVendors();
      const d = id ? await call('vendor_doc_from_order', 'vendor_po', id, []) : await call('new_vendor_doc', 'vendor_po', null);
      if (more && more.items) { d.items = more.items; d.delivery_date = d.delivery_date || more.due; }
      if (more && more.project) pjPut('po', d, (await pjLoad(true)).find(p => p.ref === more.project));
      loadVendor('po', d, true, 'New Vendor PO'); return toast(more && more.items ? 'The selected material is filled in. Choose the vendor and check the rates.' : 'Choose the vendor and add the items.', false, 6000);
    }
    if (kind === 'cust') { V4.c3pick = id; return goTab('cust360'); }
    if (kind === 'apex') return axOpen(id);
  } catch (e) { uiErr(e, 'apex.go'); toast(String(e.message || e), true); return axBack(); }
  return _apexGo_ax(what);
};
/* the frame is on the "Opening" page: take it back to where the person was */
function axBack() { if (S.view === 'apex' && AX.path) $('#apexFrame').contentWindow.location.replace(AX.path); }
window.apexShown = path => {
  if (S.view !== 'apex') return;
  const f = $('#apexFrame'); if (f.contentDocument && f.contentDocument.querySelector('[data-go]')) return;       // a doorway, not a page
  AX.path = path; const t = axTabOf(path); if (t !== AX.tab) { AX.tab = t; renderNav(); }
  const tree = V5.tree || v5Tree(), w = v5Where(tree), x = w && tree.find(y => y.m.g === w.m), c = f.contentDocument?.querySelector('.crumb');
  if (c) c.textContent = x ? `${x.m.name} › ${x.groups[w.g].name}` : 'Home › My workspace';
};

/* ================================================================== My Desk: dark, with projects and the money of each service line */
const axRs = p => { const v = p / 100, a = Math.abs(v); return '₹ ' + (a >= 1e7 ? (v / 1e7).toFixed(2) + ' Cr' : a >= 1e5 ? (v / 1e5).toFixed(2) + ' L' : Math.round(v).toLocaleString('en-IN')); };
const _v5Paint_ax = v5Paint;
v5Paint = function () {
  const at = document.activeElement, held = at && at.closest('#v5home') ? ['data-mapgo', 'data-axview', 'data-i'].map(k => at.getAttribute(k) && `[${k}="${CSS.escape(at.getAttribute(k))}"]${at.dataset.node ? `[data-node="${at.dataset.node}"]` : ''}`).find(Boolean) : '';
  _v5Paint_ax();
  setTimeout(() => { const b = held && document.activeElement === document.body && document.querySelector('#v5home ' + held); if (b) b.focus(); }, 0);      // fresh figures do not take the keyboard away
  const d = V5.data, h = $('#v5home'); if (!d || !h) return;
  const g = h.querySelector('.v5grid'); if (!g) return;
  mapPaint(); if (AXI.go) AXI.go();
  if (d.strip && (d.money || []).length) g.insertAdjacentHTML('beforebegin', `<section class="axstrip" aria-label="Financial position">${d.money.map(m => `<button type="button" data-axgo="${esc(m.go)}"><span>${esc(m.name)}</span><b>${axRs(m.value)}</b></button>`).join('')}</section>`);
  if ((d.lines || []).length) {
    const top = Math.max(1, ...d.lines.flatMap(l => [l.quoted, l.orders, l.receive]));
    const cell = (v, c) => `<td><span class="axbarv">${v ? axRs(v) : '<i>Nil</i>'}</span><span class="axbar ${c}" style="width:${v > 0 ? Math.max(2, v / top * 100).toFixed(1) : 0}%"></span></td>`;
    h.querySelector('.v5desk').insertAdjacentHTML('beforeend', `<div class="axlines"><h2>Service lines</h2><table><thead><tr><th scope="col">Line</th><th scope="col">Quoted, open</th><th scope="col">Order book</th><th scope="col">Receivable</th></tr></thead><tbody>${d.lines.map(l => `<tr><th scope="row">${esc(l.name)}</th>${cell(l.quoted, 'q')}${cell(l.orders, 'o')}${cell(l.receive, 'r')}</tr>`).join('')}</tbody></table></div>`);
  }
  if ((d.jobs || []).length) h.querySelector('.v5col').insertAdjacentHTML('afterbegin', `<section class="v5card" aria-labelledby="axJobsH"><h2 id="axJobsH">Next handovers</h2><div class="axjobs keepcase">${d.jobs.slice(0, 5).map(j => `<button type="button" data-axgo="/projects/${+j.id}"><b>${esc(j.title)}</b><span>${dfmt(j.handover)}${j.late ? ` · <em>${j.late} day${j.late > 1 ? 's' : ''} late</em>` : ''}</span><i class="axprog"><i style="width:${+j.done}%"></i></i></button>`).join('')}</div></section>`);
};
$('#view-home').addEventListener('click', e => { const b = e.target.closest('[data-axgo]'); if (b) window.apexGo('apex:' + b.dataset.axgo); });
/* a link that opened the window at a document: /app/#go=invoice:... */
const _boot_ax = boot;
boot = async function () {
  const m = /^#go=([^&]+)(?:&more=([\w-]+))?$/.exec(location.hash); if (m) { history.replaceState(null, '', '/app/'); window.axGoing = true; }
  try { await _boot_ax(); } finally { requestAnimationFrame(() => AXI.go && AXI.go()); }      // a page other than My Desk was first
  if (!m) return;
  let more = null; if (m[2]) { try { more = await (await fetch('/app-more/' + m[2], { credentials: 'same-origin' })).json(); } catch (e) { uiErr(e, 'apex.more'); } }
  window.apexGo(decodeURIComponent(m[1]), more);
};
/* a quotation, order or PO that has gone out keeps its lines and prices (the save is refused otherwise). Say so before anybody types */
onHook('editor:loaded', () => {
  $$('.gonebar').forEach(e => e.remove());
  const q = S.q || {}, st = q.status || 'Draft', how = q.id && { quote: st !== 'Draft' && 'Press <b>Revise</b> to create the next revision.', po: st !== 'Draft' && (st === 'Cancelled' ? 'Create a new one instead.' : 'Press <b>Amend</b> to change it.'), so: ['Closed', 'Cancelled'].includes(st) && (st === 'Closed' ? 'Re-open it first.' : 'Create a new one instead.') }[S.kind];
  if (how) $('#view-editor').insertAdjacentHTML('afterbegin', `<div class="gonebar" role="status">🔒 This ${{ quote: 'quotation', po: 'vendor PO', so: 'sales order' }[S.kind]} is ${esc(st.toLowerCase())}: its lines, prices, party and date stay as they are. Notes can change. ${how}</div>`);
});
/* ================================================================== regular work: a task for a person, from anywhere. On a record, the task is linked to it */
const AX_REF = { quote: 'quote', so: 'order', vq: 'vendor_quote', po: 'vendor_po', pi: 'proforma', inv: 'invoice', cn: 'credit_note', ra: 'ra_bill', rc: 'receipt', dc: 'delivery_challan', mir: 'mir', grn: 'goods_receipt', vbill: 'vendor_bill', vpay: 'vendor_payment' };
function axRecord() {                // [kind:id, its name, the customer or vendor] of the record on screen
  const name = d => [d.doc_no || d.quote_no || 'Draft', (d.customer || d.vendor || {}).name || d.company || ''];
  if (S.view === 'orderview' && DD.ov) return ['order:' + DD.ov.order.id, ...name(DD.ov.order)];
  if (S.view === 'letteredit' && LT.d && LT.d.id) return ['letter:' + LT.d.id, LT.d.doc_no || 'Letter', (LT.d.to || {}).org || (LT.d.to || {}).name || ''];
  if (S.view === 'apex') { const m = /^\/projects\/\d+/.exec(AX.path || ''), h = m && $('#apexFrame').contentDocument?.querySelector('h1'); return m ? [m[0], h ? h.textContent : 'Project', ''] : null; }
  const w = lockWant(), kind = w && AX_REF[w.kind]; if (!kind || !/^[0-9a-f]{32}$/.test(w.id)) return null;
  return [`${kind}:${w.id}`, ...name(S.view === 'editor' ? S.q : S.view === 'raedit' ? BL.ra : S.view === 'rcedit' ? BL.rc : LK_MORE[S.view][2]())];
}
function axAssign(rec, kind) {
  const q = new URLSearchParams(kind ? { kind } : {}); rec = rec === undefined ? axRecord() : rec;
  if (rec) { q.set('ref', rec[0]); q.set('ref_name', rec[1]); if (rec[2]) q.set('party', rec[2]); }
  return axOpen('/workspace/new' + (q.size ? '?' + q : ''));
}
(() => {
  const b = document.createElement('button'); b.type = 'button'; b.id = 'axTask'; b.className = 'helpbtn'; b.title = 'Assign a task. On a document, the task is linked to it'; b.setAttribute('aria-label', 'Assign a task');
  b.innerHTML = '<svg class="uic" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h8"/><path d="M8.5 11.5l3 3L20 6"/></svg>'; b.onclick = () => axAssign();
  $('#helpBtn').insertAdjacentElement('beforebegin', b);
  CK_ACTIONS.splice(CK_ACTIONS.findIndex(a => a.icon === 'switch'), 0, { label: 'Assign a task', need: 'tab:apex:/workspace', icon: 'plus', go: () => axAssign(null) }, { label: 'New follow-up', need: 'tab:apex:/workspace', icon: 'plus', go: () => axAssign(null, 'Follow-Up') });
  ['lead', 'tender', 'letter', 'delivery_challan', 'mir', 'goods_receipt', 'vendor_debit_note'].forEach(k => { OPENER[k] = id => openAny(k, id); }); OPENER.apex = url => axOpen(url);
})();
/* one main PC serves every PC, and users are kept on Apex's own page: these two cards of Compass have no meaning here. Folders open on the main PC only */
x43PaintRelease = async () => { const c = $('#x43Release'); if (c) c.remove(); }; x43PaintAccess = async () => { const c = $('#x43Access'); if (c) c.remove(); };
{ const b = $('#ovAttFolder'); if (b) b.remove(); }
/* a role that prepares or reads no sales, purchase or billing record sees only the pages of its projects */
const _canTab_work = canTab;
canTab = function (t) {
  if (!t.startsWith('apex:') && t !== 'home' && t !== 'help' && me() && !isAdmin() && !['quote', 'so', 'vq', 'po', 'vbill', 'vpay', 'proforma', 'invoice', 'receipt', 'masters', 'letter'].some(a => can(a))) return false;
  return _canTab_work(t);
};
/* every file is in now */
startWhenLoaded();
