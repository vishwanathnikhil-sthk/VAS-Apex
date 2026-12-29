/* Apex v4.4: serial numbers, tenders & bank guarantees, vendor debit notes, leads & pipeline, project cost */

(() => {
  const sales = NAV3.find(m => m.g === 'sales');
  sales.cats.unshift({ c: 'Leads & Tenders', d: 'Pipeline before the quotation, tenders, EMDs, bank guarantees', pages: [['Leads & Pipeline', 'leads'], ['Tenders & Bank Guarantees', 'tenders']] });
  const so = sales.cats.find(c => c.c === 'Sales Orders'); if (so) so.pages.push(['Project Cost Sheets', 'projects']);
  const pur = NAV3.find(m => m.g === 'purchase');
  const pay = pur.cats.find(c => c.c === 'Payables'); if (pay) pay.pages.splice(1, 0, ['Debit Notes to Vendors', 'dns']);
  const poc = pur.cats.find(c => c.c === 'Vendor POs'); if (poc) poc.pages.push(['Serial Numbers', 'serials']);
  DOC_TABS.push(['dnedit', 'Debit Note', 'purchase'], ['project', 'Project Cost Sheet', 'sales']);
  const hs = HOME_MODULES.find(m => m.key === 'sales'); if (hs) hs.links.unshift(['Leads & Pipeline', 'leads'], ['Tenders & Bank Guarantees', 'tenders']);
  const hp = HOME_MODULES.find(m => m.key === 'purchase'); if (hp) hp.links.push(['Debit Notes to Vendors', 'dns'], ['Serial Numbers', 'serials']);
  if (typeof GROUPS !== 'undefined') {
    if (GROUPS.sales) GROUPS.sales.push(['leads', 'Leads & Pipeline'], ['tenders', 'Tenders & Bank Guarantees'], ['projects', 'Project Cost Sheets']);
    if (GROUPS.purchase) GROUPS.purchase.push(['dns', 'Debit Notes to Vendors'], ['serials', 'Serial Numbers']);
  }
})();
document.addEventListener('DOMContentLoaded', () => {
  const _ta = tabArea;
  tabArea = function (t) {
    const b = t.split(':')[0];
    if (b === 'leads' || b === 'tenders') return 'quote';
    if (b === 'dns' || b === 'dnedit') return 'vbill';
    if (b === 'serials' || b === 'projects' || b === 'project') return 'so';
    return _ta(t);
  };
});
const V44 = { ld: null, td: null, dn: null, pj: null, sn: null };
const d44 = v => (v ? dfmt(String(v).slice(0, 10)) : '—');
const opt44 = (list, cur) => list.map(x => `<option${x === cur ? ' selected' : ''}>${esc(x)}</option>`).join('');
const flags44 = fl => (fl || []).map(([k, t]) => `<span class="chip ${k === 'bad' ? 'v44bad' : 'v44warn'}">${esc(t)}</span>`).join(' ');
const kpi44 = (rows) => rows.map(([l, v, hot]) => `<div class="kpi${hot ? ' hot' : ''}"><div class="v">${esc(String(v))}</div><div class="l">${esc(l)}</div></div>`).join('');
const f44 = (label, id, val, extra = '', cls = 'span2', type = 'text') => `<label class="f ${cls}">${esc(label)}<input type="${type}" id="${id}" value="${esc(val ?? '')}" ${extra}></label>`;
const s44 = (label, id, list, cur, cls = 'span2') => `<label class="f ${cls}">${esc(label)}<select id="${id}">${opt44(list, cur)}</select></label>`;
const t44 = (label, id, val, cls = 'span6', rows = 2) => `<label class="f ${cls}">${esc(label)}<textarea id="${id}" rows="${rows}">${esc(val ?? '')}</textarea></label>`;
const val44 = id => { const e = document.getElementById(id); return e ? e.value : ''; };

