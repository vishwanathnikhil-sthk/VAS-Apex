/* Apex Desk (v5.0): one light sidebar with the person's desk (Sales, Purchase, Stores, Accounts, Management) and its
   pages, a desk home that lists what is theirs to do today (sorted by the money at risk), and a side panel on the Order
   Register. The old rail, menu and home cards stay in the page, hidden, so every earlier layer keeps working.
   Principles: X1 one pattern everywhere, X2 Module › Group › Page in the sidebar, X7 tokens only,
   X9/X10 keyboard and focus, E5 each person sees their own work. */
const V5 = { desk: null, data: null, uid: null, built: '', mode: 'list', peek: null, seq: 0, loading: false };
const V5_DESKS = { sales: ['Sales', 'sales'], projects: ['Projects', 'projects'], purchase: ['Purchase', 'purchase'], stores: ['Stores', 'catalogue'], accounts: ['Accounts', 'billing'], management: ['Management', 'insights'] };
/* the module and group a desk opens on, when the page on screen is not in the tree (My desk) */
const V5_DESK_OPEN = { sales: ['sales', 'Pre-sales'], projects: ['projects', 'Delivery'], purchase: ['purchase', 'POs & goods received'], stores: ['purchase', 'POs & goods received'],
  accounts: ['billing', 'Invoicing'], management: ['insights', 'Dashboards'] };
const v5store = { get(k, d) { try { const v = localStorage.getItem('compass.v5.' + k); return v == null ? d : JSON.parse(v); } catch (e) { uiErr(e, 'v5.get'); return d; } }, set(k, v) { try { localStorage.setItem('compass.v5.' + k, JSON.stringify(v)); } catch (e) { uiErr(e, 'v5.js:12'); } } };
const v5label = t => (everyPage().find(p => p.tab === t) || {}).label || t;
const v5known = t => everyPage().some(p => p.tab === t);
function v5amt(v) {
  const n = Number(v || 0); if (!n) return '';
  const a = Math.abs(n), s = n < 0 ? '−' : '';
  if (a >= 1e7) return `₹ ${s}${(a / 1e7).toFixed(a >= 1e8 ? 1 : 2)} Cr`;
  if (a >= 1e5) return `₹ ${s}${(a / 1e5).toFixed(a >= 1e6 ? 1 : 2)} L`;
  return `₹ ${s}${Math.round(a).toLocaleString('en-IN')}`;
}
const v5ic = (k) => (typeof VI !== 'undefined' && VI[k] ? vi(k) : '');
const v5svg = p => `<svg class="v5i" viewBox="0 0 24 24" aria-hidden="true">${p}</svg>`;
const V5I = { chev: '<path d="M6 9l6 6 6-6"/>', car: '<path d="M9 6l6 6-6 6"/>', menu: '<path d="M4 7h16M4 12h16M4 17h16"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', refresh: '<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/>', list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
  grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
  board: '<rect x="3.5" y="4" width="5" height="16" rx="1.5"/><rect x="10" y="4" width="5" height="11" rx="1.5"/><rect x="16.5" y="4" width="4.5" height="7" rx="1.5"/>', open: '<path d="M14 4h6v6M20 4l-9 9M18 14v5H5V6h5"/>' };

