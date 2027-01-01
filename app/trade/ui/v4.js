/* Apex v4.0
   1. Delivery challans (Sales › Sales Orders) and goods received notes (Procurement › Purchase Orders)
   2. Order progress at a glance: ordered → purchased → received → delivered → billed → collected
   3. Quotations: last price used, follow-up dates, line templates, bulk edit of lines
   4. Follow-ups page: quotations to follow up and overdue payments with ready reminders
   5. Customer timeline with call notes, statement of account, credit limit warning
   6. Email any document from Apex (Outlook / Mail opens a new message with the PDF attached)
   7. Registers: select rows → export to Excel, PDFs as one zip, change status (quotations)
   8. Saved views pinned to Home; Order Profit and Salesperson Summary reports
   9. PDF copies: save every PDF to a folder of this PC as well, or choose where each time
   10. A lighter, clearer page switcher (top left) */

/* ================================================================== icons and navigation */
Object.assign(IC, {
  calendar: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M9 3v4M15 3v4"/>',
  truck: '<path d="M3 7h11v9H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="17.5" r="1.6"/><circle cx="17.5" cy="17.5" r="1.6"/>',
  rows2: '<path d="M4 6h16M4 12h16M4 18h10"/>',
  bookmark: '<path d="M7 4h10v16l-5-3.5L7 20z"/>',
});
(() => {
  const sales = NAV3.find(m => m.g === 'sales');
  const so = sales.cats.find(c => c.c === 'Sales Orders');
  so.d = 'Customer POs, order delivery and challans'; so.pages.push(['Delivery Challans', 'dcs']);
  sales.cats.splice(2, 0, { c: 'Follow-ups', d: 'Quotation and payment follow-ups', pages: [['Follow-ups', 'followups']] });
  const cu = sales.cats.find(c => c.c === 'Customers');
  cu.d = 'Customer master, timeline and statements'; cu.pages.push(['Customer Timeline', 'cust360']);
  const pur = NAV3.find(m => m.g === 'purchase'), poc = pur.cats.find(c => c.c === 'Vendor POs');
  poc.d = 'Vendor POs and material received'; poc.pages.push(['Goods Received Notes', 'grns']);
  const ins = NAV3.find(m => m.g === 'insights'), sr = ins.cats.find(c => c.c === 'Sales Reports');
  if (sr) { sr.d = 'Order book, margin, profit, salespeople'; sr.pages.push(['Planned vs Actual Margin', '#rep:order_profit'], ['Salesperson Summary', '#rep:sales_people']); }
  DOC_TABS.push(['dcedit', 'Delivery Challan', 'sales'], ['grnedit', 'Goods Received Note', 'purchase']);
  const hm = HOME_MODULES.find(m => m.key === 'sales');
  if (hm) hm.links.push(['Delivery Challans', 'dcs'], ['Follow-ups', 'followups'], ['Customer Timeline', 'cust360']);
  const hp = HOME_MODULES.find(m => m.key === 'purchase');
  if (hp) hp.links.push(['Goods Received Notes', 'grns']);
  if (typeof GROUPS !== 'undefined') {
    if (GROUPS.sales) GROUPS.sales.push(['dcs', 'Delivery Challans'], ['followups', 'Follow-ups'], ['cust360', 'Customer Timeline']);
    if (GROUPS.purchase) GROUPS.purchase.push(['grns', 'Goods Received Notes']);
  }
})();
document.addEventListener('DOMContentLoaded', () => {
  const _ta = tabArea;
  tabArea = function (t) {
    const b = t.split(':')[0];
    if (b === 'dcs' || t === 'dcedit') return 'so';
    if (b === 'grns' || t === 'grnedit') return 'po';
    if (b === 'followups') return 'quote';
    if (b === 'cust360') return null;
    return _ta(t);
  };
});
const V4 = { dc: null, dcDirty: false, dcRows: [], gr: null, grDirty: false, grRows: [], wait: [], fu: null, c3: null, sel: {}, selOn: {} };
const _tabNote_v4 = tabNote;
tabNote = function (k) {
  if (k === 'dcedit') return V4.dc ? (V4.dc.doc_no || 'new challan') : '';
  if (k === 'grnedit') return V4.gr ? (V4.gr.doc_no || 'new GRN') : '';
  return _tabNote_v4(k);
};
const _docLabel_v4 = docLabel;
docLabel = function (k) { return k === 'dcedit' ? 'Delivery Challan' : k === 'grnedit' ? 'Goods Received Note' : _docLabel_v4(k); };
const _openAny_v4 = openAny;
openAny = async function (kind, id) {
  if (kind === 'delivery_challan' || kind === 'dc') { if (!(await leaveAnyEditorOk())) return; return openDc(id); }
  if (kind === 'goods_receipt' || kind === 'grn') { if (!(await leaveAnyEditorOk())) return; return openGrn(id); }
  return _openAny_v4(kind, id);
};
const v4show = view => { S.view = view; $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + view)); renderNav(); window.scrollTo(0, 0); if (typeof applyPerms === 'function') applyPerms(); };
const v4chip = st => `<span class="chip v4st v4-${String(st || 'Draft').replace(/[^A-Za-z]/g, '')}">${esc(st || 'Draft')}</span>`;
const v4get = (o, p) => p.split('.').reduce((a, k) => (a == null ? a : a[k]), o);
function v4set(o, p, v) { const ks = p.split('.'); let x = o; ks.slice(0, -1).forEach(k => { x[k] = x[k] || {}; x = x[k]; }); x[ks[ks.length - 1]] = v; }
const qn = v => { const n = Number(String(v ?? '').replace(/,/g, '')); return Number.isFinite(n) ? n : 0; };
const fq = v => { const n = qn(v); return Number.isInteger(n) ? String(n) : String(+n.toFixed(3)); };

/* leaving an unsaved challan / GRN asks first, like every other editor */
const _leaveAny_v4 = leaveAnyEditorOk;
leaveAnyEditorOk = async function (...a) {
  if (S.view === 'dcedit' && V4.dcDirty && !(await confirmDlg('Unsaved challan', 'Leave without saving the changes to this delivery challan?', 'Leave without saving', 'danger'))) return false;
  if (S.view === 'grnedit' && V4.grDirty && !(await confirmDlg('Unsaved GRN', 'Leave without saving this goods received note?', 'Leave without saving', 'danger'))) return false;
  if (S.view === 'dcedit') V4.dcDirty = false;
  if (S.view === 'grnedit') V4.grDirty = false;
  return _leaveAny_v4(...a);
};
const _show_v4 = show;
show = async function (view) {
  if (['dcedit', 'grnedit'].includes(S.view) && view !== S.view && !(await leaveAnyEditorOk())) return false;
  return _show_v4(view);
};

/* ================================================================== page switcher (top left), redesigned */
renderHead = function (w) {
  const at = $('#appTest');
  if (at && !at.innerHTML && S.init && S.init.edition === 'test') at.innerHTML = `<span class="testbanner" tabindex="0" title="Test build: its own data folder, not your colleagues' shared folder.">TEST BUILD</span>`;
  const tile = k => `<span class="cp-tile" aria-hidden="true">${vi(k)}</span>`;
  if (!w.m) {
    const hlp = w.tab === 'help';
    $('#subnav').innerHTML = `<div class="catpick v4cp"><div class="catbtn cp-static">${tile(hlp && VI.help ? 'help' : 'home')}<span class="cp-txt"><span class="k">Apex</span><span class="cp-name">${hlp ? 'Help' : 'Home'}</span></span></div></div>`;
    return;
  }
  const c = w.m.cats[w.ci];
  const isFav = w.tab && favs().includes(w.tab);
  const cats = w.m.cats.map((x, i) => ({ x, i, pages: okPages(x) })).filter(z => z.pages.length);
  $('#subnav').innerHTML = `<div class="catpick v4cp"><button class="catbtn" id="catBtn" aria-haspopup="true" aria-expanded="false" title="Switch to another part of ${esc(w.m.name)}">${tile(w.m.icon)}<span class="cp-txt"><span class="k">${esc(w.m.name)}</span><span class="cp-name">${esc(w.doc ? v5label(pageParent(w.doc)) : c.c)}</span></span><span class="cp-chev" aria-hidden="true">${ui('chev', 'chev')}</span></button>
      <div class="catmenu v4menu" id="catMenu" role="menu" aria-label="${esc(w.m.name)}">
        <div class="cm-head">${tile(w.m.icon)}<div><div class="cm-mod">${esc(w.m.name)}</div><div class="cm-sub">${cats.length} area${cats.length === 1 ? '' : 's'}</div></div></div>
        ${cats.map(({ x, i, pages }) => `<div class="cm-row${i === w.ci ? ' on' : ''}">
          <button role="menuitem" class="cm-cat" data-go="${esc(pages[0][1])}"><span class="cm-dot" aria-hidden="true"></span><span><b>${esc(x.c)}</b><span class="d">${esc(x.d)}</span></span>${i === w.ci ? '<span class="cm-here">You are here</span>' : ''}</button>
          ${pages.length > 1 ? `<div class="cm-pages">${pages.map(([l, t]) => `<button role="menuitem" class="cm-page${t === w.tab ? ' on' : ''}" data-go="${esc(t)}">${esc(l)}</button>`).join('')}</div>` : ''}
        </div>`).join('')}
      </div></div>
    <div class="pills" role="tablist">${okPages(c).map(([l, t]) => {
      const off = t === 'orderview' && !tabNote('orderview');
      return `<button class="pill${t === w.tab ? ' on' : ''}" data-go="${esc(t)}"${off ? ' disabled title="Open an order from the list in Sales Orders first"' : ''}>${esc(l)}${t === 'orderview' && tabNote(t) ? ` <span class="tabno">${esc(tabNote(t))}</span>` : ''}</button>`;
    }).join('')}</div>
    ${w.tab ? `<button class="favbtn${isFav ? ' on' : ''}" data-fav="${esc(w.tab)}" title="${isFav ? 'Remove from' : 'Add to'} Favourites">${ui('star')}</button>` : ''}`;
};
$('#subnav').addEventListener('click', () => {           // keep aria-expanded in step with the menu
  requestAnimationFrame(() => { const m = $('#catMenu'), b = $('#catBtn'); if (m && b) b.setAttribute('aria-expanded', m.classList.contains('show') ? 'true' : 'false'); });
});
$('#subnav').addEventListener('keydown', e => {           // arrow keys move through the menu
  const m = $('#catMenu'); if (!m || !m.classList.contains('show')) return;
  const items = $$('[role=menuitem]', m); const i = items.indexOf(document.activeElement);
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); const n = items[(i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length]; if (n) n.focus(); }
});

