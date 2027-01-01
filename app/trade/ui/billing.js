/* Apex – Billing (proformas, tax invoices, RA bills, credit notes, payments), Dashboard, Reports.
   Uses helpers from app.js, docs.js and purchase.js. */
'use strict';
const BKIND = { pi: 'proforma', inv: 'invoice', cn: 'credit_note' };
const EKIND = { proforma: 'pi', invoice: 'inv', credit_note: 'cn' };
const BILL_LABEL = { proforma: 'Proforma invoice', invoice: 'Tax invoice', ra_bill: 'RA bill', credit_note: 'Credit note', receipt: 'Payment received' };
const BL = { kind: 'invoice', rows: [], issues: [], lastEditor: null, ra: null, raVer: 0, raDirty: false, rc: null, rcVer: 0, rcDirty: false, rep: null, repRes: null };
const blChip = st => `<span class="chip bl-${String(st || 'Draft').replace(/[^A-Za-z]/g, '')}">${esc(st || 'Draft')}</span>`;
const fyOf = d => { if (!d) return ''; const y = +d.slice(0, 4), m = +d.slice(5, 7), s = m >= 4 ? y : y - 1; return `${String(s).slice(2)}-${String(s + 1).slice(2)}`; };
const num = v => Number(String(v ?? '').replace(/,/g, '')) || 0;
const rateText = v => { const [w, d = ''] = String(v ?? '').split('.'), more = d.replace(/0+$/, ''); return more.length > 2 ? money(w).slice(0, -2) + more : money(v); };   // a rate with the decimals it has
const r2 = v => Math.round(num(v) * 100) / 100;

/* ------------------------------------------------------------------ shared plumbing */
function showView(v) {
  S.view = v;
  $$('.view').forEach(x => x.classList.toggle('active', x.id === 'view-' + v));
  renderNav(); window.scrollTo(0, 0);
}
async function leaveBillViewsOk(target) {
  for (const [view, key, save, label] of [['raedit', 'raDirty', saveRa, 'RA bill'], ['rcedit', 'rcDirty', saveRc, 'payment']]) {
    if (S.view !== view || target === view || !BL[key]) continue;
    const r = await dialog('Unsaved changes', `<p>This ${label} has unsaved changes.</p>`, [{ label: 'Stay', value: 'stay' }, { label: 'Discard', cls: 'danger', value: 'discard' }, { label: 'Save', cls: 'primary', value: 'save' }]);
    if (r === 'stay' || !r) return false;
    if (r === 'save') { try { await save(); } catch (e) { uiErr(e, 'billing.leaveBillViewsOk'); return false; } }
    if (r === 'discard') BL[key] = false;
  }
  return true;
}
async function leaveAnyEditorOk() {
  for (const guard of LEAVE_GUARDS) if (!(await guard(''))) return false;      // a letter, a debit note, a cost sheet or a form of Apex
  return (await leaveEditorOk()) && (await leaveBillViewsOk(''));
}
function billTabNote() {
  const e = BL.lastEditor;
  if (e === 'raedit' && BL.ra) return 'RA ' + (BL.ra.doc_no || 'draft');
  if (e === 'rcedit' && BL.rc) return BL.rc.doc_no || 'new payment';
  const q = S.q && isBillKind(S.kind) ? S.q : ['pi', 'inv', 'cn'].map(k => S.stash[k]).find(Boolean);
  if (e === 'editor' && q) return q.doc_no || 'draft';
  return '';
}
async function openBillEditorTab() {
  const e = BL.lastEditor;
  if (e === 'raedit' && BL.ra) { if (await leaveEditorOk()) showView('raedit'); return; }
  if (e === 'rcedit' && BL.rc) { if (await leaveEditorOk()) showView('rcedit'); return; }
  if (S.q && isBillKind(S.kind)) return show('editor');
  const k = ['pi', 'inv', 'cn'].find(x => S.stash[x]);
  if (k) return openEditorKind(k);
  toast('Open a document from a billing register first');
}
async function openAny(kind, id) {               // kind = stored kind (invoice, ra_bill, receipt, orders...)
  if (!(await leaveAnyEditorOk())) return;
  if (kind === 'ra_bill') return openRa(id);
  if (kind === 'receipt') return openRc(id);
  if (EKIND[kind]) return openBill(EKIND[kind], id);
  if (kind === 'orders') return openOrderView(id);
  if (kind === 'purchase' || kind === 'vendor_po') return openVendor('po', id);
  if (kind === 'order' || kind === 'sales_order') return openOrderView(id);
  if (kind === 'vendor_quote') return openVendor('vq', id);
  if (kind === 'quote') return openQuote(id);
  if (kind === 'letter') return ltOpenId(id);
  if (kind === 'vendor_debit_note') return openDn(id);
  if (kind === 'tender') { if (S.view !== 'tenders') await goTab('tenders'); if (!V44.td) await loadTenders(); const r = await api('get_tender', id); return r.ok ? tenderDialog(r.data) : toast(r.error, true); }
  if (kind === 'lead') { if (S.view !== 'leads') await goTab('leads'); return openLead(id); }
}
document.addEventListener('click', ev => {
  const a = ev.target.closest('[data-opendoc]'); if (!a) return;
  const k = a.dataset.kind; if (k === 'vendor_quote' || k === 'vendor_po') return;   // purchase.js
  ev.preventDefault(); openAny(k, a.dataset.opendoc);
});