/* ================================================================== the sidebar */
function v5Desks() { return (V5.data && V5.data.desks) || v5GuessDesks(); }
function v5GuessDesks() {          // before the first answer from the PC: a desk for each kind of work this role may prepare
  const out = [], run = (me().roles || []).filter(r => r === 'manager' || r === 'site').length, only = run && run === me().roles.length;
  if (!only && (can('quote', 'E') || can('so', 'E'))) out.push('sales');
  if (run || isAdmin()) out.push('projects');
  if (can('vq', 'E') || can('po', 'E')) out.push('purchase');
  if (can('po', 'E')) out.push('stores');
  if (can('invoice', 'I') || can('receipt', 'I') || can('vbill', 'E')) out.push('accounts');
  if (isAdmin() || hasF('all_reports')) out.push('management');
  return (out.length ? out : ['sales']).map(k => ({ key: k, label: V5_DESKS[k][0] }));
}
const V5_ROLE = { manager: 'projects', site: 'projects', admin: 'management', approver: 'management', viewer: 'management', accounts: 'accounts', purchase: 'purchase', sales: 'sales', stores: 'stores' };
function v5RoleDesk(desks) {        // the same first choice as the PC makes (core/v5.default_desk)
  for (const r of me().roles || []) { const k = V5_ROLE[r]; if (k && desks.some(d => d.key === k)) return k; }
  return desks[0].key;
}
function v5Build() {
  if (!me()) return;
  const desks = v5Desks();
  if (!V5.desk || !desks.some(d => d.key === V5.desk)) V5.desk = v5store.get('desk.' + me().id, '') || (V5.data && V5.data.desk) || v5RoleDesk(desks);
  if (!desks.some(d => d.key === V5.desk)) V5.desk = v5RoleDesk(desks);
  const key = [me().id, V5.desk, desks.map(d => d.key).join(','), mods().map(m => m.g + okCats(m).length).join(',')].join('|');
  if (key === V5.built && $('#v5side').childElementCount) return v5Mark();
  V5.built = key;
  $('#v5side').innerHTML = `
    <div class="v5brand" id="v5Brand" role="button" tabindex="0" title="Home"><img src="apex-mark.svg" alt=""><span class="v5word">Apex<small>VijethaArc Synergies</small></span></div>
    <button type="button" class="v5deskbtn" id="v5DeskBtn" aria-haspopup="menu" aria-expanded="false" ${desks.length < 2 ? 'aria-disabled="true"' : ''}>
      <span class="v5deskic">${v5ic(V5_DESKS[V5.desk][1])}</span><span class="v5deskt"><span class="v5deskk">Desk</span><b>${esc(V5_DESKS[V5.desk][0])}</b></span>${desks.length > 1 ? v5svg(V5I.chev) : ''}</button>
    <nav class="v5nav" id="v5Nav" aria-label="Pages">
      <button type="button" class="v5ni" data-v5go="home">${v5ic('home')}<span>Home</span><span class="v5cnt" id="v5Cnt"></span></button>
      ${V5_DESK_PAGES.filter(t => v5known(t) && tabOk(t)).map(t => `<button type="button" class="v5ni v5dp" data-v5go="${esc(t)}"><span>${esc(v5label(t))}</span></button>`).join('')}
      <div class="v5sec" id="v5ModH">Modules</div>
      <div class="v5tree" id="v5Tree" role="tree" aria-labelledby="v5ModH"></div>
      <button type="button" class="v5ni v5all" id="v5All"></button>
    </nav>`;
  if (V5.navDesk !== V5.desk + '|' + me().id) { V5.nav = null; V5.navUser = false; V5.navDesk = V5.desk + '|' + me().id; }    // a new desk opens on its own module
  v5TreePaint();
}
function v5Mark() {                 // the page on screen: My desk, or its module and group opened in the tree
  const t0 = (typeof pageTab === 'function' ? pageTab() : S.view) || 'home', t = pageParent(t0);
  const home = S.view === 'home';
  const hb = $('#v5side [data-v5go="home"]');
  if (hb) { hb.classList.toggle('on', home); home ? hb.setAttribute('aria-current', 'page') : hb.removeAttribute('aria-current'); }
  if (!home && !v5All() && V5.navAt !== t && !v5Where(V5.tree || [])) V5.tree = v5Tree();
  const tree = V5.tree || [];
  const w = home ? null : v5Where(tree);
  if (w && (V5.navAt !== t || (!V5.nav && !V5.navUser))) {   // a new page, or a redrawn tree: open where the page lives
    if (V5.navAt !== t) V5.navUser = false;            // (what the person opens or closes by hand stays, until the page changes)
    V5.navAt = t;
    if (!V5.nav || V5.nav.m !== w.m || V5.nav.g !== w.g) { V5.nav = { m: w.m, g: w.g }; return v5TreePaint(); }
  }
  if (!V5.nav && home && !V5.navUser) {
    const d = V5_DESK_OPEN[V5.desk], x = d && tree.find(y => y.m.g === d[0]);
    if (x) { V5.nav = { m: x.m.g, g: Math.max(0, x.groups.findIndex(g => g.name === d[1])) }; return v5TreePaint(); }
  }
  V5.navAt = t;
  $$('#v5Tree [data-v5go], #v5side .v5dp').forEach(b => { const on = !home && b.dataset.v5go === t; b.classList.toggle('on', on); on ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current'); });
  $$('#v5Tree [data-tm]').forEach(b => b.classList.toggle('here', !!w && w.m === b.dataset.tm));
  $$('#v5Tree [data-tg]').forEach(b => b.classList.toggle('here', !!w && w.m === b.dataset.tm2 && w.g === +b.dataset.tg));
  const n = V5.data ? V5.data.tasks.length + (V5.data.more || 0) : 0;
  const c = $('#v5Cnt'); if (c) c.textContent = n ? String(n) : '';
}
/* the tree in the sidebar: Module › Group › Page. One module and one group open at a time, so it stays short */
function v5TreePaint(focusSel) {
  const box = $('#v5Tree'); if (!box) return;
  const tree = V5.tree = v5Tree(), nav = V5.nav || {};
  box.innerHTML = tree.map(x => {
    const mo = nav.m === x.m.g;
    return `<button type="button" class="v5ni v5tm" role="treeitem" data-tm="${x.m.g}" aria-expanded="${mo}" aria-level="1">${v5ic(x.m.icon)}<span>${esc(x.m.name)}</span>${v5svg(V5I.car)}</button>` +
      (mo ? `<div class="v5tgs" role="group">${x.groups.map((g, gi) => {
        const go = nav.g === gi;
        return `<button type="button" class="v5ni v5tg" role="treeitem" data-tg="${gi}" data-tm2="${x.m.g}" aria-expanded="${go}" aria-level="2"><span>${esc(g.name)}</span>${v5svg(V5I.car)}</button>` +
          (go ? `<div class="v5tps" role="group">${g.pages.map(t => `<button type="button" class="v5ni v5tp" role="treeitem" aria-level="3" data-v5go="${esc(t)}"><span>${esc(v5label(t))}</span></button>`).join('')}</div>` : '');
      }).join('')}</div>` : '');
  }).join('');
  v5AllBtn();
  v5Mark();
  if (focusSel) { const f = box.querySelector(focusSel); f && f.focus(); }
}
document.addEventListener('click', e => {
  if (!e.target.closest('#v5All')) return;
  v5store.set('all.' + me().id, !v5All()); V5.nav = null; V5.navUser = false; V5.navAt = ''; v5TreePaint();
});
function v5TreeToggle(b) {
  V5.navUser = true;
  if (b.dataset.tm) {
    const m = b.dataset.tm, open = !!V5.nav && V5.nav.m === m;
    const w = v5Where(V5.tree || []), x = (V5.tree || []).find(y => y.m.g === m);
    V5.nav = open ? null : { m, g: w && w.m === m ? w.g : (x && x.groups.length === 1 ? 0 : -1) };
    return v5TreePaint(`[data-tm="${m}"]`);
  }
  const gi = +b.dataset.tg, open = !!V5.nav && V5.nav.g === gi;
  V5.nav = { m: b.dataset.tm2, g: open ? -1 : gi };
  return v5TreePaint(`[data-tg="${gi}"]`);
}
/* The sidebar tree, three steps: Module › Group › Page. The groups put related pages together; a page added later by
   another layer and not placed here still shows, under "More" in its module, so nothing can go missing. */
/* pages that belong to the person's own day, not to one module: they sit under Home */
const V5_DESK_PAGES = ['apex:/workspace'];
const V5_TREE = {
  projects: [['Delivery', 'Projects from order to handover', ['apex:/projects', 'apex:/subcontractors', 'apex:/expenses', 'apex:/timeline', 'apex:/orders']], ['Team', 'Regular work of the team', ['apex:/team']], ['Project costing', 'Cost against the budget', ['projects']]],
  accounts: [['Financial statements', 'Profit and balance sheet', ['apex:/accounts', 'apex:/accounts/sheet', 'apex:/accounts/trial']], ['Books of accounts', 'Day book, bank, chart', ['apex:/accounts/entries', 'apex:/payments', 'apex:/receipts', 'apex:/accounts/bank', 'apex:/accounts/chart']],
    ['Ageing and taxation', 'GST, TDS and ageing', ['apex:/accounts/ages', 'apex:/accounts/gst', 'apex:/accounts/vendors', 'apex:/cash']], ['Closing', 'Month by month', ['apex:/accounts/close']]],
  sales: [['Pre-sales', 'Leads and tenders', ['leads', 'tenders']], ['Quotations', 'Prepare and submit', ['register']],
    ['Orders & delivery', 'Customer orders to site', ['orders', 'dcs', 'mirs']], ['Customers', 'Master, history and follow-ups', ['masters:customer', 'cust360', 'followups']]],
  purchase: [['Overview', 'Purchase status', ['p2p']], ['Sourcing', 'RFQs and vendor quotations', ['vqs']],
    ['POs & goods received', 'Vendor POs and goods receipts', ['pos', 'grns', 'serials']], ['Payables', 'Bills, debit notes, payments', ['vbills', 'dns', 'vpays', '#rep:payables']],
    ['Vendors', 'Vendor master', ['masters:vendor']]],
  billing: [['Invoicing', 'Bills to customers', ['bills:proforma', 'bills:invoice', 'bills:ra_bill', 'bills:credit_note']],
    ['Collections', 'Receipts and receivables', ['bills:receipt', '#rep:receivables', '#rep:tally']]],
  insights: [['Dashboards', 'The business at a glance', ['dashboard', 'analytics']], ['Approvals & requests', 'Pending decisions', ['approvals']],
    ['Exceptions', 'Outside the limits', ['#rep:exceptions', '#rep:exceptions_month', '#rep:unlinked']],
    ['Sales reports', 'Orders, margin, people', ['#rep:order_book', '#rep:order_lines', '#rep:order_margin', '#rep:order_profit', '#rep:sales_people']],
    ['Purchase reports', 'POs and vendor payments', ['#rep:purchase_register', '#rep:vendor_payments']],
    ['GST & finance', 'Registers and ledgers', ['#rep:sales_register', '#rep:hsn_summary', '#rep:retention', '#rep:payments']]],
  catalogue: [['Products', 'Items on quotes and POs', ['masters:product']], ['HSN / SAC', 'Tax codes', ['hsn:search', 'hsn:master']]],
  settings: [['Company', 'Company details and branding', ['settings:company']], ['Documents', 'Numbering, PDFs, terms', ['settings:series', 'settings:defaults', 'settings:terms']],
    ['Rules & limits', 'Approval limits, billing, period close', ['settings:rules']],
    ['People & access', 'Users and controls', ['apex:/users', 'apex:/pcs', 'settings:modules', 'settings:controls']], ['Data & backup', 'Backups and errors', ['apex:/system', 'apex:/settings']]],
};
/* The pages each role uses day to day. The sidebar shows these; "Show all pages" adds the rest of what the role may open. Search (Ctrl+K) always finds every page. */
const V5_BOOKS = ['apex:/accounts', 'apex:/accounts/sheet', 'apex:/accounts/bank', 'apex:/accounts/gst', 'apex:/accounts/close', 'apex:/cash'];
const V5_BILLS = ['bills:invoice', 'bills:ra_bill', 'bills:receipt', '#rep:receivables'];
const V5_OWNER = ['apex:/projects', 'apex:/subcontractors', 'apex:/expenses', 'apex:/team', 'leads', 'register', 'orders', 'masters:customer', 'pos', 'vbills', 'vpays', '#rep:payables', ...V5_BILLS, 'apex:/accounts', 'apex:/accounts/sheet', 'apex:/cash', 'approvals', 'dashboard'];
const V5_DAILY = {
  Owner: V5_OWNER,
  Admin: [...V5_OWNER, 'apex:/users', 'apex:/system', 'settings:modules'],
  Sales: ['leads', 'tenders', 'register', 'orders', 'masters:customer', 'cust360', 'followups', 'apex:/projects', 'bills:proforma', 'bills:receipt', 'masters:product'],
  'Project Manager': ['apex:/projects', 'apex:/subcontractors', 'apex:/expenses', 'apex:/timeline', 'apex:/team', 'orders', 'mirs', 'vqs', 'pos', 'grns', 'vbills', 'masters:vendor', 'bills:ra_bill', 'approvals'],
  Accountant: ['apex:/projects', 'apex:/subcontractors', 'apex:/expenses', 'vbills', 'vpays', '#rep:payables', ...V5_BILLS, 'apex:/accounts/entries', ...V5_BOOKS],
};
const v5Role = () => (me() || {}).role_label;
const v5All = () => !V5_DAILY[v5Role()] || v5store.get('all.' + me().id, false);
function v5AllBtn() {
  const b = $('#v5All'); if (!b) return;
  b.classList.toggle('hidden', !V5_DAILY[v5Role()]);
  b.textContent = v5All() ? 'Show daily pages only' : 'Show all pages'; b.setAttribute('aria-pressed', String(v5All()));
}
function v5Tree() {
  const placed = new Set(['orderview', ...V5_DESK_PAGES, ...Object.values(V5_TREE).flatMap(gs => gs.flatMap(g => g[2]))]);
  const here = pageParent(pageTab()), daily = v5All() ? null : new Set([...V5_DAILY[v5Role()], here]);       // the page on screen is always in the tree
  const ok = t => v5known(t) && tabOk(t) && (!daily || daily.has(t));
  return mods().map(m => {
    const groups = (V5_TREE[m.g] || []).map(([name, hint, tabs]) => ({ name, hint, pages: tabs.filter(ok) }));
    const more = okCats(m).flatMap(c => okPages(c)).map(x => x[1]).filter(t => !placed.has(t) && ok(t));
    if (more.length) groups.push({ name: 'More', hint: 'Other pages', pages: more });
    return { m, groups: groups.filter(g => g.pages.length) };
  }).filter(x => x.groups.length);
}
function v5Where(tree) {           // the module and group of the page on screen
  const t = pageParent(pageTab());
  for (const x of tree) { const gi = x.groups.findIndex(g => g.pages.includes(t)); if (gi >= 0) return { m: x.m.g, g: gi }; }
  return null;
}
function v5SetDesk(k) {
  if (!V5_DESKS[k] || k === V5.desk) return;
  V5.desk = k; if (me()) v5store.set('desk.' + me().id, k);
  V5.built = ''; v5Build();
  if (S.view === 'home') v5Load(); else goTab('home');
}
function v5DeskMenu() {
  const desks = v5Desks(); if (desks.length < 2) return;
  popMenu($('#v5DeskBtn'), desks.map((d, i) => ({ label: d.label + ' desk', checked: d.key === V5.desk, key: 'Alt+' + (i + 1), act: () => v5SetDesk(d.key) })));
}
function v5Side(open) {            // narrow windows: the sidebar slides over the page
  const on = open === undefined ? !document.body.classList.contains('v5open') : open;
  document.body.classList.toggle('v5open', on);
  $('#v5Toggle').setAttribute('aria-expanded', String(on));
  if (on) { const f = $('#v5side .v5ni.on') || $('#v5side .v5ni'); f && f.focus(); }
}
function v5Init() {
  if ($('#v5side')) return;
  document.body.classList.add('v5'); document.documentElement.classList.add('v5');
  const side = document.createElement('aside'); side.id = 'v5side'; side.className = 'v5side'; side.setAttribute('aria-label', 'Desk');
  document.body.insertBefore(side, $('header.appbar'));
  const scrim = document.createElement('div'); scrim.id = 'v5Scrim'; scrim.className = 'v5scrim'; document.body.insertBefore(scrim, side.nextSibling);
  const tg = document.createElement('button'); tg.type = 'button'; tg.id = 'v5Toggle'; tg.className = 'v5toggle'; tg.setAttribute('aria-label', 'Show the desk menu'); tg.setAttribute('aria-expanded', 'false'); tg.innerHTML = v5svg(V5I.menu);
  $('.appbar .topbar').insertBefore(tg, $('.appbar .topbar').firstChild);
  tg.onclick = () => v5Side();
  scrim.onclick = () => v5Side(false);
  side.addEventListener('click', e => {
    const g = e.target.closest('[data-v5go]');
    if (g) { if (document.body.classList.contains('v5open')) v5Side(false); return g.dataset.v5go === 'home' ? goTab('home') : goPage(g.dataset.v5go); }
    const tb = e.target.closest('[data-tm], [data-tg]'); if (tb) return v5TreeToggle(tb);
    if (e.target.closest('#v5DeskBtn')) return v5DeskMenu();
    if (e.target.closest('#v5Brand')) return goTab('home');
  });
  side.addEventListener('keydown', e => {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.id === 'v5Brand') { e.preventDefault(); goTab('home'); }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      const bs = $$('#v5side button').filter(b => b.offsetParent), i = bs.indexOf(document.activeElement);
      if (i < 0) return; e.preventDefault(); bs[(i + (e.key === 'ArrowDown' ? 1 : bs.length - 1)) % bs.length].focus();
    }
    if ((e.key === 'ArrowRight' || e.key === 'ArrowLeft') && e.target.matches('[data-tm], [data-tg]')) {   // tree keys: right opens, left closes
      const open = e.target.getAttribute('aria-expanded') === 'true';
      if ((e.key === 'ArrowRight') !== open) { e.preventDefault(); v5TreeToggle(e.target); }
    }
    if (e.key === 'ArrowLeft' && e.target.matches('.v5tp') && V5.nav) { e.preventDefault(); const g = $(`#v5Tree [data-tg="${V5.nav.g}"]`); g && g.focus(); }
    if (e.key === 'Escape' && document.body.classList.contains('v5open')) { v5Side(false); $('#v5Toggle').focus(); }
  });
  document.addEventListener('keydown', e => {        // Alt+1..5: switch desk
    if (!e.altKey || e.ctrlKey || e.metaKey || !/^Digit[1-5]$/.test(e.code) || !me() || document.body.classList.contains('signing')) return;   // top-row digits only: Alt + number pad types characters
    if ($('#dlg:not(.hidden)') || $('#cmdk:not(.hidden)')) return;
    const d = v5Desks()[+e.code.slice(5) - 1]; if (!d) return;
    e.preventDefault(); v5SetDesk(d.key);
  });
  matchMedia('(min-width: 1000px)').addEventListener('change', q => { if (q.matches) v5Side(false); });
  // the home page: the desk sits in front of the old cards (which stay, hidden, for earlier layers)
  const h = document.createElement('div'); h.id = 'v5home'; h.className = 'v5home'; h.setAttribute('aria-live', 'off');
  $('#view-home').insertBefore(h, $('#view-home').firstChild);
  h.addEventListener('click', v5HomeClick);
  h.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const r = e.target.closest('.v5task, .v5wk'); if (!r || e.target !== r) return;
    e.preventDefault(); v5Open(r);
  });
  v5OrdersInit();
  // signing out or locking: nothing of the last person's desk stays in the page (E5)
  if (typeof showSignIn === 'function') { const _si = showSignIn; showSignIn = function (...a) { v5Clear(); return _si.apply(this, a); }; }
  if (typeof applyTheme === 'function') { const _at = applyTheme; applyTheme = function (...a) { const r = _at.apply(this, a); v5FrameItem(); return r; }; }
  v5WinInit();
}
function v5Clear() {
  V5.homeSeq = (V5.homeSeq || 0) + 1; V5.peekSeq = (V5.peekSeq || 0) + 1; V5.data = null; V5.uid = null; V5.desk = null; V5.built = ''; V5.nav = null; V5.tree = null;
  if ($('#v5side')) $('#v5side').innerHTML = '';
  if ($('#v5home')) $('#v5home').innerHTML = '';
  if (V5.peek) v5oClose();
  document.body.classList.remove('v5open');
}