/* ================================================================== TENDERS AND BANK GUARANTEES */
VIEW_HOOKS.tenders = loadTenders;
async function loadTenders() {
  try { V44.td = await call('list_tenders'); } catch (e) { uiErr(e, 'v44.loadTenders'); return; }
  const s = V44.td.summary, open = V44.td.rows.filter(r => ['Preparing', 'Submitted', 'Technical opened', 'Financial opened'].includes(r.status));
  $('#tdKpis').innerHTML = kpi44([['Tenders open', open.length], ['Bids due in 7 days', open.filter(r => (r.flags || []).some(f => /Bid due/.test(f[1]))).length],
    ['EMDs outstanding (₹)', money(s.emd_out_amount)], ['EMD refunds overdue', s.emd_refund_overdue, s.emd_refund_overdue > 0],
    ...(V44.td.can_bg ? [['Active BGs (₹)', money(s.live_amount)], ['Margin money with banks (₹)', money(s.margin_locked)], ['BGs expiring in 30 days', s.expiring_30, s.expiring_30 > 0]] : [])]);
  $('#bgCard').classList.toggle('hidden', !V44.td.can_bg);
  renderTenders();
}
function renderTenders() {
  const q = $('#tdSearch').value.toLowerCase(), all = $('#tdShow').value === '*';
  const rows = V44.td.rows.filter(r => (all || ['Preparing', 'Submitted', 'Technical opened', 'Financial opened'].includes(r.status) || ['Paid', 'Refund due', 'Payable'].includes(r.emd_status))
    && (!q || [r.doc_no, r.title, r.nit_no, r.organisation, r.owner].join(' ').toLowerCase().includes(q)));
  $('#tdTable tbody').innerHTML = rows.map(r => `<tr class="rowlink" data-td="${esc(r.id)}"><td class="qno">${esc(r.doc_no)}<div class="small muted">${esc(r.nit_no)}</div></td><td>${esc(r.title)}</td><td class="small">${esc(r.organisation)}</td>
    <td class="small nowrap">${d44(r.bid_due)} ${esc(r.bid_time || '')}</td><td class="num">${money(r.est_value)}</td><td class="num">${money(r.emd_amount)}</td><td class="small">${esc(r.emd_status)}${r.emd_mode && r.emd_mode !== 'None' ? `<div class="muted">${esc(r.emd_mode)}</div>` : ''}</td>
    <td>${v4chip(r.status)}</td><td>${flags44(r.flags)}</td></tr>`).join('');
  $('#tdEmpty').classList.toggle('hidden', !!rows.length);
  $('#bgTable tbody').innerHTML = (V44.td.bgs || []).map(g => `<tr class="rowlink" data-bg="${esc(g.id)}"><td class="qno">${esc(g.bg_no || '(requested)')}</td><td class="small">${esc(g.kind)}</td><td class="small">${esc(g.bank)}</td><td class="small">${esc(g.beneficiary)}</td>
    <td class="small">${esc([g.so_no, g.tender_no].filter(Boolean).join(' · '))}</td><td class="num">${money(g.amount)}</td><td class="small nowrap">${d44(g.expiry)}${g.extensions ? ` <span class="muted">(ext. ${g.extensions})</span>` : ''}</td><td class="small nowrap">${d44(g.claim_until)}</td><td>${v4chip(g.status)}</td><td>${flags44(g.flags)}</td></tr>`).join('');
  $('#bgEmpty').classList.toggle('hidden', !!(V44.td.bgs || []).length);
  if (typeof applyPerms === 'function') applyPerms();
}
$('#tdSearch').addEventListener('input', renderTenders); $('#tdShow').addEventListener('change', renderTenders);
$('#tdNew').onclick = () => tenderDialog({ status: 'Preparing', portal: 'CPPP', emd_mode: 'Online', owner: me().name });
$('#bgNew').onclick = () => bgDialog({ kind: 'Performance', status: 'Live' });
$('#tdTable').addEventListener('click', async e => { const tr = e.target.closest('tr[data-td]'); if (!tr) return; const r = await api('get_tender', tr.dataset.td); if (!r.ok) return toast(r.error, true); tenderDialog(r.data); });
$('#bgTable').addEventListener('click', async e => { const tr = e.target.closest('tr[data-bg]'); if (!tr) return; const r = await api('get_bg', tr.dataset.bg); if (!r.ok) return toast(r.error, true); bgDialog(r.data); });
async function tenderDialog(t) {
  if (!V44.td) await loadTenders();
  if (!V44.td) return;
  const L = V44.td.lists, edit = can('quote', 'E');
  const html = `<div class="grid g6">
    ${f44('Title', 't_title', t.title, '', 'span4')}${f44('NIT / bid no.', 't_nit', t.nit_no)}
    ${f44('Organisation', 't_org', t.organisation, '', 'span3')}${f44('Department / office', 't_dept', t.department, '', 'span3')}
    ${s44('Portal', 't_portal', L.portal, t.portal)}${f44('Published on', 't_pub', t.published, '', 'span2', 'date')}${f44('Pre-bid meeting', 't_pre', t.prebid, '', 'span2', 'date')}
    ${f44('Bid due date', 't_due', t.bid_due, '', 'span2', 'date')}${f44('Time', 't_time', t.bid_time, 'placeholder="15:00"', 'span1')}${f44('Estimated value (₹)', 't_est', t.est_value, 'inputmode="decimal"', 'span3')}
    ${f44('Tender fee (₹)', 't_fee', t.tender_fee, 'inputmode="decimal"')}${f44('EMD (₹)', 't_emd', t.emd_amount, 'inputmode="decimal"')}${s44('EMD form', 't_emdm', L.emd_mode, t.emd_mode)}
    ${s44('EMD status', 't_emds', L.emd_status, t.emd_status)}${f44('EMD ref (DD / BG / UTR)', 't_emdr', t.emd_ref)}${f44('EMD paid on', 't_emdp', t.emd_paid_on, '', 'span2', 'date')}
    ${f44('EMD refund due', 't_emdd', t.emd_refund_due, '', 'span2', 'date')}${f44('EMD refunded on', 't_emdo', t.emd_refunded_on, '', 'span2', 'date')}${s44('Status', 't_status', L.status, t.status)}
    ${f44('Our bid (₹)', 't_bid', t.our_bid, 'inputmode="decimal"')}${f44('L1 value (₹)', 't_l1', t.l1_value, 'inputmode="decimal"')}${f44('Result / lost reason', 't_lost', t.lost_reason)}
    ${t44('Notes', 't_notes', t.notes)}</div>`;
  const read = () => ({ ...t, title: val44('t_title'), nit_no: val44('t_nit'), organisation: val44('t_org'), department: val44('t_dept'), portal: val44('t_portal'),
    published: val44('t_pub'), prebid: val44('t_pre'), bid_due: val44('t_due'), bid_time: val44('t_time'), est_value: val44('t_est'), tender_fee: val44('t_fee'),
    emd_amount: val44('t_emd'), emd_mode: val44('t_emdm'), emd_status: val44('t_emds'), emd_ref: val44('t_emdr'), emd_paid_on: val44('t_emdp'),
    emd_refund_due: val44('t_emdd'), emd_refunded_on: val44('t_emdo'), status: val44('t_status'), our_bid: val44('t_bid'), l1_value: val44('t_l1'),
    lost_reason: val44('t_lost'), notes: val44('t_notes') });
  const btns = [{ label: 'Close', value: null }];
  if (edit && t.id && !t.quote_id) btns.push({ label: 'Create quotation', value: () => ({ act: 'quote', t: read() }) });
  if (edit && t.id && t.quote_id) btns.push({ label: 'Open quotation', value: () => ({ act: 'openq' }) });
  if (edit) btns.push({ label: 'Save', cls: 'primary', value: () => ({ act: 'save', t: read() }) });
  const res = await dialog(t.doc_no ? `Tender ${t.doc_no}` : 'New tender', html, btns, { wide: true });
  if (!res) return;
  if (res.act === 'openq') return openAny('quote', t.quote_id);
  const r = await api('save_tender', res.t, res.t.version ?? null);
  if (!r.ok) { toast(r.error, true, 7000); return tenderDialog(res.t); }
  if (res.act === 'quote') { const q = await api('tender_to_quote', r.data.id, ''); if (!q.ok) return toast(q.error, true); toast(`Quotation ${q.data.quote_no} started for the tender`); return openAny('quote', q.data.quote_id); }
  toast(`Tender ${r.data.doc_no} saved`); loadTenders();
}
async function bgDialog(g) {
  if (!V44.td) await loadTenders();
  if (!V44.td) return;
  const L = V44.td.lists, edit = can('receipt', 'I');
  const html = `<div class="grid g6">
    ${s44('Type', 'g_kind', L.bg_kind, g.kind)}${f44('Bank', 'g_bank', g.bank)}${f44('Branch', 'g_branch', g.branch)}
    ${f44('BG no.', 'g_no', g.bg_no)}${f44('Amount (₹)', 'g_amt', g.amount, 'inputmode="decimal"')}${s44('Status', 'g_status', L.bg_status, g.status)}
    ${f44('Beneficiary', 'g_ben', g.beneficiary, '', 'span3')}${f44('Sales order', 'g_so', g.so_no, 'placeholder="VA/SO/…"', 'span1')}${f44('Tender / NIT', 'g_td', g.tender_no)}
    ${f44('Issued on', 'g_iss', g.issued_on, '', 'span2', 'date')}${f44('Expiry', 'g_exp', g.expiry, '', 'span2', 'date')}${f44('Claim period ends', 'g_claim', g.claim_until, '', 'span2', 'date')}
    ${f44('Release expected on', 'g_rel', g.release_due, 'title="e.g. end of the defects liability period"', 'span2', 'date')}${f44('Released on', 'g_reld', g.released_on, '', 'span2', 'date')}${f44('Margin money with the bank (₹)', 'g_margin', g.margin_amount, 'inputmode="decimal"')}
    ${f44('Bank charges (₹)', 'g_chg', g.charges, 'inputmode="decimal"')}${f44('Purpose', 'g_purpose', g.purpose, '', 'span4')}
    ${t44('Notes', 'g_notes', g.notes)}</div>
    ${(g.extensions || []).length ? `<p class="small muted">Extensions: ${g.extensions.map(x => `${d44(x.from)} → ${d44(x.to)} (${esc(x.by)}, ${d44(x.on)})`).join(' · ')}</p>` : ''}`;
  const read = () => ({ ...g, kind: val44('g_kind'), bank: val44('g_bank'), branch: val44('g_branch'), bg_no: val44('g_no'), amount: val44('g_amt'), status: val44('g_status'),
    beneficiary: val44('g_ben'), so_no: val44('g_so'), tender_no: val44('g_td'), issued_on: val44('g_iss'), expiry: val44('g_exp'), claim_until: val44('g_claim'),
    release_due: val44('g_rel'), released_on: val44('g_reld'), margin_amount: val44('g_margin'), charges: val44('g_chg'), purpose: val44('g_purpose'), notes: val44('g_notes') });
  const btns = [{ label: 'Close', value: null }];
  if (edit && g.id && g.status === 'Requested') btns.push({ label: 'Delete', cls: 'ghost danger', value: () => ({ act: 'del' }) });
  if (edit && g.id && g.status === 'Live') btns.push({ label: 'Extend…', value: () => ({ act: 'ext' }) });
  if (edit) btns.push({ label: 'Save', cls: 'primary', value: () => ({ act: 'save', g: read() }) });
  const res = await dialog(g.bg_no ? `Bank guarantee ${g.bg_no}` : 'New bank guarantee', html, btns, { wide: true });
  if (!res) return;
  if (res.act === 'del') { const r = await api('delete_bg', g.id); if (!r.ok) return toast(r.error, true); return loadTenders(); }
  if (res.act === 'ext') {
    const x = await dialog('Extend bank guarantee', `<div class="grid g2">${f44('New expiry', 'x_exp', '', '', '', 'date')}${f44('New claim period end', 'x_claim', '', '', '', 'date')}</div>${f44('Note', 'x_note', '', 'placeholder="e.g. extended for the defects liability period"', '')}`,
      [{ label: 'Cancel', value: null }, { label: 'Extend', cls: 'primary', value: () => ({ e: val44('x_exp'), c: val44('x_claim'), n: val44('x_note') }) }]);
    if (!x) return; const r = await api('extend_bg', g.id, x.e, x.c, x.n); if (!r.ok) return toast(r.error, true, 7000); toast(`Extended to ${d44(r.data.expiry)}`); return loadTenders();
  }
  const r = await api('save_bg', res.g, res.g.version ?? null);
  if (!r.ok) { toast(r.error, true, 7000); return bgDialog(res.g); }
  toast('Bank guarantee saved'); loadTenders();
}