/* ================================================================== PROFORMA / TAX INVOICE / CREDIT NOTE (shared editor) */
async function newBillDoc(kind, entity) { if (!(await leaveAnyEditorOk())) return; const d = await call('new_bill', BKIND[kind], entity || null); loadBill(kind, d, false, 'New ' + KIND_LABEL[kind]); }
async function openBill(kind, id) { const d = await call('get_bill', BKIND[kind], id); loadBill(kind, d, false); }
function loadBill(kind, d, dirty, title) {
  BL.lastEditor = 'editor';
  // Every caller has already passed leaveEditorOk, so the open document is saved (or discarded on purpose).
  // A saved document is kept so its own editor tab can return to it; only other *billing* kinds share the
  // one Billing Editor tab, and those stashes are always saved documents (re-read from disk when reopened).
  if (S.q && S.kind !== kind && S.q.id && !S.dirty) S.stash[S.kind] = S.q;
  ['pi', 'inv', 'cn'].forEach(k => { if (k !== kind && S.stash[k] && S.stash[k].id) delete S.stash[k]; });
  d.terms = d.terms || [];
  loadIntoEditor(d, dirty, title, kind);
}
async function saveBill(force = false) {
  if (S.kind === 'inv') { const pr = checkAdvances(); if (pr.length) { toast(pr[0].msg, true, 6000); throw new Error(pr[0].msg); } }
  try {
    const q = S.q, keep = whileSaving(q), saved = await call('save_bill', BKIND[S.kind], q, S.ver, force);
    if (S.q !== q) return saved;
    const typed = keep(saved);
    S.q = saved; S.ver = saved.version; setDirty(typed); bindFields(); updateHeader(); window.afterEditorLoad(); recalc();
    toast(saved.doc_no ? 'Saved ' + saved.doc_no : 'Saved as a draft. Next: Issue'); return saved;
  } catch (e) {
    if (e.resp && e.resp.conflict) {
      const v = await dialog('Changed by a colleague', `<p>${esc(e.message)}</p><p>Overwrite with your version, or reload theirs (your edits will be lost)?</p>`,
        [{ label: 'Cancel', value: null }, { label: 'Reload Theirs', value: 'reload' }, { label: 'Overwrite', cls: 'danger', value: 'over' }]);
      if (v === 'over') return saveBill(true);
      if (v === 'reload') await openBill(S.kind, S.q.id);
    }
    throw e;
  }
}
const stLabel = (st, k) => (st === 'Draft' && ['invoice', 'inv', 'ra_bill', 'credit_note', 'cn'].includes(k)) ? 'Pending issue' : st;
const billLocked = q => q.status === 'Cancelled' || (S.kind !== 'pi' && q.status === 'Issued');
window.billHeader = () => {
  const q = S.q, st = q.status || 'Draft';
  $('#edTitle').textContent = q.doc_no || (S.newTitle || (S.kind === 'pi' ? 'New proforma' : 'Draft'));
  $('#edTitle').title = q.doc_no ? '' : (S.kind === 'pi' ? 'The number is assigned on saving' : 'The number is assigned on issue');
  $('#edTitle').classList.toggle('code', !!q.doc_no);
  const sl = stLabel(st, S.kind);
  $('#edStatusChip').className = 'chip bl-' + sl.replace(/[^A-Za-z]/g, ''); $('#edStatusChip').textContent = sl;
  const saved = !!q.id, locked = billLocked(q);
  $('#edIssue').classList.toggle('hidden', !(st === 'Draft' || false));
  $('#edCancel').classList.toggle('hidden', !saved || st === 'Cancelled' || (S.kind !== 'pi' && st === 'Draft'));
  $('#edToInv').disabled = !saved || st === 'Cancelled';
  $('#edToCn').classList.toggle('hidden', st !== 'Issued'); $('#edPay').classList.toggle('hidden', st !== 'Issued');
  $('#edSave').classList.toggle('hidden', locked);
  const rec = q._receivable;
  $('#edMeta').innerHTML = saved ? `Created by <b>${esc(q.created_by || '')}</b> ${esc(dtfmt(q.created_at))}<br>Last saved by <b>${esc(q.updated_by || '')}</b> ${esc(dtfmt(q.updated_at))} · v${q.version}`
    + (q.issued_on ? `<br>Issued by <b>${esc(q.issued_by || '')}</b> ${esc(dtfmt(q.issued_on))}` : '')
    + (q.cancel_reason ? `<br><b>Cancelled</b> by ${esc(q.cancelled_by || '')}: ${esc(q.cancel_reason)}` : '')
    + (rec ? `<br>Received ₹ ${money(rec.received)} · TDS ₹ ${money(rec.tds)} · balance <b>₹ ${money(rec.balance)}</b> (${esc(rec.pay_status)})` : '')
    + (q._received ? `<br>Advance received against this proforma: <b>₹ ${money(q._received)}</b>` : '')
    + (q.pdf ? `<br>PDF: ${esc(q.pdf)}` : '')
    : (S.kind === 'pi' ? 'The proforma number is assigned on first saving.' : 'Save it as a draft, check it, then click <b>Issue</b>. The number is given then, so no number is ever skipped.');
};
onHook('editor:loaded', () => {
  const bill = isBillKind(S.kind);
  $('#view-editor').classList.toggle('locked', bill && billLocked(S.q));
  if (!bill) return;
  const q = S.q;
  const fromSo = !!q.so_id;
  $('#q_entity').disabled = fromSo || billLocked(q);
  $('#entLock').classList.toggle('hidden', !fromSo); if (fromSo) $('#entLock').textContent = `🔒 From sales order ${q.so_no}: same GSTIN`;
  const links = [];
  if (q.so_id) links.push(`Sales order <a href="#" data-openso="${esc(q.so_id)}"><b>${esc(q.so_no)}</b></a>`);
  if (q.quote_no) links.push(`quotation <a href="#" data-openq="${esc(q.quote_id)}">${esc(q.quote_no)}</a>`);
  if (q.pi_no) links.push(`proforma <a href="#" data-opendoc="${esc(q.pi_id)}" data-kind="proforma">${esc(q.pi_no)}</a>`);
  if (q.inv_no) links.push(`against invoice <a href="#" data-opendoc="${esc(q.inv_id)}" data-kind="${esc(q.inv_kind || 'invoice')}">${esc(q.inv_no)}</a>`);
  $('#billLinks').innerHTML = links.length ? links.join(' · ') : '<span class="muted">Not linked to a sales order (lines typed or imported here are not counted against an order).</span>';
  $('#billCardTitle').textContent = { pi: 'Proforma details', inv: 'Invoice details', cn: 'Credit note details' }[S.kind];
  $('#billCardNote').textContent = S.kind === 'inv' ? 'Grand total stays the full value; advances are deducted in the Payment Summary' : S.kind === 'pi' ? 'Not a tax invoice – no GST number' : 'Reduces the invoice value; returns also reduce the billed quantity';
  const lk = $('#billLock');
  lk.classList.toggle('hidden', !billLocked(q));
  if (billLocked(q)) lk.innerHTML = q.status === 'Cancelled' ? `<b>Cancelled</b> – ${esc(q.cancel_reason || '')}. The number stays used; nothing can be changed.`
    : `<b>Issued</b> – this ${KIND_LABEL[S.kind].toLowerCase()} is locked. For a correction raise a <b>Credit Note</b>. Use <b>Cancel</b>, with the reason, only if the customer never received it.`;
  renderAdvances(); renderTallyBox();
});
function renderAdvances() {
  const box = $('#advBox'); if (S.kind !== 'inv') { box.innerHTML = ''; return; }
  const q = S.q, adj = q.advance_adjustments || [], avail = q._advances || [];
  const ids = new Set([...avail.map(a => a.receipt_id), ...adj.map(a => a.receipt_id)]);
  // v5.2.3: an unused advance under a customer with almost the same name is not offered, but said
  const look = (q._advance_lookalikes || []).map(a => `<b>${esc(a.receipt_no)}</b> – ${esc(a.customer)}${a.gstin ? ` (${esc(a.gstin)})` : ''}: ₹ ${money(a.available)} unused`).join('<br>');
  const lookNote = look ? `<div class="alert warn small" role="note" style="margin-top:6px"><b>Check:</b> an advance is held under a customer with a very similar name, so it is not offered here.<br>${look}<br>If it is the same customer, link both to the same customer in Customers (or correct the GSTIN), then open this invoice again.</div>` : '';
  if (!ids.size) { box.innerHTML = '<div class="small muted">No advance received from this customer is pending adjustment.</div>' + lookNote; return; }
  const rows = [...ids].map(id => {
    const a = avail.find(x => x.receipt_id === id) || {}, j = adj.find(x => x.receipt_id === id) || {};
    const left = num(a.available);
    return `<tr><td>${esc(a.receipt_no || j.receipt_no || '')}${a.pi_no ? ` <span class="muted small">PI ${esc(a.pi_no)}</span>` : ''}</td><td>${dfmt(a.date)}</td><td class="num">${money(left)}</td>
      <td class="num"><input type="text" class="n" data-adv="${esc(id)}" data-advno="${esc(a.receipt_no || j.receipt_no || '')}" value="${esc(j.amount || '')}" placeholder="0" style="width:120px"></td></tr>`;
  }).join('');
  box.innerHTML = `<div class="small" style="font-weight:700;margin:4px 0">Advance received – adjust against this invoice</div>
    <table class="tbl"><thead><tr><th style="top:0">Receipt</th><th style="top:0">Date</th><th class="num" style="top:0">Balance to Adjust (₹)</th><th class="num" style="top:0">Adjust Here (₹)</th></tr></thead><tbody>${rows}</tbody></table>${lookNote}`;
}
document.addEventListener('input', ev => {
  const el = ev.target.closest('[data-adv]'); if (!el || S.kind !== 'inv') return;
  const adj = (S.q.advance_adjustments || []).filter(a => a.receipt_id !== el.dataset.adv);
  if (num(el.value) > 0) adj.push({ receipt_id: el.dataset.adv, receipt_no: el.dataset.advno, amount: el.value });
  S.q.advance_adjustments = adj; setDirty(true); checkAdvances(); window.afterRecalc();
});
// an advance can't be adjusted beyond what is left on the receipt, nor beyond the invoice total
function advanceProblems() {
  const q = S.q, out = [], g = S.calc ? num(S.calc.grand_total) : Infinity;
  (q.advance_adjustments || []).forEach(a => {
    const av = (q._advances || []).find(x => x.receipt_id === a.receipt_id);
    if (av && num(a.amount) > num(av.available) + 0.005) out.push({ id: a.receipt_id, msg: `${a.receipt_no || 'Advance'}: only ₹ ${money(av.available)} is available for adjustment.` });
  });
  const tot = (q.advance_adjustments || []).reduce((s, a) => s + num(a.amount), 0);
  if (tot > g + 0.005) out.push({ id: null, msg: `Advance adjusted (₹ ${money(tot)}) is more than the invoice total (₹ ${money(g)}).` });
  return out;
}
function checkAdvances() {
  const pr = advanceProblems();
  $$('[data-adv]').forEach(i => i.classList.toggle('bad', pr.some(p => p.id === i.dataset.adv) || pr.some(p => p.id === null)));
  let w = $('#advWarn'); if (!w && $('#advBox table')) { $('#advBox').insertAdjacentHTML('beforeend', '<div id="advWarn"></div>'); w = $('#advWarn'); }
  if (w) w.innerHTML = pr.length ? `<div class="alert err small">${pr.map(p => esc(p.msg)).join('<br>')}</div>` : '';
  return pr;
}
/* ---------- issuing: Apex gives the number, locks the bill and posts it to the accounts */
const TALLY_LABEL = { invoice: 'Tax Invoice', ra_bill: 'RA Bill (Tax Invoice)', credit_note: 'Credit Note' };
const issList = (a, cls) => a.length ? `<div class="alert ${cls} small"><ul>${a.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : '';
function renderTallyBox() {
  const box = $('#tallyBox'), q = S.q;
  if (!box) return;
  if (!(S.kind === 'inv' || S.kind === 'cn') || q.status !== 'Issued') { box.innerHTML = ''; return; }
  const t = q.tally || {};
  box.innerHTML = `<div class="tallycard inner"><h4>Issued And In The Accounts<span class="grow"></span>${einvButtons(q)}</h4>
    <div class="tallyfacts"><div><span>Number</span><b>${esc(q.doc_no)}</b></div><div><span>Date</span><b>${dfmt(q.date)}</b></div><div><span>Amount</span><b>₹ ${money((q.totals || {}).grand_total)}</b></div>${t.irn ? `<div class="wide"><span>IRN</span><b class="mono">${esc(t.irn)}</b></div>` : ''}</div>
    <div class="small muted">Issued by ${esc(q.issued_by || '')} ${esc(dtfmt(q.issued_on))}</div></div>`;
  einvWire(box, BKIND[S.kind], q, d => loadBill(S.kind, d, false));
  if (typeof applyPerms === 'function') applyPerms();
}
/* the e-invoice, when it is switched on: Apex makes the portal's file, and reads its answer */
const einvButtons = d => !d._einvoice ? '' : `<span class="row" style="gap:6px">${(d.tally || {}).irn ? '' : `<a class="btn sm" data-einv="file" href="/app-einvoice/${encodeURIComponent(d.id)}" data-need="invoice:I">E-Invoice File</a><button type="button" class="btn sm" data-einv="answer" data-need="invoice:I">Import Portal Response</button>`}<button type="button" class="btn sm" data-einv="type" data-need="invoice:I">${(d.tally || {}).irn ? 'Correct E-Invoice Details' : 'Type The IRN'}</button></span>`;
/* the answer, or nothing after saying what went wrong */
async function einvFetch(url, how) {
  let r; try { r = await fetch(url, how); } catch (e) { toast('The main PC did not answer. Try again in a minute.', true, 9000); return null; }
  if (r.ok && !r.redirected) return r;
  if (r.status === 401 || r.redirected) { toast('You were signed out. Sign in again, then retry.', true, 9000); return null; }
  let why = ''; try { why = (await r.json()).error; } catch (e) { why = ''; }
  toast(why || 'The action could not be completed. Try again, or refer to Settings, Backups And Error Log.', true, 9000); return null;
}
function einvWire(box, kind, doc, done) {
  const on = (k, fn) => { const b = box.querySelector(`[data-einv="${k}"]`); if (b) b.onclick = fn; };
  on('file', async e => {
    e.preventDefault(); const r = await einvFetch(e.currentTarget.href); if (!r) return;
    const a = document.createElement('a'), at = URL.createObjectURL(await r.blob()); setTimeout(() => URL.revokeObjectURL(at), 60000); a.href = at; a.download = `einvoice-${String(doc.doc_no || '').replace(/\//g, '-')}.json`; a.click(); toast('Upload this file on the e-invoice portal, then import the response here.', false, 7000);
  });
  on('type', () => irnDialog(kind, doc).then(d => { if (d) done(d); }));
  on('answer', () => {
    const i = document.createElement('input'); i.type = 'file'; i.accept = '.json,application/json';
    i.onchange = async () => {
      if (!i.files[0]) return;
      const f = new FormData(); f.append('file', i.files[0]);
      if (!await einvFetch('/app-einvoice/' + encodeURIComponent(doc.id), { method: 'POST', body: f, headers: { 'X-CSRF': window.__TOKEN } })) return;
      toast('The IRN and the QR code are saved, and print on the bill.'); done(await call('get_bill', kind, doc.id));
    };
    i.click();
  });
}
const irnFields = t => `<label class="f span4">IRN From The E-Invoice Portal (64 Characters) <input type="text" id="tl_irn" value="${esc(t.irn || '')}" autocomplete="off"></label><label class="f span2">Ack No. <input type="text" id="tl_ack" value="${esc(t.ack_no || '')}"></label><label class="f span2">Ack Date <input type="date" id="tl_ackd" value="${esc(t.ack_date || '')}"></label><label class="f span4">Signed QR Code Text (Optional, Prints The E-Invoice QR) <textarea id="tl_qr" rows="2">${esc(t.signed_qr || '')}</textarea></label>`;
const irnRead = () => ({ irn: $('#tl_irn').value.trim(), ack_no: $('#tl_ack').value, ack_date: $('#tl_ackd').value, signed_qr: $('#tl_qr').value });
async function irnDialog(kind, doc) {
  const t = Object.assign({}, doc.tally);
  for (;;) {
    const v = await dialog('E-Invoice Details', `<p class="small muted" style="margin-top:0">Copy these from the e-invoice portal. Nothing else on the bill changes.</p><div class="grid g4">${irnFields(t)}</div>`, [{ label: 'Cancel', value: null }, { label: 'Save Details', cls: 'primary', value: 'ok' }], { wide: true });
    if (v !== 'ok') return null;
    Object.assign(t, irnRead());
    try { const d = await call('update_irn', kind, doc.id, t); toast('E-invoice details saved'); return d; } catch (e) { uiErr(e, 'billing.irn'); }
  }
}
async function tallyDialog(kind, doc) {
  const total = kind === 'ra_bill' ? (doc.abstract || {}).gross_rounded : (doc.totals || {}).grand_total, what = TALLY_LABEL[kind];
  const chk = await call('bill_checks', kind, doc);
  if (chk.errors.length) { await dialog('Requirements Before Issue', issList(chk.errors, 'err') + issList(chk.warnings, 'warn')); return null; }
  const t = { date: doc.date || todayISO() };
  for (;;) {
    const v = await dialog(`Issue ${what}`, issList(chk.warnings, 'warn') + `
      <p class="small muted" style="margin-top:0">The total is <b>₹ ${money(total)}</b>. Issuing gives the next number, posts it to the accounts and <b>locks it</b>. After that, a mistake is corrected with a credit note.</p>
      <div class="grid g4"><label class="f span2">Date <input type="date" id="tl_date" value="${esc(t.date)}" max="${todayISO()}"></label></div>`, [{ label: 'Cancel', value: null }, { label: 'Issue And Lock', cls: 'primary', value: 'ok' }], { wide: true });
    if (v !== 'ok') return null;
    t.date = $('#tl_date').value;
    try {
      const d = await call('issue_bill', kind, doc.id, t);
      toast(`Issued as ${d.doc_no} and posted to the accounts`, false, 5000); return d;
    } catch (e) { uiErr(e, 'billing.issue'); /* message shown by call(); the dialog opens again with what was typed */ }
  }
}
onHook('recalc:after', () => {
  let box = $('#billSum'); if (!box) { $('#totWords').insertAdjacentHTML('afterend', '<div id="billSum"></div>'); box = $('#billSum'); }
  if (!isBillKind(S.kind) || !S.calc) { box.innerHTML = ''; return; }
  const g = num(S.calc.grand_total);
  if (S.kind === 'pi') {
    const adv = S.q.adv_mode === 'amount' ? Math.min(num(S.q.adv_value), g) : g * num(S.q.adv_value) / 100;
    box.innerHTML = adv > 0 ? `<table class="totals paysum"><tr class="ph"><td colspan="2">ADVANCE PAYABLE</td></tr><tr class="gt"><td>${S.q.adv_mode === 'amount' ? 'Amount' : num(S.q.adv_value) + '% of order value'}</td><td class="v">₹ ${money(r2(adv))}</td></tr></table>` : '';
  } else if (S.kind === 'inv') {
    const adj = (S.q.advance_adjustments || []).reduce((s, a) => s + num(a.amount), 0);
    box.innerHTML = adj ? `<table class="totals paysum"><tr class="ph"><td colspan="2">PAYMENT SUMMARY</td></tr><tr><td>Invoice grand total</td><td class="v">${money(g)}</td></tr><tr><td>Less: advance adjusted</td><td class="v">- ${money(adj)}</td></tr><tr class="gt"><td>Net balance payable</td><td class="v${adj > g ? ' errc' : ''}">₹ ${money(g - adj)}</td></tr></table>` : '';
    checkAdvances();
  } else box.innerHTML = '';
});
$('#edIssue').onclick = async () => {
  try { if (S.dirty || !S.q.id) await saveBill(); } catch (e) { uiErr(e, 'billing.onclick'); return; }
  const d = await tallyDialog(BKIND[S.kind], S.q, false);
  if (d) loadBill(S.kind, d, false);
};
$('#edCancel').onclick = async () => {
  const why = await dialog(`Cancel ${S.q.doc_no || 'document'}?`, `<p style="margin-top:0">Cancelling cannot be undone. The number <b>${esc(S.q.doc_no || '')}</b> stays used (it is not assigned to another bill), the document is locked, and it shows as Cancelled in the GST register.${S.kind !== 'pi' ? ' Its entry in the accounts is reversed.' : ''}${cancelNote(S.kind)}</p><label class="f">Reason (kept with the document) <input type="text" id="cxWhy"></label>`,
    [{ label: 'Keep it', value: null }, { label: 'Cancel the document', cls: 'danger', value: () => $('#cxWhy').value.trim() || null }]); if (!why) return;
  const d = await call('cancel_bill', BKIND[S.kind], S.q.id, why); loadBill(S.kind, d, false); cancelSaid(d);
};
$('#edToInv').onclick = async () => {
  if (S.dirty) { try { await saveBill(); } catch (e) { uiErr(e, 'billing.onclick'); return; } }
  const d = await call('invoice_from_proforma', S.q.id); loadBill('inv', d, true, 'Tax invoice from ' + S.q.doc_no);
  toast('Check quantities (bill only what is supplied), DCs and advance adjustment, then Save and Issue.', false, 7000);
};
$('#edToCn').onclick = () => creditNoteFor(S.q.id);
$('#edPay').onclick = () => newRc({ customer: S.q.customer, bill: S.q.id, so_id: S.q.so_id });
async function creditNoteFor(invId) {
  if (!(await leaveAnyEditorOk())) return;
  const d = await call('credit_note_from_invoice', invId);
  loadBill('cn', d, true, 'Credit note against ' + d.inv_no);
  toast('Retain only the lines (and quantities or values) being credited, select the reason, then Save and Issue.', false, 8000);
}

