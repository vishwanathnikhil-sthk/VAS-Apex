/* Accessibility and safety (v2.11)
   - pop-ups (#dlg, import, preview, HSN, product): focus moves in, Tab stays inside, Esc closes, focus returns
   - "N issues" button beside the document status: the line problems found by the calculation, each one a jump to its row
   - unsaved work is kept on this PC every few seconds and offered back after a crash, power cut or idle lock
   - one app-wide colour for the line under the title bar (Settings › Company & branding, Admin) */

/* ------------------------------------------------------------------ pop-ups */
const MODALS = ['#dlg', '#impModal', '#pvModal', '#hsnModal', '#prodModal'];
const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
const MD = { back: new Map() };
const openModal = () => MODALS.map(id => $(id)).filter(m => m && !m.classList.contains('hidden')).at(-1);
const MODAL_EL = new Set();
new MutationObserver(ms => ms.forEach(m => {
  const el = m.target;
  if (!MODAL_EL.size) MODALS.forEach(id => { const x = $(id); if (x) MODAL_EL.add(x); });
  if (!MODAL_EL.has(el)) return;                                   // only the pop-ups themselves
  const open = !el.classList.contains('hidden');
  if (open && !MD.back.has(el)) {
    MD.back.set(el, document.activeElement);
    setTimeout(() => { if (!el.contains(document.activeElement)) { const f = $$(FOCUSABLE, el).find(x => x.offsetParent); if (f) f.focus({ preventScroll: true }); } }, 60);
  } else if (!open && MD.back.has(el)) {
    const b = MD.back.get(el); MD.back.delete(el);
    if (b && document.contains(b) && !openModal()) b.focus({ preventScroll: true });
  }
})).observe(document.body, { attributes: true, attributeFilter: ['class'], subtree: true, attributeOldValue: false });
document.addEventListener('keydown', e => {
  const m = openModal(); if (!m) return;
  if (e.key === 'Escape') {
    if (MENU.el || (typeof POP !== 'undefined' && POP.el) || (TA && TA.box)) return;          // a menu inside closes first
    e.preventDefault();
    if (m.id === 'dlg') { const c = $$('#dlgFoot .btn').find(b => !b.classList.contains('primary') && !b.classList.contains('danger')) || $('#dlgFoot .btn'); if (c) c.click(); }
    else { const c = m.querySelector('[data-pvclose],[data-hclose],[data-pclose],[data-iclose],.iconbtn'); if (c) c.click(); else m.classList.add('hidden'); }
    return;
  }
  if (e.key === 'Tab') {
    const f = $$(FOCUSABLE, m).filter(x => x.offsetParent !== null);
    if (!f.length) return;
    if (!m.contains(document.activeElement)) { e.preventDefault(); f[0].focus(); return; }
    if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f.at(-1).focus(); }
    else if (!e.shiftKey && document.activeElement === f.at(-1)) { e.preventDefault(); f[0].focus(); }
  }
}, true);
$('#skipLink').onclick = e => { e.preventDefault(); const t = $('#view-' + S.view); const f = t && ($$(FOCUSABLE, t).find(x => x.offsetParent) || t); ($('#main')).focus(); if (f) f.focus(); };

/* ------------------------------------------------------------------ N issues */
function renderIssues() {
  let pill = $('#edIssues');
  const ws = (S.view === 'editor' && S.calc && S.calc.warnings) || [];
  if (!pill) {
    const chip = $('#edStatusChip'); if (!chip) return;
    pill = document.createElement('button'); pill.type = 'button'; pill.id = 'edIssues'; pill.className = 'issuespill hidden'; pill.setAttribute('aria-haspopup', 'menu');
    chip.after(pill);
    pill.onclick = () => popMenu(pill, ((S.calc && S.calc.warnings) || []).map(w => {
      const m = /^Row (\d+): (.*)$/.exec(w);
      return { label: m ? `Row ${m[1]}` : 'Document', hint: m ? m[2] : w, icon: 'warn', act: () => m && jumpToRow(+m[1] - 1) };
    }));
  }
  pill.classList.toggle('hidden', !ws.length);
  pill.innerHTML = `${icon('warn')} ${ws.length} issue${ws.length === 1 ? '' : 's'} ${icon('chev')}`;
  pill.setAttribute('aria-label', `${ws.length} issue${ws.length === 1 ? '' : 's'} on this document`);
}
function jumpToRow(i) {
  const tr = $(`#itemsTable tbody tr[data-i="${i}"]`); if (!tr) return;
  tr.scrollIntoView({ block: 'center' });
  const f = tr.querySelector('[data-k="qty"]') || tr.querySelector('[data-k="desc"]'); if (f) f.focus({ preventScroll: true });
  tr.classList.add('flash'); setTimeout(() => tr.classList.remove('flash'), 1400);
}
const _recalc_a11y = recalc;
recalc = async function () { const r = await _recalc_a11y(); renderIssues(); return r; };
onHook('nav:rendered', renderIssues);

