/* Apex – the project of a document that has no sales order: internal work, or work whose sales order is awaited.
   A Project field on the document shows it, and offers the choice while the document can still take one. */
'use strict';
const PJ = { rows: [], at: 0 };
async function pjLoad(force) {
  if (!force && Date.now() - PJ.at < 20000) return PJ.rows;
  try { const r = await fetch('/app-projects', { credentials: 'same-origin' }); if (r.ok) { PJ.rows = await r.json(); PJ.at = Date.now(); } } catch (e) { uiErr(e, 'projects.load'); }
  return PJ.rows;
}
const pjSame = (a, b) => String(a || '').trim().toLowerCase() === String(b || '').trim().toLowerCase();
/* the open document that can belong to a project: what it is, where its line goes, and whether it can still change */
function pjDoc() {
  if (S.view === 'editor' && S.q && S.kind === 'po') return { use: 'po', d: S.q, host: '#slineBox', free: !S.q.so_id && (S.q.status || 'Draft') === 'Draft' && !S.q.amendment && can('po', 'E'), dirty: () => { setDirty(true); bindFields(); window.afterEditorLoad(); } };
  if (S.view === 'editor' && S.q && S.kind === 'so') return { use: 'so', d: S.q, host: '#slineBox', free: !S.q.version && can('so', 'E'), dirty: () => { setDirty(true); bindFields(); } };
  if (S.view === 'vbedit' && AP.vb) return { use: 'vbill', d: AP.vb, host: '[data-vb="cost_account"]', free: !AP.vb.po_id && (AP.vb.status || 'Draft') === 'Draft' && can('vbill', 'E'), dirty: () => { AP.vbDirty = true; renderVB(); } };
  if (S.view === 'rcedit' && BL.rc) return { use: 'receipt', d: BL.rc, host: '[data-rc="so_id"]', free: !BL.rc.so_id && !BL.rc.id && can('receipt', 'E'), dirty: () => { setRcDirty(true); renderRc(); } };
  return null;
}
paintProject = async function () {
  if (!me()) return;
  const x = pjDoc(); if (!x) { $$('.apxproj').forEach(e => e.remove()); return; }
  await pjLoad();
  const y = pjDoc(); if (!y || y.d !== x.d) return;                 // another page was opened meanwhile
  $$('.apxproj').forEach(e => e.remove());
  const d = y.d, cust = ((d.customer || {}).name || '').trim(), money_in = y.use === 'so' || y.use === 'receipt';
  if (d.so_id && y.use !== 'so') return;                            // it follows its sales order
  const list = PJ.rows.filter(p => p.uses.includes(y.use) && (!money_in || !cust || pjSame(p.customer.name, cust)));
  let html = '';
  if (y.free && (list.length || d.project_ref)) {
    const gone = d.project_ref && !list.some(p => p.ref === d.project_ref);
    html = `<label class="f span3 apxproj">Project <select data-apxproj aria-label="Project">` +
      `<option value="">${y.use === 'so' ? 'Create a new project' : 'None'}</option>${gone ? `<option value="${esc(d.project_ref)}" selected>${esc(d.project_no || 'Selected project')}</option>` : ''}` +
      list.map(p => `<option value="${esc(p.ref)}"${p.ref === d.project_ref ? ' selected' : ''}>${esc(p.number)} · ${esc(p.title)} (${esc(p.type)})</option>`).join('') + '</select></label>';
  } else if (d.project_ref) html = `<div class="f span3 apxproj"><span>Project:</span> <b>${esc(d.project_no || '')}</b></div>`;
  if (html) $(y.host).closest('.f').insertAdjacentHTML('afterend', html);
};
/* puts a project on a document, with what the project already knows */
function pjPut(use, d, p) {
  d.project_ref = p ? p.ref : ''; d.project_no = p ? p.number : '';
  if (!p) return;
  if ((use === 'so' || use === 'receipt') && !((d.customer || {}).name || '').trim()) d.customer = Object.assign({}, d.customer, p.customer);
  if (use === 'so') { d.subject = d.subject || p.title; d.site_address = d.site_address || p.site; d.delivery_date = d.delivery_date || p.handover; }
  if (p.sline && !d.sline && use !== 'receipt') d.sline = p.sline;
  if (use === 'po' && !d.deliver_to && p.site) d.deliver_to = p.site;
  if (use === 'vbill' && p.account && !d.cost_account) d.cost_account = String(p.account);
}
document.addEventListener('change', async e => {
  const s = e.target.closest('[data-apxproj]'); if (!s) return;
  const x = pjDoc(); if (!x) return;
  const before = ((x.d.customer || {}).name || '').trim();
  pjPut(x.use, x.d, PJ.rows.find(p => p.ref === s.value));
  if (x.use === 'receipt' && !before) await refreshRcOpen();
  x.dirty(); paintProject();
});
/* a sales order chosen later takes the place of the project; a PO on a bill brings its own */
document.addEventListener('change', e => {
  const x = pjDoc(); if (!x || !x.d.project_ref) return;
  if (e.target.matches('[data-rc="so_id"], [data-rc="advance.pi_id"], [data-vb="po_id"]') && (x.d.so_id || x.d.po_id)) { pjPut(x.use, x.d, null); paintProject(); }
});
onHook('editor:loaded', () => { const q = S.q; if (q && S.kind === 'po' && q.so_id && q.project_ref && S.dirty && (q.status || 'Draft') === 'Draft' && !q.amendment) pjPut('po', q, null); setTimeout(paintProject, 0); });
/* a new sales order for a project that was started before it */
async function orderForProject(ref) {
  const p = (await pjLoad(true)).find(x => x.ref === ref);
  if (!p) return toast('This project is not active, or its sales order is already linked.', true);
  if (typeof leaveAnyEditorOk === 'function' && !(await leaveAnyEditorOk())) return;
  const o = await newOrder(); pjPut('so', o, p); loadIntoEditor(o, true, 'New Sales Order', 'so');
  toast('Enter the customer’s order number and the items, then Save. The project continues on this order.', false, 7000);
}