/* ---------- pick order lines to bill */
async function pickBillLines(soId, kind) {
  const d = await call('order_lines_for_billing', soId);
  const full = kind === 'proforma';
  const rows = d.rows.map((r, i) => {
    const q = full ? r.ordered : r.to_bill, on = Number(q) > 0;
    return `<tr data-svc="${r.service ? 1 : 0}"><td><input type="checkbox" data-pl="${i}"${on ? ' checked' : ''}></td><td>${esc(r.desc)}<div class="muted small">${esc([r.make, r.model].filter(Boolean).join(' / '))} ${r.hsn ? '· ' + esc(r.hsn) : ''}</div></td>
      <td class="num">${esc(r.ordered)} <span class="muted small">${esc(r.unit)}</span></td><td class="num">${esc(r.billed)}${Number(r.on_draft) ? `<div class="muted small">+${esc(r.on_draft)} on draft</div>` : ''}</td><td class="num"><b>${esc(r.to_bill)}</b></td>
      <td class="num"><input type="number" min="0" step="any" data-plq="${i}" value="${esc(q)}" style="width:90px;text-align:right"></td></tr>`;
  }).join('');
  const v = await dialog(`${kind === 'proforma' ? 'Lines for the proforma' : 'Lines to bill'} – ${d.order.doc_no} · ${d.order.customer}`,
    `<div class="row small" style="margin:0 0 8px;gap:6px"><span class="muted">${kind === 'proforma' ? 'Select the lines the advance is asked for.' : 'Select what was supplied / done. Quantity defaults to the unbilled balance.'}</span><span style="flex:1"></span>
       <button class="btn sm" data-plf="all">All</button><button class="btn sm" data-plf="0" title="HSN codes (goods)">Supply Only</button><button class="btn sm" data-plf="1" title="SAC codes starting 99 (services)">Services Only</button></div>
     <div style="max-height:55vh;overflow:auto"><table class="tbl"><thead><tr><th style="top:0"><input type="checkbox" id="plAll" checked></th><th style="top:0">Item</th><th class="num" style="top:0">Ordered</th><th class="num" style="top:0">Billed</th><th class="num" style="top:0">To Bill</th><th class="num" style="top:0">Qty</th></tr></thead><tbody>${rows}</tbody></table></div>`,
    [{ label: 'Cancel', value: null }, { label: 'Continue', cls: 'primary', value: 'ok' }], { wide: true });
  if (v !== 'ok') return null;
  return d.rows.map((r, i) => ({ line_id: r.line_id, qty: $(`[data-plq="${i}"]`).value, on: $(`[data-pl="${i}"]`).checked })).filter(p => p.on && Number(p.qty) > 0);
}
document.addEventListener('click', ev => {
  const b = ev.target.closest('[data-plf]'); if (!b) return;
  $$('#dlgBody tr[data-svc]').forEach(tr => { const c = tr.querySelector('[data-pl]'); c.checked = b.dataset.plf === 'all' || tr.dataset.svc === b.dataset.plf; });
});
async function billFromOrder(kind, soId) {
  if (!soId) { soId = await pickOrder(`${BILL_LABEL[kind]} for which sales order?`); if (!soId) return; }
  if (!(await leaveAnyEditorOk())) return;
  if (kind === 'ra_bill') return newRa(soId);
  const picks = await pickBillLines(soId, kind); if (!picks) return;
  if (!picks.length) return toast('No lines selected', true);
  const d = await call('bill_from_order', kind, soId, picks);
  loadBill(EKIND[kind], d, true, `New ${BILL_LABEL[kind].toLowerCase()} for ${d.so_no}`);
  if (kind === 'invoice') toast((d._advances || []).length ? 'An advance is pending adjustment – see Invoice details. Add DC numbers, then Save and Issue.' : 'Add DC numbers / e-way bill, then Save and Issue.', false, 7000);
}
async function pickIssuedBill(title) {
  const rows = [...(await call('list_bills', 'invoice')).rows, ...(await call('list_bills', 'ra_bill')).rows].filter(r => r.status === 'Issued');
  if (!rows.length) { toast('No issued invoices yet'); return null; }
  rows.sort((a, b) => (b.date > a.date ? 1 : -1));
  return cardPicker({ title, ok: 'Use This Invoice', rows,
    show: r => ({ no: r.doc_no, party: r.customer, sub: r.so_no ? 'Order ' + r.so_no : '', amt: r.grand_total, date: r.date, chips: [`<span class="chip">${esc(r.pay_status || '')}</span>`] }),
    chips: [{ label: 'Unpaid', test: r => /unpaid|part/i.test(r.pay_status || '') }, { label: 'Last 90 Days', test: r => r.date >= addDays(todayISO(), -90) }] });
}

