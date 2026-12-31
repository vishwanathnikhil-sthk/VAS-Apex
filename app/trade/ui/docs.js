/* Apex – Sales Orders, Order view, Masters, Number Series (uses helpers from app.js) */
'use strict';
const DD = { orders: [], issues: [], ov: null, m: 'customer', mrows: [], ns: null, nsFocus: null };
const SO_STATUSES = ['Open', 'Partly billed', 'Fully billed', 'Closed', 'Cancelled'];
const soChip = st => `<span class="chip so-${String(st || 'Open').replace(/\s/g, '')}">${esc(st || 'Open')}</span>`;
const entShort = id => (S.init.entities.find(e => e.id === id) || {}).short || id;

/* ================================================================== SALES ORDER – editor parts */
function fillOrderStatic() {
  if ($('#o_status').options.length) return;
  $('#o_status').innerHTML = S.init.order_statuses.map(s => `<option>${s}</option>`).join('');
}
onHook('editor:loaded', () => {
  const q = S.q, so = S.kind === 'so';
  $('#q_entity').disabled = so && !!q._entity_locked;
  $('#entLock').classList.toggle('hidden', !(so && q._entity_locked)); if (so) $('#entLock').textContent = '🔒 Locked: documents were raised from this order with this GSTIN.';
  if (!so) return;
  fillOrderStatic(); $('#o_status').value = q.status || 'Open';
  $('#soQuoteLink').innerHTML = q.quote_no
    ? `Made from quotation <a href="#" data-openq="${esc(q.quote_id)}"><b>${esc(q.quote_no)}</b></a>`
    : '<span class="muted">Not linked to a quotation (typed or imported from the customer PO).</span>';
  $('#soAmendInfo').textContent = q.amendment ? `Amendment ${q.amendment}${q.amended_on ? ' · ' + dfmt(q.amended_on) : ''} · ${(q.amendment_history || []).length} earlier version(s) kept` : '';
  renderEditorAtts(); renderCustPo();
});
document.addEventListener('click', ev => {
  const a = ev.target.closest('[data-openq]'); if (!a) return; ev.preventDefault();
  (async () => { if (!(await (typeof leaveAnyEditorOk === 'function' ? leaveAnyEditorOk() : leaveEditorOk()))) return; openQuote(a.dataset.openq); })();
});
async function newOrder(entity) { DD.pendingPo = null; const o = await call('new_order', entity || null); loadIntoEditor(o, false, 'New Sales Order', 'so'); return o; }
async function openOrder(id) { DD.pendingPo = null; const o = await call('get_order', id); loadIntoEditor(o, false, null, 'so'); }
async function saveOrder(force = false) {
  try {
    const q = S.q, keep = whileSaving(q), saved = await call('save_order', q, S.ver, force);
    saved._entity_locked = q._entity_locked;
    if (DD.pendingPo) {          // customer PO picked before the first save: attach it now
      try { saved.attachments = await call('attach_order_file', saved.id, DD.pendingPo.name, DD.pendingPo.b64, 'customer_po'); DD.pendingPo = null; } catch (e) { uiErr(e, 'docs.js:36'); }
    }
    if (S.q !== q) return saved;
    const typed = keep(saved);
    S.q = saved; S.ver = saved.version; setDirty(typed); bindFields(); updateHeader(); window.afterEditorLoad();
    toast('Saved ' + saved.doc_no); return saved;
  } catch (e) {
    if (e.resp && e.resp.conflict) {
      const v = await dialog('Changed by a colleague', `<p>${esc(e.message)}</p><p>Overwrite with your version, or reload theirs (your edits will be lost)?</p>`,
        [{ label: 'Cancel', value: null }, { label: 'Reload Theirs', value: 'reload' }, { label: 'Overwrite', cls: 'danger', value: 'over' }]);
      if (v === 'over') return saveOrder(true);
      if (v === 'reload') await openOrder(S.q.id);
    }
    throw e;
  }
}
async function convertToOrder(qid) {
  if (S.view === 'editor' && S.dirty) { if (!await confirmDlg('Save first?', 'Save the quotation before creating the sales order?', 'Save')) return; await saveDoc(); }
  let r = await call('order_from_quote', qid);
  if (r.existing) {
    const list = (r.all || []).length > 1 ? ` (orders so far: ${r.all.map(esc).join(', ')})` : '';
    const v = await dialog('Sales order exists', `<p>Sales order <b>${esc(r.doc_no)}</b> was already made from this quotation${list}.</p><p class="small muted">Create another order only when the customer split the work into more than one PO. Each order is billed and purchased separately.</p>`,
      [{ label: 'Cancel', value: null }, { label: 'Create Another Order', value: 'new' }, { label: 'Open ' + r.doc_no, cls: 'primary', value: 'open' }]);
    if (v === 'open') openOrderView(r.existing);
    if (v !== 'new') return;
    r = await call('order_from_quote', qid, true);
  }
  DD.pendingPo = null;
  loadIntoEditor(r.order, true, 'New Sales Order from ' + r.order.quote_no, 'so');
  toast('Check the lines against the customer PO, enter the PO number and date, then Save.', false, 7000);
}
$('#edConvert').onclick = () => S.q && S.q.id && convertToOrder(S.q.id);
$('#edAmend').onclick = () => amendOrder(S.q.id);
$('#edOrderView').onclick = () => S.q.id && openOrderView(S.q.id);
$('#edCompare').onclick = () => showCompare(S.q);
async function amendOrder(id) {
  if (S.view === 'editor' && S.dirty) { if (!await confirmDlg('Save first?', 'Save current changes before starting an amendment?', 'Save')) return; await saveDoc(); }
  const ok = await confirmDlg('Amend order', 'Use this when the customer sends a revised PO. The current lines and PO details are kept in the order history; you then edit the order and Save it as the next amendment.', 'Start amendment');
  if (!ok) return;
  DD.pendingPo = null;
  const o = await call('amend_order', id);
  o._entity_locked = DD.ov && DD.ov.entity_locked;
  loadIntoEditor(o, true, null, 'so');
  toast(`Amendment ${o.amendment}: update the PO number/date and lines, then Save.`, false, 7000);
}