/* ================================================================== DELIVERY CHALLANS */
VIEW_HOOKS.dcs = loadDcs;
async function loadDcs() {
  try { V4.dcRows = await call('list_dcs'); } catch (e) { uiErr(e, 'v4.loadDcs'); V4.dcRows = V4.dcRows || []; }
  renderDcs();
}
function renderDcs() {
  const q = ($('#dcSearch').value || '').toLowerCase(), st = $('#dcStatus').value;
  const rows = V4.dcRows.filter(r => (!st || r.status === st) && (!q || [r.doc_no, r.customer, r.so_no, r.vehicle_no].join(' ').toLowerCase().includes(q)));
  const cnt = s => V4.dcRows.filter(r => r.status === s).length;
  $('#dcKpis').innerHTML = [['Draft', cnt('Draft')], ['On the way (issued)', cnt('Issued')], ['Delivered', cnt('Delivered')]]
    .map(([l, v]) => `<div class="kpi"><div class="v">${v}</div><div class="l">${esc(l)}</div></div>`).join('');
  $('#dcTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}" class="rowlink"><td class="qno" tabindex="0">${esc(r.doc_no)}</td><td>${dfmt(r.date)}</td><td>${esc(r.customer)}</td><td>${esc(r.so_no || '—')}</td><td>${esc(r.purpose)}</td><td>${esc(r.vehicle_no || '')}</td>
    <td class="num">${esc(r.total_qty)}</td><td class="num">${money(r.total_value)}</td><td>${v4chip(r.status)}</td><td class="nowrap"><button class="btn sm ghost" data-dcpdf="${esc(r.id)}" title="PDF">PDF</button></td></tr>`).join('');
  $('#dcEmpty').classList.toggle('hidden', !!rows.length);
  v4SelPaint('#dcTable');
}
['#dcSearch', '#dcStatus'].forEach(id => $(id).addEventListener(id === '#dcSearch' ? 'input' : 'change', renderDcs));
$('#dcTable').addEventListener('click', async e => {
  const p = e.target.closest('[data-dcpdf]'); if (p) { e.stopPropagation(); return v4pdf('export_dc_pdf', p.dataset.dcpdf); }
  if (e.target.closest('input,button,a')) return;
  const tr = e.target.closest('tr[data-id]'); if (tr) openDc(tr.dataset.id);
});
$('#dcTable').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('.qno')) openDc(e.target.closest('tr').dataset.id); });
$('#dcFromSo').onclick = async () => {
  let rows = [];
  try { rows = ((await call('list_orders')).rows || []).filter(o => !['Cancelled', 'Closed', 'Completed'].includes(o.status)); } catch (e) { uiErr(e, 'v4.onclick'); return; }
  const pick = await cardPicker({ title: 'Delivery challan for which sales order?', ok: 'Create challan', rows,
    show: o => ({ no: o.doc_no, party: o.customer, sub: [o.subject, o.cust_po_no ? 'Customer PO ' + o.cust_po_no : ''].filter(Boolean).join(' · '), amt: o.taxable, date: o.date }) });
  if (pick) newDc(pick);
};
async function newDc(soId) {
  if (!(await leaveAnyEditorOk())) return;
  const d = await call('new_dc', soId || '');
  if (!(d.items || []).some(i => i.type !== 'section')) toast('All items on this order have been delivered. You can still add a note and save.', false, 6000);
  loadDc(d, true);
}
async function openDc(id) { const d = await call('get_dc', id); loadDc(d, false); }
async function loadDc(d, dirty) {
  V4.dc = d; V4.dcDirty = !!dirty; V4.dcLines = null;
  if (d.so_id) { try { V4.dcLines = await call('dc_lines', d.so_id, d.id || ''); } catch (e) { uiErr(e, 'v4.loadDc'); V4.dcLines = null; } }
  v4show('dcedit'); paintDc();
}
function dcEditable() { return (V4.dc.status || 'Draft') === 'Draft' && can('so', 'E'); }
function paintDc() {
  const d = V4.dc, ed = dcEditable(), sent = (d.status || 'Draft') !== 'Draft';
  $('#dcTitle').textContent = d.doc_no || 'New challan';
  $('#dcChip').innerHTML = v4chip(d.status);
  $('#dcDirty').classList.toggle('hidden', !V4.dcDirty);
  $$('[data-dc]').forEach(el => {
    const v = v4get(d, el.dataset.dc); el.value = v == null ? '' : v;
    const transport = ['vehicle_no', 'transporter', 'lr_no', 'eway_bill', 'contact_person', 'contact_phone', 'notes'].includes(el.dataset.dc);
    el.disabled = el.dataset.dc === 'so_no' ? false : !(ed || (sent && d.status !== 'Cancelled' && transport && can('so', 'E')));
  });
  $('#dcIssue').classList.toggle('hidden', sent);
  $('#dcDeliv').classList.toggle('hidden', d.status !== 'Issued');
  $('#dcSave').classList.toggle('hidden', d.status === 'Cancelled');
  $$('#dcAllLeft, #dcZero').forEach(b => b.classList.toggle('hidden', !ed));
  const left = {}; ((V4.dcLines || {}).rows || []).forEach(r => { if (r.so_line) left[r.so_line] = r; });
  let n = 0;
  $('#dcLines tbody').innerHTML = (d.items || []).map((it, i) => {
    if (it.type === 'section') return `<tr class="ovsec"><td colspan="9">${esc(it.desc)}</td></tr>`;
    n++; const L = left[it.so_line] || {};
    return `<tr><td>${n}</td><td>${ed && !it.so_line ? `<input type="text" data-dl="${i}" data-k="desc" value="${esc(it.desc)}">` : esc(it.desc)}</td><td class="small">${esc([it.make, it.model].filter(Boolean).join(' / '))}</td><td>${esc(it.unit)}</td>
      <td class="num">${esc(L.ordered ?? it.ordered ?? '')}</td><td class="num">${esc(L.delivered ?? '')}</td><td class="num${qn(L.left) ? ' warnc' : ''}">${esc(L.left ?? '')}</td>
      <td class="num">${ed ? `<input type="text" inputmode="decimal" class="numin" data-dl="${i}" data-k="qty" value="${esc(it.qty)}" aria-label="Quantity on this challan">` : `<b>${esc(it.qty)}</b>`}</td>
      <td>${ed ? `<input type="text" data-dl="${i}" data-k="remarks" value="${esc(it.remarks || '')}" placeholder="e.g. serial nos.">` : esc(it.remarks || '')}</td></tr>`;
  }).join('') || '<tr><td colspan="9" class="empty">No lines. Create the challan from a sales order to bring its lines.</td></tr>';
  const tq = (d.items || []).filter(i => i.type !== 'section').reduce((a, i) => a + qn(i.qty), 0);
  const tv = (d.items || []).filter(i => i.type !== 'section').reduce((a, i) => a + qn(i.qty) * qn(i.rate), 0);
  $('#dcTot').textContent = `${fq(tq)} items · value for transport ₹ ${money(tv)} (excl. GST)`;
  const h = (d.status_history || []).slice(-4).reverse();
  $('#dcHist').innerHTML = d.id ? `Created by ${esc(d.created_by || '—')} ${esc(dtfmt(d.created_at || ''))} · last saved by ${esc(d.updated_by || '—')} ${esc(dtfmt(d.updated_at || ''))}` +
    (d.received_by ? ` · received by <b>${esc(d.received_by)}</b> on ${dfmt(d.received_on)}` : '') + (h.length ? '<br>' + h.map(x => `${esc(x.status)} by ${esc(x.by)} ${esc(dtfmt(x.at))}`).join(' · ') : '') : '';
  $('#dcIssues').innerHTML = '';
  renderNav();
}
$('#view-dcedit').addEventListener('input', e => {
  const f = e.target.closest('[data-dc]'), l = e.target.closest('[data-dl]');
  if (f) v4set(V4.dc, f.dataset.dc, f.value);
  else if (l) { V4.dc.items[+l.dataset.dl][l.dataset.k] = l.value; if (l.dataset.k === 'qty') { const tq = V4.dc.items.filter(i => i.type !== 'section').reduce((a, i) => a + qn(i.qty), 0); $('#dcTot').textContent = `${fq(tq)} items (value worked out when saved)`; } }
  else return;
  if (!V4.dcDirty) { V4.dcDirty = true; $('#dcDirty').classList.remove('hidden'); renderNav(); }
});
$('#view-dcedit').addEventListener('change', e => { const f = e.target.closest('select[data-dc]'); if (f) { v4set(V4.dc, f.dataset.dc, f.value); V4.dcDirty = true; $('#dcDirty').classList.remove('hidden'); } });
$('#dcBack').onclick = () => goTab('dcs');
$('#dcAllLeft').onclick = () => { const left = {}; ((V4.dcLines || {}).rows || []).forEach(r => left[r.so_line] = r.left); V4.dc.items.forEach(it => { if (it.type !== 'section' && it.so_line in left) it.qty = left[it.so_line]; }); V4.dcDirty = true; paintDc(); };
$('#dcZero').onclick = () => { V4.dc.items.forEach(it => { if (it.type !== 'section') it.qty = '0'; }); V4.dcDirty = true; paintDc(); };
async function saveDc(quiet) {
  try {
    const d = V4.dc, keep = whileSaving(d), r = await api('save_dc', d, d.version ?? null);
    if (!r.ok) { if (r.conflict) toast('Another user changed this challan after you opened it. Open it again to see their changes.', true, 7000); else toast(r.error, true, 7000); return false; }
    if (V4.dc !== d) return true;
    V4.dcDirty = keep(r.data); V4.dc = r.data;
    if (V4.dc.so_id) { try { V4.dcLines = await call('dc_lines', V4.dc.so_id, V4.dc.id); } catch (e) { uiErr(e, 'v4.js:219'); } }
    paintDc(); if (!quiet) toast(`Challan ${V4.dc.doc_no} saved`);
    return true;
  } catch (e) { uiErr(e, 'v4.saveDc'); return false; }
}
$('#dcSave').onclick = () => saveDc();
$('#dcIssue').onclick = async () => {
  if (!(await saveDc(true))) return;
  if (!(await confirmDlg('Issue this challan?', `Challan <b>${esc(V4.dc.doc_no)}</b> will count as delivered on the order, and its lines can no longer be changed (you can still add the vehicle and transport details).`, 'Issue challan'))) return;
  const r = await api('set_dc_status', V4.dc.id, 'Issued', null);
  if (!r.ok) { $('#dcIssues').innerHTML = `<div class="alert err">${esc(r.error)}</div>`; return; }
  V4.dc = r.data; paintDc(); toast(`Challan ${V4.dc.doc_no} issued`);
  v4pdf('export_dc_pdf', V4.dc.id);
};
$('#dcDeliv').onclick = async () => {
  const res = await dialog('Material received at site', `<div class="grid g2"><label class="f">Received by<input type="text" id="v4rb" placeholder="Name of the person who signed"></label><label class="f">Date<input type="date" id="v4ro" value="${todayISO()}"></label></div><p class="small muted">From the signed copy of the challan.</p>`,
    [{ label: 'Cancel', value: false }, { label: 'Mark delivered', cls: 'primary', value: () => ({ received_by: $('#v4rb').value, received_on: $('#v4ro').value || todayISO() }) }]);
  if (!res) return;
  const r = await api('set_dc_status', V4.dc.id, 'Delivered', res);
  if (!r.ok) return toast(r.error, true, 6000);
  V4.dc = r.data; paintDc(); toast('Marked delivered');
};
$('#dcPdf').onclick = async () => { if (V4.dcDirty && !(await saveDc(true))) return; if (!V4.dc.id) return toast('Save the challan first.', true); v4pdf('export_dc_pdf', V4.dc.id); };
$('#dcMail').onclick = async () => { if (V4.dcDirty && !(await saveDc(true))) return; if (!V4.dc.id) return toast('Save the challan first.', true); v4mail('dc', V4.dc.id); };
$('#dcMore').onclick = () => popMenu($('#dcMore'), [
  { label: 'Print options…', icon: 'doc', disabled: !can('so', 'E'), act: () => printOptions('dc') },
  { label: 'PDF without values', icon: 'doc', disabled: !V4.dc.id, act: () => v4pdf('export_dc_pdf', V4.dc.id, true, false) },
  { label: 'Request material inspection', icon: 'doc', disabled: !['Issued', 'Delivered'].includes(V4.dc.status) || !can('so', 'E'), act: () => newMir(V4.dc.id) },
  { label: 'Open sales order', icon: 'doc', disabled: !V4.dc.so_id, act: () => openOrderView(V4.dc.so_id) },
  '-',
  { label: 'Cancel challan', icon: 'x', danger: true, disabled: !V4.dc.id || ['Cancelled', 'Draft'].includes(V4.dc.status || 'Draft') || !can('so', 'I'), act: async () => {
    const why = await promptDlg('Cancel challan', 'Reason (printed on the cancelled copy)'); if (why === null || why === false) return;
    const r = await api('set_dc_status', V4.dc.id, 'Cancelled', { reason: String(why || '') }); if (!r.ok) return toast(r.error, true); V4.dc = r.data; paintDc(); toast('Challan cancelled');
  } },
  { label: 'Delete draft', icon: 'trash', danger: true, disabled: !V4.dc.id || (V4.dc.status || 'Draft') !== 'Draft' || !can('so', 'E'), act: async () => {
    if (!(await confirmDlg('Delete draft challan', `Delete draft ${esc(V4.dc.doc_no)}?`, 'Delete', 'danger'))) return;
    const r = await api('delete_dc', V4.dc.id); if (!r.ok) return toast(r.error, true); V4.dc = null; V4.dcDirty = false; goTab('dcs');
  } },
], { alignRight: true });

/* ================================================================== GOODS RECEIVED */
VIEW_HOOKS.grns = loadGrns;
async function loadGrns() {
  [V4.grRows, V4.wait] = await Promise.all([call('list_grns').catch(() => []), call('pos_to_receive').catch(() => [])]);
  renderGrns();
}
function renderGrns() {
  const q = ($('#grSearch').value || '').toLowerCase(), st = $('#grStatus').value;
  const rows = V4.grRows.filter(r => (!st || r.status === st) && (!q || [r.doc_no, r.po_no, r.vendor, r.vendor_dc_no, r.so_no].join(' ').toLowerCase().includes(q)));
  $('#grKpis').innerHTML = [['POs pending delivery', V4.wait.length], ['Received this month', V4.grRows.filter(r => r.status === 'Recorded' && (r.date || '').slice(0, 7) === todayISO().slice(0, 7)).length], ['Drafts', V4.grRows.filter(r => r.status === 'Draft').length]]
    .map(([l, v]) => `<div class="kpi"><div class="v">${v}</div><div class="l">${esc(l)}</div></div>`).join('');
  $('#grWait').innerHTML = V4.wait.length ? `<table class="tbl"><thead><tr><th>Vendor PO</th><th>Date</th><th>Vendor</th><th>Sales order</th><th>Status</th><th class="num">Qty pending</th><th></th></tr></thead><tbody>${V4.wait.map(p => `<tr><td>${esc(p.doc_no)}</td><td>${dfmt(p.date)}</td><td>${esc(p.vendor)}</td><td>${esc(p.so_no || '—')}</td><td>${esc(p.status)}</td><td class="num">${esc(p.left)}</td>
    <td><button class="btn sm primary" data-recv="${esc(p.id)}" data-need="po:E">${p.work ? 'Record measurement' : 'Receive material'}</button></td></tr>`).join('')}</tbody></table>` : '<div class="muted small">Nothing pending: every issued PO has been received in full.</div>';
  $('#grTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}" class="rowlink"><td class="qno" tabindex="0">${esc(r.doc_no)}</td><td>${dfmt(r.date)}</td><td>${esc(r.vendor)}</td><td>${esc(r.po_no)}</td><td>${esc(r.so_no || '—')}</td><td>${esc(r.vendor_dc_no || '')}</td><td class="num">${esc(r.total_qty)}</td><td>${v4chip(r.status)}</td><td><button class="btn sm ghost" data-grpdf="${esc(r.id)}">PDF</button></td></tr>`).join('');
  $('#grEmpty').classList.toggle('hidden', !!rows.length);
  if (typeof applyPerms === 'function') applyPerms();
}
['#grSearch', '#grStatus'].forEach(id => $(id).addEventListener(id === '#grSearch' ? 'input' : 'change', renderGrns));
$('#view-grns').addEventListener('click', async e => {
  const r = e.target.closest('[data-recv]'); if (r) return newGrn(r.dataset.recv);
  const p = e.target.closest('[data-grpdf]'); if (p) { e.stopPropagation(); return v4pdf('export_grn_pdf', p.dataset.grpdf); }
  if (e.target.closest('input,button,a')) return;
  const tr = e.target.closest('#grTable tr[data-id]'); if (tr) openGrn(tr.dataset.id);
});
async function newGrn(poId) { if (!(await leaveAnyEditorOk())) return; const g = await call('new_grn', poId); V4.gr = g; V4.grDirty = true; v4show('grnedit'); paintGrn(); }
async function openGrn(id) { V4.gr = await call('get_grn', id); V4.grDirty = false; v4show('grnedit'); paintGrn(); }
function paintGrn() {
  const g = V4.gr, ed = (g.status || 'Draft') === 'Draft' && can('po', 'E');
  $('#grTitle').textContent = g.doc_no || 'New GRN';
  $('#grChip').innerHTML = v4chip(g.status);
  $('#grDirty').classList.toggle('hidden', !V4.grDirty);
  $$('[data-gr]').forEach(el => { const v = v4get(g, el.dataset.gr); el.value = v == null ? '' : v; el.disabled = !ed && !el.readOnly; });
  $('#grSave').classList.toggle('hidden', !ed); $('#grRecord').classList.toggle('hidden', !ed);
  $('#grCancel').classList.toggle('hidden', !(g.status === 'Recorded' || (g.id && (g.status || 'Draft') === 'Draft'))); $('#grCancel').textContent = g.status === 'Recorded' ? 'Cancel GRN' : 'Delete draft';
  $('#grLines tbody').innerHTML = (g.items || []).map((it, i) => `<tr><td>${i + 1}</td><td>${esc(it.desc)}<div class="small muted">${esc([it.make, it.model].filter(Boolean).join(' / '))}</div></td><td>${esc(it.unit)}</td>
    <td class="num">${esc(it.ordered)}</td><td class="num">${esc(it.received ?? '')}</td><td class="num">${esc(it.left ?? '')}</td>
    <td class="num">${ed ? `<input type="text" inputmode="decimal" class="numin" data-gl="${i}" data-k="qty" value="${esc(it.qty)}" aria-label="Accepted now">` : `<b>${esc(it.qty)}</b>`}</td>
    <td class="num">${ed ? `<input type="text" inputmode="decimal" class="numin" data-gl="${i}" data-k="rejected" value="${esc(it.rejected || '0')}" aria-label="Rejected">` : esc(it.rejected || '0')}</td>
    <td>${ed ? `<input type="text" data-gl="${i}" data-k="remarks" value="${esc(it.remarks || '')}" placeholder="Damage, shortage, serial nos.">` : esc(it.remarks || '')}</td></tr>`).join('');
  $('#grTot').textContent = `${fq((g.items || []).reduce((a, i) => a + qn(i.qty), 0))} accepted`;
  renderNav(); if (typeof applyPerms === 'function') applyPerms();
}
$('#view-grnedit').addEventListener('input', e => {
  const f = e.target.closest('[data-gr]'), l = e.target.closest('[data-gl]');
  if (f) v4set(V4.gr, f.dataset.gr, f.value); else if (l) V4.gr.items[+l.dataset.gl][l.dataset.k] = l.value; else return;
  if (!V4.grDirty) { V4.grDirty = true; $('#grDirty').classList.remove('hidden'); renderNav(); }
});
$('#grBack').onclick = () => goTab('grns');
async function saveGrn(quiet) {
  const g = V4.gr, keep = whileSaving(g), r = await api('save_grn', g, g.version ?? null);
  if (!r.ok) { toast(r.error, true, 7000); return false; }
  if (V4.gr !== g) return true;
  V4.grDirty = keep(r.data);
  V4.gr = Object.assign(r.data, { items: r.data.items.map((it, i) => Object.assign({}, (g.items || [])[i] || {}, it)) });
  paintGrn(); if (!quiet) toast(`${V4.gr.work ? 'Work measurement' : 'GRN'} ${V4.gr.doc_no} saved`); return true;
}
$('#grSave').onclick = () => saveGrn();
$('#grRecord').onclick = async () => {
  if (!(await saveGrn(true))) return;
  const r = await api('record_grn', V4.gr.id);
  if (!r.ok) return toast(r.error, true, 8000);
  V4.gr = r.data; paintGrn();
  toast(`${V4.gr.work ? 'Work measurement' : 'GRN'} ${V4.gr.doc_no} recorded${r.data.po_status ? ` · PO ${V4.gr.po_no} is now ${r.data.po_status}` : ''}`, false, 6000);
};
$('#grCancel').onclick = async () => {
  const why = await promptDlg(V4.gr.work ? 'Cancel measurement' : 'Cancel GRN', 'Reason'); if (why === null || why === false) return;
  const r = await api('cancel_grn', V4.gr.id, String(why || '')); if (!r.ok) return toast(r.error, true);
  if (r.data.deleted) return goTab('grns');
  V4.gr = r.data; paintGrn(); toast((V4.gr.work ? 'Measurement' : 'GRN') + ' cancelled' + (r.data.po_status ? ` · PO is now ${r.data.po_status}` : ''));
};
$('#grPdf').onclick = async () => { if (V4.grDirty && !(await saveGrn(true))) return; if (!V4.gr.id) return; v4pdf('export_grn_pdf', V4.gr.id); };