/* the shell keeps itself in step with the rest of the app */
onHook('nav:rendered', () => {
  if (!$('#v5side')) v5Init();
  if (me()) { if (V5.uid !== me().id) { V5.uid = me().id; V5.data = null; V5.desk = null; V5.built = ''; } v5FollowDesk(); v5Build(); }
  v5PageTitle();
  const home = S.view === 'home';
  if (document.body.classList.contains('v5home-on') !== home) {
    document.body.classList.toggle('v5home-on', home);
    const ab = document.querySelector('.appbar'); if (ab) document.documentElement.style.setProperty('--apph', ab.offsetHeight + 'px');
  }
});
const _loadHome_v5 = loadHome;
loadHome = async function (...a) { v5Load(); return _loadHome_v5.apply(this, a); };
VIEW_HOOKS.home = loadHome;

/* the desk follows the page: open a Purchase page and the desk becomes Purchase (or Stores), and so on.
   Catalogue and Settings belong to every desk, so they leave it as it is. */
const V5_MOD_DESK = { sales: ['sales'], purchase: ['purchase', 'stores'], billing: ['accounts'], insights: ['management'] };
function v5FollowDesk() {
  if (!me() || S.view === 'home' || !V5.desk || pageParent(pageTab()) !== pageTab()) return;      // an open document does not change the desk
  const w = v5Where(V5.tree || v5Tree()); if (!w) return;
  const owners = V5_MOD_DESK[w.m]; if (!owners || owners.includes(V5.desk)) return;
  const have = v5Desks().map(d => d.key), k = owners.find(o => have.includes(o)); if (!k) return;
  V5.desk = k; v5store.set('desk.' + me().id, k); V5.built = '';
  v5Load();                                        // the desk's own to-do count and home, ready for when they go back
}