/* ================================================================== DEBIT NOTES TO VENDORS */
VIEW_HOOKS.dns = loadDns;
async function loadDns() { try { V44.dnRows = await call('list_debit_notes'); } catch (e) { uiErr(e, 'v44.loadDns'); V44.dnRows = V44.dnRows || []; } renderDns(); }
function renderDns() {
  const q = $('#dnSearch').value.toLowerCase();
  const rows = V44.dnRows.filter(r => !q || [r.doc_no, r.vendor, r.inv_no, r.po_no, r.bill_no, r.so_no].join(' ').toLowerCase().includes(q));
  $('#dnTable tbody').innerHTML = rows.map(r => `<tr class="rowlink" data-dn="${esc(r.id)}"><td class="qno">${esc(r.doc_no)}</td><td>${d44(r.date)}</td><td>${esc(r.vendor)}</td><td class="small">${esc(r.inv_no)}<div class="muted">${esc(r.bill_no)}</div></td><td class="small">${esc(r.po_no)}</td>
    <td class="small">${esc(r.reason)}${r.serials ? ` · ${r.serials} serial${r.serials > 1 ? 's' : ''}` : ''}</td><td class="num">${money(r.total)}</td><td>${v4chip(r.status)}</td><td><button class="btn sm ghost" data-dnpdf="${esc(r.id)}">PDF</button></td></tr>`).join('');
  $('#dnEmpty').classList.toggle('hidden', !!rows.length);
  if (typeof applyPerms === 'function') applyPerms();
}
$('#dnSearch').addEventListener('input', renderDns);
$('#dnTable').addEventListener('click', e => {
  const p = e.target.closest('[data-dnpdf]'); if (p) { e.stopPropagation(); return v4pdf('export_debit_note_pdf', p.dataset.dnpdf); }
  const tr = e.target.closest('tr[data-dn]'); if (tr) openDn(tr.dataset.dn);
});
$('#dnNew').onclick = async () => {
  let bills; try { bills = await call('debit_note_bills'); } catch (e) { uiErr(e, 'v44.onclick'); return; }
  if (!bills.length) return toast('There is no booked vendor bill to raise a debit note against.', true, 6000);
  const v = await dialog('Debit note against which vendor bill?', `<label class="f">Vendor bill<input type="text" id="dnPickQ" placeholder="Type to filter: vendor, invoice no., PO"></label><select id="dnPick" size="10" style="width:100%;margin-top:6px">${bills.map(b => `<option value="${esc(b.id)}">${esc(b.vendor)} · invoice ${esc(b.inv_no)} (${d44(b.inv_date)}) · PO ${esc(b.po_no || '—')} · ₹ ${money(b.total)} · payable ₹ ${money(b.balance)}</option>`).join('')}</select>`,
    [{ label: 'Cancel', value: null }, { label: 'Next', cls: 'primary', value: () => val44('dnPick') }], { wide: true });
  if (!v) return;
  const n = await api('new_debit_note', v); if (!n.ok) return toast(n.error, true);
  V44.dn = n.data; V44.dnDirty = true; v4show('dnedit'); paintDn();
};
document.addEventListener('input', e => { if (e.target.id === 'dnPickQ') { const q = e.target.value.toLowerCase(); $$('#dnPick option').forEach(o => { o.hidden = !!q && !o.textContent.toLowerCase().includes(q); }); } });
async function openDn(id) { const r = await api('get_debit_note', id); if (!r.ok) return toast(r.error, true); V44.dn = r.data; V44.dnDirty = false; v4show('dnedit'); paintDn(); }
function paintDn() {
  const n = V44.dn, ed = (n.status || 'Draft') === 'Draft' && can('vbill', 'E');
  $('#dnTitle').textContent = n.doc_no || (n.id ? 'Debit note (draft)' : 'New debit note'); $('#dnChip').innerHTML = v4chip(n.status);
  $('#dnHead').innerHTML = `<div class="f span2"><span class="small muted">Vendor</span><b>${esc((n.vendor || {}).name || '')}</b></div><div class="f span2"><span class="small muted">Against invoice</span><b>${esc(n.inv_no || '')}</b> <span class="small">${d44(n.inv_date)} · ${esc(n.bill_no || '')}</span></div>
    <div class="f span2"><span class="small muted">PO / order</span>${esc([n.po_no, n.so_no].filter(Boolean).join(' · ') || '—')}</div>
    ${s44('Reason', 'dn_reason', ['Goods returned', 'Rate difference', 'Short supply', 'Damaged / rejected', 'Other'], n.reason)}${f44('Date', 'dn_date', n.date, '', 'span2', 'date')}${f44('Notes (printed)', 'dn_notes', n.notes)}`;
  $$('#dnHead input, #dnHead select').forEach(el => { el.disabled = !ed; });
  $('#dnLines tbody').innerHTML = (n.items || []).map((it, i) => {
    const tx = qn(it.qty) * qn(it.rate);
    return `<tr><td>${i + 1}</td><td>${ed ? `<input type="text" data-dnl="${i}" data-k="desc" value="${esc(it.desc)}">` : esc(it.desc)}<div class="small muted">${esc([it.make, it.model].filter(Boolean).join(' / '))}</div></td>
    <td class="num">${ed ? `<input class="numin" data-dnl="${i}" data-k="qty" value="${esc(it.qty)}" inputmode="decimal">` : esc(it.qty)}</td><td class="num">${ed ? `<input class="numin" data-dnl="${i}" data-k="rate" value="${esc(it.rate)}" inputmode="decimal">` : money(it.rate)}</td>
    <td class="num">${ed ? `<input class="numin" data-dnl="${i}" data-k="gst_pct" value="${esc(it.gst_pct)}" inputmode="decimal" style="width:56px">` : esc(it.gst_pct) + '%'}</td><td class="num">${money(tx)}</td>
    <td>${ed ? `<input type="text" data-dnl="${i}" data-k="serials" value="${esc(Array.isArray(it.serials) ? it.serials.join(', ') : it.serials || '')}" placeholder="one per unit returned">` : esc(Array.isArray(it.serials) ? it.serials.join(', ') : it.serials || '')}</td>
    <td>${ed ? `<button class="btn sm ghost" data-dnrm="${i}" title="Remove line">✕</button>` : ''}</td></tr>`;
  }).join('');
  const tax = (n.items || []).reduce((a, it) => a + qn(it.qty) * qn(it.rate), 0), gst = (n.items || []).reduce((a, it) => a + qn(it.qty) * qn(it.rate) * qn(it.gst_pct) / 100, 0);
  $('#dnTot').textContent = `Taxable ₹ ${money(tax)} + GST ₹ ${money(gst)} = ₹ ${money(tax + gst)}`;
  $('#dnAdd').classList.toggle('hidden', !ed); $('#dnSave').classList.toggle('hidden', !ed); $('#dnIssue').classList.toggle('hidden', !ed || !n.id);
  $('#dnCancel').classList.toggle('hidden', !n.id || n.status === 'Cancelled'); $('#dnCancel').textContent = (n.status || 'Draft') === 'Draft' ? 'Delete draft' : 'Cancel';
  $('#dnPdf').classList.toggle('hidden', !n.id);
  renderNav(); if (typeof applyPerms === 'function') applyPerms();
}
$('#view-dnedit').addEventListener('input', e => {
  V44.dnDirty = true; const l = e.target.closest('[data-dnl]'); if (!l) return; V44.dn.items[+l.dataset.dnl][l.dataset.k] = l.value;
  const tax = V44.dn.items.reduce((a, it) => a + qn(it.qty) * qn(it.rate), 0), gst = V44.dn.items.reduce((a, it) => a + qn(it.qty) * qn(it.rate) * qn(it.gst_pct) / 100, 0);
  $('#dnTot').textContent = `Taxable ₹ ${money(tax)} + GST ₹ ${money(gst)} = ₹ ${money(tax + gst)}`;
});
$('#view-dnedit').addEventListener('click', e => { const b = e.target.closest('[data-dnrm]'); if (!b) return; keepDn(); V44.dn.items.splice(+b.dataset.dnrm, 1); V44.dnDirty = true; paintDn(); });
/* the date, reason and notes stay as typed when the lines are drawn again */
const keepDn = () => Object.assign(V44.dn, { reason: val44('dn_reason'), date: val44('dn_date'), notes: val44('dn_notes') });
LEAVE_GUARDS.push(async view => {
  const on = S.view, dirty = on === 'dnedit' ? V44.dnDirty : on === 'project' ? V44.pj && V44.pj.dirty : false;
  if (!dirty || view === on) return true;
  const ok = await confirmDlg('Leave this page?', on === 'project' ? 'The changes to this cost sheet are not saved yet.' : 'The changes to this debit note are not saved yet.', 'Leave');
  if (ok) { V44.dnDirty = false; if (V44.pj) V44.pj.dirty = false; }
  return ok;
});
$('#dnAdd').onclick = () => { keepDn(); V44.dnDirty = true; V44.dn.items.push({ desc: '', qty: '1', rate: '0', gst_pct: '18', unit: 'Nos', serials: [] }); paintDn(); };
$('#dnBack').onclick = () => goTab('dns');
async function saveDn(quiet) {
  const n = { ...V44.dn, reason: val44('dn_reason'), date: val44('dn_date'), notes: val44('dn_notes') };
  const r = await api('save_debit_note', n, n.version ?? null); if (!r.ok) { toast(r.error, true, 7000); return false; }
  V44.dn = r.data; V44.dnDirty = false; paintDn(); if (!quiet) toast(`Debit note ${r.data.doc_no || 'draft'} saved`); return true;
}
$('#dnSave').onclick = () => saveDn();
$('#dnIssue').onclick = async () => {
  if (!(await saveDn(true))) return;
  if (!await confirmDlg('Issue debit note?', `This debit note for ₹ ${money(V44.dn.total)} will reduce the balance payable on ${esc((V44.dn.vendor || {}).name || '')}'s invoice ${esc(V44.dn.inv_no || '')}. It cannot be changed afterwards.`, 'Issue')) return;
  const r = await api('issue_debit_note', V44.dn.id); if (!r.ok) { $('#dnMsg').innerHTML = `<div class="alert err small">${esc(r.error)}</div>`; return; }
  V44.dn = r.data; $('#dnMsg').innerHTML = r.data._note ? `<div class="alert warn small">${esc(r.data._note)}</div>` : ''; paintDn(); toast(`Debit note ${r.data.doc_no} issued`);
  v4pdf('export_debit_note_pdf', V44.dn.id);
};
$('#dnPdf').onclick = async () => { if (V44.dnDirty && !(await saveDn(true))) return; v4pdf('export_debit_note_pdf', V44.dn.id); };      // what is on screen is what is printed
$('#dnCancel').onclick = async () => {
  const draft = (V44.dn.status || 'Draft') === 'Draft';
  const why = draft ? (await confirmDlg('Delete draft', `Delete this draft${V44.dn.doc_no ? ' ' + esc(V44.dn.doc_no) : ''}?`, 'Delete', 'danger') ? 'draft' : null) : await promptDlg('Cancel debit note', 'Reason');
  if (!why) return; const r = await api('cancel_debit_note', V44.dn.id, String(why)); if (!r.ok) return toast(r.error, true);
  V44.dnDirty = false; if (r.data.deleted) return goTab('dns'); V44.dn = r.data; paintDn(); toast('Debit note cancelled');
};

