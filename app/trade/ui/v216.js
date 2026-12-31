/* Apex v2.16
   1. Payables: vendor bills booked against vendor POs (three-way match: PO, delivery, bill), payments to vendors set
      against those bills (TDS per bill), trade payables and how late. Purchase › Payables.
   2. Backup & Restore: Settings › Backup & Restore; scheduled backups run from the PC that has the schedule.
   3. Help: a Help page (F1 or the ? at the top) and a short tour the first time someone signs in. */

/* ================================================================== navigation */
VI.help = { o: '<circle class="o" cx="12" cy="12" r="8.5"/><path class="o" d="M9.7 9.6a2.4 2.4 0 1 1 3.4 2.2c-.7.4-1.1.9-1.1 1.7v.3M12 16.6v.1"/>', f: '<circle class="f" cx="12" cy="12" r="8.5"/>', d: '<path class="d" d="M9.7 9.6a2.4 2.4 0 1 1 3.4 2.2c-.7.4-1.1.9-1.1 1.7v.3M12 16.6v.1"/>' };
(() => {
  const pur = NAV3.find(m => m.g === 'purchase');
  pur.cats.splice(3, 0, { c: 'Payables', d: 'Vendor bills, payments to vendors, trade payables', pages: [['Vendor Bills', 'vbills'], ['Payments to Vendors', 'vpays'], ['Payables & Ageing', '#rep:payables']] });
  const ins = NAV3.find(m => m.g === 'insights'), pr = ins.cats.find(c => c.c === 'Purchase Reports');
  if (pr) { pr.d = 'Vendor POs issued and payments to vendors'; pr.pages.push(['Payments to Vendors Report', '#rep:vendor_payments']); }
  const sys = NAV3.find(m => m.g === 'settings').cats.find(c => c.c === 'System');
  if (sys) { sys.d = 'Shared folder, users and roles, backups'; sys.pages.push(['Backup & Restore', 'settings:backup']); }
  DOC_TABS.push(['vbedit', 'Vendor Bill', 'purchase'], ['vpedit', 'Payment to Vendor', 'purchase']);
  const hm = HOME_MODULES.find(m => m.key === 'purchase');
  if (hm) hm.links.push(['Vendor Bills', 'vbills'], ['Payments to Vendors', 'vpays']);
  const hi = HOME_MODULES.find(m => m.key === 'insights');
  if (hi) hi.links.push(['Payables & Ageing', '#rep:payables']);
  const hs = HOME_MODULES.find(m => m.key === 'settings');
  if (hs) hs.links.push(['Backup & Restore', 'settings:backup']);
  if (typeof GROUPS !== 'undefined' && GROUPS.purchase) GROUPS.purchase.push(['vbills', 'Vendor Bills'], ['vpays', 'Payments to Vendors']);
})();
document.addEventListener('DOMContentLoaded', () => {        // auth.js (loaded last) declares tabArea: extend it once everything is in
  const _ta = tabArea;
  tabArea = function (t) {
    const b = t.split(':')[0];
    if (b === 'vbills' || t === 'vbedit') return 'vbill';
    if (b === 'vpays' || t === 'vpedit') return 'vpay';
    if (t === 'settings:backup') return 'admin';
    if (b === 'help') return null;
    return _ta(t);
  };
});
const _tabNote_ap = tabNote;
tabNote = function (k) {
  if (k === 'vbedit') return AP.vb ? (AP.vb.doc_no || 'new bill') : '';
  if (k === 'vpedit') return AP.vp ? (AP.vp.doc_no || 'new payment') : '';
  return _tabNote_ap(k);
};
const _docLabel_ap = docLabel;
docLabel = function (k) { return k === 'vbedit' ? 'Vendor Bill' : k === 'vpedit' ? 'Payment to Vendor' : _docLabel_ap(k); };

/* ================================================================== shared bits */
const AP = { vb: null, vp: null, vbDirty: false, vpDirty: false, bills: null, pays: null, pos: [], vendors: [], apRows: [] };
const apChip = st => `<span class="chip ap-${String(st || 'Draft').replace(/[^A-Za-z]/g, '')}">${esc(st || 'Draft')}</span>`;
const apMoney = v => '₹ ' + money(v);
const getPath = (o, p) => p.split('.').reduce((a, k) => (a == null ? a : a[k]), o);
function setPath(o, p, v) { const ks = p.split('.'); let x = o; ks.slice(0, -1).forEach(k => { x[k] = x[k] || {}; x = x[k]; }); x[ks[ks.length - 1]] = v; }
async function apVendors() { try { AP.vendors = await call('vendor_lookup'); } catch (e) { uiErr(e, 'v216.apVendors'); AP.vendors = AP.vendors || []; } return AP.vendors; }
const entOpts = sel => (S.init.entities || []).map(e => `<option value="${esc(e.id)}"${e.id === sel ? ' selected' : ''}>${esc(e.short || e.name)}</option>`).join('');
const vendList = () => (AP.vendors || []).map(v => `<option value="${esc(v.name)}">${esc(v.gstin || '')}</option>`).join('');
async function apApprRow(kind, id) { const rows = await loadApprovals(true); return rows.find(r => r.kind === kind && r.id === id); }
function apLinkHtml(nodes) {
  return nodes.length ? nodes.map(n => `<div class="lnk" style="padding-left:${n.depth * 12}px">${n.current ? `<b>${esc(n.label)} ${esc(n.doc_no)}</b>` : `${esc(n.label)} <a href="#" data-opendoc="${esc(n.id)}" data-kind="${esc(n.kind)}">${esc(n.doc_no)}</a>`} <span class="muted">· ${esc(n.status)}</span></div>`).join('') : '<span class="muted">Not linked to a PO yet.</span>';
}
function apHist(d) {
  const h = (d.status_history || []).slice(-6).reverse();
  return `Created by ${esc(d.created_by || '—')} ${esc(dtfmt(d.created_at || ''))}<br>Last saved by ${esc(d.updated_by || '—')} ${esc(dtfmt(d.updated_at || ''))}` +
    (h.length ? `<div style="margin-top:6px"><b>Status history</b>${h.map(x => `<div>${esc(x.status)} · ${esc(x.by)} ${esc(dtfmt(x.at))}${x.note ? ` · “${esc(x.note)}”` : ''}</div>`).join('')}</div>` : '');
}
/* the approval bar, the same as on quotations, orders and POs */
async function apApprovalBar(view, kind, d, reopen) {
  $$(`#${view} .apprbar`).forEach(x => x.remove());
  const a = d.approval || {}, st = a.state || 'none';
  if (st === 'none' || !d.id) return;
  const row = st === 'pending' ? await apApprRow(kind, d.id) : null;
  const what = kind === 'vendor_bill' ? 'book it' : 'mark it Paid';
  let html;
  if (st === 'pending') html = `<div class="apprbar pending" role="status"><div><b>Pending approval</b> · ${(a.reasons || []).map(esc).join('; ')}
      <div class="small muted">Asked by ${esc(a.requested_by || d.created_by || '')} ${esc(dtfmt(a.requested_at || ''))}. Until it is approved you cannot ${what}.${row && row.approvers && row.approvers.length && row.mine ? ` Approvers: ${row.approvers.map(esc).join(', ')}.` : ''}</div></div>
      ${row && row.can_approve ? `<div class="apbtns"><button class="btn" data-apx="reject">Not approved…</button><button class="btn primary" data-apx="approve">Approve</button></div>` : ''}</div>`;
  else if (st === 'rejected') html = `<div class="apprbar rejected" role="status"><div><b>Not approved</b> by ${esc(a.by)} ${esc(dtfmt(a.at))}: ${esc(a.note || '')}<div class="small muted">Change it and save: it is resubmitted for approval.</div></div></div>`;
  else html = `<div class="apprbar ok" role="status"><div>✓ <b>Approved</b> by ${esc(a.by)} ${esc(dtfmt(a.at))}${a.self ? ' <span class="chip st-Lost">self-approved</span>' : ''}${a.note ? ` · ${esc(a.note)}` : ''}<div class="small muted">Changing the amounts requires fresh approval.</div></div></div>`;
  $('#' + view).insertAdjacentHTML('afterbegin', html);
  const bar = $(`#${view} .apprbar`);
  bar.addEventListener('click', async e => {
    const b = e.target.closest('[data-apx]'); if (!b) return;
    if ((view === 'view-vbedit' && AP.vbDirty) || (view === 'view-vpedit' && AP.vpDirty)) return toast('Save your changes first.');
    if (b.dataset.apx === 'reject') {
      const note = await promptDlg('Not approved', 'Reason (for correction)'); if (!note) return;
      await call('reject_doc', kind, d.id, note); toast('Returned as not approved.');
    } else {
      let note = '';
      if (row && row.self_approve) { note = await promptDlg('Approve your own document', 'No other user can approve it. Enter the reason:'); if (!note) return; }
      await call('approve_doc', kind, d.id, note); toast('Approved.');
    }
    APX.at = 0; reopen();
  });
}

