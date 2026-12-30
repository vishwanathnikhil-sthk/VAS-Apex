/* v2.14: approvals (E5), allowed status moves (E3), roles you can build (segregation of duties), Purchase Overview (P1).
   The Python side enforces every rule again; this file shows them plainly. */

/* ================================================================== E3 allowed status moves (same table as core/approvals.py) */
const MOVES = {
  quote: { Draft: ['Sent', 'Lost', 'Cancelled'], Sent: ['Under Negotiation', 'On Hold', 'Won', 'Lost'], 'Under Negotiation': ['Sent', 'On Hold', 'Won', 'Lost'],
    'On Hold': ['Sent', 'Under Negotiation', 'Won', 'Lost'], Expired: ['Sent', 'Under Negotiation', 'Won', 'Lost'], Won: [], Lost: [], Revised: [], Cancelled: [] },
  order: { Open: ['Closed', 'Cancelled'], Closed: [], Cancelled: [] },
  vendor_po: { Draft: ['Issued', 'Cancelled'], Issued: ['Accepted', 'Partly delivered', 'Delivered', 'Cancelled'], Accepted: ['Partly delivered', 'Delivered', 'Cancelled'],
    'Partly delivered': ['Delivered'], Delivered: ['Closed'], Closed: [], Cancelled: [] },
};
const REOPEN = { quote: { Won: 'Under Negotiation', Lost: 'Under Negotiation' }, order: { Closed: 'Open' }, vendor_po: { Closed: 'Delivered' } };
function movesFrom(kind, cur) {
  const st = cur || (kind === 'order' ? 'Open' : 'Draft');
  const n = [...((MOVES[kind] || {})[st] || [])];
  if (hasF('reopen') && REOPEN[kind] && REOPEN[kind][st]) n.push(REOPEN[kind][st]);
  return n;
}
const moveOk = (kind, cur, to) => !MOVES[kind] || to === cur || movesFrom(kind, cur).includes(to);
const docKindOf = () => ({ quote: 'quote', so: 'order', po: 'vendor_po', cn: 'credit_note' })[S.kind];

// the status menu in the page head offers only the allowed moves
const _statusMenu_mv = statusMenu;
statusMenu = function () {
  const sel = $('#edStatus'), chip = $('#edStatusChip'), k = docKindOf();
  if (!chip.classList.contains('chipbtn')) return;
  if (!k || !MOVES[k]) return _statusMenu_mv();
  const cur = (S.q && S.q.status) || sel.value;
  const opts = [...sel.options].map(o => o.value).filter(v => v === cur || moveOk(k, cur, v));
  if (opts.length < 2) return toast(`A ${k === 'quote' ? 'quotation' : 'document'} that is ${cur} cannot change status${REOPEN[k] && REOPEN[k][cur] ? ' (reopening needs the Reopen right)' : ''}.`);
  popMenu(chip, opts.map(v => ({ label: v, checked: v === cur, act: () => { sel.value = v; sel.dispatchEvent(new Event('change')); } })));
};
// selects that hold a status (sales order, vendor PO forms): options that are not allowed are greyed out
function limitSelect(sel, kind, cur) {
  if (!sel) return;
  [...sel.options].forEach(o => { o.disabled = !moveOk(kind, cur, o.value); o.title = o.disabled ? `Not from ${cur}` : ''; });
}
document.addEventListener('focusin', e => {
  const t = e.target;
  if (t.id === 'edStatus' && S.q) limitSelect(t, docKindOf(), S.q.status);
  if (t.id === 'o_status' && S.q) limitSelect(t, 'order', S.q.status || 'Open');
  if (t.id === 'p_status' && S.q && S.kind === 'po') limitSelect(t, 'vendor_po', S.q.status || 'Draft');
});
// quotation register: the status pill offers only the allowed moves
document.addEventListener('click', e => {
  const pill = e.target.closest('#regTable .chipbtn'); if (!pill) return;
  setTimeout(() => {
    const cur = pill.textContent.trim();
    $$('.popmenu [role="menuitem"], .popmenu button').forEach(b => {
      const v = b.textContent.trim().replace(/^✓\s*/, '');
      if (MOVES.quote[v] !== undefined && !moveOk('quote', cur, v)) b.remove();
    });
  }, 0);
}, true);

