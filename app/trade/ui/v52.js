/* Apex v5.2: Office › Letters. The letter register, the letter editor (a focused editor: paragraphs, headings, bold /
   italic / underline, lists, alignment, tables, photos, page breaks; pasting from Word, Excel and email keeps the structure
   and drops fonts and colours) and the letterhead. The server cleans every body again before it is saved or printed. */

(() => {
  VI.office = { o: '<rect class="o" x="3.5" y="5.5" width="17" height="13" rx="2.5"/><path class="o" d="M4.8 7.2l7.2 5.6 7.2-5.6"/>',
    f: '<rect class="f" x="3.5" y="5.5" width="17" height="13" rx="2.5"/>', d: '<path class="d" d="M4.8 7.2l7.2 5.6 7.2-5.6"/>' };
  const at = NAV3.findIndex(m => m.g === 'billing');
  NAV3.splice(at + 1, 0, { g: 'office', name: 'Office', icon: 'office', cats: [
    { c: 'Letters', d: 'Letters on the company letterhead', pages: [['Letters', 'letters'], ['Letterhead', 'letterhead']] }] });
  DOC_TABS.push(['letteredit', 'Letter', 'office']);
  V5_TREE.office = [['Letters', 'Write, issue and find letters', ['letters']], ['Letterhead', 'What prints on every letter', ['letterhead']]];
})();
['letters', 'letteredit', 'letterhead'].forEach(p => { TAB_AREAS[p] = 'letter'; });
LEAVE_GUARDS.push(async view => {        // leaving a letter with unsaved changes
  if (S.view !== 'letteredit' || view === 'letteredit' || !LT.dirty || !LT.d || !ltEditable()) return true;
  const r = await dialog('Unsaved letter', '<p>This letter has changes that are not saved.</p>',
    [{ label: 'Stay', value: 'stay' }, { label: 'Discard changes', cls: 'danger', value: 'drop' }, { label: 'Save', cls: 'primary', value: 'save' }]);
  if (r === 'stay' || r === undefined || r === null) return false;
  if (r === 'save' && !(await ltSave(true))) return false;
  LT.dirty = false;
  return true;
});

const LT = { rows: [], types: null, d: null, dirty: false, imgs: {}, pvT: 0, pvSeq: 0, pvOn: true, range: null, img: null };
const ltEsc = s => esc(s == null ? '' : String(s));
const ltDate = v => (v ? dfmt(String(v).slice(0, 10)) : '—');
const ltEditable = () => !!LT.d && (LT.d.status || 'Draft') === 'Draft' && can('letter', 'E');
async function ltTypes(force) { if (!LT.types || force) LT.types = await call('list_letter_types'); return LT.types; }

/* ================================================================== REGISTER */
VIEW_HOOKS.letters = ltLoad;
async function ltLoad() {
  try { [LT.rows] = await Promise.all([call('list_letters'), ltTypes(true)]); } catch (e) { uiErr(e, 'v52.ltLoad'); LT.rows = LT.rows || []; }
  const g = $('#ltGroup'), cur = g.value;
  g.innerHTML = '<option value="">All kinds</option>' + (LT.types ? LT.types.groups : []).map(x => `<option${x === cur ? ' selected' : ''}>${ltEsc(x)}</option>`).join('');
  ltRender();
}
function ltRender() {
  const q = $('#ltSearch').value.toLowerCase().trim(), g = $('#ltGroup').value, st = $('#ltStatus').value;
  const rows = LT.rows.filter(r => (!g || r.group === g) && (!st || r.status === st) &&
    (!q || [r.doc_no, r.to, r.subject, r.type, r.link, r.text, r.by].join(' ').toLowerCase().includes(q)));
  $('#ltTable tbody').innerHTML = rows.map(r => `<tr class="rowlink" data-lt="${ltEsc(r.id)}"><td class="qno">${r.doc_no ? ltEsc(r.doc_no) : '<span class="muted">Draft</span>'}</td><td>${ltDate(r.date)}</td>
    <td class="small">${ltEsc(r.type)}</td><td>${ltEsc(r.to)}</td><td>${ltEsc(r.subject)}${r.photos ? ` <span class="chip" title="Photos in this letter">${r.photos} photo${r.photos > 1 ? 's' : ''}</span>` : ''}</td>
    <td class="small">${ltEsc(r.link)}</td><td>${v4chip(r.status)}${r.cancel_request && r.cancel_request.by ? ' <span class="chip warn" title="' + ltEsc(r.cancel_request.reason || '') + '">Cancel requested</span>' : ''}</td><td>${r.status !== 'Draft' ? `<button class="btn sm ghost" data-ltpdf="${ltEsc(r.id)}">PDF</button>` : ''}</td></tr>`).join('');
  $('#ltEmpty').classList.toggle('hidden', !!rows.length);
  if (rows.length === 0 && LT.rows.length) $('#ltEmpty').textContent = 'No letter matches the search.';
  if (typeof applyPerms === 'function') applyPerms();
}
['#ltSearch', '#ltGroup', '#ltStatus'].forEach(id => $(id).addEventListener(id === '#ltSearch' ? 'input' : 'change', ltRender));
$('#ltTable').addEventListener('click', e => {
  const p = e.target.closest('[data-ltpdf]'); if (p) { e.stopPropagation(); return v4pdf('export_letter_pdf', p.dataset.ltpdf); }
  const tr = e.target.closest('tr[data-lt]'); if (tr) ltOpenId(tr.dataset.lt);
});
$('#ltBlank').onclick = async () => { const r = await api('export_letterhead_pdf', true); if (!r.ok) toast(r.error, true); };

/* ---- a new letter: the kind, then (if it fits) the document it is about */
$('#ltNew').onclick = () => ltNew();
async function ltNew() {
  let T; try { T = await ltTypes(true); } catch (e) { uiErr(e, 'v52.ltNew'); return; }
  const html = `<p class="small muted" style="margin-top:0">Each kind starts with a ready subject and text in Apex's words; change anything before issuing.</p>
    <div class="ltpick">${T.groups.map(g => {
      const ts = T.types.filter(t => t.group === g); if (!ts.length) return '';
      return `<div class="ltpickg"><div class="ltpickh">${ltEsc(g)}</div>${ts.map(t => `<button type="button" class="lttype" data-k="${ltEsc(t.key)}"><b>${ltEsc(t.label)}</b><span>${ltEsc((t.hint || '').charAt(0).toUpperCase() + (t.hint || '').slice(1))}</span></button>`).join('')}</div>`;
    }).join('')}</div>`;
  let pick = '';
  const p = dialog('New letter: which kind?', html, [{ label: 'Cancel', value: null }, { label: 'Next', cls: 'primary', value: () => pick }], { wide: true });
  const box = $('#dlgBody .ltpick');
  box.addEventListener('click', e => { const b = e.target.closest('.lttype'); if (!b) return; pick = b.dataset.k; $$('#dlgBody .lttype').forEach(x => x.classList.toggle('sel', x === b)); });
  box.addEventListener('dblclick', e => { const b = e.target.closest('.lttype'); if (b) { pick = b.dataset.k; $('#dlgFoot .btn.primary').click(); } });
  const key = await p; if (!key) return;
  const t = T.types.find(x => x.key === key);
  let link = { kind: '', id: '' };
  if (t.links && t.links.length) {
    const kinds = t.links.filter(k => k);
    const pr = dialog(`${t.label}: what is it about?`, `<p class="small muted" style="margin-top:0">Select the document and Apex fills in the addressee, numbers and dates. Or start without one.</p>
      <div class="grid g6"><label class="f span2">Kind of document<select id="ltLk">${kinds.map(k => `<option value="${k}">${ltEsc(T.link_labels[k] || k)}</option>`).join('')}</select></label>
      <label class="f span4">Find<input type="text" id="ltLq" placeholder="Number, customer, vendor, subject"></label></div>
      <select id="ltLl" size="11" style="width:100%;margin-top:8px" aria-label="Documents"></select><div class="small muted" id="ltLn" style="margin-top:4px"></div>`,
      [{ label: 'Cancel', value: null }, { label: 'Start without a document', value: 'none' }, { label: 'Next', cls: 'primary', value: () => ({ kind: $('#ltLk').value, id: $('#ltLl').value }) }], { wide: true });
    let seq = 0;
    const fill = async () => {
      const my = ++seq, kind = $('#ltLk').value;
      const res = await api('list_letter_links', kind, $('#ltLq').value);
      if (my !== seq || !$('#ltLl')) return;
      if (!res.ok) { $('#ltLl').innerHTML = ''; $('#ltLn').textContent = res.error; return; }
      const rows = res.data;
      $('#ltLl').innerHTML = rows.map((r, i) => `<option value="${ltEsc(r.id)}"${i === 0 ? ' selected' : ''}>${ltEsc(r.no)}${r.date ? ' · ' + ltDate(r.date) : ''} · ${ltEsc(r.party)}${r.about ? ' · ' + ltEsc(r.about) : ''}</option>`).join('');
      $('#ltLn').textContent = rows.length ? '' : `No ${(T.link_labels[kind] || kind).toLowerCase()} found that you can open.`;
    };
    $('#ltLk').onchange = fill; let qt = 0; $('#ltLq').oninput = () => { clearTimeout(qt); qt = setTimeout(fill, 220); };
    $('#ltLl').ondblclick = () => $('#dlgFoot .btn.primary').click();
    fill();
    const v = await pr; if (!v) return;
    if (v !== 'none') { if (!v.id) return toast('Choose the document, or start without one.', true); link = v; }
  }
  let parts = null;
  if ((t.parts || []).length) {
    parts = await dialog(`${t.label}: what should it contain?`, t.parts.map(p => `<label style="display:flex;gap:8px;align-items:center;padding:5px 0"><input type="checkbox" data-ltp="${ltEsc(p.key)}"${p.on ? ' checked' : ''}> ${ltEsc(p.label)}</label>`).join(''),
      [{ label: 'Cancel', value: null }, { label: 'Start letter', cls: 'primary', value: () => Object.fromEntries($$('#dlgBody [data-ltp]').map(c => [c.dataset.ltp, c.checked])) }]);
    if (!parts) return;
  }
  const r = await api('new_letter', key, link.kind, link.id, parts); if (!r.ok) return toast(r.error, true, 7000);
  ltOpen(r.data, true);
}

