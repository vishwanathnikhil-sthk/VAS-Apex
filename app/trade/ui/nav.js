/* Apex navigation (v3): dark icon rail + full menu (click, can be docked) + rail pop-outs, a dark category button
   with its pages as pills, and a strip of open documents. The pages themselves are the existing views; every page
   is still reached with goTab(<tab key>), so nothing else in the app changes. */
const NAV3 = [
  { g: 'sales', name: 'Sales', icon: 'sales', cats: [
    { c: 'Quotations', d: 'Prepare, send and track quotations', pages: [['Quotations', 'register']] },
    { c: 'Sales Orders', d: 'Customer POs and order delivery', pages: [['Sales Orders', 'orders'], ['Sales Order', 'orderview']] },
    { c: 'Customers', d: 'Customer master', pages: [['Customers', 'masters:customer']] }] },
  { g: 'purchase', name: 'Purchase', icon: 'purchase', cats: [
    { c: 'Overview', d: 'Procure-to-Pay: status at each stage', pages: [['Purchase Overview', 'p2p']] },
    { c: 'Vendor RFQs & Quotes', d: 'RFQs to vendors and their quotes', pages: [['Vendor RFQs & Quotes', 'vqs']] },
    { c: 'Vendor POs', d: 'Vendor POs and deliveries', pages: [['Vendor POs', 'pos']] },
    { c: 'Vendors', d: 'Vendor master', pages: [['Vendors', 'masters:vendor']] }] },
  { g: 'billing', name: 'Billing & Collections', icon: 'billing', cats: [
    { c: 'Invoicing', d: 'Bills raised to customers', pages: [['Proforma Invoices', 'bills:proforma'], ['Tax Invoices', 'bills:invoice'], ['RA Bills', 'bills:ra_bill'], ['Credit Notes', 'bills:credit_note']] },
    { c: 'Collections', d: 'Receipts and receivables', pages: [['Receipts From Customers', 'bills:receipt'], ['Receivables & Ageing', '#rep:receivables']] },
    { c: 'Pending', d: 'Bills prepared, pending issue', pages: [['Bills Pending Issue', '#rep:tally']] }] },
  { g: 'insights', name: 'Insights', icon: 'insights', cats: [
    { c: 'Dashboards', d: 'The business at a glance', pages: [['Business Overview', 'dashboard'], ['Analytics', 'analytics'], ['Approvals', 'approvals']] },
    { c: 'Exceptions', d: 'Exceptions to the limits', pages: [['Open Exceptions', '#rep:exceptions'], ['Monthly Exceptions Review', '#rep:exceptions_month'], ['Documents Without a Customer or Vendor', '#rep:unlinked']] },
    { c: 'Sales Reports', d: 'Order book, line status, margin', pages: [['Order Book', '#rep:order_book'], ['Order Line Status', '#rep:order_lines'], ['Sales vs Purchase Margin', '#rep:order_margin']] },
    { c: 'Purchase Reports', d: 'Vendor POs issued', pages: [['Vendor PO Report', '#rep:purchase_register']] },
    { c: 'GST & Finance Reports', d: 'GST registers and ledgers', pages: [['GST Sales Register', '#rep:sales_register'], ['HSN / SAC Summary', '#rep:hsn_summary'], ['Retention & Advance Ledger', '#rep:retention'], ['Receipts Report', '#rep:payments']] }] },
  { g: 'catalogue', name: 'Catalogue', icon: 'catalogue', cats: [
    { c: 'Products', d: 'Items used on quotations and POs', pages: [['Products', 'masters:product']] },
    { c: 'HSN / SAC', d: 'Tax codes', pages: [['HSN / SAC Search', 'hsn:search'], ['HSN Rules', 'hsn:master']] }] },
  { g: 'settings', name: 'Settings', icon: 'settings', cats: [
    { c: 'Company', d: 'Company details, GSTIN, bank, branding', pages: [['Company & Branding', 'settings:company']] },
    { c: 'Documents', d: 'Numbering, PDF defaults, terms', pages: [['Document Numbering', 'settings:series'], ['Documents & PDF Defaults', 'settings:defaults'], ['Terms Templates', 'settings:terms']] },
    { c: 'Billing', d: 'Retention, TDS, margins', pages: [['Rules & Limits', 'settings:rules']] },
    { c: 'System', d: 'Shared folder, users and roles', pages: [['Shared Folder', 'settings:folder'], ['Users & Access', 'settings:users']] }] },
];
/* open documents: one per kind of editor (as today); a document opens in its category */
const DOC_TABS = [['editor:quote', 'Quotation', 'sales'], ['editor:so', 'Sales Order', 'sales'], ['editor:vq', 'Vendor RFQ / Quote', 'purchase'],
  ['editor:po', 'Vendor PO', 'purchase'], ['billedit', 'Bill', 'billing']];