/* ================================================================== SERIAL NUMBERS */
VIEW_HOOKS.serials = loadSerials;
let _snT = null;
async function loadSerials() {
  const n = V44.snSeq = (V44.snSeq || 0) + 1, r = await api('serial_list', $('#snFind').value.trim()); if (n !== V44.snSeq) return; if (!r.ok) return toast(r.error, true);
  V44.sn = r.data;
  $('#snKpis').innerHTML = kpi44([['Serial numbers recorded', r.data.total], ['In stock', r.data.in_stock], ['In this list', r.data.rows.length]]);
  renderSerials();
}
function renderSerials() {
  const st = $('#snState').value, rows = V44.sn.rows.filter(r => !st || r.state === st);
  $('#snTable tbody').innerHTML = rows.map((r, i) => `<tr class="rowlink" data-sn="${i}"><td class="qno">${esc(r.serial)}</td><td class="small">${esc(r.desc)}<div class="muted">${esc([r.make, r.model].filter(Boolean).join(' / '))}</div></td><td>${v4chip(r.state)}</td>
    <td class="small">${d44(r.received_on)}<div class="muted">${esc(r.grn)}</div></td><td class="small">${esc(r.vendor)}</td><td class="small">${r.sent_on ? d44(r.sent_on) : '—'}<div class="muted">${esc(r.dc)}</div></td><td class="small">${esc(r.customer)}</td><td class="small">${esc(r.so_no)}</td></tr>`).join('');
  $('#snEmpty').classList.toggle('hidden', !!rows.length);
}
$('#snFind').addEventListener('input', () => { clearTimeout(_snT); _snT = setTimeout(loadSerials, 250); });
$('#snState').addEventListener('change', renderSerials);
$('#snTable').addEventListener('click', e => {
  const tr = e.target.closest('tr[data-sn]'); if (!tr) return; const r = V44.sn.rows.filter(x => !$('#snState').value || x.state === $('#snState').value)[+tr.dataset.sn];
  const ev = { received: 'Received', sent: 'Sent to customer', returned: 'Returned to vendor' };
  dialog(`Serial ${r.serial}`, `<p class="small muted">${esc(r.desc)} ${esc([r.make, r.model].filter(Boolean).join(' / '))}</p><table class="tbl"><thead><tr><th>Date</th><th>What</th><th>Document</th><th>Party</th></tr></thead><tbody>${r.events.map(x => `<tr><td>${d44(x.date)}</td><td>${esc(ev[x.ev] || x.ev)}</td><td>${esc(x.doc_no)}</td><td>${esc(x.party)}${x.so_no ? ` · ${esc(x.so_no)}` : ''}</td></tr>`).join('')}</tbody></table>`, [{ label: 'Close', value: true }], { wide: true });
});
/* serials on goods received notes and delivery challans */
async function serialDialog(it, editable, what) {
  const cur = Array.isArray(it.serials) ? it.serials.join('\n') : String(it.serials || '');
  const q = qn(it.qty);
  const res = await dialog(`Serial numbers: ${it.desc || ''}`.slice(0, 80), `<p class="small muted">${editable ? `One per unit (${q} on this ${what}). Type or scan them, one per line or separated by commas.` : ''}</p><textarea id="snEdit" rows="10" style="width:100%" ${editable ? '' : 'readonly'}>${esc(cur)}</textarea><div class="small" id="snCount"></div>`,
    editable ? [{ label: 'Cancel', value: null }, { label: 'OK', cls: 'primary', value: () => val44('snEdit') }] : [{ label: 'Close', value: null }]);
  return res;
}
document.addEventListener('input', e => { if (e.target.id === 'snEdit') { const n = e.target.value.split(/[\s,;]+/).filter(Boolean).length; $('#snCount').textContent = `${n} serial number${n === 1 ? '' : 's'}`; } });
function addSerialButtons(tbodySel, items, editable, what, onChange) {
  const rows = $$(tbodySel + ' tr');
  (items || []).forEach((it, i) => {
    if (it.type === 'section' || !rows[i]) return;
    const n = (it.serials && it.serials.length !== undefined && typeof it.serials !== 'string') ? it.serials.length : String(it.serials || '').split(/[\s,;]+/).filter(Boolean).length;
    if (!editable && !n) return;
    const td = rows[i].lastElementChild; const b = document.createElement('button');
    b.className = 'btn sm ghost'; b.textContent = n ? `S/N (${n})` : 'S/N'; b.title = 'Serial numbers'; b.style.marginLeft = '6px';
    b.onclick = async ev => { ev.preventDefault(); const v = await serialDialog(it, editable, what); if (v === null || v === undefined) return; it.serials = v; onChange(); };
    td.appendChild(b);
  });
}
const _paintGrn44 = paintGrn;
paintGrn = function (...a) { const r = _paintGrn44.apply(this, a); const g = V4.gr; addSerialButtons('#grLines tbody', g.items, (g.status || 'Draft') === 'Draft' && can('po', 'E'), 'goods received note', () => { V4.grDirty = true; $('#grDirty').classList.remove('hidden'); paintGrn(); }); return r; };
const _paintDc44 = paintDc;
paintDc = function (...a) { const r = _paintDc44.apply(this, a); const d = V4.dc; addSerialButtons('#dcLines tbody', d.items, dcEditable(), 'challan', () => { V4.dcDirty = true; $('#dcDirty').classList.remove('hidden'); paintDc(); }); return r; };