/* ================================================================== ORDER WORKSPACE: progress strip + Deliver stage */
onHook('orderview:rendered', () => {
  const { order: o, lines } = DD.ov;
  // delivered column in the line status
  const tbl = $('#ovLines'), hr = tbl && tbl.tHead && tbl.tHead.rows[0];
  if (hr && !hr.querySelector('.v4del')) { const th = document.createElement('th'); th.className = 'num v4del'; th.textContent = 'Delivered'; hr.insertBefore(th, hr.cells[6] || null); }
  const items = (lines.rows || []).filter(x => x.type !== 'section');
  let k = 0;
  $$('#ovLines tbody tr').forEach(tr => {
    if (tr.classList.contains('ovsec')) { const td = tr.cells[0]; if (td) td.colSpan = 10; return; }
    const it = items[k++]; if (!it || tr.querySelector('.v4del')) return;
    const td = document.createElement('td'); td.className = 'num v4del' + (qn(it.to_deliver) && qn(it.delivered) ? ' warnc' : '');
    td.innerHTML = `${esc(it.delivered || '0')}${qn(it.received) ? `<div class="muted small" title="Received from vendors (GRNs)">${esc(it.received)} received</div>` : ''}`;
    tr.insertBefore(td, tr.cells[6] || null);
  });
  const del = items.reduce((s, x) => s + Math.min(qn(x.delivered), qn(x.ordered)), 0), ord = items.reduce((s, x) => s + qn(x.ordered), 0);
  $('#stDelBar').style.width = (ord ? Math.round(del / ord * 100) : 0) + '%';
  $('#stDelStat').textContent = ord ? `${fq(del)} of ${fq(ord)} delivered` : '';
  paintProgress(o.id);
});
async function paintProgress(oid) {
  let p; try { p = await call('order_progress', oid); } catch (e) { uiErr(e, 'v4.paintProgress'); return; }
  if (!DD.ov || DD.ov.order.id !== oid) return;
  let box = $('#ovProgress');
  if (!box) { box = document.createElement('div'); box.id = 'ovProgress'; box.className = 'card v4prog'; $('#ovHead').after(box); }
  box.innerHTML = `<div class="v4prog-h"><b>Order progress</b><span class="small muted">Values excluding GST · collected includes GST</span></div><ol class="v4steps">${p.stages.map((s, i) => {
    const pct = Math.max(0, Math.min(100, qn(s.pct)));
    return `<li class="${pct >= 99.5 ? 'done' : pct > 0 ? 'part' : ''}" style="--p:${pct}%"><span class="v4s-dot">${pct >= 99.5 ? icon('check') : i + 1}</span><span class="v4s-l">${esc(s.label)}</span><span class="v4s-v">₹ ${money(s.value)}</span><span class="v4s-p">${i ? Math.round(pct) + '%' : ''}</span><span class="v4s-bar"><i></i></span></li>`;
  }).join('')}</ol>`;
}
$('#ovDc').onclick = () => newDc(DD.ov.order.id);