/* variable icons: one geometry - outline at rest, heavier stroke on hover, filled when active.
   The detail drawn over the fill uses --knock, the colour of the surface the icon sits on. */
const VI = {
  menu: { o: '<rect class="o" x="3.5" y="4" width="17" height="16" rx="3"/><path class="o" d="M9.5 4v16"/>', f: '<rect class="f" x="3.5" y="4" width="6" height="16" rx="2"/>', d: '' },
  home: { o: '<path class="o" d="M4 11l8-7 8 7v9H4z"/>', f: '<path class="f" d="M4 11l8-7 8 7v9H4z"/>', d: '<path class="d" d="M10 20v-5h4v5"/>' },
  fav: { o: '<path class="o" d="M12 4l2.4 5 5.4.6-4 3.7 1.1 5.4L12 16l-4.9 2.7 1.1-5.4-4-3.7 5.4-.6z"/>', f: '<path class="f" d="M12 4l2.4 5 5.4.6-4 3.7 1.1 5.4L12 16l-4.9 2.7 1.1-5.4-4-3.7 5.4-.6z"/>', d: '' },
  recent: { o: '<circle class="o" cx="12" cy="12" r="8"/><path class="o" d="M12 8v4l3 2"/>', f: '<circle class="f" cx="12" cy="12" r="8"/>', d: '<path class="d" d="M12 8v4l3 2"/>' },
  sales: { o: '<rect class="o" x="3.5" y="4" width="17" height="16" rx="3"/><path class="o" d="M7 15l3.5-3.5 2.5 2.5L17 9"/>', f: '<rect class="f" x="3.5" y="4" width="17" height="16" rx="3"/>', d: '<path class="d" d="M7 15l3.5-3.5 2.5 2.5L17 9"/>' },
  purchase: { o: '<path class="o" d="M3 4h2.2l2.3 11h10.8l2-7.5H7"/><circle class="o" cx="9.5" cy="19" r="1.4"/><circle class="o" cx="17" cy="19" r="1.4"/>', f: '<path class="f" d="M6.6 7.5h13.7l-2 7.5H8.2z"/>', d: '' },
  billing: { o: '<path class="o" d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path class="o" d="M9 8h6M9 12h6M9 16h3"/>', f: '<path class="f" d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/>', d: '<path class="d" d="M9 8h6M9 12h6M9 16h3"/>' },
  insights: { o: '<rect class="o" x="3.5" y="3.5" width="17" height="17" rx="3"/><path class="o" d="M8 16v-4M12 16V8M16 16v-6"/>', f: '<rect class="f" x="3.5" y="3.5" width="17" height="17" rx="3"/>', d: '<path class="d" d="M8 16v-4M12 16V8M16 16v-6"/>' },
  catalogue: { o: '<path class="o" d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path class="o" d="M4 7.5l8 4.5 8-4.5M12 12v9"/>', f: '<path class="f" d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/>', d: '<path class="d" d="M4 7.5l8 4.5 8-4.5M12 12v9"/>' },
  settings: { o: '<path class="o" d="M10.3 3h3.4l.6 2.5 2.2 1.3 2.5-.8 1.7 3-1.9 1.8v2.4l1.9 1.8-1.7 3-2.5-.8-2.2 1.3-.6 2.5h-3.4l-.6-2.5-2.2-1.3-2.5.8-1.7-3 1.9-1.8v-2.4L3.3 9l1.7-3 2.5.8 2.2-1.3z"/><circle class="o" cx="12" cy="12" r="3"/>', f: '<path class="f" d="M10.3 3h3.4l.6 2.5 2.2 1.3 2.5-.8 1.7 3-1.9 1.8v2.4l1.9 1.8-1.7 3-2.5-.8-2.2 1.3-.6 2.5h-3.4l-.6-2.5-2.2-1.3-2.5.8-1.7-3 1.9-1.8v-2.4L3.3 9l1.7-3 2.5.8 2.2-1.3z"/>', d: '<circle class="d" cx="12" cy="12" r="3"/>' },
};
const vi = k => `<svg class="vi" viewBox="0 0 24 24" aria-hidden="true">${VI[k].f}${VI[k].o}${VI[k].d}</svg>`;
const UI_IC = {
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>', pin: '<path d="M9 4h6l-1 5 3 3v2H7v-2l3-3z"/><path d="M12 14v6"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>', doc: '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4M10 12h5M10 16h5"/>',
  chev: '<path d="M6 9l6 6 6-6"/>', car: '<path d="M9 6l6 6-6 6"/>', star: '<path d="M12 4l2.4 5 5.4.6-4 3.7 1.1 5.4L12 16l-4.9 2.7 1.1-5.4-4-3.7 5.4-.6z"/>',
};
const ui = (k, cls = '') => `<svg class="uic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${UI_IC[k]}</svg>`;
const NV = { docked: false, open: {}, badges: {}, fT: 0, oT: 0 };
const store = { get(k, d) { try { return JSON.parse(localStorage.getItem('compass.' + k)) ?? d; } catch (e) { uiErr(e, 'nav.get'); return d; } }, set(k, v) { try { localStorage.setItem('compass.' + k, JSON.stringify(v)); } catch (e) { uiErr(e, 'nav.js:58'); } } };
NV.docked = store.get('navDocked', false);