/* ================================================================== E5 approval bar on the document */
const APPR_KIND = () => {
  if (S.view === 'editor' && S.q && S.q.id) return { kind: docKindOf(), d: S.q, reopen: () => reopenCurrent() };
  if (S.view === 'orderview' && DD.ov && DD.ov.order) return { kind: 'order', d: DD.ov.order, reopen: () => openOrderView(DD.ov.order.id) };
  return null;
};
function reopenCurrent() {
  const id = S.q.id;
  if (S.kind === 'quote') return openQuote(id);
  if (S.kind === 'so') return openOrderView(id);
  if (S.kind === 'po') return openVendor('po', id);
  if (S.kind === 'cn') return openBill('cn', id);
}
function paintApproval() {
  $$('.apprbar').forEach(x => x.remove());
  const t = APPR_KIND(); if (!t || !t.kind || !['quote', 'order', 'vendor_po', 'credit_note'].includes(t.kind)) return;
  const a = t.d.approval || {}; const st = a.state || 'none';
  if (st === 'none') return;
  const view = $('#view-' + S.view); if (!view) return;
  const fn = { quote: 'approve_quote', order: 'approve_so', vendor_po: 'approve_po', credit_note: 'approve_cn' }[t.kind];
  const mine = [t.d.created_uid, a.requested_uid].includes(me().id) || (!t.d.created_uid && t.d.created_by === me().name);      // two people may have one name
  const row = (APX.rows || []).find(r => r.id === t.d.id);
  const canAp = row ? row.can_approve : (hasF(fn) && st === 'pending' && !mine);
  if (!row && st === 'pending' && APX.at === 0) loadApprovals(true).then(() => { if (APX.rows.some(r => r.id === t.d.id)) paintApproval(); });
  const what = { quote: 'mark it Sent or Won, or create an order from it', order: 'raise vendor POs or bills against it', vendor_po: 'save its PDF or issue it', credit_note: 'issue it' }[t.kind];
  let html;
  if (st === 'pending') html = `<div class="apprbar pending" role="status"><div><b>Pending approval</b> · ${(a.reasons || []).map(esc).join('; ')}
      <div class="small muted">Asked by ${esc(a.requested_by || t.d.created_by || '')} ${esc(dtfmt(a.requested_at || ''))}. Until it is approved you cannot ${what}.${a.note ? ' ' + esc(a.note) : ''}${mine && row && row.approvers && row.approvers.length ? ` Approvers: ${row.approvers.map(esc).join(', ')}.` : ''}</div></div>
      ${canAp ? `<div class="apbtns"><button class="btn" data-apx="reject">Not approved…</button><button class="btn primary" data-apx="approve">Approve</button></div>` : ''}</div>`;
  else if (st === 'rejected') html = `<div class="apprbar rejected" role="status"><div><b>Not approved</b> by ${esc(a.by)} ${esc(dtfmt(a.at))}: ${esc(a.note || '')}
      <div class="small muted">Change the document and save: it is resubmitted for approval.</div></div></div>`;
  else html = `<div class="apprbar ok" role="status"><div>✓ <b>Approved</b> by ${esc(a.by)} ${esc(dtfmt(a.at))}${a.self ? ' <span class="chip st-Lost" title="No other approver was available">self-approved</span>' : ''}${a.note ? ` · ${esc(a.note)}` : ''}
      <div class="small muted">Changing lines, quantities, rates or the total requires fresh approval.</div></div></div>`;
  view.insertAdjacentHTML('afterbegin', html);
  const bar = view.querySelector('.apprbar');
  bar.addEventListener('click', async e => {
    const b = e.target.closest('[data-apx]'); if (!b) return;
    if (typeof S.dirty !== 'undefined' && S.dirty && S.view === 'editor') return toast('Save your changes first.');
    let note = '';
    if (b.dataset.apx === 'reject') {
      note = await promptDlg('Not approved', 'Reason for return to the preparer'); if (!note) return;
      await call('reject_doc', t.kind, t.d.id, note); toast('Returned: not approved.');
    } else {
      if (mine) { note = await promptDlg('Approve your own document?', 'No other user can approve it. Enter the reason (retained on the record)'); if (!note) return; }
      await call('approve_doc', t.kind, t.d.id, note); toast('Approved.');
    }
    APX.at = 0; APX.rows = []; t.reopen();
  });
}
onHook('nav:rendered', () => setTimeout(() => { paintApproval(); paintCancelAsk(); }, 0));
/* the request to cancel an issued tax invoice or RA bill */
function paintCancelAsk() {
  $$('.cancelbar').forEach(x => x.remove());
  const ra = S.view === 'raedit', d = ra ? BL.ra : S.view === 'editor' && S.kind === 'inv' ? S.q : null, r = d && d.status === 'Issued' && d.cancel_request;
  const cb = ra ? $('#raCancel') : $('#edCancel'); if (d && cb) cb.disabled = !!(r && r.state === 'pending');
  if (!r || !['pending', 'rejected'].includes(r.state)) return;
  const mine = r.uid === me().id, boss = hasF('approve_cancel') && !mine, wait = r.state === 'pending', kind = ra ? 'ra_bill' : 'invoice';
  $('#view-' + S.view).insertAdjacentHTML('afterbegin', `<div class="apprbar cancelbar ${wait ? 'pending' : 'rejected'}" role="status"><div><b>${wait ? 'Cancellation pending approval' : 'Cancellation not approved'}</b> · ${esc(wait ? r.reason : r.note)}
      <div class="small muted">${wait ? `Requested by ${esc(r.by)} ${esc(dtfmt(r.at))}. The document stays issued, and its entry stays in the accounts, until this is approved.` : `Returned by ${esc(r.returned_by)} ${esc(dtfmt(r.returned_at))}. The document stays issued.`}</div></div>
      <div class="apbtns">${boss && wait ? '<button class="btn" data-cxa="return">Not approved…</button><button class="btn danger" data-cxa="ok">Approve and cancel</button>' : mine ? `<button class="btn" data-cxa="withdraw">${wait ? 'Withdraw request' : 'Close'}</button>` : ''}</div></div>`);
  $('#view-' + S.view + ' .cancelbar').addEventListener('click', async e => {
    const b = e.target.closest('[data-cxa]'); if (!b) return; let x;
    if (b.dataset.cxa === 'ok') { if (!await confirmDlg('Approve and cancel?', `<b>${esc(d.doc_no)}</b> is cancelled and its entry in the accounts is reversed. This cannot be undone.`, 'Approve and cancel', 'danger')) return; x = await call('cancel_bill', kind, d.id, r.reason); toast('Cancelled'); }
    else { let note = ''; if (b.dataset.cxa === 'return') { note = await promptDlg('Not approved', 'Reason for return to the Accountant'); if (!note) return; } x = await call('return_cancel', kind, d.id, note); toast(b.dataset.cxa === 'return' ? 'Returned: not approved.' : wait ? 'Request withdrawn.' : 'Closed.'); }
    APX.at = 0; APX.rows = []; if (ra) loadRa(x, false); else loadBill('inv', x, false);
  });
}
const cancelSaid = d => { APX.at = 0; toast(d.status === 'Issued' ? 'Cancellation sent for approval.' : 'Cancelled'); };
const cancelNote = k => ['inv', 'invoice', 'ra_bill'].includes(k) && !hasF('approve_cancel') ? ' The Owner or an Admin must approve it first.' : '';

