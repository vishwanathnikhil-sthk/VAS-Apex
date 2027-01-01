/* Apex – Purchase: vendor quotes and vendor POs (uses helpers from app.js and docs.js) */
'use strict';
const PU = { vqs: [], pos: [], sel: new Set(), vqIssues: [], poIssues: [], pendingFile: null };
const VK = { vq: 'vendor_quote', po: 'vendor_po' };
const puChip = st => `<span class="chip pu-${String(st || '').replace(/\s/g, '')}">${esc(st || '')}</span>`;

/* ================================================================== editor plumbing */
// the shared editor shows the vendor in its party card (S.q.customer); stored documents keep it in .vendor
function toEditor(d) { d = clone(d); d.customer = Object.assign({ name: '', contact: '', phone: '', email: '', address: '', gstin: '', state_code: '' }, d.vendor || {}); delete d.vendor; return d; }
async function ensureVendors() { try { S.vendors = await call('vendor_lookup'); } catch (e) { uiErr(e, 'purchase.ensureVendors'); S.vendors = S.vendors || []; } }
async function newVendor(kind, entity) { await ensureVendors(); const d = await call('new_vendor_doc', VK[kind], entity || null); loadVendor(kind, d, false, 'New ' + KIND_LABEL[kind]); }
async function openVendor(kind, id) { await ensureVendors(); loadVendor(kind, await call('get_vendor_doc', VK[kind], id), false); }
function loadVendor(kind, d, dirty, title) { PU.pendingFile = null; loadIntoEditor(toEditor(d), dirty, title, kind); }
async function saveVendor(force = false) {
  try {
    const q = S.q, kind = VK[S.kind], keep = whileSaving(q), saved = await call('save_vendor_doc', kind, q, S.ver, force);
    if (PU.pendingFile) {      // file picked before the first save
      try { saved.attachments = await call('attach_vendor_file', kind, saved.id, PU.pendingFile.name, PU.pendingFile.b64, PU.pendingFile.role); } catch (e) { uiErr(e, 'purchase.js:18'); }
      PU.pendingFile = null;
    }
    if (S.q !== q) return saved;
    const shown = toEditor(saved), typed = keep(shown);
    S.q = shown; S.ver = saved.version; setDirty(typed); bindFields(); updateHeader(); window.afterEditorLoad();
    toast('Saved ' + saved.doc_no); return saved;
  } catch (e) {
    if (e.resp && e.resp.conflict) {
      const v = await dialog('Changed by a colleague', `<p>${esc(e.message)}</p><p>Overwrite with your version, or reload theirs (your edits will be lost)?</p>`,
        [{ label: 'Cancel', value: null }, { label: 'Reload Theirs', value: 'reload' }, { label: 'Overwrite', cls: 'danger', value: 'over' }]);
      if (v === 'over') return saveVendor(true);
      if (v === 'reload') await openVendor(S.kind, S.q.id);
    }
    throw e;
  }
}
window.vendorHeader = () => {
  const q = S.q, st = q.status || (S.kind === 'vq' ? 'Received' : 'Draft');
  $('#edTitle').textContent = q.doc_no ? q.doc_no : (S.newTitle || 'New ' + KIND_LABEL[S.kind]);
  $('#edTitle').classList.toggle('code', !!q.doc_no);
  $('#edStatusChip').className = 'chip pu-' + st.replace(/\s/g, ''); $('#edStatusChip').textContent = st;
  $('#edAmend').disabled = !q.id; $('#edToPo').disabled = !q.id;
  $('#edMeta').innerHTML = q.id ? `Created by <b>${esc(q.created_by || '')}</b> ${esc(dtfmt(q.created_at))}<br>Last saved by <b>${esc(q.updated_by || '')}</b> ${esc(dtfmt(q.updated_at))} · v${q.version}${q.pdf ? `<br>PDF: ${esc(q.pdf)}` : ''}`
    : 'The number is assigned from Settings › Document Numbering when you first save.';
};
onHook('editor:loaded', () => {
  if (!isVendorKind(S.kind)) return;
  const q = S.q, sel = S.kind === 'vq' ? '#v_status' : '#p_status', list = S.kind === 'vq' ? S.init.vq_statuses : S.init.po_statuses;
  $(sel).innerHTML = list.map(s => `<option>${s}</option>`).join('');
  $(sel).value = q.status || list[0];
  const locked = !!q.so_id;          // bill-to company always follows the sales order
  $('#q_entity').disabled = locked;
  $('#entLock').classList.toggle('hidden', !locked);
  $('#entLock').textContent = locked ? `🔒 From sales order ${q.so_no}` : '';
  const soLink = q.so_id ? `For sales order <a href="#" data-openso="${esc(q.so_id)}"><b>${esc(q.so_no)}</b></a>` : '<span class="muted">Not linked to a sales order</span>';
  $('#vqSoLink').innerHTML = soLink;
  $('#poLinks').innerHTML = soLink + (q.vq_no ? ` · from vendor quote <a href="#" data-openvq="${esc(q.vq_id)}"><b>${esc(q.vq_no)}</b></a>` : '');
  $$('[data-linkso]').forEach(b => b.textContent = q.so_id ? 'Change sales order' : 'Link to sales order');
  renderVendorFiles(); window.vendorHeader();
});
document.addEventListener('click', ev => {
  const a = ev.target.closest('[data-openso]'); if (a) { ev.preventDefault(); openOrderView(a.dataset.openso); return; }
  const v = ev.target.closest('[data-openvq]'); if (v) { ev.preventDefault(); (async () => { if (await leaveAnyEditorOk()) openVendor('vq', v.dataset.openvq); })(); }
});
$('#edAmend').onclick = () => S.kind === 'po' ? amendPo() : amendOrder(S.q.id);
async function amendPo() {
  if (S.dirty) { if (!await confirmDlg('Save first?', 'Save current changes before starting an amendment?', 'Save')) return; await saveDoc(); }
  if (!await confirmDlg('Amend PO', 'Use this when quantities, rates or delivery change after the PO was sent. The current PO is kept in its history; the amendment is saved as <b>' + esc(S.q.doc_no.replace(/-A\d+$/, '')) + '-A' + ((S.q.amendment || 0) + 1) + '</b> and starts as Draft until you issue it again.', 'Start amendment')) return;
  loadVendor('po', await call('amend_vendor_po', S.q.id), true);
  toast('Amendment started: change the lines or dates, then Save and issue it.', false, 6000);
}
$('#edToPo').onclick = async () => {
  if (S.dirty) { if (!await confirmDlg('Save first?', 'Save the vendor quote before creating the PO?', 'Save')) return; await saveDoc(); }
  await poFromVq(S.q.id);
};
async function poFromVq(id) {
  const r = await call('po_from_vendor_quote', id); await ensureVendors();
  loadVendor('po', r.po, true, 'New PO from ' + (r.po.vq_no || 'vendor quote'));
  toast(r.warning || 'Check quantities, delivery date and delivery address, then Save.', !!r.warning, 7000);
}

