/* Apex v2.17: the link with Atlas (UNT's project, asset and expense app)
   C1  the project a document belongs to: read-only from its sales order, a picker only where that chain breaks
   C2  Atlas reads Apex's own files; Apex writes _System/atlas_contract.json (backend)
   C3  Site Requests: requests from Atlas that need a Apex document; a person always accepts or declines
   C4  one sign-in for both apps: "App access" on each user (Settings › Users) */

/* ================================================================== navigation */
(() => {
  const dash = NAV3.find(m => m.g === 'insights').cats.find(c => c.c === 'Dashboards');
  if (dash) dash.pages.push(['Site Requests', 'handoffs']);
  const sys = NAV3.find(m => m.g === 'settings').cats.find(c => c.c === 'System');
  if (sys) { sys.d = 'Shared folder, users and roles, backups, Atlas'; sys.pages.push(['Atlas Link', 'settings:atlas']); }
  const ins = NAV3.find(m => m.g === 'insights'), pr = ins.cats.find(c => c.c === 'Purchase Reports');
  if (pr) pr.pages.push(['Documents Without a Project', '#rep:no_project']);
  const hs = HOME_MODULES.find(m => m.key === 'settings');
  if (hs) hs.links.push(['Atlas Link', 'settings:atlas']);
})();
document.addEventListener('DOMContentLoaded', () => {
  const _ta = tabArea;
  tabArea = function (t) {
    if (t === 'handoffs') return null;                  // everyone signed in; each sees the requests for their role
    if (t === 'settings:atlas') return 'admin';
    return _ta(t);
  };
});

/* ================================================================== Atlas's project list (C1) */
const ATL = { ok: false, projects: [], index: {}, at: 0 };
async function atlasLoad(force) {
  if (!me() || (!force && Date.now() - ATL.at < 60000)) return ATL;
  return ATL;                                       // Apex has its own Projects, so there is no Atlas list to read
}
const projByCode = c => ATL.projects.find(p => p.code === c);
/* the project of a document, as the backend works it out: its own, else its sales order's when exactly one names it */
function projectOf(doc, soNo) {
  if (!doc) return { p: null, how: 'none' };
  const own = (doc.project || '').trim();
  if (own) return { p: projByCode(own) || { code: own, name: '', status: '' }, how: 'set' };
  const hits = ATL.index[soNo || doc.so_no || ''] || [];
  if (hits.length === 1) return { p: projByCode(hits[0]), how: 'order' };
  return { p: null, how: hits.length > 1 ? 'several' : 'none', codes: hits };
}
function projLine(info, editable, choices, entity) {
  const p = info.p;
  const ro = p ? `<span class="projline" title="${info.how === 'order' ? 'From its sales order' : 'Project of this document'} (from Atlas)"><span class="k">Project</span> <b>${esc(p.code)}</b>${p.name ? ' · ' + esc(p.name) : ''}${p.status === 'Closed' ? ' <span class="chip st-Cancelled">Closed</span>' : ''}</span>` : '';
  if (!editable) return ro;
  const list = (choices && choices.length ? choices.map(projByCode).filter(Boolean) : ATL.projects.filter(x => x.status === 'Open' && (!entity || !x.entity_id || x.entity_id === entity)));
  const cur = p ? p.code : '';
  return `<label class="projline pick"><span class="k">Project</span> <select data-projpick aria-label="Project (from Atlas)"><option value="">None</option>${list.map(x => `<option value="${esc(x.code)}"${x.code === cur ? ' selected' : ''}>${esc(x.code)} · ${esc(x.name)}</option>`).join('')}</select></label>`;
}
/* where the line goes: after the title of the editor, the order page and the vendor bill */
function paintProject() {
  $$('.projline').forEach(x => x.remove());
  if (!ATL.ok || !me()) return;
  let host = null, html = '';
  if (S.view === 'editor' && S.q && ['so', 'po', 'pi', 'inv', 'cn', 'quote'].includes(S.kind)) {
    const q = S.q, so = S.kind === 'so' ? q.doc_no : q.so_no, info = projectOf(q, so);
    const draft = (q.status || 'Draft') === 'Draft' || (S.kind === 'so' && q.status === 'Open');
    const canEd = !$('#view-editor').classList.contains('locked') && can(({ so: 'so', po: 'po', pi: 'proforma', inv: 'invoice', cn: 'cn', quote: 'quote' })[S.kind], 'E');
    // a picker only where the chain from the sales order breaks (C1): no order, or an order that several projects name
    // (an order that two projects name needs the pick on every document raised from it, not only on the order)
    const several = (ATL.index[so] || []).length > 1;
    const breaks = several || (!q.so_no && !['quote', 'so'].includes(S.kind));
    if (S.kind === 'quote' && !info.p) return;
    html = projLine(info, breaks && draft && canEd, several ? ATL.index[so] : null, q.entity_id);
    host = $('#edTitle');
  } else if (S.view === 'orderview' && typeof DD !== 'undefined' && DD.ov) {
    html = projLine(projectOf(DD.ov.order, DD.ov.order.doc_no), false);
    host = $('#ovTitle');
  } else if (S.view === 'raedit' && typeof BL !== 'undefined' && BL.ra) {
    html = projLine(projectOf(BL.ra, BL.ra.so_no), false);       // an RA bill is always raised from its sales order
    host = $('#raTitle');
  } else if (S.view === 'vbedit' && AP.vb) {
    const b = AP.vb, info = projectOf(b, b.so_no);
    html = projLine(info, !b.po_id && (b.status || 'Draft') === 'Draft' && can('vbill', 'E'), null, b.entity_id);
    host = $('#vbTitle');
  }
  if (host && html) host.insertAdjacentHTML('afterend', html);
}
document.addEventListener('change', e => {
  const s = e.target.closest('[data-projpick]'); if (!s) return;
  if (S.view === 'vbedit' && AP.vb) { AP.vb.project = s.value; AP.vbDirty = true; $('#vbDirty').classList.remove('hidden'); return; }
  if (S.q) { S.q.project = s.value; setDirty(true); }
});
onHook('nav:rendered', () => setTimeout(paintProject, 0));
// every minute: Atlas's list again; the line is redrawn only when it changed and nobody is choosing in the picker
setInterval(async () => {
  const before = JSON.stringify([ATL.projects, ATL.index]);
  await atlasLoad();
  if (JSON.stringify([ATL.projects, ATL.index]) !== before && !(document.activeElement && document.activeElement.matches('[data-projpick]'))) paintProject();
}, 60000);

