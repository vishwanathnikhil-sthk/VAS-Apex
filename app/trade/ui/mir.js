/* Apex 1.2.9 – Material inspection requests (Sales › Delivery): raised from an issued delivery challan, signed by the customer or
   the consultant, and the result entered item by item. The page works like the challan page (v4.js). */
'use strict';
const MI = { d: null, dirty: false, rows: [], wait: [] };
const MI_RESULTS = ['Accepted', 'Accepted with comments', 'Rejected'];
const MI_PAPERS = ['Delivery challan', 'Approved material submittal', 'Data sheet', 'Test certificate', 'Warranty certificate', 'Packing list'];
NAV3.find(m => m.g === 'sales').cats.find(c => c.pages.some(p => p[1] === 'dcs')).pages.push(['Inspection Requests', 'mirs']);
HOME_MODULES.find(m => m.key === 'sales').links.push(['Inspection Requests', 'mirs']);
if (typeof GROUPS !== 'undefined' && GROUPS.sales) GROUPS.sales.push(['mirs', 'Inspection Requests']);
DOC_TABS.push(['miredit', 'Material Inspection Request', 'sales']);
document.addEventListener('DOMContentLoaded', () => { const _ta = tabArea; tabArea = t => t.split(':')[0] === 'mirs' || t === 'miredit' ? 'so' : _ta(t); });
const _tabNote_mi = tabNote; tabNote = k => k === 'miredit' ? (MI.d ? MI.d.doc_no || 'new request' : '') : _tabNote_mi(k);
const _docLabel_mi = docLabel; docLabel = k => k === 'miredit' ? 'Material Inspection Request' : _docLabel_mi(k);
const _openAny_mi = openAny;
openAny = async function (kind, id) { if (kind === 'mir') { if (!(await leaveAnyEditorOk())) return; return openMir(id); } return _openAny_mi(kind, id); };
const _leaveAny_mi = leaveAnyEditorOk;
leaveAnyEditorOk = async function (...a) {
  if (S.view === 'miredit' && MI.dirty && !(await confirmDlg('Unsaved request', 'Leave without saving the changes to this inspection request?', 'Leave without saving', 'danger'))) return false;
  if (S.view === 'miredit') MI.dirty = false;
  return _leaveAny_mi(...a);
};
const _show_mi = show;
show = async function (view) { if (S.view === 'miredit' && view !== 'miredit' && !(await leaveAnyEditorOk())) return false; return _show_mi(view); };