/* ---------- compare quotation vs order */
async function showCompare(o, quoteId) {
  if (!o.quote_id && !quoteId) {
    const qid = await pickQuote('Compare with which quotation?', o.customer && o.customer.name, true);
    if (!qid) return; quoteId = qid;
  }
  const r = await call('compare_order', o, quoteId || null), sm = r.summary;
  const cls = { same: '', changed: 'cmp-ch', added: 'cmp-add', dropped: 'cmp-del' };
  const rows = r.rows.map(x => `<tr class="${cls[x.kind]}"><td>${esc(x.desc)}${x.make || x.model ? `<div class="muted">${esc([x.make, x.model].filter(Boolean).join(' / '))}</div>` : ''}</td>
    <td class="num">${esc(x.q_qty)}</td><td class="num">${x.q_rate ? money(x.q_rate) : ''}</td><td class="num">${money(x.q_amt)}</td>
    <td class="num">${esc(x.o_qty)}</td><td class="num">${x.o_rate ? money(x.o_rate) : ''}</td><td class="num">${money(x.o_amt)}</td>
    <td class="num">${Number(x.diff) ? (Number(x.diff) > 0 ? '+' : '') + money(x.diff) : ''}</td><td>${esc(x.note)}</td></tr>`).join('');
  const html = `<div class="stats"><div class="stat"><b>${sm.same}</b>same</div><div class="stat"><b>${sm.changed}</b>changed</div><div class="stat"><b>${sm.added}</b>only in PO</div><div class="stat"><b>${sm.dropped}</b>not in PO</div>
      <div class="stat"><b>₹ ${money(sm.taxable_diff)}</b>taxable difference</div><div class="stat"><b>₹ ${money(sm.total_diff)}</b>total difference (with GST)</div></div>
    ${sm.po_value_check ? `<div class="alert ${/matches/.test(sm.po_value_check) ? 'ok' : 'warn'}">${esc(sm.po_value_check)}</div>` : ''}
    <div style="overflow:auto;max-height:55vh"><table class="tbl cmp"><thead><tr><th style="top:0">Item</th><th class="num" style="top:0">Quote Qty</th><th class="num" style="top:0">Quote Rate</th><th class="num" style="top:0">Quote Amount</th><th class="num" style="top:0">PO Qty</th><th class="num" style="top:0">PO Rate</th><th class="num" style="top:0">PO Amount</th><th class="num" style="top:0">Difference</th><th style="top:0">Note</th></tr></thead><tbody>${rows}</tbody>
    <tfoot><tr><td><b>Taxable value</b></td><td></td><td></td><td class="num"><b>${money(sm.quote_taxable)}</b></td><td></td><td></td><td class="num"><b>${money(sm.order_taxable)}</b></td><td class="num"><b>${money(sm.taxable_diff)}</b></td><td></td></tr></tfoot></table></div>`;
  await dialog(`Quotation ${r.quote_no} vs customer PO`, html, [{ label: 'Close', cls: 'primary', value: true }], { wide: true });
}
async function pickQuote(title, customer, allowAll) {
  const d = await call('list_quotes'); S.rows = d.rows;
  const cust = (customer || '').trim().toLowerCase();
  const list = d.rows.filter(r => r.latest && (allowAll || !r.so_no));
  if (!list.length) { toast('No quotations found'); return null; }
  const same = r => !!cust && (r.customer || '').trim().toLowerCase() === cust;
  list.sort((a, b) => (same(b) - same(a)) || (Number(b.status === 'Won') - Number(a.status === 'Won')) || (b.date > a.date ? 1 : -1));
  let pick = (list.find(same) || {}).id || null;
  const card = r => `<label class="qcard${r.id === pick ? ' on' : ''}" data-qid="${esc(r.id)}">
      <input type="radio" name="pq" value="${esc(r.id)}"${r.id === pick ? ' checked' : ''}>
      <div class="qc-main"><div class="qc-top"><b>${esc(r.quote_no)}</b>${soChipQuote(r.status)}${same(r) ? '<span class="chip ok">Same Customer</span>' : ''}${r.so_no ? `<span class="chip">SO ${esc(r.so_no)}</span>` : ''}</div>
        <div class="qc-cust">${esc(r.customer || '(no customer)')}</div>
        <div class="qc-sub">${esc(r.subject || '')}</div></div>
      <div class="qc-side"><div class="qc-amt">₹ ${money(r.grand_total)}</div><div class="small muted">${dfmt(r.date)}${r.items ? ' · ' + r.items + ' lines' : ''}</div></div></label>`;
  const body = `<div class="qpick"><input type="search" id="pqSearch" placeholder="Search number, customer, subject" autocomplete="off">
      <div class="small muted" style="margin:6px 2px 10px">${cust ? 'Quotations for <b>' + esc(customer) + '</b> are listed first, then won ones.' : 'Won quotations are listed first.'}</div>
      <div class="qlist" id="pqList">${list.slice(0, 300).map(card).join('')}</div></div>`;
  const p = dialog(title, body, [{ label: 'Cancel', value: null }, { label: 'Use This Quotation', cls: 'primary', value: 'ok' }], { wide: true });
  const lst = $('#pqList');
  lst.addEventListener('change', ev => { pick = ev.target.value; $$('#pqList .qcard').forEach(c => c.classList.toggle('on', c.dataset.qid === pick)); });
  lst.addEventListener('dblclick', ev => { const c = ev.target.closest('.qcard'); if (c) { pick = c.dataset.qid; $('#dlgFoot .btn.primary').click(); } });
  $('#pqSearch').addEventListener('input', () => {
    const q = $('#pqSearch').value.trim().toLowerCase();
    $$('#pqList .qcard').forEach(c => { c.classList.toggle('hidden', !!q && !c.textContent.toLowerCase().includes(q)); });
  });
  setTimeout(() => $('#pqSearch').focus(), 50);
  const v = await p;
  return v === 'ok' ? pick : null;
}
const soChipQuote = st => `<span class="chip st-${esc(st || 'Draft')}">${esc(st || 'Draft')}</span>`;