/* ---------- link to a sales order */
document.addEventListener('click', async ev => {
  if (!ev.target.closest('[data-linkso]')) return;
  const id = await pickOrder('Link to which sales order?'); if (!id) return;
  const o = (await call('list_orders')).rows.find(x => x.id === id);
  S.q.so_id = id; S.q.so_no = o.doc_no; S.q.entity_id = o.entity_id; $('#q_entity').value = o.entity_id;
  setDirty(true); window.afterEditorLoad(); recalc();
  toast(`Linked to ${o.doc_no}. Lines added from now on can be selected from its order lines.`);
});
async function pickOrder(title) {
  const d = await call('list_orders');
  const list = d.rows.filter(r => !['Closed', 'Cancelled'].includes(r.status));
  if (!list.length) { toast('No open sales orders'); return null; }
  const cust = S.q && S.q.customer && S.q.customer.name ? S.q.customer.name.trim().toLowerCase() : '';
  return cardPicker({ title, ok: 'Use This Order', rows: list,
    show: r => ({ no: r.doc_no, party: r.customer, sub: [r.cust_po_no && 'Customer PO ' + r.cust_po_no, r.subject].filter(Boolean).join(' · '), amt: r.taxable, date: r.date,
      chips: [`<span class="chip">${esc(r.status || '')}</span>`] }),
    chips: [{ label: 'Open', test: r => r.status === 'Open' }, ...(cust ? [{ label: 'Same Customer', test: r => (r.customer || '').trim().toLowerCase() === cust }] : [])] });
}