/* ---- the list */
VIEW_HOOKS.mirs = loadMirs;
async function loadMirs() {
  [MI.rows, MI.wait] = await Promise.all([call('list_mirs').catch(e => { uiErr(e, 'mir.load'); return []; }), call('challans_to_inspect').catch(() => [])]);
  renderMirs();
}
function renderMirs() {
  const q = ($('#miSearch').value || '').toLowerCase(), st = $('#miStatus').value;
  const rows = MI.rows.filter(r => (!st || r.status === st) && (!q || [r.doc_no, r.customer, r.so_no, r.dc_no].join(' ').toLowerCase().includes(q)));
  $('#miKpis').innerHTML = [['Challans pending a request', MI.wait.length], ['Awaiting inspection', MI.rows.filter(r => r.status === 'Issued').length], ['With rejected material', MI.rows.filter(r => r.status === 'Inspected' && r.rejected).length]]
    .map(([l, v]) => `<div class="kpi"><div class="v">${v}</div><div class="l">${esc(l)}</div></div>`).join('');
  $('#miWait').innerHTML = MI.wait.length ? `<table class="tbl"><thead><tr><th>Delivery challan</th><th>Date</th><th>Customer</th><th>Sales order</th><th>Status</th><th></th></tr></thead><tbody>${MI.wait.map(d => `<tr><td>${esc(d.doc_no)}</td><td>${dfmt(d.date)}</td><td>${esc(d.customer)}</td><td>${esc(d.so_no || '—')}</td><td>${esc(d.again ? 'Material rejected' : d.status)}</td>
    <td><button class="btn sm primary" data-minew="${esc(d.id)}" data-need="so:E">${d.again ? 'Request again' : 'Request inspection'}</button></td></tr>`).join('')}</tbody></table>` : '<div class="muted small">Nothing pending: every issued challan is covered by an inspection request.</div>';
  $('#miTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}" class="rowlink"><td class="qno" tabindex="0">${esc(r.doc_no)}</td><td>${dfmt(r.date)}</td><td>${esc(r.customer)}</td><td>${esc(r.so_no || '—')}</td><td>${esc(r.dc_no)}</td><td>${dfmt(r.inspect_on)}</td><td class="num">${r.total_items}</td><td>${esc(r.result || '—')}${r.rejected ? ` <span class="small warnc">${r.rejected} rejected</span>` : ''}</td><td>${v4chip(r.status)}</td><td><button class="btn sm ghost" data-mipdf="${esc(r.id)}">PDF</button></td></tr>`).join('');
  $('#miEmpty').classList.toggle('hidden', !!rows.length);
  if (typeof applyPerms === 'function') applyPerms();
}
$('#miSearch').addEventListener('input', renderMirs); $('#miStatus').addEventListener('change', renderMirs);
$('#view-mirs').addEventListener('click', e => {
  const n = e.target.closest('[data-minew]'); if (n) return newMir(n.dataset.minew);
  const p = e.target.closest('[data-mipdf]'); if (p) { e.stopPropagation(); return v4pdf('export_mir_pdf', p.dataset.mipdf); }
  const tr = e.target.closest('#miTable tr[data-id]'); if (tr) openMir(tr.dataset.id);
});
$('#miTable').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('.qno')) openMir(e.target.closest('tr').dataset.id); });

