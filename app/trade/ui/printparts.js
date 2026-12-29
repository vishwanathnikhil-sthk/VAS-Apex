/* Apex 1.2.9 – Optional parts of the printed documents. The company's standard is set in Settings › Documents & PDF Defaults; the
   Print Options button of a document changes that document only. The list itself is in core/paperparts.py. */
'use strict';
const PP_KIND = { quote: 'quotation', so: 'sales_order', pi: 'proforma', inv: 'invoice', cn: 'credit_note' };
/* the document on screen: its kind, itself, and what to do once its parts have changed */
const PP_DOC = {
  editor: () => ({ kind: S.kind === 'po' ? (isWork(S.q) ? 'work_order' : 'vendor_po') : PP_KIND[S.kind], doc: S.q, changed: () => { ppAdvance(); if (!S.q.id) setDirty(true); } }),
  ra: () => ({ kind: 'ra_bill', doc: BL.ra }), dc: () => ({ kind: 'delivery_challan', doc: V4.dc }), mir: () => ({ kind: 'mir', doc: MI.d }),
  gr: () => ({ kind: V4.gr.work ? 'work_measurement' : 'goods_receipt', doc: V4.gr }), letter: () => ({ kind: 'letter', doc: LT.d, changed: () => ltPvSoon(50) }),
};
const ppStandard = kind => ((S.init.print_parts || []).find(k => k.kind === kind) || { parts: [] }).parts;
const ppOn = (kind, doc, key) => { const own = (doc.parts || {})[key]; return own === undefined ? !!(ppStandard(kind).find(p => p.key === key) || {}).on : !!own; };
async function ppSave(kind, doc, parts) {
  if (doc.id) { const r = await api('set_print_parts', kind, doc.id, parts); if (!r.ok) { toast(r.error, true, 7000); return false; } parts = r.data.parts; }
  doc.parts = parts; return true;
}
async function printOptions(where) {
  const { kind, doc, changed } = PP_DOC[where]();
  if (!doc || !kind) return;
  const list = ppStandard(kind), name = ((S.init.print_parts || []).find(k => k.kind === kind) || {}).label || '';
  const v = await dialog(`Print Options: ${name}`, `<p class="small muted" style="margin-top:0">For this document only. The standard for every new print is set in Settings › Documents &amp; PDF Defaults.</p>
    ${list.map(p => `<label style="display:flex;gap:8px;align-items:center;padding:5px 0"><input type="checkbox" data-ppk="${esc(p.key)}"${ppOn(kind, doc, p.key) ? ' checked' : ''}> ${esc(p.label)}</label>`).join('')}`,
  [{ label: 'Cancel', value: null }, { label: 'Use the standard', value: () => 'standard' }, { label: 'Save', cls: 'primary', value: () => Object.fromEntries($$('#dlgBody [data-ppk]').map(c => [c.dataset.ppk, c.checked])) }]);
  if (!v) return;
  const parts = v === 'standard' ? {} : Object.fromEntries(list.filter(p => v[p.key] !== p.on).map(p => [p.key, v[p.key]]));      // only what differs is kept with the document
  if (!(await ppSave(kind, doc, parts))) return;
  if (changed) changed();
  toast(doc.id ? 'Print options saved' : 'Print options set. They are saved with the document.');
}
document.addEventListener('click', e => { const b = e.target.closest('[data-pp]'); if (b) printOptions(b.dataset.pp).catch(x => uiErr(x, 'printparts')); });

/* the 'Please pay the advance' box has its own tick beside the advance */
function ppAdvance() { if (S.kind === 'pi' && S.q) $('#b_adv_box').checked = ppOn('proforma', S.q, 'advance_box'); }
onHook('editor:loaded', ppAdvance);
$('#b_adv_box').addEventListener('change', async e => {
  const on = e.target.checked, parts = { ...(S.q.parts || {}), advance_box: on };
  if (on === !!(ppStandard('proforma').find(p => p.key === 'advance_box') || {}).on) delete parts.advance_box;
  if (await ppSave('proforma', S.q, parts)) { if (!S.q.id) setDirty(true); } else e.target.checked = !on;
});

/* Settings › Documents & PDF Defaults */
function ppSettings() {
  const row = k => `<div class="ppkind"><b>${esc(k.label)}</b>${k.parts.map(p => `<label style="display:flex;gap:8px;align-items:center;padding:3px 0" class="small"><input type="checkbox" data-pps="${esc(k.kind)}" data-ppk="${esc(p.key)}"${p.on ? ' checked' : ''}> ${esc(p.label)}</label>`).join('')}</div>`;
  const all = S.init.print_parts || [], text = all.filter(k => k.kind.startsWith('letter_'));
  $('#pp_docs').innerHTML = all.filter(k => !k.kind.startsWith('letter_')).map(row).join(''); $('#pp_letters').innerHTML = text.map(row).join('');
}
const _loadDefaults_pp = loadDefaults;
loadDefaults = function (...a) { const r = _loadDefaults_pp.apply(this, a); ppSettings(); return r; };
$('#pp_save').onclick = async () => {
  const want = {}; $$('#pp_card [data-pps]').forEach(c => { (want[c.dataset.pps] = want[c.dataset.pps] || {})[c.dataset.ppk] = c.checked; });
  S.init.app = await call('save_app_settings', { ...S.init.app, print_parts: want });
  S.init.print_parts.forEach(k => k.parts.forEach(p => { p.on = !!(want[k.kind] || {})[p.key]; })); if (typeof LT !== 'undefined') LT.types = null;
  toast('Optional parts saved. Documents without their own print options follow them.');
};