/* ---------- attachments (editor + order view) */
const roleTag = a => a.role === 'customer_po' ? '<span class="attrole">Customer PO</span>' : (a.role === 'customer_po_previous' ? `<span class="attrole old">earlier PO${a.po_no ? ' ' + esc(a.po_no) : ''}</span>` : '');
const custPoAtt = o => (o.attachments || []).find(a => a.role === 'customer_po');
function attList(atts, oid, skipPo) {
  atts = (atts || []).filter(a => !(skipPo && a.role === 'customer_po'));
  return atts.length ? atts.map(a => `<div class="att">${roleTag(a)}<a href="#" data-attopen="${esc(a.name)}" data-oid="${esc(oid)}">📄 ${esc(a.label || a.name)}</a><span class="muted small">${Math.max(1, Math.round((a.size || 0) / 1024))} KB · ${esc(a.added_by || '')} ${esc((a.added_at || '').slice(0, 10))}</span><button class="iconbtn" data-attdel="${esc(a.name)}" data-oid="${esc(oid)}" title="Remove">✕</button></div>`).join('')
    : '<div class="muted small">No files attached.</div>';
}
function renderEditorAtts() { $('#soAtts').innerHTML = S.q.id ? attList(S.q.attachments, S.q.id, true) : '<div class="muted small">Save the order first, then attach other files.</div>'; }
function renderCustPo() {
  const a = S.q.id && custPoAtt(S.q);
  $('#soPoBtn').innerHTML = a || DD.pendingPo ? '📄 Replace' : '📄 Upload customer PO';
  $('#soPoDoc').innerHTML = DD.pendingPo ? `<div class="att"><span class="attrole">Customer PO</span><b>${esc(DD.pendingPo.name)}</b><span class="muted small">will be attached when you Save</span></div>`
    : a ? `<div class="att"><span class="attrole">Customer PO</span><a href="#" data-attopen="${esc(a.name)}" data-oid="${esc(S.q.id)}">📄 ${esc(a.label || a.name)}</a><span class="muted small">${esc(a.po_no ? 'PO ' + a.po_no + ' · ' : '')}${esc(a.added_by || '')} ${esc((a.added_at || '').slice(0, 10))}</span></div>`
    : '<div class="muted small">Not uploaded yet.</div>';
}
async function uploadCustPo(oid, file) {
  toast('Uploading ' + file.name + '…');
  const atts = await call('attach_order_file', oid, file.name, await readFileB64(file), 'customer_po');
  toast('Customer PO saved with the order'); return atts;
}
$('#soPoBtn').onclick = () => $('#soPoFile').click();
$('#soPoFile').onchange = async () => {
  const f = $('#soPoFile').files[0]; $('#soPoFile').value = ''; if (!f) return;
  if (S.q.id) { S.q.attachments = await uploadCustPo(S.q.id, f); }
  else { DD.pendingPo = { name: f.name, b64: await readFileB64(f) }; setDirty(true); }
  renderCustPo(); renderEditorAtts();
};
$('#ovPoUp').onclick = () => $('#ovPoFile').click();
$('#ovPoFile').onchange = async () => { const f = $('#ovPoFile').files[0]; $('#ovPoFile').value = ''; if (!f) return; await uploadCustPo(DD.ov.order.id, f); openOrderView(DD.ov.order.id); };
$('#ovPdf').onclick = async () => { const r = await call('export_order_pdf', DD.ov.order.id, true); toast('PDF saved: ' + r.path, false, 6000); };
async function attachTo(oid, file) {
  toast('Attaching ' + file.name + '…');
  const atts = await call('attach_order_file', oid, file.name, await readFileB64(file));
  toast('Attached ' + file.name); return atts;
}
$('#soAttach').onclick = () => { if (!S.q.id) return toast('Save the order first'); $('#soAttachFile').click(); };
$('#soAttachFile').onchange = async () => { const f = $('#soAttachFile').files[0]; $('#soAttachFile').value = ''; if (!f) return; S.q.attachments = await attachTo(S.q.id, f); renderEditorAtts(); };
$('#ovAttach').onclick = () => $('#ovAttachFile').click();
$('#ovAttFolder').onclick = () => call('open_order_folder', DD.ov.order.id);
$('#ovAttachFile').onchange = async () => { const f = $('#ovAttachFile').files[0]; $('#ovAttachFile').value = ''; if (!f) return; await attachTo(DD.ov.order.id, f); openOrderView(DD.ov.order.id); };
document.addEventListener('click', async ev => {
  const o = ev.target.closest('[data-attopen]'); if (o) { ev.preventDefault(); call('open_attachment', o.dataset.oid, o.dataset.attopen); return; }
  const d = ev.target.closest('[data-attdel]'); if (!d) return;
  // removed at once (a copy goes to the backups on the main PC); Undo puts it back
  const oid = d.dataset.oid, name = d.dataset.attdel;
  const before = (S.q && S.q.id === oid ? S.q.attachments : (DD.ov && DD.ov.order && DD.ov.order.id === oid ? DD.ov.order.attachments : null)) || [];
  const entry = before.find(a => a.name === name) || { name };
  const show = atts => { if (S.q && S.q.id === oid) { S.q.attachments = atts; if (S.kind === 'so') renderEditorAtts(); } if (S.view === 'orderview') openOrderView(oid); };
  show(await call('remove_attachment', oid, name));
  undoToast(`Removed ${name}`, async () => { show(await call('restore_attachment', oid, entry)); toast(`${name} restored`); });
});

