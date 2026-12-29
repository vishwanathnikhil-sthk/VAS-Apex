/* v2.13: the ERP and process principles on screen
   E4  Linked documents: every document shows its chain (quotation → order → vendor POs / bills → payments)
   E6  Exceptions: Home's "Requires attention" and a flag on the register rows concerned
   P4  Before Purchase / Billing: what the sales order still needs
   E1  A draft whose customer / vendor record changed takes the new details (and says so)
   P6  Measures on the dashboard, with the process owners
   P2  One meaning per status: hover any status, or "Status meanings" in your name menu */

const KIND_OF = { quote: 'quote', so: 'order', vq: 'vendor_quote', po: 'vendor_po', pi: 'proforma', inv: 'invoice', cn: 'credit_note' };

/* ================================================================== E4 linked documents */
const LIN = { key: '', t: 0 };
function lineageTarget() {
  if (S.view === 'editor' && S.q && S.q.id) return { box: '#edMeta', kind: KIND_OF[S.kind] || S.kind, id: S.q.id };
  if (S.view === 'raedit' && BL.ra && BL.ra.id) return { box: '#raMeta', kind: 'ra_bill', id: BL.ra.id };
  if (S.view === 'rcedit' && BL.rc && BL.rc.id) return { box: '#rcMeta', kind: 'receipt', id: BL.rc.id };
  if (S.view === 'orderview' && DD.ov && DD.ov.order) return { box: '#ovDocs', kind: 'order', id: DD.ov.order.id, after: true };
  return null;
}
async function renderLineage(force) {
  const t = lineageTarget();
  if (!t) { LIN.key = ''; return; }
  const key = t.kind + ':' + t.id;
  if (!force && LIN.key === key && document.getElementById('linBox')) return;
  LIN.key = key;
  let r; try { r = await callRaw('doc_lineage', t.kind, t.id); } catch (e) { uiErr(e, 'v213.renderLineage'); return; }
  if (LIN.key !== key || !r || !r.ok) return;
  const nodes = r.data.nodes || [];
  $$('#linBox').forEach(x => x.remove());
  if (nodes.length < 2) return;                    // nothing linked: say nothing
  const row = n => `<li style="--d:${n.depth}" class="${n.current ? 'cur' : ''}"><span class="lk">${esc(n.label)}</span>
      ${n.current ? `<b>${esc(n.doc_no)}</b>` : `<a href="#" data-opendoc="${esc(n.id)}" data-kind="${esc(n.kind)}">${esc(n.doc_no)}</a>`}
      <span class="muted">${esc(dfmt(n.date))}</span><span class="chip">${esc(n.status)}</span><span class="num">₹ ${money(n.amount)}</span></li>`;
  const html = `<details id="linBox" class="lineage" open><summary>Linked documents (${nodes.length})</summary><ul>${nodes.map(row).join('')}</ul></details>`;
  const box = $(t.box); if (!box) return;
  if (t.after) box.closest('.card').insertAdjacentHTML('afterend', `<div class="card" id="linCard">${html}</div>`), $$('#linCard').slice(0, -1).forEach(x => x.remove());
  else box.insertAdjacentHTML('afterbegin', html);
}
onHook('nav:rendered', () => { clearTimeout(LIN.t); LIN.t = setTimeout(() => renderLineage(false), 120); });
document.addEventListener('click', e => {         // links to vendor documents (purchase.js owns those kinds) and quotations
  const a = e.target.closest('#linBox [data-opendoc]'); if (!a) return;
  const k = a.dataset.kind; e.preventDefault(); e.stopImmediatePropagation();
  leaveAnyEditorOk().then(ok => { if (!ok) return; if (k === 'vendor_quote') openVendor('vq', a.dataset.opendoc); else if (k === 'vendor_po') openVendor('po', a.dataset.opendoc); else openAny(k, a.dataset.opendoc); });
}, true);