/* ================================================================== QUOTATION EDITOR: follow-up, templates, bulk edit, price history, email */
$('#edFollow').onclick = async () => {
  if (!S.q || !S.q.id) return toast('Save the quotation first.', true);
  const pr = dialog('Follow-up', `<div class="grid g2"><label class="f">Follow up on<input type="date" id="v4fu" value="${esc((S.q.follow_up || addDays(todayISO(), 3)).slice(0, 10))}"></label><div class="f"><span class="small muted">Quick</span><div class="row">${[1, 3, 7, 14].map(n => `<button type="button" class="btn sm" data-fud="${n}">+${n} day${n > 1 ? 's' : ''}</button>`).join('')}</div></div>
    <label class="f span2">Note<input type="text" id="v4fn" value="${esc(S.q.follow_note || '')}" placeholder="e.g. Call Mr. Rao after their board meeting"></label></div>`,
    [{ label: 'Clear follow-up', value: () => ({ on: '', note: '' }) }, { label: 'Cancel', value: false }, { label: 'Save', cls: 'primary', value: () => ({ on: $('#v4fu').value, note: $('#v4fn').value }) }], {});
  $$('[data-fud]').forEach(b => b.onclick = () => { $('#v4fu').value = addDays(todayISO(), +b.dataset.fud); });
  const res = await pr;
  if (!res) return;
  const on = res.on, note = res.note;
  const r = await api('set_follow_up', S.q.id, on, note); if (!r.ok) return toast(r.error, true);
  S.q.follow_up = on; S.q.follow_note = note; toast(on ? `Follow-up set for ${dfmt(on)}` : 'Follow-up cleared');
};

const EMAIL_KIND = { quote: 'quote', so: 'so', po: 'po', pi: 'proforma', inv: 'invoice', cn: 'credit_note' };
$('#edMail').onclick = async () => {
  if (!S.q || !S.q.id) return toast('Save the document first.', true);
  if (S.dirty && !(await saveDoc())) return;
  v4mail(EMAIL_KIND[S.kind], S.q.id);
};
async function v4mail(kind, id) {
  const r = await api('email_doc', kind, id);
  if (!r.ok) return toast(r.error, true, 7000);
  toast(r.data.to ? `A new email to ${r.data.to} is open in your mail program, with the PDF attached.` : 'A new email is open in your mail program with the PDF attached. Add the address and send.', false, 7000);
}
async function v4pdf(fn, id, open = true, extra) {
  const r = extra === undefined ? await api(fn, id, open) : await api(fn, id, open, extra);
  if (!r.ok) return toast(r.error, true, 7000);
  v4copyNote(r.data);
  return r.data;
}
function v4copyNote(d) {
  if (!d) return;
  if (d.copied_to) toast(`PDF saved, and a copy is in ${d.copied_to}`, false, 6000);
  else if (d.copy_error) toast(d.copy_error, true, 8000);
}
// every PDF button: say where the copy went (the copy itself is made by Apex after the PDF)
const _api_v4 = api;
api = async function (name, ...args) {
  const r = await _api_v4(name, ...args);
  if (r && r.ok && /^export_(pdf|order_pdf|vendor_po_pdf|bill_pdf)$/.test(name) && r.data) v4copyNote(r.data);
  return r;
};