/* ================================================================== Site Requests page (C3) */
const HO = { d: null };
const HO_FILTERS = [['New', 'Waiting'], ['Accepted', 'Taken up'], ['Done', 'Done'], ['Declined', 'Declined']];
const hoChip = st => `<span class="chip ho-${st}">${esc({ New: 'Waiting', Accepted: 'Taken up', Done: 'Done', Declined: 'Declined' }[st] || st)}</span>`;
async function loadHandoffs() {
  if (!$('#hoStatus').options.length) {
    $('#hoStatus').innerHTML = '<option value="">All requests</option>' + HO_FILTERS.map(([k, l]) => `<option value="${k}">${l}</option>`).join('');
    $('#hoStatus').value = 'New';
    $('#hoEntity').innerHTML = '<option value="">All companies</option>' + entOpts('');
  }
  try { HO.d = await call('handoffs'); } catch (e) { uiErr(e, 'v217.loadHandoffs'); return; }
  atlasLoad(true).then(paintProject);
  paintHandoffs();
}
function paintHandoffs() {
  const d = HO.d; if (!d) return;
  $('#hoWhen').textContent = d.written_at ? `Atlas last wrote ${dtfmt(d.written_at)}` : '';
  $('#hoState').innerHTML = (!d.found ? `<div class="alert info"><b>Nothing from Atlas yet.</b> Apex looks for Atlas's file in the Atlas link folder <span class="mono small">${esc(d.folder)}</span>.${isAdmin() ? ' Admin can change the folder in Settings › Atlas Link.' : ''}</div>` : '') +
    ((d.problems || []).length && isAdmin() ? `<div class="alert warn"><b>Some of Atlas's file could not be used:</b><ul>${d.problems.map(p => `<li>${esc(p)}</li>`).join('')}</ul></div>` : '');
  const q = $('#hoSearch').value.trim().toLowerCase(), f = $('#hoStatus').value, ent = $('#hoEntity').value;
  const rows = d.rows.filter(r => (!f || r.status === f) && (!ent || !r.entity_id || r.entity_id === ent) &&
    (!q || [r.id, r.title, r.project, r.project_name, r.so_no, r.requested_by_name, r.doc_no].join(' ').toLowerCase().includes(q)));
  $('#hoTable tbody').innerHTML = rows.map(r => `<tr data-id="${esc(r.id)}">
    <td><b>${esc(r.title || r.label)}</b><div class="small muted">${esc(r.label)} · ${esc(r.id)}</div>${r.note ? `<div class="small">${esc(r.note)}</div>` : ''}${r.type === 'bill' && r.milestone ? `<div class="small">Milestone: ${esc(r.milestone)}${r.milestone_pct ? ` (${esc(r.milestone_pct)}%)` : ''} · ${esc({ proforma: 'proforma', invoice: 'tax invoice', ra_bill: 'RA bill' }[r.bill_kind] || '')}</div>` : ''}</td>
    <td><b>${esc(r.project)}</b>${r.project_name ? `<div class="small muted">${esc(r.project_name)}</div>` : ''}${r.so_no ? `<div class="small">${esc(r.so_no)}</div>` : ''}</td>
    <td>${esc(r.requested_by_name || r.requested_by)}<div class="small muted">${dfmt((r.requested_at || '').slice(0, 10))}${r.status === 'New' && r.waiting_days > 3 ? ` · <span class="errc">${r.waiting_days} working days</span>` : ''}</div></td>
    <td>${esc(r.goes_to)}<div class="small muted">opens ${esc(r.opens.split(',')[0])}</div></td>
    <td class="num">${r.lines.length || '—'}</td>
    <td>${hoChip(r.status)}${r.doc_id ? `<div class="small"><a href="#" data-opendoc="${esc(r.doc_id)}" data-kind="${esc(r.doc_kind)}">${esc(r.doc_no || 'Draft ' + ({ quote: 'quotation', invoice: 'tax invoice', ra_bill: 'RA bill', proforma: 'proforma', vendor_po: 'vendor PO' }[r.doc_kind] || 'document'))}</a>${r.doc_no ? ' · ' + esc(r.doc_status) : ''}</div>` : ''}${r.by ? `<div class="small muted">${esc(r.by)} ${esc(dtfmt(r.at))}</div>` : ''}${r.status === 'Declined' && r.reason ? `<div class="small">“${esc(r.reason)}”</div>` : ''}</td>
    <td class="act">${r.status === 'New' ? '<button class="btn sm" data-hoact="decline">Decline…</button> <button class="btn sm primary" data-hoact="accept">Accept</button>' : r.status === 'Accepted' ? `${r.doc_id ? '' : '<button class="btn sm" data-hoact="decline">Decline…</button> '}<button class="btn sm" data-hoact="accept">${r.doc_id ? 'Open' : 'Open draft'}</button>` : ''}</td></tr>`).join('');
  $('#hoEmpty').classList.toggle('hidden', rows.length > 0);
  $('#hoEmpty').innerHTML = d.rows.length ? (f === 'New' ? 'No site requests pending. <a href="#" data-hoall>Show all requests</a>' : 'No requests match. Change the filters above.') :
    'No site requests for your role yet. Requests raised in Atlas appear here: variations for Sales, milestones to bill for Accounts, site material for Purchase.';
}
VIEW_HOOKS.handoffs = () => loadHandoffs();
$('#hoSearch').addEventListener('input', paintHandoffs);
$('#hoStatus').onchange = paintHandoffs; $('#hoEntity').onchange = paintHandoffs;
$('#hoRefresh').onclick = () => loadHandoffs();
$('#hoEmpty').addEventListener('click', e => { if (e.target.closest('[data-hoall]')) { e.preventDefault(); $('#hoStatus').value = ''; $('#hoStatus').dispatchEvent(new Event('change')); } });
{
  const R = { t: '#hoTable', a: 'hoact', open: 'accept', keep: ['decline', 'accept'], status: '#hoStatus', bar: '#hoSearch' };
  new MutationObserver(() => drawChips(R)).observe($('#hoStatus'), { childList: true });
  $('#hoStatus').addEventListener('change', () => drawChips(R));
}
$('#hoTable tbody').addEventListener('click', async e => {
  const b = e.target.closest('[data-hoact]'); if (!b) return;
  const id = b.closest('tr').dataset.id, r = HO.d.rows.find(x => x.id === id);
  if (b.dataset.hoact === 'decline') {
    const why = await promptDlg('Decline the Request', `Reason for declining “${esc(r.title || r.label)}”. Atlas shows your reply to ${esc(r.requested_by_name || r.requested_by)}.`);
    if (!why) return;
    try { await call('handoff_decline', id, why); } catch (err) { uiErr(err, 'v217.onclick'); return; }
    toast('Declined. Atlas will show the reason.'); return loadHandoffs();
  }
  if (!(await leaveAnyEditorOk())) return;
  let res; try { res = await call('handoff_accept', id); } catch (err) { uiErr(err, 'v217.onclick'); return loadHandoffs(); }
  if (res.open) return openAny(res.open.kind, res.open.id);
  const d = res.doc;
  if (res.kind === 'quote') loadIntoEditor(d, true, 'New quotation (variation from Atlas)', 'quote');
  else if (res.kind === 'ra_bill') loadRa(d, true);
  else if (res.kind === 'vendor_po') { await ensureVendors(); loadVendor('po', d, true, 'New vendor PO (site material from Atlas)'); }
  else loadBill(EKIND[res.kind], d, true, `New ${BILL_LABEL[res.kind].toLowerCase()} for ${d.so_no} (milestone from Atlas)`);
  toast(res.kind === 'vendor_po' ? 'Accepted. Choose the vendor and rates, then save; the request shows Done when the PO is issued.' :
    res.kind === 'quote' ? 'Accepted. Check the lines and rates, then save; the request shows Done when the quotation is sent.' :
      'Accepted. Check the draft, then save; the request shows Done when the bill is issued.', false, 7000);
  setTimeout(paintProject, 50);
});