/* ================================================================== E6 exceptions */
const EXC = { at: 0, data: null };
async function loadExceptions(force) {
  if (!force && EXC.data && Date.now() - EXC.at < 60000) return EXC.data;
  try { const r = await callRaw('exceptions_now'); if (r && r.ok) { EXC.data = r.data; EXC.at = Date.now(); } } catch (e) { uiErr(e, 'v213.js:51'); }
  return EXC.data;
}
async function paintHomeExceptions() {
  const box = $('#hmAttn'); if (!box || S.view !== 'home') return;
  const x = await loadExceptions(true); if (!x) return;
  $$('#hmAttn .attnchip.exc').forEach(c => c.remove());
  const chips = Object.entries(x.counts).filter(([t, n]) => n > 0 && !['overdue', 'tally', 'handoff'].includes(t))   // already on My desk (hand-offs: v2.17's own chip)
    .map(([t, n]) => `<button class="attnchip warn exc" data-hgo="#rep:exceptions" title="Open exceptions report">${n} ${esc(x.labels[t].toLowerCase())}<span class="chev">›</span></button>`).join('');
  if (!chips) return;
  const ok = box.querySelector('.attnok'); if (ok) ok.remove();
  box.insertAdjacentHTML('beforeend', chips);
}
const _loadHome_exc = loadHome;
loadHome = async function (...a) { const r = await _loadHome_exc.apply(this, a); paintHomeExceptions(); return r; };
VIEW_HOOKS.home = loadHome;
function flagRows() {                               // a small flag on register rows that have an exception
  const x = EXC.data; if (!x) return;
  const by = {}; x.rows.forEach(e => { (by[e.id] = by[e.id] || []).push(e); });
  for (const sel of ['#oTable', '#bTable']) {
    $$(sel + ' tbody tr[data-id]').forEach(tr => {
      const es = by[tr.dataset.id], cell = tr.querySelector('td:nth-child(2)') || tr.firstElementChild;
      const old = tr.querySelector('.excflag');
      if (!es) { if (old) old.remove(); return; }
      if (old) return;
      cell.insertAdjacentHTML('beforeend', ` <span class="excflag" role="img" aria-label="Exception" title="${esc(es.map(e => x.labels[e.type] + ': ' + e.detail).join('\n'))}">⚑</span>`);
    });
  }
}
for (const sel of ['#oTable tbody', '#bTable tbody']) {
  const tb = $(sel); if (tb) new MutationObserver(() => { loadExceptions(false).then(flagRows); }).observe(tb, { childList: true });
}

/* ================================================================== P4 what the order still needs */
function handoffOf(o) {                            // same rules as core/insight.py handoff()
  const c = o.customer || {}, t = v => String(v || '').trim();
  const po = t(o.cust_po_no) ? [] : ["the customer's PO number"];
  return {
    purchase: [...po, ...(t(o.site_address) || t(c.address) ? [] : ['the site or customer address (where vendors deliver)'])],
    billing: [...po, ...(t(c.address) ? [] : ["the customer's billing address"]), ...(t(c.state_code) ? [] : ['the place of supply (customer state)'])],
  };
}
function paintHandoff() {
  $$('.handoff').forEach(x => x.remove());
  let o = null, where = null;
  if (S.view === 'orderview' && DD.ov && DD.ov.order) { o = DD.ov.order; where = $('#view-orderview'); }
  else if (S.view === 'editor' && S.kind === 'so' && S.q) { o = S.q; where = $('#view-editor'); }
  if (!o || !where || ['Cancelled', 'Closed'].includes(o.status)) return;
  const h = handoffOf(o);
  const p = h.purchase || [], b = h.billing || [];
  if (!p.length && !b.length) return;
  const all = [...new Set([...p, ...b])];
  where.insertAdjacentHTML('afterbegin', `<div class="alert warn handoff" role="status"><b>Before Purchase and Billing can work from this order, it needs:</b> ${all.map(esc).join('; ')}.
    <span class="small muted">${p.length ? 'Vendor POs' : ''}${p.length && b.length ? ' and ' : ''}${b.length ? 'tax invoices / RA bills' : ''} cannot be raised until then.</span></div>`);
}
onHook('nav:rendered', () => setTimeout(paintHandoff, 0));

/* ================================================================== E1 drafts follow the customer / vendor record */
const _call_master = call;
call = async function (name, ...args) {
  const r = await _call_master(name, ...args);
  if (['get_quote', 'get_bill', 'get_vendor_doc'].includes(name) && r && r._master_refreshed && r._master_refreshed.length) {
    const who = name === 'get_vendor_doc' ? 'vendor' : 'customer';
    const f = r._master_refreshed.map(x => ({ state_code: 'state', gstin: 'GSTIN' }[x] || x)).join(', ');
    setTimeout(() => { if (S.view !== 'editor' || !S.q || S.q.id !== r.id) return; toast(`Updated from the ${who} list: ${f}. Save to keep it.`, false, 6000); setDirty(true); }, 600);      // only while this document is still the one on screen
  }
  return r;
};