/* ================================================================== EDITOR */
async function ltOpenId(id) { const r = await api('get_letter', id); if (!r.ok) return toast(r.error, true); ltOpen(r.data, false); }
async function ltOpen(d, dirty) {
  if (!(await leaveAnyEditorOk())) return;
  try { await ltTypes(); } catch (e) { toast('The list of letter kinds could not be loaded: ' + e.message, true); }
  LT.d = d; LT.imgs = Object.assign({}, LT.imgs, d._images || {}); delete LT.d._images;
  v4show('letteredit');
  ltPaint(); LT.dirty = !!dirty;
  ltPvSoon(50);
}
const ltType = () => ((LT.types && LT.types.types) || []).find(t => t.key === (LT.d || {}).type) || { label: 'Letter', links: [] };
function ltField(label, id, val, cls = 'span2', type = 'text', extra = '') { return `<label class="f ${cls}">${ltEsc(label)}<input type="${type}" id="${id}" value="${ltEsc(val)}" ${extra}></label>`; }
function ltPaint() {
  const d = LT.d, t = ltType(), ed = ltEditable(), to = d.to || {};
  $('#ltTitle').textContent = d.doc_no || (d.id ? 'Draft letter' : 'New letter');
  $('#ltChip').innerHTML = v4chip(d.status);
  $('#ltKind').textContent = t.label;
  $('#ltAbout').textContent = (d.link || {}).no ? `About ${((LT.types || {}).link_labels || {})[(d.link || {}).kind] || ''} ${(d.link || {}).no}`.trim() : '';
  const ents = (S.init && S.init.entities) || [];
  const entSel = ents.length > 1 ? `<label class="f span2">Company<select id="lt_ent">${ents.map(e => `<option value="${ltEsc(e.id)}"${e.id === d.entity_id ? ' selected' : ''}>${ltEsc(e.short || e.name || e.id)}</option>`).join('')}</select></label>` : '';
  if (t.title || d.title) {
    $('#ltHead').innerHTML = ltField('Heading (printed in the middle)', 'lt_title', d.title, 'span4') + ltField('Date', 'lt_date', d.date, 'span2', 'date') + entSel +
      ltField('Subject (optional)', 'lt_subject', d.subject, 'span6') + ltField('Opening line (optional)', 'lt_sal', d.salutation, 'span2', 'text', 'placeholder="e.g. Dear Sir / Madam,"');
  } else {
    $('#ltHead').innerHTML = ltField('Person / Kind attention', 'lt_to_name', to.name, 'span2', 'text', 'placeholder="e.g. The Executive Engineer"') +
      ltField('Designation', 'lt_to_des', to.designation, 'span2') + ltField('Date', 'lt_date', d.date, 'span2', 'date') +
      ltField('Organisation', 'lt_to_org', to.org, 'span3') + entSel +
      `<label class="f span3" style="grid-row:span 2">Address<textarea id="lt_to_addr" rows="4">${ltEsc(to.address)}</textarea></label>` +
      ltField('Subject', 'lt_subject', d.subject, 'span3') + ltField('Reference (optional)', 'lt_ref', d.reference, 'span4', 'text', 'placeholder="e.g. Your letter no. … dated …"') +
      ltField('Salutation', 'lt_sal', d.salutation, 'span2', 'text', 'list="ltSalList"') +
      '<datalist id="ltSalList"><option>Dear Sir / Madam,</option><option>Dear Sir,</option><option>Dear Madam,</option><option>Respected Sir,</option></datalist>';
  }
  const sigs = (LT.types && LT.types.signatories) || [], sg = d.signatory || {};
  const sigOpts = sigs.map(s => `<option value="${ltEsc(s.name)}"${s.name === sg.name ? ' selected' : ''}>${ltEsc(s.name)}${s.designation ? ' · ' + ltEsc(s.designation) : ''}</option>`).join('') +
    (sg.name && !sigs.some(s => s.name === sg.name) ? `<option selected value="${ltEsc(sg.name)}">${ltEsc(sg.name)}</option>` : '');
  $('#ltFoot').innerHTML = ltField('Closing', 'lt_close', d.closing, 'span2', 'text', 'list="ltCloseList"') +
    '<datalist id="ltCloseList"><option>Yours faithfully,</option><option>Yours sincerely,</option><option>Thanking you,</option><option>With regards,</option></datalist>' +
    `<label class="f span2">Signed by<select id="lt_sig"><option value="">${sigs.length ? '—' : 'No users set up'}</option>${sigOpts}</select>${sigs.length ? '' : '<span class="hint small">Admin adds the authorised signatories in Office › Letterhead.</span>'}</label>` +
    `<label class="f span2 ltcheck"><span>Signature</span><span class="row" style="gap:8px;font-weight:400"><input type="checkbox" id="lt_sign"${d.sign ? ' checked' : ''}> Print the signature image (else signed by hand)</span></label>` +
    ltField('Enclosures (optional)', 'lt_encl', d.enclosures, 'span3', 'text', 'placeholder="e.g. Offer, compliance statement, brochures"') +
    ltField('Copy to (optional)', 'lt_cc', d.copy_to, 'span3');
  ltSetBody(d.body || '');
  $$('#ltHead input, #ltHead select, #ltHead textarea, #ltFoot input, #ltFoot select').forEach(el => { el.disabled = !ed; });
  $('#ltBody').contentEditable = ed ? 'true' : 'false';
  $('#ltTool').classList.toggle('hidden', !ed); ltCtx();
  const draft = (d.status || 'Draft') === 'Draft';
  $('#ltSave').classList.toggle('hidden', !ed); $('#ltIssue').classList.toggle('hidden', !ed || !can('letter', 'I'));
  $('#ltPdf').classList.toggle('hidden', draft || !d.id); $('#ltCopy').classList.toggle('hidden', !d.id);
  // v5.2.3: drafts are deleted by those who prepare letters; an issued letter is cancelled by Admin / Approver, others ask
  const req = d.status === 'Issued' ? (d.cancel_request || null) : null, cancelBy = ltCanCancel();
  const cancelLabel = draft ? 'Delete draft' : cancelBy ? 'Cancel letter' : 'Request cancellation';
  $('#ltCancel').classList.toggle('hidden', !d.id || d.status === 'Cancelled' || (draft ? !can('letter', 'E') : !cancelBy && (!can('letter', 'E') || !!req)));
  $('#ltCancel').textContent = cancelLabel;
  $('#ltMsg').innerHTML = d.status === 'Cancelled' ? `<div class="alert warn small">Cancelled${d.cancel_reason ? ': ' + ltEsc(d.cancel_reason) : ''}. The number stays used.</div>`
    : d.status === 'Issued' ? `<div class="alert ok small">Issued${d.issued_by ? ' by ' + ltEsc(d.issued_by) : ''}${d.issued_at ? ' on ' + ltDate(d.issued_at) : ''}. An issued letter is not changed; use Copy as new for a similar one.</div>`
      + (req ? `<div class="alert warn small" role="note"><b>Cancellation requested</b> by ${ltEsc(req.by || '')}${req.at ? ' on ' + ltDate(req.at) : ''}: ${ltEsc(req.reason || '')}${cancelBy ? '' : '. The Owner or an Admin will cancel it.'}</div>` : '') : '';
  ltPvShow(LT.pvOn);
  renderNav(); if (typeof applyPerms === 'function') applyPerms();
}
function ltCollect() {
  const d = { ...LT.d }, v = id => { const e = document.getElementById(id); return e ? e.value : undefined; };
  if ($('#lt_title')) d.title = v('lt_title');
  if ($('#lt_to_name')) d.to = { name: v('lt_to_name'), designation: v('lt_to_des'), org: v('lt_to_org'), address: v('lt_to_addr') };
  d.date = v('lt_date') || d.date; d.subject = v('lt_subject') ?? d.subject;
  if ($('#lt_ref')) d.reference = v('lt_ref');
  d.salutation = v('lt_sal') ?? d.salutation; d.closing = v('lt_close') ?? d.closing;
  if ($('#lt_ent')) d.entity_id = v('lt_ent');
  const sn = v('lt_sig'), sig = ((LT.types && LT.types.signatories) || []).find(s => s.name === sn);
  d.signatory = sig ? { ...sig } : (sn ? { ...(d.signatory || {}), name: sn } : { name: '', designation: '' });
  d.sign = !!($('#lt_sign') && $('#lt_sign').checked);
  d.enclosures = v('lt_encl') ?? d.enclosures; d.copy_to = v('lt_cc') ?? d.copy_to;
  d.body = ltBodyHtml();
  delete d._images;
  return d;
}
const ltMark = () => { if (!ltEditable()) return; LT.dirty = true; ltPvSoon(); };
$('#ltHead').addEventListener('input', ltMark); $('#ltFoot').addEventListener('input', ltMark); $('#ltFoot').addEventListener('change', ltMark);
$('#ltHead').addEventListener('change', ltMark);