/* ================================================================== PROJECT COST */
VIEW_HOOKS.projects = loadProjects;
async function loadProjects() {
  const r = await api('project_list'); if (!r.ok) { $('#pjTable tbody').innerHTML = ''; $('#pjEmpty').textContent = r.error; $('#pjEmpty').classList.remove('hidden'); return; }
  V44.pjRows = r.data; renderProjects();
}
function renderProjects() {
  const q = $('#pjSearch').value.toLowerCase(), sh = $('#pjShow').value;
  const rows = V44.pjRows.filter(r => (sh === '*' || (sh === '!' ? qn(r.variance) < 0 : r.status !== 'Closed')) && (!q || [r.doc_no, r.customer].join(' ').toLowerCase().includes(q)));
  const open = V44.pjRows.filter(r => r.status !== 'Closed');
  const sum = k => open.reduce((a, r) => a + qn(r[k]), 0);
  $('#pjKpis').innerHTML = kpi44([['Open orders', open.length], ['Order value (₹)', money(sum('sell'))], ['Planned margin (₹)', money(sum('plan_margin'))], ['Forecast margin (₹)', money(sum('fc_margin'))],
    ['Below plan', open.filter(r => qn(r.variance) < 0).length, open.some(r => qn(r.variance) < 0)], ['Milestones overdue', open.reduce((a, r) => a + r.milestones_due, 0), open.some(r => r.milestones_due)]]);
  const pct = (m, p) => `${money(m)}<div class="small muted">${p === '' ? '' : p + '%'}</div>`;
  $('#pjTable tbody').innerHTML = rows.map(r => `<tr class="rowlink" data-pj="${esc(r.so_id)}"><td class="qno">${esc(r.doc_no)}<div class="small muted">${esc(r.status)}</div></td><td>${esc(r.customer)}</td><td class="num">${money(r.sell)}</td><td class="num">${money(r.budget)}</td><td class="num">${money(r.actual)}</td><td class="num">${money(r.forecast)}</td>
    <td class="num">${pct(r.plan_margin, r.plan_pct)}</td><td class="num">${pct(r.fc_margin, r.fc_pct)}</td><td class="num ${qn(r.variance) < 0 ? 'errc' : ''}">${money(r.variance)}</td><td class="num">${r.billed_pct === '' ? '—' : Math.round(qn(r.billed_pct)) + '%'}</td>
    <td class="small">${[r.no_cost ? 'No quoted cost on the order lines' : '', r.over_budget.length ? 'Over budget: ' + r.over_budget.join(', ') : '', r.milestones_due ? `${r.milestones_due} milestone(s) overdue` : ''].filter(Boolean).map(x => `<div class="warnc">${esc(x)}</div>`).join('')}</td></tr>`).join('');
  $('#pjEmpty').classList.toggle('hidden', !!rows.length);
}
$('#pjSearch').addEventListener('input', renderProjects); $('#pjShow').addEventListener('change', renderProjects);
$('#pjTable').addEventListener('click', e => { const tr = e.target.closest('tr[data-pj]'); if (tr) openProject(tr.dataset.pj); });
async function openProject(soId) { const r = await api('project_get', soId); if (!r.ok) return toast(r.error, true); V44.pj = r.data; v4show('project'); v44PaintProject(); }
function v44PaintProject() {
  const P = V44.pj, p = P.project, v = P.view, ed = P.can_edit;
  $('#pjTitle').textContent = `${v.doc_no} · ${v.customer}`;
  $('#pjKp').innerHTML = kpi44([['Order value (₹)', money(v.sell)], ['Budget (₹)', money(v.budget)], ['Committed (₹)', money(v.committed)], ['Actual (₹)', money(v.actual)], ['Forecast at completion (₹)', money(v.forecast)],
    [`Planned margin${v.plan_pct ? ' ' + v.plan_pct + '%' : ''}`, money(v.plan_margin)], [`Forecast margin${v.fc_pct ? ' ' + v.fc_pct + '%' : ''}`, money(v.fc_margin), qn(v.variance) < 0], ['Billed', v.billed_pct ? Math.round(qn(v.billed_pct)) + '%' : '—']]);
  $('#pjHeads').innerHTML = `<table class="tbl"><thead><tr><th>Head</th><th class="num">Budget (₹)</th><th class="num">Committed (₹)</th><th class="num">Actual (₹)</th><th class="num">Forecast (₹)</th><th class="num">Budget − forecast (₹)</th><th class="num">Used</th></tr></thead><tbody>${v.heads.map(h => `<tr><td>${esc(h.head)}${h.note ? `<div class="small muted">${esc(h.note)}</div>` : ''}</td>
    <td class="num">${h.head === 'Material' || !ed ? money(h.budget) : `<input class="numin" data-pjb="${esc(h.head)}" value="${esc(qn(p.budget[h.head]) ? p.budget[h.head] : '')}" inputmode="decimal" placeholder="0">`}</td><td class="num">${money(h.committed)}</td><td class="num">${money(h.actual)}</td><td class="num">${money(h.forecast)}</td>
    <td class="num ${qn(h.variance) < 0 ? 'errc' : ''}">${money(h.variance)}</td><td class="num">${h.used_pct ? h.used_pct + '%' : '—'}</td></tr>`).join('')}
    <tr class="tot"><td><b>Total</b></td><td class="num"><b>${money(v.budget)}</b></td><td class="num"><b>${money(v.committed)}</b></td><td class="num"><b>${money(v.actual)}</b></td><td class="num"><b>${money(v.forecast)}</b></td><td class="num"><b>${money(qn(v.budget) - qn(v.forecast))}</b></td><td></td></tr></tbody></table>
    ${v.no_cost ? '<div class="alert warn small">The order lines carry no quoted cost, so the material budget is zero. Fill the internal cost column on the order (or its quotation) to get a budget.</div>' : ''}`;
  $('#pjCont').value = p.contingency_pct || '0'; $('#pjCont').disabled = !ed; $('#pjNotes').value = p.notes || ''; $('#pjNotes').disabled = !ed;
  $('#pjCosts tbody').innerHTML = (p.costs || []).map((c, i) => ed ? `<tr><td><input type="date" data-pjc="${i}" data-k="date" value="${esc(c.date)}"></td><td><select data-pjc="${i}" data-k="head">${opt44(P.heads, c.head)}</select></td>
    <td><input type="text" data-pjc="${i}" data-k="desc" value="${esc(c.desc)}"></td><td><input type="text" data-pjc="${i}" data-k="party" value="${esc(c.party)}"></td><td><input type="text" data-pjc="${i}" data-k="ref" value="${esc(c.ref)}" style="width:90px"></td>
    <td class="num"><input class="numin" data-pjc="${i}" data-k="amount" value="${esc(c.amount)}" inputmode="decimal"></td><td class="small muted">${esc(c.by || '')}</td><td><button class="btn sm ghost" data-pjcrm="${i}" title="Remove">✕</button></td></tr>`
    : `<tr><td>${d44(c.date)}</td><td>${esc(c.head)}</td><td>${esc(c.desc)}</td><td>${esc(c.party)}</td><td>${esc(c.ref)}</td><td class="num">${money(c.amount)}</td><td class="small muted">${esc(c.by || '')}</td><td></td></tr>`).join('') || '<tr><td colspan="8" class="empty">No cost entries yet.</td></tr>';
  const today = todayISO();
  $('#pjMs tbody').innerHTML = (p.milestones || []).map((m, i) => ed ? `<tr><td><input type="text" data-pjm="${i}" data-k="name" value="${esc(m.name)}"></td><td><input type="date" data-pjm="${i}" data-k="due" value="${esc(m.due)}" class="${m.status === 'Planned' && m.due && m.due < today ? 'errc' : ''}"></td>
    <td class="num"><input class="numin" data-pjm="${i}" data-k="amount" value="${esc(qn(m.amount) ? m.amount : '')}" inputmode="decimal"></td><td><select data-pjm="${i}" data-k="status">${opt44(P.ms_statuses, m.status)}</select></td><td><input type="date" data-pjm="${i}" data-k="done_on" value="${esc(m.done_on)}"></td>
    <td><input type="text" data-pjm="${i}" data-k="note" value="${esc(m.note)}"></td><td><button class="btn sm ghost" data-pjmrm="${i}" title="Remove">✕</button></td></tr>`
    : `<tr><td>${esc(m.name)}</td><td class="${m.status === 'Planned' && m.due && m.due < today ? 'errc' : ''}">${d44(m.due)}</td><td class="num">${qn(m.amount) ? money(m.amount) : ''}</td><td>${v4chip(m.status)}</td><td>${d44(m.done_on)}</td><td>${esc(m.note)}</td><td></td></tr>`).join('') || '<tr><td colspan="7" class="empty">No milestones yet.</td></tr>';
  $('#pjSave').classList.toggle('hidden', !ed); $('#pjAddCost').classList.toggle('hidden', !ed); $('#pjAddMs').classList.toggle('hidden', !ed);
  renderNav(); if (typeof applyPerms === 'function') applyPerms();
}
function pjInput(e) {
  const P = V44.pj; if (!P) return; const t = e.target;
  if (t.dataset.pjb) P.project.budget[t.dataset.pjb] = t.value;
  else if (t.dataset.pjc) P.project.costs[+t.dataset.pjc][t.dataset.k] = t.value;
  else if (t.dataset.pjm) P.project.milestones[+t.dataset.pjm][t.dataset.k] = t.value;
  else if (t.id === 'pjCont') P.project.contingency_pct = t.value;
  else if (t.id === 'pjNotes') P.project.notes = t.value;
  else return; P.dirty = true;
}
$('#view-project').addEventListener('input', pjInput);
$('#view-project').addEventListener('change', pjInput);
$('#view-project').addEventListener('click', e => {
  const c = e.target.closest('[data-pjcrm]'), m = e.target.closest('[data-pjmrm]');
  if (c) { V44.pj.project.costs.splice(+c.dataset.pjcrm, 1); V44.pj.dirty = true; v44PaintProject(); }
  if (m) { V44.pj.project.milestones.splice(+m.dataset.pjmrm, 1); V44.pj.dirty = true; v44PaintProject(); }
});
$('#pjAddCost').onclick = () => { V44.pj.project.costs.push({ date: todayISO(), head: 'Labour', desc: '', party: '', ref: '', amount: '' }); V44.pj.dirty = true; v44PaintProject(); };
$('#pjAddMs').onclick = () => { V44.pj.project.milestones.push({ name: '', due: '', amount: '', status: 'Planned', done_on: '', note: '' }); V44.pj.dirty = true; v44PaintProject(); };
$('#pjBack').onclick = () => goTab('projects');
$('#pjOrder').onclick = () => openOrderView(V44.pj.view.so_id);
$('#pjSave').onclick = async () => {
  const r = await api('project_save', V44.pj.project, V44.pj.project.version ?? null); if (!r.ok) return toast(r.error, true, 7000);
  V44.pj.project = r.data.project; V44.pj.view = r.data.view; V44.pj.dirty = false; v44PaintProject(); toast('Cost sheet saved');
};