/* ================================================================== SALES ORDERS list */
VIEW_HOOKS.orders = loadOrders;
async function loadOrders() {
  try {
    const d = await call('list_orders'); DD.orders = d.rows; DD.issues = d.issues;
    const fys = [...new Set(DD.orders.map(r => r.fy).filter(Boolean))].sort().reverse();
    const cur = $('#oFY').value;
    $('#oFY').innerHTML = '<option value="">All Financial Years</option>' + fys.map(f => `<option value="${esc(f)}">FY 20${esc(f.replace('-', '–20'))}</option>`).join('');
    if (cur && fys.includes(cur)) $('#oFY').value = cur;
    if (!$('#oStatus').options.length) $('#oStatus').innerHTML = '<option value="">All Statuses</option>' + SO_STATUSES.map(s => `<option>${s}</option>`).join('');
    if (!$('#oEntity').options.length) $('#oEntity').innerHTML = '<option value="">All companies</option>' + S.init.entities.map(e => `<option value="${esc(e.id)}">${esc(e.short)}</option>`).join('');
    renderOrders();
  } catch (e) { uiErr(e, 'docs.js:195'); }
}
function filteredOrders() {
  const q = $('#oSearch').value.trim().toLowerCase(), fy = $('#oFY').value, st = $('#oStatus').value, en = $('#oEntity').value;
  return DD.orders.filter(r => (!fy || r.fy === fy) && (!st || r.display_status === st) && (!en || r.entity_id === en) &&
    (!q || [r.doc_no, r.customer, r.cust_po_no, r.quote_no, r.subject].join(' ').toLowerCase().includes(q)));
}
function renderOrders() {
  const rows = filteredOrders();
  const live = rows.filter(r => !['Closed', 'Cancelled'].includes(r.status));
  const sum = (a, k) => a.reduce((s, r) => s + Number(r[k] || 0), 0);
  const today = todayISO(), soon = addDays(today, 15);
  const due = live.filter(r => r.delivery_date && r.delivery_date <= soon && r.display_status !== 'Fully billed').length;
  $('#oKpis').innerHTML = [['Sales orders', rows.length], ['Order book (open, taxable)', '₹ ' + money(sum(live, 'taxable'))], ['Billed (taxable)', '₹ ' + money(sum(live, 'billed_value'))],
  ['Balance to bill', '₹ ' + money(sum(live, 'balance_value'))], ['Delivery due in 15 days', due]].map(([l, v]) => `<div class="kpi"><div class="l">${esc(l)}</div><div class="v">${v}</div></div>`).join('');
  $('#oIssues').innerHTML = DD.issues.length ? `<div class="alert warn"><b>Shared-folder checks:</b><ul>${DD.issues.map(i => `<li>${esc(i)}</li>`).join('')}</ul></div>` : '';
  $('#oTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}">
    <td style="white-space:nowrap"><span class="qno" data-oact="view">${esc(r.doc_no)}</span>${r.amendment ? ` <span class="small muted">A${r.amendment}</span>` : ''}${r.duplicate_no ? ' <span class="flag-dup">DUPLICATE No.</span>' : ''}${r.conflict_copy ? ' <span class="flag-dup">SYNC COPY</span>' : ''}</td>
    <td style="white-space:nowrap">${dfmt(r.date)}</td>
    <td>${esc(r.customer)}${r.subject ? `<div class="small muted" style="max-width:280px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.subject)}</div>` : ''}</td>
    <td><span style="white-space:nowrap">${esc(r.cust_po_no)}${r.cust_po_file ? ` <a href="#" class="podoc" data-attopen="${esc(r.cust_po_file)}" data-oid="${esc(r.id)}" title="Open the customer PO document">📄</a>` : (r.cust_po_no ? ' <span class="muted small" title="Customer PO document not uploaded">·</span>' : '')}</span>${r.cust_po_date ? `<div class="small muted">${dfmt(r.cust_po_date)}</div>` : ''}</td>
    <td>${r.quote_no ? `<a href="#" data-openq="${esc(r.quote_id)}">${esc(r.quote_no)}</a>` : '<span class="muted small">—</span>'}</td>
    <td class="small" title="${esc(entShort(r.entity_id))}">${esc(r.entity_id)}</td>
    <td class="num"><b>${money(r.taxable)}</b></td><td class="num">${money(r.billed_value)}</td><td class="num">${money(r.balance_value)}</td>
    <td${r.status_by ? ` title="Status changed by ${esc(r.status_by)} on ${esc(dtfmt(r.status_at))}"` : ''}>${soChip(r.display_status)}</td>
    <td class="act"><button class="btn sm" data-oact="pdf" title="Create / refresh the sales order PDF and open it">PDF</button><button class="btn sm" data-oact="view">View</button><button class="btn sm" data-oact="edit">Edit</button><button class="iconbtn" data-oact="more" title="More">⋯</button></td></tr>`).join('');
  $('#oEmpty').classList.toggle('hidden', rows.length > 0);
}
['#oSearch', '#oFY', '#oStatus', '#oEntity'].forEach(s => $(s).addEventListener('input', renderOrders));
$('#oRefresh').onclick = loadOrders;
$('#oNew').onclick = () => newOrder();
$('#oImport').onclick = async () => { await newOrder(); openImport(); };
$('#oFromQuote').onclick = async () => { const id = await pickQuote('Create a sales order from a quotation', '', false); if (id) convertToOrder(id); };
$('#oTable tbody').addEventListener('click', async ev => {
  const el = ev.target.closest('[data-oact]'); if (!el) return;
  const id = el.closest('tr').dataset.id, act = el.dataset.oact, r = DD.orders.find(x => x.id === id);
  if (act === 'view') openOrderView(id);
  if (act === 'pdf') { const p = await call('export_order_pdf', id, true); toast('PDF saved: ' + p.path, false, 6000); }
  if (act === 'edit') openOrder(id);
  if (act === 'more') orderMore(r);
});
async function orderMore(r) {
  const btns = [{ label: 'Close', value: null }];
  if (r.status !== 'Open') btns.push({ label: 'Re-open', value: 'Open' });
  if (r.status === 'Open') btns.push({ label: 'Mark Closed', value: 'Closed' }, { label: 'Cancel Order', cls: 'danger', value: 'Cancelled' });
  if (!r.linked) btns.push({ label: 'Delete', cls: 'danger', value: 'del' });
  const v = await dialog(r.doc_no, `<p>${esc(r.customer)} · ${soChip(r.display_status)}</p><p class="small muted">Closed = complete, nothing more to bill. Cancelled = the customer withdrew the order. Delete is only possible while no documents were raised from the order.</p>`, btns);
  if (!v) return;
  if (v === 'del') { if (await confirmDlg('Delete order?', `Delete <b>${esc(r.doc_no)}</b>? It disappears from the register and its number is not reused. A backup copy is kept in the backups on the main PC.`, 'Delete', 'danger')) { await call('delete_order', r.id); toast('Deleted'); } }
  else { let reason = ''; if (v === 'Cancelled') { reason = await dialog(`Cancel ${r.doc_no}?`, `<p style="margin-top:0">The order is marked Cancelled: nothing more can be billed or purchased against it, and it leaves the open-order totals. Documents already raised from it stay as they are. You can re-open it later.</p><label class="f">Reason (optional) <input type="text"></label>`, [{ label: 'Keep it', value: null }, { label: 'Cancel the order', cls: 'danger', value: '__input' }]); if (reason === null) return; } try { await call('set_order_status', r.id, v, reason || ''); toast('Order ' + v.toLowerCase()); } catch (e) { uiErr(e, 'docs.orderMore'); /* message already shown */ } }
  if (S.view === 'orderview') openOrderView(r.id); else loadOrders();
}

/* ================================================================== ORDER VIEW (hub) */
async function openOrderView(id) {
  if (!(await leaveAnyEditorOk())) return;
  DD.ov = await call('order_view', id);
  S.view = 'orderview';
  $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-orderview'));
  renderOrderView(); renderNav(); window.scrollTo(0, 0);
}
function renderOrderView(...a) { const r = _renderOrderView(...a); runHooks('orderview:rendered'); return r; }
function _renderOrderView() {
  const { order: o, summary: sm, lines, docs, quote } = DD.ov, cu = o.customer || {};
  $('#ovTitle').textContent = o.doc_no + (o.amendment ? `  (Amendment ${o.amendment})` : '');
  $('#ovStatus').outerHTML = `<span id="ovStatus">${soChip(sm.display_status)}</span>`;
  const f = (l, v) => `<div class="fact"><div class="l">${l}</div><div class="v">${v || '<span class="muted">—</span>'}</div></div>`;
  $('#ovHead').innerHTML = `<h3>${esc(cu.name)} <span class="grow"></span><span class="small muted">${esc(o.subject || '')}</span></h3><div class="facts">
    ${f('Customer PO', esc(o.cust_po_no) + (o.cust_po_date ? ` <span class="muted">dt ${dfmt(o.cust_po_date)}</span>` : '') + (custPoAtt(o) ? `<div><a href="#" data-attopen="${esc(custPoAtt(o).name)}" data-oid="${esc(o.id)}">📄 Open customer PO</a></div>` : '<div class="small muted">PO document not uploaded</div>'))}
    ${f('PO value', o.po_value ? '₹ ' + money(o.po_value) : '')}
    ${f('Quotation', quote ? `<a href="#" data-openq="${esc(quote.id)}">${esc(quote.quote_no)}</a> <span class="muted">₹ ${money(quote.grand_total)}</span>` : '')}
    ${f('Delivery / completion', o.delivery_date ? dfmt(o.delivery_date) : '')}
  </div>
  <details class="ovmore"><summary>Order details: company, GSTIN, payment terms, retention</summary><div class="facts">
    ${f('Executing company', esc(entShort(o.entity_id)) + (DD.ov.entity_locked ? ' 🔒' : ''))}
    ${f('Order value with GST', '₹ ' + money(sm.grand_total))}
    ${f('Payment terms', esc(o.payment_terms))}
    ${f('Retention / mob. advance', esc([o.retention_pct ? o.retention_pct + '% retention' : '', o.mob_adv_pct ? o.mob_adv_pct + '% advance' : ''].filter(Boolean).join(' · ')))}
    ${f('GSTIN · place of supply', esc(cu.gstin || 'unregistered') + ' · ' + esc((S.init.states.find(s => s.code === cu.state_code) || {}).name || cu.state_code || ''))}
  </div></details>${o.status_reason ? `<div class="alert warn small">${esc(o.status)}: ${esc(o.status_reason)}</div>` : ''}${o.order_notes ? `<div class="small muted" style="margin-top:8px">Notes: ${esc(o.order_notes)}</div>` : ''}`;
  $('#ovTotals').textContent = `Ordered ₹ ${money(lines.totals.ordered_value)} · billed ₹ ${money(lines.totals.billed_value)} · balance ₹ ${money(lines.totals.balance_value)} (taxable)`;
  $('#ovLines tbody').innerHTML = lines.rows.map(r => r.type === 'section' ? `<tr class="ovsec"><td colspan="9">${esc(r.desc)}</td></tr>` :
    `<tr><td>${esc(r.sno)}</td><td>${esc(r.desc)}</td><td class="small">${esc([r.make, r.model].filter(Boolean).join(' / '))}</td><td class="num">${esc(r.ordered)} <span class="muted small">${esc(r.unit)}</span></td>
    <td class="num">${esc(r.bought)}${Number(r.draft) ? `<div class="muted small" title="On draft POs not yet issued to the vendor">+${esc(r.draft)} on draft PO</div>` : ''}</td><td class="num${Number(r.to_buy) ? ' warnc' : ''}">${esc(r.to_buy)}</td><td class="num">${esc(r.billed)}</td><td class="num${r.over_billed ? ' errc' : ''}">${esc(r.balance)}</td><td class="num">${money(r.value)}</td></tr>`).join('')
    || '<tr><td colspan="9" class="empty">No lines.</td></tr>';
  $('#ovDocs').innerHTML = docs.length ? `<table class="tbl"><thead><tr><th style="top:0">Document</th><th style="top:0">No.</th><th style="top:0">Date</th><th style="top:0">Status</th><th class="num" style="top:0">Total (₹)</th></tr></thead><tbody>${docs.map(x => `<tr><td>${esc(x.label)}</td><td><a href="#" data-opendoc="${esc(x.id)}" data-kind="${esc(x.kind)}">${esc(x.doc_no)}</a></td><td>${dfmt(x.date)}</td><td>${esc(x.status)}</td><td class="num">${money(x.total)}</td></tr>`).join('')}</tbody></table>`
    : '<div class="muted small">No documents raised from this order yet.</div>';
  $('#ovAtts').innerHTML = attList(o.attachments, o.id);
  const hist = o.amendment_history || [];
  $('#ovAmends').innerHTML = hist.length ? hist.slice().reverse().map(h => `<div class="amend"><b>${h.amendment ? 'Amendment ' + h.amendment : 'Original order'}</b> · PO ${esc(h.cust_po_no || '—')}${h.cust_po_date ? ' dt ' + dfmt(h.cust_po_date) : ''} · ${(h.items || []).filter(i => i.type !== 'section').length} lines · ₹ ${money((h.totals || {}).taxable || 0)} taxable <span class="muted">(replaced by ${esc(h.by || '')})</span></div>`).join('')
    : '<div class="muted">No amendments.</div>';
}
$('#ovBack').onclick = () => show('orders');
$('#ovEdit').onclick = () => { const id = DD.ov.order.id; DD.ov.entity_locked ? call('get_order', id).then(o => loadIntoEditor(o, false, null, 'so')) : openOrder(id); };
$('#ovAmend').onclick = () => amendOrder(DD.ov.order.id);
$('#ovCompare').onclick = () => showCompare(DD.ov.order);

/* ================================================================== PRODUCT PICK (items grid) */
let pickProdRow = null;
async function openProductPick(i) {
  pickProdRow = i; const it = S.q.items[i];
  $('#prodModal').classList.remove('hidden');
  $('#pm_q').value = [it.make, it.model].filter(Boolean).join(' ') || hsnFirstLine(it);
  runProdSearch(); setTimeout(() => $('#pm_q').focus(), 50);
}
const runProdSearch = debounce(async () => {
  const t = $('#pm_q').value.trim();
  const rows = await call('product_search', t, 40);
  $('#pm_res').innerHTML = rows.length ? `<table class="tbl"><thead><tr><th style="top:0">Description</th><th style="top:0">Make / Model</th><th style="top:0">HSN</th><th style="top:0">Unit</th><th class="num" style="top:0">GST %</th><th class="num" style="top:0">Last Selling Rate</th><th class="num" style="top:0">Last Purchase Rate</th><th style="top:0"></th></tr></thead><tbody>${rows.map((r, k) => `<tr><td>${esc(r.desc)}</td><td>${esc([r.make, r.model].filter(Boolean).join(' / '))}</td><td>${esc(r.hsn)}</td><td>${esc(r.unit)}</td><td class="num">${esc(r.gst_pct)}</td>
      <td class="num">${r.last_sell ? money(r.last_sell.rate) + `<div class="muted small">${esc(r.last_sell.doc_no)}</div>` : ''}</td><td class="num">${r.last_buy ? money(r.last_buy.rate) + `<div class="muted small">${esc(r.last_buy.party || '')}</div>` : ''}</td>
      <td><button class="btn sm primary" data-pk="${k}">Use</button></td></tr>`).join('')}</tbody></table>`
    : `<div class="empty">No products match “${esc(t)}”. Products appear here from saved quotations and orders, or add them in Masters.</div>`;
  DD.pickRows = rows;
}, 250);
$('#pm_q').oninput = runProdSearch;
$('#pm_res').onclick = ev => {
  const b = ev.target.closest('[data-pk]'); if (!b) return;
  $('#prodModal').classList.add('hidden');
  fillRowFromProduct(pickProdRow, DD.pickRows[+b.dataset.pk]);
};
function fillRowFromProduct(i, p) {
  const it = S.q.items[i];
  const fullDesc = (it.desc || '').trim();
  it.desc = fullDesc && fullDesc.split('\n')[0].trim().toLowerCase() === (p.desc || '').toLowerCase() ? fullDesc : (p.desc || fullDesc);
  ['make', 'model', 'hsn', 'unit'].forEach(k => { if (p[k]) it[k] = p[k]; });
  if (p.gst_pct) it.gst_pct = String(p.gst_pct);
  const last = isVendorKind(S.kind) ? p.last_buy : p.last_sell;     // buying documents take the last purchase rate
  if (last && last.rate) it.rate = String(last.rate);
  it.hsn_suggested = false;
  setDirty(true); renderItems(); recalc();
  toast('Row filled from the product list' + (last ? ` (last ${isVendorKind(S.kind) ? 'buy' : 'sell'} rate ${money(last.rate)} from ${last.doc_no})` : ''));
}
$$('#prodModal [data-pclose]').forEach(b => b.onclick = () => $('#prodModal').classList.add('hidden'));

/* ================================================================== MASTERS */
VIEW_HOOKS.masters = () => loadMasters();
const M_COLS = {
  customer: [['name', 'Name'], ['gstin', 'GSTIN'], ['contact', 'Contact'], ['phone', 'Phone'], ['email', 'Email'], ['_docs', 'Documents'], ['_src', 'Record']],
  vendor: [['name', 'Name'], ['gstin', 'GSTIN'], ['contact', 'Contact'], ['phone', 'Phone'], ['makes', 'Makes supplied'], ['payment_terms', 'Purchase terms']],
  product: [['desc', 'Description'], ['make', 'Make'], ['model', 'Model'], ['hsn', 'HSN/SAC'], ['unit', 'Unit'], ['gst_pct', 'GST %'], ['_sell', 'Last selling rate'], ['_buy', 'Last purchase rate'], ['preferred_vendor', 'Preferred vendor'], ['_src', 'Record']],
};
const M_HELP = {
  customer: 'Customers are also found automatically in saved quotations and orders (“Found in documents”). Open one and Save to keep it in the list with extra details.',
  vendor: 'Vendor master for vendor POs, bills and payments. Add vendors here or import the list from Excel.',
  product: 'A catalogue of items sold and purchased. No prices are entered here: the last selling and purchase rates are taken from your saved quotations, orders and vendor POs, so that they remain current. Use 📦 on any line of an items table to fill it from this list.',
};
$$('#mTabs button').forEach(b => b.onclick = () => { $$('#mTabs button').forEach(x => x.classList.toggle('active', x === b)); DD.m = b.dataset.m; $('#mSearch').value = ''; loadMasters(); renderNav(); });
async function loadMasters() {
  const d = await call('list_master', DD.m); DD.mrows = d.rows;
  $('#mSrcWrap').classList.toggle('hidden', DD.m === 'vendor');
  $('#mHelp').textContent = M_HELP[DD.m];
  $('#mAdd').lastChild.nodeValue = ` Add ${DD.m}`;                       // "Add customer", not a bare "Add"
  renderMasters();
}
function mCell(r, k) {
  if (k === '_docs') return r.docs ? `${r.docs}<div class="muted small">${esc(r.last_doc || '')}</div>` : '';
  if (k === '_src') return r.source === 'master' ? '<span class="chip st-Won">Saved</span>' : '<span class="chip st-Draft">Found in documents</span>';
  if (k === '_sell') return r.last_sell ? `${money(r.last_sell.rate)}<div class="muted small">${esc(r.last_sell.doc_no)} · ${dfmt(r.last_sell.date)}</div>` : '';
  if (k === '_buy') return r.last_buy ? `${money(r.last_buy.rate)}<div class="muted small">${esc(r.last_buy.party || '')} · ${dfmt(r.last_buy.date)}</div>` : '';
  return esc(r[k] || '');
}
function renderMasters() {
  const q = $('#mSearch').value.trim().toLowerCase(), src = $('#mSrc').value, cols = M_COLS[DD.m];
  const rows = DD.mrows.filter(r => (!src || r.source === src) && (!q || cols.map(([k]) => r[k] || '').join(' ').toLowerCase().includes(q)));
  $('#mTable thead').innerHTML = '<tr>' + cols.map(([k, l]) => `<th class="${['_sell', '_buy', 'gst_pct'].includes(k) ? 'num' : ''}">${l}</th>`).join('') + '</tr>';
  $('#mTable tbody').innerHTML = rows.slice(0, 1500).map(r => `<tr data-i="${DD.mrows.indexOf(r)}" class="clickrow">${cols.map(([k]) => `<td class="${['_sell', '_buy', 'gst_pct'].includes(k) ? 'num' : ''}">${mCell(r, k)}</td>`).join('')}</tr>`).join('');
  $('#mCount').textContent = rows.length > 1500 ? `The first 1,500 of ${rows.length} are shown. Search to find the others.` : `${rows.length} of ${DD.mrows.length}`;
  $('#mEmpty').classList.toggle('hidden', rows.length > 0);
}
$('#mSearch').oninput = renderMasters; $('#mSrc').onchange = renderMasters;
$('#mTable tbody').onclick = ev => { const tr = ev.target.closest('tr[data-i]'); if (tr) editMaster(DD.mrows[+tr.dataset.i]); };
$('#mAdd').onclick = () => editMaster({ id: null });
async function editMaster(rec) {
  const kind = DD.m, fields = S.init.master_fields[kind];
  const input = (f, l) => {
    if (f === 'state_code') return `<label class="f">${l}<select data-mf="state_code"><option value="">—</option>${S.init.states.map(s => `<option value="${s.code}"${s.code === rec.state_code ? ' selected' : ''}>${esc(s.name)} (${s.code})</option>`).join('')}</select></label>`;
    const long = ['address', 'site_address', 'desc', 'notes'].includes(f);
    return `<label class="f${long ? ' spanall' : ''}">${l}${long ? `<textarea data-mf="${f}" rows="2">${esc(rec[f] || '')}</textarea>` : `<input type="text" data-mf="${f}" value="${esc(rec[f] || '')}">`}</label>`;
  };
  let hist = '';
  if (kind === 'product' && ((rec.sell || []).length || (rec.buy || []).length)) {
    const t = (title, arr) => arr.length ? `<h4 class="hs_h">${title}</h4><table class="tbl"><tbody>${arr.slice(0, 10).map(x => `<tr><td>${dfmt(x.date)}</td><td>${esc(x.doc_no)}</td><td>${esc(x.party || '')}</td><td class="num">${money(x.rate)}</td></tr>`).join('')}</tbody></table>` : '';
    hist = `<div style="margin-top:10px">${t('Sell rates (quotations and orders)', rec.sell || [])}${t('Buy rates (vendor POs)', rec.buy || [])}</div>`;
  }
  const label = { customer: 'Customer', vendor: 'Vendor', product: 'Product' }[kind];
  const btns = [{ label: 'Cancel', value: null }];
  if (rec.id) btns.push({ label: 'Delete', cls: 'danger', value: 'del' });
  btns.push({ label: rec.id ? 'Save' : (rec.source === 'documents' ? 'Save to list' : 'Add'), cls: 'primary', value: 'save' });
  const vals = {};
  const p = dialog(rec.id ? `${label}: ${rec.name || rec.desc}` : (rec.source === 'documents' ? `${label} found in documents` : `New ${label.toLowerCase()}`),
    `<div class="grid g2">${fields.map(([f, l]) => input(f, l)).join('')}</div>${hist}`, btns, { wide: true });
  $$('#dlgBody [data-mf]').forEach(el => el.addEventListener('input', () => { vals[el.dataset.mf] = el.value; }));
  const v = await p;
  if (v === 'del') {
    if (!await confirmDlg('Delete', `Delete “${esc(rec.name || rec.desc)}” from the ${label.toLowerCase()} list?${kind !== 'vendor' ? ' It may still appear as “found in documents”.' : ''}`, 'Delete', 'danger')) return;
    await call('delete_master', kind, rec.id); toast('Deleted'); return loadMasters();
  }
  if (v !== 'save') return;
  const out = { id: rec.id || null, version: rec.version };
  fields.forEach(([f]) => out[f] = vals[f] !== undefined ? vals[f] : (rec[f] || ''));
  try { await call('save_master', kind, out); toast('Saved'); } catch (e) { uiErr(e, 'docs.t'); return; }
  loadMasters();
}
$('#mImport').onclick = () => $('#mFile').click();
$('#mFile').onchange = async () => {
  const f = $('#mFile').files[0]; $('#mFile').value = ''; if (!f) return;
  const kind = DD.m, r = await call('master_import_read', kind, f.name, await readFileB64(f));
  const opts = sel => '<option value="">— ignore —</option>' + r.fields.map(x => `<option value="${x.key}"${x.key === sel ? ' selected' : ''}>${esc(x.label)}</option>`).join('');
  const draw = () => {
    const hr = +$('#miHdr').value, map = $$('#miTbl select').map(s => s.value);
    const width = Math.max(...r.rows.slice(0, 40).map(x => x.length), 1);
    $('#miWrap').innerHTML = `<table class="map" id="miTbl"><thead><tr>${Array.from({ length: width }, (_, c) => `<th><select data-c="${c}">${opts(map.length ? map[c] : r.mapping[c])}</select></th>`).join('')}</tr></thead><tbody>${r.rows.slice(hr, hr + 14).map((row, i) => `<tr class="${i === 0 ? 'hdr' : ''}">${Array.from({ length: width }, (_, c) => `<td>${esc(row[c] || '')}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  };
  const p = dialog(`Import ${kind}s from ${f.name}`, `<div class="row" style="margin-bottom:8px"><label class="f">Header Row <select id="miHdr" style="width:auto">${r.rows.slice(0, 30).map((row, i) => `<option value="${i}"${i === r.header_row ? ' selected' : ''}>Row ${i + 1}: ${esc(row.filter(Boolean).slice(0, 4).join(' | ').slice(0, 60))}</option>`).join('')}</select></label><span class="small muted">${r.total} rows. Select the field for each column; rows already in the list (same name${kind === 'product' ? ' / make + model' : ''}) are updated, new ones are added.</span></div><div class="map-wrap" id="miWrap"></div>`,
    [{ label: 'Cancel', value: null }, { label: 'Import', cls: 'primary', value: 'go' }], { wide: true });
  draw(); $('#miHdr').onchange = async () => { r.mapping = (await call('master_import_read', kind, f.name, await readFileB64(f), +$('#miHdr').value)).mapping; $$('#miTbl select').forEach(s => s.remove()); draw(); };
  if (await p !== 'go') return;
  const h = +$('#miHdr').value, m = $$('#miTbl select').map(s => s.value);   // the closed dialog keeps its content
  if (!m.some(Boolean)) return toast('Select at least one column', true);
  const res = await call('master_import_apply', kind, h, m);
  toast(`Imported: ${res.added} added, ${res.updated} updated${res.skipped ? `, ${res.skipped} not imported` : ''}`, !!res.skipped); loadMasters();
  if (res.skipped) dialog('Rows Not Imported', `<ul>${res.problems.map(x => `<li>${esc(x)}</li>`).join('')}</ul>${res.skipped > res.problems.length ? `<p class="small muted">And ${res.skipped - res.problems.length} more.</p>` : ''}`, [{ label: 'Close', cls: 'primary', value: true }]);
};

/* ================================================================== NUMBER SERIES (Settings) */
const TOKENS = [['{ENT}', 'company code (TS / AP)'], ['{DOC}', 'document code'], ['{FY}', 'financial year'], ['{YYYY}', 'year'], ['{YY}', '2-digit year'], ['{MM}', 'month'], ['{SEQ}', 'running number']];
ST_HOOKS.series = loadSeries;
async function loadSeries() {
  const d = await call('get_series'); DD.ns = d;
  $('#ns_tokens').innerHTML = TOKENS.map(([t, l]) => `<span class="tok" data-tok="${t}" title="${l}">${t}</span> ${l}`).join(' · ');
  renderSeries(); paintSeriesReport(d.report);
}
function renderSeries() {
  const d = DD.ns, ents = [['*', 'All companies'], ...S.init.entities.map(e => [e.id, e.id])];
  const docLabel = k => (d.doc_types.find(x => x.key === k) || {}).label || k;
  $('#ns_table tbody').innerHTML = d.series.map((s, i) => {
    const gst = (s.doc_types || []).some(k => (d.doc_types.find(x => x.key === k) || {}).gst);
    const ent = (s.entities || ['*'])[0];
    return `<tr data-i="${i}">
      <td><input type="text" data-ns="name" value="${esc(s.name)}" >${(s.doc_types || []).includes('letter') ? `<button class="btn sm ghost" data-nsltr title="Letters: one series for all (VA/LTR/26-27/001), or one per company ({ENT}/LTR/26-27/001, e.g. TS/LTR/26-27/001)">${(s.pattern || '').includes('{ENT}') ? 'One series for all' : 'One series per company'}</button>` : ''}</td>
      <td><button class="btn sm" data-nsdocs title="Choose the documents this series numbers">${esc((s.doc_types || []).map(docLabel).join(', ') || 'Choose')}</button>${gst ? '<div class="small muted">GST: max 16 characters</div>' : ''}</td>
      <td><select data-ns="entity">${ents.map(([v, l]) => `<option value="${v}"${v === ent ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></td>
      <td><input type="text" data-ns="pattern" class="mono" value="${esc(s.pattern)}"></td>
      <td><input type="number" data-ns="width" min="1" max="6" value="${s.width}"></td>
      <td><input type="number" data-ns="start" min="1" value="${s.start}"></td>
      <td><select data-ns="reset">${d.resets.map(r => `<option value="${r}"${r === s.reset ? ' selected' : ''}>${{ fy: 'Every FY', year: 'Every year', month: 'Every month', never: 'Never' }[r]}</option>`).join('')}</select></td>
      <td><select data-ns="fy_style">${d.fy_styles.map(r => `<option${r === s.fy_style ? ' selected' : ''}>${r}</option>`).join('')}</select></td>
      <td><input type="text" data-ns="rev_suffix" value="${esc(s.rev_suffix || '')}" style="width:56px" title="Added on revision / amendment, e.g. -A → -A1"></td>
      <td class="nsprev small" data-prev="${esc(s.id)}"></td>
      <td><button class="iconbtn" data-nsdel title="Remove this series">✕</button></td></tr>`;
  }).join('');
}
function paintSeriesReport(rep) {
  rep.forEach((r, i) => {
    const cell = $$('#ns_table tbody tr')[i] && $$('#ns_table tbody tr')[i].querySelector('.nsprev'); if (!cell) return;
    cell.innerHTML = r.errors.length ? `<div class="errc">${r.errors.map(esc).join('<br>')}</div>`
      : r.preview.map(p => `<div><span class="mono">${p.numbers.map(esc).join('<br>')}</span>${p.used ? ` <span class="muted">(${p.used} used${p.gaps.length ? `; gaps: ${p.gaps.slice(0, 8).join(', ')}${p.gaps.length > 8 ? '…' : ''}` : ''})</span>` : ''}</div>`).join('');
  });
}
let seriesAsk = 0;
const refreshSeries = debounce(async () => { const n = ++seriesAsk, r = await call('preview_series', DD.ns.series); if (n === seriesAsk) paintSeriesReport(r); }, 350);
$('#ns_table').addEventListener('input', ev => {
  const el = ev.target, k = el.dataset.ns; if (!k) return;
  const s = DD.ns.series[+el.closest('tr').dataset.i];
  if (k === 'entity') s.entities = [el.value];
  else if (k === 'width' || k === 'start') s[k] = Number(el.value) || 1;
  else s[k] = el.value;
  refreshSeries();
});
$('#ns_table').addEventListener('focusin', ev => { if (ev.target.dataset.ns === 'pattern') DD.nsFocus = ev.target; });
$('#ns_tokens').addEventListener('mousedown', ev => {
  const t = ev.target.closest('[data-tok]'); if (!t || !DD.nsFocus) return; ev.preventDefault();
  const inp = DD.nsFocus, a = inp.selectionStart ?? inp.value.length, b = inp.selectionEnd ?? a;
  inp.value = inp.value.slice(0, a) + t.dataset.tok + inp.value.slice(b); inp.focus(); inp.setSelectionRange(a + t.dataset.tok.length, a + t.dataset.tok.length);
  inp.dispatchEvent(new Event('input', { bubbles: true }));
});
$('#ns_table').addEventListener('click', async ev => {
  const tr = ev.target.closest('tr'); if (!tr) return; const i = +tr.dataset.i, s = DD.ns.series[i];
  if (ev.target.closest('[data-nsdel]')) {
    if (!await confirmDlg('Remove series', `Remove “${esc(s.name)}”? Documents of its type then need another series before they can be numbered.`, 'Remove', 'danger')) return;
    DD.ns.series.splice(i, 1); renderSeries(); refreshSeries();
  }
  if (ev.target.closest('[data-nsltr]')) {        // v5.2.3 (decision #11): letters per company, or one series
    s.pattern = (s.pattern || '').includes('{ENT}') ? 'VA/LTR/{FY}/{SEQ}' : '{ENT}/LTR/{FY}/{SEQ}'; renderSeries(); refreshSeries();
    return toast('Pattern changed. Click Save to use it for the next letter issued.');
  }
  if (ev.target.closest('[data-nsdocs]')) {
    const v = await dialog('Documents numbered by ' + s.name, DD.ns.doc_types.map(t => `<label class="small" style="display:flex;gap:6px;align-items:center;margin:4px 0"><input type="checkbox" data-dt="${t.key}"${(s.doc_types || []).includes(t.key) ? ' checked' : ''}> ${esc(t.label)} <span class="muted">(${t.code})</span></label>`).join('') + '<div class="small muted" style="margin-top:6px">Select two types to share one counter, e.g. Tax Invoice and RA Bill.</div>',
      [{ label: 'Cancel', value: null }, { label: 'OK', cls: 'primary', value: 'ok' }]);
    if (v !== 'ok') return;
    s.doc_types = $$('#dlgBody [data-dt]').filter(c => c.checked).map(c => c.dataset.dt); renderSeries(); refreshSeries();
  }
});
$('#ns_add').onclick = () => { DD.ns.series.push({ id: '', name: 'New series', doc_types: [], entities: ['*'], pattern: '{ENT}/{DOC}/{FY}/{SEQ}', width: 3, start: 1, reset: 'fy', fy_style: '26-27', rev_suffix: '' }); renderSeries(); refreshSeries(); };
$('#ns_save').onclick = async () => {
  try { const d = await call('save_series', DD.ns.series); DD.ns.series = d.series; renderSeries(); paintSeriesReport(d.report); toast('Number series saved for everyone'); } catch (e) { uiErr(e, 'docs.js:482'); }
};

/* ================================================================== FOLDER GUIDE (Settings > Shared Folder) */
VIEW_HOOKS.settings = async () => {
  try {
    const g = await call('folder_guide');
    $('#f_guide').innerHTML = `<table class="tbl"><tbody>${g.rows.map(r => `<tr><td>${esc(r.label)}</td><td class="mono small">${esc(r.path)}</td><td style="text-align:right"><button class="btn sm" data-fopen="${esc(r.key)}">📁 Open</button></td></tr>`).join('')}</tbody></table>`;
  } catch (e) { uiErr(e, 'docs.js:490'); }
};
$('#f_guide').addEventListener('click', ev => { const b = ev.target.closest('[data-fopen]'); if (b) call('open_data_folder', b.dataset.fopen); });

/* the file a customer PO / vendor quote was imported from is kept with the document */
window.keepImportedFile = async f => {
  if (S.kind === 'so') {
    if (S.q.id) { S.q.attachments = await call('attach_order_file', S.q.id, f.name, f.b64, 'customer_po'); }
    else DD.pendingPo = { name: f.name, b64: f.b64 };
    renderCustPo(); renderEditorAtts();
  } else if (S.kind === 'vq') {
    if (S.q.id) S.q.attachments = await call('attach_vendor_file', 'vendor_quote', S.q.id, f.name, f.b64, 'vendor_quote');
    else PU.pendingFile = { name: f.name, b64: f.b64, role: 'vendor_quote' };
    renderVendorFiles();
  }
};