/* ---- where are we: module, category, page */
const tabOk = t => typeof canTab !== 'function' || canTab(t);
const everyPage = () => NAV3.flatMap(m => m.cats.flatMap((c, ci) => c.pages.map(([label, tab], pi) => ({ m, c, ci, pi, label, tab }))));
const allPages = () => everyPage().filter(p => tabOk(p.tab));
const okPages = c => c.pages.filter(([, t]) => tabOk(t));                       // a category's pages this role may open
const okCats = m => m.cats.filter(c => okPages(c).length);
const mods = () => NAV3.filter(m => okCats(m).length);
function pageTab() {             // the current tab, with the report as its own page
  const t = currentTab();
  return t === 'reports' && typeof BL !== 'undefined' && BL.rep ? '#rep:' + BL.rep : t;
}
function where() {
  const t = pageTab();
  const p = everyPage().find(x => x.tab === t);
  if (p) return { m: p.m, ci: p.ci, tab: t, doc: null };
  const d = DOC_TABS.find(x => x[0] === t);
  if (d) {
    const own = everyPage().find(x => x.tab === pageParent(t));
    return { m: own ? own.m : NAV3.find(x => x.g === d[2]), ci: own ? own.ci : 0, tab: null, doc: t };
  }
  if (t === 'reports') return { m: NAV3.find(x => x.g === 'insights'), ci: 1, tab: null, doc: null };
  return { m: null, ci: 0, tab: t, doc: null };      // home
}
function goPage(tab) {
  hideFly(); if (!NV.docked) hidePanel();
  if (tab.startsWith('#rep:')) { BL.rep = tab.slice(5); return goTab('reports'); }
  return goTab(tab);
}
function docLabel(k) {
  const d = DOC_TABS.find(x => x[0] === k);
  if (k === 'billedit') { const e = typeof BL !== 'undefined' ? BL.lastEditor : ''; return e === 'raedit' ? 'RA Bill' : e === 'rcedit' ? 'Customer Receipt' : (S.q && isBillKind(S.kind) ? KIND_LABEL[S.kind] : (['pi', 'inv', 'cn'].map(x => S.stash[x] && KIND_LABEL[x]).find(Boolean) || 'Bill')); }
  return d ? d[1] : k;
}
const openDocs = () => DOC_TABS.map(d => d[0]).filter(k => tabNote(k));