/* lines: bulk edit, templates */
$('#btnLines').onclick = () => popMenu($('#btnLines'), [
  { label: 'Edit many lines at once…', icon: 'edit', act: bulkEdit },
  '-',
  { label: 'Insert lines from a template…', icon: 'plus', disabled: S.kind !== 'quote' && S.kind !== 'so', act: insertTemplate },
  { label: 'Save these lines as a template…', icon: 'bookmark', disabled: !(S.q.items || []).some(i => i.type !== 'section'), act: saveTemplate },
  { label: 'Manage templates…', icon: 'rows2', act: manageTemplates },
  '-',
  { label: 'Price history of a line…', icon: 'search', act: pickPriceLine },
]);
async function bulkEdit() {
  const items = S.q.items || [], secs = items.map((it, i) => it.type === 'section' ? [i, it.desc] : null).filter(Boolean);
  const html = `<div class="grid g2 v4bulk">
    <label class="f span2">Which lines<select id="bkWhich"><option value="all">All items (${items.filter(i => i.type !== 'section').length})</option>${secs.map(([i, d]) => `<option value="s${i}">Section: ${esc(String(d).slice(0, 60))}</option>`).join('')}<option value="range">Rows from … to …</option></select></label>
    <label class="f hidden" id="bkFromL">From row #<input type="number" id="bkFrom" min="1" value="1"></label><label class="f hidden" id="bkToL">To row #<input type="number" id="bkTo" min="1" value="${items.length}"></label>
    <label class="f">Change rates by %<input type="text" id="bkRate" placeholder="e.g. 5 or -3"></label>
    ${instShown() ? '<label class="f">Change installation rates by %<input type="text" id="bkInst" placeholder="e.g. 5"></label>' : '<span></span>'}
    <label class="f">Set discount %<input type="text" id="bkDisc" placeholder="leave blank to keep"></label>
    <label class="f">Set GST %<input type="text" id="bkGst" placeholder="leave blank to keep"></label>
    <label class="f">Set make<input type="text" id="bkMake" placeholder="leave blank to keep"></label>
    <label class="f">Set unit<input type="text" id="bkUnit" placeholder="leave blank to keep"></label>
    <label class="f span2"><span><input type="checkbox" id="bkRound" checked> Round changed rates to whole rupees</span></label></div>`;
  const grab = () => Object.assign(Object.fromEntries(['bkWhich', 'bkFrom', 'bkTo', 'bkRate', 'bkInst', 'bkDisc', 'bkGst', 'bkMake', 'bkUnit'].map(id => [id, ($('#' + id) || {}).value || ''])), { round: $('#bkRound').checked });
  const pr = dialog('Edit many lines', html, [{ label: 'Cancel', value: false }, { label: 'Apply', cls: 'primary', value: grab }], { wide: true });
  $('#bkWhich').onchange = () => { const r = $('#bkWhich').value === 'range'; $('#bkFromL').classList.toggle('hidden', !r); $('#bkToL').classList.toggle('hidden', !r); };
  const b = await pr;
  if (!b) return;
  let idx = [];
  if (b.bkWhich === 'all') idx = items.map((_, i) => i);
  else if (b.bkWhich === 'range') { const f = Math.max(1, qn(b.bkFrom)), t = Math.min(items.length, qn(b.bkTo) || items.length); for (let i = f - 1; i < t; i++) idx.push(i); }
  else { const s = +b.bkWhich.slice(1), lvl = items[s].level || 1; for (let i = s + 1; i < items.length; i++) { if (items[i].type === 'section' && (items[i].level || 1) <= lvl) break; idx.push(i); } }
  idx = idx.filter(i => items[i] && items[i].type !== 'section');
  if (!idx.length) return toast('No item lines in that range.', true);
  const pct = (v, p) => { const x = qn(v) * (1 + qn(p) / 100); return String(b.round ? Math.round(x) : Math.round(x * 100) / 100); };
  let n = 0;
  idx.forEach(i => {
    const it = items[i]; let ch = false;
    if (String(b.bkRate).trim() && qn(b.bkRate)) { it.rate = pct(it.rate, b.bkRate); ch = true; }
    if (String(b.bkInst).trim() && qn(b.bkInst) && qn(it.inst_rate)) { it.inst_rate = pct(it.inst_rate, b.bkInst); ch = true; }
    if (String(b.bkDisc).trim()) { it.disc_pct = String(qn(b.bkDisc)); ch = true; }
    if (String(b.bkGst).trim()) { it.gst_pct = String(qn(b.bkGst)); ch = true; }
    if (b.bkMake.trim()) { it.make = b.bkMake.trim(); ch = true; }
    if (b.bkUnit.trim()) { it.unit = b.bkUnit.trim(); ch = true; }
    if (ch) n++;
  });
  if (!n) return toast('Nothing to change: fill at least one box.', true);
  renderItems(); setDirty(true); await recalc();
  undoToastSafe(`${n} line${n > 1 ? 's' : ''} changed`);
}
function undoToastSafe(msg) { toast(msg); }
async function insertTemplate() {
  let list = []; try { list = await call('list_templates'); } catch (e) { uiErr(e, 'v4.insertTemplate'); return; }
  if (!list.length) return toast('No templates yet. Build the lines once, then Lines › Save these lines as a template.', false, 6000);
  const pick = await cardPicker({ title: 'Insert lines from a template', ok: 'Insert', rows: list, show: t => ({ no: t.name, party: `${t.count} line${t.count === 1 ? '' : 's'}`, sub: `Saved by ${t.created_by || '—'}${t.subject ? ' · ' + t.subject : ''}`, date: (t.created_at || '').slice(0, 10) }) });
  if (!pick) return;
  const t = await call('get_template', pick);
  const add = (t.items || []).map(it => Object.assign(blankItem(), it, { line_id: undefined }));
  const blank = (S.q.items || []).length === 1 && !S.q.items[0].desc;
  S.q.items = blank ? add : (S.q.items || []).concat(add);
  if (!S.q.subject && t.subject) S.q.subject = t.subject;
  renderItems(); setDirty(true); await recalc();
  toast(`${t.count} lines added from "${t.name}"`);
}
async function saveTemplate() {
  const name = await promptDlg('Save as template', 'Template name (e.g. Standard 8-camera CCTV)', S.q.subject || '');
  if (!name) return;
  const r = await api('save_template', String(name), { items: S.q.items, subject: S.q.subject || '', terms: S.q.terms || [] });
  if (!r.ok) return toast(r.error, true); toast(`Template "${r.data.name}" saved with ${r.data.count} lines. Available to all users.`);
}
async function manageTemplates() {
  const list = await call('list_templates');
  if (!list.length) return toast('No templates yet.');
  const pr = dialog('Line templates', `<table class="tbl"><thead><tr><th>Name</th><th class="num">Lines</th><th>Saved by</th><th></th></tr></thead><tbody>${list.map(t => `<tr><td>${esc(t.name)}</td><td class="num">${t.count}</td><td class="small">${esc(t.created_by || '')} ${dfmt((t.created_at || '').slice(0, 10))}</td><td><button class="btn sm danger-ghost" data-tdel="${esc(t.id)}" data-need="quote:E">Delete</button></td></tr>`).join('')}</tbody></table>`,
    [{ label: 'Close', cls: 'primary', value: true }], { wide: true });
  $$('[data-tdel]').forEach(b => b.onclick = async () => { const r = await api('delete_template', b.dataset.tdel); if (r.ok) { b.closest('tr').remove(); toast('Template deleted'); } });
  await pr;
}
async function pickPriceLine() {
  const rows = (S.q.items || []).map((it, i) => ({ it, i, id: String(i) })).filter(x => x.it.type !== 'section' && (x.it.desc || x.it.model));
  if (!rows.length) return toast('Add a line first.', true);
  const pick = await cardPicker({ title: 'Price history for which line?', ok: 'Show', rows, show: x => ({ no: 'Line ' + (x.i + 1), party: (hsnFirstLine(x.it) || x.it.model || '').slice(0, 80), sub: [x.it.make, x.it.model].filter(Boolean).join(' · '), amt: x.it.rate }) });
  if (pick != null) priceHistory(+pick);
}
async function priceHistory(i) {
  const it = S.q.items[i]; if (!it) return;
  const h = await call('price_history', hsnFirstLine(it) || it.desc || '', it.model || '');
  const sold = h.sold || [], bought = h.bought || [];
  const t = (rows, cols) => rows.length ? `<table class="tbl"><thead><tr>${cols.map(c => `<th${c[2] ? ' class="num"' : ''}>${c[0]}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${cols.map(c => `<td${c[2] ? ' class="num"' : ''}>${c[1](r)}</td>`).join('')}</tr>`).join('')}</tbody></table>` : '<div class="muted small">No results found.</div>';
  const age = h.cost_age_days;
  await dialog(`Price history: ${(hsnFirstLine(it) || it.model || '').slice(0, 60)}`,
    `<h4 class="v4h4">Quoted and sold</h4>${t(sold, [['Date', r => dfmt(r.date)], ['Document', r => `${esc(r.kind)} ${esc(r.doc_no)}`], ['Customer', r => esc(r.party)], ['Status', r => esc(r.status)], ['Rate (₹)', r => money(r.rate), 1], ['Disc %', r => esc(r.disc_pct || ''), 1], ['Net (₹)', r => money(r.net), 1]])}
     ${auth().margins ? `<h4 class="v4h4">Purchased from vendors${age != null ? ` <span class="small ${age > 90 ? 'errc' : 'muted'}">(latest ${age} day${age === 1 ? '' : 's'} ago${age > 90 ? ': check the price is still valid' : ''})</span>` : ''}</h4>${t(bought, [['Date', r => dfmt(r.date)], ['Document', r => `${esc(r.kind)} ${esc(r.doc_no)}`], ['Vendor', r => esc(r.party)], ['Rate (₹)', r => money(r.rate), 1], ['Net (₹)', r => money(r.net), 1]])}` : ''}`,
    [...(sold[0] && can(curArea(), 'E') ? [{ label: `Use last rate ₹ ${money(sold[0].rate)}`, cls: '', value: 'use' }] : []), { label: 'Close', cls: 'primary', value: false }], { wide: true }).then(async v => {
    if (v === 'use' && sold[0] && can(curArea(), 'E')) { it.rate = sold[0].rate; if (sold[0].disc_pct) it.disc_pct = sold[0].disc_pct; renderItems(); setDirty(true); await recalc(); toast('Last rate applied'); }
  });
}
const _rowMenu_v4 = rowMenu;
rowMenu = function (i, at) {
  _rowMenu_v4(i, at);
  const m = $('.popmenu:last-of-type') || $('.popmenu'); const it = S.q.items[i];
  if (!m || !it || it.type === 'section') return;
  const b = document.createElement('button'); b.type = 'button'; b.setAttribute('role', 'menuitem'); b.className = 'pmi';
  b.innerHTML = `${icon('search')}<span>Price history…</span>`;
  b.onclick = () => { closeMenu(false); priceHistory(i); };
  const first = m.querySelector('button'); if (first) first.parentElement.insertBefore(b, first.parentElement.children[4] || null); else m.appendChild(b);
};
// a product picked from the list: show what it was last quoted at
const _fillRow_v4 = fillRowFromProduct;
fillRowFromProduct = function (i, p) { const r = _fillRow_v4(i, p); setTimeout(() => quickLast(i), 50); return r; };
async function quickLast(i) {
  const it = S.q && S.q.items[i]; if (!it || S.kind !== 'quote') return;
  try {
    const h = await call('price_history', hsnFirstLine(it) || it.desc || '', it.model || '');
    const s = (h.sold || []).find(r => r.id !== S.q.id);
    if (s) toast(`Last quoted at ₹ ${money(s.rate)}${s.disc_pct ? ' less ' + s.disc_pct + '%' : ''} to ${s.party} on ${dfmt(s.date)} (${s.doc_no})`, false, 7000);
  } catch (e) { uiErr(e, 'v4.js:521'); }
}