/* ================================================================== E5 approvals page and Home */
const APX = { at: 0, rows: [] };
async function loadApprovals(force) {
  if (!force && Date.now() - APX.at < 30000) return APX.rows;
  try { const r = await callRaw('approvals_pending'); if (r && r.ok) { APX.rows = r.data; APX.at = Date.now(); } } catch (e) { uiErr(e, 'v214.js:112'); }
  return APX.rows;
}
const KLBL = { invoice: 'Tax invoice', ra_bill: 'RA bill', quote: 'Quotation', order: 'Sales order', vendor_po: 'Vendor PO', credit_note: 'Credit note' };
function openApprDoc(k, id) {
  return leaveAnyEditorOk().then(ok => {
    if (!ok) return;
    if (k === 'quote') return openQuote(id);
    if (k === 'order') return openOrderView(id);
    if (k === 'vendor_po') return openVendor('po', id);
    if (k === 'credit_note') return openBill('cn', id);
    return openAny(k, id);
  });
}
async function renderApprovalsPage() {
  const rows = await loadApprovals(true);
  const tbl = (list, empty) => list.length ? `<table class="tbl"><thead><tr><th>Document</th><th>Customer / vendor</th><th class="num">Value (₹)</th><th>Why</th><th>Asked by</th><th></th></tr></thead><tbody>${list.map(r => `<tr class="clk" data-apopen="${esc(r.kind)}|${esc(r.id)}">
      <td><span class="muted small">${esc(KLBL[r.kind])}</span><br><b>${esc(r.doc_no)}</b></td><td>${esc(r.party)}</td><td class="num">${money(r.value)}</td>
      <td class="small">${(r.reasons || []).map(esc).join('<br>')}${r.state === 'rejected' ? `<div class="errc">Not approved by ${esc(r.by)}: ${esc(r.note)}</div>` : ''}</td>
      <td class="small">${esc(r.requested_by)}<br><span class="muted">${esc(dtfmt(r.requested_at))}</span></td><td class="right"><span class="chev">›</span></td></tr>`).join('')}</tbody></table>`
    : `<div class="state first">${icon('check')}<div>${empty}</div></div>`;
  const mine = rows.filter(r => r.can_approve && !r.mine), own = rows.filter(r => r.mine);
  $('#apMine').innerHTML = ['approve_quote', 'approve_so', 'approve_po', 'approve_cn', 'approve_cancel', 'approve_vbill', 'approve_pay'].some(hasF) ? tbl(mine, 'Nothing is pending your approval.') : '<p class="small muted" style="margin:0">Your role does not approve documents.</p>';
  $('#apOwn').innerHTML = tbl(own, 'None of your documents is pending.');
  const a = S.init.app || {};
  $('#apRules').innerHTML = a.appr_on === false ? 'Approvals are disabled (Settings › Rules &amp; Limits).' :
    `Rules: quotations below ${a.appr_quote_margin_pct ?? 15}% margin or sold below cost · sales orders from ₹ ${Number(a.appr_so_value ?? 2500000).toLocaleString('en-IN')} · vendor POs from ₹ ${Number(a.appr_po_value ?? 500000).toLocaleString('en-IN')} or below ${a.appr_quote_margin_pct ?? 15}% margin${a.appr_cn !== false ? ' · every credit note' : ''} · cancellation of an issued tax invoice or RA bill by an Accountant${a.appr_vbill_match !== false ? ' · vendor bills that do not match their PO and delivery' : ''} · payments to vendors from ₹ ${Number(a.appr_vpay_value ?? 100000).toLocaleString('en-IN')}. No user can approve their own document.`;
  $('#apWhen').textContent = 'as of ' + new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}