/* the page head: where you are (Module › Group) over the page's own name, at the top left where eyes land first.
   The sibling-page pills and the category button repeat the sidebar, so they go; a document's toolbar is left alone. */
function v5PageTitle() {
  const sn = $('#subnav'); if (!sn) return;
  const old = $('#v5Title'); if (old) old.remove();
  sn.classList.remove('v5titled');
  if (S.view === 'home' || sn.classList.contains('docmode') || sn.querySelector('.edbar')) return;
  const t = pageTab(), tree = V5.tree || v5Tree(), w = v5Where(tree), mine = V5_DESK_PAGES.includes(t); if (!w && !mine) return;
  const x = w && tree.find(y => y.m.g === w.m), g = w && x.groups[w.g];
  const el = document.createElement('div'); el.id = 'v5Title'; el.className = 'v5title';
  el.innerHTML = `<span class="v5bc">${mine ? 'Home' : `${esc(x.m.name)} › ${esc(g.name)}`}</span><h1>${esc(v5label(t))}</h1>`;
  sn.insertBefore(el, sn.firstChild); sn.classList.add('v5titled');
}

/* ================================================================== the desk home */
async function v5Load() {
  if (!me()) return;
  if (!$('#v5side')) v5Init();
  const seq = V5.homeSeq = (V5.homeSeq || 0) + 1;
  if (!V5.data) $('#v5home').innerHTML = v5Skeleton();
  const r = await api('desk_home', (me() && v5store.get('desk.' + me().id, '')) || V5.desk || '');
  if (seq !== V5.homeSeq) return;                         // a newer request (desk changed) is on its way
  if (!r.ok) { $('#v5home').innerHTML = `<div class="v5card v5err" role="alert"><b>The desk could not be loaded.</b> ${esc(r.error || '')} <button class="btn sm" data-v5act="reload">Try again</button></div>`; return; }
  V5.data = r.data;
  if (V5.desk !== r.data.desk) { V5.desk = r.data.desk; }
  V5.built = ''; v5Build(); v5Paint();
}
function v5Skeleton() {
  return `<div class="v5hello"><div><div class="v5sk" style="width:320px;height:30px"></div><div class="v5sk" style="width:240px;height:16px;margin-top:10px"></div></div></div>
    <div class="v5grid"><div class="v5card"><div class="v5sk" style="height:260px"></div></div><div class="v5card"><div class="v5sk" style="height:200px"></div></div></div>`;
}
function v5Hello() {
  const h = new Date().getHours();
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}
function v5Ring(g) {               // one compact measure: a small ring, then its label and what it is made of
  const p = g.pct == null ? null : Math.max(0, Math.min(1, Number(g.pct)));
  const R = 19, C = 2 * Math.PI * R;
  return `<div class="v5ring t-${p == null ? 'none' : esc(g.tone)}">
    <svg viewBox="0 0 48 48" class="v5rg" role="img" aria-label="${esc(g.label)}: ${esc(g.value_text || g.value)}"><circle cx="24" cy="24" r="${R}" class="bg"/>${p == null ? '' : `<circle cx="24" cy="24" r="${R}" class="fg" stroke-dasharray="${(C * p).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90 24 24)"/>`}</svg>
    <div class="v5rt"><b>${esc(g.label)}</b><span>${esc(g.sub || '')}</span></div><span class="v5rv">${esc(g.value_text || g.value)}</span></div>`;
}
const V5_TONE = { red: 'Late or at risk', amber: 'Due', blue: 'To do', green: 'Done' };
function v5Task(t, i) {
  const amt = v5amt(t.amount);
  return `<div class="v5task t-${esc(t.tone)}" role="listitem" tabindex="0" data-i="${i}" aria-label="${esc(V5_TONE[t.tone] || '')}: ${esc(t.title)}${amt ? ', ' + esc(amt) : ''}">
    <span class="v5dot" aria-hidden="true"></span>
    <span class="v5tx"><b>${esc(t.title)}</b>${t.sub ? `<span>${esc(t.sub)}</span>` : ''}</span>
    <span class="v5amt">${amt}</span>
    <button type="button" class="btn sm" data-i="${i}" tabindex="-1">${esc(t.action || 'Open')}</button></div>`;
}
function v5Day(iso) {
  const d = new Date(iso + 'T00:00:00'), t = new Date(todayISO() + 'T00:00:00'), n = Math.round((d - t) / 864e5);
  return n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric' });
}
/* Eye path (C4 X15): people look first at the top left of the content, read across the top, then down the left edge;
   the right half gets about a fifth of the looks. So: the headline (how much is waiting) at the top left, the list of
   what to do straight under it on the left, its words first and the amounts and buttons at the right end of each line;
   measures, dates and tips in the narrower right column. */