/* ================================================================== Home and Follow-ups: what is due */
const _loadHome_v44 = loadHome;
loadHome = async function (...a) {
  const r = await _loadHome_v44.apply(this, a);
  const box = $('#hmAttn'); if (!box || !me()) return r;
  const x = await callRaw('v44_due'); if (!x || !x.ok || !box.isConnected) return r;
  box.querySelectorAll('.due44').forEach(e => e.remove());      // Home may have been loaded twice meanwhile
  const chip = (txt, go) => { const ok = box.querySelector('.attnok'); if (ok) ok.remove(); box.insertAdjacentHTML('beforeend', `<button class="attnchip warn due44" data-hgo="${go}">${esc(txt)}<span class="chev">›</span></button>`); };
  const bg = x.data.bgs.length, td = x.data.tenders.length, ld = x.data.leads.length;
  if (bg) chip(`${bg} bank guarantee${bg > 1 ? 's' : ''} to act on`, 'tenders');
  if (td) chip(`${td} tender${td > 1 ? 's need' : ' needs'} attention`, 'tenders');
  if (ld) chip(`${ld} lead${ld > 1 ? 's' : ''} to follow up`, 'leads');
  return r;
};
VIEW_HOOKS.home = loadHome;
const _loadFollowups_v44 = loadFollowups;
loadFollowups = async function (...a) {
  const r = await _loadFollowups_v44.apply(this, a);
  const v = $('#view-followups'); if (!v) return r;
  let box = $('#v44Due'); if (!box) { box = document.createElement('div'); box.id = 'v44Due'; v.appendChild(box); }
  const x = await callRaw('v44_due'); if (!x || !x.ok) return r;
  const L = x.data; fuKpi(L.leads.length, 'Leads to follow up');
  box.innerHTML = (L.leads.length ? `<div class="card"><h3>Leads to Follow Up</h3><table class="tbl"><thead><tr><th>Lead</th><th>Company</th><th>Next action</th><th>Due</th><th>Stage</th></tr></thead><tbody>${L.leads.map(l => `<tr><td><a href="#" data-hgo="leads">${esc(l.doc_no)}</a></td><td>${esc(l.company)}</td><td class="small">${esc(l.next_action)}</td><td class="small errc">${d44(l.next_date)}</td><td>${v4chip(l.stage)}</td></tr>`).join('')}</tbody></table></div>` : '')
    + (L.tenders.length || L.bgs.length ? `<div class="card"><h3>Tenders, EMDs and Bank Guarantees</h3><table class="tbl"><thead><tr><th>What</th><th>Party</th><th>Date</th><th>Attention</th></tr></thead><tbody>${L.tenders.map(t => `<tr><td><a href="#" data-hgo="tenders">${esc(t.doc_no)}</a> ${esc(t.title)}</td><td class="small">${esc(t.organisation)}</td><td class="small">${d44(t.bid_due)}</td><td>${flags44(t.flags)}</td></tr>`).join('')}${L.bgs.map(g => `<tr><td><a href="#" data-hgo="tenders">BG ${esc(g.bg_no)}</a> ${esc(g.kind)}</td><td class="small">${esc(g.beneficiary)} · ${esc(g.bank)}</td><td class="small">${d44(g.expiry)}</td><td>${flags44(g.flags)}</td></tr>`).join('')}</tbody></table></div>` : '');
  box.querySelectorAll('[data-hgo]').forEach(a2 => a2.onclick = ev => { ev.preventDefault(); goTab(a2.dataset.hgo); });
  return r;
};
VIEW_HOOKS.followups = loadFollowups;