/* credit limit: a warning (not a block) when an order or bill takes a customer past their limit */
const _saveDoc_v4 = saveDoc;
saveDoc = async function (...a) {
  const r = await _saveDoc_v4.apply(this, a);
  try {
    if (r !== false && S.q && ['so', 'inv', 'pi'].includes(S.kind) && (S.q.customer || {}).name) {
      const add = S.kind === 'so' || (S.kind === 'inv' && (S.q.status || 'Draft') === 'Draft') ? ((S.q.totals || {}).grand_total || '0') : '0';
      const w = await call('credit_warning', S.q.customer.name, String(add));
      if (w) toast('Credit limit: ' + w, true, 9000);
    }
  } catch (e) { uiErr(e, 'v4.js:534'); }
  return r;
};

/* ================================================================== FOLLOW-UPS */
VIEW_HOOKS.followups = loadFollowups;
async function loadFollowups() {
  try { V4.fu = await call('follow_up_list'); } catch (e) { uiErr(e, 'v4.loadFollowups'); V4.fu = { quotes: [], overdue: [] }; }
  renderFollowups();
}
function renderFollowups() {
  const f = V4.fu, mine = $('#fuMine').checked;
  const qs = f.quotes.filter(q => !mine || q.mine);
  const byCust = {}; f.overdue.forEach(r => { (byCust[r.customer] = byCust[r.customer] || []).push(r); });
  const od = f.overdue.reduce((a, r) => a + qn(r.balance), 0);
  $('#fuKpis').innerHTML = [['Quotations to follow up', qs.length], ['Value pending (incl. GST)', '₹ ' + money(qs.reduce((a, q) => a + qn(q.value), 0))], ['Customers with overdue bills', Object.keys(byCust).length], ['Overdue', '₹ ' + money(od)]]
    .map(([l, v]) => `<div class="kpi"><div class="v">${esc(String(v))}</div><div class="l">${esc(l)}</div></div>`).join('');
  $('#fuQuotes').innerHTML = qs.length ? `<table class="tbl"><thead><tr><th>Quotation</th><th>Customer</th><th>Subject</th><th>Why</th><th>Note</th><th class="num">Value (₹)</th><th>Prepared by</th><th></th></tr></thead><tbody>${qs.map(q => `<tr><td><a href="#" data-fuopen="${esc(q.id)}">${esc(q.quote_no)}</a></td><td>${esc(q.customer)}${q.contact ? `<div class="small muted">${esc(q.contact)}</div>` : ''}</td><td class="small">${esc(q.subject)}</td>
    <td class="small ${q.why.startsWith('Follow-up overdue') ? 'errc' : ''}">${esc(q.why)}</td><td class="small">${esc(q.note)}</td><td class="num">${money(q.value)}</td><td class="small">${esc(q.owner)}</td>
    <td class="nowrap"><button class="btn sm" data-fuset="${esc(q.id)}" data-need="quote:E" title="Set the next follow-up date">Set next date</button></td></tr>`).join('')}</tbody></table>` : '<div class="muted small">No follow-ups due today. Sent quotations with no follow-up date show here after 14 days without activity.</div>';
  $('#fuPayCard').classList.toggle('hidden', !f.overdue.length && !can('receipt'));
  $('#fuPays').innerHTML = Object.keys(byCust).length ? `<table class="tbl"><thead><tr><th>Customer</th><th>Bills</th><th class="num">Oldest (days)</th><th class="num">Overdue (₹)</th><th></th></tr></thead><tbody>${Object.entries(byCust).sort((a, b) => b[1][0].days_overdue - a[1][0].days_overdue).map(([c, rs]) => `<tr><td>${esc(c)}</td><td class="small">${rs.map(r => esc(r.doc_no)).join(', ')}</td><td class="num">${rs[0].days_overdue}</td><td class="num">${money(rs.reduce((a, r) => a + qn(r.balance), 0))}</td>
    <td class="nowrap"><button class="btn sm primary" data-furem="${esc(c)}">Reminder</button> <button class="btn sm" data-fustmt="${esc(c)}">Statement</button> <button class="btn sm ghost" data-fucust="${esc(c)}">Timeline</button></td></tr>`).join('')}</tbody></table>` : '<div class="muted small">No overdue bills.</div>';
  if (typeof applyPerms === 'function') applyPerms();
}
$('#fuMine').onchange = () => loadFollowups();
$('#view-followups').addEventListener('click', async e => {
  const o = e.target.closest('[data-fuopen]'); if (o) { e.preventDefault(); if (await leaveAnyEditorOk()) openQuote(o.dataset.fuopen); return; }
  const s = e.target.closest('[data-fuset]'); if (s) {
    const d = await promptDlg('Next follow-up', 'Date, such as ' + dfmt(todayISO()), dfmt(addDays(todayISO(), 3))); if (!d) return;
    const r = await api('set_follow_up', s.dataset.fuset, parseDate(d) || String(d).trim(), ''); if (!r.ok) return toast(r.error, true); toast(`Follow-up set for ${dfmt(r.data.follow_up)}`); return loadFollowups();
  }
  const rm = e.target.closest('[data-furem]'); if (rm) return reminderDlg(rm.dataset.furem);
  const st = e.target.closest('[data-fustmt]'); if (st) return statementPdf(st.dataset.fustmt);
  const cu = e.target.closest('[data-fucust]'); if (cu) { V4.c3pick = cu.dataset.fucust; return goTab('cust360'); }
});
async function reminderDlg(customer, did = '') {
  let r = await api('reminder', customer, did, false); if (!r.ok) return toast(r.error, true);
  const paint = d => `<label class="f">To<input type="text" id="rmTo" value="${esc(d.to)}" placeholder="customer's email"></label><label class="f">Subject<input type="text" id="rmSub" value="${esc(d.subject)}"></label>
    <label class="f">Message<textarea id="rmBody" rows="14">${esc(d.body)}</textarea></label><div class="row"><label class="small"><input type="checkbox" id="rmFirm"> Formal reminder (long overdue)</label><span class="grow"></span><span class="small muted">${d.phone ? 'Phone: ' + esc(d.phone) : ''}</span></div>`;
  V4.rm = r.data;
  const grab = () => ({ to: $('#rmTo').value, subject: $('#rmSub').value, body: $('#rmBody').value });
  const pr = dialog(`Payment reminder: ${customer}`, `<div id="rmBox">${paint(r.data)}</div>`,
    [{ label: 'Copy text', value: () => ({ act: 'copy', ...grab() }) }, { label: 'Close', value: false }, { label: 'Open in email', cls: 'primary', value: () => ({ act: 'mail', ...grab() }) }], { wide: true });
  const bind = () => { $('#rmFirm').onchange = async () => { const f = $('#rmFirm').checked, now = grab(), typed = now.body !== V4.rm.body || now.subject !== V4.rm.subject; if (typed && !(await confirmDlg('Change the wording?', 'What you changed in the message is replaced by the other wording.', 'Replace'))) { $('#rmFirm').checked = !f; return; } const x = await api('reminder', customer, did, f); if (x.ok) { V4.rm = { ...x.data, to: now.to }; $('#rmBox').innerHTML = paint(V4.rm); $('#rmFirm').checked = f; bind(); } }; };
  bind();
  const d = await pr; if (!d) return; const v = d.act;
  if (v === 'copy') { try { await navigator.clipboard.writeText(d.body); toast('Reminder copied: paste it into WhatsApp or email'); } catch (e) { toast('Could not copy: select the text and press Ctrl+C', true); } }
  if (v === 'mail') { const x = await api('email_draft', d.subject, d.body, d.to || '', ''); if (!x.ok) return toast(x.error, true); toast('The reminder is open in your mail program'); }
}
async function statementPdf(customer) {
  const r = await api('customer_statement', customer, '', '', true);
  if (!r.ok) return toast(r.error, true); v4copyNote(r.data);
  toast(`Statement made: balance ₹ ${money(r.data.closing)}${qn(r.data.overdue) ? `, of which ₹ ${money(r.data.overdue)} overdue` : ''}`, false, 6000);
}