/* ================================================================== REGISTERS */
VIEW_HOOKS.bills = loadBills;
const REG = {
  proforma: {
    cols: ['Proforma No.', 'Date', 'Customer', 'Sales order', 'Order value (₹)', 'Advance asked (₹)', 'Received (₹)', 'Valid until', 'Status'],
    row: r => [`<span class="qno" data-bact="open">${esc(r.doc_no)}</span>`, dfmt(r.date), cust(r), soLink(r), `<span class="num">${money(r.grand_total)}</span>`, money(r.advance), money(r.received), dfmt(r.valid_until), blChip(stLabel(r.pay_status, BL.kind))],
    nums: [4, 5, 6], status: r => r.pay_status,
    kpis: rows => [['Proformas', rows.length], ['Advance asked', '₹ ' + money(sum(rows, 'advance'))], ['Advance received', '₹ ' + money(sum(rows, 'received'))]],
    btns: [['From Sales Order', 'so', 'primary'], ['From Quotation', 'quote'], ['Without an Order', 'blank']],
    empty: 'No proforma invoices yet. Raise one from a sales order (or a quotation) to request an advance.'
  },
  invoice: {
    cols: ['Invoice No.', 'Date', 'Customer', 'Sales order', 'Taxable (₹)', 'Invoice total (₹)', 'Balance (₹)', 'Due', 'Status'],
    row: r => [`<span class="qno" data-bact="open">${r.doc_no ? esc(r.doc_no) : '<span class="muted">draft</span>'}</span>`, dfmt(r.date), cust(r), soLink(r), money(r.taxable), `<b>${money(r.grand_total)}</b>`, r.balance !== undefined ? money(r.balance) : '', dfmt(r.due_date) + (r.days_overdue ? `<div class="small errc">${r.days_overdue} days</div>` : ''), blChip(stLabel(r.pay_status, BL.kind))],
    nums: [4, 5, 6], status: r => r.pay_status,
    kpis: rows => { const live = rows.filter(r => r.status === 'Issued'); return [['Issued', live.length], ['Billed (taxable)', '₹ ' + money(sum(live, 'taxable'))], ['Outstanding', '₹ ' + money(sum(live, 'balance'))], ['Overdue', '₹ ' + money(sum(live.filter(r => r.pay_status === 'Overdue'), 'balance'))], ['Pending issue', rows.filter(r => r.status === 'Draft').length]]; },
    btns: [['From Sales Order', 'so', 'primary'], ['From Proforma', 'pi'], ['Without an Order', 'blank']],
    empty: 'No tax invoices yet. Use <b>From sales order…</b> so billed quantities are tracked on the order.'
  },
  ra_bill: {
    cols: ['Invoice No.', 'RA', 'Date', 'Customer', 'Sales order', 'This bill (₹)', 'Net payable (₹)', 'Balance (₹)', 'Status'],
    row: r => [`<span class="qno" data-bact="open">${r.doc_no ? esc(r.doc_no) : '<span class="muted">draft</span>'}</span>`, String(r.bill_seq || ''), dfmt(r.date), cust(r), soLink(r), money(r.taxable), `<b>${money(r.net_payable)}</b>`, r.balance !== undefined ? money(r.balance) : '', blChip(stLabel(r.pay_status, BL.kind))],
    nums: [5, 6, 7], status: r => r.pay_status,
    kpis: rows => { const live = rows.filter(r => r.status === 'Issued'); return [['RA bills issued', live.length], ['Work billed (taxable)', '₹ ' + money(sum(live, 'taxable'))], ['Outstanding', '₹ ' + money(sum(live, 'balance'))]]; },
    btns: [['New RA Bill', 'so', 'primary']],
    empty: 'No RA bills yet. Start one from a sales order: the BoQ lines and previous quantities are filled in for you.'
  },
  credit_note: {
    cols: ['Credit Note No.', 'Date', 'Customer', 'Against', 'Reason', 'Value (₹)', 'Status'],
    row: r => [`<span class="qno" data-bact="open">${r.doc_no ? esc(r.doc_no) : '<span class="muted">draft</span>'}</span>`, dfmt(r.date), cust(r), esc(r.inv_no), esc(r.reason), `<b>${money(r.grand_total)}</b>`, blChip(stLabel(r.status, BL.kind))],
    nums: [5], status: r => r.status,
    kpis: rows => [['Credit notes', rows.length], ['Credited', '₹ ' + money(sum(rows.filter(r => r.status === 'Issued'), 'grand_total'))]],
    btns: [['New Credit Note', 'inv', 'primary']],
    empty: 'No credit notes. Raise one from an issued invoice (goods returned, rate difference…).'
  },
  receipt: {
    cols: ['Receipt No.', 'Date', 'Customer', 'Received (₹)', 'TDS (₹)', 'Against', 'Advance balance (₹)', 'Mode / ref.', 'Status'],
    row: r => [`<span class="qno" data-bact="open">${esc(r.doc_no)}</span>`, dfmt(r.date), cust(r), `<b>${money(r.amount)}</b>`, money(r.tds), esc(r.against) || (num(r.advance) ? '<span class="muted small">advance</span>' : ''), num(r.advance_left) ? money(r.advance_left) : '', esc([r.mode, r.ref].filter(Boolean).join(' · ')), blChip(r.status === 'Cancelled' ? 'Cancelled' : 'Received')],
    nums: [3, 4, 6], status: r => r.status,
    kpis: rows => { const live = rows.filter(r => r.status !== 'Cancelled'); return [['Receipts', live.length], ['Received', '₹ ' + money(sum(live, 'amount'))], ['TDS deducted', '₹ ' + money(sum(live, 'tds'))], ['Unadjusted advances', '₹ ' + money(sum(live, 'advance_left'))]]; },
    btns: [['＋ Record customer receipt', 'new', 'primary']],
    empty: 'No payments recorded yet.'
  }
};
const sum = (a, k) => a.reduce((s, r) => s + num(r[k]), 0);
const cust = r => `${esc(r.customer)}${r.subject ? `<div class="small muted" style="max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.subject)}</div>` : ''}`;
const soLink = r => r.so_id ? `<a href="#" data-openso="${esc(r.so_id)}">${esc(r.so_no)}</a>` : '<span class="muted small">—</span>';
async function loadBills() {
  const R = REG[BL.kind];
  // one "New …" button: a single way goes straight there, several ways open a menu (they are ways to create, not filters)
  const NEWL = { proforma: 'New Proforma', invoice: 'New Tax Invoice', ra_bill: 'New RA Bill', credit_note: 'New Credit Note', receipt: 'Record Customer Receipt' };
  $('#bNewBtns').innerHTML = R.btns.length === 1 ? `<button class="btn primary" data-bnew="${R.btns[0][1]}">${icon('plus')} ${R.btns[0][0].replace(/^＋\s*/, '')}</button>`
    : `<button class="btn primary" id="bNewMenu" aria-haspopup="menu">${icon('plus')} ${NEWL[BL.kind] || 'New'} ${icon('chev')}</button><span class="hidden">${R.btns.map(([l, a]) => `<button data-bnew="${a}">${l}</button>`).join('')}</span>`;
  const nm = $('#bNewMenu');
  if (nm) nm.onclick = () => popMenu(nm, R.btns.map(([l, a]) => ({ label: l, icon: a === 'blank' ? 'doc' : 'arrow', act: () => $(`#bNewBtns [data-bnew="${a}"]`).click() })));
  $('#bTable thead').innerHTML = '<tr>' + R.cols.map((c, i) => `<th${R.nums.includes(i) ? ' class="num"' : ''}>${c}</th>`).join('') + '<th></th></tr>';
  if (!$('#bEntity').options.length) $('#bEntity').innerHTML = '<option value="">All companies</option>' + S.init.entities.map(e => `<option value="${esc(e.id)}">${esc(e.short)}</option>`).join('');
  try {
    const d = await call('list_bills', BL.kind); BL.rows = d.rows; BL.issues = d.issues || [];
    const fys = [...new Set(BL.rows.map(r => fyOf(r.date)).filter(Boolean))].sort().reverse(), cur = $('#bFY').value;
    $('#bFY').innerHTML = '<option value="">All Financial Years</option>' + fys.map(f => `<option value="${esc(f)}">FY 20${esc(f.replace('-', '–20'))}</option>`).join('');
    if (fys.includes(cur)) $('#bFY').value = cur;
    const sts = [...new Set(BL.rows.map(R.status).filter(Boolean))], cs = $('#bStatus').value;
    $('#bStatus').innerHTML = '<option value="">All Statuses</option>' + sts.map(s => `<option>${esc(s)}</option>`).join('');
    if (sts.includes(cs)) $('#bStatus').value = cs;
    renderBills();
  } catch (e) { uiErr(e, 'billing.js:410'); }
}
function renderBills() {
  const R = REG[BL.kind], q = $('#bSearch').value.trim().toLowerCase(), fy = $('#bFY').value, st = $('#bStatus').value, en = $('#bEntity').value;
  const rows = BL.rows.filter(r => (!fy || fyOf(r.date) === fy) && (!st || R.status(r) === st) && (!en || r.entity_id === en) &&
    (!q || [r.doc_no, r.customer, r.so_no, r.subject, r.inv_no, r.rv_no, r.ref].join(' ').toLowerCase().includes(q)));
  $('#bKpis').innerHTML = R.kpis(rows).map(([l, v]) => `<div class="kpi"><div class="l">${esc(l)}</div><div class="v">${v}</div></div>`).join('');
  $('#bIssues').innerHTML = BL.issues.length ? `<div class="alert warn"><b>Shared-folder checks:</b><ul>${BL.issues.slice(0, 12).map(i => `<li>${esc(i)}</li>`).join('')}</ul></div>` : '';
  $('#bTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}"${r.status === 'Cancelled' ? ' class="cancelled"' : ''}>${R.row(r).map((c, i) => `<td${R.nums.includes(i) ? ' class="num"' : ''}>${c}</td>`).join('')}
    <td class="act"><button class="btn sm" data-bact="pdf">PDF</button><button class="btn sm" data-bact="open">Open</button><button class="iconbtn" data-bact="more" title="More">⋯</button></td></tr>`).join('');
  $('#bEmpty').innerHTML = R.empty; $('#bEmpty').classList.toggle('hidden', rows.length > 0);
}
['#bSearch', '#bFY', '#bStatus', '#bEntity'].forEach(s => $(s).addEventListener('input', renderBills));
$('#bRefresh').onclick = loadBills;
$('#bNewBtns').addEventListener('click', async ev => {
  const b = ev.target.closest('[data-bnew]'); if (!b) return; const a = b.dataset.bnew, k = BL.kind;
  if (!(await leaveAnyEditorOk())) return;
  if (k === 'receipt') return newRc({});
  if (a === 'so') return billFromOrder(k);
  if (a === 'blank') return newBillDoc(EKIND[k]);
  if (a === 'quote') { const id = await pickQuote('Proforma invoice from which quotation?', '', true); if (!id) return; const d = await call('bill_from_quote', id); return loadBill('pi', d, true, 'Proforma from ' + d.quote_no); }
  if (a === 'pi') {
    const rows = (await call('list_bills', 'proforma')).rows.filter(r => r.status !== 'Cancelled');
    if (!rows.length) return toast('No proforma invoices');
    const id = await cardPicker({ title: 'Tax invoice from which proforma?', ok: 'Use This Proforma', rows,
      show: r => ({ no: r.doc_no, party: r.customer, sub: r.so_no ? 'Order ' + r.so_no : (r.quote_no ? 'Quotation ' + r.quote_no : ''), amt: r.grand_total, date: r.date }),
      chips: [{ label: 'Last 90 Days', test: r => r.date >= addDays(todayISO(), -90) }] });
    if (!id) return; const d = await call('invoice_from_proforma', id); return loadBill('inv', d, true, 'Tax invoice from ' + d.pi_no);
  }
  if (a === 'inv') { const id = await pickIssuedBill('Credit note against which invoice?'); if (id) creditNoteFor(id); }
});
$('#bTable tbody').addEventListener('click', async ev => {
  const el = ev.target.closest('[data-bact]'); if (!el) return;
  const id = el.closest('tr').dataset.id, r = BL.rows.find(x => x.id === id), act = el.dataset.bact;
  if (act === 'open') return openAny(BL.kind, id);
  if (act === 'pdf') { const p = await call('export_bill_pdf', BL.kind, id, true); toast('PDF saved: ' + p.path, false, 6000); return loadBills(); }
  if (act === 'more') return billMore(r);
});
async function billMore(r) {
  const k = BL.kind, btns = [{ label: 'Close', value: null }];
  if ((k === 'invoice' || k === 'ra_bill') && r.status === 'Issued') btns.push({ label: 'Credit Note', value: 'cn' }, { label: 'Record Customer Receipt', value: 'pay' });
  if (k === 'proforma' && r.status !== 'Cancelled') btns.push({ label: '→ Tax Invoice', value: 'inv' }, { label: 'Record Advance', value: 'adv' });
  const issuedLike = k === 'receipt' || k === 'proforma' ? r.status !== 'Cancelled' : r.status === 'Issued';
  if (issuedLike && S.init.can_cancel !== false) btns.push({ label: 'Cancel', cls: 'danger', value: 'cancel' });
  if (k === 'receipt' && r.rv_no) btns.push({ label: 'GST Receipt Voucher PDF', value: 'rv' });
  if (k !== 'receipt' && k !== 'proforma' && r.status === 'Draft') btns.push({ label: 'Delete Draft', cls: 'danger', value: 'del' });
  const v = await dialog(r.doc_no || 'Draft', `<p>${esc(r.customer)} · ${blChip(REG[k].status(r))}</p><p class="small muted">Issued tax documents are never deleted: their number stays used. Cancel them with a reason instead.</p>`, btns);
  if (!v) return;
  if (v === 'rv') { const p = await call('export_bill_pdf', 'receipt', r.id, true, true); toast('PDF saved: ' + p.path, false, 6000); }
  if (v === 'cn') return creditNoteFor(r.id);
  if (v === 'pay') return newRc({ customer: { name: r.customer }, bill: r.id });
  if (v === 'adv') return newRc({ customer: { name: r.customer }, pi: r.id, so_id: r.so_id });
  if (v === 'inv') { const d = await call('invoice_from_proforma', r.id); return loadBill('inv', d, true, 'Tax invoice from ' + r.doc_no); }
  if (v === 'cancel') { const why = await promptDlg('Cancel ' + (r.doc_no || ''), 'Reason.' + cancelNote(k)); if (!why) return; cancelSaid(await call('cancel_bill', k, r.id, why)); }
  if (v === 'del') { if (!await confirmDlg('Delete draft?', `Delete <b>${esc(r.doc_no || 'this draft')}</b>? Drafts have no number yet, so nothing else changes. A backup copy is kept in the backups on the main PC.`, 'Delete', 'danger')) return; await call('delete_bill', k, r.id); toast('Deleted'); }
  loadBills();
}

/* ================================================================== RA BILL EDITOR */
async function newRa(soId) {
  const d = await call('bill_from_order', 'ra_bill', soId); loadRa(d, true);
  toast(`RA bill ${d.bill_seq} for ${d.so_no}: enter the quantities done in this period, then Save and Issue.`, false, 7000);
}
async function openRa(id) { loadRa(await call('get_bill', 'ra_bill', id), false); }
function loadRa(d, dirty) {
  BL.ra = d; BL.raVer = d.version || 0; BL.lastEditor = 'raedit'; setRaDirty(dirty);
  showView('raedit'); renderRa(); raRecalc();
}
function setRaDirty(v) { BL.raDirty = v; $('#raDirty').classList.toggle('hidden', !v); }
const raLocked = () => ['Issued', 'Cancelled'].includes(BL.ra.status);
function renderRa() {
  const d = BL.ra, lock = raLocked();
  $('#raTitle').textContent = d.doc_no ? `${d.doc_no}  ·  RA ${String(d.bill_seq || 1).padStart(2, '0')}` : `RA Bill ${String(d.bill_seq || 1).padStart(2, '0')} – draft`;
  const rsl = stLabel(d.status || 'Draft', 'ra_bill');
  $('#raChip').className = 'chip bl-' + rsl.replace(/[^A-Za-z]/g, ''); $('#raChip').textContent = rsl;
  $('#raLinks').innerHTML = d.so_id ? `${esc(d.customer.name)} · sales order <a href="#" data-openso="${esc(d.so_id)}"><b>${esc(d.so_no)}</b></a>${d.cust_po_no ? ' · PO ' + esc(d.cust_po_no) : ''}` : '';
  $$('[data-ra]').forEach(el => { const v = d[el.dataset.ra]; if (el.type === 'checkbox') el.checked = !!v; else el.value = v ?? ''; el.disabled = lock; });
  $('#raIssue').classList.toggle('hidden', !(d.status === 'Draft' || false)); $('#raSave').classList.toggle('hidden', lock);
  $('#raCancel').classList.toggle('hidden', d.status !== 'Issued'); $('#raToCn').classList.toggle('hidden', d.status !== 'Issued'); $('#raPay').classList.toggle('hidden', d.status !== 'Issued');
  $('#raFill').disabled = lock; $('#raZero').disabled = lock;
  $('#raLock').classList.toggle('hidden', !lock);
  $('#raLock').innerHTML = d.status === 'Cancelled' ? `<b>Cancelled</b> – ${esc(d.cancel_reason || '')}` : '<b>Issued</b> – this RA bill is locked. Corrections go in the next RA bill or a credit note.' + ((d.tally || {}).irn ? ` IRN ${esc(d.tally.irn.slice(0, 16))}…` : '') + einvButtons(d);
  if (d.status === 'Issued') einvWire($('#raLock'), 'ra_bill', d, x => loadRa(x, false));
  let n = 0;
  $('#raTable tbody').innerHTML = (d.items || []).map((it, i) => {
    if (it.type === 'section') return `<tr class="ovsec"><td colspan="10">${esc(it.desc)}</td></tr>`;
    // a line priced for supply and installation comes as two rows: the installation row sits under its supply row
    const prevIt = (d.items || [])[i - 1], cont = it.ra_part === 'inst' && prevIt && prevIt.so_line === it.so_line && prevIt.ra_part === 'supply';
    if (!cont) n++;
    const part = it.ra_part ? `<span class="rapart ${it.ra_part}">${it.ra_part === 'inst' ? 'Installation' : 'Supply'}</span>` : '';
    return `<tr data-i="${i}"${cont ? ' class="racont"' : ''}><td>${cont ? '' : n}</td><td>${cont ? part : esc(it.desc) + (part ? ' ' + part : '')}${!cont && (it.make || it.model) ? `<div class="small muted">${esc([it.make, it.model].filter(Boolean).join(' / '))}</div>` : ''}</td><td>${esc(it.unit)}</td><td class="num">${esc(it.boq_qty)}</td><td class="num">${rateText(it.rate)}</td><td class="num">${esc(it.prev_qty)}</td>
      <td class="num"><input type="text" class="n" data-raq="${i}" value="${esc(it.qty)}" ${lock ? 'disabled' : ''} style="width:86px"></td><td class="num" data-cum></td><td class="num" data-amt></td><td class="num" data-pct></td></tr>`;
  }).join('');
  paintRaRows();
  $('#raMeta').innerHTML = d.id ? `Created by <b>${esc(d.created_by || '')}</b> ${esc(dtfmt(d.created_at))}<br>Last saved by <b>${esc(d.updated_by || '')}</b> · v${d.version}${d.issued_on ? `<br>Issued ${esc(dtfmt(d.issued_on))} by ${esc(d.issued_by || '')}` : ''}${d.pdf ? '<br>PDF: ' + esc(d.pdf) : ''}`
    : 'Save the measurement as a draft, check it, then click Issue. The number is assigned on issue and the bill is posted to the accounts.';
  renderNav();
}
function paintRaRows() {
  (BL.ra.items || []).forEach((it, i) => {
    const tr = $(`#raTable tr[data-i="${i}"]`); if (!tr) return;
    const cum = num(it.prev_qty) + num(it.qty), boq = num(it.boq_qty);
    tr.querySelector('[data-cum]').textContent = Math.round(cum * 1000) / 1000;
    tr.querySelector('[data-cum]').classList.toggle('errc', cum > boq);
    tr.querySelector('[data-amt]').textContent = money(r2(num(it.qty) * num(it.rate)));
    tr.querySelector('[data-pct]').textContent = boq ? Math.round(cum / boq * 100) + '%' : '';
  });
}
$('#view-raedit').addEventListener('input', ev => {
  const el = ev.target; if (!BL.ra || raLocked()) return;
  if (el.dataset.raq !== undefined) { BL.ra.items[+el.dataset.raq].qty = el.value; paintRaRows(); }
  else if (el.dataset.ra) BL.ra[el.dataset.ra] = el.type === 'checkbox' ? el.checked : el.value;
  else return;
  setRaDirty(true); raRecalcSoon(); renderNav();
});
const raRecalcSoon = debounce(() => raRecalc(), 300);
async function raRecalc() {
  if (!BL.ra) return;
  const d = BL.ra, mine = BL.raNo = (BL.raNo || 0) + 1;
  let r; try { r = await call('ra_preview', d); } catch (e) { uiErr(e, 'billing.raRecalc'); return; }
  if (mine !== BL.raNo) return;                             // a later change is being calculated
  if (d !== BL.ra) return BL.ra ? raRecalc() : undefined;   // saved, or another bill opened, while it was calculated
  const a = r.abstract, L = r.ledger;
  BL.raAbs = a; BL.raTaxMode = r.tax_mode; if (typeof renderTallySteps === 'function') renderTallySteps();
  $('#raTax').className = 'chip ' + (r.tax_mode === 'INTER' ? 'inter' : 'intra'); $('#raTax').textContent = r.tax_mode === 'INTER' ? 'IGST' : 'CGST + SGST';
  const rows = [['A. Work completed to date', a.value_to_date], ['B. Less: previous bills', -Number(a.value_previous)], ['C. This bill (A − B)', a.value_this]];
  (a.tax_rows || []).forEach(t => rows.push([t.label + ' on C', t.amount]));
  if (num(a.round_off)) rows.push(['Round off', a.round_off]);
  rows.push(['Gross bill value', a.gross_rounded]);
  if (num(a.retention)) rows.push([`Less: retention ${d.retention_pct}%`, -Number(a.retention)]);
  if (num(a.recovery)) rows.push(['Less: advance recovery', -Number(a.recovery)]);
  if (num(a.tds_it)) rows.push([`Less: income-tax TDS ${d.tds_it_pct}%`, -Number(a.tds_it)]);
  if (num(a.tds_gst)) rows.push([`Less: GST TDS ${d.tds_gst_pct}%`, -Number(a.tds_gst)]);
  if (num(a.retention_release)) rows.push(['Add: retention released', a.retention_release]);
  $('#raAbs').innerHTML = rows.map(([l, v]) => `<tr><td>${esc(l)}</td><td class="v">${money(v)}</td></tr>`).join('') + `<tr class="gt"><td>Net payable ₹</td><td class="v">${money(a.net_payable)}</td></tr>`;
  $('#raWords').textContent = a.words;
  const w = [];
  if (num(L.advance_received)) w.push(`<div class="alert info small">Mobilisation advance ₹ ${money(L.advance_received)} · recovered to date ₹ ${money(L.advance_recovered)} · balance to be recovered ₹ ${money(a.advance_outstanding)}${num(a.recovery_due) > num(a.recovery) ? ' (recovery limited to the balance)' : ''}.</div>`);
  else if (num(d.mob_adv_pct)) w.push('<div class="alert warn small">No mobilisation advance is recorded against this order, so nothing is recovered. Record the advance under Receipts From Customers (kind: mobilisation).</div>');
  if (num(L.retention_held)) w.push(`<div class="small muted">Retention held from earlier bills: ₹ ${money(L.retention_held)}${d.final_bill ? ' – released in this final bill.' : '.'}</div>`);
  (a.over_boq || []).forEach(o => w.push(`<div class="alert warn small">'${esc(o.desc.slice(0, 50))}': cumulative ${esc(o.cum)} is more than the BoQ quantity ${esc(o.boq)}.</div>`));
  if (a.certified_diff && num(a.certified_diff)) w.push(`<div class="alert warn small">Client certified ₹ ${money(d.certified_amount)}: ${num(a.certified_diff) < 0 ? 'less' : 'more'} than this bill by ₹ ${money(Math.abs(num(a.certified_diff)))}. Adjust the quantities to the certified measurement before issuing.</div>`);
  $('#raWarn').innerHTML = w.join('');
}
async function saveRa(force = false) {
  try {
    const d = BL.ra, keep = whileSaving(d), saved = await call('save_bill', 'ra_bill', d, BL.raVer, force);
    if (BL.ra !== d) return saved;
    const typed = keep(saved);
    BL.ra = saved; BL.raVer = saved.version; setRaDirty(typed); renderRa(); raRecalc(); toast('Saved RA bill (draft)'); return saved;
  } catch (e) {
    if (e.resp && e.resp.conflict && await confirmDlg('Changed by a colleague', esc(e.message) + '<br>Overwrite with your version?', 'Overwrite', 'danger')) return saveRa(true);
    throw e;
  }
}
$('#raSave').onclick = () => saveRa().catch(() => {});
$('#raBack').onclick = () => goTab('bills:ra_bill');
$('#raFill').onclick = () => { BL.ra.items.forEach(it => { if (it.type !== 'section') it.qty = String(Math.max(0, Math.round((num(it.boq_qty) - num(it.prev_qty)) * 1000) / 1000)); }); setRaDirty(true); renderRa(); raRecalc(); };
$('#raZero').onclick = () => { BL.ra.items.forEach(it => { if (it.type !== 'section') it.qty = ''; }); setRaDirty(true); renderRa(); raRecalc(); };
$('#raIssue').onclick = async () => {
  try { if (BL.raDirty || !BL.ra.id) await saveRa(); } catch (e) { uiErr(e, 'billing.onclick'); return; }
  const d = await tallyDialog('ra_bill', BL.ra, false);
  if (d) loadRa(d, false);
};
$('#raCancel').onclick = async () => { const why = await promptDlg('Cancel ' + BL.ra.doc_no, 'Reason.' + cancelNote('ra_bill')); if (!why) return; const d = await call('cancel_bill', 'ra_bill', BL.ra.id, why); loadRa(d, false); cancelSaid(d); };
$('#raToCn').onclick = () => creditNoteFor(BL.ra.id);
$('#raPay').onclick = () => newRc({ customer: BL.ra.customer, bill: BL.ra.id, so_id: BL.ra.so_id });
$('#raPreview').onclick = () => previewDoc(BL.ra, async () => {
  try { if (BL.raDirty || !BL.ra.id) await saveRa(); } catch (e) { uiErr(e, 'billing.onclick'); return; }
  const p = await call('export_bill_pdf', 'ra_bill', BL.ra.id, true); toast('PDF saved: ' + p.path, false, 6000);
});

