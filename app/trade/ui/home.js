/* ================================================================== HOME: the landing page
   Top: the dashboard figures (each opens its report) and what needs attention.
   Below: one card per module. Every card has the same four rows - name, two figures, two actions, links - and
   the rows line up across cards (CSS subgrid), whatever the text length or number of links. */
const ACT_TIP = { '＋ Quotation': 'New quotation', '＋ Sales order': 'New sales order', '＋ RFQ': 'New vendor RFQ', '＋ Vendor PO': 'New vendor purchase order', '＋ Invoice': 'Tax invoice from a sales order', '＋ Payment': 'Record a customer receipt', 'Dashboard': 'Open the dashboard', 'Analytics': 'Sales, collections and procurement charts', 'Reports': 'Open reports' };
const HOME_MODULES = [
  {
    key: 'sales', icon: 'sales', name: 'Sales',
    stats: d => [[kv(d, 'quotes_open'), 'Quotations open'], [rs(kv(d, 'to_bill')), 'Order book to bill']],
    actions: [['＋ Quotation', () => leaveAnyEditorOk().then(ok => ok && newQuote())],
              ['＋ Sales order', () => leaveAnyEditorOk().then(ok => ok && newOrder())]],
    links: [['Quotations', 'register'], ['Sales Orders', 'orders'], ['Customers', 'masters:customer']],
  },
  {
    key: 'purchase', icon: 'purchase', name: 'Purchase',
    stats: d => [[(d.po_drafts || []).length, 'Vendor POs in draft'], [(d.to_buy || []).length, 'Orders with lines pending purchase']],
    actions: [['＋ RFQ', () => leaveAnyEditorOk().then(ok => ok && newVendor('vq'))],
              ['＋ Vendor PO', () => leaveAnyEditorOk().then(ok => ok && newVendor('po'))]],
    links: [['Vendor RFQs & Quotes', 'vqs'], ['Vendor POs', 'pos'], ['Vendors', 'masters:vendor']],
  },
  {
    key: 'billing', icon: 'billing', name: 'Billing & Collections',
    stats: d => [[kv(d, 'tally'), 'Pending issue'], [rs(kv(d, 'outstanding')), 'Outstanding']],
    actions: [['＋ Invoice', async () => { await goTab('bills:invoice'); if (S.view === 'bills') billFromOrder('invoice'); }],
              ['＋ Payment', () => leaveAnyEditorOk().then(ok => ok && newRc({}))]],
    links: [['Proforma Invoices', 'bills:proforma'], ['Tax Invoices', 'bills:invoice'], ['RA Bills', 'bills:ra_bill'], ['Credit Notes', 'bills:credit_note'], ['Receipts From Customers', 'bills:receipt']],
  },
  {
    key: 'insights', icon: 'insights', name: 'Insights',
    stats: d => [[rs(kv(d, 'billed_fy')), 'Billed this FY'], [kv(d, 'win_rate'), 'Win rate this FY']],
    actions: [['Business Overview', () => goTab('dashboard')], ['Analytics', () => goTab('analytics')], ['Reports', () => goTab('reports')]],
    links: [['Receivables & Ageing', '#rep:receivables'], ['Bills Pending Issue', '#rep:tally'], ['GST Sales Register', '#rep:sales_register'], ['Order Book', '#rep:order_book']],
  },
  {
    key: 'catalogue', icon: 'catalogue', name: 'Catalogue',
    stats: (d, x) => [[x.products ?? '…', 'Products'], [x.hsn ?? '…', 'HSN rules']],
    actions: [['Products', () => goTab('masters:product')], ['HSN / SAC Search', () => goTab('hsn:search')]],
    links: [['HSN Rules', 'hsn:master']],
  },
  {
    key: 'settings', icon: 'settings', name: 'Settings',
    stats: () => [[(S.init.entities || []).length, 'Companies'], ['v' + (S.init.version || ''), 'App version']],
    actions: [['Company & Branding', () => goTab('settings:company')], ['Document Numbering', () => goTab('settings:series')]],
    links: [['Documents & PDF Defaults', 'settings:defaults'], ['Rules & Limits', 'settings:rules'], ['Terms Templates', 'settings:terms'], ['Users', 'apex:/users'], ['Backups And Error Log', 'apex:/system']],
  },
];
/* the dashboard figures shown on My desk (all of them are on Insights › Dashboard) */
const HOME_KPIS = ['billed_fy', 'received_month', 'outstanding', 'overdue', 'tally'];
/* line icons, 24 px grid, 1.75 stroke (no hairlines); they move a little on hover (off with reduced motion) */
const MOD_ICON = {
  sales: '<path d="M4 17l5-5 3.5 3.5L20 8"/><path d="M15 8h5v5"/>',
  purchase: '<path d="M3 4h2.2l2.3 11h10.8l2-7.5H7"/><circle cx="9.5" cy="19" r="1.4"/><circle cx="17" cy="19" r="1.4"/>',
  billing: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
  insights: '<path d="M4 20V10M10 20V4M16 20v-7M21 20H3"/>',
  catalogue: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M4.2 6l2.6 1.5M17.2 16.5l2.6 1.5M4.2 18l2.6-1.5M17.2 7.5L19.8 6"/>',
};
const modIcon = k => (typeof VI !== 'undefined' && VI[k]) ? vi(k) : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${MOD_ICON[k] || ''}</svg>`;   // same icons as the left bar
const rs = v => '₹ ' + Math.round(num(v)).toLocaleString('en-IN');
function kv(d, key) { const k = ((d && d.kpis) || []).find(x => x.key === key); return k ? k.value : '0'; }
const HOME_ACT = [];
function homeAct(fn) { HOME_ACT.push(fn); return HOME_ACT.length - 1; }

VIEW_HOOKS.home = loadHome;
async function loadHome() {
  const h = new Date().getHours(), who = (S.init.user || '').split(' ')[0];
  $('#hmHello').textContent = `${h < 12 ? 'Good Morning' : h < 17 ? 'Good Afternoon' : 'Good Evening'}${who ? ', ' + who : ''}`;
  $('#hmSub').textContent = new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  renderHome(null, {});
  const [d, prods] = await Promise.all([call('dashboard').catch(() => null), call('list_master', 'product').catch(() => null)]);
  const x = { products: prods ? prods.rows.length : '–', hsn: (S.init.hsn || []).length || '–' };
  if (S.view === 'home') renderHome(d, x);
}
function renderHome(d, x) {
  HOME_ACT.length = 0;
  const wait = !d;
  /* dashboard figures */
  const all = (d && d.kpis) || [];
  let kp = HOME_KPIS.map(k => all.find(z => z.key === k) || (wait ? { key: k, label: '', value: '' } : null)).filter(Boolean);
  if (!wait && kp.length < HOME_KPIS.length) kp = kp.concat(all.filter(z => !kp.includes(z))).slice(0, HOME_KPIS.length);   // tiles this role sees
  $('#hmKpis').innerHTML = kp.map(k => `<button class="hkpi${k.alert ? ' hot' : ''}" ${k.go ? `data-hgo="#rep:${k.go}"` : 'data-hgo="dashboard"'} title="${esc(k.hint || 'Open')}">
      <span class="hkv">${wait ? '<span class="skel" style="width:110px"></span>' : esc(k.type === 'money' ? rs(k.value) : k.value)}</span><span class="hkl">${wait ? '<span class="skel" style="width:140px;height:12px"></span>' : esc(k.label || '')}</span></button>`).join('');
  /* needs attention */
  const attn = [];
  if (d) {
    if (num(kv(d, 'overdue')) > 0) attn.push(['err', `${rs(kv(d, 'overdue'))} overdue from customers`, '#rep:receivables']);
    if (num(kv(d, 'tally')) > 0) attn.push(['warn', `${kv(d, 'tally')} bills pending issue`, '#rep:tally']);
    if ((d.pi_due || []).length) attn.push(['info', `${d.pi_due.length} proforma advance${d.pi_due.length > 1 ? 's' : ''} awaited`, 'bills:proforma']);
    if ((d.po_drafts || []).length) attn.push(['info', `${d.po_drafts.length} Vendor PO${d.po_drafts.length > 1 ? 's' : ''} in draft`, 'pos']);
  }
  $('#hmAttn').innerHTML = !d ? '' : `<span class="attnl">Requires Attention</span>` + (attn.length
    ? attn.map(([c, t, g]) => `<button class="attnchip ${c}" data-hgo="${g}">${esc(t)}<span class="chev">›</span></button>`).join('')
    : '<span class="attnok">✓ No pending items</span>');
  /* module cards */
  // Catalogue and Settings are looked up now and then: a compact strip under the four main modules
  $('#hmUtil').innerHTML = HOME_MODULES.filter(m => ['catalogue', 'settings'].includes(m.key)).map(m => `<section class="modcard util" data-mod="${m.key}">
      <button class="modhead" data-hgo="${GROUPS[m.key][0][0]}" title="Open ${esc(m.name)}"><span class="modicon">${modIcon(m.icon)}</span><h3>${esc(m.name)}</h3></button>
      <div class="modlinks">${m.actions.map(([l, fn]) => `<a href="#" data-hact="${homeAct(fn)}"><span>${esc(l.replace(/^＋\s*/, ''))}</span><span class="chev">›</span></a>`).join('')}${m.links.map(([l, t]) => `<a href="#" data-hgo="${t}"><span>${esc(l)}</span><span class="chev">›</span></a>`).join('')}</div></section>`).join('');
  $('#hmMods').innerHTML = HOME_MODULES.filter(m => !['catalogue', 'settings'].includes(m.key)).map(m => {
    const has = key => !d || (d.kpis || []).some(z => z.key === key);       // figures this role is not given stay hidden
    const hideStats = (m.key === 'billing' && !has('tally')) || (m.key === 'insights' && !has('billed_fy')) || (m.key === 'purchase' && typeof can === 'function' && !can('po'));
    const stats = hideStats ? [] : wait && !['catalogue', 'settings'].includes(m.key) ? [[null, ''], [null, '']] : m.stats(d || {}, x);
    return `<section class="modcard" data-mod="${m.key}">
      <button class="modhead" data-hgo="${GROUPS[m.key][0][0]}" title="Open ${esc(m.name)}"><span class="modicon">${modIcon(m.icon)}</span><h3>${esc(m.name)}</h3><span class="chev">›</span></button>
      <div class="modstats">${stats.map(([v, l]) => `<div class="mstat"><span class="msv">${v === null ? '<span class="skel" style="width:60px"></span>' : esc(v)}</span><span class="msl">${v === null ? '<span class="skel" style="width:90px;height:11px"></span>' : esc(l)}</span></div>`).join('')}</div>
      <div class="modacts">${m.actions.map(([l, fn]) => `<button class="btn tonal" data-hact="${homeAct(fn)}" title="${esc(ACT_TIP[l] || l)}">${esc(l)}</button>`).join('')}</div>
      <div class="modlinks">${m.links.map(([l, t]) => `<a href="#" data-hgo="${t}"><span>${esc(l)}</span><span class="chev">›</span></a>`).join('')}</div>
    </section>`;
  }).join('');
}
$('#view-home').addEventListener('click', async ev => {
  const a = ev.target.closest('[data-hact]');
  if (a) { ev.preventDefault(); const fn = HOME_ACT[+a.dataset.hact]; if (fn) { try { await fn(); } catch (e) { uiErr(e, 'home.js:113'); } } return; }
  const g = ev.target.closest('[data-hgo]'); if (!g) return; ev.preventDefault();
  const t = g.dataset.hgo;
  if (t.startsWith('#rep:')) { BL.rep = t.slice(5); return goTab('reports'); }
  goTab(t);
});
$('#hmRefresh').onclick = () => loadHome();   // the latest loadHome (later versions add to it)

/* Quick create: the "New …" actions this role may use, in one menu */
$('#hmQuick').onclick = () => popMenu($('#hmQuick'), CK_ACTIONS.filter(a => a.icon === 'plus' || a.icon === 'rupee').filter(a => !a.need || needOk(a.need))
  .map(a => ({ label: a.label.charAt(0).toUpperCase() + a.label.slice(1), icon: a.icon, act: a.go })), { alignRight: true });