/* Home: requests waiting for this person's role */
const _loadHome_ho = loadHome;
loadHome = async function (...a) {
  const r = await _loadHome_ho.apply(this, a);
  return r;
};
VIEW_HOOKS.home = loadHome;
/* an exception row for a waiting site request opens the Site Requests page */
const _openAny_ho = openAny;
openAny = async function (kind, id) { if (kind === 'handoff') return goTab('handoffs'); return _openAny_ho(kind, id); };

/* ================================================================== Settings › Atlas Link (admin) */
async function loadAtlasSettings() {
  let c; try { c = await call('atlas_settings'); } catch (e) { uiErr(e, 'v217.loadAtlasSettings'); return; }
  $('#at_dir').value = c.dir; $('#at_hint').textContent = `Default: ${c.default_dir}`;
  $('#atStatus').innerHTML = !c.exists ? `<div class="alert warn">The Atlas link folder does not exist yet. Save to create it, then share it with Atlas's the office network account (edit access).</div>`
    : !c.found ? `<div class="alert info">Waiting for Atlas: no <code>atlas_out.json</code> in the folder yet. Apex's side is ready (format ${c.format}).</div>`
      : `<div class="alert ${c.problems.length ? 'warn' : 'ok'}">Atlas last wrote ${esc(dtfmt(c.written_at))}: ${c.projects} project${c.projects === 1 ? '' : 's'}, ${c.requests} request${c.requests === 1 ? '' : 's'}.${c.problems.length ? `<ul>${c.problems.map(p => `<li>${esc(p)}</li>`).join('')}</ul>` : ''}</div>`;
  $('#atStatus').insertAdjacentHTML('beforeend', `<p class="small muted" style="margin:0 0 10px">Apex also writes <code>${esc(c.contract)}</code> in its own folder, so Atlas knows which file layout to read.</p>`);
}
ST_HOOKS.atlas = loadAtlasSettings;
$('#at_save').onclick = async () => { try { await call('save_atlas_settings', $('#at_dir').value.trim()); } catch (e) { uiErr(e, 'v217.onclick'); return; } toast('Saved for this PC.'); atlasLoad(true); loadAtlasSettings(); };
$('#at_default').onclick = async () => { try { await call('save_atlas_settings', ''); } catch (e) { uiErr(e, 'v217.onclick'); return; } toast('Using the default folder.'); atlasLoad(true); loadAtlasSettings(); };
$('#at_open').onclick = () => call('open_atlas_folder').catch(() => { });

/* ================================================================== Users: app access (C4) */
document.addEventListener('change', e => {
  if (e.target.id !== 'ueApps') return;
  const blk = $('.ueroleblock'); if (blk) blk.hidden = e.target.value === 'atlas';
});
new MutationObserver(() => { const s = $('#ueApps'), blk = $('.ueroleblock'); if (s && blk) blk.hidden = s.value === 'atlas'; })
  .observe($('#dlg'), { childList: true, subtree: true });