/* ---------- pick sales order lines (what to price / buy) */
async function pickLines(soId, kind) {
  const d = await call('order_lines_for_purchase', soId);
  const rows = d.rows.map((r, i) => {
    const left = Number(r.to_buy), on = kind === 'vq' ? true : left > 0;
    return `<tr><td><input type="checkbox" data-pl="${i}"${on ? ' checked' : ''}></td><td>${esc(r.desc)}<div class="muted small">${esc([r.make, r.model].filter(Boolean).join(' / '))}</div></td>
      <td class="num">${esc(r.ordered)} <span class="muted small">${esc(r.unit)}</span></td><td class="num">${esc(r.bought)}${Number(r.draft) ? `<div class="muted small">+${esc(r.draft)} draft</div>` : ''}</td><td class="num"><b>${esc(r.to_buy)}</b></td>
      <td class="num"><input type="number" min="0" step="any" data-plq="${i}" value="${kind === 'vq' ? esc(r.ordered) : esc(r.to_buy)}" style="width:90px;text-align:right"></td></tr>`;
  }).join('');
  const v = await dialog(`${kind === 'vq' ? 'Lines to get prices for' : 'Lines to be purchased'} – ${d.order.doc_no} · ${d.order.customer}`,
    `<p class="small muted" style="margin-top:0">${kind === 'vq' ? 'Select the lines this vendor should quote for.' : 'Select the lines this vendor will supply. The quantity defaults to what is still to be purchased.'}</p>
     <div style="max-height:55vh;overflow:auto"><table class="tbl"><thead><tr><th style="top:0"><input type="checkbox" id="plAll" checked></th><th style="top:0">Item</th><th class="num" style="top:0">Ordered</th><th class="num" style="top:0">Purchased</th><th class="num" style="top:0">To Be Purchased</th><th class="num" style="top:0">Qty</th></tr></thead><tbody>${rows}</tbody></table></div>`,
    [{ label: 'Cancel', value: null }, { label: 'Continue', cls: 'primary', value: 'ok' }], { wide: true });
  if (v !== 'ok') return null;
  return d.rows.map((r, i) => ({ line_id: r.line_id, qty: $(`[data-plq="${i}"]`).value, on: $(`[data-pl="${i}"]`).checked })).filter(p => p.on && Number(p.qty) > 0);
}
document.addEventListener('change', ev => { if (ev.target.id === 'plAll') $$('#dlgBody [data-pl]').forEach(c => c.checked = ev.target.checked); });
async function vendorFromOrder(kind, soId) {
  if (!soId) { soId = await pickOrder(kind === 'vq' ? 'Vendor RFQ for which sales order?' : 'Vendor PO for which sales order?'); if (!soId) return; }
  const picks = await pickLines(soId, kind); if (!picks) return;
  if (!picks.length) return toast('No lines selected', true);
  if (!(await leaveAnyEditorOk())) return;
  await ensureVendors();
  const d = await call('vendor_doc_from_order', VK[kind], soId, picks);
  loadVendor(kind, d, true, 'New ' + KIND_LABEL[kind] + ' for ' + d.so_no);
  toast(kind === 'vq' ? 'Select the vendor, enter their rates (or import their sheet), attach their quotation, then Save.' : 'Select the vendor and enter the agreed rates; the PO checks on the right show margin and quantities.', false, 7000);
}
$('#ovVq').onclick = () => vendorFromOrder('vq', DD.ov.order.id);
$('#ovPo').onclick = () => vendorFromOrder('po', DD.ov.order.id);

/* ---------- vendor files (their quotation / signed PO acceptance) */
function renderVendorFiles() {
  const q = S.q;
  $$('[data-vfilelist]').forEach(box => {
    const role = box.dataset.vfilelist;
    const files = (q.attachments || []).filter(a => a.role === role || a.role === role + '_previous');
    const pend = PU.pendingFile && PU.pendingFile.role === role;
    box.innerHTML = (pend ? `<div class="att"><b>${esc(PU.pendingFile.name)}</b><span class="muted small">will be attached when you Save</span></div>` : '') +
      (files.map(a => `<div class="att">${a.role.endsWith('_previous') ? '<span class="attrole old">earlier</span>' : ''}<a href="#" data-vopen="${esc(a.name)}">📄 ${esc(a.label || a.name)}</a><span class="muted small">${esc(a.added_by || '')} ${esc((a.added_at || '').slice(0, 10))}</span><button class="iconbtn" data-vdel="${esc(a.name)}" title="Remove">✕</button></div>`).join('')
        || (pend ? '' : '<div class="muted small">Not uploaded yet.</div>'));
  });
  $$('[data-vfile]').forEach(b => { const has = (q.attachments || []).some(a => a.role === b.dataset.vfile); b.textContent = has ? '📄 Replace' : '📄 Upload'; });
}
const vfInput = document.createElement('input'); vfInput.type = 'file'; vfInput.className = 'hidden'; document.body.appendChild(vfInput);
document.addEventListener('click', ev => {
  const b = ev.target.closest('[data-vfile]'); if (!b) return;
  vfInput.dataset.role = b.dataset.vfile; vfInput.click();
});
vfInput.onchange = async () => {
  const f = vfInput.files[0]; vfInput.value = ''; if (!f) return;
  const role = vfInput.dataset.role;
  if (!S.q.id) { PU.pendingFile = { name: f.name, b64: await readFileB64(f), role }; setDirty(true); renderVendorFiles(); return; }
  toast('Uploading ' + f.name + '…');
  S.q.attachments = await call('attach_vendor_file', VK[S.kind], S.q.id, f.name, await readFileB64(f), role);
  renderVendorFiles(); toast('Saved with ' + S.q.doc_no);
};
document.addEventListener('click', async ev => {
  const o = ev.target.closest('[data-vopen]');
  if (o) { ev.preventDefault(); const kind = o.dataset.vkind || VK[S.kind], id = o.dataset.vid || S.q.id; call('open_vendor_file', kind, id, o.dataset.vopen); return; }
  const d = ev.target.closest('[data-vdel]'); if (!d) return;
  const kind = VK[S.kind], id = S.q.id, name = d.dataset.vdel, entry = (S.q.attachments || []).find(a => a.name === name) || { name };
  S.q.attachments = await call('remove_vendor_file', kind, id, name); renderVendorFiles();
  undoToast(`Removed ${name}`, async () => { const a = await call('restore_vendor_file', kind, id, entry); if (S.q && S.q.id === id) { S.q.attachments = a; renderVendorFiles(); } toast(`${name} restored`); });
});

/* ---------- the Checks box of every document of the editor: what it needs before saving and before issue, and what to look at.
   Of a PO also its margin and quantities */