VIEW_HOOKS.approvals = renderApprovalsPage;
$('#apRefresh').onclick = renderApprovalsPage;
$('#view-approvals').addEventListener('click', e => { const tr = e.target.closest('[data-apopen]'); if (!tr) return; const [k, id] = tr.dataset.apopen.split('|'); openApprDoc(k, id); });
async function paintHomeApprovals() {
  const box = $('#hmAttn'); if (!box || S.view !== 'home') return;
  const rows = await loadApprovals(true);
  $$('#hmAttn .attnchip.apx').forEach(c => c.remove());
  const forMe = rows.filter(r => r.can_approve && !r.mine).length, own = rows.filter(r => r.mine && r.state === 'pending').length, back = rows.filter(r => r.mine && r.state === 'rejected').length;
  const chips = [forMe && ['err', `${forMe} pending your approval`], back && ['warn', `${back} of yours not approved`], own && ['info', `${own} of yours pending approval`]].filter(Boolean)
    .map(([c, t]) => `<button class="attnchip ${c} apx" data-hgo="approvals">${esc(t)}<span class="chev">›</span></button>`).join('');
  if (!chips) return;
  const ok = box.querySelector('.attnok'); if (ok) ok.remove();
  const lab = box.querySelector('.attnl'); if (lab) lab.insertAdjacentHTML('afterend', chips); else box.insertAdjacentHTML('afterbegin', chips);
}
const _loadHome_ap = loadHome;
loadHome = async function (...a) {
  const r = await _loadHome_ap.apply(this, a);
  // links to pages this person cannot open are not shown (a module card with nothing left keeps its heading only)
  $$('#hmMods .modlinks a[data-hgo], #hmUtil .modlinks a[data-hgo]').forEach(l => { l.hidden = typeof canTab === 'function' && !canTab(l.dataset.hgo); });
  paintHomeApprovals(); return r;
};
VIEW_HOOKS.home = loadHome;