async function ltSave(quiet) {
  if (!ltEditable()) return true;
  const from = LT.d, d = ltCollect();
  const r = await api('save_letter', d, d.id ? (d.version ?? null) : null);
  if (!r.ok) { toast(r.error, true, 8000); return false; }
  if (LT.d !== from) return true;
  const typed = JSON.stringify(ltCollect()) !== JSON.stringify(d);      // typed while it was saving: it stays, and is not saved yet
  LT.imgs = Object.assign({}, LT.imgs, r.data._images || {}); delete r.data._images;
  const sel = document.activeElement && $('#ltBody').contains(document.activeElement);
  LT.d = r.data; LT.dirty = typed;
  if (sel || typed) { $('#ltTitle').textContent = 'Draft letter'; $('#ltCopy').classList.remove('hidden'); $('#ltCancel').classList.remove('hidden'); renderNav(); }
  else ltPaint();
  if (!quiet) toast('Letter saved as a draft. The number is assigned on issue.');
  return true;
}
$('#ltSave').onclick = () => ltSave();
$('#ltBack').onclick = () => goTab('letters');
document.addEventListener('keydown', e => {
  if (S.view !== 'letteredit' || !(e.ctrlKey || e.metaKey)) return;
  if (e.key.toLowerCase() === 's') { e.preventDefault(); ltSave(); }
});
$('#ltIssue').onclick = async () => {
  if (!(await ltSave(true))) return;
  const d = LT.d;
  if (!await confirmDlg('Issue letter?', `The letter gets the next letter number (VA/LTR/…) and the PDF is made. After this it cannot be changed: corrections are made by cancelling it and issuing a new one.`, 'Issue')) return;
  const r = await api('issue_letter', d.id); if (!r.ok) { $('#ltMsg').innerHTML = `<div class="alert err small">${ltEsc(r.error)}</div>`; window.scrollTo(0, 0); return; }
  LT.imgs = Object.assign({}, LT.imgs, r.data._images || {}); delete r.data._images;
  LT.d = r.data; LT.dirty = false; ltPaint(); toast(`Letter ${r.data.doc_no} issued`);
  v4pdf('export_letter_pdf', LT.d.id);
};
$('#ltPdf').onclick = () => v4pdf('export_letter_pdf', LT.d.id);
$('#ltCopy').onclick = async () => {
  if (LT.dirty && ltEditable() && !(await ltSave(true))) return;
  const r = await api('copy_letter', LT.d.id); if (!r.ok) return toast(r.error, true);
  LT.dirty = false; ltOpen(r.data, true); toast('A new draft with the same content. Change what you need and save.');
};
const ltCanCancel = () => { const r = (me() || {}).roles || []; return r.includes('admin') || r.includes('approver') || hasF('system'); };
$('#ltCancel').onclick = async () => {
  const draft = (LT.d.status || 'Draft') === 'Draft';
  if (!draft && !ltCanCancel()) {                 // ask Admin / Approver, with the reason
    const why = await promptDlg('Request cancellation', `Why should ${LT.d.doc_no} be cancelled? The Owner or an Admin cancels it.`, (LT.d.cancel_request || {}).reason || '');
    if (!why) return;
    const r = await api('request_letter_cancel', LT.d.id, String(why)); if (!r.ok) return toast(r.error, true);
    LT.d = r.data; ltPaint(); return toast('Cancellation requested');
  }
  const why = draft ? (await confirmDlg('Delete draft', 'Delete this draft letter? Its photos stay on the main PC.', 'Delete', 'danger') ? 'draft' : null)
    : await promptDlg('Cancel letter', `Why is ${LT.d.doc_no} cancelled? (The number stays used.)`, (LT.d.cancel_request || {}).reason || '');
  if (!why) return;
  const r = await api('cancel_letter', LT.d.id, String(why)); if (!r.ok) return toast(r.error, true);
  LT.dirty = false;
  if (r.data.deleted) { toast('Draft deleted'); return goTab('letters'); }
  LT.d = r.data; ltPaint(); toast('Letter cancelled');
};