/* ---------- print preview for documents outside the shared editor */
async function previewDoc(...a) { runHooks('previewdoc:before'); const r = await _previewDoc(...a); runHooks('previewdoc:after'); return r; }
async function _previewDoc(doc, onSave) {
  const st = $('#pvStatus');
  st.innerHTML = '<span class="spin"></span> Building preview…'; $('#pvModal').classList.remove('hidden');
  $('#pvFrame').classList.add('hidden');
  window.pvSaveOverride = onSave;
  pvGate(doc.kind === 'ra_bill', doc);
  try {
    const r = await call('preview_pdf', doc);
    $('#pvPages').innerHTML = (r.images || []).map((u, i) => `<div class="pvpage"><img src="${u}" alt="Page ${i + 1}"><div class="pvno">Page ${i + 1} of ${r.images.length}</div></div>`).join('');
    applyZoom(); st.textContent = `${r.pages} page${r.pages > 1 ? 's' : ''}`;
  } catch (e) { uiErr(e, 'billing.previewDoc'); st.textContent = 'Preview failed: ' + e.message; }
}

/* ================================================================== PAYMENTS RECEIVED */
async function newRc(pre) {
  if (!(await leaveAnyEditorOk())) return;
  const d = await call('new_bill', 'receipt', S.init.last_entity || null);
  d.customer = Object.assign({ name: '' }, clone(pre.customer || {}));      // this page shows the name only, so the rest comes from the customer's record
  if (pre.so_id) d.so_id = pre.so_id;
  if (pre.pi) { d.advance.pi_id = pre.pi; }
  d._open = { bills: [], orders: [], proformas: [] };
  loadRc(d, true);
  await refreshRcOpen();
  if (pre.bill) {
    const b = BL.rc._open.bills.find(x => x.id === pre.bill);
    if (b) { BL.rc.allocations = [{ doc_id: b.id, amount: b.balance, tds: '' }]; BL.rc.amount = b.balance; }
  }
  if (pre.pi) { const p = BL.rc._open.proformas.find(x => x.id === pre.pi); if (p) { BL.rc.amount = p.advance; BL.rc.so_id = p.so_id || BL.rc.so_id; } }
  if (!pre.bill && (pre.so_id || pre.pi)) BL.rc.advance.type = BL.rc.advance.type || 'advance';
  renderRc();
}
async function openRc(id) { loadRc(await call('get_bill', 'receipt', id), false); }
function loadRc(d, dirty) {
  BL.rc = d; BL.rcVer = d.version || 0; BL.lastEditor = 'rcedit'; setRcDirty(dirty);
  showView('rcedit');
  if (!$('[data-rc="mode"]').options.length) $('[data-rc="mode"]').innerHTML = (S.init.pay_modes || []).map(m => `<option>${esc(m)}</option>`).join('');
  $('[data-rc="entity_id"]').innerHTML = S.init.entities.map(e => `<option value="${esc(e.id)}">${esc(e.short)}</option>`).join('');
  $('#rcCust').innerHTML = (S.customers || []).map(c => `<option value="${esc(c.name)}">`).join('');
  renderRc();
}
function setRcDirty(v) { BL.rcDirty = v; $('#rcDirty').classList.toggle('hidden', !v); }
async function refreshRcOpen() {
  const name = (BL.rc.customer || {}).name || '';
  BL.rc._open = name.trim() ? await call('open_bills', name, BL.rc.id || null) : { bills: [], orders: [], proformas: [] };
}
const getR = (o, p) => p.split('.').reduce((a, k) => (a || {})[k], o);
function renderRc() {
  const d = BL.rc, cancelled = d.status === 'Cancelled', op = d._open || { bills: [], orders: [], proformas: [] };
  d.advance = d.advance || {};
  $('#rcTitle').textContent = d.doc_no || 'New customer receipt';
  $('#rcChip').className = 'chip bl-' + (d.status || 'Received').replace(/\s/g, ''); $('#rcChip').textContent = d.status || 'Received';
  $('[data-rc="so_id"]').innerHTML = '<option value="">—</option>' + op.orders.map(o => `<option value="${esc(o.id)}">${esc(o.doc_no)} ${esc(o.subject ? '· ' + o.subject.slice(0, 40) : '')}</option>`).join('');
  $('[data-rc="advance.pi_id"]').innerHTML = '<option value="">—</option>' + op.proformas.map(p => `<option value="${esc(p.id)}">${esc(p.doc_no)} · advance ₹ ${money(p.advance)}</option>`).join('');
  $$('[data-rc]').forEach(el => { const v = getR(d, el.dataset.rc); el.value = v ?? ''; el.disabled = cancelled; });
  if (!d.advance.type) $('[data-rc="advance.type"]').value = 'advance';
  const alloc = Object.fromEntries((d.allocations || []).map(a => [a.doc_id, a]));
  $('#rcBills').innerHTML = op.bills.length ? `<table class="tbl"><thead><tr><th style="top:0">Bill</th><th style="top:0">Date</th><th style="top:0">Due</th><th class="num" style="top:0">Balance (₹)</th><th class="num" style="top:0">Amount Received (₹)</th><th class="num" style="top:0">TDS Deducted (₹)</th></tr></thead><tbody>${op.bills.map(b => `<tr><td>${esc(b.doc_no)} <span class="small muted">${b.kind === 'ra_bill' ? 'RA bill' : ''}</span></td><td>${dfmt(b.date)}</td><td>${dfmt(b.due_date)}${b.days_overdue ? ` <span class="small errc">${b.days_overdue}d</span>` : ''}</td><td class="num">${money(b.balance)}</td>
     <td class="num"><input type="text" class="n" data-rca="${esc(b.id)}" data-f="amount" value="${esc((alloc[b.id] || {}).amount || '')}" style="width:110px" ${cancelled ? 'disabled' : ''}></td>
     <td class="num"><input type="text" class="n" data-rca="${esc(b.id)}" data-f="tds" value="${esc((alloc[b.id] || {}).tds || '')}" style="width:90px" ${cancelled || num(b.tds_on_bill) ? 'disabled' : ''} ${num(b.tds_on_bill) ? `title="TDS of ₹ ${money(b.tds_on_bill)} is already recorded on this RA bill"` : ''}></td></tr>`).join('')}</tbody></table>`
    : `<div class="small muted">${(d.customer || {}).name ? 'No open invoices for this customer – the whole amount is an advance.' : 'Enter who paid to see their open invoices.'}</div>`;
  $('#rcCancel').classList.toggle('hidden', !d.id || cancelled); $('#rcSave').classList.toggle('hidden', cancelled);
  $('#rcPdf').disabled = !d.id;
  paintRcSum();
  $('#rcMeta').innerHTML = d.id ? `Recorded by <b>${esc(d.created_by || '')}</b> ${esc(dtfmt(d.created_at))} · v${d.version}${d.cancel_reason ? `<br><b>Cancelled</b>: ${esc(d.cancel_reason)}` : ''}`
    : 'The receipt number is assigned on saving.';
  renderNav();
}
function paintRcSum() {
  const d = BL.rc, amt = num(d.amount), al = (d.allocations || []).reduce((s, a) => s + num(a.amount), 0), tds = (d.allocations || []).reduce((s, a) => s + num(a.tds), 0), adv = Math.max(0, amt - al);
  $('#rcSum').innerHTML = `<tr><td>Amount received</td><td class="v">${money(amt)}</td></tr><tr><td>Against bills</td><td class="v">${money(al)}</td></tr><tr><td>TDS deducted by customer</td><td class="v">${money(tds)}</td></tr><tr class="gt"><td>Advance (on account)</td><td class="v">₹ ${money(adv)}</td></tr>` + (d._advance_left !== undefined && !BL.rcDirty && num(d._advance_left) !== adv ? `<tr><td>of which pending adjustment / recovery</td><td class="v">${money(d._advance_left)}</td></tr>` : '') + (al > amt ? '<tr><td colspan="2" class="errc small">More is allocated than received.</td></tr>' : '');
  $('#rcAdvNote').innerHTML = adv > 0 ? `<b>₹ ${money(adv)}</b> is not against a bill: it is kept as an advance. A normal advance is adjusted on a later tax invoice (Payment Summary); a mobilisation advance is recovered through RA bills.` : 'The whole amount is against bills.';
  const svc = r2(adv * num(d.advance.service_pct) / 100), rate = String(d.advance.gst_pct || '').trim() ? num(d.advance.gst_pct) : 18, gst = r2(svc * rate / (100 + rate));
  $('#rcVoucher').innerHTML = gst > 0 ? `<div class="alert info small">Advance for services ₹ ${money(svc)} = taxable value ₹ ${money(svc - gst)} + GST ₹ ${money(gst)}. ${d.rv_no ? `GST receipt voucher <b>${esc(d.rv_no)}</b> is issued. <button class="btn sm" id="rcRv">Voucher PDF</button>` : 'Saving issues a GST receipt voucher and posts this GST as payable. It is adjusted when the advance is used on a bill or refunded.'}</div>`
    : adv > 0 && !d.id ? '<div class="small muted">GST is payable on an advance for services when it is received. Enter the part of this advance that is for services. Goods carry no GST on an advance.</div>' : '';
}
$('#view-rcedit').addEventListener('click', async ev => { if (!ev.target.closest('#rcRv')) return; const p = await call('export_bill_pdf', 'receipt', BL.rc.id, true, true); toast('PDF saved: ' + p.path, false, 6000); });
$('#view-rcedit').addEventListener('input', async ev => {
  const el = ev.target, d = BL.rc; if (!d || d.status === 'Cancelled') return;
  if (el.dataset.rca) {
    const a = (d.allocations || []).filter(x => x.doc_id !== el.dataset.rca), cur = (d.allocations || []).find(x => x.doc_id === el.dataset.rca) || { doc_id: el.dataset.rca, amount: '', tds: '' };
    cur[el.dataset.f] = el.value; if (num(cur.amount) || num(cur.tds)) a.push(cur); d.allocations = a;
  } else if (el.dataset.rc) {
    const ks = el.dataset.rc.split('.'); let t = d; ks.slice(0, -1).forEach(k => { t[k] = t[k] || {}; t = t[k]; }); t[ks.at(-1)] = el.value;
  } else return;
  setRcDirty(true); paintRcSum();
});
$('[data-rc="customer.name"]').addEventListener('change', async () => {
  const d = BL.rc, c = (S.customers || []).find(x => x.name.toLowerCase() === d.customer.name.trim().toLowerCase());
  d.customer = { name: d.customer.name }; if (c) partyFrom(d.customer, c, '');
  d.allocations = []; d.so_id = ''; d.advance.pi_id = '';      // another payer: nothing of the one before stays
  await refreshRcOpen(); renderRc();
});
$('[data-rc="advance.pi_id"]').addEventListener('change', () => { const p = (BL.rc._open.proformas || []).find(x => x.id === BL.rc.advance.pi_id); if (p && p.so_id) { BL.rc.so_id = p.so_id; renderRc(); } });
$('#rcAuto').onclick = () => {
  const d = BL.rc; let left = num(d.amount); d.allocations = [];
  for (const b of d._open.bills) { if (left <= 0) break; const x = Math.min(left, num(b.balance)); d.allocations.push({ doc_id: b.id, amount: String(r2(x)), tds: '' }); left -= x; }
  setRcDirty(true); renderRc();
};
async function saveRc(force = false) {
  try {
    const d = BL.rc, keep = whileSaving(d), saved = await call('save_bill', 'receipt', d, BL.rcVer, force);
    if (BL.rc !== d) return saved;
    const typed = keep(saved);
    BL.rc = saved; BL.rcVer = saved.version; setRcDirty(typed); renderRc();
    toast('Saved ' + saved.doc_no); return saved;
  } catch (e) {
    if (e.resp && e.resp.conflict && await confirmDlg('Changed by a colleague', esc(e.message) + '<br>Overwrite with your version?', 'Overwrite', 'danger')) return saveRc(true);
    throw e;
  }
}
$('#rcSave').onclick = () => saveRc().catch(() => {});
$('#rcBack').onclick = () => goTab('bills:receipt');
$('#rcCancel').onclick = async () => { const why = await promptDlg('Cancel ' + BL.rc.doc_no, 'Reason (e.g. cheque dishonoured, duplicate entry)'); if (!why) return; await call('cancel_bill', 'receipt', BL.rc.id, why); openRc(BL.rc.id); };
$('#rcPdf').onclick = async () => { try { if (BL.rcDirty) await saveRc(); } catch (e) { uiErr(e, 'billing.onclick'); return; } const p = await call('export_bill_pdf', 'receipt', BL.rc.id, true); toast('PDF saved: ' + p.path, false, 6000); };

