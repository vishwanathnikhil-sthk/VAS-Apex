/* Apex 1.2.0 – Subcontractors: a work order is a vendor PO with a type of work and a retention; its goods received note is the
   work measurement, and its vendor bills are RA bills. The screens are the ones of Purchase, in the words of each. */
'use strict';
const isWork = d => !!(d && d.work_type);
const workTypes = () => S.init.work_types || [];

/* ================================================================== the work order in the PO editor */
async function newWorkOrder(soId, project) {
  if (!(await leaveAnyEditorOk())) return;
  await ensureVendors();
  const d = await call('new_work_order', soId || '');
  if (project) pjPut('po', d, (await pjLoad(true)).find(p => p.ref === project));
  loadVendor('po', d, true, 'New Work Order');
  toast((d.items || []).length ? 'The work of the sales order that is not yet given out is filled in. Select the subcontractor and enter the rates.' : 'Select the subcontractor and enter the items of work with their rates.', false, 7000);
}
function paintWorkOrder() {
  if (S.kind !== 'po' || !S.q) return;
  const q = S.q, w = isWork(q), live = q.id && ['Issued', 'Accepted', 'Partly delivered', 'Delivered'].includes(q.status);
  $('#p_work_type').innerHTML = '<option value="">Purchase of Material</option>' + workTypes().map(t => `<option${t === q.work_type ? ' selected' : ''}>${esc(t)}</option>`).join('');
  $('#p_work_type').disabled = $('#p_retention_pct').readOnly = (q.status || 'Draft') !== 'Draft';
  $('#p_retention_pct').value = q.retention_pct ?? '';
  $('#poRetention').classList.toggle('hidden', !w);
  $('#poPurpose').classList.toggle('hidden', w || !!q.so_id);      // the order says what it is for
  $('#edKind').textContent = w ? 'WORK ORDER' : 'PURCHASE ORDER';
  $('#edCardTitle').textContent = w ? 'Work order' : 'Purchase order';
  $('#partyLabel').textContent = w ? 'Subcontractor' : 'Vendor';
  $('#termsTitle').textContent = w ? 'Terms of the work order' : 'Terms of purchase';
  $('#poDueLabel').textContent = w ? 'Complete by' : 'Deliver by';
  $('#poPlaceLabel').textContent = w ? 'Site of work (address, site contact)' : 'Deliver to (address, site contact)';
  $('#poWorkBtns').innerHTML = !w || !live ? '' : (q.status !== 'Delivered' && can('po', 'E') ? '<button class="btn sm primary" data-wo="measure">Record Work Measurement</button> ' : '') +
    (can('vbill', 'E') ? '<button class="btn sm" data-wo="bill">Enter RA Bill</button>' : '');
}
onHook('editor:loaded', paintWorkOrder);
$('#p_work_type').addEventListener('change', e => {
  S.q.work_type = e.target.value;
  if (isWork(S.q) && !String(S.q.retention_pct || '').trim()) S.q.retention_pct = '5';
  setDirty(true); paintWorkOrder();
});
$('#p_retention_pct').addEventListener('input', e => { S.q.retention_pct = e.target.value; setDirty(true); });
$('#poWorkBtns').addEventListener('click', e => {
  const b = e.target.closest('[data-wo]'); if (!b) return;
  return b.dataset.wo === 'measure' ? newGrn(S.q.id) : newVB(S.q.id);
});
$('#poNewWork').onclick = () => newWorkOrder('');
$('#poWorkSo').onclick = async () => { const id = await pickOrder('Work order for which sales order?'); if (id) newWorkOrder(id); };