function v5Paint() {
  const d = V5.data; if (!d) return;
  const n = d.tasks.length + (d.more || 0), red = d.late || 0;
  const first = (d.name || me().name || '').split(' ')[0];
  const today = new Date(d.date + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });
  const ins = d.insight || {}, showIns = !!(ins.go || ins.open);
  const views = typeof savedViews === 'function' ? savedViews() : [];
  $('#v5home').innerHTML = `
    <div class="v5hello"><div>
      <h1>${n ? `${n} pending action${n > 1 ? 's' : ''}${red ? `<span class="v5late">${red} overdue</span>` : ''}` : 'No pending actions'}</h1>
      <p>${v5Hello()}, ${esc(first)} · ${esc(V5_DESKS[d.desk][0])} desk · ${esc(today)}</p></div>
      <div class="v5sp"></div>
      <button type="button" class="btn primary" data-v5act="new" aria-haspopup="menu">${v5svg(V5I.plus)}<span>New</span></button>
      <button type="button" class="iconbtn v5ref" data-v5act="reload" aria-label="Refresh" title="Refresh">${v5svg(V5I.refresh)}</button></div>
    <div class="v5grid">
      <section class="v5card v5desk" aria-labelledby="v5DeskH"><h2 id="v5DeskH" class="v5vh">Your desk, highest value at risk first</h2>
        ${d.tasks.length ? `<div class="v5tasks" role="list">${d.tasks.map(v5Task).join('')}</div>${d.more ? `<p class="small muted v5more">${d.more} more, smaller ones. They move up as earlier items are completed.</p>` : ''}`
          : `<div class="v5empty"><b>No pending items.</b><span>Nothing on the ${esc(V5_DESKS[d.desk][0])} desk needs you. New work shows here as it comes in.</span></div>`}</section>
      <div class="v5col">
        ${showIns ? `<section class="v5card v5ins" aria-labelledby="v5InH"><h2 id="v5InH">${esc(ins.title || 'For review')}</h2><p>${esc(ins.text || '')}</p><button type="button" class="btn sm" data-v5act="insight">Open</button></section>` : ''}
        <section class="v5card" aria-labelledby="v5RgH"><h2 id="v5RgH">Desk performance</h2><div class="v5rings">${d.rings.map(v5Ring).join('')}</div></section>
        <section class="v5card" aria-labelledby="v5WkH"><h2 id="v5WkH">Next 7 days</h2>
          ${d.week.length ? `<div class="v5week" role="list">${d.week.map((w, i) => `<div class="v5wk t-${esc(w.tone)}" role="listitem" tabindex="0" data-w="${i}"><span class="v5wd">${esc(v5Day(w.date))}</span><span class="v5tx"><b>${esc(w.title)}</b>${w.sub ? `<span>${esc(w.sub)}</span>` : ''}</span></div>`).join('')}</div>`
            : '<p class="small muted v5none">No items fall due in the next 7 days.</p>'}</section>
        ${views.length ? `<section class="v5card" aria-labelledby="v5VwH"><h2 id="v5VwH">Saved views</h2><div class="v5views">${views.map((v, i) => `<span class="v5vw"><button type="button" data-v5view="${i}">${esc(v.name)}</button><button type="button" class="iconbtn" data-v5vdel="${i}" aria-label="Remove the saved view ${esc(v.name)}" title="Remove">${v5svg(V5I.x)}</button></span>`).join('')}</div></section>` : ''}
      </div></div>`;
  v5Mark();
}
function v5Open(el) {
  const d = V5.data; if (!d) return;
  const t = el.dataset.i != null ? d.tasks[+el.dataset.i] : el.dataset.w != null ? d.week[+el.dataset.w] : null;
  if (t) v5Go(t);
}
async function v5Go(t) {
  try {
    if (t.open && t.open.id) return await openAny(t.open.kind, t.open.id);
    if (t.go) return await goPage(t.go);
  } catch (e) { toast(String(e.message || e), true); }
}
function v5HomeClick(e) {
  const a = e.target.closest('[data-v5act]');
  if (a) {
    if (a.dataset.v5act === 'reload') return v5Load();
    if (a.dataset.v5act === 'insight') return v5Go(V5.data.insight || {});
    if (a.dataset.v5act === 'new') return popMenu(a, CK_ACTIONS.filter(x => x.icon === 'plus' || x.icon === 'rupee').filter(x => !x.need || needOk(x.need))
      .map(x => ({ label: x.label.charAt(0).toUpperCase() + x.label.slice(1), icon: x.icon, act: x.go })), { alignRight: true });
  }
  const vw = e.target.closest('[data-v5view]'); if (vw) return openView(savedViews()[+vw.dataset.v5view]);
  const vd = e.target.closest('[data-v5vdel]'); if (vd) { const l = savedViews(); l.splice(+vd.dataset.v5vdel, 1); store.set('views', l); return v5Paint(); }
  const r = e.target.closest('.v5task, .v5wk'); if (r) v5Open(r);
}