/* ================================================================== ORDER VIEW: billing buttons + ledger */
$('#ovPi').onclick = () => billFromOrder('proforma', DD.ov.order.id);
$('#ovInv').onclick = () => billFromOrder('invoice', DD.ov.order.id);
$('#ovRa').onclick = () => billFromOrder('ra_bill', DD.ov.order.id);
$('#ovRc').onclick = () => newRc({ customer: DD.ov.order.customer, so_id: DD.ov.order.id });
onHook('orderview:rendered', () => {
  const L = DD.ov.ra || {};
  $('#ovRaLedger').innerHTML = (L.bills || num(L.advance_received)) ? `<b>RA bills:</b> ${L.bills} · work billed ₹ ${money(L.value_billed)} · retention held ₹ ${money(L.retention_held)}${num(L.advance_received) ? ` · mobilisation advance ₹ ${money(L.advance_received)}, recovered ₹ ${money(L.advance_recovered)}` : ''}` : '';
  $$('#ovDocs tbody tr').forEach((tr, i) => {
    const x = DD.ov.docs[i]; if (!x || x.balance === undefined) return;
    tr.lastElementChild.innerHTML += `<div class="small muted">bal ${money(x.balance)} · ${esc(x.pay_status)}</div>`;
  });
  // the three stages of the order: how far each has got
  const rows = (DD.ov.lines.rows || []).filter(r => r.type !== 'section'), docs = DD.ov.docs || [];
  const T = DD.ov.lines.totals || {}, ordered = num(T.ordered_value), billed = num(T.billed_value);
  const nBought = rows.filter(r => num(r.to_buy) <= 0).length, pos = docs.filter(x => x.kind === 'vendor_po').length, vqs = docs.filter(x => x.kind === 'vendor_quote').length;
  const bar = (id, f) => { $(id).style.width = Math.max(0, Math.min(100, Math.round(f * 100))) + '%'; };
  bar('#stBuyBar', rows.length ? nBought / rows.length : 0);
  $('#stBuyStat').innerHTML = rows.length ? `<b>${nBought} of ${rows.length}</b> lines purchased · ${vqs} RFQ / quote${vqs === 1 ? '' : 's'} · ${pos} PO${pos === 1 ? '' : 's'}` : 'Add lines to the order first';
  bar('#stBillBar', ordered ? billed / ordered : 0);
  const notIssued = docs.filter(x => ['invoice', 'ra_bill'].includes(x.kind) && x.status === 'Draft').length;
  $('#stBillStat').innerHTML = `<b>₹ ${money(billed)}</b> of ₹ ${money(ordered)} billed (excl. GST)` + (notIssued ? ` · <span class="warnc">${notIssued} not issued</span>` : '');
  const bills = docs.filter(x => ['invoice', 'ra_bill'].includes(x.kind) && x.status === 'Issued');
  const due = bills.reduce((s, x) => s + num(x.total), 0), bal = bills.reduce((s, x) => s + num(x.balance), 0);
  const adv = docs.filter(x => x.kind === 'receipt' && x.status !== 'Cancelled').reduce((s, x) => s + num(x.total), 0);
  bar('#stColBar', due ? (due - bal) / due : 0);
  $('#stColStat').innerHTML = due ? `<b>₹ ${money(due - bal)}</b> collected of ₹ ${money(due)} billed` + (bal > 0 ? ` · <span class="warnc">₹ ${money(bal)} due</span>` : '') : (adv ? `Advance received ₹ ${money(adv)}` : 'Nothing billed yet');
  $('#stBuy').classList.toggle('done', rows.length > 0 && nBought === rows.length);
  $('#stBill').classList.toggle('done', ordered > 0 && billed >= ordered);
  $('#stCollect').classList.toggle('done', due > 0 && bal <= 0 && billed >= ordered);
  // the four figures that matter, in one row above the stages
  let k = $('#ovKpis');
  if (!k) { k = document.createElement('div'); k.id = 'ovKpis'; k.className = 'kpis'; $('#ovHead').before(k); }
  k.innerHTML = [['Order value (taxable)', ordered], ['Billed (taxable)', billed], ['Balance to bill', Math.max(0, ordered - billed)], ['Collected', due - bal]]
    .map(([l, v]) => `<div class="kpi"><div class="l">${esc(l)}</div><div class="v">₹ ${money(v)}</div></div>`).join('');
  // one filled button on the page: the next step (cost what is still to be purchased, then bill, then collect)
  const vis = id => { const b = $(id); return b && !b.classList.contains('hidden') && !b.classList.contains('noperm') && b.offsetParent !== null; };
  const next = rows.some(r => num(r.to_buy) > 0) && vis('#ovPo') ? '#ovPo'
    : ordered - billed > 0.5 ? (vis('#ovInv') ? '#ovInv' : vis('#ovRa') ? '#ovRa' : null) : bal > 0.5 && vis('#ovRc') ? '#ovRc' : null;
  ['#ovVq', '#ovPo', '#ovPi', '#ovInv', '#ovRa', '#ovRc'].forEach(id => { const b = $(id); if (!b) return; b.classList.toggle('primary', id === next); b.classList.toggle('tonal', id !== next); });
});