/* ================================================================== CUSTOMER TIMELINE */
VIEW_HOOKS.cust360 = async () => {
  try { const m = await call('list_master', 'customer'); $('#c3List').innerHTML = (m.rows || []).map(c => `<option value="${esc(c.name)}">`).join(''); } catch (e) { uiErr(e, 'v4.js:592'); }
  if (V4.c3pick) { $('#c3Pick').value = V4.c3pick; V4.c3pick = null; loadC3(); }
};
$('#c3Go').onclick = () => loadC3();
$('#c3Pick').addEventListener('keydown', e => { if (e.key === 'Enter') loadC3(); });
$('#c3Pick').addEventListener('change', () => loadC3());
async function loadC3() {
  const name = $('#c3Pick').value.trim(); if (!name) return;
  const r = await api('customer_view', name); if (!r.ok) return toast(r.error, true);
  V4.c3 = r.data; V4.c3name = name; paintC3();
}
function paintC3() {
  const c = V4.c3; $('#c3Body').classList.remove('hidden'); $('#c3Empty').classList.add('hidden');
  ['#c3Stmt', '#c3Remind'].forEach(id => $(id).disabled = false);
  const k = [['Quoted', c.quoted], ['Won', c.won], ['Ordered', c.ordered], ['Billed', c.billed], ['Received', c.received], ['Outstanding', c.outstanding, qn(c.overdue) ? `₹ ${money(c.overdue)} overdue` : '']];
  if (c.credit_limit) k.push(['Available credit', c.credit_left, `limit ₹ ${money(c.credit_limit)}`]);
  $('#c3Kpis').innerHTML = k.map(([l, v, s]) => `<div class="kpi${l === 'Available credit' && qn(v) < 0 ? ' bad' : ''}"><div class="v">₹ ${money(v)}</div><div class="l">${esc(l)}${s ? `<div class="small muted">${esc(s)}</div>` : ''}</div></div>`).join('');
  const kind = $('#c3Kind').value;
  const docs = c.docs.filter(d => !kind || (kind === 'bill' ? ['proforma', 'invoice', 'ra_bill', 'credit_note'].includes(d.kind) : d.kind === kind));
  $('#c3Docs').innerHTML = docs.length ? docs.slice(0, 300).map(d => `<a href="#" class="c3doc" data-c3open="${esc(d.id)}" data-c3k="${esc(d.open)}"><span class="c3d">${dfmt(d.date)}</span><span class="c3k k-${esc(d.kind)}">${esc(d.label)}</span><span class="c3n">${esc(d.doc_no)}<span class="small muted"> ${esc(d.subject || '')}</span></span><span class="c3a">₹ ${money(d.amount)}</span>${v4chip(d.status)}</a>`).join('') : '<div class="muted small">No documents.</div>';
  $('#c3Notes').innerHTML = (c.notes || []).length ? c.notes.map(n => `<div class="c3note"><div>${esc(n.text).replace(/\n/g, '<br>')}</div><div class="small muted">${esc(n.by)} · ${esc(dtfmt(n.at))} <button class="linkbtn" data-c3del="${esc(n.id)}">delete</button></div></div>`).join('') : '<div class="muted small">No notes yet.</div>';
  const cu = c.customer || {};
  $('#c3Contact').innerHTML = c.in_master ? [cu.contact, cu.phone, cu.email, cu.gstin && 'GSTIN ' + cu.gstin, cu.payment_terms && 'Terms: ' + cu.payment_terms].filter(Boolean).map(esc).join('<br>') + (cu.address ? `<div class="muted">${esc(cu.address)}</div>` : '') : '<span class="muted">Not in the customer list. Add the customer under Customers to keep contact details and a credit limit.</span>';
}
$('#c3Kind').onchange = () => V4.c3 && paintC3();
$('#view-cust360').addEventListener('click', async e => {
  const o = e.target.closest('[data-c3open]'); if (o) { e.preventDefault(); const k = o.dataset.c3k; if (!(await leaveAnyEditorOk())) return; return k === 'so' ? openOrderView(o.dataset.c3open) : k === 'dc' ? openDc(o.dataset.c3open) : openAny(k, o.dataset.c3open); }
  const d = e.target.closest('[data-c3del]'); if (d) { const r = await api('delete_note', V4.c3name, d.dataset.c3del); if (!r.ok) return toast(r.error, true); return loadC3(); }
});
$('#c3Add').onclick = async () => { const t = $('#c3Note').value.trim(); if (!t || !V4.c3name) return; const r = await api('add_note', V4.c3name, t); if (!r.ok) return toast(r.error, true); $('#c3Note').value = ''; loadC3(); };
$('#c3Stmt').onclick = async () => {
  if (!V4.c3name) return;
  const res = await dialog('Statement of account', `<div class="grid g2"><label class="f">From<input type="date" id="stFrom"></label><label class="f">To<input type="date" id="stTo" value="${todayISO()}"></label></div><p class="small muted">Leave From empty for the whole history.</p>`,
    [{ label: 'Cancel', value: false }, { label: 'Create PDF', cls: 'primary', value: () => ({ f: $('#stFrom').value, t: $('#stTo').value }) }]);
  if (!res) return;
  const f = (res && res.f) || '', t = (res && res.t) || '';
  const r = await api('customer_statement', V4.c3name, f, t, true); if (!r.ok) return toast(r.error, true); v4copyNote(r.data);
};
$('#c3Remind').onclick = () => V4.c3name && reminderDlg(V4.c3name);

/* ================================================================== REGISTERS: tick rows → export, PDFs, status */
const SEL_REGS = [
  { t: '#regTable', kind: () => 'quote', bar: '#fSearch', status: true },
  { t: '#oTable', kind: () => 'so', bar: '#oSearch' },
  { t: '#poTable', kind: () => 'po', bar: '#poSearch' },
  { t: '#bTable', kind: () => (typeof BL !== 'undefined' ? BL.kind : 'invoice'), bar: '#bSearch' },
  { t: '#dcTable', kind: () => 'dc', bar: '#dcSearch' },
];
function v4SelInit() {
  SEL_REGS.forEach(R => {
    const bar = $(R.bar); if (!bar || bar.parentElement.querySelector('.v4selbtn')) return;
    const b = document.createElement('button'); b.type = 'button'; b.className = 'btn v4selbtn'; b.title = 'Select documents to export them, get their PDFs together, or change their status';
    b.innerHTML = `${icon('check')}<span class="lbl">Select</span>`;
    b.onclick = () => { V4.selOn[R.t] = !V4.selOn[R.t]; V4.sel[R.t] = new Set(); b.classList.toggle('on', V4.selOn[R.t]); v4SelPaint(R.t); };
    bar.insertAdjacentElement('afterend', b);
    const tb = $(R.t + ' tbody'); if (tb) new MutationObserver(() => { if (V4.selOn[R.t]) v4SelPaint(R.t); }).observe(tb, { childList: true });
  });
}
function v4SelPaint(t) {
  const R = SEL_REGS.find(x => x.t === t), tbl = $(t); if (!R || !tbl) return;
  const on = !!V4.selOn[t], sel = V4.sel[t] = V4.sel[t] || new Set();
  tbl.classList.toggle('v4selmode', on);
  const hr = tbl.tHead && tbl.tHead.rows[0];
  if (hr) { let th = hr.querySelector('.v4ck'); if (on && !th) { th = document.createElement('th'); th.className = 'v4ck'; th.innerHTML = '<input type="checkbox" aria-label="Select all shown">'; hr.insertBefore(th, hr.firstChild); th.firstChild.onchange = ev => { $$('tbody tr[data-id]', tbl).forEach(tr => ev.target.checked ? sel.add(tr.dataset.id) : sel.delete(tr.dataset.id)); v4SelPaint(t); }; } if (!on && th) th.remove(); }
  $$('tbody tr', tbl).forEach(tr => {
    let td = tr.querySelector('.v4ck');
    if (on && !td) { td = document.createElement('td'); td.className = 'v4ck'; if (tr.dataset.id) { td.innerHTML = '<input type="checkbox" aria-label="Tick">'; td.firstChild.onclick = ev => ev.stopPropagation(); td.firstChild.onchange = ev => { ev.target.checked ? sel.add(tr.dataset.id) : sel.delete(tr.dataset.id); v4SelBar(R); }; } tr.insertBefore(td, tr.firstChild); }
    if (!on && td) td.remove();
    if (on && td && td.firstChild) td.firstChild.checked = sel.has(tr.dataset.id);
    if (!on && tr.cells[0] && tr.cells[0].colSpan > 1 && tr.dataset.v4span) { tr.cells[0].colSpan--; delete tr.dataset.v4span; }
  });
  v4SelBar(R);
}
function v4SelBar(R) {
  let bar = $('#v4SelBar');
  const sel = V4.sel[R.t] || new Set();
  if (!V4.selOn[R.t] || !sel.size || !$(R.t).offsetParent) { if (bar) bar.remove(); return; }
  if (!bar) { bar = document.createElement('div'); bar.id = 'v4SelBar'; bar.className = 'v4selbar'; document.body.appendChild(bar); }
  const kind = R.kind();
  bar.innerHTML = `<b>${sel.size} selected</b><button class="btn sm" data-sx="csv">${icon('download')}Export to Excel</button><button class="btn sm" data-sx="pdf">${icon('doc')}PDFs (zip)</button>${R.status ? `<button class="btn sm" data-sx="st">Change status…</button>` : ''}<button class="btn sm ghost" data-sx="clr">Clear</button>`;
  bar.onclick = async e => {
    const b = e.target.closest('[data-sx]'); if (!b) return;
    const ids = [...sel];
    if (b.dataset.sx === 'clr') { sel.clear(); return v4SelPaint(R.t); }
    if (b.dataset.sx === 'csv') {
      const tbl = $(R.t), heads = [...tbl.tHead.rows[0].cells].filter(c => !c.classList.contains('v4ck')).map(c => c.textContent.trim());
      const rows = $$('tbody tr[data-id]', tbl).filter(tr => sel.has(tr.dataset.id)).map(tr => [...tr.cells].filter(c => !c.classList.contains('v4ck')).map(c => c.innerText.replace(/\s+/g, ' ').trim()));
      const keep = heads.map((h, i) => h && h !== '' && rows.some(r => r[i] && !/^(PDF|⋯)$/.test(r[i])));
      const r = await api('export_table', (heads[0] || 'Register') + ' selection', [heads.filter((_, i) => keep[i])].concat(rows.map(r => r.filter((_, i) => keep[i]))));
      if (!r.ok) return toast(r.error, true); return toast(`${rows.length} rows exported to ${r.data.path}`, false, 6000);
    }
    if (b.dataset.sx === 'pdf') {
      toast(`Making ${ids.length} PDF${ids.length > 1 ? 's' : ''}…`);
      const r = await api('bulk_pdfs', kind === 'proforma' || kind === 'invoice' || kind === 'credit_note' || kind === 'ra_bill' || kind === 'receipt' ? kind : kind, ids);
      if (!r.ok) return toast(r.error, true, 8000);
      return toast(`${r.data.count} PDFs saved in one zip${r.data.failed.length ? `; ${r.data.failed.length} could not be made` : ''}`, !!r.data.failed.length, 7000);
    }
    if (b.dataset.sx === 'st') {
      popMenu(b, ['Sent', 'Under Negotiation', 'On Hold'].map(st => ({ label: st, act: async () => {
        let ok = 0, bad = [];
        for (const id of ids) { const r = await api('set_status', id, st, null); r.ok ? ok++ : bad.push(r.error); }
        toast(`${ok} quotation${ok === 1 ? '' : 's'} marked ${st}${bad.length ? `; ${bad.length} not changed: ${bad[0]}` : ''}`, !!bad.length, 7000);
        sel.clear(); if (typeof loadRegister === 'function') loadRegister();
      } })).concat(['-', { label: 'Won or Lost: open each quotation (they ask for details)', disabled: true }]));
    }
  };
}
document.addEventListener('DOMContentLoaded', v4SelInit);
setTimeout(v4SelInit, 0);