const CHECK_TITLE = { quote: 'Quotation Checks', so: 'Sales Order Checks', vq: 'Vendor Quotation Checks', po: 'PO Checks', pi: 'Proforma Checks', inv: 'Invoice Checks', cn: 'Credit Note Checks' };
const CHECK_GROUP = [['error', 'err', 'Needed before saving'], ['issue', 'warn', 'Needed before issue'], ['warn', 'warn', 'Please check']];
const checkBox = w => w.row !== undefined ? $(`#itemsTable tr[data-i="${w.row}"] [data-k="${w.field || 'desc'}"]`) : w.field ? Object.keys(F).filter(id => F[id] === w.field).map(id => $('#' + id)).concat($('#p_' + w.field), $('#q_' + w.field)).find(el => el && el.offsetParent) : null;
function paintChecks(warnings) {
  const box = $('#docChecks');
  $$('#view-editor .needed').forEach(el => { el.classList.remove('needed'); el.removeAttribute('aria-invalid'); });
  box.innerHTML = CHECK_GROUP.map(([level, cls, head]) => {
    const rows = warnings.map((w, i) => [w, i]).filter(([w]) => w.level === level);
    return rows.length ? `<h4 class="ckh">${head}</h4>` + rows.map(([w, i]) => { const go = !!checkBox(w); return `<div class="alert ${cls} small">${go ? `<button type="button" class="link" data-check="${i}">${esc(w.msg)}</button>` : esc(w.msg)}</div>`; }).join('') : '';
  }).join('');
  if (!warnings.some(w => w.level === 'error')) box.insertAdjacentHTML('afterbegin', `<div class="alert ok small">${warnings.length ? 'Nothing is needed before saving.' : 'No problems found.'}</div>`);
  warnings.filter(w => w.level !== 'warn').forEach(w => { const el = checkBox(w); if (el) { el.classList.add('needed'); el.setAttribute('aria-invalid', 'true'); } });
  box.onclick = ev => { const b = ev.target.closest('[data-check]'), el = b && checkBox(warnings[+b.dataset.check]); if (el) { el.scrollIntoView({ block: 'center' }); el.focus(); } };
}
let checksAsked = 0, checksOf = '';
const runChecks = debounce(async () => {
  if (S.view !== 'editor' || !S.q) return;
  const q = S.q, kind = S.kind, done = $('#view-editor').classList.contains('locked') || ['Closed', 'Cancelled', 'Lost', 'Revised'].includes(q.status);      // nothing is filled in any more
  $('#checksCard').classList.toggle('hidden', done && kind !== 'po'); $('#checksTitle').textContent = CHECK_TITLE[kind];
  if (done && kind !== 'po') { paintChecks([]); return; }
  const n = ++checksAsked;
  let r; try { r = await call('document_checks', kind, q); } catch (e) { uiErr(e, 'purchase.checks'); return; }
  if (n !== checksAsked || q !== S.q || kind !== S.kind) return;      // asked again, or another document was opened meanwhile
  paintChecks(r.warnings);
  if (kind !== 'po') return;
  const lines = Object.entries(r.lines || {});
  const minM = Number(S.init.app.min_margin_pct ?? 10);
  $('#docChecks').insertAdjacentHTML('beforeend', (lines.length ? `<table class="tbl" style="margin-top:6px"><thead><tr><th style="top:0">Line</th><th class="num" style="top:0">Sell</th><th class="num" style="top:0">Margin</th><th class="num" style="top:0">To Be Purchased</th></tr></thead><tbody>${lines.map(([i, l]) => {
      const it = S.q.items[+i] || {}, m = l.margin_pct === '' ? null : Number(l.margin_pct);
      return `<tr><td title="${esc(it.desc || '')}">${esc((it.desc || '').split('\n')[0].slice(0, 28))}</td><td class="num">${money(l.sell_rate)}</td><td class="num ${m === null ? '' : m < 0 ? 'errc' : m < minM ? 'warnc' : 'okc'}">${m === null || !Number(it.rate) ? '—' : m.toFixed(1) + '%'}</td><td class="num">${esc(l.to_buy)}</td></tr>`;
    }).join('')}</tbody></table>` : (S.q.so_id ? '' : '<div class="small muted">Link the PO to a sales order to check margin and quantities.</div>')));
}, 400);
onHook('recalc:after', runChecks);
onHook('editor:loaded', () => {
  const now = `${S.kind}:${(S.q && S.q.id) || ''}`;
  if (now !== checksOf) { checksOf = now; $('#docChecks').innerHTML = ''; $$('#view-editor .needed').forEach(el => { el.classList.remove('needed'); el.removeAttribute('aria-invalid'); }); }      // what was said of the document before
  runChecks();
});
$('#view-editor').addEventListener('input', runChecks);
$('#view-editor').addEventListener('change', runChecks);