// registers: a "Pending approval" chip on the row, and a filter
function flagApprovalRows() {
  const lists = [['#regTable', () => S.rows], ['#oTable', () => DD.orders], ['#poTable', () => PU.pos], ['#bTable', () => BL.rows]];
  for (const [sel, src] of lists) {
    const rows = (src() || []);
    $$(sel + ' tbody tr[data-id]').forEach(tr => {
      const r = rows.find(x => x.id === tr.dataset.id); const st = r && r.approval;
      const old = tr.querySelector('.apchip');
      const want = st === 'pending' ? ['wait', 'Pending approval'] : st === 'rejected' ? ['no', 'Not approved'] : null;
      if (!want) { if (old) old.remove(); tr.classList.remove('apwait'); return; }
      tr.classList.add('apwait');
      if (old) return;
      const cell = tr.querySelector('.qno, .rowkey') || tr.cells[1] || tr.cells[0];
      cell.insertAdjacentHTML('afterend', ` <span class="chip apchip ap-${want[0]}">${want[1]}</span>`);
    });
    const t = $(sel); if (t) t.classList.toggle('only-ap', !!APF[sel]);
  }
}
const APF = {};
for (const sel of ['#regTable', '#oTable', '#poTable', '#bTable']) {
  const tb = $(sel + ' tbody'); if (!tb) continue;
  new MutationObserver(() => setTimeout(flagApprovalRows, 0)).observe(tb, { childList: true });
  const bar = $(sel).closest('.card') && $(sel).closest('.card').querySelector('.row');
  if (bar && !bar.querySelector('.apfilter')) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'fchip apfilter'; b.textContent = 'Pending approval'; b.setAttribute('aria-pressed', 'false');
    b.onclick = () => { APF[sel] = !APF[sel]; b.classList.toggle('on', APF[sel]); b.setAttribute('aria-pressed', String(!!APF[sel])); flagApprovalRows(); };
    const sp = bar.querySelector('.spacer, [style*="flex:1"]'); if (sp) sp.before(b); else bar.append(b);
  }
}

/* ================================================================== quotations: internal cost and margin (people who may see margins) */
function quoteMargin() {
  let sell = 0, cost = 0, known = 0, n = 0;
  for (const it of S.q.items || []) {
    const num = v => Number(String(v ?? '').replace(/[,%\s]/g, '')) || 0, q = num(it.qty);
    if (it.type === 'section' || !q) continue;
    n++;
    const c = num(it.cost); if (!(c > 0)) continue;
    known++;
    const base = q * (num(it.rate) + num(it.inst_rate)), s = Math.max(0, num(it.disc_pct) ? base * (1 - num(it.disc_pct) / 100) : base - num(it.disc_amt));
    sell += s; cost += c * q;
  }
  const pct = sell ? Math.round((sell - cost) / sell * 1000) / 10 : null;
  return { pct: Number.isFinite(pct) ? pct : null, known, n };      // an impossible rate shows no margin, not NaN (v3.0.0)
}
function paintMargin() {
  $$('#qMargin').forEach(x => x.remove());
  if (S.view !== 'editor' || S.kind !== 'quote' || !S.q || !auth().margins) return;
  const m = quoteMargin(), lim = Number((S.init.app || {}).appr_quote_margin_pct ?? 15);
  const t = $('#totalsTbl'); if (!t) return; const host = t.parentElement;
  const low = m.pct !== null && m.pct < lim;
  host.insertAdjacentHTML('beforeend', `<div id="qMargin" class="small ${low ? 'errc' : 'muted'}" style="margin-top:8px" title="Internal: never printed. Costs come from the product list's last purchase rate when blank.">
    ${m.pct === null ? (m.n ? `Margin: type costs in the Cost column to see it.` : '') : `Margin <b>${m.pct}%</b>${m.known < m.n ? ` (${m.known} of ${m.n} lines have a cost)` : ''}${low ? ` · below ${lim}%, so it needs approval` : ''}`}</div>`);
}
const _recalc_m = recalc;
recalc = function (...a) { const r = _recalc_m.apply(this, a); try { paintMargin(); } catch (e) { uiErr(e, 'v214.js:217'); } return r; };