/* ---- favourites and recent pages (this PC) */
const favs = () => store.get('favs', ['register', 'bills:invoice', 'pos']);
function toggleFav(tab) { const f = favs(); const i = f.indexOf(tab); if (i >= 0) f.splice(i, 1); else f.unshift(tab); store.set('favs', f.slice(0, 12)); renderNav(); }
function pushRecent(tab) { if (!tab || tab === 'home') return; const r = store.get('recent', []).filter(x => x !== tab); r.unshift(tab); store.set('recent', r.slice(0, 8)); }
const pageLabel = tab => (allPages().find(p => p.tab === tab) || {}).label;
const listHtml = tabs => tabs.filter(pageLabel).map(t => `<button class="pg" data-go="${esc(t)}">${esc(pageLabel(t))}</button>`).join('') || '<div class="pg muted" style="cursor:default">No records</div>';

/* ---- render */
const pagesHtml = (m, cur) => okCats(m).map(c => `<div class="cat">${esc(c.c)}</div>${okPages(c).map(([l, t]) => `<button class="pg${t === cur ? ' active' : ''}" data-go="${esc(t)}">${esc(l)}</button>`).join('')}`).join('');
function renderRail(w) {
  $('#rail').innerHTML = `<button class="ri" id="menuBtn" title="Menu" aria-expanded="${$('#navPanel').classList.contains('show')}">${vi('menu')}</button><span class="sep"></span>
    <button class="ri${!w.m && !w.doc ? ' active' : ''}" data-home title="Home">${vi('home')}</button>
    <button class="ri" data-fly="fav" title="Favourites">${vi('fav')}</button><button class="ri" data-fly="recent" title="Recent">${vi('recent')}</button><span class="sep"></span>` +
    mods().map(m => `<button class="ri${w.m === m ? ' active' : ''}" data-fly="${m.g}" title="${esc(m.name)}" aria-label="${esc(m.name)}">${vi(m.icon)}${NV.badges[m.g] ? '<span class="dot"></span>' : ''}</button>`).join('');
}
function renderPanel(w) {
  const cur = w.tab;
  let h = `<button class="ni${!w.m && !w.doc ? ' active' : ''}" data-home>${vi('home')}<span class="lbl">Home</span></button>
    <button class="ni${NV.open.fav ? ' open' : ''}" data-mod="fav">${vi('fav')}<span class="lbl">Favourites</span>${ui('car', 'car')}</button><div class="sub${NV.open.fav ? ' open' : ''}">${listHtml(favs())}</div>
    <button class="ni${NV.open.recent ? ' open' : ''}" data-mod="recent">${vi('recent')}<span class="lbl">Recent</span>${ui('car', 'car')}</button><div class="sub${NV.open.recent ? ' open' : ''}">${listHtml(store.get('recent', []))}</div>
    <div class="psec">Modules</div>`;
  for (const m of mods()) {
    const open = NV.open[m.g] ?? (w.m === m);
    h += `<button class="ni${w.m === m ? ' active' : ''}${open ? ' open' : ''}" data-mod="${m.g}" aria-expanded="${open}">${vi(m.icon)}<span class="lbl">${esc(m.name)}</span>${NV.badges[m.g] ? `<span class="badge">${NV.badges[m.g]}</span>` : ''}${ui('car', 'car')}</button><div class="sub${open ? ' open' : ''}">${pagesHtml(m, cur)}</div>`;
  }
  $('#navPanelBody').innerHTML = h;
}
function renderHead(w) {
  const at = $('#appTest');                     // the test-build mark lives in the app bar, never among the page buttons
  if (at && !at.innerHTML && S.init && S.init.edition === 'test') at.innerHTML = `<span class="testbanner" tabindex="0" title="Test build: its own data folder (${esc(S.init.shared_folder || '')}), not your colleagues' shared folder. Every PDF is marked TEST BUILD.">⚠ TEST BUILD</span>`;
  const test = '';
  if (!w.m) { const hlp = w.tab === 'help'; $('#subnav').innerHTML = `<div class="catpick"><button class="catbtn" disabled><span class="filled">${vi(hlp && VI.help ? 'help' : 'home')}</span><span><span class="k">Apex</span>${hlp ? 'Help' : 'Home'}</span></button></div><div class="pills"></div>${test}`; return; }
  const c = w.m.cats[w.ci];
  const isFav = w.tab && favs().includes(w.tab);
  $('#subnav').innerHTML = `<div class="catpick"><button class="catbtn" id="catBtn" aria-haspopup="true"><span class="filled">${vi(w.m.icon)}</span><span><span class="k">${esc(w.m.name)}</span>${esc(c.c)}</span>${ui('chev', 'chev')}</button>
      <div class="catmenu" id="catMenu" role="menu">${w.m.cats.map((x, i) => !okPages(x).length ? '' : `<button role="menuitem" class="${i === w.ci ? 'on' : ''}" data-go="${esc(okPages(x)[0][1])}"><b>${esc(x.c)}</b><span class="d">${esc(x.d)}</span></button>`).join('')}</div></div>
    <div class="pills" role="tablist">${okPages(c).map(([l, t]) => {
      const off = t === 'orderview' && !tabNote('orderview');
      return `<button class="pill${t === w.tab ? ' on' : ''}" data-go="${esc(t)}"${off ? ' disabled title="Open an order from the list in Sales Orders first"' : ''}>${esc(l)}${t === 'orderview' && tabNote(t) ? ` <span class="tabno">${esc(tabNote(t))}</span>` : ''}</button>`; }).join('')}</div>
    ${w.tab ? `<button class="favbtn${isFav ? ' on' : ''}" data-fav="${esc(w.tab)}" title="${isFav ? 'Remove from' : 'Add to'} Favourites">${ui('star')}</button>` : ''}${test}`;
}
/* open documents: an "Open (N)" menu in the title bar (the current one also shows in the page head) */
function renderDocs(w) {
  const docs = openDocs();
  $('#openDocsWrap').classList.toggle('hidden', !docs.length);
  $('#openDocsCnt').textContent = docs.length;
  $('#openDocsBtn').setAttribute('aria-label', `${docs.length} open document${docs.length === 1 ? '' : 's'}`);
  $('#openDocsMenu').innerHTML = docs.map(k => `<div class="odrow${w.doc === k ? ' on' : ''}" role="none">
      <button class="odopen" role="menuitem" data-doc="${k}">${ui('doc')}<span class="odt"><span class="kind">${esc(docLabel(k))}</span><span class="code">${esc(tabNote(k))}</span></span>${w.doc === k && S.dirty ? '<span class="tabdot" title="Unsaved changes">●</span>' : ''}</button>
      <button class="odx" data-close="${k}" aria-label="Close ${esc(docLabel(k))} ${esc(tabNote(k))}" title="Close">${ui('x')}</button></div>`).join('');
  if (!docs.length) closeOpenDocs(false);
}
function closeOpenDocs(refocus = true) { $('#openDocsMenu').classList.add('hidden'); $('#openDocsBtn').setAttribute('aria-expanded', 'false'); if (refocus) $('#openDocsBtn').focus(); }
$('#openDocsBtn').onclick = () => {
  const m = $('#openDocsMenu'), open = m.classList.toggle('hidden');
  $('#openDocsBtn').setAttribute('aria-expanded', String(!open));
  if (!open) { const f = m.querySelector('.odrow.on .odopen') || m.querySelector('.odopen'); if (f) f.focus(); }
};
$('#openDocsMenu').addEventListener('click', e => {
  const x = e.target.closest('[data-close]'); if (x) { e.stopPropagation(); return closeDocTab(x.dataset.close); }
  const d = e.target.closest('[data-doc]'); if (d) { closeOpenDocs(false); goTab(d.dataset.doc); }
});
$('#openDocsMenu').addEventListener('keydown', e => {
  const bs = $$('#openDocsMenu button'), i = bs.indexOf(document.activeElement);
  if (e.key === 'ArrowDown') { e.preventDefault(); bs[(i + 1) % bs.length].focus(); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); bs[(i - 1 + bs.length) % bs.length].focus(); }
  else if (e.key === 'Delete') { const r = document.activeElement.closest('.odrow'); const x = r && r.querySelector('[data-close]'); if (x) { e.preventDefault(); x.click(); } }
  else if (e.key === 'Escape' || e.key === 'Tab') { e.preventDefault(); closeOpenDocs(); }
});
// replaces the old tab bar (app.js calls it after every change of view); the other layers add theirs with onHook('nav:rendered')
renderNav = function () { _navRender(); runHooks('nav:rendered'); };
const _navRender = function () {
  const w = where();
  NAV.last[groupOf(currentTab())] = currentTab();
  if (w.tab) pushRecent(w.tab);
  renderRail(w); renderPanel(w); renderHead(w); renderDocs(w);
  document.body.classList.toggle('navdocked', NV.docked);
  const ab = document.querySelector('.appbar'); if (ab) document.documentElement.style.setProperty('--apph', ab.offsetHeight + 'px');
};