/* ---- one request */
async function newMir(dcId) {
  if (!(await leaveAnyEditorOk())) return;
  const r = await api('new_mir', dcId); if (!r.ok) return toast(r.error, true, 7000);
  MI.d = r.data; MI.dirty = true; v4show('miredit'); paintMir();
}
async function openMir(id) { const r = await api('get_mir', id); if (!r.ok) return toast(r.error, true); MI.d = r.data; MI.dirty = false; v4show('miredit'); paintMir(); }
const mirDraft = () => (MI.d.status || 'Draft') === 'Draft';
function paintMir() {
  const d = MI.d, ed = mirDraft() && can('so', 'E');
  $('#miTitle').textContent = d.doc_no || 'New inspection request'; $('#miChip').innerHTML = v4chip(d.status); $('#miDirty').classList.toggle('hidden', !MI.dirty); $('#miIssues').innerHTML = '';
  $$('[data-mi]').forEach(el => { const v = v4get(d, el.dataset.mi); el.value = v == null ? '' : v; el.disabled = !ed && !el.readOnly; });
  $('#miSave').classList.toggle('hidden', !mirDraft()); $('#miIssue').classList.toggle('hidden', !mirDraft());
  $('#miResult').classList.toggle('hidden', !['Issued', 'Inspected'].includes(d.status)); $('#miResult').textContent = d.status === 'Inspected' ? 'Correct result' : 'Record result';
  const papers = [...MI_PAPERS, ...(d.documents || []).filter(x => !MI_PAPERS.includes(x))];
  $('#miPapers').innerHTML = papers.map(p => `<label style="display:flex;gap:6px;align-items:center"><input type="checkbox" data-mip="${esc(p)}"${(d.documents || []).includes(p) ? ' checked' : ''}${ed ? '' : ' disabled'}> ${esc(p)}</label>`).join('') + (ed ? '<input type="text" id="miOther" placeholder="Another document, then Enter" style="max-width:230px" aria-label="Another document">' : '');
  $('#miLines tbody').innerHTML = (d.items || []).map((it, i) => `<tr><td>${i + 1}</td><td>${esc(it.desc)}${(it.serials || []).length ? `<div class="small muted">Serial nos. ${esc(it.serials.join(', '))}</div>` : ''}</td><td class="small">${esc([it.make, it.model].filter(Boolean).join(' / '))}</td><td>${esc(it.unit)}</td>
    <td class="num">${ed ? `<input type="text" inputmode="decimal" class="numin" data-mil="${i}" data-k="qty" value="${esc(it.qty)}" aria-label="Quantity for inspection">` : `<b>${esc(it.qty)}</b>`}</td><td>${esc(it.result || '—')}</td>
    <td>${ed ? `<input type="text" data-mil="${i}" data-k="remarks" value="${esc(it.remarks || '')}" aria-label="Remarks">` : esc(it.remarks || '')}</td></tr>`).join('') || '<tr><td colspan="7" class="empty">No items.</td></tr>';
  $('#miTot').textContent = `${(d.items || []).filter(i => qn(i.qty) > 0).length} items`;
  $('#miOverall').innerHTML = d.status === 'Inspected' ? `Result: <b>${esc(d.result)}</b>, by ${esc(d.inspected_by)} on ${dfmt(d.inspected_on)}${d.result_note ? '. ' + esc(d.result_note) : ''}` : d.status === 'Cancelled' ? `Cancelled: ${esc(d.cancel_reason || '')}` : '';
  renderNav(); if (typeof applyPerms === 'function') applyPerms();
}
const mirMark = () => { if (!MI.dirty) { MI.dirty = true; $('#miDirty').classList.remove('hidden'); renderNav(); } };
$('#view-miredit').addEventListener('input', e => {
  const f = e.target.closest('[data-mi]'), l = e.target.closest('[data-mil]');
  if (f) v4set(MI.d, f.dataset.mi, f.value); else if (l) MI.d.items[+l.dataset.mil][l.dataset.k] = l.value; else return;
  mirMark();
});
$('#miPapers').addEventListener('change', e => { const c = e.target.closest('[data-mip]'); if (!c) return; const s = new Set(MI.d.documents || []); if (c.checked) s.add(c.dataset.mip); else s.delete(c.dataset.mip); MI.d.documents = [...s]; mirMark(); });
$('#miPapers').addEventListener('keydown', e => { if (e.key !== 'Enter' || e.target.id !== 'miOther' || !e.target.value.trim()) return; e.preventDefault(); MI.d.documents = [...new Set([...(MI.d.documents || []), e.target.value.trim()])]; mirMark(); paintMir(); $('#miOther').focus(); });
$('#miBack').onclick = () => goTab('mirs');
async function saveMir(quiet) {
  const d = MI.d, keep = whileSaving(d), r = await api('save_mir', d, d.version ?? null);
  if (!r.ok) { toast(r.conflict ? 'Another user changed this request after you opened it. Open it again to see their changes.' : r.error, true, 7000); return false; }
  if (MI.d !== d) return true;
  MI.dirty = keep(r.data); MI.d = r.data; paintMir(); if (!quiet) toast(`Inspection request ${MI.d.doc_no} saved`); return true;
}
$('#miSave').onclick = () => saveMir();
$('#miIssue').onclick = async () => {
  if (!(await saveMir(true))) return;
  if (!(await confirmDlg('Issue this request?', `Request <b>${esc(MI.d.doc_no)}</b> goes to the customer or the consultant, and its items can no longer be changed.`, 'Issue request'))) return;
  const r = await api('set_mir_status', MI.d.id, 'Issued', null);
  if (!r.ok) { $('#miIssues').innerHTML = `<div class="alert err">${esc(r.error)}</div>`; return; }
  MI.d = r.data; paintMir(); toast(`Inspection request ${MI.d.doc_no} issued`); v4pdf('export_mir_pdf', MI.d.id);
};
$('#miResult').onclick = async () => {
  const d = MI.res || MI.d, opt = (v, empty) => (empty ? '<option value="">Select</option>' : '') + MI_RESULTS.map(r => `<option${r === v ? ' selected' : ''}>${r}</option>`).join('');
  const p = dialog('Result of the inspection', `<p class="small muted" style="margin-top:0">Enter it as marked and signed on the request.</p>
    <div style="max-height:46vh;overflow:auto"><table class="tbl"><thead><tr><th>#</th><th>Material</th><th class="num">Qty</th><th>Result</th><th>Remarks</th></tr></thead><tbody>${d.items.map((it, i) => `<tr><td>${i + 1}</td><td>${esc(it.desc)}</td><td class="num">${esc(it.qty)}</td><td><select data-mir="${i}" aria-label="Result of item ${i + 1}">${opt(it.result, true)}</select></td><td><input type="text" data-min="${i}" value="${esc(it.remarks || '')}" aria-label="Remarks on item ${i + 1}"></td></tr>`).join('')}</tbody></table></div>
    <div class="row" style="margin:8px 0"><button type="button" class="btn sm" id="miAll">Mark all accepted</button></div>
    <div class="grid g3"><label class="f">Overall result<select id="miRes">${opt(d.result, true)}</select></label><label class="f">Inspected by<input type="text" id="miBy" value="${esc(d.inspected_by || '')}" placeholder="Name of the person who signed"></label><label class="f">Date of inspection<input type="date" id="miOn" value="${esc(d.inspected_on || todayISO())}"></label></div>
    <label class="f">Comments<textarea id="miNote" rows="2">${esc(d.result_note || '')}</textarea></label><div id="miResErr"></div>`,
    [{ label: 'Cancel', value: null }, { label: 'Save result', cls: 'primary', value: () => ({ results: d.items.map((_, i) => ({ result: $(`[data-mir="${i}"]`).value, remarks: $(`[data-min="${i}"]`).value })), result: $('#miRes').value, inspected_by: $('#miBy').value, inspected_on: $('#miOn').value, result_note: $('#miNote').value }) }], { wide: true });
  $('#miAll').onclick = () => { $$('[data-mir]').forEach(s => { s.value = 'Accepted'; }); $('#miRes').value = 'Accepted'; };
  MI.res = null;
  const v = await p; if (!v) return;
  const r = await api('set_mir_status', d.id, 'Inspected', v);
  if (!r.ok) { toast(r.error, true, 7000); MI.res = { ...d, items: d.items.map((it, i) => ({ ...it, ...v.results[i] })), result: v.result, inspected_by: v.inspected_by, inspected_on: v.inspected_on, result_note: v.result_note }; return $('#miResult').onclick(); }      // what was entered stays in the boxes, and the request itself as it was saved
  MI.d = r.data; paintMir(); toast('Result of the inspection saved');
};
async function mirCancel() {
  if (mirDraft()) {
    if (!(await confirmDlg('Delete draft request', `Delete draft ${esc(MI.d.doc_no)}?`, 'Delete', 'danger'))) return;
    const r = await api('delete_mir', MI.d.id); if (!r.ok) return toast(r.error, true); MI.d = null; MI.dirty = false; return goTab('mirs');
  }
  const why = await promptDlg('Cancel request', 'Reason'); if (why === null || why === false) return;
  const r = await api('set_mir_status', MI.d.id, 'Cancelled', { reason: String(why || '') }); if (!r.ok) return toast(r.error, true, 7000); MI.d = r.data; paintMir(); toast('Inspection request cancelled');
}
const mirReady = async () => !(MI.dirty && mirDraft() && !(await saveMir(true))) && MI.d.id;
$('#miPdf').onclick = async () => { if (await mirReady()) v4pdf('export_mir_pdf', MI.d.id); };
$('#miMore').onclick = () => popMenu($('#miMore'), [
  { label: 'Email', icon: 'doc', act: async () => { if (await mirReady()) v4mail('mir', MI.d.id); } },
  { label: 'Print options…', icon: 'doc', disabled: !can('so', 'E'), act: () => printOptions('mir') },
  { label: 'Open delivery challan', icon: 'doc', act: () => openAny('delivery_challan', MI.d.dc_id) },
  '-',
  mirDraft() ? { label: 'Delete draft', icon: 'trash', danger: true, disabled: !MI.d.id || !can('so', 'E'), act: mirCancel } : { label: 'Cancel request', icon: 'x', danger: true, disabled: MI.d.status === 'Cancelled' || !can('so', 'I'), act: mirCancel },
], { alignRight: true });