/* ================================================================== roles: built-in and your own */
const AREA_SHORT = { quote: 'Quotes', so: 'Orders', vq: 'RFQs', po: 'POs', vbill: 'Vendor bills', vpay: 'Vendor payments', proforma: 'Proforma', invoice: 'Invoices', cn: 'Credit notes', receipt: 'Payments in', masters: 'Masters' };
const RL = { data: null };
async function loadRoles() { const r = await callRaw('list_roles'); if (r && r.ok) RL.data = r.data; return RL.data; }
function roleConflicts(keys) {
  const d = RL.data; if (!d) return [];
  const p = {}, f = new Set();
  for (const k of keys) { const r = d.roles.find(x => x.key === k); if (!r) continue; Object.entries(r.perms || {}).forEach(([a, l]) => { if (LVL[l] > LVL[p[a] || '']) p[a] = l; }); (r.funcs || []).forEach(x => f.add(x)); }
  return [['quote', 'approve_quote', 'quotations'], ['so', 'approve_so', 'sales orders'], ['po', 'approve_po', 'vendor POs'], ['cn', 'approve_cn', 'credit notes'], ['vbill', 'approve_vbill', 'vendor bills'], ['vpay', 'approve_pay', 'payments to vendors']]
    .filter(([a, fn]) => LVL[p[a] || ''] >= 2 && f.has(fn)).map(x => x[2]);
}
async function renderRoles() {
  const box = $('#uRoles'); if (!box || !isAdmin()) return;
  const d = await loadRoles(); if (!d) return;
  const lv = l => ({ '': '—', V: 'View', E: 'Prepare', I: 'Issue' })[l || ''];
  box.innerHTML = `<div class="row" style="margin-bottom:8px"><span class="small muted">A person's rights are the sum of their roles. Built-in roles follow segregation of duties: whoever prepares a document cannot approve it, and Accounts records what Sales and Purchase prepare.</span><span style="flex:1"></span><button class="btn" id="rlNew">＋ New role</button></div>
    <div class="tblwrap"><table class="tbl rolestbl"><thead><tr><th>Role</th>${d.areas.map(a => `<th class="c" title="${esc(a.label)}">${esc(AREA_SHORT[a.key] || a.label)}</th>`).join('')}<th>Functions</th><th class="num">People</th><th></th></tr></thead><tbody>
    ${d.roles.map(r => `<tr><td><b>${esc(r.label)}</b>${r.builtin ? '' : ' <span class="chip">Custom</span>'}<div class="small muted">${esc(r.hint || '')}</div></td>
      ${d.areas.map(a => `<td class="c small lv-${(r.perms || {})[a.key] || 'x'}">${lv((r.perms || {})[a.key])}</td>`).join('')}
      <td class="small">${(r.funcs || []).includes('system') ? 'All functions' : (r.funcs || []).map(f => esc((d.funcs.find(x => x.key === f) || {}).label || f)).join(', ') || '<span class="muted">—</span>'}${!(r.funcs || []).includes('system') && roleConflicts([r.key]).length ? `<div class="errc">⚠ Prepares and approves ${roleConflicts([r.key]).join(', ')}</div>` : ''}</td>
      <td class="num">${d.in_use[r.key] || 0}</td>
      <td class="right nowrap"><button class="btn sm" data-rl="dup:${esc(r.key)}">Duplicate</button>${r.builtin ? '' : ` <button class="btn sm" data-rl="edit:${esc(r.key)}">Edit</button> <button class="btn sm danger" data-rl="del:${esc(r.key)}">Delete</button>`}</td></tr>`).join('')}
    </tbody></table></div>`;
}
async function editRole(base, isCopy) {
  const d = RL.data; const r = base ? JSON.parse(JSON.stringify(base)) : { label: '', hint: '', perms: {}, funcs: [], reports: [] };
  if (isCopy) { r.key = ''; r.label = 'Copy of ' + r.label; if (r.reports === 'all') r.reports = d.reports.map(x => x.key); }
  const out = await dialog(base && !isCopy ? 'Edit Role' : 'New Role', `<div class="grid g2">
      <label class="f">Name <input type="text" id="rlName" value="${esc(r.label)}" maxlength="40"></label>
      <label class="f">Role description <input type="text" id="rlHint" value="${esc(r.hint || '')}" maxlength="160"></label></div>
    <h4 style="margin:12px 0 6px">Permissions by area</h4>
    <div class="rlareas">${d.areas.map(a => `<label class="f">${esc(a.label)} <select data-area="${a.key}">${d.levels.map(l => `<option value="${l.key}" ${((r.perms || {})[a.key] || '') === l.key ? 'selected' : ''}>${esc(l.label)}</option>`).join('')}</select></label>`).join('')}</div>
    <p class="small muted" style="margin:4px 0 0">Prepare = create and edit drafts. Prepare &amp; issue = also send, issue or record.</p>
    <h4 style="margin:12px 0 6px">Functions</h4>
    <div class="rlfuncs">${d.funcs.map(f => `<label title="${esc(f.hint)}"><input type="checkbox" value="${f.key}" ${(r.funcs || []).includes(f.key) ? 'checked' : ''}> ${esc(f.label)}<span class="small muted">${esc(f.hint)}</span></label>`).join('')}</div>
    <h4 style="margin:12px 0 6px">Reports <span class="small muted">(all of them with the "All reports" function)</span></h4>
    <div class="rlreps">${d.reports.map(x => `<label><input type="checkbox" value="${x.key}" ${(r.reports === 'all' || (r.reports || []).includes(x.key)) ? 'checked' : ''}> ${esc(x.label)}</label>`).join('')}</div>
    <div id="rlWarn" class="errc small" role="status" style="margin-top:8px"></div>`,
    [{ label: 'Cancel', value: null }, { label: 'Save role', cls: 'primary', value: () => ({
      key: base && !isCopy ? base.key : '', label: $('#rlName').value, hint: $('#rlHint').value,
      perms: Object.fromEntries($$('.rlareas select').map(s => [s.dataset.area, s.value]).filter(x => x[1])),
      funcs: $$('.rlfuncs input:checked').map(x => x.value), reports: $$('.rlreps input:checked').map(x => x.value) }) }],
    { onOpen: () => {} });
  if (!out) return;
  const res = await call('save_role', out);
  toast(res.conflicts && res.conflicts.length ? `Saved. Note: this role ${res.conflicts.join('; ')} (segregation of duties). No user can approve their own document.` : 'Role saved.', false, 6000);
  S.init.auth = await call('auth_state'); loadUsers();
}
document.addEventListener('change', e => {      // live warning in the role editor
  if (!e.target.closest('.rlareas, .rlfuncs')) return;
  const p = Object.fromEntries($$('.rlareas select').map(s => [s.dataset.area, s.value])), f = new Set($$('.rlfuncs input:checked').map(x => x.value));
  const c = [['quote', 'approve_quote', 'quotations'], ['so', 'approve_so', 'sales orders'], ['po', 'approve_po', 'vendor POs'], ['cn', 'approve_cn', 'credit notes'], ['vbill', 'approve_vbill', 'vendor bills'], ['vpay', 'approve_pay', 'payments to vendors']].filter(([a, fn]) => LVL[p[a] || ''] >= 2 && f.has(fn)).map(x => x[2]);
  const w = $('#rlWarn'); if (w) w.textContent = c.length ? `⚠ This role prepares and approves ${c.join(', ')}. Segregation of duties: give approving to a different role where you can.` : '';
});
document.addEventListener('change', e => {      // the same warning when giving one person two roles
  if (!e.target.closest('.ueroles')) return;
  const keys = $$('.ueroles input:checked').map(x => x.value), c = roleConflicts(keys);
  let w = $('#ueWarn'); if (!w) { $('.ueroles').insertAdjacentHTML('afterend', '<div id="ueWarn" class="errc small" role="status"></div>'); w = $('#ueWarn'); }
  w.textContent = c.length ? `⚠ With these roles the person prepares and approves ${c.join(', ')}. They still cannot approve their own documents.` : '';
});
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-rl], #rlNew'); if (!b) return;
  if (!RL.data) await loadRoles();
  if (b.id === 'rlNew') return editRole(null, false);
  const [act, key] = b.dataset.rl.split(':'); const r = RL.data.roles.find(x => x.key === key);
  if (act === 'dup') return editRole(r, true);
  if (act === 'edit') return editRole(r, false);
  if (act === 'del' && await confirmDlg(`Delete the role ${r.label}?`, 'No user has this role, so nothing else changes. This cannot be undone.', 'Delete', 'danger')) { await call('delete_role', key); toast('Role deleted.'); loadUsers(); }
});
// auth.js loads after this file and declares loadUsers, so the wrap waits until every script has run
document.addEventListener('DOMContentLoaded', () => {
  const _loadUsers_rl = loadUsers;
  loadUsers = async function (...a) { const r = await _loadUsers_rl.apply(this, a); await renderRoles(); return r; };
  ST_HOOKS.users = loadUsers;
});