/* ---- full menu: opened with the menu button; 📌 docks it and the page moves aside */
function showPanel() { hideFly(); $('#navPanel').classList.add('show'); const b = $('#menuBtn'); if (b) b.setAttribute('aria-expanded', 'true'); }
function hidePanel() { if (NV.docked) return; $('#navPanel').classList.remove('show'); const b = $('#menuBtn'); if (b) b.setAttribute('aria-expanded', 'false'); }
function setDocked(on) { NV.docked = on; store.set('navDocked', on); $('#navPin').classList.toggle('on', on); $('#navPin').title = on ? 'Undock the menu' : 'Dock the menu beside the page'; if (on) $('#navPanel').classList.add('show'); else hidePanel(); renderNav(); }
$('#navPin').onclick = () => setDocked(!NV.docked);
$('#navClose').onclick = () => { if (NV.docked) setDocked(false); hidePanel(); };
$('#navPanelBody').addEventListener('click', e => {
  if (e.target.closest('[data-home]')) { hidePanel(); return goTab('home'); }
  const m = e.target.closest('[data-mod]'); if (m) { const k = m.dataset.mod; NV.open[k] = !(m.classList.contains('open')); renderPanel(where()); return; }
  const g = e.target.closest('[data-go]'); if (g) goPage(g.dataset.go);
});
/* ---- rail pop-outs: 120 ms hover intent, stay open inside, close 300 ms after leaving; keyboard focus opens too */
const rails = () => $$('#rail .ri');
function showFly(btn) {
  if ($('#navPanel').classList.contains('show') && !NV.docked) return;
  clearTimeout(NV.fT);
  const k = btn.dataset.fly, f = $('#navFly'), m = NAV3.find(x => x.g === k), w = where();
  rails().forEach(b => b.classList.toggle('hot', b === btn));
  f.innerHTML = m ? `<h4>${esc(m.name)}</h4>${pagesHtml(m, w.tab)}` : `<h4>${k === 'fav' ? 'Favourites' : 'Recent'}</h4>${listHtml(k === 'fav' ? favs() : store.get('recent', []))}`;
  f.classList.add('show');
  const top = btn.getBoundingClientRect().top - 8;
  f.style.top = Math.max(64, Math.min(top, window.innerHeight - f.offsetHeight - 12)) + 'px';
}
function hideFly() { clearTimeout(NV.oT); $('#navFly').classList.remove('show'); rails().forEach(b => b.classList.remove('hot')); }
const laterFly = () => { clearTimeout(NV.oT); clearTimeout(NV.fT); NV.fT = setTimeout(hideFly, 300); };
$('#rail').addEventListener('mouseover', e => { const b = e.target.closest('[data-fly]');
  if (b) { clearTimeout(NV.oT); clearTimeout(NV.fT); NV.oT = setTimeout(() => showFly(b), $('#navFly').classList.contains('show') ? 60 : 120); } else laterFly(); });