/* ================================================================== DASHBOARD */
VIEW_HOOKS.dashboard = loadDashboard;
async function loadDashboard() {
  let d; try { d = await call('dashboard'); } catch (e) { uiErr(e, 'billing.loadDashboard'); return; }
  $('#dbWhen').textContent = `FY ${d.fy} · ${new Date().toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}`;
  $('#dbKpis').innerHTML = d.kpis.map(k => `<div class="kpi${k.alert ? ' alert' : ''}${k.go ? ' go' : ''}"${k.go ? ` data-rep="${k.go}"` : ''} title="${esc(k.hint || '')}"><div class="l">${esc(k.label)}</div><div class="v">${k.type === 'money' ? '₹ ' + money(k.value) : esc(k.value)}</div></div>`).join('');
  const tallyN = Number((d.kpis.find(k => k.key === 'tally') || {}).value || 0);
  const hid = new Set((d.hidden || []).map(k => d[k])), list = (title, rows, fn, empty, more) => hid.has(rows) ? '' : `<div class="card"><h3>${title}</h3>${rows.length ? `<table class="tbl"><tbody>${rows.map(fn).join('')}</tbody></table>${more || ''}` : `<div class="small muted">${empty}</div>`}</div>`;
  $('#dbLists').innerHTML =
    list('Overdue Bills', d.overdue, r => `<tr><td><a href="#" data-opendoc="${esc(r.id)}" data-kind="${esc(r.kind)}">${esc(r.doc_no)}</a></td><td>${esc(r.customer)}</td><td class="num">₹ ${money(r.balance)}</td><td class="num errc">${r.days_overdue} days</td></tr>`, 'No overdue amounts.') +
    list('Orders with Lines Pending Purchase', d.to_buy, r => `<tr><td><a href="#" data-openso="${esc(r.id)}">${esc(r.doc_no)}</a></td><td>${esc(r.customer)}</td><td class="num">${r.lines} line${r.lines > 1 ? 's' : ''}</td></tr>`, 'All open order lines have been purchased.') +
    list('Bills Pending Issue', d.drafts, r => `<tr><td><a href="#" data-opendoc="${esc(r.id)}" data-kind="${esc(r.kind)}">${esc(r.label || BILL_LABEL[r.kind] || 'Document')}</a>${r.doc_no ? ` <span class="small muted">${esc(r.doc_no)}</span>` : ''}</td><td>${esc(r.customer)}</td><td>${dfmt(r.date)}</td></tr>`, 'Every bill is issued.', tallyN > d.drafts.length ? `<a href="#" class="small" data-rep="tally" style="display:inline-block;margin-top:8px">All ${tallyN} in Bills Pending Issue ›</a>` : '') +
    list('Proforma Advances Awaited', d.pi_due, r => `<tr><td><a href="#" data-opendoc="${esc(r.id)}" data-kind="proforma">${esc(r.doc_no)}</a></td><td>${esc(r.customer)}</td><td class="num">₹ ${money(r.due)}</td><td>${r.valid_until ? 'valid to ' + dfmt(r.valid_until) : ''}</td></tr>`, 'None.') +
    list('Vendor POs in Draft', d.po_drafts, r => `<tr><td><a href="#" data-opendoc="${esc(r.id)}" data-kind="vendor_po">${esc(r.doc_no)}</a></td><td>${esc(r.vendor)}</td><td>${dfmt(r.date)}</td></tr>`, 'None.');
}
$('#dbRefresh').onclick = () => loadDashboard();   // the latest loadDashboard
$('#dbKpis').addEventListener('click', ev => { const k = ev.target.closest('[data-rep]'); if (!k) return; BL.rep = k.dataset.rep; goTab('reports'); });
$('#dbLists').addEventListener('click', ev => { const k = ev.target.closest('a[data-rep]'); if (!k) return; ev.preventDefault(); goPage('#rep:' + k.dataset.rep); });