/* ================================================================== vendor bills register */
const VB_FILTERS = [['open', 'Payable'], ['overdue', 'Overdue'], ['ap', 'Pending approval'], ['draft', 'Drafts'], ['hold', 'Disputed'], ['paid', 'Paid'], ['cancelled', 'Cancelled']];
function vbFilterOk(r, f) {
  return !f ? true : f === 'open' ? ['Unpaid', 'Partly paid', 'Overdue'].includes(r.pay_status) : f === 'overdue' ? r.pay_status === 'Overdue'
    : f === 'ap' ? ['pending', 'rejected'].includes(r.approval) && r.status === 'Draft' : f === 'draft' ? r.status === 'Draft'
      : f === 'hold' ? r.status === 'Disputed' : f === 'paid' ? r.pay_status === 'Paid' : r.status === 'Cancelled';
}
async function loadVbills() {
  if (!$('#vbStatus').options.length) {
    $('#vbStatus').innerHTML = '<option value="">All bills</option>' + VB_FILTERS.map(([k, l]) => `<option value="${k}">${l}</option>`).join('');
    $('#vbEntity').innerHTML = '<option value="">All companies</option>' + entOpts('');
  }
  try { AP.bills = await call('list_vendor_bills'); } catch (e) { uiErr(e, 'v216.loadVbills'); return; }
  paintVbills();
}
function paintVbills() {
  const d = AP.bills; if (!d) return;
  const sm = d.summary, q = $('#vbSearch').value.trim().toLowerCase(), f = $('#vbStatus').value, ent = $('#vbEntity').value;
  const waiting = d.rows.filter(r => vbFilterOk(r, 'ap')).length, hold = d.rows.filter(r => r.status === 'Disputed').length;
  $('#vbKpis').innerHTML = [['Payable to vendors', apMoney(sm.owed), `${sm.bills_open} bill${sm.bills_open === 1 ? '' : 's'}`, 'open'], ['Overdue', apMoney(sm.overdue), '', 'overdue', num(sm.overdue) > 0],
    ['Due in the next 7 days', apMoney(sm.due_7), '', 'open'], ['Pending approval', waiting, hold ? `${hold} disputed` : '', 'ap']]
    .map(([l, v, s, k, hot]) => `<button class="kpi${hot ? ' hot' : ''}" data-vbf="${k}" title="Show these bills"><div class="l">${esc(l)}</div><div class="v">${esc(String(v))}</div>${s ? `<div class="small muted">${esc(s)}</div>` : ''}</button>`).join('');
  $('#vbIssues').innerHTML = d.issues.length ? `<div class="alert warn"><b>Shared-folder checks:</b><ul>${d.issues.map(i => `<li>${esc(i)}</li>`).join('')}</ul></div>` : '';
  const rows = d.rows.filter(r => vbFilterOk(r, f) && (!ent || r.entity_id === ent) && (!q || [r.doc_no, r.inv_no, r.vendor, r.po_no, r.so_no].join(' ').toLowerCase().includes(q)));
  $('#vbTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}" class="clk">
    <td style="white-space:nowrap"><span class="qno">${esc(r.doc_no || '(draft)')}</span>${r.duplicate_no ? ' <span class="flag-dup">DUPLICATE No.</span>' : ''}<div class="small muted">received ${dfmt(r.date)}</div></td>
    <td><b>${esc(r.inv_no || '—')}</b><div class="small muted">${dfmt(r.inv_date)}</div></td>
    <td>${esc(r.vendor)}</td>
    <td>${r.po_no ? `<a href="#" data-opendoc="${esc(r.po_id)}" data-kind="vendor_po">${esc(r.po_no)}</a>${r.so_no ? `<div class="small muted">${esc(r.so_no)}</div>` : ''}` : '<span class="muted small">No PO</span>'}</td>
    <td class="num"><b>${money(r.total)}</b><div class="small muted">${money(r.taxable)} + GST</div></td>
    <td style="white-space:nowrap${r.pay_status === 'Overdue' ? ';color:var(--err);font-weight:600' : ''}">${dfmt(r.due_date)}${r.pay_status === 'Overdue' ? `<div class="small">${r.days_overdue} days late</div>` : ''}</td>
    <td class="num">${['Draft', 'Cancelled'].includes(r.status) ? '<span class="muted small">—</span>' : money(r.balance)}</td>
    <td>${r.status === 'Draft' || r.status === 'Cancelled' ? apChip(r.status) : apChip(r.pay_status)}${['pending', 'rejected'].includes(r.approval) && r.status === 'Draft' ? ` <span class="chip apchip ${r.approval === 'pending' ? 'ap-wait' : 'ap-no'}">${r.approval === 'pending' ? 'Pending approval' : 'Not approved'}</span>` : ''}</td>
    <td class="act"><button class="btn sm" data-vbact="open">Open</button></td></tr>`).join('');
  $('#vbEmpty').classList.toggle('hidden', rows.length > 0);
  $('#vbEmpty').innerHTML = d.rows.length ? 'No bills match. Change the filters above.' : 'No vendor bills yet. When a vendor\'s tax invoice arrives, book it here against its vendor PO: <b>From vendor PO</b> fills in the vendor and the unbilled balance on the PO.';
}
VIEW_HOOKS.vbills = loadVbills;
$('#vbSearch').addEventListener('input', paintVbills);
$('#vbStatus').onchange = paintVbills; $('#vbEntity').onchange = paintVbills;
$('#vbKpis').addEventListener('click', e => { const b = e.target.closest('[data-vbf]'); if (!b) return; $('#vbStatus').value = b.dataset.vbf; $('#vbStatus').dispatchEvent(new Event('change')); });
$('#vbTable tbody').addEventListener('click', e => { const b = e.target.closest('[data-vbact="open"]'); if (b) openVB(b.closest('tr').dataset.id); });
$('#vbNew').onclick = () => newVB();
$('#vbFromPo').onclick = () => vbPickPo();

async function vbPickPo() {
  let pos; try { pos = await call('pos_for_vendor_bill', null); } catch (e) { uiErr(e, 'v216.vbPickPo'); return; }
  const list = pos.filter(p => num(p.left) > 0.5);
  if (!list.length) return dialog('From Vendor PO', '<p>No vendor PO has an unbilled balance. A PO is listed here once it is issued, until its full value is billed by the vendor.</p>');
  const id = await dialog('From Vendor PO', `<p class="small muted" style="margin-top:0">Select the PO the vendor's invoice is for. Received POs (partly delivered, delivered) match; others need approval.</p>
    <input type="search" id="poPickQ" placeholder="Search PO, vendor, order…" style="margin-bottom:8px">
    <div style="max-height:360px;overflow:auto"><table class="tbl" id="poPick"><thead><tr><th>PO</th><th>Vendor</th><th>Status</th><th class="num">Unbilled balance (₹)</th></tr></thead><tbody>${list.map(p => `<tr class="clk" data-po="${esc(p.id)}" tabindex="0"><td><b>${esc(p.doc_no)}</b><div class="small muted">${esc(p.so_no || '')}</div></td><td>${esc(p.vendor)}</td><td>${apChip(p.status)}</td><td class="num">${money(p.left)}</td></tr>`).join('')}</tbody></table></div>`,
    [{ label: 'Cancel', value: null }], { wide: true });
  if (id) newVB(id);
}
document.addEventListener('click', e => {           // the PO picker: a row click picks it
  const tr = e.target.closest('#poPick tr[data-po]'); if (!tr) return;
  closeDialog(tr.dataset.po);
});
document.addEventListener('keydown', e => { const tr = e.target.closest && e.target.closest('#poPick tr[data-po]'); if (tr && e.key === 'Enter') closeDialog(tr.dataset.po); });
document.addEventListener('input', e => {
  if (e.target.id !== 'poPickQ') return; const q = e.target.value.toLowerCase();
  $$('#poPick tbody tr').forEach(tr => { tr.hidden = q && !tr.textContent.toLowerCase().includes(q); });
});

/* the same register behaviour as every other list: the whole row opens it, filter chips above the table */
for (const R of [{ t: '#vbTable', a: 'vbact', open: 'open', keep: [], status: '#vbStatus', bar: '#vbSearch' },
  { t: '#vpTable', a: 'vpact', open: 'open', keep: [], status: '#vpStatus', bar: '#vpSearch' }]) {
  const tbl = $(R.t);
  new MutationObserver(() => decorateRegister(R)).observe(tbl.querySelector('tbody'), { childList: true });
  tbl.addEventListener('click', e => {
    if (e.target.closest('a,button,select,input,label,textarea') || getSelection().toString()) return;
    const tr = e.target.closest('tbody tr[data-id]'); if (!tr) return;
    const o = tr.querySelector(`[data-${R.a}="open"]`); if (o) o.click();
  }, true);
  tbl.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.classList.contains('rowkey')) { e.preventDefault(); const o = e.target.closest('tr').querySelector(`[data-${R.a}="open"]`); if (o) o.click(); } });
  const sel = $(R.status);
  new MutationObserver(() => drawChips(R)).observe(sel, { childList: true });
  sel.addEventListener('change', () => drawChips(R));
}

/* ================================================================== vendor bill editor */
async function newVB(poId) {
  if (!(await leaveAnyEditorOk())) return;
  let d; try { d = await call('new_vendor_bill', poId || null); } catch (e) { uiErr(e, 'v216.newVB'); return; }
  await showVB(d, true);
}
async function openVB(id) {
  if (!(await leaveAnyEditorOk())) return;
  let d; try { d = await call('get_vendor_bill', id); } catch (e) { uiErr(e, 'v216.openVB'); return; }
  await showVB(d, false);
}
async function showVB(d, isNew) {
  AP.vb = d; AP.vbDirty = !!isNew && !!d.po_id;
  await Promise.all([apVendors(), call('pos_for_vendor_bill', d.id || null).then(p => { AP.pos = p; }).catch(() => { AP.pos = []; })]);
  $('#vbVendors').innerHTML = vendList();
  S.view = 'vbedit'; $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-vbedit'));
  renderVB(); renderNav(); window.scrollTo(0, 0);
  if (d.id) call('doc_lineage', 'vendor_bill', d.id).then(r => { $('#vbLinks').innerHTML = apLinkHtml(r.nodes || []); }).catch(() => { $('#vbLinks').innerHTML = ''; });
  else $('#vbLinks').innerHTML = '<span class="muted">Saved bills show their PO, order and payments here.</span>';
}
function vbEditable() { return can('vbill', 'E') && (AP.vb.status || 'Draft') === 'Draft'; }
function renderVB() {
  const d = AP.vb, st = d.status || 'Draft', pay = d._pay;
  $('#vbTitle').textContent = d.doc_no ? `${d.doc_no}${d.inv_no ? ' · ' + d.inv_no : ''}` : 'New vendor bill';
  $('#vbChips').innerHTML = apChip(st) + (pay && st !== 'Cancelled' ? ' ' + apChip(pay.pay_status) : '');
  $('#vbDirty').classList.toggle('hidden', !AP.vbDirty);
  const ed = vbEditable(), tallyEd = can('vbill', 'E') && st !== 'Cancelled';
  // PO choices: this vendor's POs (or all when no vendor yet), plus the current one
  const vn = (d.vendor.name || '').trim().toLowerCase();
  const pos = AP.pos.filter(p => !vn || p.vendor.toLowerCase() === vn || p.id === d.po_id);
  $('[data-vb="po_id"]').innerHTML = '<option value="">No PO (needs approval)</option>' + pos.map(p => `<option value="${esc(p.id)}">${esc(p.doc_no)} · ${esc(p.vendor)} · ₹ ${money(p.left)} left</option>`).join('') +
    (d.po_id && !pos.some(p => p.id === d.po_id) ? `<option value="${esc(d.po_id)}">${esc(d.po_no)}</option>` : '');
  $('[data-vb="entity_id"]').innerHTML = entOpts(d.entity_id);
  $('[data-vb="sline"]').innerHTML = '<option value="">From the vendor PO</option>' + slineOpts(d.sline);
  $('[data-vb="cost_account"]').innerHTML = '<option value="">From the vendor PO</option>' + costOpts();
  $$('[data-vb]').forEach(el => {
    const v = getPath(d, el.dataset.vb); el.value = v ?? '';
    const isTally = el.dataset.vb === 'notes';
    const ro = isTally ? !tallyEd : !ed;
    el.disabled = ro && el.tagName === 'SELECT'; el.readOnly = ro;
  });
  const po = AP.pos.find(p => p.id === d.po_id);
  $('#vbTermsHint').textContent = po && po.payment_terms ? `PO terms: ${po.payment_terms}` : `If blank: ${(S.init.app || {}).ap_credit_days ?? 30} days`;
  const tot = num(d.taxable) + num(d.gst) + num(d.round_off);
  const due = d.inv_date || d.date ? addDays(d.inv_date || d.date, Number(d.credit_days || (S.init.app || {}).ap_credit_days || 30)) : '';
  $('#vbTotal').innerHTML = `<b>₹ ${money(tot)}</b> <span class="muted">· due ${due ? dfmt(due) : '—'}</span>`;
  // three-way match
  const m = d._match || [], p = d._po;
  $('#vbMatch').innerHTML = (p ? `<table class="kv small"><tr><td>PO ${esc(p.doc_no)}</td><td>${apChip(p.status)}</td></tr>
      <tr><td>PO value (taxable)</td><td class="num">₹ ${money(p.taxable)}</td></tr><tr><td>Billed by the vendor before this bill</td><td class="num">₹ ${money(p.billed)}</td></tr>
      <tr><td>Unbilled balance on the PO</td><td class="num">₹ ${money(p.left)}</td></tr><tr><td>This bill (taxable)</td><td class="num"><b>₹ ${money(d.taxable)}</b></td></tr></table>` : '') +
    (m.length ? `<div class="alert warn" style="margin-top:8px"><b>Does not match — needs approval before it is booked:</b><ul>${m.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`
      : `<div class="alert ok" style="margin-top:8px">✓ Matches the PO and the delivery.</div>`) +
    (AP.vbDirty ? '<div class="small muted" style="margin-top:6px">Save to repeat the verification.</div>' : '');
  // summary
  $('#vbSum').innerHTML = `<tr><td>Bill amount</td><td>₹ ${money(tot)}</td></tr>` + (pay ? `${num(pay.retention) ? `<tr><td>Retention held</td><td>₹ ${money(pay.retention)}</td></tr>` : ''}<tr><td>Paid</td><td>₹ ${money(pay.paid)}</td></tr><tr><td>TDS deducted</td><td>₹ ${money(pay.tds)}</td></tr>
      <tr class="gt"><td>Payable</td><td>₹ ${money(pay.balance)}</td></tr><tr><td>Due</td><td${pay.pay_status === 'Overdue' ? ' class="errc"' : ''}>${dfmt(pay.due_date)}${pay.pay_status === 'Overdue' ? ` · ${pay.days_overdue} days late` : ''}</td></tr>` :
    `<tr><td colspan="2" class="small muted">Book the bill to start paying it.</td></tr>`) +
    ((d._payments || []).length ? `<tr><td colspan="2" class="small">${d._payments.map(x => `<div><a href="#" data-opendoc="${esc(x.id)}" data-kind="vendor_payment">${esc(x.doc_no)}</a> ${dfmt(x.date)} · ₹ ${money(x.amount)}${num(x.tds) ? ` + TDS ₹ ${money(x.tds)}` : ''} · ${esc(x.status)}</div>`).join('')}</td></tr>` : '');
  // the vendor's invoice file
  const files = d.files || [];
  $('#vbFiles').innerHTML = (files.length ? files.map(f => `<div class="row" style="gap:6px;margin-bottom:4px"><a href="#" data-vbfile="${esc(f.name)}">📄 ${esc(f.label || f.name)}</a><span class="small muted">${esc(f.added_by || '')}</span></div>`).join('')
    : '<p class="small muted" style="margin:0 0 6px">Keep the vendor\'s invoice with the bill: scan or PDF.</p>') +
    (d.id && can('vbill', 'E') && st !== 'Cancelled' ? '<label class="btn sm" style="cursor:pointer">Attach file<input type="file" id="vbFileIn" hidden accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff"></label>' : (!d.id ? '<p class="small muted" style="margin:0">Save first, then attach.</p>' : ''));
  $('#vbMeta').innerHTML = d.id ? apHist(d) : 'Not saved yet.';
  // the buttons for this status and this person
  const B = [];
  if (st === 'Draft' && d.id && can('vbill', 'E')) B.push('<button class="btn danger-ghost" data-vbb="delete">Delete draft</button>');
  if (['Booked', 'Disputed'].includes(st) && hasF('cancel_issued')) B.push('<button class="btn danger-ghost" data-vbb="cancel">Cancel bill…</button>');
  if (st === 'Draft' && d.id && can('vbill', 'I')) B.push('<button class="btn danger-ghost" data-vbb="cancel">Cancel…</button>');
  if (st === 'Booked' && can('vbill', 'I')) B.push('<button class="btn" data-vbb="hold" title="Stop paying it until a problem is settled">Dispute…</button>');
  if (st === 'Disputed' && can('vbill', 'I')) B.push('<button class="btn" data-vbb="unhold" title="The dispute is resolved: the bill can be paid">Dispute settled</button>');
  if (pay && num(pay.balance) > 0 && st === 'Booked' && can('vpay', 'E')) B.push('<button class="btn tonal" data-vbb="pay">Pay this bill</button>');
  if (can('vbill', 'E') && st !== 'Cancelled') B.push(`<button class="btn${st === 'Draft' && can('vbill', 'I') ? '' : ' primary'}" data-vbb="save">Save</button>`);
  if (st === 'Draft' && can('vbill', 'I')) B.push('<button class="btn primary" data-vbb="book" title="Book the bill: it is posted as a payable, due on the due date">Book bill</button>');
  $('#vbBtns').innerHTML = B.join('');
  apApprovalBar('view-vbedit', 'vendor_bill', d, () => openVB(d.id));
}
$('#view-vbedit').addEventListener('input', e => {
  const el = e.target.closest('[data-vb]'); if (!el || el.readOnly) return;
  setPath(AP.vb, el.dataset.vb, el.value); AP.vbDirty = true; $('#vbDirty').classList.remove('hidden');
  if (['taxable', 'gst', 'round_off', 'credit_days', 'inv_date', 'date'].includes(el.dataset.vb)) {
    const d = AP.vb, tot = num(d.taxable) + num(d.gst) + num(d.round_off), base = d.inv_date || d.date;
    $('#vbTotal').innerHTML = `<b>₹ ${money(tot)}</b> <span class="muted">· due ${base ? dfmt(addDays(base, Number(d.credit_days || (S.init.app || {}).ap_credit_days || 30))) : '—'}</span>`;
  }
});
$('#view-vbedit').addEventListener('change', async e => {
  const el = e.target.closest('[data-vb]'); if (!el || el.readOnly) return;
  const d = AP.vb; setPath(d, el.dataset.vb, el.value); AP.vbDirty = true;
  if (el.dataset.vb === 'po_id') {
    const p = AP.pos.find(x => x.id === el.value);
    Object.assign(d, { retention: '', retention_pct: p ? p.retention_pct : '', _work: null });        // the retention and the measured work are those of the order selected
    if (p) {
      d.vendor = p.vendor.toLowerCase() === (d.vendor.name || '').trim().toLowerCase() ? Object.assign({}, d.vendor, { gstin: d.vendor.gstin || p.gstin }) : { name: p.vendor, gstin: p.gstin }; d.entity_id = p.entity_id || d.entity_id; d.po_no = p.doc_no;
      if (p.work_type && !num(d.taxable)) { const m = await call('new_vendor_bill', p.id); Object.assign(d, { taxable: m.taxable, gst: m.gst }); }       // an RA bill is filled in from the work measured
      else if (!num(d.taxable)) { d.taxable = String(Math.max(0, num(p.left))); d.gst = String(r2(num(p.left) * (num(p.taxable) ? num(p.tax) / num(p.taxable) : 0))); }
      if (!String(d.credit_days || '').trim()) d.credit_days = String(p.credit_days);
    }
    renderVB();
  } else if (el.dataset.vb === 'vendor.name') {
    const v = AP.vendors.find(x => x.name.toLowerCase() === el.value.trim().toLowerCase());
    const from = AP.vendors.find(x => x.gstin && x.gstin === d.vendor.gstin);        // the GSTIN of the vendor chosen before does not stay
    d.vendor = { name: el.value.trim(), gstin: (v && v.gstin) || (from ? '' : d.vendor.gstin || '') };
    renderVB();
  }
});
$('#vbFiles').addEventListener('click', async e => {
  const a = e.target.closest('[data-vbfile]'); if (!a) return; e.preventDefault();
  call('open_vbill_file', AP.vb.id, a.dataset.vbfile).catch(() => { });
});
$('#vbFiles').addEventListener('change', async e => {
  if (e.target.id !== 'vbFileIn' || !e.target.files.length) return;
  const f = e.target.files[0];
  try { const b64 = await readFileB64(f); AP.vb.files = await call('attach_vbill_file', AP.vb.id, f.name, b64); toast('Attached.'); renderVB(); } catch (err) { uiErr(err, 'v216.js:282'); }
});
async function vbSave(quiet) {
  const d = AP.vb, keep = whileSaving(d); let saved;
  try { saved = await call('save_vendor_bill', d, d.version || 0); } catch (e) { uiErr(e, 'v216.vbSave'); if (e.resp && e.resp.conflict) vbConflict(); return false; }
  AP.bills = null;
  if (!quiet) toast(`Saved ${saved.doc_no}.`);
  if (AP.vb !== d) return true;
  const typed = keep(saved), shown = showVB(saved, false);
  AP.vbDirty = typed; await shown;
  return true;
}
async function vbConflict() {
  const r = await dialog('Changed by Another User', '<p>This bill was saved by another user after you opened it. Reload it to see their changes (yours are not saved).</p>', [{ label: 'Keep editing', value: false }, { label: 'Reload', cls: 'primary', value: true }]);
  if (r) { AP.vbDirty = false; openVB(AP.vb.id); }
}
$('#vbBtns').addEventListener('click', async e => {
  const b = e.target.closest('[data-vbb]'); if (!b) return; const a = b.dataset.vbb, d = AP.vb;
  if (a === 'save') return vbSave();
  if (a === 'book') {
    if (AP.vbDirty || !d.id) { if (!(await vbSave(true))) return; }
    try { AP.vb = await call('set_vbill_status', AP.vb.id, 'Booked', ''); } catch (err) { uiErr(err, 'v216.vbConflict'); await showVB(AP.vb, false); return; }
    toast(`Booked ${AP.vb.doc_no}: ₹ ${money(AP.vb._pay ? AP.vb._pay.balance : 0)} to pay by ${dfmt(AP.vb.due_date)}.`, false, 6000); AP.bills = null; return showVB(AP.vb, false);
  }
  if (a === 'hold' || a === 'cancel') {
    if (AP.vbDirty) return toast('Save your changes first.');
    const note = d.status === 'Draft' && a === 'cancel' ? (await confirmDlg('Cancel Draft', 'Cancel this draft bill? Its reference number stays used.', 'Cancel draft', 'danger') ? 'draft cancelled' : null)
      : await promptDlg(a === 'hold' ? 'Dispute the Bill' : 'Cancel the Bill', a === 'hold' ? 'Reason for dispute (short supply, rate difference, incorrect GSTIN…)' : 'Reason for cancellation (the reference number stays used)');
    if (!note) return;
    try { AP.vb = await call('set_vbill_status', d.id, a === 'hold' ? 'Disputed' : 'Cancelled', note); } catch (err) { uiErr(err, 'v216.vbConflict'); return; }
    AP.bills = null; toast(a === 'hold' ? 'Disputed: it will not be offered for payment until the dispute is settled.' : 'Cancelled.'); return showVB(AP.vb, false);
  }
  if (a === 'unhold') { try { AP.vb = await call('set_vbill_status', d.id, 'Booked', ''); } catch (err) { uiErr(err, 'v216.vbConflict'); return; } AP.bills = null; return showVB(AP.vb, false); }
  if (a === 'delete') {
    if (!(await confirmDlg('Delete Draft', `Delete draft ${esc(d.doc_no || '')}? This cannot be undone.`, 'Delete', 'danger'))) return;
    try { await call('delete_vendor_bill', d.id); } catch (err) { uiErr(err, 'v216.vbConflict'); return; }
    AP.vbDirty = false; AP.vb = null; AP.bills = null; toast('Deleted.'); return goTab('vbills');
  }
  if (a === 'pay') {
    if (AP.vbDirty) return toast('Save your changes first.');
    return newVP('', d.id);
  }
});
$('#vbBack').onclick = () => goTab('vbills');

/* ================================================================== payments to vendors register */
const VP_FILTERS = [['Draft', 'Drafts'], ['ap', 'Pending approval'], ['Paid', 'Paid'], ['adv', 'Advances (not against a bill)'], ['Cancelled', 'Cancelled']];
async function loadVpays() {
  if (!$('#vpStatus').options.length) {
    $('#vpStatus').innerHTML = '<option value="">All payments</option>' + VP_FILTERS.map(([k, l]) => `<option value="${k}">${l}</option>`).join('');
    $('#vpEntity').innerHTML = '<option value="">All companies</option>' + entOpts('');
  }
  try { AP.pays = await call('list_vendor_payments'); } catch (e) { uiErr(e, 'v216.loadVpays'); return; }
  paintVpays();
}
function paintVpays() {
  const d = AP.pays; if (!d) return;
  const q = $('#vpSearch').value.trim().toLowerCase(), f = $('#vpStatus').value, ent = $('#vpEntity').value, month = todayISO().slice(0, 7);
  const paid = d.rows.filter(r => r.status === 'Paid');
  const sum = (rs, k) => rs.reduce((a, r) => a + num(r[k]), 0);
  $('#vpKpis').innerHTML = [['Paid this month', apMoney(sum(paid.filter(r => r.date.slice(0, 7) === month), 'amount')), 'Paid'], ['Advances with vendors', apMoney(sum(paid, 'advance')), 'adv'],
    ['Pending approval', d.rows.filter(r => r.status === 'Draft' && ['pending', 'rejected'].includes(r.approval)).length, 'ap'], ['Drafts', d.rows.filter(r => r.status === 'Draft').length, 'Draft']]
    .map(([l, v, k]) => `<button class="kpi" data-vpf="${k}" title="Show these payments"><div class="l">${esc(l)}</div><div class="v">${esc(String(v))}</div></button>`).join('');
  const ok = r => !f || (f === 'ap' ? r.status === 'Draft' && ['pending', 'rejected'].includes(r.approval) : f === 'adv' ? r.status === 'Paid' && num(r.advance) > 0 : r.status === f);
  const rows = d.rows.filter(r => ok(r) && (!ent || r.entity_id === ent) && (!q || [r.doc_no, r.vendor, r.ref, r.against].join(' ').toLowerCase().includes(q)));
  $('#vpTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}" class="clk">
    <td style="white-space:nowrap"><span class="qno">${esc(r.doc_no || '(draft)')}</span></td><td style="white-space:nowrap">${dfmt(r.date)}</td><td>${esc(r.vendor)}</td>
    <td>${esc(r.mode)}${r.ref ? `<div class="small muted">${esc(r.ref)}</div>` : ''}</td>
    <td class="small">${esc(r.against) || '<span class="muted">—</span>'}${num(r.advance) > 0 ? `<div class="muted">advance ₹ ${money(r.advance)}</div>` : ''}</td>
    <td class="num"><b>${money(r.amount)}</b></td><td class="num">${num(r.tds) ? money(r.tds) : '<span class="muted small">—</span>'}</td>
    <td>${apChip(r.status)}${r.status === 'Draft' && ['pending', 'rejected'].includes(r.approval) ? ` <span class="chip apchip ${r.approval === 'pending' ? 'ap-wait' : 'ap-no'}">${r.approval === 'pending' ? 'Pending approval' : 'Not approved'}</span>` : ''}</td>
    <td class="act"><button class="btn sm" data-vpact="open">Open</button></td></tr>`).join('');
  $('#vpEmpty').classList.toggle('hidden', rows.length > 0);
  $('#vpEmpty').innerHTML = d.rows.length ? 'No payments match. Change the filters above.' : 'No payments to vendors yet. Book the vendor\'s bill first (Vendor Bills), then record the payment against it.';
}
VIEW_HOOKS.vpays = loadVpays;
$('#vpSearch').addEventListener('input', paintVpays);
$('#vpStatus').onchange = paintVpays; $('#vpEntity').onchange = paintVpays;
$('#vpKpis').addEventListener('click', e => { const b = e.target.closest('[data-vpf]'); if (!b) return; $('#vpStatus').value = b.dataset.vpf; $('#vpStatus').dispatchEvent(new Event('change')); });
$('#vpTable tbody').addEventListener('click', e => { const b = e.target.closest('[data-vpact="open"]'); if (b) openVP(b.closest('tr').dataset.id); });
$('#vpNew').onclick = () => newVP('');

/* ================================================================== payment to vendor editor */
async function newVP(vendor, billId) {
  if (!(await leaveAnyEditorOk())) return;
  let d; try { d = await call('new_vendor_payment', vendor || '', billId || null); } catch (e) { uiErr(e, 'v216.newVP'); return; }
  await showVP(d, !!billId);
}
async function openVP(id) {
  if (!(await leaveAnyEditorOk())) return;
  let d; try { d = await call('get_vendor_payment', id); } catch (e) { uiErr(e, 'v216.openVP'); return; }
  await showVP(d, false);
}
async function showVP(d, dirty) {
  AP.vp = d; AP.vpDirty = !!dirty;
  await apVendors(); $('#vpVendors').innerHTML = vendList();
  S.view = 'vpedit'; $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-vpedit'));
  renderVP(); renderNav(); window.scrollTo(0, 0);
}
function vpEditable() { return can('vpay', 'E') && (AP.vp.status || 'Draft') === 'Draft'; }
function vpTotals() {
  const d = AP.vp, al = d.allocations || [];
  const against = al.reduce((a, x) => a + num(x.amount), 0), tds = al.reduce((a, x) => a + num(x.tds), 0);
  return { against, tds, advance: num(d.amount) - against };
}
function renderVP() {
  const d = AP.vp, st = d.status || 'Draft', ed = vpEditable(), noteEd = can('vpay', 'E') && st !== 'Cancelled';
  $('#vpTitle').textContent = d.doc_no ? `${d.doc_no} · ${d.vendor.name}` : 'New payment to a vendor';
  $('#vpChips').innerHTML = apChip(st);
  $('#vpDirty').classList.toggle('hidden', !AP.vpDirty);
  $('[data-vp="mode"]').innerHTML = ['NEFT / RTGS', 'Cheque', 'UPI', 'Cash', 'Other'].map(m => `<option${m === d.mode ? ' selected' : ''}>${m}</option>`).join('');
  $('[data-vp="entity_id"]').innerHTML = entOpts(d.entity_id);
  $('[data-vp="tds_kind"]').innerHTML = (S.init.tds_kinds || []).map(k => `<option>${esc(k)}</option>`).join('');
  if (!d.tds_kind) d.tds_kind = 'Contractors';
  $$('[data-vp]').forEach(el => {
    const v = getPath(d, el.dataset.vp); el.value = v ?? '';
    const free = el.dataset.vp.startsWith('tally.') || ['notes', 'ref', 'bank'].includes(el.dataset.vp);
    const ro = free ? !noteEd : !ed; el.readOnly = ro; el.disabled = ro && el.tagName === 'SELECT';
  });
  const open = d._open || [], al = Object.fromEntries((d.allocations || []).map(a => [a.bill_id, a]));
  $('#vpBills').innerHTML = !d.vendor.name ? '<p class="small muted" style="margin:0">Choose the vendor to see their bills to pay.</p>' : open.length ? `<table class="tbl"><thead><tr><th>Bill</th><th>Vendor invoice</th><th>Due</th><th class="num">Payable (₹)</th><th class="num" style="width:140px">Amount to be paid (₹)</th><th class="num" style="width:110px">TDS (₹)</th></tr></thead><tbody>${open.map(r => {
    const a = al[r.id] || {}; return `<tr><td><a href="#" data-opendoc="${esc(r.id)}" data-kind="vendor_bill">${esc(r.doc_no)}</a></td><td>${esc(r.inv_no)}<div class="small muted">${dfmt(r.inv_date)}${r.po_no ? ' · ' + esc(r.po_no) : ''}</div></td>
      <td${r.pay_status === 'Overdue' ? ' class="errc"' : ''}>${dfmt(r.due_date)}${r.pay_status === 'Overdue' ? `<div class="small">${r.days_overdue} days late</div>` : ''}</td><td class="num">${money(r.balance)}</td>
      <td class="num"><input type="text" class="n" inputmode="decimal" data-al="${esc(r.id)}" data-f="amount" value="${esc(a.amount || '')}"${ed ? '' : ' readonly'} aria-label="Amount to be paid against ${esc(r.doc_no)}"></td>
      <td class="num"><input type="text" class="n" inputmode="decimal" data-al="${esc(r.id)}" data-f="tds" value="${esc(num(a.tds) ? a.tds : '')}"${ed ? '' : ' readonly'} aria-label="TDS on ${esc(r.doc_no)}"></td></tr>`;
  }).join('')}</tbody></table>` : `<p class="small muted" style="margin:0">${esc(d.vendor.name)} has no booked bill to pay. The payment is recorded as an advance to the vendor.</p>`;
  $('#vpAuto').hidden = !ed || !open.length;
  const t = vpTotals();
  $('#vpSum').innerHTML = `<tr><td>Amount paid</td><td>₹ ${money(d.amount)}</td></tr><tr><td>Against bills</td><td>₹ ${money(t.against)}</td></tr><tr><td>TDS deducted</td><td>₹ ${money(t.tds)}</td></tr>
    <tr class="gt"><td>Advance (not against a bill)</td><td${t.advance < -0.005 ? ' class="errc"' : ''}>₹ ${money(t.advance)}</td></tr>` +
    (t.advance < -0.005 ? '<tr><td colspan="2" class="small errc">More is set against bills than is paid.</td></tr>' : '');
  $('#vpMeta').innerHTML = d.id ? apHist(d) : 'Not saved yet.';
  const B = [];
  if (st === 'Draft' && d.id && can('vpay', 'E')) B.push('<button class="btn danger-ghost" data-vpb="delete">Delete draft</button>');
  if (st === 'Paid' && hasF('cancel_issued')) B.push('<button class="btn danger-ghost" data-vpb="cancel">Cancel payment…</button>');
  if (can('vpay', 'E') && st !== 'Cancelled') B.push(`<button class="btn${st === 'Draft' && can('vpay', 'I') ? '' : ' primary'}" data-vpb="save">Save</button>`);
  if (st === 'Draft' && can('vpay', 'I')) B.push('<button class="btn primary" data-vpb="paid" title="Record the payment as debited by the bank">Mark paid</button>');
  $('#vpBtns').innerHTML = B.join('');
  apApprovalBar('view-vpedit', 'vendor_payment', d, () => openVP(d.id));
}
function vpPaintSum() { const t = vpTotals(), d = AP.vp; $('#vpSum').innerHTML = `<tr><td>Amount paid</td><td>₹ ${money(d.amount)}</td></tr><tr><td>Against bills</td><td>₹ ${money(t.against)}</td></tr><tr><td>TDS deducted</td><td>₹ ${money(t.tds)}</td></tr><tr class="gt"><td>Advance (not against a bill)</td><td${t.advance < -0.005 ? ' class="errc"' : ''}>₹ ${money(t.advance)}</td></tr>` + (t.advance < -0.005 ? '<tr><td colspan="2" class="small errc">More is set against bills than is paid.</td></tr>' : ''); }
$('#view-vpedit').addEventListener('input', e => {
  const d = AP.vp; if (!d) return;
  const al = e.target.closest('[data-al]');
  if (al && !al.readOnly) {
    d.allocations = d.allocations || [];
    let a = d.allocations.find(x => x.bill_id === al.dataset.al); if (!a) { a = { bill_id: al.dataset.al, amount: '', tds: '' }; d.allocations.push(a); }
    a[al.dataset.f] = al.value; AP.vpDirty = true; $('#vpDirty').classList.remove('hidden'); return vpPaintSum();
  }
  const el = e.target.closest('[data-vp]'); if (!el || el.readOnly) return;
  setPath(d, el.dataset.vp, el.value); AP.vpDirty = true; $('#vpDirty').classList.remove('hidden');
  if (el.dataset.vp === 'amount') vpPaintSum();
});
$('#view-vpedit').addEventListener('change', async e => {
  const el = e.target.closest('[data-vp]'); if (!el || el.readOnly) return;
  setPath(AP.vp, el.dataset.vp, el.value); AP.vpDirty = true;
  if (el.dataset.vp === 'vendor.name') {
    try { AP.vp._open = await call('vendor_open_bills', el.value.trim(), AP.vp.id || null); } catch (err) { uiErr(err, 'v216.vpPaintSum'); AP.vp._open = []; }
    AP.vp.vendor = { name: el.value.trim() }; AP.vp.allocations = []; renderVP();
  }
});
$('#vpAuto').onclick = () => {
  const d = AP.vp; let left = num(d.amount);
  if (left <= 0) { left = (d._open || []).reduce((a, r) => a + num(r.balance), 0); d.amount = String(r2(left)); }
  d.allocations = [];
  for (const r of d._open || []) { if (left <= 0.005) break; const x = Math.min(left, num(r.balance)); d.allocations.push({ bill_id: r.id, amount: String(r2(x)), tds: '' }); left -= x; }
  AP.vpDirty = true; renderVP();
};
async function vpSave(quiet) {
  const d = AP.vp, keep = whileSaving(d); let saved;
  try { saved = await call('save_vendor_payment', d, d.version || 0); } catch (e) { uiErr(e, 'v216.vpSave'); if (e.resp && e.resp.conflict) { const r = await dialog('Changed by Another User', '<p>This payment was saved by another user after you opened it. Reload it to see their changes (yours are not saved).</p>', [{ label: 'Keep editing', value: false }, { label: 'Reload', cls: 'primary', value: true }]); if (r) { AP.vpDirty = false; openVP(d.id); } } return false; }
  AP.pays = null; AP.bills = null;
  if (!quiet) toast(`Saved ${saved.doc_no}.`);
  if (AP.vp !== d) return true;
  await showVP(saved, keep(saved)); return true;
}
$('#vpBtns').addEventListener('click', async e => {
  const b = e.target.closest('[data-vpb]'); if (!b) return; const a = b.dataset.vpb, d = AP.vp;
  if (a === 'save') return vpSave();
  if (a === 'paid') {
    if (AP.vpDirty || !d.id) { if (!(await vpSave(true))) return; }
    const t = vpTotals();
    if (!(await confirmDlg('Mark Paid', `₹ ${money(AP.vp.amount)} paid to ${esc(AP.vp.vendor.name)}${t.advance > 0.005 ? ` (₹ ${money(t.advance)} as an advance)` : ''}. After this the amounts cannot change; a correction is made by cancelling the payment.`, 'Mark paid'))) return;
    try { AP.vp = await call('set_vpay_status', AP.vp.id, 'Paid', ''); } catch (err) { uiErr(err, 'v216.vpSave'); await showVP(AP.vp, false); return; }
    AP.pays = null; AP.bills = null; toast(`Paid: ${AP.vp.doc_no}.`); return showVP(AP.vp, false);
  }
  if (a === 'cancel') {
    const note = await promptDlg('Cancel the Payment', 'Reason (for example: returned by the bank). The bills it settled are reopened.'); if (!note) return;
    try { AP.vp = await call('set_vpay_status', d.id, 'Cancelled', note); } catch (err) { uiErr(err, 'v216.vpSave'); return; }
    AP.pays = null; AP.bills = null; toast('Cancelled.'); return showVP(AP.vp, false);
  }
  if (a === 'delete') {
    if (!(await confirmDlg('Delete Draft', `Delete draft ${esc(d.doc_no || '')}? This cannot be undone.`, 'Delete', 'danger'))) return;
    try { await call('delete_vendor_payment', d.id); } catch (err) { uiErr(err, 'v216.vpSave'); return; }
    AP.vpDirty = false; AP.vp = null; AP.pays = null; toast('Deleted.'); return goTab('vpays');
  }
});
$('#vpBack').onclick = () => goTab('vpays');

/* ================================================================== leaving with unsaved changes; opening from anywhere */
const _lbv_ap = leaveBillViewsOk;
leaveBillViewsOk = async function (view) {
  for (const [v, k, lbl] of [['vbedit', 'vbDirty', 'vendor bill'], ['vpedit', 'vpDirty', 'payment']]) {
    if (S.view === v && AP[k] && view !== v) {
      const r = await dialog('Unsaved Changes', `<p>This ${lbl} has changes that are not saved.</p>`, [{ label: 'Stay', value: 'stay' }, { label: 'Discard', cls: 'danger', value: 'discard' }, { label: 'Save', cls: 'primary', value: 'save' }]);
      if (r === 'stay') return false;
      if (r === 'save' && !(await (v === 'vbedit' ? vbSave(true) : vpSave(true)))) return false;
      AP[k] = false;
    }
  }
  return _lbv_ap(view);
};
const _openAny_ap = openAny;
openAny = async function (kind, id) {
  if (kind === 'vendor_bill') return openVB(id);
  if (kind === 'vendor_payment') return openVP(id);
  return _openAny_ap(kind, id);
};
const _openApprDoc_ap = openApprDoc;
openApprDoc = function (k, id) {
  if (k === 'vendor_bill') return openVB(id);
  if (k === 'vendor_payment') return openVP(id);
  return _openApprDoc_ap(k, id);
};
Object.assign(KLBL, { vendor_bill: 'Vendor bill', vendor_payment: 'Payment to vendor' });
Object.assign(OPENER, { vendor_bill: id => openVB(id), vendor_payment: id => openVP(id) });
CK_ACTIONS.splice(4, 0, { label: 'Book a vendor bill', need: 'vbill:E', icon: 'plus', go: () => newVB() },
  { label: 'Record a payment to a vendor', need: 'vpay:E', icon: 'rupee', go: () => newVP('') });
CK_ACTIONS.push({ label: 'Help and getting started', icon: 'doc', go: () => goTab('help') });
/* the open-documents menu and the tab strip go back to an open payables editor */
const _goTab_ap = goTab;
goTab = async function (tab) {
  if (tab === 'vbedit') { if (AP.vb) return showVB(AP.vb, AP.vbDirty); return goTab('vbills'); }
  if (tab === 'vpedit') { if (AP.vp) return showVP(AP.vp, AP.vpDirty); return goTab('vpays'); }
  if (tab === 'help') { if (!(await leaveAnyEditorOk())) return; S.view = 'help'; $$('.view').forEach(v => v.classList.toggle('active', v.id === 'view-help')); helpOpen(); renderNav(); return; }
  return _goTab_ap(tab);
};
/* a vendor PO that is issued or received: "Book vendor bill" (editor bar) */
$('#edVbill').onclick = async () => {
  if (!S.q || !S.q.id) return toast('Save the PO first.');
  if (!['Issued', 'Accepted', 'Partly delivered', 'Delivered', 'Closed'].includes(S.q.status)) return toast('Issue the PO first: a vendor bill is booked against an issued PO.');
  newVB(S.q.id);
};

/* ================================================================== backup & restore (Settings) */
const BK = { cfg: null };
async function loadBackup() {
  try { BK.cfg = await call('backup_settings'); } catch (e) { uiErr(e, 'v216.loadBackup'); return; }
  const c = BK.cfg;
  $('#bk_dir').value = c.dir; $('#bk_sched').value = c.schedule; $('#bk_keep').value = c.keep;
  const last = (c.log || [])[0];
  const age = last ? Math.floor((Date.now() - new Date(last.at).getTime()) / 86400000) : null;
  $('#bkStatus').innerHTML = (c.problem ? `<div class="alert warn">${esc(c.problem)}</div>` : '') +
    (c.last_error ? `<div class="alert err">The last backup from this PC failed: ${esc(c.last_error)}</div>` : '') +
    `<div class="alert ${!last || age > 7 ? 'warn' : 'info'}">${last ? `Last backup: <b>${esc(dtfmt(last.at))}</b> by ${esc(last.by)} on ${esc(last.pc)} (${esc(last.how)}, ${(last.bytes / 1048576).toFixed(1)} MB).` : '<b>No backup has been made yet.</b>'}
      ${c.schedule === 'off' ? ' Automatic backups are off on this PC.' : ` This PC backs up ${c.schedule === 'daily' ? 'every day' : 'every week'} while Apex is open.`}</div>`;
  let list = []; try { list = await call('list_backups'); } catch (e) { uiErr(e, 'v216.js:533'); }
  $('#bkList').innerHTML = list.length ? `<table class="tbl"><thead><tr><th>Backup</th><th>Made by</th><th class="num">Files</th><th class="num">Size</th><th></th></tr></thead><tbody>${list.map(b => `<tr><td><b>${esc(dtfmt(b.made_at))}</b><div class="small muted">${esc(b.name)}${b.version ? ' · v' + esc(b.version) : ''}</div></td>
      <td>${esc(b.made_by)}<div class="small muted">${esc(b.pc)}</div></td><td class="num">${b.files ?? ''}</td><td class="num">${(b.bytes / 1048576).toFixed(1)} MB</td>
      <td class="right">${b.ok ? `<button class="btn sm" data-bkrestore="${esc(b.name)}">Restore…</button>` : '<span class="chip st-Lost">Cannot be read</span>'}</td></tr>`).join('')}</tbody></table>`
    : '<p class="small muted" style="margin:0">No backups in this folder yet. Click <b>Back up now</b>.</p>';
  $('#bkLog').innerHTML = (c.log || []).length ? '<b>Backups made by the team</b> (any PC):' + c.log.map(l => `<div>${esc(dtfmt(l.at))} · ${esc(l.by)} · ${esc(l.pc)} · ${esc(l.how)}</div>`).join('') : '';
}
ST_HOOKS.backup = loadBackup;
const bkCfgNow = () => ({ dir: $('#bk_dir').value.trim(), schedule: $('#bk_sched').value, keep: Number($('#bk_keep').value) || 14 });
$('#bk_save').onclick = async () => { try { await call('save_backup_settings', bkCfgNow()); } catch (e) { uiErr(e, 'v216.onclick'); return; } toast('Backup settings saved for this PC.'); loadBackup(); };
$('#bk_browse').onclick = async () => { const p = await call('browse_backup_folder'); if (p) $('#bk_dir').value = p; };
$('#bk_open').onclick = () => call('open_backup_folder').catch(() => { });
$('#bk_now').onclick = async () => {
  const b = $('#bk_now'); b.disabled = true; const t = b.textContent; b.textContent = 'Backing up…';
  try {
    const c = bkCfgNow();
    if (BK.cfg && (c.dir !== BK.cfg.dir || c.schedule !== BK.cfg.schedule || c.keep !== BK.cfg.keep)) await call('save_backup_settings', c);
    const r = await call('backup_now');
    toast(`Backup made: ${r.files} files, ${(r.bytes / 1048576).toFixed(1)} MB.${r.removed.length ? ` ${r.removed.length} older backup${r.removed.length > 1 ? 's' : ''} removed.` : ''}`, false, 6000);
  } catch (e) { uiErr(e, 'v216.js:552'); } finally { b.disabled = false; b.textContent = t; }
  loadBackup();
};
$('#st-backup').addEventListener('click', async e => {
  const b = e.target.closest('[data-bkrestore]'); if (!b) return;
  if (!(await confirmDlg('Restore a Backup', `Unpack <b>${esc(b.dataset.bkrestore)}</b> into a new folder next to the backups?<br><br>The live shared folder is not touched. You can then switch this PC to the restored folder.`, 'Restore to a new folder'))) return;
  let r; try { r = await call('restore_backup', b.dataset.bkrestore); } catch (err) { uiErr(err, 'v216.onclick'); return; }
  const go = await dialog('Restored', `<p>The backup is in:</p><p class="mono small">${esc(r.folder)}</p><p>To use it on this PC, switch the main PC to it. Other PCs keep using the live folder until they switch too.</p>`,
    [{ label: 'Not now', value: false }, { label: 'Use it on this PC', cls: 'primary', value: true }]);
  if (!go) return;
  try { await call('set_local', r.folder, S.init.user || ''); } catch (err) { uiErr(err, 'v216.onclick'); return; }
  S.stash = {}; await boot(); toast('Now using the restored folder: ' + r.folder, false, 7000);
});
/* scheduled backups: at start-up and every half hour (the backend decides whether one is due on this PC) */
const bkHere = () => !!document.querySelector('.settabs [data-st="backup"]');      // in Apex the main PC makes the backups by itself
async function bkTick() {
  if (!me() || !bkHere()) return;
  const r = await callRaw('backup_due'); if (!r || !r.ok) return;
  if (r.data.made) toast(`Scheduled backup made (${(r.data.bytes / 1048576).toFixed(1)} MB).`);
  else if (r.data.error && isAdmin()) toast(r.data.error, true);
}
setTimeout(bkTick, 20000); setInterval(bkTick, 30 * 60 * 1000);
/* Home: Admin sees when there has been no backup for a week */
const _loadHome_bk = loadHome;
loadHome = async function (...a) {
  const r = await _loadHome_bk.apply(this, a);
  if (isAdmin() && bkHere()) {
    callRaw('backup_settings').then(x => {
      if (!x || !x.ok || S.view !== 'home') return;
      const last = (x.data.log || [])[0], age = last ? (Date.now() - new Date(last.at).getTime()) / 86400000 : 999;
      $$('#hmAttn .attnchip.bk').forEach(c => c.remove());
      if (age < 7) return;
      const box = $('#hmAttn'); if (!box) return; const okc = box.querySelector('.attnok'); if (okc) okc.remove();
      box.insertAdjacentHTML('beforeend', `<button class="attnchip warn bk" data-hgo="settings:backup">${last ? `No backup for ${Math.floor(age)} days` : 'No backup made yet'}<span class="chev">›</span></button>`);
    });
  }
  helpMaybeTour();
  return r;
};
VIEW_HOOKS.home = loadHome;

/* ================================================================== help */
const HELP = [
  { k: 'start', t: 'Getting started', area: null, body: `
    <p>Apex keeps every quotation, order, purchase, bill and payment of the company on the main PC. All users see the same documents, and each document shows who created and modified it.</p>
    <h4>Navigation</h4>
    <ul><li><b>Sidebar</b> (left): your desk at the top, then the modules: Sales, Projects, Purchase, Billing &amp; Collections, Office, Accounts, Insights, Catalogue and Settings. Click a module, then a group, to see its pages.</li>
    <li><b>Search</b> (top, or <kbd>Ctrl</kbd>+<kbd>K</kbd>): any document number, customer, vendor or page. Older page names work too: <i>PO Register</i> finds Vendor POs.</li>
    <li><b>Home</b>: your pending actions, highest value at risk first, and the measures for your desk. It has two views. <b>Dashboard view</b> shows the business as a map: every figure opens its page. <b>List view</b> shows the same desk as a list. Switch at the top right. Apex remembers the one you choose. Change desk at the top of the sidebar.</li>
    <li><b>My workspace</b>, just under it: everything assigned to you, by due date. See the topic Tasks and follow-ups.</li>
    <li><b>Open</b> (top): documents you have open. A document opened elsewhere by a colleague opens read-only for you.</li></ul>
    <h4>Your role</h4><p>What you can see and do depends on your role (shown under your name, top right). Buttons you cannot use are not shown. Ask Admin if you need more.</p>` },
  { k: 'work', t: 'Tasks and follow-ups', area: null, body: `
    <p>For regular work that belongs to no project. Project tasks are assigned in the plan of the project; both show in <b>My workspace</b>.</p>
    <ol><li><b>Assign</b>: the tick button at the top of any page, or New › Assign a task. On an open quotation, order, PO, bill, receipt, letter, lead or project, the task is linked to that record.</li>
    <li><b>Accept</b>: the assignee accepts the task, or requests a new due date for the assigner to approve or decline.</li>
    <li><b>Submit</b>: when the work is finished, the assignee submits it. All checklist steps must be completed. A follow-up also needs its outcome.</li>
    <li><b>Verify and close</b>: only the person who assigned the task closes it, or returns it for correction. A task you assign to yourself closes directly.</li></ol>
    <h4>Recurring tasks and templates</h4><p>A recurring task is created by Apex daily, weekly, monthly, quarterly, half-yearly or yearly. A template assigns a set of tasks at once, such as for a new employee. Both are in My workspace.</p>
    <h4>Team tasks</h4><p>The Owner, Admin and Project Manager see the tasks of all users under Projects › Team, as a list, board, calendar and KPIs. Others see only the tasks they assigned, are assigned to, or are kept informed of.</p>` },
  { k: 'leads', t: 'Leads', area: 'quote', body: `
    <p>Sales › Pre-sales › Leads &amp; Pipeline records each enquiry before a quotation. The stages are New, Contacted, Qualified, Proposal, Negotiation, Won, Lost and Disqualified.</p>
    <ul><li><b>Next action</b> and its date appear on Home and in My workspace of the lead's owner.</li><li><b>Activities</b> record each call, meeting, site visit, email and note. An entry is not changed afterwards.</li><li><b>Create quotation</b> starts a quotation with the company, contact, GSTIN, service line and site address of the lead, and moves the lead to Proposal.</li><li>A lead that is closed needs a reason. Disqualified leads do not count in the win rate.</li></ul>` },
  { k: 'projects', t: 'Projects', area: null, body: `
    <p>There are three types of project. <b>Against Sales Order</b> is created when the sales order is saved. <b>Sales Order Awaited</b> starts before the customer's order: use New project, then Create sales order or Link sales order when the order is received. <b>Internal</b> is for the Company's own work.</p>
    <ul><li><b>Plan</b>: tasks as a list, board or Gantt chart, with the expected handover calculated from progress.</li><li><b>Material</b>: what is required, the latest order date, and stock at site.</li><li><b>Progress</b> and <b>Site</b>: quantities measured, daily site reports and snags.</li><li><b>Variation orders</b>: additional work, approved internally and then accepted by the customer in writing.</li><li><b>Financials</b>: value, cost, billing and retention, for roles that may see prices.</li></ul>` },
  { k: 'o2c', t: 'Quotation to payment received', area: 'quote', body: `
    <ol><li><b>Quotation</b> (Sales › Quotations): add lines or import the customer's BoQ from Excel. Below the {{margin}} minimum margin it needs approval before it is sent.</li>
    <li><b>Sales order</b>: on receipt of the customer's PO, mark the quotation <i>Won</i> and create the order from it. Enter the customer's PO number and attach their PO.</li>
    <li><b>Buy</b> what the order needs (see the next topic).</li>
    <li><b>Bill</b> (Billing &amp; Collections): proforma for an advance, tax invoice or RA bill from the order. Check it, then issue it: that gives the number and posts it to the accounts.</li>
    <li><b>Payment received</b>: record it against the bills; TDS per bill. Receivables &amp; Ageing shows the outstanding balances by customer.</li></ol>` },
  { k: 'p2p', t: 'Buying and paying vendors', area: 'vq', body: `
    <ol><li><b>RFQ</b> (Purchase › Vendor RFQs &amp; Quotes): ask vendors for prices for an order's lines; enter their quotes and compare.</li>
    <li><b>Vendor PO</b>: from the order or the chosen quote. From {{po}}, or leaving less than {{po_margin}} margin, it needs approval before it is issued.</li>
    <li><b>Delivery</b>: record what arrives in a Goods Received Note; the PO status is updated to Partly delivered or Delivered automatically.</li>
    <li><b>Vendor bill</b> (Purchase › Payables › Vendor Bills): on receipt of the vendor's tax invoice, book it against the PO. Apex checks it against the PO and the delivery (three-way match).</li>
    <li><b>Payment to the vendor</b>: record it against the booked bills, with TDS. From {{vpay}} it needs approval before it is marked paid.</li></ol>
    <p><b>Purchase Overview</b> (Purchase) shows what is at each step, from <i>to be purchased</i> to <i>billed, payable</i>, oldest first.</p>` },
  { k: 'subcon', t: 'Subcontractors', area: 'po', body: `
    <ol><li><b>Work order</b>: open the project, then Subcontractors, New work order. The work of the sales order that is on no work order is filled in. Select the subcontractor, the type of work and the retention, and enter the rates. Save, then mark it Issued.</li>
    <li><b>Measurement</b>: Record measurement on the work order, enter the quantity completed on each item, and record it.</li>
    <li><b>RA bill</b>: Enter RA bill on receipt of the subcontractor's tax invoice. The unbilled measured work is filled in, and the retention is held. Then Book bill.</li>
    <li><b>Payment</b>: Pay this bill, with TDS. The retention held is not offered for payment.</li>
    <li><b>Retention</b>: open the bill and use Release retention when it is due. The amount released is then paid like the rest of the bill.</li></ol>` },
  { k: 'expenses', t: 'Site expenses', area: null, body: `
    <p>For travel, freight, hire and other small costs that have no vendor bill. Open the project, then Expenses. Enter the amount, purpose and who paid, and add a photo or PDF of the bill.</p>
    <ul><li>Paid by an <b>employee</b>: a second person approves it (from the limit in Settings › Rules &amp; Limits, only the Owner or an Admin), it is posted to the project, and the accountant records the reimbursement under Projects › Site expenses.</li><li>Paid from <b>cash or bank</b>: it is posted at once, or after approval from {{vpay}}.</li></ul>` },
  { k: 'payables', t: 'Vendor bills and payments', area: 'vbill', body: `
    <h4>Booking a vendor's bill</h4>
    <ol><li>Vendor Bills › <b>From vendor PO</b>, select the PO. The vendor, unbilled balance on the PO and credit days come from the PO.</li>
    <li>Enter the vendor's invoice number and date, and correct the taxable value and GST to match the invoice. Attach the invoice (scan or PDF).</li>
    <li><b>Save</b>, then <b>Book bill</b>. The due date is the invoice date plus the credit days.</li></ol>
    <h4>Three-way match</h4><p>A bill matches when the PO is received (partly delivered, delivered or closed), the bill is not more than the unbilled balance on the PO ({{tol}} or ₹ 100 allowed), and the vendor is the PO's vendor. A bill that does not match, or has no PO, requires approval before it can be booked. The same vendor invoice number cannot be entered twice.</p>
    <h4>Paying</h4><ol><li>From the bill: <b>Pay this bill</b>, or Payments to Vendors › <b>New payment to a vendor</b> and choose the vendor.</li>
    <li>Enter the amount, mode and UTR / cheque number. Set it against the bills (TDS per bill), or click <b>Settle oldest first</b>. Anything not against a bill is an advance to the vendor.</li>
    <li><b>Save</b>, then <b>Mark paid</b>. From {{vpay}} an approver must approve it first; the person who records a payment cannot approve it.</li></ol>
    <h4>Disputes and mistakes</h4><p><b>Dispute</b> stops a bill being offered for payment until the problem is settled (short supply, rate difference); <b>Dispute settled</b> makes it payable again. A booked bill's amounts cannot change: cancel it (with the reason) and book it again. A paid payment is put right by cancelling it; its bills become due again.</p>
    <p>Reports: <b>Payables &amp; Ageing</b> (trade payables, by days overdue) and <b>Payments to Vendors Report</b>.</p>` },
  { k: 'statuses', t: 'Statuses and approvals', area: null, body: `
    <p>Every document has one status, and the status menu offers only the next steps. Point at any status chip to see what it means, or open the full list from a register's status filter.</p>
    <h4>Approval rules</h4><ul><li>Quotations below the minimum margin ({{margin}}), or any line sold below cost</li><li>Sales orders from {{so}}</li><li>Vendor POs from {{po}}, or leaving less than {{po_margin}} margin</li><li>Every credit note</li><li>Vendor bills that do not match their PO and delivery</li><li>Payments to vendors from {{vpay}}</li></ul>
    <p>Approvers see what waits for them on Home, in My Workspace and in Insights › Approvals. No user can approve their own document. Changing the amounts after approval requires fresh approval. Admin sets the limits in Settings › Rules &amp; Limits.</p>` },
  { k: 'issue', t: 'Issuing a bill', area: 'invoice', body: `
    <p>Tax invoices, RA bills and credit notes start as drafts with no number. <b>Issue</b> checks the bill, gives it the next number, posts it to the accounts under its service line, and locks it. Later corrections require a credit note.</p>
    <p>Customer receipts, vendor bills booked and payments to vendors are also posted to the accounts automatically. <b>Accounts</b> shows every entry with a link back to its document. <b>Bills Pending Issue</b> (Billing &amp; Collections › Collections) lists the drafts pending issue.</p>` },
  { k: 'insights', t: 'Dashboards and reports', area: null, body: `
    <ul><li><b>Business Overview</b> (Insights): this year's figures, measures for each step, what is overdue.</li>
    <li><b>Analytics</b>: sales, billing &amp; collections and purchase charts. Point at a bar for its figure; <b>Table</b> shows every number; click a chart to open its report.</li>
    <li><b>Reports</b>: every report can be filtered by dates, company and party, and saved to Excel or CSV. Click a row to open its document.</li>
    <li><b>Open Exceptions</b>: low margin, overdue payments, delivered but not billed, vendor bills overdue.</li></ul>` },
  { k: 'backup', t: 'Backups', area: 'admin', body: `
    <p>The main PC makes a backup automatically every day, of the projects, the accounts and every document. Settings › <b>Backups And Error Log</b> shows them, makes one now, and has the steps to restore one. Keep a copy outside the main PC as well, such as on a USB drive stored off-site.</p>` },
  { k: 'keys', t: 'Keyboard shortcuts', area: null, body: `
    <table class="kv"><tr><td><kbd>Ctrl</kbd>+<kbd>K</kbd></td><td>Search documents, customers, pages and actions</td></tr><tr><td><kbd>Ctrl</kbd>+<kbd>S</kbd></td><td>Save the open document</td></tr>
    <tr><td><kbd>F1</kbd></td><td>This help</td></tr><tr><td><kbd>Esc</kbd></td><td>Close a menu or dialog</td></tr></table>` },
  { k: 'safe', t: 'Working safely together', area: null, body: `
    <ul><li>Every save is verified: if a colleague saved the same document after you opened it, Apex displays a message instead of overwriting their work.</li>
    <li>A document open with another user shows the user's name, and opens read-only for you; you can still save its PDF.</li>
    <li>Issued documents keep their number. Errors are corrected by cancelling with a reason, not by deleting.</li>
    <li>Everything you save, issue, approve or cancel is in the audit log with your name, time and PC.</li>
    <li>Apex signs you out after some time without use. Your password opens it again.</li></ul>` },
];
const HLP = { cur: 'start' };
/* the limits are set under Settings, so the help shows them as they are now */
const helpLimit = { margin: a => `${Number(a.appr_quote_margin_pct ?? 15)}%`, po_margin: a => `${Number(a.min_margin_pct ?? 15)}%`, so: a => `₹ ${Number(a.appr_so_value ?? 2500000).toLocaleString('en-IN')}`, po: a => `₹ ${Number(a.appr_po_value ?? 500000).toLocaleString('en-IN')}`, vpay: a => `₹ ${Number(a.appr_vpay_value ?? 100000).toLocaleString('en-IN')}`, tol: a => `${Number(a.appr_vbill_tol_pct ?? 1)}%` };
const helpText = b => b.replace(/\{\{(\w+)\}\}/g, (_, k) => helpLimit[k]((S.init || {}).app || {}));
function helpTopics() { return HELP.filter(h => !h.area || (h.area === 'admin' ? isAdmin() : can(h.area))); }
function helpOpen(k) {
  if (k) HLP.cur = k;
  const u = me();
  $('#hlpSub').textContent = u ? `Signed in as ${u.name} · ${u.role_label}. Topics for your role.` : '';
  helpPaint();
}
function helpPaint() {
  const q = $('#hlpSearch').value.trim().toLowerCase();
  const list = helpTopics().filter(h => !q || (h.t + ' ' + helpText(h.body).replace(/<[^>]+>/g, ' ')).toLowerCase().includes(q));
  if (!list.some(h => h.k === HLP.cur) && list.length) HLP.cur = list[0].k;
  $('#hlpNav').innerHTML = list.map(h => `<button class="pg${h.k === HLP.cur ? ' active' : ''}" data-hlp="${h.k}" aria-current="${h.k === HLP.cur}">${esc(h.t)}</button>`).join('') || '<p class="small muted" style="padding:8px">No results found.</p>';
  const h = list.find(x => x.k === HLP.cur);
  $('#hlpBody').innerHTML = h ? `<h3>${esc(h.t)}</h3>${helpText(h.body)}` : '';
}
$('#hlpNav').addEventListener('click', e => { const b = e.target.closest('[data-hlp]'); if (!b) return; HLP.cur = b.dataset.hlp; helpPaint(); $('#hlpBody').focus(); });
$('#hlpSearch').addEventListener('input', helpPaint);
$('#hlpTour').onclick = () => tourStart();
$('#helpBtn').onclick = () => goTab('help');
document.addEventListener('keydown', e => { if (e.key === 'F1') { e.preventDefault(); if (me() && $('#signin').classList.contains('hidden')) goTab('help'); } });
/* Ctrl+S saves in every editor, not only quotations / orders / bills: RA bills, payments received, vendor bills, payments to vendors */
document.addEventListener('keydown', e => {
  if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 's' || S.view === 'editor' || !$('#dlg').classList.contains('hidden')) return;
  const btn = { raedit: '#raSave', rcedit: '#rcSave', vbedit: '#vbBtns [data-vbb="save"]', vpedit: '#vpBtns [data-vpb="save"]', dcedit: '#dcSave', miredit: '#miSave', grnedit: '#grSave', dnedit: '#dnSave', project: '#pjSave' }[S.view];
  if (!btn) return;
  e.preventDefault();
  const b = $(btn);
  if (!b || b.disabled || b.offsetParent === null || b.classList.contains('noperm')) return toast('This document is read only');
  b.click();
});