/* ================================================================== P1 Purchase Overview (Procure-to-Pay) */
const P2P = { data: null, stage: null };
async function loadP2P() {
  let r; try { r = await call('p2p_overview'); } catch (e) { uiErr(e, 'v214.loadP2P'); return; }
  P2P.data = r;
  if (!P2P.stage || !r.stages.some(s => s.key === P2P.stage)) P2P.stage = (r.stages.find(s => s.count) || r.stages[0]).key;
  paintP2P();
  $('#p2pWhen').textContent = `${r.closed_month} PO${r.closed_month === 1 ? '' : 's'} closed this month`;
}
function paintP2P() {
  const r = P2P.data; if (!r) return;
  $('#p2pSteps').innerHTML = r.stages.map((s, i) => `<button class="p2pstep${s.key === P2P.stage ? ' on' : ''}" role="tab" aria-selected="${s.key === P2P.stage}" data-p2p="${s.key}">
      <span class="n">${i + 1}</span><span class="l keepcase">${esc(s.label)}</span><span class="c">${s.count}</span><span class="v small">₹ ${money(s.value)}</span></button>`).join('<span class="p2parrow" aria-hidden="true">›</span>');
  const s = r.stages.find(x => x.key === P2P.stage);
  $('#p2pList').innerHTML = `<h3>${esc(s.label)} <span class="small muted">· ${esc(s.hint)}</span></h3>` + (s.items.length
    ? `<table class="tbl"><thead><tr><th>Document</th><th>Customer / vendor</th><th>Detail</th><th class="num">Value (₹)</th><th class="num">Days</th></tr></thead><tbody>${s.items.map(x => `<tr class="clk" data-p2open="${esc(x.kind)}|${esc(x.id)}">
        <td><b>${esc(x.doc_no)}</b>${x.approval === 'pending' ? ' <span class="chip apchip ap-wait">Pending approval</span>' : ''}</td><td>${esc(x.party)}</td><td class="small">${esc(x.sub)}</td><td class="num">${money(x.value)}</td><td class="num${x.days > 14 ? ' errc' : ''}">${x.days ?? ''}</td></tr>`).join('')}</tbody></table>`
    : `<div class="state first">${icon('check')}<div>No records at this stage.</div></div>`);
}
VIEW_HOOKS.p2p = loadP2P;
$('#p2pRefresh').onclick = loadP2P;
$('#p2pSteps').addEventListener('click', e => { const b = e.target.closest('[data-p2p]'); if (!b) return; P2P.stage = b.dataset.p2p; paintP2P(); });
$('#p2pList').addEventListener('click', e => {
  const tr = e.target.closest('[data-p2open]'); if (!tr) return; const [k, id] = tr.dataset.p2open.split('|');
  if (k === 'vendor_bill') return openAny(k, id);
  leaveAnyEditorOk().then(ok => { if (ok) (k === 'order' ? openOrderView(id) : openVendor('po', id)); });
});