/* ================================================================== REPORTS */
VIEW_HOOKS.reports = () => {
  if (!$('#rpEntity').options.length) $('#rpEntity').innerHTML = '<option value="">All companies</option>' + S.init.entities.map(e => `<option value="${esc(e.id)}">${esc(e.short)}</option>`).join('');
  $('#repList').innerHTML = (S.init.reports || []).map(r => `<button class="repbtn${r.key === BL.rep ? ' active' : ''}" data-rk="${r.key}"><b>${esc(r.label)}</b><span>${esc(r.hint)}</span></button>`).join('');
  if (BL.rep) pickReport(BL.rep, true);
};
function pickReport(key, run) {
  BL.rep = key; const r = (S.init.reports || []).find(x => x.key === key) || {};
  $$('#repList .repbtn').forEach(b => b.classList.toggle('active', b.dataset.rk === key));
  $('#repTitle').textContent = r.label || 'Reports'; $('#repHint').textContent = r.hint || '';
  $('#rpOpenL').classList.toggle('hidden', key !== 'order_lines'); $('#rpDraftL').classList.toggle('hidden', !['purchase_register'].includes(key)); $('#rpB2bL').classList.toggle('hidden', key !== 'hsn_summary');
  if (run) runReport();
}
$('#repList').addEventListener('click', ev => { const b = ev.target.closest('[data-rk]'); if (b) pickReport(b.dataset.rk, true); });
const repParams = () => ({ from: $('#rpFrom').value, to: $('#rpTo').value, entity: $('#rpEntity').value, customer: $('#rpCust').value, open_only: $('#rpOpen').checked, with_drafts: $('#rpDraft').checked, split_b2b: $('#rpB2b').checked });
$('#rpPeriod').onchange = () => {
  const v = $('#rpPeriod').value, t = todayISO(), y = +t.slice(0, 4), m = +t.slice(5, 7); let f = '', to = '';
  const iso = (yy, mm, dd) => `${yy}-${String(mm).padStart(2, '0')}-${String(dd).padStart(2, '0')}`, last = (yy, mm) => new Date(yy, mm, 0).getDate();
  if (v === 'month') { f = iso(y, m, 1); to = iso(y, m, last(y, m)); }
  if (v === 'lastmonth') { const yy = m === 1 ? y - 1 : y, mm = m === 1 ? 12 : m - 1; f = iso(yy, mm, 1); to = iso(yy, mm, last(yy, mm)); }
  if (v === 'quarter') { const qs = [4, 7, 10, 1].find(s => m >= s && m < s + 3) || 1; f = iso(y, qs, 1); to = iso(y, qs + 2, last(y, qs + 2)); }
  if (v === 'fy') { const s = m >= 4 ? y : y - 1; f = iso(s, 4, 1); to = iso(s + 1, 3, 31); }
  $('#rpFrom').value = f; $('#rpTo').value = to; $('#rpPeriod').value = ''; if (BL.rep) runReport();
};
async function runReport() {
  if (!BL.rep) return toast('Select a report on the left');
  const res = await call('run_report', BL.rep, repParams()); BL.repRes = res;
  const cols = res.columns, isN = c => ['money', 'qty', 'pct'].includes(c.type);
  const cell = (c, v) => c.type === 'money' ? (v === '' || v === undefined ? '' : money(v)) : c.type === 'date' ? dfmt(v) : c.type === 'pct' ? (v === '' ? '' : esc(v) + '%') : esc(v);
  $('#repTable thead').innerHTML = '<tr>' + cols.map(c => `<th${isN(c) ? ' class="num"' : ''}>${esc(c.label)}</th>`).join('') + '</tr>';
  $('#repTable tbody').innerHTML = res.rows.map((r, i) => `<tr${repLink(r) ? ` class="clk" data-ri="${i}"` : ''}>${cols.map(c => `<td${isN(c) ? ' class="num"' : ''}>${cell(c, r[c.key])}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${cols.length}" class="empty">No records for these filters.</td></tr>`;
  $('#repTable tfoot').innerHTML = res.rows.length && Object.keys(res.totals || {}).length ? '<tr>' + cols.map((c, i) => `<td${isN(c) ? ' class="num"' : ''}><b>${i === 0 ? 'Total' : (res.totals[c.key] !== undefined ? cell(c, res.totals[c.key]) : '')}</b></td>`).join('') + '</tr>' : '';
  $('#repNote').textContent = `${res.rows.length} row${res.rows.length === 1 ? '' : 's'}. ${res.note || ''}`;
}
$('#rpRun').onclick = runReport;
// a report row links to its document: the API sends _kind/_id; a raw [kind, id] in _open is accepted too
function repLink(r) { return r && (r._open ? { kind: r._open[0], id: r._open[1] } : r._id ? { kind: r._kind, id: r._id } : null); }
$('#repTable tbody').addEventListener('click', ev => { const tr = ev.target.closest('tr[data-ri]'); if (!tr) return; const l = repLink(BL.repRes.rows[+tr.dataset.ri]); if (l) openAny(l.kind, l.id); });
$('#rpXlsx').onclick = async () => { if (!BL.rep) return; const p = await call('export_report', BL.rep, repParams(), 'xlsx'); toast('Saved: ' + p.path, false, 6000); };
$('#rpCsv').onclick = async () => { if (!BL.rep) return; const p = await call('export_report', BL.rep, repParams(), 'csv'); toast('Saved: ' + p.path, false, 6000); };