/* ================================================================== P6 measures on the dashboard */
async function paintMeasures() {
  if (S.view !== 'dashboard') return;
  let m, x;
  try { [m, x] = await Promise.all([callRaw('measures'), callRaw('exceptions_now')]); } catch (e) { uiErr(e, 'v213.paintMeasures'); return; }
  if (!m || !m.ok) return;
  const own = x && x.ok ? x.data.owners : null;
  const val = r => r.median === null || r.median === undefined ? '—' : r.unit === '%' ? r.median + '%' : r.median + ' days';
  $$('#dbMeasures').forEach(e => e.remove());
  $('#dbKpis').insertAdjacentHTML('afterend', `<section class="card" id="dbMeasures"><h3>Process Performance (FY ${esc(m.data.fy)})</h3>
    ${own ? `<p class="small muted" style="margin-top:0">Order-to-Cash owner: <b>${esc(own.o2c || '—')}</b> · Procure-to-Pay owner: <b>${esc(own.p2p || '—')}</b> (Settings › Rules &amp; Limits)</p>` : ''}
    <div class="kpis">${m.data.rows.map(r => `<div class="kpi" title="${esc(r.hint)}"><div class="l">${esc(r.label)}</div><div class="v">${val(r)}</div><div class="small muted">${r.count ? (r.unit === 'days' && r.key !== 'dso' ? 'median of ' + r.count : 'from ' + r.count) : 'no data yet'}</div></div>`).join('')}</div>
    ${x && x.ok && x.data.rows.length ? `<p class="small" style="margin-bottom:0"><a href="#" data-hgo="#rep:exceptions">${x.data.rows.length} open exception${x.data.rows.length > 1 ? 's' : ''}</a> · <a href="#" data-hgo="#rep:exceptions_month">monthly exceptions review</a></p>` : `<p class="small muted" style="margin-bottom:0">No open exceptions. <a href="#" data-hgo="#rep:exceptions_month">Monthly exceptions review</a></p>`}</section>`);
}
const _loadDash_m = loadDashboard;
loadDashboard = async function (...a) { const r = await _loadDash_m.apply(this, a); paintMeasures(); return r; };
VIEW_HOOKS.dashboard = loadDashboard;
document.addEventListener('click', e => {           // links to reports from the dashboard card
  const a = e.target.closest('#dbMeasures [data-hgo]'); if (!a) return;
  e.preventDefault(); const g = a.dataset.hgo;
  goPage(g);
});

/* ================================================================== P2 one meaning per status */
const GLO = { map: null };
async function glossary() {
  if (GLO.map) return GLO.map;
  try { const r = await callRaw('status_glossary'); if (r && r.ok) { GLO.list = r.data; GLO.map = Object.fromEntries(r.data.map(x => [x.status.toLowerCase(), x.means])); } } catch (e) { uiErr(e, 'v213.js:148'); }
  return GLO.map || {};
}
function explainChips(root) {
  if (!GLO.map) return;
  (root || document).querySelectorAll('.chip,.chipbtn,.stpill,.blchip').forEach(c => {
    if (c.title || c.dataset.glo) return;
    const t = c.textContent.replace(/[▾⌄]/g, '').trim().toLowerCase();
    const m = GLO.map[t]; if (m) { c.title = m; c.dataset.glo = '1'; }
  });
}
onHook('nav:rendered', () => { if (me() && !GLO.list && !GLO.asked) { GLO.asked = true; glossary().then(() => explainChips()); } });      // once Apex has started: the program does not answer before
new MutationObserver(ms => { if (GLO.map) ms.forEach(m => m.addedNodes.forEach(n => { if (n.nodeType === 1) explainChips(n); })); })
  .observe(document.body, { childList: true, subtree: true });
async function showGlossary() {
  const g = await glossary();
  dialog('Status Meanings', `<p class="small muted" style="margin-top:0">One meaning for each status, on every document. Point at a status anywhere to see this.</p>
    <dl class="glo">${(GLO.list || []).map(x => `<div><dt><span class="chip">${esc(x.status)}</span></dt><dd>${esc(x.means)}</dd></div>`).join('')}</dl>`,
    [{ label: 'Close', cls: 'primary', value: true }]);
}
document.addEventListener('click', e => {
  if (e.target.closest('#nameChip')) {
    setTimeout(() => {
      const m = $('#nameMenu') || document.querySelector('.namemenu');
      if (m && !m.querySelector('[data-nm="glo"]')) { const k = m.querySelector('[data-nm="keys"]'); if (k) k.insertAdjacentHTML('afterend', '<button data-nm="glo">ⓘ Status meanings</button>'); }
    }, 0);
  }
  if (e.target.closest('[data-nm="glo"]')) setTimeout(showGlossary, 0);
}, true);