/* ================================================================== VENDOR QUOTATIONS register */
VIEW_HOOKS.vqs = loadVqs;
async function loadVqs() {
  try {
    const d = await call('list_vendor_docs', 'vendor_quote'); PU.vqs = d.rows; PU.vqIssues = d.issues;
    PU.sel = new Set([...PU.sel].filter(id => PU.vqs.some(r => r.id === id)));
    if (!$('#vqStatus').options.length) $('#vqStatus').innerHTML = '<option value="">All Statuses</option>' + [...S.init.vq_statuses, 'Expired'].map(s => `<option>${s}</option>`).join('');
    renderVqs();
  } catch (e) { uiErr(e, 'purchase.js:188'); }
}
function renderVqs() {
  const q = $('#vqSearch').value.trim().toLowerCase(), st = $('#vqStatus').value, today = todayISO(), soon = addDays(today, 7);
  const rows = PU.vqs.filter(r => (!st || r.display_status === st) && (!q || [r.doc_no, r.vendor, r.vendor_ref_no, r.so_no, r.customer, r.subject].join(' ').toLowerCase().includes(q)));
  const open = PU.vqs.filter(r => ['Received', 'Under review'].includes(r.display_status));
  $('#vqKpis').innerHTML = [['Vendor RFQs & quotes', PU.vqs.length], ['Awaiting decision', open.length], ['Selected', PU.vqs.filter(r => r.status === 'Selected').length],
  ['Expiring in 7 days', open.filter(r => r.valid_until && r.valid_until <= soon).length], ['Expired', PU.vqs.filter(r => r.display_status === 'Expired').length]]
    .map(([l, v]) => `<div class="kpi"><div class="l">${esc(l)}</div><div class="v">${v}</div></div>`).join('');
  $('#vqIssues').innerHTML = PU.vqIssues.length ? `<div class="alert warn"><b>Shared-folder checks:</b><ul>${PU.vqIssues.map(i => `<li>${esc(i)}</li>`).join('')}</ul></div>` : '';
  $('#vqTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}">
    <td><input type="checkbox" data-vsel${PU.sel.has(r.id) ? ' checked' : ''}></td>
    <td style="white-space:nowrap"><span class="qno" data-vact="open">${esc(r.doc_no)}</span>${r.duplicate_no ? ' <span class="flag-dup">DUPLICATE No.</span>' : ''}</td>
    <td style="white-space:nowrap">${dfmt(r.date)}</td>
    <td>${esc(r.vendor)}</td>
    <td>${esc(r.vendor_ref_no)}${r.file ? ` <a href="#" data-vopen="${esc(r.file)}" data-vkind="vendor_quote" data-vid="${esc(r.id)}" title="Open the vendor's quotation">📄</a>` : ''}${r.vendor_ref_date ? `<div class="small muted">${dfmt(r.vendor_ref_date)}</div>` : ''}</td>
    <td>${r.so_no ? `<a href="#" data-openso="${esc(r.so_id)}">${esc(r.so_no)}</a><div class="small muted">${esc(r.customer)}</div>` : '<span class="muted small">—</span>'}</td>
    <td style="white-space:nowrap${r.display_status === 'Expired' ? ';color:var(--err);font-weight:600' : ''}">${dfmt(r.valid_until)}</td>
    <td class="num">${r.lines}</td><td class="num"><b>${money(r.taxable)}</b></td>
    <td>${puChip(r.display_status)}${(r.po_nos || []).length ? `<div class="small muted">PO ${esc(r.po_nos.join(', '))}</div>` : ''}</td>
    <td class="act"><button class="btn sm" data-vact="topo" title="Create a vendor PO from this quotation">→ PO</button><button class="btn sm" data-vact="open">Open</button><button class="iconbtn" data-vact="more">⋯</button></td></tr>`).join('');
  $('#vqEmpty').classList.toggle('hidden', rows.length > 0);
  $('#vqCompare').disabled = PU.sel.size < 2; $('#vqCompare').textContent = `⇆ Compare selected${PU.sel.size ? ' (' + PU.sel.size + ')' : ''}`;
}
['#vqSearch', '#vqStatus'].forEach(s => $(s).addEventListener('input', renderVqs));
$('#vqNew').onclick = () => newVendor('vq');
$('#vqImport').onclick = async () => { await newVendor('vq'); openImport(); };
$('#vqFromSo').onclick = () => vendorFromOrder('vq');
$('#vqTable tbody').addEventListener('change', ev => { if (ev.target.dataset.vsel === undefined) return; const id = ev.target.closest('tr').dataset.id; ev.target.checked ? PU.sel.add(id) : PU.sel.delete(id); renderVqs(); });
$('#vqTable tbody').addEventListener('click', async ev => {
  const el = ev.target.closest('[data-vact]'); if (!el) return;
  const id = el.closest('tr').dataset.id, r = PU.vqs.find(x => x.id === id);
  if (el.dataset.vact === 'open') openVendor('vq', id);
  if (el.dataset.vact === 'topo') poFromVq(id);
  if (el.dataset.vact === 'more') {
    const btns = [{ label: 'Close', value: null }, ...S.init.vq_statuses.filter(s => s !== r.status).map(s => ({ label: 'Mark ' + s.toLowerCase(), value: s }))];
    if (!(r.po_nos || []).length) btns.push({ label: 'Delete', cls: 'danger', value: 'del' });
    const v = await dialog(r.doc_no, `<p>${esc(r.vendor)} · ${puChip(r.display_status)}</p>`, btns);
    if (!v) return;
    if (v === 'del') { if (await confirmDlg('Delete', `Delete <b>${esc(r.doc_no)}</b>? A backup copy is kept.`, 'Delete', 'danger')) await call('delete_vendor_doc', 'vendor_quote', id); }
    else { try { await call('set_vendor_status', 'vendor_quote', id, v, {}); } catch (e) { uiErr(e, 'purchase.onclick'); return loadVqs && loadVqs(); } }
    loadVqs();
  }
});

/* ---------- comparison and award */
$('#vqCompare').onclick = () => compareVqs([...PU.sel]);
// warn when the quotations are not like-for-like: different freight, delivery, payment or GST on a line
function termsDiff(c) {
  const cols = c.cols;
  const norm = s => String(s || '').trim().toLowerCase().replace(/\s+/g, ' ');
  const diff = [['Freight / packing', 'freight'], ['Delivery', 'delivery_period'], ['Payment', 'payment_terms']]
    .filter(([, k]) => new Set(cols.map(x => norm(x[k]))).size > 1).map(([l]) => l);
  const gstRows = c.rows.filter(r => new Set(r.offers.filter(Boolean).map(o => Number(o.gst_pct || 0))).size > 1).length;
  if (gstRows) diff.push(`GST % on ${gstRows} line${gstRows > 1 ? 's' : ''}`);
  return diff.length ? `<div class="alert warn small terms-diff">The quotations differ in <b>${diff.join(', ')}</b> – the lowest rate may not be the lowest landed cost. Check the rows at the bottom before awarding.</div>` : '';
}
async function compareVqs(ids) {
  const c = await call('compare_vendor_quotes', ids), minM = Number(c.min_margin || 0);
  const colHead = c.cols.map(k => `<th class="num" style="top:0">${esc(k.vendor)}<div class="small" style="text-transform:none;font-weight:400">${esc(k.doc_no)}${k.vendor_ref_no ? ' · ' + esc(k.vendor_ref_no) : ''}</div></th>`).join('');
  const body = c.rows.map((r, ri) => `<tr><td>${esc(r.desc)}<div class="muted small">${esc([r.make, r.model].filter(Boolean).join(' / '))} · ${esc(r.qty)} ${esc(r.unit)}</div></td>
    <td class="num">${r.sell_rate ? money(r.sell_rate) : '<span class="muted">—</span>'}</td>
    ${r.offers.map((o, ci) => o ? `<td class="num ${ci === r.l1 ? 'l1' : ''}"><label class="award"><input type="radio" name="aw${ri}" value="${ci}"${ci === r.award ? ' checked' : ''}> ${money(o.rate)}<span class="gst" title="GST % on this vendor's line">${esc(Number(o.gst_pct || 0))}%</span></label><div class="muted small">${money(o.amount)}${ci === r.l1 ? ' · L1' : ''}</div></td>` : '<td class="num muted">not quoted</td>').join('')}
    <td class="num" data-mg="${ri}"></td></tr>`).join('');
  const foot = (label, f) => `<tr><td colspan="2"><b>${label}</b></td>${c.cols.map(f).join('')}<td></td></tr>`;
  const html = `<p class="small muted" style="margin-top:0">${c.so_no ? `For sales order <b>${esc(c.so_no)}</b>. ` : ''}Rates are per unit after discount, before GST. <b>L1</b> (lowest) is ticked for each line; change the tick to award a line to another vendor. Margin uses the sales order's selling rate (minimum ${minM}%).</p>
    <div style="overflow:auto;max-height:58vh"><table class="tbl cmpq"><thead><tr><th style="top:0">Item</th><th class="num" style="top:0">Sell Rate</th>${colHead}<th class="num" style="top:0">Margin</th></tr></thead><tbody>${body}</tbody>
    <tfoot>${foot('Taxable value (all lines quoted)', k => `<td class="num"><b>${money(k.taxable)}</b><div class="muted small">${k.lines_quoted} of ${c.lines} lines</div></td>`)}
    ${foot('Payment', k => `<td class="num small">${esc(k.payment_terms) || '—'}</td>`)}${foot('Delivery', k => `<td class="num small">${esc(k.delivery_period) || '—'}</td>`)}
    ${foot('Freight / warranty', k => `<td class="num small">${esc([k.freight, k.warranty].filter(Boolean).join(' · ')) || '—'}</td>`)}${foot('Valid until', k => `<td class="num small">${dfmt(k.valid_until) || '—'}</td>`)}</tfoot></table></div>
    ${termsDiff(c)}<div id="awSum" class="small" style="margin-top:8px"></div>`;
  const p = dialog('Compare Vendor Quotes', html, [{ label: 'Close', value: null }, { label: 'Create POs for the Selected Vendors', cls: 'primary', value: 'go' }], { wide: true });
  const paint = () => {
    const per = {}; let total = 0;
    c.rows.forEach((r, ri) => {
      const x = $(`input[name="aw${ri}"]:checked`), cell = $(`[data-mg="${ri}"]`); if (!x) { cell.textContent = ''; return; }
      const o = r.offers[+x.value]; per[+x.value] = (per[+x.value] || 0) + Number(o.amount); total += Number(o.amount);
      const m = r.sell_rate ? (Number(r.sell_rate) - Number(o.rate)) / Number(r.sell_rate) * 100 : null;
      cell.innerHTML = m === null ? '—' : `<span class="${m < 0 ? 'errc' : m < minM ? 'warnc' : 'okc'}">${m.toFixed(1)}%</span>`;
    });
    $('#awSum').innerHTML = `Selected: <b>₹ ${money(total)}</b> taxable → ${Object.entries(per).map(([ci, v]) => `${esc(c.cols[ci].vendor)} ₹ ${money(v)}`).join(' · ') || 'nothing'} (one draft PO per vendor).`;
  };
  const box = $('#dlgBody'); box.addEventListener('change', paint);
  try { paint(); if (await p !== 'go') return; } finally { box.removeEventListener('change', paint); }      // every dialog uses the same box
  const awards = {}; c.rows.forEach((r, ri) => { const x = $(`input[name="aw${ri}"]:checked`); if (x) awards[r.key] = +x.value; });
  if (!Object.keys(awards).length) return toast('No selection', true);
  const made = await call('create_pos_from_award', ids, awards);
  toast(`Created ${made.length} draft PO${made.length > 1 ? 's' : ''}: ${made.map(m => m.doc_no + ' (' + m.vendor + ')').join(', ')}. Check and issue them.`, false, 9000);
  PU.sel.clear(); goTab('pos');
}

/* ================================================================== VENDOR POs register */
VIEW_HOOKS.pos = loadPos;
async function loadPos() {
  try {
    const d = await call('list_vendor_docs', 'vendor_po'); PU.pos = d.rows; PU.poIssues = d.issues;
    if (!$('#poStatus').options.length) {
      $('#poStatus').innerHTML = '<option value="">All Statuses</option><option value="open">Open (not delivered)</option>' + S.init.po_statuses.map(s => `<option>${s}</option>`).join('');
      $('#poEntity').innerHTML = '<option value="">All companies</option>' + S.init.entities.map(e => `<option value="${esc(e.id)}">${esc(e.short)}</option>`).join('');
    }
    renderPos();
  } catch (e) { uiErr(e, 'purchase.js:289'); }
}
const PO_OPEN = ['Draft', 'Issued', 'Accepted', 'Partly delivered'];
function renderPos() {
  const q = $('#poSearch').value.trim().toLowerCase(), st = $('#poStatus').value, en = $('#poEntity').value, today = todayISO(), soon = addDays(today, 7);
  const rows = PU.pos.filter(r => (!st || (st === 'open' ? PO_OPEN.includes(r.status) : r.status === st)) && (!en || r.entity_id === en) && (!$('#poType').value || ($('#poType').value === 'work') === !!r.work_type) &&
    (!q || [r.doc_no, r.vendor, r.so_no, r.customer, r.vq_no, r.vendor_ref_no, r.subject].join(' ').toLowerCase().includes(q)));
  const open = PU.pos.filter(r => PO_OPEN.includes(r.status));
  const sum = a => a.reduce((s, r) => s + Number(r.taxable || 0), 0);
  $('#poKpis').innerHTML = [['Open POs (taxable)', '₹ ' + money(sum(open))], ['Drafts to issue', PU.pos.filter(r => r.status === 'Draft').length],
  ['Awaiting vendor acceptance', PU.pos.filter(r => r.status === 'Issued').length], ['Delivery due in 7 days', open.filter(r => r.delivery_date && r.delivery_date >= today && r.delivery_date <= soon).length],
  ['Overdue deliveries', PU.pos.filter(r => r.overdue).length]].map(([l, v]) => `<div class="kpi"><div class="l">${esc(l)}</div><div class="v">${v}</div></div>`).join('');
  $('#poIssues').innerHTML = PU.poIssues.length ? `<div class="alert warn"><b>Shared-folder checks:</b><ul>${PU.poIssues.map(i => `<li>${esc(i)}</li>`).join('')}</ul></div>` : '';
  $('#poTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}">
    <td style="white-space:nowrap"><span class="qno" data-pact="open">${esc(r.doc_no)}</span>${r.duplicate_no ? ' <span class="flag-dup">DUPLICATE No.</span>' : ''}${r.work_type ? '<div class="small muted">Work order</div>' : ''}</td>
    <td style="white-space:nowrap">${dfmt(r.date)}</td><td>${esc(r.vendor)}</td>
    <td>${r.so_no ? `<a href="#" data-openso="${esc(r.so_id)}">${esc(r.so_no)}</a><div class="small muted">${esc(r.customer)}</div>` : '<span class="muted small">—</span>'}</td>
    <td>${r.vq_no ? `<a href="#" data-openvq="${esc(r.vq_id)}">${esc(r.vq_no)}</a>` : '<span class="muted small">—</span>'}</td>
    <td class="num"><b>${money(r.taxable)}</b><div class="small muted">${money(r.grand_total)} with GST</div></td>
    <td style="white-space:nowrap${r.overdue ? ';color:var(--err);font-weight:600' : ''}">${dfmt(r.delivery_date)}${r.overdue ? '<div class="small">overdue</div>' : ''}</td>
    <td>${puChip(r.status)}</td>
    <td style="white-space:nowrap">${r.acceptance_date ? dfmt(r.acceptance_date) : '<span class="muted small">—</span>'}${r.file ? ` <a href="#" data-vopen="${esc(r.file)}" data-vkind="vendor_po" data-vid="${esc(r.id)}" title="Signed acceptance">📄</a>` : ''}</td>
    <td class="act"><button class="btn sm" data-pact="pdf">PDF</button><button class="btn sm" data-pact="open">Open</button><button class="iconbtn" data-pact="more">⋯</button></td></tr>`).join('');
  $('#poEmpty').classList.toggle('hidden', rows.length > 0);
}
['#poSearch', '#poStatus', '#poEntity', '#poType'].forEach(s => $(s).addEventListener('input', renderPos));
$('#poNew').onclick = () => newVendor('po');
$('#poFromSo').onclick = () => vendorFromOrder('po');
$('#poFromVq').onclick = async () => {
  const d = await call('list_vendor_docs', 'vendor_quote');
  const list = d.rows.filter(r => r.status !== 'Rejected');
  if (!list.length) return toast('No vendor quotes yet');
  const id = await cardPicker({ title: 'Vendor PO from which vendor quote?', ok: 'Create PO', rows: list,
    show: r => ({ no: r.doc_no, party: r.vendor, sub: r.so_no ? 'For ' + r.so_no : 'No sales order', amt: r.taxable, date: r.date, chips: [`<span class="chip">${esc(r.display_status || r.status || '')}</span>`] }),
    chips: [{ label: 'Accepted', test: r => /accept|award/i.test(r.display_status || r.status || '') }, { label: 'With a Sales Order', test: r => !!r.so_no }] });
  if (id) poFromVq(id);
};
$('#poTable tbody').addEventListener('click', async ev => {
  const el = ev.target.closest('[data-pact]'); if (!el) return;
  const id = el.closest('tr').dataset.id, r = PU.pos.find(x => x.id === id);
  if (el.dataset.pact === 'open') openVendor('po', id);
  if (el.dataset.pact === 'pdf') { const p = await call('export_vendor_po_pdf', id, true); toast('PDF saved: ' + p.path, false, 6000); }
  if (el.dataset.pact === 'more') poMore(r);
});
async function poMore(r) {
  const next = { Draft: ['Issued'], Issued: ['Accepted', 'Partly delivered', 'Delivered'], Accepted: ['Partly delivered', 'Delivered'], 'Partly delivered': ['Delivered'], Delivered: ['Closed'] }[r.status] || [];
  const btns = [{ label: 'Close', value: null }, ...next.map(s => ({ label: { Issued: 'Mark issued (sent to vendor)', Accepted: 'Vendor accepted', 'Partly delivered': 'Partly delivered', Delivered: 'Fully delivered', Closed: 'Close' }[s], cls: s === 'Issued' ? 'primary' : '', value: s }))];
  if (!['Cancelled', 'Closed', 'Draft'].includes(r.status)) btns.push({ label: 'Cancel PO', cls: 'danger', value: 'Cancelled' });
  if (r.status === 'Draft') btns.push({ label: 'Delete Draft', cls: 'danger', value: 'del' });
  const v = await dialog(r.doc_no, `<p>${esc(r.vendor)} · ${puChip(r.status)}</p><p class="small muted">An issued PO cannot be deleted or put back to Draft: cancel it (the number stays used) or use Amend for changes.</p>`, btns);
  if (!v) return;
  if (v === 'del') { if (await confirmDlg('Delete draft', `Delete draft <b>${esc(r.doc_no)}</b>?`, 'Delete', 'danger')) await call('delete_vendor_doc', 'vendor_po', r.id); return loadPos(); }
  const extra = {};
  if (v === 'Accepted') { const d = await dialog('Vendor accepted', `<label class="f">Date of Acceptance<input type="date" value="${todayISO()}"></label><p class="small muted">Upload their signed copy in the PO Editor (Signed PO acceptance).</p>`, [{ label: 'Cancel', value: null }, { label: 'Save', cls: 'primary', value: '__input' }]); if (!d) return; extra.acceptance_date = d; }
  if (v === 'Cancelled') { const why = await promptDlg('Cancel PO', 'Reason (shown in the PO history)'); if (why === null) return; extra.status_reason = why; }
  if (v === 'Delivered') extra.delivered_on = todayISO();
  try { await call('set_vendor_status', 'vendor_po', r.id, v, extra); toast(r.doc_no + ': ' + v); } catch (e) { uiErr(e, 'purchase.poMore'); /* message already shown */ } loadPos();
}

/* ---------- open documents listed in the Order View */
document.addEventListener('click', ev => {
  const a = ev.target.closest('[data-opendoc]'); if (!a) return; ev.preventDefault();
  const k = a.dataset.kind === 'vendor_quote' ? 'vq' : a.dataset.kind === 'vendor_po' ? 'po' : null;
  if (k) openVendor(k, a.dataset.opendoc);
});