/* ------------------------------------------------------------------ unsaved work kept on this PC */
const DRAFT_KEY = () => me() ? `compass.draft.${me().id}` : null;
function draftsAll() { try { return JSON.parse(localStorage.getItem(DRAFT_KEY()) || '{}'); } catch (e) { uiErr(e, 'a11y.draftsAll'); return {}; } }
function draftsPut(all) { try { localStorage.setItem(DRAFT_KEY(), JSON.stringify(all)); } catch (e) { uiErr(e, 'a11y.js:76'); } }
const draftId = () => `${S.kind}:${S.q.id || 'new'}`;
let draftOf = '';      // the draft written for the document on screen: a new one gets its number when it is saved
function saveDraftNow() {
  if (!DRAFT_KEY() || !S.q || !S.dirty || S.view === 'signin') return;
  const all = draftsAll();
  draftOf = draftId();
  all[draftOf] = { kind: S.kind, at: new Date().toISOString(), no: S.q.quote_no || S.q.doc_no || '', party: (S.q.customer || {}).name || S.q.vendor_name || '', q: S.q };
  draftsPut(all);
}
function dropDraft() { if (!DRAFT_KEY() || !S.q) return; const all = draftsAll(); delete all[draftId()]; delete all[draftOf]; draftOf = ''; draftsPut(all); }
setInterval(saveDraftNow, 8000);
addEventListener('beforeunload', saveDraftNow);
const _setDirty_a11y = setDirty;
setDirty = function (d) { _setDirty_a11y(d); if (!d) dropDraft(); };
async function offerDrafts() {
  if (!DRAFT_KEY()) return;
  const all = draftsAll(), list = Object.entries(all);
  if (!list.length) return;
  const name = { quote: 'Quotation', so: 'Sales order', vq: 'Vendor RFQ / quote', po: 'Vendor PO', pi: 'Proforma', inv: 'Tax invoice', cn: 'Credit note' };
  const [k, d] = list.sort((a, b) => (b[1].at > a[1].at ? 1 : -1))[0];
  const v = await dialog('Unsaved Work Found', `<p>Unsaved changes retained by Apex:</p>
      <p><b>${esc(name[d.kind] || 'Document')} ${esc(d.no || '(new)')}</b>${d.party ? ' · ' + esc(d.party) : ''}<br><span class="muted small">Last change ${esc(dtfmt(d.at))}${list.length > 1 ? ` · ${list.length - 1} more after this one` : ''}</span></p>`,
    [{ label: 'Discard', value: 'drop' }, { label: 'Later', value: null }, { label: 'Open it', cls: 'primary', value: 'open' }]);
  if (v === 'drop') { delete all[k]; draftsPut(all); return offerDrafts(); }
  if (v !== 'open') return;
  delete all[k]; draftsPut(all);
  if (['pi', 'inv', 'cn'].includes(d.kind)) loadBill(d.kind, d.q, true, 'Recovered unsaved changes');
  else loadIntoEditor(d.q, true, 'Recovered unsaved changes', d.kind);
  toast('Unsaved changes recovered. Check them, then save.');
}
const _boot_a11y = boot;
boot = async function (...a) { const r = await _boot_a11y(...a); if (me() && !window.axGoing) setTimeout(offerDrafts, 600); return r; };

/* ------------------------------------------------------------------ the title-bar line: one colour for the app */
lineColour = function () {
  const a = (S.init && S.init.app) || {}, m = a.appbar_line || 'red';
  return m === 'none' ? 'transparent' : m === 'navy' ? '#191919' : m === 'custom' ? (a.appbar_line_custom || '#D9551F') : '#D9551F';
};

/* ------------------------------------------------------------------ problems shown under the field, not only in a toast */
function fieldError(input, msg) {
  if (!input) return;
  const host = input.closest('label') || input.parentElement;
  let e = host.querySelector(':scope > .ferr');
  if (!msg) { if (e) e.remove(); input.removeAttribute('aria-invalid'); input.removeAttribute('aria-describedby'); return; }
  if (!e) { e = document.createElement('span'); e.className = 'ferr'; e.id = 'ferr-' + (input.id || Math.random().toString(36).slice(2)); e.setAttribute('role', 'alert'); host.appendChild(e); }
  e.innerHTML = `${icon('warn')} ${esc(msg)}`;
  input.setAttribute('aria-invalid', 'true'); input.setAttribute('aria-describedby', e.id);
}
// before saving: the party's name and the date are needed on every document
$('#edSave').addEventListener('click', e => {
  if (S.view !== 'editor' || !S.q) return;
  const nameEl = $('#c_name'), dateEl = $('#q_date'), party = isVendorKind(S.kind) ? 'vendor' : 'customer';
  const bad = [];
  if (nameEl && nameEl.offsetParent && !nameEl.value.trim()) { fieldError(nameEl, `Enter the ${party}'s name.`); bad.push(nameEl); } else fieldError(nameEl, '');
  if (dateEl && dateEl.offsetParent && !dateEl.value) { fieldError(dateEl, 'Select the date.'); bad.push(dateEl); } else fieldError(dateEl, '');
  if (bad.length) { e.stopImmediatePropagation(); bad[0].focus(); bad[0].scrollIntoView({ block: 'center' }); }
}, true);
['#c_name', '#q_date'].forEach(id => { const el = $(id); if (el) el.addEventListener('input', () => { if (el.value.trim()) fieldError(el, ''); }); });