$('#rail').addEventListener('mouseleave', laterFly);
$('#rail').addEventListener('focusin', e => { const b = e.target.closest('[data-fly]'); if (b && e.target.matches(':focus-visible')) showFly(b); });
$('#navFly').addEventListener('mouseenter', () => { clearTimeout(NV.fT); clearTimeout(NV.oT); });
$('#navFly').addEventListener('mouseleave', laterFly);
$('#navFly').addEventListener('click', e => { const g = e.target.closest('[data-go]'); if (g) goPage(g.dataset.go); });
$('#rail').addEventListener('click', e => {
  if (e.target.closest('#menuBtn')) return $('#navPanel').classList.contains('show') && !NV.docked ? hidePanel() : showPanel();
  if (e.target.closest('[data-home]')) { hideFly(); return goTab('home'); }
  const b = e.target.closest('[data-fly]'); if (!b) return;
  const m = NAV3.find(x => x.g === b.dataset.fly);
  if (m) { hideFly(); return goTab(NAV.last[m.g] && allPages().some(p => p.tab === NAV.last[m.g]) ? NAV.last[m.g] : okPages(okCats(m)[0])[0][1]); }
  showFly(b);
});
/* ---- page head: category menu, pills, favourite star */
$('#subnav').addEventListener('click', e => {
  const cb = e.target.closest('#catBtn'); if (cb) { e.stopPropagation(); return $('#catMenu').classList.toggle('show'); }
  const f = e.target.closest('[data-fav]'); if (f) return toggleFav(f.dataset.fav);
  const g = e.target.closest('[data-go]'); if (g && !g.disabled) goPage(g.dataset.go);
});
/* ---- open documents strip */
async function closeDocTab(k) {
  if (!(await leaveAnyEditorOk())) return;
  const here = currentTab() === k;
  if (k.startsWith('editor:')) {
    const kind = k.slice(7);
    if (S.kind === kind && S.q) { S.q = null; S.dirty = false; } else delete S.stash[kind];
  } else if (k === 'billedit') {
    ['pi', 'inv', 'cn'].forEach(x => delete S.stash[x]);
    if (S.q && isBillKind(S.kind)) { S.q = null; S.dirty = false; }
    if (typeof BL !== 'undefined') { BL.ra = null; BL.rc = null; BL.lastEditor = null; }
  }
  if (here) return goTab({ 'editor:quote': 'register', 'editor:so': 'orders', 'editor:vq': 'vqs', 'editor:po': 'pos' }[k] || 'bills:' + (BL.kind || 'invoice'));
  renderNav();
}
/* ---- dismiss on outside click / Escape; shortcuts */
document.addEventListener('click', e => {
  const path = e.composedPath(), inside = el => el && path.includes(el);
  const cm = $('#catMenu'); if (cm && !inside(cm) && !inside($('#catBtn'))) cm.classList.remove('show');
  if (!inside($('#navFly')) && !inside($('#rail'))) hideFly();
  if (!NV.docked && !inside($('#navPanel')) && !inside($('#rail'))) hidePanel();
  if (!inside($('#openDocsWrap'))) closeOpenDocs(false);
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') { const cm = $('#catMenu'); if (cm) cm.classList.remove('show'); hideFly(); hidePanel(); }
  if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) { e.preventDefault(); if (typeof openCmdk === 'function' && S.init && S.init.auth && S.init.auth.signed_in) openCmdk(); }
});
/* ---- red dots / counts: work waiting (refreshed every 2 minutes) */
async function refreshBadges() {
  if (!S.init || !S.init.auth || !S.init.auth.signed_in) return;
  try {
    const d = await call('dashboard');
    const k = key => ((d.kpis || []).find(x => x.key === key) || {}).value;
    const now = { purchase: (d.po_drafts || []).length || 0, billing: Number(k('tally') || 0) };
    if (JSON.stringify(now) === JSON.stringify(NV.badges || {})) return;      // nothing new, so nothing is drawn again under the person's hands
    NV.badges = now; renderNav();
  } catch (e) { uiErr(e, 'nav.js:256'); }
}
setTimeout(refreshBadges, 1500); setInterval(refreshBadges, 120000);
if (NV.docked) { $('#navPanel').classList.add('show'); $('#navPin').classList.add('on'); }
if (S.init) renderNav();
$('#brandHome').addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); goTab('home'); } });
if (typeof pickReport === 'function') { const _pr = pickReport; pickReport = function (k, run) { const r = _pr.apply(this, arguments); renderNav(); return r; }; }