/* ================================================================== SAVED VIEWS (pinned to Home) */
function viewState() {
  const v = $('#view-' + S.view); if (!v) return null;
  const els = $$('.row input[type=text], .row input[type=search], .row select, .an-bar select, .an-bar input', v).filter(el => el.id && !el.closest('.v4selbar'));
  return { tab: pageTab(), fields: Object.fromEntries(els.map(el => [el.id, el.value])), chip: (v.querySelector('.fchip.on, .regchip.on') || {}).textContent || '' };
}
function savedViews() { return store.get('views', []); }
async function saveView() {
  const st = viewState(); if (!st) return;
  const p = everyPage().find(x => x.tab === st.tab);
  const name = await promptDlg('Save this view', 'Name (shows on Home)', (p ? p.label : 'My view') + (Object.values(st.fields).find(v => v && v.length > 1) ? ' · ' + Object.values(st.fields).filter(Boolean).slice(0, 2).join(' · ') : ''));
  if (!name) return;
  const list = savedViews().filter(x => x.name !== name); list.unshift({ name: String(name).slice(0, 60), ...st }); store.set('views', list.slice(0, 16));
  toast(`View "${name}" saved on Home`);
}
async function openView(v) {
  Object.keys(v.fields || {}).forEach(k => { const w = { 'Part paid': 'Partly paid', 'Part received': 'Partly received' }[v.fields[k]]; if (w) v.fields[k] = w; });   // a view saved before v5.2.4
  await goPage(v.tab);
  setTimeout(() => {
    Object.entries(v.fields || {}).forEach(([id, val]) => { const el = document.getElementById(id); if (el && el.value !== val) { el.value = val; el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true })); } });
    if (v.chip) { const c = $$('#view-' + S.view + ' .fchip, #view-' + S.view + ' .regchip').find(x => x.textContent === v.chip); if (c && !c.classList.contains('on')) c.click(); }
  }, 350);
}
const _renderHead_v4 = renderHead;
renderHead = function (w) {
  _renderHead_v4(w);
  if (w.m && w.tab && !w.tab.startsWith('settings') && !['orderview'].includes(w.tab)) {
    const b = document.createElement('button'); b.className = 'favbtn v4viewbtn'; b.title = 'Save this list with its search and filters, and pin it to Home'; b.setAttribute('aria-label', 'Save view');
    b.innerHTML = icon('bookmark'); b.onclick = saveView;
    $('#subnav').appendChild(b);
  }
};
const _loadHome_v4 = loadHome;
loadHome = async function (...a) {
  const r = await _loadHome_v4.apply(this, a);
  const views = savedViews();
  let box = $('#hmViews');
  if (!box) { box = document.createElement('div'); box.id = 'hmViews'; box.className = 'hmviews'; const at = $('#hmAttn'); if (at) at.after(box); }
  box.innerHTML = views.length ? `<span class="attnl">Saved Views</span>${views.map((v, i) => `<span class="v4vchip"><button class="attnchip info" data-v4view="${i}">${icon('bookmark')}${esc(v.name)}</button><button class="v4vx" data-v4vdel="${i}" aria-label="Remove ${esc(v.name)}" title="Remove">×</button></span>`).join('')}` : '';
  // follow-ups due
  try {
    const f = can('quote') ? await call('follow_up_list') : { quotes: [] };
    const n = f.quotes.filter(q => q.mine || !f.quotes.some(x => x.mine)).length;
    const box2 = $('#hmAttn');
    if (n && box2 && !box2.querySelector('[data-hgo="followups"]')) {
      const ok = box2.querySelector('.attnok'); if (ok) ok.remove();
      box2.insertAdjacentHTML('beforeend', `<button class="attnchip warn" data-hgo="followups">${n} quotation${n > 1 ? 's' : ''} to follow up<span class="chev">›</span></button>`);
    }
  } catch (e) { uiErr(e, 'v4.js:749'); }
  return r;
};
VIEW_HOOKS.home = loadHome;
document.addEventListener('click', e => {
  const v = e.target.closest('[data-v4view]'); if (v) { e.preventDefault(); const x = savedViews()[+v.dataset.v4view]; if (x) openView(x); return; }
  const d = e.target.closest('[data-v4vdel]'); if (d) { const l = savedViews(); l.splice(+d.dataset.v4vdel, 1); store.set('views', l); loadHome(); }
});

/* ================================================================== SETTINGS: PDF copies (this PC) */
async function paintPdfCopy() {
  const pane = $('#st-folder'); if (!pane) return;
  let card = $('#v4PdfCard');
  if (!card) { card = document.createElement('div'); card.className = 'card'; card.id = 'v4PdfCard'; pane.prepend(card); }
  let c; try { c = await call('pdf_copy_settings'); } catch (e) { uiErr(e, 'v4.paintPdfCopy'); return; }
  card.innerHTML = `<h3>Where PDFs Are Saved on This PC</h3>
    <p class="small muted" style="margin-top:0">Apex always keeps every PDF on the main PC, so the whole team can find it. You can also keep a copy wherever you work: a folder on this PC, a client folder, a USB drive. This setting is for this PC only.</p>
    <div class="v4radio">
      <label><input type="radio" name="v4pc" value="off"${c.mode === 'off' ? ' checked' : ''}> <span><b>Shared folder only</b><span class="small muted">As before.</span></span></label>
      <label><input type="radio" name="v4pc" value="folder"${c.mode === 'folder' ? ' checked' : ''}> <span><b>Also copy every PDF to a folder</b><span class="small muted">Each PDF you make is copied there straight away.</span></span></label>
      <label><input type="radio" name="v4pc" value="ask"${c.mode === 'ask' ? ' checked' : ''}> <span><b>Ask me where to save each PDF</b><span class="small muted">A Save window opens after each PDF, already named.</span></span></label>
    </div>
    <div class="row" id="v4pcFolderRow" style="margin-top:8px"><input type="text" id="v4pcFolder" value="${esc(c.folder)}" placeholder="Choose a folder…" style="flex:1"><button class="btn" id="v4pcBrowse">Choose folder…</button></div>
    <label class="small" id="v4pcTypeRow" style="display:flex;gap:6px;margin-top:6px"><input type="checkbox" id="v4pcType"${c.by_type ? ' checked' : ''}> Put each kind in its own sub-folder (Quotations, Sales Orders, Tax Invoices…)</label>
    <div class="row end" style="margin-top:10px"><button class="btn primary" id="v4pcSave">Save</button></div>`;
  const sync = () => { const m = ($('input[name=v4pc]:checked') || {}).value; $('#v4pcFolderRow').classList.toggle('hidden', m !== 'folder'); $('#v4pcTypeRow').classList.toggle('hidden', m !== 'folder'); };
  $$('input[name=v4pc]').forEach(r => r.onchange = sync); sync();
  $('#v4pcBrowse').onclick = async () => { const p = await call('browse_pdf_folder'); if (p) $('#v4pcFolder').value = p; };
  $('#v4pcSave').onclick = async () => {
    const r = await api('save_pdf_copy_settings', { mode: ($('input[name=v4pc]:checked') || {}).value || 'off', folder: $('#v4pcFolder').value.trim(), by_type: $('#v4pcType').checked });
    if (!r.ok) return toast(r.error, true, 7000); toast(r.data.mode === 'off' ? 'PDFs stay on the main PC only' : r.data.mode === 'ask' ? 'Apex will ask where to save each PDF' : `Every PDF will also be copied to ${r.data.folder}`);
  };
}
const _setStTab_v4 = setStTab;
setStTab = function (st) { const r = _setStTab_v4(st); if (st === 'folder') paintPdfCopy(); return r; };