/* ---- the body editor */
const LT_TOOLS = [
  ['p', 'Text', 'Normal text'], ['h3', 'Heading', 'A heading inside the letter'], '|',
  ['bold', '<b>B</b>', 'Bold (Ctrl+B)'], ['italic', '<i>I</i>', 'Italic (Ctrl+I)'], ['underline', '<u>U</u>', 'Underline (Ctrl+U)'], '|',
  ['ul', '<svg viewBox="0 0 20 20"><circle cx="4" cy="5.5" r="1.4"/><circle cx="4" cy="10" r="1.4"/><circle cx="4" cy="14.5" r="1.4"/><path d="M8 5.5h9M8 10h9M8 14.5h9"/></svg>', 'Bullets'],
  ['ol', '<svg viewBox="0 0 20 20"><text x="1.5" y="7.5" font-size="6" stroke="none">1</text><text x="1.5" y="16" font-size="6" stroke="none">2</text><path d="M8 5.5h9M8 10h9M8 14.5h9"/></svg>', 'Numbered points'],
  ['outdent', '<svg viewBox="0 0 20 20"><path d="M9 5h8M9 10h8M9 15h8M6 7.5L3 10l3 2.5"/></svg>', 'Move the point left'],
  ['indent', '<svg viewBox="0 0 20 20"><path d="M9 5h8M9 10h8M9 15h8M3 7.5L6 10l-3 2.5"/></svg>', 'Make it a sub-point'], '|',
  ['justifyLeft', '<svg viewBox="0 0 20 20"><path d="M3 5h14M3 10h9M3 15h12"/></svg>', 'Align left'],
  ['justifyCenter', '<svg viewBox="0 0 20 20"><path d="M3 5h14M5.5 10h9M4 15h12"/></svg>', 'Centre'],
  ['justifyRight', '<svg viewBox="0 0 20 20"><path d="M3 5h14M8 10h9M5 15h12"/></svg>', 'Align right'],
  ['justifyFull', '<svg viewBox="0 0 20 20"><path d="M3 5h14M3 10h14M3 15h14"/></svg>', 'Justify (as in the letter)'], '|',
  ['table', '<svg viewBox="0 0 20 20"><rect x="2.5" y="4" width="15" height="12" rx="1.5"/><path d="M2.5 8h15M2.5 12h15M7.5 4v12M12.5 4v12"/></svg> Table', 'Insert a table'],
  ['photo', '<svg viewBox="0 0 20 20"><rect x="2.5" y="4" width="15" height="12" rx="1.5"/><circle cx="7" cy="8.5" r="1.5"/><path d="M3 15l4.5-4 3 2.5 3-3 4 4"/></svg> Photo', 'Add photos from site (or paste / drop them in)'],
  ['break', '<svg viewBox="0 0 20 20"><path d="M3 10h3M8.5 10h3M14 10h3M5 3v4h10V3M5 17v-4h10v4"/></svg>', 'Page break: what follows starts on a new page'], '|',
  ['removeFormat', '<svg viewBox="0 0 20 20"><path d="M5 4h10M10 4l-3 12M4 16l12-12"/></svg>', 'Clear bold, italic and underline'],
  ['undo', '↶', 'Undo (Ctrl+Z)'], ['redo', '↷', 'Redo (Ctrl+Y)'],
];
$('#ltTool').innerHTML = LT_TOOLS.map(x => x === '|' ? '<span class="ltsep"></span>' : `<button type="button" class="ltb" data-c="${x[0]}" title="${ltEsc(x[2])}" aria-label="${ltEsc(x[2])}">${x[1]}</button>`).join('');
const ltB = () => $('#ltBody');
function ltSaveRange() { const s = getSelection(); if (s.rangeCount && ltB().contains(s.anchorNode)) LT.range = s.getRangeAt(0).cloneRange(); }
function ltRestore() { ltB().focus(); if (LT.range) { const s = getSelection(); s.removeAllRanges(); s.addRange(LT.range); } }
function ltExec(c, v) { ltRestore(); document.execCommand('styleWithCSS', false, false); document.execCommand(c, false, v ?? null); ltAfterEdit(); }
function ltAfterEdit() { ltSaveRange(); ltMark(); ltCtx(); ltToolState(); }
$('#ltTool').addEventListener('mousedown', e => { if (e.target.closest('.ltb')) e.preventDefault(); });
$('#ltTool').addEventListener('click', async e => {
  const b = e.target.closest('.ltb'); if (!b || !ltEditable()) return;
  const c = b.dataset.c;
  if (c === 'p' || c === 'h3') return ltExec('formatBlock', c === 'h3' ? 'H3' : 'P');
  if (c === 'ul') return ltExec('insertUnorderedList');
  if (c === 'ol') return ltExec('insertOrderedList');
  if (c === 'indent' || c === 'outdent') {
    if (!ltInside('li')) return toast('Sub-points work inside a bulleted or numbered list.');
    return ltExec(c);
  }
  if (c === 'table') return ltTableDlg();
  if (c === 'photo') { ltSaveRange(); return $('#ltFile').click(); }
  if (c === 'break') return ltInsertBlock('<hr data-break="1"><p><br></p>');
  ltExec(c);
});
function ltInside(tag) { const s = getSelection(); if (!s.rangeCount) return null; let n = s.anchorNode; while (n && n !== ltB()) { if (n.nodeType === 1 && n.tagName.toLowerCase() === tag) return n; n = n.parentNode; } return null; }
function ltToolState() {
  const q = c => { try { return document.queryCommandState(c); } catch (e) { uiErr(e, 'v52.ltToolState'); return false; } };
  const blk = (() => { try { return (document.queryCommandValue('formatBlock') || '').toLowerCase(); } catch (e) { uiErr(e, 'v52.blk'); return ''; } })();
  $$('#ltTool .ltb').forEach(b => {
    const c = b.dataset.c;
    const on = ['bold', 'italic', 'underline', 'justifyLeft', 'justifyCenter', 'justifyRight', 'justifyFull'].includes(c) ? q(c)
      : c === 'ul' ? q('insertUnorderedList') : c === 'ol' ? q('insertOrderedList') : c === 'h3' ? blk === 'h3' : false;
    b.classList.toggle('on', !!on); b.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
}
document.addEventListener('selectionchange', () => { if (S.view === 'letteredit' && ltB().contains(getSelection().anchorNode)) { ltSaveRange(); ltCtx(); ltToolState(); } });
ltB().addEventListener('focus', () => { document.execCommand('defaultParagraphSeparator', false, 'p'); });
ltB().addEventListener('input', () => { ltMark(); });
ltB().addEventListener('keydown', e => {
  if (e.key === 'Tab' && ltInside('li')) { e.preventDefault(); document.execCommand(e.shiftKey ? 'outdent' : 'indent'); ltAfterEdit(); return; }
  if (e.key === 'Tab' && ltInside('td') || e.key === 'Tab' && ltInside('th')) {       // Tab moves between cells; at the end adds a row
    e.preventDefault(); const cell = ltInside('td') || ltInside('th');
    const table = cell.closest('table'), cells = () => [...table.querySelectorAll('td,th')], i = cells().indexOf(cell);
    let next = cells()[i + (e.shiftKey ? -1 : 1)];
    if (!next && !e.shiftKey) { ltTblOp('rowBelow'); next = cells()[i + 1]; }
    if (next) { const r = document.createRange(); r.selectNodeContents(next); r.collapse(false); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
    return;
  }
  if ((e.key === 'Backspace' || e.key === 'Delete') && LT.img) { e.preventDefault(); ltImgRemove(); }
  if (e.key === 'Enter' && !e.shiftKey) {
    const h = ltInside('h3'); if (!h) return;
    const s = getSelection(), r = s.getRangeAt(0), after = document.createRange(); after.setStart(r.endContainer, r.endOffset); after.setEnd(h, h.childNodes.length);
    if (after.toString().trim()) return;                 // in the middle of a heading: the usual split
    e.preventDefault(); const p = document.createElement('p'); p.innerHTML = '<br>'; h.after(p); ltCaretAt(p, false); ltAfterEdit();
  }
});

/* body in and out: photos are kept by id; their pictures (thumbnails) come from LT.imgs */
function ltSetBody(html) {
  const b = ltB(); b.innerHTML = html || '';
  $$('img[data-id]', b).forEach(im => { im.src = LT.imgs[im.dataset.id] || ''; im.alt = im.dataset.cap || 'Photo'; im.draggable = false; if (!LT.imgs[im.dataset.id]) im.classList.add('missing'); });
  LT.img = null; ltCtx();
}
function ltBodyHtml() {
  const c = ltB().cloneNode(true);
  $$('img', c).forEach(im => { im.removeAttribute('src'); im.removeAttribute('class'); im.removeAttribute('alt'); im.removeAttribute('draggable'); im.removeAttribute('style'); });
  $$('[class]', c).forEach(el => el.removeAttribute('class'));
  return c.innerHTML;
}
function $$2(q, root) { return [...(root || document).querySelectorAll(q)]; }

/* ---- pasting: keep the structure, drop the look (the server checks again) */
const LT_INLINE = new Set(['b', 'strong', 'i', 'em', 'u', 'br', 'img', 'span', 'a', 'font', 'sub', 'sup', 'small', 'big', 'mark', 'code', 'abbr', 'o:p', 'label']);
function ltAlign(el) { const a = (el.style && el.style.textAlign) || el.getAttribute('align') || ''; return ['left', 'center', 'right', 'justify'].includes(a.toLowerCase()) ? a.toLowerCase() : ''; }
function ltClean(html) {
  const doc = typeof html === 'string' ? new DOMParser().parseFromString(html, 'text/html') : html;
  $$2('script,style,meta,link,title,xml,head,noscript,iframe,object,svg,math,template', doc).forEach(x => x.remove());
  // Word: list paragraphs become list items; the bullet glyphs Word adds are removed
  $$2('span', doc).forEach(s => { if (/mso-list\s*:\s*ignore/i.test(s.getAttribute('style') || '')) s.remove(); });
  const wl = $$2('p', doc).filter(p => /MsoListParagraph/i.test(p.className) || /mso-list\s*:\s*l\d/i.test(p.getAttribute('style') || ''));
  wl.forEach(p => {
    if (p.dataset.ltDone) return;
    const run = [p]; let n = p.nextElementSibling;
    while (n && wl.includes(n)) { run.push(n); n = n.nextElementSibling; }
    const num = /^\s*(\(?\d+[.)]|[a-z][.)])/i.test(p.textContent);
    const list = doc.createElement(num ? 'ol' : 'ul');
    p.before(list);
    run.forEach(x => { x.dataset.ltDone = '1'; const li = doc.createElement('li'); li.innerHTML = x.innerHTML.replace(/^(\s|&nbsp;)*(\(?\d+[.)]|[a-z][.)]|[·•o§▪-])(\s|&nbsp;)+/i, ''); list.appendChild(li); x.remove(); });
  });
  const out = [];
  let loose = [];
  const inl = (nodes, cell) => {
    let s = '';
    for (const n of nodes) {
      if (n.nodeType === 3) { s += esc(n.textContent.replace(/[\u200b\ufeff]/g, '').replace(/\s+/g, ' ')); continue; }
      if (n.nodeType !== 1) continue;
      const t = n.tagName.toLowerCase(), st = n.getAttribute('style') || '';
      if (t === 'b' || t === 'strong') s += '<b>' + inl(n.childNodes, cell) + '</b>';
      else if (t === 'i' || t === 'em') s += '<i>' + inl(n.childNodes, cell) + '</i>';
      else if (t === 'u') s += '<u>' + inl(n.childNodes, cell) + '</u>';
      else if (t === 'br') s += '<br>';
      else if (t === 'img') { if (n.dataset && n.dataset.id && LT.imgs[n.dataset.id]) s += ltImgTag(n.dataset.id, n.dataset.w || (cell ? '100' : '50'), n.dataset.cap || ''); else LT.droppedPics = (LT.droppedPics || 0) + 1; }
      else if (['p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'blockquote', 'pre'].includes(t)) { if (s && !s.endsWith('<br>')) s += '<br>'; s += inl(n.childNodes, cell); }
      else if (t === 'td' || t === 'th') s += inl(n.childNodes, cell) + ' ';
      else if (t === 'span' && /font-weight\s*:\s*(bold|[6-9]00)/i.test(st)) s += '<b>' + inl(n.childNodes, cell) + '</b>';
      else if (t === 'span' && /font-style\s*:\s*italic/i.test(st)) s += '<i>' + inl(n.childNodes, cell) + '</i>';
      else if (t === 'span' && /text-decoration[^;]*underline/i.test(st)) s += '<u>' + inl(n.childNodes, cell) + '</u>';
      else s += inl(n.childNodes, cell);
    }
    return s;
  };
  const tidy = s => s.replace(/^(\s*<br>)+|(<br>\s*)+$/g, '').replace(/<(b|i|u)>\s*<\/\1>/g, '').trim();
  const flush = () => { if (loose.length) { const s = tidy(inl(loose)); if (s) out.push('<p>' + s + '</p>'); loose = []; } };
  const list = (el, depth) => {
    const tag = el.tagName.toLowerCase() === 'ol' ? 'ol' : 'ul'; let items = '';
    for (const k of el.children) {
      if (k.tagName.toLowerCase() !== 'li') { if (['ul', 'ol'].includes(k.tagName.toLowerCase()) && depth < 1) items += '<li>' + list(k, depth + 1) + '</li>'; continue; }
      const subs = [...k.children].filter(c => ['ul', 'ol'].includes(c.tagName.toLowerCase()));
      const rest = [...k.childNodes].filter(c => !subs.includes(c));
      items += '<li>' + (tidy(inl(rest)) || '<br>') + (depth < 1 ? subs.map(x => list(x, depth + 1)).join('') : tidy(inl(subs))) + '</li>';
    }
    return items ? `<${tag}>${items}</${tag}>` : '';
  };
  const table = el => {
    const rows = []; let width = 0;
    $$2('tr', el).forEach(tr => {
      if (tr.closest('table') !== el) return;
      const cells = [...tr.children].filter(c => ['td', 'th'].includes(c.tagName.toLowerCase()));
      if (!cells.length) return;
      const head = !!tr.closest('thead') || cells.every(c => c.tagName.toLowerCase() === 'th');
      const html = cells.slice(0, 12).map(c => { const a = ltAlign(c); return (head ? '<th' : '<td') + (a ? ` style="text-align:${a}"` : '') + '>' + tidy(inl(c.childNodes, true)) + (head ? '</th>' : '</td>'); });
      width = Math.max(width, html.length); rows.push([head && rows.every(r => r[0]), html]);
    });
    if (!rows.length) return '';
    const fix = ([h, r]) => '<tr>' + r.join('') + (h ? '<th></th>' : '<td></td>').repeat(width - r.length) + '</tr>';
    if (rows.length > 1 && !rows[0][0]) {                 // no header marked (Excel): a first row of labels over rows with numbers is one
      const txt = h => h.replace(/<[^>]+>/g, '').trim();
      const first = rows[0][1].map(txt), num = v => /^[-₹$\s]*[\d,]+(\.\d+)?\s*%?$/.test(v);
      if (first.every(v => v && !num(v)) && rows.slice(1).some(r => r[1].some(c => num(txt(c))))) rows[0] = [true, rows[0][1].map(c => c.replace(/^<td/, '<th').replace(/<\/td>$/, '</th>'))];
    }
    const H = rows.filter(r => r[0]), B = rows.filter(r => !r[0]);
    return '<table>' + (H.length ? '<thead>' + H.map(fix).join('') + '</thead>' : '') + '<tbody>' + B.map(fix).join('') + '</tbody></table>';
  };
  const blocks = nodes => {
    for (const n of nodes) {
      if (n.nodeType === 3 || (n.nodeType === 1 && LT_INLINE.has(n.tagName.toLowerCase()))) { loose.push(n); continue; }
      if (n.nodeType !== 1) continue;
      flush();
      const t = n.tagName.toLowerCase();
      if (['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'blockquote', 'pre', 'li', 'dt', 'dd'].includes(t)) {
        if (n.querySelector('table,ul,ol')) { blocks(n.childNodes); flush(); continue; }
        const a = ltAlign(n), h = ['h1', 'h2', 'h3', 'h4'].includes(t) ? 'h3' : 'p';
        let inner = tidy(inl(n.childNodes)); if (h === 'h3') inner = inner.replace(/<\/?b>/g, '');
        out.push(`<${h}${a ? ` style="text-align:${a}"` : ''}>` + inner + `</${h}>`);
      } else if (t === 'ul' || t === 'ol') { const s = list(n, 0); if (s) out.push(s); }
      else if (t === 'table') { const s = table(n); if (s) out.push(s); }
      else if (t === 'hr') out.push(n.dataset.break ? '<hr data-break="1">' : '');
      else { blocks(n.childNodes); flush(); }
    }
  };
  blocks(doc.body.childNodes); flush();
  return out.join('').replace(/(<p><\/p>){3,}/g, '<p></p><p></p>').replace(/<p><\/p>/g, '<p><br></p>');
}
function ltTextToHtml(text) {
  const t = String(text || '').replace(/\r\n?/g, '\n');
  const lines = t.split('\n').filter(l => l.length);
  if (lines.length > 1 && lines.filter(l => l.includes('\t')).length >= Math.max(2, lines.length * 0.6)) {   // copied cells (tab-separated)
    const rows = lines.map(l => l.split('\t'));
    return ltClean('<table>' + rows.map((r, i) => '<tr>' + r.map(c => i === 0 ? `<th>${esc(c)}</th>` : `<td>${esc(c)}</td>`).join('') + '</tr>').join('') + '</table>');
  }
  return t.split(/\n{2,}/).map(p => '<p>' + esc(p.trim()).replace(/\n/g, '<br>') + '</p>').join('');
}
ltB().addEventListener('paste', async e => {
  if (!ltEditable()) return;
  const cd = e.clipboardData; if (!cd) return;
  const html = cd.getData('text/html'), text = cd.getData('text/plain');
  const files = [...cd.files].filter(f => /^image\//.test(f.type));
  const doc = html ? new DOMParser().parseFromString(html, 'text/html') : null;       // parsed once
  const textual = doc && (doc.querySelector('table') || doc.body.textContent.trim());
  e.preventDefault();
  if (files.length && !textual) return ltAddPhotos(files);
  LT.droppedPics = 0;
  const clean = textual ? ltClean(doc) : ltTextToHtml(text);
  if (!clean) return;
  ltInsertBlock(clean);
  if (LT.droppedPics) toast('Pictures inside pasted text are not copied. Paste or drop the photo itself, or use Photo.', false, 6000);
});
ltB().addEventListener('dragover', e => { if ([...e.dataTransfer.types].includes('Files')) { e.preventDefault(); ltB().classList.add('drop'); } });
ltB().addEventListener('dragleave', () => ltB().classList.remove('drop'));
ltB().addEventListener('drop', e => {
  ltB().classList.remove('drop');
  const files = [...(e.dataTransfer.files || [])].filter(f => /^image\//.test(f.type));
  if (!files.length || !ltEditable()) return;
  e.preventDefault();
  const r = document.caretRangeFromPoint && document.caretRangeFromPoint(e.clientX, e.clientY);
  if (r && ltB().contains(r.startContainer)) LT.range = r;
  ltAddPhotos(files);
});
/* put pasted / inserted blocks where the cursor is: a paragraph is split there, an empty one is replaced; inside a table
   cell only text and photos go in (a table or list goes after the table) */
const ltEmpty = el => !el.textContent.replace(/\u00a0/g, ' ').trim() && !el.querySelector('img,table,hr');
function ltCaretAt(node, end = true) { const r = document.createRange(); if (node.nodeType === 3 || !['HR', 'IMG', 'TABLE'].includes(node.nodeName)) { r.selectNodeContents(node); r.collapse(!end); } else { r.setStartAfter(node); r.collapse(true); } const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
function ltInsertBlock(html) {
  ltRestore();
  const b = ltB(), s = getSelection();
  if (!s.rangeCount || !b.contains(s.anchorNode)) { const r = document.createRange(); r.selectNodeContents(b); r.collapse(false); s.removeAllRanges(); s.addRange(r); }
  const r = s.getRangeAt(0); if (!r.collapsed) r.deleteContents();
  const tmp = document.createElement('div'); tmp.innerHTML = html;
  const nodes = [...tmp.childNodes];
  const onlyText = nodes.length === 1 && nodes[0].nodeName === 'P' && !nodes[0].getAttribute('style');
  const cell = ltInsideRange2(r, 'td') || ltInsideRange2(r, 'th') || ltInsideRange2(r, 'li');
  const blocky = nodes.some(n => ['TABLE', 'UL', 'OL', 'HR', 'H3'].includes(n.nodeName));
  if (onlyText || (cell && !blocky) || nodes.every(n => n.nodeName === 'IMG' || n.nodeType === 3)) {
    const inner = onlyText ? nodes[0].innerHTML : cell ? nodes.map(n => n.nodeName === 'P' ? n.innerHTML : (n.outerHTML || esc(n.textContent))).join('<br>') : html;
    document.execCommand('insertHTML', false, inner);
  } else {
    let top = r.startContainer; while (top && top.parentNode !== b) top = top.parentNode;
    const frag = document.createDocumentFragment(); nodes.forEach(n => frag.appendChild(n));
    const last = nodes[nodes.length - 1];
    if (!top) b.appendChild(frag);
    else if (['TABLE', 'UL', 'OL', 'HR'].includes(top.nodeName) || cell) top.after(frag);
    else {
      const tail = document.createRange(); tail.setStart(r.startContainer, r.startOffset); tail.setEnd(top, top.childNodes.length);
      const rest = tail.extractContents();
      const restEl = top.cloneNode(false); restEl.appendChild(rest);
      if (ltEmpty(top)) { top.before(frag); top.remove(); } else top.after(frag);
      if (!ltEmpty(restEl)) last.after(restEl);
    }
    if (!last.nextSibling || ['TABLE', 'HR', 'UL', 'OL'].includes(last.nodeName) && !last.nextSibling) { const p = document.createElement('p'); p.innerHTML = '<br>'; last.after(p); }
    ltCaretAt(['TABLE', 'HR', 'UL', 'OL'].includes(last.nodeName) ? last.nextSibling : last, true);
  }
  $$('img[data-id]', b).forEach(im => { if (!im.getAttribute('src')) im.src = LT.imgs[im.dataset.id] || ''; });
  ltAfterEdit();
}
function ltInsideRange2(r, tag) { let n = r.startContainer; while (n && n !== ltB()) { if (n.nodeType === 1 && n.tagName.toLowerCase() === tag) return n; n = n.parentNode; } return null; }

/* ---- photos */
const ltImgTag = (id, w, cap) => `<img data-id="${esc(id)}" data-w="${esc(w)}"${cap ? ` data-cap="${esc(cap)}"` : ''} src="${esc(LT.imgs[id] || '')}" alt="${esc(cap || 'Photo')}">`;
$('#ltFile').onchange = e => { const f = [...e.target.files]; e.target.value = ''; if (f.length) ltAddPhotos(f); };
async function ltAddPhotos(files) {
  files = files.slice(0, 20);
  toast(files.length > 1 ? `Adding ${files.length} photos…` : 'Adding the photo…', false, 20000);
  const ids = [], failed = [];
  for (const f of files) {
    const name = f.name || 'photo';
    if (f.size > 40 * 1024 * 1024) { failed.push(`${name}: larger than 40 MB`); continue; }
    let b64;
    try { b64 = await readFileB64(f); } catch (e) { uiErr(e, 'v52.ltAddPhotos'); failed.push(`${name}: could not be read`); continue; }
    const r = await api('upload_letter_image', b64, name);
    if (r.ok) { LT.imgs[r.data.id] = r.data.thumb; ids.push(r.data.id); } else failed.push(r.error);
  }
  $$('.toast').forEach(x => x.remove());
  if (failed.length) toast((ids.length ? `${ids.length} added; not added: ` : 'Not added: ') + failed.join(' · '), true, 9000);
  if (!ids.length) return;
  const inCell = !!(LT.range && (ltInsideRange('td') || ltInsideRange('th')));
  let html;
  if (inCell) html = ids.map(id => ltImgTag(id, '100', '')).join('');
  else if (ids.length === 1) html = `<p style="text-align:center">${ltImgTag(ids[0], '75', '')}</p><p><br></p>`;
  else { html = ''; for (let i = 0; i < ids.length; i += 2) html += '<p style="text-align:center">' + ids.slice(i, i + 2).map(id => ltImgTag(id, '50', '')).join('') + '</p>'; html += '<p><br></p>'; }
  ltInsertBlock(html);
  toast(ids.length > 1 ? `${ids.length} photos added, two to a line. Click a photo to change its size or add a caption.` : 'Photo added. Click it to change its size or add a caption.', false, 6000);
}
function ltInsideRange(tag) { let n = LT.range && LT.range.startContainer; while (n && n !== ltB()) { if (n.nodeType === 1 && n.tagName.toLowerCase() === tag) return n; n = n.parentNode; } return null; }
ltB().addEventListener('click', e => {
  const im = e.target.closest('img[data-id]');
  $$('img.sel', ltB()).forEach(x => x.classList.remove('sel'));
  LT.img = im && ltEditable() ? im : null;
  if (LT.img) { LT.img.classList.add('sel'); const r = document.createRange(); r.selectNode(LT.img); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
  ltCtx();
});
function ltImgRemove() { if (!LT.img) return; const p = LT.img.parentElement; LT.img.remove(); LT.img = null; if (p && p.tagName === 'P' && !p.textContent.trim() && !p.querySelector('img')) p.innerHTML = '<br>'; ltMark(); ltCtx(); }

/* ---- the bar over the editor for the table or photo the cursor is in */
function ltCtx() {
  const tb = $('#ltTblBar'), ib = $('#ltImgBar'), ed = ltEditable();
  if (LT.img && !ltB().contains(LT.img)) LT.img = null;
  if (ed && LT.img) {
    const w = LT.img.dataset.w || '50', inCell = !!LT.img.closest('td,th');
    ib.innerHTML = `<b class="small">Photo</b><span class="small muted">Width</span>${['25', '33', '50', '75', '100'].map(x => `<button type="button" class="ltb${x === w ? ' on' : ''}" data-iw="${x}" title="${x === '100' ? 'Full width' : x + '% of the line'}">${x === '33' ? '⅓' : x === '25' ? '¼' : x === '50' ? '½' : x === '75' ? '¾' : 'Full'}</button>`).join('')}
      ${inCell ? '' : '<span class="ltsep"></span><button type="button" class="ltb" data-ia="left" title="Left">Left</button><button type="button" class="ltb" data-ia="center" title="Centre">Centre</button>'}
      <span class="ltsep"></span><input type="text" id="ltCap" placeholder="Caption, e.g. Fig 1 - Rack room, Zone 2" value="${ltEsc(LT.img.dataset.cap || '')}" aria-label="Caption" style="flex:1;min-width:160px">
      <button type="button" class="ltb danger" data-irm="1" title="Remove the photo">Remove</button>`;
    ib.classList.remove('hidden');
  } else ib.classList.add('hidden');
  const cell = ed && !LT.img && (ltInside('td') || ltInside('th'));
  if (cell) {
    tb.innerHTML = `<b class="small">Table</b>${[['rowAbove', 'Row above'], ['rowBelow', 'Row below'], ['colLeft', 'Column left'], ['colRight', 'Column right'], '|', ['delRow', 'Delete row'], ['delCol', 'Delete column'], '|',
      ['head', 'Header row'], ['aL', 'Left'], ['aC', 'Centre'], ['aR', 'Right'], '|', ['delTable', 'Delete table']].map(x => x === '|' ? '<span class="ltsep"></span>' :
      `<button type="button" class="ltb${x[0] === 'delTable' ? ' danger' : ''}" data-t="${x[0]}" title="${x[0][0] === 'a' ? 'Align this column ' + x[1].toLowerCase() : x[1]}">${x[1]}</button>`).join('')}`;
    tb.classList.remove('hidden');
  } else tb.classList.add('hidden');
}
$('#ltImgBar').addEventListener('mousedown', e => { if (e.target.closest('button')) e.preventDefault(); });
$('#ltImgBar').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b || !LT.img) return;
  if (b.dataset.iw) { LT.img.dataset.w = b.dataset.iw; ltMark(); ltCtx(); }
  else if (b.dataset.ia) { const p = LT.img.closest('p,h3'); if (p) p.style.textAlign = b.dataset.ia; ltMark(); }
  else if (b.dataset.irm) ltImgRemove();
});
$('#ltImgBar').addEventListener('input', e => { if (e.target.id === 'ltCap' && LT.img) { const v = e.target.value.slice(0, 200); if (v) LT.img.dataset.cap = v; else delete LT.img.dataset.cap; LT.img.alt = v || 'Photo'; ltMark(); } });
$('#ltTblBar').addEventListener('mousedown', e => { if (e.target.closest('button')) e.preventDefault(); });
$('#ltTblBar').addEventListener('click', e => { const b = e.target.closest('button'); if (b) ltTblOp(b.dataset.t); });
function ltTblOp(op) {
  const cell = ltInside('td') || ltInside('th'); if (!cell) return;
  const tr = cell.parentElement, table = cell.closest('table'), ci = [...tr.children].indexOf(cell);
  const rows = () => [...table.querySelectorAll('tr')].filter(r => r.closest('table') === table);
  const blank = (tag) => { const c = document.createElement(tag); c.innerHTML = '<br>'; return c; };
  const focusCell = c => { if (!c) return; const r = document.createRange(); r.selectNodeContents(c); r.collapse(true); const s = getSelection(); s.removeAllRanges(); s.addRange(r); };
  if (op === 'rowAbove' || op === 'rowBelow') {
    const head = tr.parentElement.tagName === 'THEAD';
    const nr = document.createElement('tr'); [...tr.children].forEach(() => nr.appendChild(blank('td')));
    if (head) { let tb = table.querySelector('tbody'); if (!tb) { tb = document.createElement('tbody'); table.appendChild(tb); } tb.prepend(nr); }   // a new row from the header goes first in the body
    else op === 'rowAbove' ? tr.before(nr) : tr.after(nr);
    focusCell(nr.children[ci]);
  } else if (op === 'colLeft' || op === 'colRight') {
    if (tr.children.length >= 12) return toast('A letter table can have at most 12 columns.', true);
    rows().forEach(r => { const ref = r.children[ci]; const c = blank(r.parentElement.tagName === 'THEAD' ? 'th' : 'td'); if (!ref) r.appendChild(c); else op === 'colLeft' ? ref.before(c) : ref.after(c); });
  } else if (op === 'delRow') {
    if (rows().length <= 1) return ltTblOp('delTable');
    const nxt = tr.nextElementSibling || tr.previousElementSibling; tr.remove(); if (nxt) focusCell(nxt.children[Math.min(ci, nxt.children.length - 1)]);
  } else if (op === 'delCol') {
    if (tr.children.length <= 1) return ltTblOp('delTable');
    rows().forEach(r => { if (r.children[ci]) r.children[ci].remove(); });
  } else if (op === 'head') {
    let th = table.querySelector('thead');
    if (th && th.closest('table') === table) {
      let tb = table.querySelector('tbody'); if (!tb) { tb = document.createElement('tbody'); table.appendChild(tb); }
      [...th.querySelectorAll('tr')].reverse().forEach(r => { [...r.children].forEach(c => { const d = document.createElement('td'); d.innerHTML = c.innerHTML; if (c.style.textAlign) d.style.textAlign = c.style.textAlign; c.replaceWith(d); }); tb.prepend(r); });
      th.remove();
    } else {
      const first = rows()[0]; th = document.createElement('thead'); table.prepend(th); th.appendChild(first);
      [...first.children].forEach(c => { const h = document.createElement('th'); h.innerHTML = c.innerHTML; if (c.style.textAlign) h.style.textAlign = c.style.textAlign; c.replaceWith(h); });
    }
  } else if (op === 'aL' || op === 'aC' || op === 'aR') {
    const a = { aL: 'left', aC: 'center', aR: 'right' }[op];
    rows().forEach(r => { const c = r.children[ci]; if (c) c.style.textAlign = a === 'left' ? '' : a; });
  } else if (op === 'delTable') {
    const p = document.createElement('p'); p.innerHTML = '<br>'; table.replaceWith(p); focusCell(p);
  }
  ltMark(); ltCtx();
}
async function ltTableDlg() {
  ltSaveRange();
  const v = await dialog('Insert a table', `<div class="grid g6">${ltField('Rows (under the header)', 'ltTr', '4', 'span2', 'number', 'min="1" max="200"')}${ltField('Columns', 'ltTc', '3', 'span2', 'number', 'min="1" max="12"')}
    <label class="f span2 ltcheck"><span>Header row</span><span class="row" style="gap:8px;font-weight:400"><input type="checkbox" id="ltTh" checked> First row is a heading</span></label></div>
    <p class="small muted">Tip: to bring a table from Excel or Word, copy it there and paste it straight into the letter.</p>`,
    [{ label: 'Cancel', value: null }, { label: 'Insert', cls: 'primary', value: () => ({ r: +$('#ltTr').value, c: +$('#ltTc').value, h: $('#ltTh').checked }) }]);
  if (!v) return;
  const r = Math.max(1, Math.min(200, v.r || 1)), c = Math.max(1, Math.min(12, v.c || 1));
  const row = t => '<tr>' + `<${t}><br></${t}>`.repeat(c) + '</tr>';
  ltInsertBlock('<table>' + (v.h ? '<thead>' + row('th') + '</thead>' : '') + '<tbody>' + row('td').repeat(r) + '</tbody></table><p><br></p>');
}

/* ---- the preview: the real PDF, as page pictures, a moment after you stop typing */
function ltPvShow(on) {
  LT.pvOn = on; $('#ltWrap').classList.toggle('nopv', !on); $('#ltPvBtn').setAttribute('aria-pressed', on ? 'true' : 'false'); $('#ltPvBtn').classList.toggle('on', on);
  if (on) ltPvSoon(30);
}
$('#ltPvBtn').onclick = () => ltPvShow(!LT.pvOn);
$('#ltPvNow').onclick = () => ltPvSoon(0);
function ltPvSoon(ms = 1200) { clearTimeout(LT.pvT); if (!LT.pvOn || S.view !== 'letteredit' || !LT.d) return; LT.pvT = setTimeout(ltPreview, ms); }
async function ltPreview() {
  const my = ++LT.pvSeq, st = $('#ltPvStat');
  st.innerHTML = '<span class="spin"></span> updating…';
  const r = await api('preview_letter', ltCollect());
  if (my !== LT.pvSeq) return;
  if (!r.ok) { st.textContent = r.error; return; }
  const imgs = r.data.images || [];
  $('#ltPvPages').innerHTML = imgs.map((u, i) => `<div class="ltpvpage"><img src="${u}" alt="Page ${i + 1}"><div class="pvno">Page ${i + 1} of ${imgs.length}</div></div>`).join('') ||
    '<p class="small muted">The preview needs the PDF page renderer. Use PDF after issuing.</p>';
  st.textContent = `${r.data.pages} page${r.data.pages > 1 ? 's' : ''}`;
}

/* ================================================================== LETTERHEAD */
VIEW_HOOKS.letterhead = lhLoad;
const LH = { h: null };
async function lhLoad() {
  try { LH.h = await call('get_letterhead'); } catch (e) { uiErr(e, 'v52.lhLoad'); return; }
  lhPaint(); lhPreview();
}
function lhPaint() {
  const h = LH.h, ad = isAdmin(), ln = (i, j) => (((h.offices || [])[i] || {}).lines || [])[j] || '';
  const con = i => (h.contacts || [])[i] || {};
  // v5.2.3 (decision #10): offices and contacts come from Settings › Company unless this letterhead keeps its own
  const own = !!h.own_contacts;
  const fromCo = `<div class="span6 small" role="note"><label style="display:flex;gap:6px;align-items:center"><input type="checkbox" id="lhOwn"${own ? ' checked' : ''}> This letterhead has its own addresses and contacts</label>
    ${own ? '<span class="muted">Typed below; Settings › Company is not used for them.</span>' : '<span class="muted">Offices and contacts below come from Settings › Company (change them there). Select the box only if the letterhead must differ.</span>'}
    ${!own && h.contacts_missing ? '<div class="alert warn small" style="margin-top:4px"><b>No phone, email or website in Settings › Company yet</b> – the letterhead uses the ones typed here until they are added there.</div>' : ''}</div>`;
  $('#lhForm').innerHTML = ltField('Certifications (optional, printed with the CIN)', 'lh_cert', h.cert_line, 'span6') + fromCo +
    [0].map(i => `<label class="f span6">Registered office (up to 3 lines)<textarea id="lh_o${i}a" rows="3">${ltEsc([0, 1, 2].map(j => ln(i, j)).filter(Boolean).join('\n'))}</textarea></label>`).join('') +
    [0, 1, 2, 3].map(i => ltField(i === 0 ? 'Contact label' : '\u00a0', `lh_c${i}l`, con(i).label, 'span2', 'text', 'placeholder="e.g. Email"') + ltField(i === 0 ? 'Value' : '\u00a0', `lh_c${i}v`, con(i).value, 'span4')).join('');
  $('#lhSigs').innerHTML = (h.signatories || []).map((s, i) => `<div class="grid g6 lhsig">${ltField('Name', 'lh_s' + i + 'n', s.name, 'span2')}${ltField('Designation', 'lh_s' + i + 'd', s.designation, 'span3')}
    <div class="f span1" style="justify-content:flex-end"><button type="button" class="btn sm ghost danger" data-lhrm="${i}" data-need="admin">Remove</button></div></div>`).join('') ||
    `<div class="alert warn small" role="note"><b>No letter signatory is set.</b> Letters can be written and saved, but not issued, until at least one person (name and designation) is added here${ad ? ' with <b>＋ Person</b>' : ' by an Admin'}.</div>`;
  $$('#lhForm input, #lhForm textarea, #lhSigs input').forEach(el => { el.disabled = !ad; });
  if (!own) $$('#lhForm [id^="lh_o"], #lhForm [id^="lh_c"]').forEach(el => { el.disabled = true; });
  if (typeof applyPerms === 'function') applyPerms();
}
function lhCollect() {
  const v = id => (document.getElementById(id) || {}).value || '';
  const h = { ...LH.h, cert_line: v('lh_cert'), own_contacts: !!($('#lhOwn') || {}).checked };
  h.offices = [0].map(i => ({ title: 'Registered office', lines: v(`lh_o${i}a`).split('\n').map(x => x.trim()).filter(Boolean).slice(0, 3) })).filter(o => o.title || o.lines.length).concat((LH.h.offices || []).slice(1));      // the other offices are not on this page, and stay
  h.contacts = [0, 1, 2, 3].map(i => ({ label: v(`lh_c${i}l`), value: v(`lh_c${i}v`) })).filter(c => c.value);
  h.signatories = (LH.h.signatories || []).map((s, i) => ({ name: v('lh_s' + i + 'n'), designation: v('lh_s' + i + 'd') })).filter(s => s.name.trim());
  return h;
}
$('#lhForm').addEventListener('change', e => {
  if (e.target.id !== 'lhOwn') return;
  LH.h = lhCollect();
  if (!LH.h.own_contacts) {                // back to Settings › Company: show what will print
    if ((LH.h.company_offices || []).length) LH.h.offices = LH.h.company_offices;
    if ((LH.h.company_contacts || []).length) LH.h.contacts = LH.h.company_contacts;
  }
  lhPaint();
});
$('#lhAddSig').onclick = () => { LH.h = lhCollect(); LH.h.signatories.push({ name: '', designation: '' }); lhPaint(); const ins = $$('#lhSigs input'); if (ins.length) ins[ins.length - 2].focus(); };
$('#lhSigs').addEventListener('click', e => { const b = e.target.closest('[data-lhrm]'); if (!b) return; const i = +b.dataset.lhrm, h = lhCollect(), all = (LH.h.signatories || []).map((s, k) => ({ name: (document.getElementById('lh_s' + k + 'n') || {}).value || '', designation: (document.getElementById('lh_s' + k + 'd') || {}).value || '' })); all.splice(i, 1); LH.h = { ...h, signatories: all }; lhPaint(); /* what was typed in the other rows stays */ });
$('#lhSave').onclick = async () => {
  const r = await api('save_letterhead', lhCollect()); if (!r.ok) return toast(r.error, true, 7000);
  LH.h = r.data; LT.types = null; lhPaint(); lhPreview(); toast('Letterhead saved. Every letter printed from now on uses it.');
};
$('#lhPdf').onclick = async () => { const r = await api('export_letterhead_pdf', true); if (!r.ok) toast(r.error, true); };
async function lhPreview() {
  $('#lhPvStat').innerHTML = '<span class="spin"></span>';
  const s = (LH.h.signatories || [])[0] || { name: 'Name', designation: '' };
  const r = await api('preview_letter', { type: 'general', date: todayISO(), to: { name: 'The Addressee', org: 'Organisation', designation: '', address: 'Address line\nCity - PIN' },
    subject: 'How a letter looks on the letterhead', body: '<p>This is how every letter prints: the same head and foot on each page, with the company\'s registered office and contacts.</p><p>A letter longer than a page shows its page numbers.</p>',
    salutation: 'Dear Sir / Madam,', closing: 'Yours faithfully,', signatory: s });
  if (!r.ok) { $('#lhPvStat').textContent = r.error; return; }
  $('#lhPvStat').textContent = '';
  $('#lhPvPages').innerHTML = (r.data.images || []).slice(0, 1).map(u => `<div class="ltpvpage"><img src="${u}" alt="Sample letter"></div>`).join('');
}