/* ================================================================== the work measurement */
const GR_WORDS = {
  tag: ['GOODS RECEIVED', 'WORK MEASUREMENT'], no: ['#', 'SO line'], item: ['Description', 'Item, as in the sales order'], details: ['Receipt Details', 'Measurement Details'], date: ['Date received', 'Date of measurement'], po: ['Vendor PO', 'Work order'], vendor: ['Vendor', 'Subcontractor'],
  dc: ['Vendor challan no.', 'Measurement sheet no.'], by: ['Received by', 'Measured by'], at: ['Received at', 'Site'], lines: ['Material', 'Items of work'], before: ['Received before', 'Measured before'],
  now: ['Accepted now', 'Measured now'], save: ['Save draft', 'Save draft'], record: ['Record receipt', 'Record measurement'],
};
const _paintGrn_sub = paintGrn;
paintGrn = function (...a) {
  const r = _paintGrn_sub.apply(this, a), g = V4.gr, w = g && g.work ? 1 : 0;
  $$('[data-grw]').forEach(el => { el.textContent = GR_WORDS[el.dataset.grw][w]; });
  if (w) { measureRows(g); $('#grTot').textContent = $('#grTot').textContent.replace('accepted', 'measured'); }
  if (w && !g.doc_no) $('#grTitle').textContent = 'New work measurement';
  if (w && g.status === 'Recorded') $('#grCancel').textContent = 'Cancel measurement';
  return r;
};

/* each line of the work order belongs to a line of our sales order (1.2.9): what the customer ordered and what was measured on it before */
const MS = { so: '', lines: [] };
async function measureLines(so) {
  if (MS.so === so) return;
  MS.so = so; MS.lines = [];
  try { MS.lines = await call('measure_lines', so); } catch (e) { MS.so = ''; return uiErr(e, 'subcon.measureLines'); }
  if (V4.gr && V4.gr.so_id === so && S.view === 'grnedit') paintGrn();
}
function measureRows(g) {
  const ed = (g.status || 'Draft') === 'Draft' && can('po', 'E'), rows = $$('#grLines tbody tr');
  if (ed && g.so_id) measureLines(g.so_id);
  (g.items || []).forEach((it, i) => {
    if (!rows[i]) return;                                       // the page is being painted anew
    const [no, item] = rows[i].children, so = MS.lines.find(l => l.line === it.for_line);
    no.innerHTML = ed && g.so_id ? `<select data-gl="${i}" data-k="for_line" aria-label="Sales order line" style="width:104px"><option value="">Select</option>${MS.lines.map(l => `<option value="${esc(l.line)}"${l.line === it.for_line ? ' selected' : ''}>${esc(l.sno)}. ${esc(l.desc)}</option>`).join('')}</select>` : esc(it.so_sno || '—');
    const name = (so || {}).desc || it.so_desc || it.desc;
    item.innerHTML = `${esc(name)}${name !== it.desc ? `<div class="small muted">Work order: ${esc(it.desc)}</div>` : ''}${it.so_ordered ? `<div class="small muted">Sales order: ${esc(it.so_ordered)} ${esc(it.unit)} ordered, ${esc(it.so_before || '0')} measured before</div>` : ''}` +
      (ed ? `<input type="text" data-gl="${i}" data-k="location" value="${esc(it.location || '')}" placeholder="Location, e.g. Grid A-D" aria-label="Location" style="margin-top:4px">` : it.location ? `<div class="small">${esc(it.location)}</div>` : '');
  });
}

const _recordGrn_sub = $('#grRecord').onclick;
$('#grRecord').onclick = async (...a) => {
  const g = V4.gr, open = g.work && g.so_id ? (g.items || []).filter(i => qn(i.qty) > 0 && !i.for_line).length : 0;
  if (open && !(await confirmDlg('Sales order line not selected', `${open} item${open > 1 ? 's have' : ' has'} no line of sales order ${esc(g.so_no)}. The sheet then prints without the ordered, earlier and balance quantities of ${open > 1 ? 'those items' : 'that item'}.`, 'Record anyway'))) return;
  return _recordGrn_sub(...a);
};