/* ---- the first-run tour: five short steps that point at the real screen */
const TOUR = [
  { sel: '#rail', t: 'Modules', b: 'Sales, Projects, Purchase, Billing & Collections, Office, Accounts, Insights, Catalogue and Settings, as your role allows. Click one, then a group, to see its pages.' },
  { sel: '#navSearchBtn', t: 'Search anything', b: 'Enter a document number, customer, vendor or page name. Ctrl+K opens it from anywhere.' },
  { sel: '#hmAttn', t: 'Requires attention', b: 'Items overdue, pending your approval or outside the limits. Click a chip to open the list.' },
  { sel: '#hmMods', t: 'Your work', b: 'One card per module: the key figures, quick actions and the pages you use most. You only see what your role allows.' },
  { sel: '.axseg', t: 'Two views of your desk', b: 'Dashboard view shows the business as a map. List view shows pending actions as a list. Apex remembers the one you choose.' },
  { sel: '#helpBtn', t: 'Help is here', b: 'Step-by-step guides for each process, from quotation to payment and from RFQ to paying the vendor. F1 opens it too.' },
];
const TR = { i: 0 };
function tourStart() { if (S.view !== 'home') { goTab('home').then(() => setTimeout(() => tourShow(0), 300)); return; } tourShow(0); }
function tourEnd(seen = true) {
  const was = !!$('.tourpop'); $$('.tourpop,.tourhole').forEach(x => x.remove()); document.removeEventListener('keydown', tourKey, true);
  if (was && seen && me()) { callRaw('help_seen').catch(() => { }); me().help_seen = S.init.version; }
}
function tourKey(e) { if (!e.target.closest || !e.target.closest('.tourpop')) return; if (e.key === 'Escape') { e.stopPropagation(); tourEnd(); } else if (e.key === 'ArrowRight' || e.key === 'Enter') { e.preventDefault(); tourShow(TR.i + 1); } else if (e.key === 'ArrowLeft') tourShow(TR.i - 1); }
function tourShow(i) {
  $$('.tourpop,.tourhole').forEach(x => x.remove());
  const steps = TOUR.filter(s => { const el = $(s.sel); return el && el.getClientRects().length > 0; });
  if (i < 0) i = 0;
  if (i >= steps.length) return tourEnd();
  TR.i = i; const s = steps[i], el = $(s.sel); el.scrollIntoView({ block: 'nearest' });
  const r = el.getBoundingClientRect();
  document.body.insertAdjacentHTML('beforeend', `<div class="tourhole" style="left:${r.left - 6}px;top:${r.top - 6}px;width:${r.width + 12}px;height:${r.height + 12}px"></div>
    <div class="tourpop" role="dialog" aria-modal="true" aria-labelledby="tourT"><div class="small muted">${i + 1} of ${steps.length}</div><h3 id="tourT">${esc(s.t)}</h3><p>${esc(s.b)}</p>
    <div class="row" style="gap:8px;justify-content:flex-end"><button class="btn ghost" data-tour="end">Skip</button>${i ? '<button class="btn" data-tour="back">Back</button>' : ''}<button class="btn primary" data-tour="next">${i === steps.length - 1 ? 'Done' : 'Next'}</button></div></div>`);
  const p = $('.tourpop'), pr = p.getBoundingClientRect();
  let top = r.bottom + 12, left = Math.min(Math.max(12, r.left), innerWidth - pr.width - 12);
  if (top + pr.height > innerHeight - 12) top = Math.max(12, r.top - pr.height - 12);
  if (r.width < 120 && r.height > 200) { left = r.right + 12; top = Math.min(r.top + 40, innerHeight - pr.height - 12); }   // the rail: beside it
  p.style.left = left + 'px'; p.style.top = top + 'px';
  p.querySelector('[data-tour="next"]').focus();
  document.removeEventListener('keydown', tourKey, true); document.addEventListener('keydown', tourKey, true);
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-tour]'); if (!b) return;
  const a = b.dataset.tour; if (a === 'end') tourEnd(); else if (a === 'next') tourShow(TR.i + 1); else tourShow(TR.i - 1);
});
/* the tour stays on My desk: moving to another page, signing out or locking closes it (it shows again next time) */
onHook('nav:rendered', () => { if ($('.tourpop') && (S.view !== 'home' || !me())) tourEnd(false); });
new MutationObserver(() => { if ($('.tourpop') && !$('#signin').classList.contains('hidden')) tourEnd(false); }).observe($('#signin'), { attributes: true, attributeFilter: ['class'] });
function helpMaybeTour() {
  const u = me(); if (!u || u.help_seen || TR.started === u.id) return;
  TR.started = u.id; setTimeout(() => { if (S.view === 'home' && me() && $('#dlg').classList.contains('hidden') && $('#signin').classList.contains('hidden')) tourShow(0); }, 900);
}