/* ================================================================== Order Register: List / Board and the side panel */
function v5OrdersInit() {
  const tbl = $('#oTable'); if (!tbl || $('#v5oWrap')) return;
  [1, 4, 5].forEach(i => tbl.tHead.rows[0].cells[i].classList.add('v5opt'));     // date, quotation, entity: hidden while the panel is open
  const box = tbl.parentElement;                      // the overflow-x wrapper
  const wrap = document.createElement('div'); wrap.id = 'v5oWrap'; wrap.className = 'v5reg';
  box.parentElement.insertBefore(wrap, box);
  const main = document.createElement('div'); main.className = 'v5regmain'; wrap.appendChild(main); main.appendChild(box);
  const board = document.createElement('div'); board.id = 'v5oBoard'; board.className = 'v5board hscroll'; board.hidden = true; main.appendChild(board);
  const peek = document.createElement('aside'); peek.id = 'v5oPeek'; peek.className = 'v5peek'; peek.hidden = true; peek.setAttribute('aria-label', 'Order details'); peek.tabIndex = -1; wrap.appendChild(peek);
  const seg = document.createElement('div'); seg.className = 'v5seg'; seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', 'Show orders as');
  seg.innerHTML = `<button type="button" data-v5m="list" aria-pressed="true">${v5svg(V5I.list)}List</button><button type="button" data-v5m="board" aria-pressed="false">${v5svg(V5I.board)}Board</button>`;
  $('#oSearch').parentElement.insertBefore(seg, $('#oSearch'));
  seg.onclick = e => { const b = e.target.closest('[data-v5m]'); if (b) v5oMode(b.dataset.v5m); };
  V5.mode = v5store.get('ordersMode', 'list'); v5oMode(V5.mode, true);
  // a click on a row (not on its buttons or links) shows the panel; double-click or Enter opens the order
  wrap.addEventListener('click', e => {              // capture on an outer box: runs before the register's "click a row to open it"
    if (e.target.closest('button, a, input, select, label, textarea, [data-oact], .v4ck, .chipbtn, .rowkey')) return;
    const tr = e.target.closest('#oTable tbody tr[data-id]'); if (!tr) return;
    if (getSelection().toString()) return;
    e.stopPropagation(); v5oPeek(tr.dataset.id);
  }, true);
  tbl.tBodies[0].addEventListener('dblclick', e => {
    if (e.target.closest('button, a, input, select, .v4ck')) return;
    const tr = e.target.closest('tr[data-id]'); if (tr) { getSelection && getSelection().removeAllRanges(); openOrderView(tr.dataset.id); }
  });
  tbl.tBodies[0].addEventListener('keydown', e => {
    const tr = e.target.closest('tr[data-id]'); if (!tr || e.target !== tr) return;
    if (e.key === 'Enter') { e.preventDefault(); openOrderView(tr.dataset.id); }
    else if (e.key === ' ') { e.preventDefault(); v5oPeek(tr.dataset.id); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault(); const n = e.key === 'ArrowDown' ? tr.nextElementSibling : tr.previousElementSibling;
      if (n && n.dataset.id) { n.focus(); if (V5.peek) v5oPeek(n.dataset.id); }
    }
  });
  board.addEventListener('click', e => { const c = e.target.closest('[data-id]'); if (c) v5oPeek(c.dataset.id); });
  board.addEventListener('dblclick', e => { const c = e.target.closest('[data-id]'); if (c) openOrderView(c.dataset.id); });
  board.addEventListener('keydown', e => { const c = e.target.closest('[data-id]'); if (!c || e.target !== c) return; if (e.key === 'Enter') { e.preventDefault(); openOrderView(c.dataset.id); } else if (e.key === ' ') { e.preventDefault(); v5oPeek(c.dataset.id); } });
  peek.addEventListener('click', v5oPeekClick);
  peek.addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); v5oClose(true); } });
}
function v5oMode(m, quiet) {
  V5.mode = m === 'board' ? 'board' : 'list'; v5store.set('ordersMode', V5.mode);
  $$('#view-orders .v5seg [data-v5m]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v5m === V5.mode)));
  $('#oTable').parentElement.hidden = V5.mode === 'board';
  $('#v5oBoard').hidden = V5.mode !== 'board';
  if (!quiet) renderOrders();
}
const _renderOrders_v5 = renderOrders;
renderOrders = function (...a) {
  const r = _renderOrders_v5.apply(this, a);
  $$('#oTable tbody tr[data-id]').forEach(tr => { tr.tabIndex = 0; tr.classList.toggle('v5sel', tr.dataset.id === V5.peek); const own = [...tr.cells].filter(c => !c.classList.contains('v4ck')); own.forEach((c, i) => c.classList.toggle('v5opt', [1, 4, 5].includes(i))); });
  if (V5.mode === 'board') v5oBoard();
  if (V5.peek && !(DD.orders || []).some(o => o.id === V5.peek)) v5oClose();
  if ($('#oEmpty')) $('#oEmpty').classList.toggle('hidden', filteredOrders().length > 0 || V5.mode === 'board');
  return r;
};
function v5oFlags(r) {
  const out = [], today = todayISO();
  if (r.delivery_date && r.delivery_date < today && !['Fully billed', 'Closed', 'Cancelled'].includes(r.display_status)) out.push(['red', `Delivery date ${dfmt(r.delivery_date)} has passed`]);
  else if (r.delivery_date && r.delivery_date <= addDays(today, 15) && !['Fully billed', 'Closed', 'Cancelled'].includes(r.display_status)) out.push(['amber', `Delivery due ${dfmt(r.delivery_date)}`]);
  if (r.approval_state === 'pending' || (r.approval && r.approval.state === 'pending')) out.push(['amber', 'Pending approval']);
  if (r.duplicate_no) out.push(['red', 'Another order has the same number']);
  if (r.conflict_copy) out.push(['red', 'A second copy was saved on another PC']);
  if (r.cust_po_no && !r.cust_po_file) out.push(['blue', 'Customer PO document not uploaded']);
  return out;
}
function v5oBoard() {
  const rows = filteredOrders(), cols = SO_STATUSES.filter(s => s !== 'Cancelled' || rows.some(r => r.display_status === s));
  $('#v5oBoard').innerHTML = cols.map(s => {
    const rs = rows.filter(r => r.display_status === s), tot = rs.reduce((a, r) => a + Number(r.taxable || 0), 0);
    return `<section class="v5bcol" aria-label="${esc(s)}"><div class="v5bh"><b>${esc(s)}</b><span>${rs.length}${tot ? ' · ' + v5amt(tot) : ''}</span></div>
      ${rs.length ? rs.map(r => { const f = v5oFlags(r)[0]; return `<div class="v5bcard${r.id === V5.peek ? ' v5sel' : ''}" data-id="${esc(r.id)}" tabindex="0" role="button" aria-label="${esc(r.doc_no + ', ' + r.customer)}">
        <div class="v5bt"><b>${esc(r.doc_no)}</b><span>${v5amt(r.taxable) || '₹ 0'}</span></div><div class="v5bc">${esc(r.customer)}</div>
        ${f ? `<div class="v5flag t-${f[0]}">${esc(f[1])}</div>` : ''}</div>`; }).join('') : '<div class="v5bempty">None</div>'}</section>`;
  }).join('') || '<div class="v5empty"><span>No orders match.</span></div>';
}
async function v5oPeek(id) {
  const r = (DD.orders || []).find(x => x.id === id); if (!r) return;
  V5.peek = id; const seq = V5.peekSeq = (V5.peekSeq || 0) + 1;
  $$('#oTable tbody tr[data-id], #v5oBoard [data-id]').forEach(x => x.classList.toggle('v5sel', x.dataset.id === id));
  const p = $('#v5oPeek'); const wasHidden = p.hidden; p.hidden = false; $('#v5oWrap').classList.add('peeking');
  const f = (l, v) => `<div class="v5f"><span>${l}</span><b>${v || '<span class="muted">—</span>'}</b></div>`;
  const flags = v5oFlags(r);
  p.innerHTML = `<div class="v5ph"><div><div class="v5pk">Sales order</div><h3>${esc(r.doc_no)}</h3><div class="v5pc">${esc(r.customer)}</div></div>
      <button type="button" class="iconbtn" data-pk="close" aria-label="Close the panel" title="Close (Esc)">${v5svg(V5I.x)}</button></div>
    <div class="v5pst">${soChip(r.display_status)}</div>
    <div class="v5pa"><button type="button" class="btn primary sm" data-pk="view">${v5svg(V5I.open)}Open order</button>
      <button type="button" class="btn sm" data-pk="edit" ${can('so', 'E') ? '' : 'hidden'}>Edit</button><button type="button" class="btn sm" data-pk="pdf">PDF</button><button type="button" class="btn sm" data-pk="more" aria-haspopup="dialog">More…</button></div>
    <div class="v5facts">${f('Order value', '₹ ' + money(r.taxable))}${f('Billed', '₹ ' + money(r.billed_value))}${f('Balance to bill', '₹ ' + money(r.balance_value))}${f('Customer PO', esc(r.cust_po_no || ''))}${f('Order date', dfmt(r.date))}${f('Delivery by', r.delivery_date ? dfmt(r.delivery_date) : '')}</div>
    <h4>Journey</h4><div class="v5jr" id="v5oJr"><div class="v5sk" style="height:120px"></div></div>
    <h4>Reason for flag</h4>${flags.length ? `<ul class="v5why">${flags.map(([t, x]) => `<li class="t-${t}">${esc(x)}</li>`).join('')}</ul>` : '<p class="small muted v5ok">No overdue or missing items.</p>'}`;
  if (wasHidden) p.focus({ preventScroll: true });
  const res = await api('order_progress', id);
  if (seq !== V5.peekSeq || V5.peek !== id || !$('#v5oJr')) return;
  if (!res.ok) { $('#v5oJr').innerHTML = `<p class="small muted">${esc(res.error || 'Could not load')}</p>`; return; }
  $('#v5oJr').innerHTML = res.data.stages.map(s => { const pc = Math.max(0, Math.min(100, Number(s.pct || 0))); return `<div class="v5js${pc >= 99.5 ? ' done' : pc > 0 ? ' part' : ''}"><span class="v5jl">${esc(s.label)}</span>
    <span class="v5jb" role="progressbar" aria-label="${esc(s.label)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(pc)}"><i style="width:${pc}%"></i></span><span class="v5jv">${Math.round(pc)}%</span></div>`; }).join('');
}
function v5oClose(refocus) {
  const id = V5.peek; V5.peek = null; V5.peekSeq = (V5.peekSeq || 0) + 1;
  const p = $('#v5oPeek'); if (!p) return;
  p.hidden = true; p.innerHTML = ''; $('#v5oWrap').classList.remove('peeking');
  $$('#oTable tbody tr.v5sel, #v5oBoard .v5sel').forEach(x => x.classList.remove('v5sel'));
  if (refocus && id) { const t = $(`#oTable tbody tr[data-id="${CSS.escape(id)}"]`) || $(`#v5oBoard [data-id="${CSS.escape(id)}"]`); t && t.focus(); }
}
async function v5oPeekClick(e) {
  const b = e.target.closest('[data-pk]'); if (!b) return;
  const id = V5.peek, r = (DD.orders || []).find(x => x.id === id);
  if (b.dataset.pk === 'close') return v5oClose(true);
  if (!r) return;
  if (b.dataset.pk === 'view') return openOrderView(id);
  if (b.dataset.pk === 'edit') return openOrder(id);
  if (b.dataset.pk === 'pdf') { const res = await api('export_order_pdf', id, true); return res.ok ? toast('PDF saved: ' + res.data.path, false, 6000) : toast(res.error, true); }
  if (b.dataset.pk === 'more') return orderMore(r);
}
const _vh_orders_v5 = VIEW_HOOKS.orders;
VIEW_HOOKS.orders = function (...a) { if (V5.peek) v5oClose(); return _vh_orders_v5 ? _vh_orders_v5.apply(this, a) : undefined; };

/* the first-run tour points at the new places */
if (typeof TOUR !== 'undefined') {
  const t0 = TOUR.find(x => x.sel === '#rail'); if (t0) Object.assign(t0, { sel: '#v5side', t: 'Your desk', b: 'Select your desk at the top (Sales, Purchase, Stores, Accounts or Management; Alt+1 to 5). Below it every page, as Module › Group › Page.' });
  const t1 = TOUR.find(x => x.sel === '#hmAttn'); if (t1) Object.assign(t1, { sel: '#v5home .v5hello', t: 'Pending actions', b: 'Number of items assigned to you today, and the number overdue. The measures for the desk are on the right.' });
  const t2 = TOUR.find(x => x.sel === '#hmMods'); if (t2) Object.assign(t2, { sel: '#v5home .v5desk', t: 'Assigned to you', b: 'Pending actions, highest value at risk first. Click a line, or its button, to open the document.' });
}

/* ================================================================== v5.1.3: the app bar is the window's title bar
   Done the way Electron apps (the Claude desktop app among them) do it: the window is a normal Windows window without
   its title strip, and the empty parts of the top bar are marked as the title bar (CSS app-region: drag, which WebView2
   hands to Windows). So Windows moves and snaps the window, restores it when it is dragged down from maximised and
   maximises it on a double-click. The left, right and bottom edges are Windows' own; the top edge and top corners are
   thin handles here. Apex draws minimise, maximise and close. If any of this is not available on the PC, the
   standard title bar stays (core/titlebar.py), and the name menu can choose it on purpose. */
const V5W = { on: false, max: false, busy: false, next: null };
const V5WI = { min: '<path d="M5 12h14"/>', max: '<rect x="5.5" y="5.5" width="13" height="13" rx="1.5"/>',
  rest: '<rect x="5.5" y="8.5" width="10" height="10" rx="1.5"/><path d="M8.5 8.5V6.5a1 1 0 0 1 1-1h8a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1h-2"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>' };
function v5WinSend(name, ...args) {         // one call at a time; the newest waiting one wins (smooth resizing)
  if (V5W.busy) { V5W.next = [name, args]; return; }
  V5W.busy = true;
  api(name, ...args).finally(() => { V5W.busy = false; const n = V5W.next; V5W.next = null; if (n) v5WinSend(n[0], ...n[1]); });
}
function v5WinMax(m) {
  V5W.max = !!m; document.body.classList.toggle('v5max', V5W.max);
  const b = $('#v5WinMax'); if (!b) return;
  b.innerHTML = v5svg(V5W.max ? V5WI.rest : V5WI.max);
  b.setAttribute('aria-label', V5W.max ? 'Restore down' : 'Maximise'); b.title = V5W.max ? 'Restore down' : 'Maximise';
}
async function v5WinCtl(a) {
  if (a === 'close') {
    if (S.dirty && !(await confirmDlg('Close Apex?', 'This document has changes that are not saved yet. Close anyway?', 'Close'))) return;
    try { typeof saveDraftNow === 'function' && saveDraftNow(); } catch (e) { uiErr(e, 'v5.js:518'); }
    try { typeof releaseLock === 'function' && releaseLock(); } catch (e) { uiErr(e, 'v5.js:519'); }
  }
  const r = await api('win_ctl', a);
  if (r.ok && r.data && a !== 'close') v5WinMax(r.data.maximized);
}
async function v5WinInit() {
  if (V5W.on || !S.init || !S.init.native) return;
  const r = await api('win_info'); if (!r.ok) return;
  V5W.native_frame = r.data.native_frame; V5W.why = r.data.why || '';
  if (!r.data.frameless) return;
  V5W.on = true; V5W.mode = r.data.mode; document.body.classList.add('v5frameless');
  document.documentElement.classList.add('v5frameless', r.data.mode === 'region' ? 'v5region' : 'v5jsdrag');
  if (r.data.mode !== 'region') v5JsDrag();
  const box = document.createElement('div'); box.id = 'v5Win'; box.className = 'v5win'; box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'Window');
  box.innerHTML = `<button type="button" data-w="minimize" aria-label="Minimise" title="Minimise" tabindex="-1">${v5svg(V5WI.min)}</button><button type="button" id="v5WinMax" data-w="toggle" tabindex="-1"></button><button type="button" class="v5wx" data-w="close" aria-label="Close" title="Close" tabindex="-1">${v5svg(V5WI.x)}</button>`;
  document.body.appendChild(box);
  box.addEventListener('click', e => { const b = e.target.closest('[data-w]'); if (b) v5WinCtl(b.dataset.w); });
  v5WinMax(r.data.maximized);
  for (const d of ['n', 'ne', 'nw']) {       // the top edge and corners; Windows keeps the others
    const h = document.createElement('div'); h.className = 'v5edge v5e-' + d; h.dataset.e = d; h.setAttribute('aria-hidden', 'true');
    document.body.appendChild(h);
    h.addEventListener('pointerdown', async e => {
      if (e.button !== 0 || V5W.max) return;
      e.preventDefault(); h.setPointerCapture(e.pointerId);
      const sx = e.screenX, sy = e.screenY;
      await api('win_edge', 'begin', 0, 0);
      const mv = ev => v5WinSend('win_edge', d, ev.screenX - sx, ev.screenY - sy);
      const up = () => { h.removeEventListener('pointermove', mv); h.removeEventListener('pointerup', up); h.removeEventListener('pointercancel', up); };
      h.addEventListener('pointermove', mv); h.addEventListener('pointerup', up); h.addEventListener('pointercancel', up);
    });
  }
  // a double-click or a drag on the title bar, Win+Up, snapping: the state changes without us; check after each resize
  let rt = 0;
  window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(async () => { const q = await api('win_info'); if (q.ok) v5WinMax(q.data.maximized); }, 200); });
}
/* an older WebView2 cannot hand the top bar to Windows: Apex moves the window itself (no snapping) */
function v5DragZone(t, y) {
  if (t.closest('button, a, input, select, textarea, label, [role="button"], [role="menu"], [tabindex]:not([tabindex="-1"]), .navsearch, .who, .namemenu, #nameMenu, .edbar, .v5win, .v5edge')) return false;
  if (document.body.classList.contains('signing')) return y < 48 && !!t.closest('#signin');
  return !!t.closest('.appbar');
}
function v5JsDrag() {
  document.addEventListener('dblclick', e => { if (e.button === 0 && v5DragZone(e.target, e.clientY)) { e.preventDefault(); v5WinCtl('toggle'); } }, true);
  document.addEventListener('pointerdown', e => {
    if (e.button !== 0 || !v5DragZone(e.target, e.clientY)) return;
    e.preventDefault();
    const el = e.target;
    let sx = e.screenX, sy = e.screenY, wx = window.screenX, wy = window.screenY, restored = false;
    try { el.setPointerCapture(e.pointerId); } catch (x) { uiErr(x, 'v5.js:567'); }
    const mv = async ev => {
      if (V5W.max) {                                   // dragged down from maximised: restore under the pointer first
        if (restored || Math.abs(ev.screenX - sx) + Math.abs(ev.screenY - sy) < 6) return;
        restored = true; await v5WinCtl('restore');
        wx = ev.screenX - Math.min(ev.clientX, 300); wy = ev.screenY - ev.clientY; sx = ev.screenX; sy = ev.screenY;
        return v5WinSend('win_move', wx, wy);
      }
      v5WinSend('win_move', wx + ev.screenX - sx, wy + ev.screenY - sy);
    };
    const up = () => { el.removeEventListener('pointermove', mv); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); };
    el.addEventListener('pointermove', mv); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
  }, true);
}
/* the name menu: switch between Apex's own title bar and the standard Windows one */
function v5FrameItem() {
  const m = $('#nameMenu'); if (!m || m.querySelector('[data-v5frame]') || !S.init || !S.init.native || !/Windows/.test(navigator.userAgent)) return;
  const own = !V5W.native_frame;
  m.insertAdjacentHTML('beforeend', `<button data-v5frame="${own ? '1' : '0'}">${own ? '▭ Use the standard Windows title bar' : '▭ Use Apex\'s own title bar'}</button>`);
}
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-v5frame]'); if (!b) return;
  const m = $('#nameMenu'); if (m) m.classList.remove('show');
  const r = await api('win_frame', b.dataset.v5frame === '1');
  if (!r.ok) return toast(r.error, true);
  V5W.native_frame = r.data.native_frame; b.remove();
  toast(r.data.native_frame ? 'The standard Windows title bar comes back when Apex is next opened.' : 'Apex\'s own title bar is used from the next time Apex opens.', false, 6000);
});
const v5wt = setInterval(() => { if (typeof S !== 'undefined' && S.init) { clearInterval(v5wt); v5WinInit(); } }, 200);   // as soon as the PC has answered, before sign-in too