/* ================================================================== the RA bill of a subcontractor */
const _renderVB_sub = renderVB;
renderVB = function (...a) {
  const r = _renderVB_sub.apply(this, a), d = AP.vb, po = AP.pos.find(p => p.id === d.po_id), w = !!(d._work || (po && po.work_type) || num(d.retention));
  $('#vbRetention').classList.toggle('hidden', !w); $('#vbWork').classList.toggle('hidden', !w);
  if (!w) return r;
  const draft = (d.status || 'Draft') === 'Draft', ret = draft && !String(d.retention || '').trim() ? r2(num(d.taxable) * num(d.retention_pct) / 100) : num(d.retention);       // what will be held once it is saved
  const held = d._work && !draft ? num(d._work.held) : ret, gone = d.retention_releases || [], ok = d.status === 'Booked' && can('vbill', 'I');
  $('#vbRetHint').textContent = `If blank: ${d.retention_pct || 0}% of the taxable value, as in the work order`;
  $('#vbWorkBody').innerHTML = `<table class="totals">${d.ra_no ? `<tr><td>RA bill</td><td>No. ${esc(d.ra_no)}</td></tr>` : ''}${d._work ? `<tr><td>Work measured to date</td><td>₹ ${money(d._work.measured)}</td></tr>` : ''}
    <tr><td>Retention on this bill</td><td>₹ ${money(ret)}</td></tr>${gone.map(x => `<tr><td>Released ${dfmt(x.date)}</td><td>₹ ${money(x.amount)}</td></tr>`).join('')}<tr class="gt"><td>Retention held</td><td>₹ ${money(held)}</td></tr></table>` +
    (ok && held > 0 ? '<button class="btn sm" data-ret="release">Release Retention…</button> ' : '') + (ok && gone.length ? '<button class="btn sm danger-ghost" data-ret="cancel">Cancel Last Release…</button>' : '');
  return r;
};
$('#view-vbedit').addEventListener('input', e => {        // another value: the retention is worked out again from the percentage when the bill is saved
  if (e.target.dataset.vb !== 'taxable' || !num(AP.vb.retention) || e.target.readOnly) return;
  AP.vb.retention = ''; $('[data-vb="retention"]').value = '';
});
async function releaseRetention() {
  const d = AP.vb, held = d._work ? d._work.held : d.retention;
  const go = await dialog('Release Retention', `<p>Retention held on ${esc(d.doc_no)}: <b>₹ ${money(held)}</b>. The amount released becomes payable to the subcontractor.</p>
    <label class="f">Amount to release (₹)<input type="text" id="retAmt" inputmode="decimal" value="${esc(held)}"></label><label class="f">Date of release<input type="date" id="retDay" value="${todayISO()}"></label>
    <label class="f">Reason<input type="text" id="retNote" maxlength="300" placeholder="Work completed; defect liability period over"></label>`, [{ label: 'Cancel', value: null }, { label: 'Release', cls: 'primary', value: 'go' }]);
  return go === 'go' ? ['release_retention', d.id, $('#retAmt').value.replace(/,/g, ''), $('#retDay').value, $('#retNote').value] : null;
}
$('#vbWork').addEventListener('click', async e => {
  const b = e.target.closest('[data-ret]'); if (!b) return;
  if (AP.vbDirty) return toast('Save your changes first.');
  const step = b.dataset.ret === 'release' ? await releaseRetention() : await confirmDlg('Cancel Last Release', 'The last amount released is held as retention again.', 'Cancel release', 'danger') ? ['cancel_retention_release', AP.vb.id] : null;
  if (!step) return;
  try { AP.vb = await call(...step); } catch (err) { uiErr(err, 'subcon.release'); return; }
  AP.bills = null; toast('Saved and posted to the accounts.'); return showVB(AP.vb, false);
});

/* from a project's page */
const _apexGo_sub = window.apexGo;
window.apexGo = async (what, more) => {
  try {
    if (what.startsWith('wo:')) return await newWorkOrder(what.slice(3), (more || {}).project);
    if (what.startsWith('measure:')) return await newGrn(what.slice(8));
    if (what.startsWith('rabill:')) return await newVB(what.slice(7));
  } catch (e) { uiErr(e, 'subcon.go'); return axBack(); }
  return _apexGo_sub(what, more);
};
