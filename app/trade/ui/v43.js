/* Apex v4.1 - v4.3: the controls of the C4 Standard v2.1
   v4.1  Period close (books locked up to a date), minimum version for the team, team backups with a second copy and
         restore drills, access review, read-only switch, exports log, privacy notice, errors from every PC
   v4.2  Sync conflict copies, data layout and year archive, approvals waiting and late POs on Follow-ups,
         e-invoice (IRN) and e-way bill checks, master data owners and near-duplicate warnings
   v4.3  Bank reconciliation (Billing & Collections › Collections) */

/* ================================================================== navigation */
(() => {
  const bil = NAV3.find(m => m.g === 'billing'), col = bil && bil.cats.find(c => c.c === 'Collections');
  if (col) { col.d = 'Receipts, receivables, the bank'; col.pages.push(['Bank Reconciliation', 'bankrec']); }
  const sys = NAV3.find(m => m.g === 'settings').cats.find(c => c.c === 'System');
  if (sys) { sys.d = 'Shared folder, users, backups, controls'; sys.pages.push(['Controls & Audit', 'settings:controls']); }
  const hb = HOME_MODULES.find(m => m.key === 'billing'); if (hb) hb.links.push(['Bank Reconciliation', 'bankrec']);
  const hs = HOME_MODULES.find(m => m.key === 'settings'); if (hs) hs.links.push(['Controls & Audit', 'settings:controls']);
  if (typeof GROUPS !== 'undefined') {
    if (GROUPS.billing) GROUPS.billing.push(['bankrec', 'Bank Reconciliation']);
    if (GROUPS.settings) GROUPS.settings.push(['settings:controls', 'Controls & Audit']);
  }
})();
document.addEventListener('DOMContentLoaded', () => {
  const _ta = tabArea;
  tabArea = function (t) { if (t.split(':')[0] === 'bankrec') return 'receipt'; return _ta(t); };
});
const X43 = { br: null, brList: [], ro: null };
const x43d = v => (v ? dfmt(String(v).slice(0, 10)) : '—');
const x43dt = v => (v ? dtfmt(v) : '—');
const x43days = n => (n === null || n === undefined ? 'never' : n === 0 ? 'today' : n === 1 ? 'yesterday' : `${n} days ago`);

/* ================================================================== read-only / update-needed banner */
document.body.insertAdjacentHTML('afterbegin', '<div id="x43Bar" class="x43bar hidden" role="status"></div>');
function x43Banner(kind, msg) {
  const b = $('#x43Bar'); if (!b) return;
  if (!kind) { b.classList.add('hidden'); b.innerHTML = ''; return; }
  b.className = 'x43bar ' + kind; b.innerHTML = `<b>${kind === 'upd' ? 'Update Apex' : 'Read-only'}</b> ${esc(msg)}`;
}
const _api_x43 = api;
api = async function (name, ...args) {
  const r = await _api_x43(name, ...args);
  if (r && !r.ok && typeof r.error === 'string') {
    if (r.error.startsWith('READ_ONLY:')) { r.error = r.error.slice(10); x43Banner('ro', r.error); }
    else if (r.error.startsWith('UPDATE_NEEDED:')) { r.error = r.error.slice(14); x43Banner('upd', r.error); }
  }
  return r;
};
async function x43Status() {
  if (!me()) return;
  const v = (S.init && S.init.v43) || {};
  if (v.release_block) return x43Banner('upd', v.release_block.replace(/^UPDATE_NEEDED:/, ''));
  const r = await callRaw('readonly_status'); if (!r || !r.ok) return;
  X43.ro = r.data.on ? r.data : null;
  if (X43.ro) x43Banner('ro', `Apex is read-only for now: ${X43.ro.reason || ''} (${X43.ro.by || 'Admin'}, ${x43dt(X43.ro.at)}). You can open, print and search.${isAdmin() ? ' As Admin you can still save; turn it off in Settings › Controls & Audit.' : ''}`);
  else if (!$('#x43Bar').classList.contains('upd')) x43Banner(null);
}
setTimeout(x43Status, 4000); setInterval(x43Status, 120000);

/* ================================================================== SETTINGS › Purchase & Billing: period close, statutory */
async function x43Rules() {
  const pane = $('#st-rules'); if (!pane) return;
  let c1 = $('#x43Period'), c2 = $('#x43Stat');
  if (!c1) { c1 = document.createElement('div'); c1.className = 'card'; c1.id = 'x43Period'; pane.prepend(c1); }
  if (!c2) { c2 = document.createElement('div'); c2.className = 'card'; c2.id = 'x43Stat'; c1.after(c2); }
  let p; try { p = await call('period_status'); } catch (e) { uiErr(e, 'v43.x43Rules'); return; }
  c1.innerHTML = `<h3>Month-End Closing</h3><p class="small muted" style="margin-top:0">${p.lock_upto ? `The books are closed up to <b>${esc(x43d(p.lock_upto))}</b>.` : 'No month is closed yet.'} After a month is closed, nothing dated in it can be added, changed or cancelled. A month is closed and reopened under Accounts.</p><button type="button" class="btn" id="x43Close">Open Month-End Closing</button>`;
  $('#x43Close').onclick = () => goTab('apex:/accounts/close');
  let s; try { s = await call('statutory_settings'); } catch (e) { uiErr(e, 'v43.onclick'); return; }
  c2.innerHTML = `<h3>E-Invoice and E-Way Bill Checks</h3>
    <p class="small muted" style="margin-top:0">Confirm with the CA when VijethaArc must issue e-invoices (aggregate turnover above ₹5 crore) and the e-way bill limit that applies.</p>
    <label class="small" style="display:flex;gap:6px;margin:6px 0"><input type="checkbox" id="x43Einv"${s.einvoice_on ? ' checked' : ''}> <span><b>E-invoicing is on</b>: a tax invoice, RA bill or credit note for a customer with a GSTIN cannot be saved as a final PDF until its IRN from the e-invoice portal is added</span></label>
    <label class="small" style="display:flex;gap:6px;margin:6px 0"><input type="checkbox" id="x43Eway"${s.eway_on ? ' checked' : ''}> <span><b>Check e-way bills</b>: a delivery challan at or above the limit cannot be issued without its e-way bill number</span></label>
    <div class="grid g6" style="margin-top:6px"><label class="f span2">E-way bill limit (₹, value of goods on the challan) <input type="text" id="x43EwayLim" value="${esc(s.eway_limit)}"></label><span class="span3"></span>
      <div class="f span1" style="justify-content:flex-end"><button class="btn primary" id="x43StatSave" data-need="settings_tally:I">Save</button></div></div>`;
  $('#x43StatSave').onclick = async () => { const r = await api('save_statutory_settings', { einvoice_on: $('#x43Einv').checked, eway_on: $('#x43Eway').checked, eway_limit: $('#x43EwayLim').value }); if (!r.ok) return toast(r.error, true); toast('Saved'); };
  if (typeof applyPerms === 'function') applyPerms();
}
{ const prev = ST_HOOKS.rules; ST_HOOKS.rules = () => { if (prev) prev(); x43Rules(); }; }

/* ================================================================== SETTINGS › Backup: team schedule, second copy, restore drill */
async function x43Backup() {
  const pane = $('#st-backup'); if (!pane || !isAdmin()) return;
  let c = $('#x43Team'); if (!c) { c = document.createElement('div'); c.className = 'card'; c.id = 'x43Team'; pane.prepend(c); }
  let t; try { t = await call('team_backup_settings'); } catch (e) { uiErr(e, 'v43.x43Backup'); return; }
  const lb = t.last_backup || {}, ld = t.last_drill || {};
  c.innerHTML = `<h3>Team Backups and Restore Drills</h3>
    <p class="small muted" style="margin-top:0">The team schedule does not depend on one PC: whichever Admin or Accounts PC has Apex open makes the backup when it is due. Each PC can also keep a second copy on another drive. Test a restore every quarter: it unpacks a backup into a scratch folder, reads every file, times it and deletes the scratch copy.</p>
    <div class="kpis"><div class="kpi"><div class="v">${lb.at ? esc(x43dt(lb.at)) : 'none'}</div><div class="l">Last team backup${lb.pc ? ' · ' + esc(lb.pc) : ''}</div></div>
      <div class="kpi${t.drill_due ? ' hot' : ''}"><div class="v">${ld.at ? esc(x43days(t.drill_days)) : 'never'}</div><div class="l">Last restore drill${ld.at ? (ld.ok ? ' · passed' : ' · FAILED') : ''}</div></div>
      ${ld.seconds !== undefined ? `<div class="kpi"><div class="v">${esc(String(ld.seconds))} s</div><div class="l">Restore time (${esc(String(ld.files || 0))} files)</div></div>` : ''}</div>
    <div class="grid g6" style="margin-top:8px">
      <label class="f span2">Team schedule <select id="x43Sch">${[['off', 'Off'], ['daily', 'Every day'], ['weekly', 'Every week']].map(([v, l]) => `<option value="${v}"${t.schedule === v ? ' selected' : ''}>${l}</option>`).join('')}</select></label>
      <label class="f span3">Second copy on this PC (another drive or a USB disk) <input type="text" id="x43Mirror" value="${esc(t.mirror)}" placeholder="e.g. D:\\Apex Backups"></label>
      <div class="f span1" style="justify-content:flex-end"><button class="btn" id="x43MirrorPick">Browse</button></div></div>
    <div class="row end" style="gap:8px;margin-top:10px"><button class="btn" id="x43TeamSave">Save</button><button class="btn primary" id="x43Drill">Test a restore now</button></div>
    ${t.drills.length ? `<details style="margin-top:10px"><summary class="small">Restore drills</summary><table class="tbl"><thead><tr><th>When</th><th>Who</th><th>Backup</th><th class="num">Files</th><th class="num">Seconds</th><th>Result</th></tr></thead><tbody>${t.drills.map(d => `<tr><td class="small">${esc(x43dt(d.at))}</td><td class="small">${esc(d.by)}</td><td class="small">${esc(d.backup)}</td><td class="num">${esc(String(d.files ?? ''))}</td><td class="num">${esc(String(d.seconds ?? ''))}</td><td class="small ${d.ok ? '' : 'errc'}">${d.ok ? 'Passed' : esc(d.problem || 'Failed')}</td></tr>`).join('')}</tbody></table></details>` : ''}`;
  $('#x43MirrorPick').onclick = async () => { const p = await call('browse_backup_folder'); if (p) $('#x43Mirror').value = p; };
  $('#x43TeamSave').onclick = async () => { const r = await api('save_team_backup', { schedule: $('#x43Sch').value, mirror: $('#x43Mirror').value.trim() }); if (!r.ok) return toast(r.error, true, 8000); toast('Saved'); x43Backup(); };
  $('#x43Drill').onclick = async () => {
    const b = $('#x43Drill'); b.disabled = true; b.textContent = 'Testing…';
    const r = await api('restore_drill', ''); b.disabled = false; b.textContent = 'Test a restore now';
    if (!r.ok) return toast(r.error, true, 8000);
    toast(r.data.ok ? `Restore drill passed: ${r.data.files} files read in ${r.data.seconds} s` : `Restore drill FAILED: ${r.data.problem || ''}`, !r.data.ok, 9000); x43Backup();
  };
}
{ const prev = ST_HOOKS.backup; ST_HOOKS.backup = () => { if (prev) prev(); x43Backup(); }; }

/* ================================================================== SETTINGS › Shared Folder: sync conflicts, layout, archive */
async function x43Folder() {
  const pane = $('#st-folder'); if (!pane || !me()) return;
  let c = $('#x43Conf'); if (!c) { c = document.createElement('div'); c.className = 'card'; c.id = 'x43Conf'; pane.appendChild(c); }
  let r; try { r = await call('conflicts_list'); } catch (e) { uiErr(e, 'v43.x43Folder'); return; }
  const g = r.groups;
  c.innerHTML = `<h3>Sync Conflict Copies <span class="grow"></span><button class="btn sm ghost" id="x43ConfRe">Check again</button></h3>
    <p class="small muted" style="margin-top:0">When two PCs save the same document while one is offline, the office network keeps both (for example <i>abc-LAPTOP.json</i>). Apex uses the newer one; here an Admin chooses which to keep. The other is set aside in _System/conflicts, not deleted.</p>
    ${g.length ? `<table class="tbl"><thead><tr><th>Where</th><th>Document</th><th>Copies</th><th></th></tr></thead><tbody>${g.map((x, i) => `<tr><td class="small">${esc(x.folder)}</td><td>${esc((x.copies[0] || {}).doc_no || x.id || 'unreadable file')}</td>
      <td class="small">${x.copies.map(cp => `<div>${esc(cp.file)}${cp.unreadable ? ' · <b class="errc">cannot be read</b>' : ` · v${esc(String(cp.version))} · ${esc(cp.updated_by || '')} ${esc(x43dt(cp.updated_at))}${cp.main ? ' · main file' : ''}`}</div>`).join('')}</td>
      <td class="nowrap">${isAdmin() && x.id ? x.copies.map(cp => `<button class="btn sm" data-x43keep="${i}" data-file="${esc(cp.file)}">Keep ${esc(cp.file.length > 22 ? cp.file.slice(0, 20) + '…' : cp.file)}</button>`).join(' ') : ''}</td></tr>`).join('')}</tbody></table>` : '<div class="small muted">No conflict copies. Every document has one file.</div>'}`;
  $('#x43ConfRe').onclick = x43Folder;
  c.onclick = async e => {
    const b = e.target.closest('[data-x43keep]'); if (!b) return; const x = g[+b.dataset.x43keep];
    if (!await confirmDlg('Keep this copy?', `Keep <b>${esc(b.dataset.file)}</b> as ${esc(x.folder)} document ${esc((x.copies[0] || {}).doc_no || x.id)}? The other copies are moved to _System/conflicts.`, 'Keep it')) return;
    const r2 = await api('resolve_conflict', x.folder, x.id, b.dataset.file); if (!r2.ok) return toast(r2.error, true); toast('Done: the other copies are in ' + r2.data.parked_in); x43Folder();
  };
  if (!isAdmin()) return;
  let a = $('#x43Arch'); if (!a) { a = document.createElement('div'); a.className = 'card'; a.id = 'x43Arch'; pane.appendChild(a); }
  let l; try { l = await call('fy_archive_list'); } catch (e) { uiErr(e, 'v43.x43Folder'); return; }
  const now = new Date(), last = now.getFullYear() - (now.getMonth() >= 3 ? 1 : 2), fys = [0, 1, 2, 3].map(k => { const s0 = last - k;      // the year that ended on the last 31 March, and those before it
    return `${s0}-${String(s0 + 1).slice(2)}`; });
  a.innerHTML = `<h3>Data Layout and Year Archive</h3>
    <p class="small muted" style="margin-top:0">Apex keeps a plain description of how its data is stored in <i>_System/DATA LAYOUT.txt</i>, so the records can be read without Apex. Once a financial year's books are closed, make a read-only copy of it in <i>9 Archive</i> (one file per document and a register of each kind) to keep for 8 years.</p>
    <div class="row" style="gap:8px;align-items:flex-end"><button class="btn" id="x43Layout">Show the data layout</button><span class="grow"></span>
      <label class="f">Financial year <select id="x43Fy">${fys.map(f => `<option>${f}</option>`).join('')}</select></label><button class="btn primary" id="x43ArchGo">Archive this year</button></div>
    ${l.archives.length ? `<table class="tbl" style="margin-top:10px"><thead><tr><th>Year</th><th>Made</th><th>By</th><th>Documents</th><th>Folder</th></tr></thead><tbody>${l.archives.map(x => `<tr><td>FY ${esc(x.fy)}</td><td class="small">${esc(x43dt(x.at))}</td><td class="small">${esc(x.by)}</td><td class="small">${Object.entries(x.counts || {}).map(([k, v]) => `${esc(k)} ${v}`).join(', ')}</td><td class="small">${esc(x.folder)}</td></tr>`).join('')}</tbody></table>` : ''}`;
  $('#x43Layout').onclick = async () => { const r2 = await api('data_layout'); if (!r2.ok) return toast(r2.error, true); dialog('Apex data layout', `<p class="small muted">Saved as ${esc(r2.data.path)} on the main PC.</p><pre class="x43pre">${esc(r2.data.text)}</pre>`, [{ label: 'Close', value: true }], { wide: true }); };
  $('#x43ArchGo').onclick = async () => { const fy = $('#x43Fy').value; const r2 = await api('fy_archive', fy); if (!r2.ok) return toast(r2.error, true, 9000); toast(`FY ${fy} archived in ${r2.data.folder}`); x43Folder(); };
}
{ const prev = ST_HOOKS.folder; ST_HOOKS.folder = () => { if (prev) prev(); x43Folder(); }; }

/* ================================================================== SETTINGS › Controls & Audit (Admin) */
async function x43Controls() {
  if (!isAdmin()) return;
  x43PaintRelease(); x43PaintReadonly(); x43PaintAccess(); x43PaintExports(); x43PaintErrors(); x43PaintOwners(); x43PaintPrivacy();
}
ST_HOOKS.controls = x43Controls;
async function x43PaintRelease() {
  const c = $('#x43Release'); let r; try { r = await call('release_status'); } catch (e) { uiErr(e, 'v43.x43PaintRelease'); return; }
  c.innerHTML = `<h3>Release: Common Version for All PCs</h3>
    <p class="small muted" style="margin-top:0">When everyone has the new version, set it as the minimum: from then on an older copy of Apex (v4.3 or later) opens read-only and asks to be updated. The first time a new version opens the main PC it makes a backup of everything.</p>
    <div class="kpis"><div class="kpi"><div class="v">v${esc(r.version)}</div><div class="l">This copy</div></div><div class="kpi"><div class="v">${r.min_version ? 'v' + esc(r.min_version) : 'none'}</div><div class="l">Minimum for the team${r.set_by ? ' · ' + esc(r.set_by) : ''}</div></div>
      <div class="kpi"><div class="v">${r.upgrade_backup ? esc(x43d(r.upgrade_at)) : '—'}</div><div class="l">Backup before this version${r.upgrade_backup ? '' : ' (being made, or no data yet)'}</div></div></div>
    <div class="row" style="gap:8px;margin-top:10px;align-items:flex-end"><label class="f">Minimum version <input type="text" id="x43Min" value="${esc(r.min_version)}" placeholder="${esc(r.version)}" style="max-width:120px"></label><button class="btn" id="x43MinSave">Save</button><span class="grow"></span><button class="btn primary" id="x43Upg">Check the data with this version</button></div>
    <div id="x43UpgOut"></div>`;
  $('#x43MinSave').onclick = async () => { const x = await api('set_min_version', $('#x43Min').value.trim()); if (!x.ok) return toast(x.error, true, 8000); toast(x.data.min_version ? `All PCs now require v${x.data.min_version} or later` : 'No minimum version'); x43PaintRelease(); };
  $('#x43Upg').onclick = async () => {
    const b = $('#x43Upg'); b.disabled = true; b.textContent = 'Checking a copy…'; const x = await api('upgrade_check'); b.disabled = false; b.textContent = 'Check the data with this version';
    if (!x.ok) return toast(x.error, true);
    $('#x43UpgOut').innerHTML = `<div class="alert ${x.data.ok ? 'ok' : 'warn'} small" style="margin-top:8px">${x.data.ok ? 'Every file opened' : 'Some files need attention'}: ${x.data.files} data files copied and read in ${x.data.seconds} s with v${esc(x.data.version)} (the live folder was not touched).</div>
      <div class="small">${x.data.collections.map(c2 => `${esc(c2.what)} ${c2.count}`).join(' · ')}</div>${x.data.issues.length ? `<ul class="small">${x.data.issues.slice(0, 30).map(i => `<li>${esc(i)}</li>`).join('')}</ul>` : ''}`;
  };
}
async function x43PaintReadonly() {
  const c = $('#x43Readonly'); let r; try { r = await call('readonly_status'); } catch (e) { uiErr(e, 'v43.x43PaintReadonly'); return; }
  c.innerHTML = `<h3>Read-Only Switch (Security Incident)</h3>
    <p class="small muted" style="margin-top:0">If a laptop is lost, a virus is suspected on the main PC or data may have been copied, turn this on first: all users except the Owner and Admin can still open, print and search, but nothing can be saved. Then follow the incident playbook.</p>
    ${r.on ? `<div class="alert warn small">On since ${esc(x43dt(r.at))} by ${esc(r.by)}: ${esc(r.reason)}</div><div class="row end" style="margin-top:8px"><button class="btn primary" id="x43RoOff">Turn off read-only</button></div>`
      : `<div class="row" style="gap:8px;align-items:flex-end"><label class="f" style="flex:1">Reason <input type="text" id="x43RoWhy" placeholder="e.g. Sales laptop lost on 12-Dec; checking the main PC"></label><button class="btn danger" id="x43RoOn">Make Apex read-only</button></div>`}`;
  const go = async (on) => { const x = await api('set_readonly', on, on ? $('#x43RoWhy').value : ''); if (!x.ok) return toast(x.error, true); toast(on ? 'Apex is now read-only for all users except the Owner and Admin' : 'Normal use of Apex is restored'); x43PaintReadonly(); x43Status(); };
  if ($('#x43RoOn')) $('#x43RoOn').onclick = () => go(true);
  if ($('#x43RoOff')) $('#x43RoOff').onclick = () => go(false);
}
async function x43PaintAccess() {
  const c = $('#x43Access'); let r; try { r = await call('access_review'); } catch (e) { uiErr(e, 'v43.x43PaintAccess'); return; }
  c.innerHTML = `<h3>Access Review <span class="grow"></span><span class="small ${r.due ? 'errc' : 'muted'}">${r.last && r.last.at ? `Last reviewed ${esc(x43days(r.days))} by ${esc(r.last.by)}` : 'Never reviewed'}${r.due ? ' · due' : ''}</span></h3>
    <p class="small muted" style="margin-top:0">Every quarter: check that each active person still works here and has only the roles they need. When someone leaves, make them inactive here <b>and</b> remove them from the shared office network folder the same day.</p>
    ${r.flags.length ? `<div class="alert warn small">${r.flags.map(esc).join('<br>')}</div>` : ''}
    <table class="tbl"><thead><tr><th>Person</th><th>Roles</th><th>Last sign-in</th><th class="num">PCs</th><th>Check</th></tr></thead><tbody>${r.rows.map(u => `<tr class="${u.active ? '' : 'muted'}"><td>${esc(u.name)}<div class="small muted">${esc(u.username)}${u.active ? '' : ' · inactive'}</div></td><td class="small">${esc(u.roles.join(', '))}</td>
      <td class="small">${u.last_sign_in ? esc(x43dt(u.last_sign_in)) : 'never'}</td><td class="num">${u.pcs}</td><td class="small ${u.notes.length ? 'errc' : ''}">${esc(u.notes.join('; ') || 'OK')}</td></tr>`).join('')}</tbody></table>
    <div class="row" style="gap:8px;margin-top:10px;align-items:flex-end"><label class="f" style="flex:1">Note <input type="text" id="x43RvNote" placeholder="e.g. removed Ravi (left in Nov) from the office network; no other changes"></label><button class="btn" data-hgo="settings:users">Users &amp; Access</button><button class="btn primary" id="x43RvDone">Mark reviewed</button></div>`;
  c.querySelector('[data-hgo]').onclick = () => goTab('apex:/users');
  $('#x43RvDone').onclick = async () => { const x = await api('mark_access_reviewed', $('#x43RvNote').value); if (!x.ok) return toast(x.error, true); toast('Access review recorded'); x43PaintAccess(); };
}
async function x43PaintExports() {
  const c = $('#x43Exports'); let r; try { r = await call('exports_log', ''); } catch (e) { uiErr(e, 'v43.x43PaintExports'); return; }
  c.innerHTML = `<h3>Exports Log (Last 90 Days)</h3>
    <p class="small muted" style="margin-top:0">Every PDF, Excel, CSV, zip and email Apex makes is logged with who, when and which PC, so a copy of company data can be traced.</p>
    <div class="small" style="margin-bottom:6px">${r.by_person.map(([n, k]) => `<span class="chip">${esc(n || '?')}: ${k}</span>`).join(' ') || 'No exports yet.'}</div>
    ${r.rows.length ? `<details><summary class="small">All ${r.rows.length} exports</summary><table class="tbl"><thead><tr><th>When</th><th>Who</th><th>What</th><th>Document / file</th><th>PC</th></tr></thead><tbody>${r.rows.slice(0, 400).map(x => `<tr><td class="small">${esc(x43dt(x.t))}</td><td class="small">${esc(x.name)}</td><td class="small">${esc(x.action.replace(/_/g, ' '))}</td><td class="small">${esc(x.ref || '')}</td><td class="small">${esc(x.pc || '')}</td></tr>`).join('')}</tbody></table></details>` : ''}`;
}
async function x43PaintErrors() {
  const c = $('#x43Errors'); let r; try { r = await call('error_log'); } catch (e) { uiErr(e, 'v43.x43PaintErrors'); return; }
  c.innerHTML = `<h3>Errors from Every PC <span class="grow"></span><span class="small ${r.due && r.new ? 'errc' : 'muted'}">${r.new} new since the last review${r.last_review.at ? ' (' + esc(x43d(r.last_review.at)) + ')' : ''}</span></h3>
    <p class="small muted" style="margin-top:0">Each PC writes the errors it meets to _System/logs on the main PC. Review them weekly and report repeated errors.</p>
    ${r.rows.length ? `<table class="tbl"><thead><tr><th>When</th><th>PC</th><th>Who</th><th>Version</th><th>Error</th></tr></thead><tbody>${r.rows.slice(0, 60).map(x => `<tr><td class="small">${esc(x43dt(x.t))}</td><td class="small">${esc(x.pc)}</td><td class="small">${esc(x.user || '')}</td><td class="small">${esc(x.version || '')}</td><td class="small">${esc(x.error)}${(x.where || []).length ? `<div class="muted">${esc(x.where.join(' '))}</div>` : ''}</td></tr>`).join('')}</tbody></table>` : '<div class="small muted">No errors in the last 60 days.</div>'}
    <div class="row end" style="margin-top:8px"><button class="btn" id="x43ErrDone">Mark reviewed</button></div>`;
  $('#x43ErrDone').onclick = async () => { const x = await api('mark_errors_reviewed', ''); if (!x.ok) return toast(x.error, true); toast('Errors reviewed'); x43PaintErrors(); };
}
async function x43PaintOwners() {
  const c = $('#x43Owners'); let r, team = []; try { r = await call('master_owners'); team = ((await call('list_users')).users || []).filter(u => u.active !== false); } catch (e) { uiErr(e, 'v43.x43PaintOwners'); return; }
  const sel = (k) => `<select id="x43Own_${k}"><option value="">— not assigned —</option>${team.map(u => `<option${u.name === r[k] ? ' selected' : ''}>${esc(u.name)}</option>`).join('')}</select>`;
  c.innerHTML = `<h3>Master Data Owners</h3><p class="small muted" style="margin-top:0">One person keeps each list clean: merges duplicates, checks GSTINs, keeps list rates current. Their name shows on the list.</p>
    <div class="grid g3"><label class="f">Customers ${sel('customer')}</label><label class="f">Vendors ${sel('vendor')}</label><label class="f">Products ${sel('product')}</label></div>
    <div class="row end" style="margin-top:8px"><button class="btn primary" id="x43OwnSave">Save</button></div>`;
  $('#x43OwnSave').onclick = async () => { const x = await api('save_master_owners', { customer: $('#x43Own_customer').value, vendor: $('#x43Own_vendor').value, product: $('#x43Own_product').value }); if (!x.ok) return toast(x.error, true); S.init.v43 = Object.assign(S.init.v43 || {}, { owners: x.data }); toast('Saved'); };
}
async function x43PaintPrivacy() {
  const c = $('#x43Privacy'); let r; try { r = await call('privacy_info'); } catch (e) { uiErr(e, 'v43.x43PaintPrivacy'); return; }
  c.innerHTML = `<h3>Personal Data (DPDP Act 2023)</h3>
    <p class="small muted" style="margin-top:0">What personal data Apex holds, why and for how long. All users can read this under Help › Privacy. When a customer's or vendor's contact person asks to be removed, erase them from the list here; issued documents keep the name they were sent with.</p>
    ${x43PrivacyTable(r.items)}
    <div class="row" style="gap:8px;margin-top:10px;align-items:flex-end"><label class="f">List <select id="x43EraseKind"><option value="customer">Customer</option><option value="vendor">Vendor</option></select></label>
      <label class="f" style="flex:1">Name in the list <input type="text" id="x43EraseName" list="x43EraseList" placeholder="start typing"></label><datalist id="x43EraseList"></datalist><button class="btn danger" id="x43EraseGo">Erase the contact person</button></div>`;
  const fill = async () => { try { const m = await call('list_master', $('#x43EraseKind').value); X43.erase = (m.rows || []).filter(x => x.id && x.source !== 'documents'); $('#x43EraseList').innerHTML = X43.erase.map(x => `<option value="${esc(x.name)}">`).join(''); } catch (e) { uiErr(e, 'v43.js:221'); } };
  $('#x43EraseKind').onchange = fill; fill();
  $('#x43EraseGo').onclick = async () => {
    const n = $('#x43EraseName').value.trim(), rec = (X43.erase || []).find(x => x.name === n); if (!rec) return toast('Select a name from the list', true);
    if (!await confirmDlg('Erase contact', `Erase the contact person, phone and email of <b>${esc(n)}</b> from the ${$('#x43EraseKind').value} list? This is logged.`, 'Erase', 'danger')) return;
    const x = await api('erase_contact', $('#x43EraseKind').value, rec.id); if (!x.ok) return toast(x.error, true); toast(x.data.erased.length ? `Erased: ${x.data.erased.join(', ')}` : 'There was no contact to erase'); $('#x43EraseName').value = '';
  };
}
const x43PrivacyTable = items => `<table class="tbl"><thead><tr><th>Personal data</th><th>Where</th><th>Why</th><th>Kept</th></tr></thead><tbody>${items.map(i => `<tr><td class="small">${esc(i.what)}</td><td class="small">${esc(i.where)}</td><td class="small">${esc(i.why)}</td><td class="small">${esc(i.keep)}</td></tr>`).join('')}</tbody></table>`;

/* ================================================================== Help › Privacy */
if (typeof HELP !== 'undefined') HELP.push({ k: 'privacy', t: 'Privacy: the personal data in Apex', area: null, body: `<p>Apex holds the personal data below, only for the reasons given, and keeps it only as long as shown (Digital Personal Data Protection Act 2023). To have a contact removed, ask an Admin: they can erase a contact person from the customer or vendor list (Settings › Controls &amp; Audit). Documents already sent keep the name they were sent with.</p><div id="x43HelpPriv" class="small muted">Loading…</div>` });
document.addEventListener('click', e => { if (e.target.closest('[data-help="privacy"], [data-hk="privacy"]')) setTimeout(x43HelpPriv, 60); });
async function x43HelpPriv() { const box = $('#x43HelpPriv'); if (!box) return; if (box.dataset.busy) return; box.dataset.busy = '1'; let r = null; try { r = await callRaw('privacy_info'); } catch (e) { r = null; } if (r && r.ok) box.outerHTML = x43PrivacyTable(r.data.items); else box.textContent = 'This list could not be read. Close Help and open it again.'; }
{ let due = 0; new MutationObserver(() => { if (!due) due = requestAnimationFrame(() => { due = 0; if (document.getElementById('x43HelpPriv')) x43HelpPriv(); }); }).observe(document.body, { childList: true, subtree: true }); }      // looked at once a frame, however much changes in it

/* ================================================================== masters: owner line, near-duplicate warning, dated list rates */
const _loadMasters_x43 = loadMasters;
loadMasters = async function (...a) {
  const r = await _loadMasters_x43.apply(this, a);
  const o = ((S.init.v43 || {}).owners || {})[DD.m];
  const h = $('#mHelp'); if (h && o && !h.querySelector('.x43own')) h.insertAdjacentHTML('beforeend', ` <span class="x43own">List owner: <b>${esc(o)}</b>.</span>`);
  return r;
};
const _call_x43 = call;
call = async function (name, ...args) {
  if (name === 'save_master' && args[1] && typeof args[1] === 'object') {
    const w = await callRaw('master_dup_check', args[0], args[1]);
    if (w && w.ok && w.data.length && !await confirmDlg('Possible duplicate', `This ${esc(args[0])} may already be in the list:<ul>${w.data.map(x => `<li>${esc(x)}</li>`).join('')}</ul>Save it anyway?`, 'Save anyway')) {
      const e = new Error('cancelled'); e.resp = { ok: false, conflict: true }; throw e;
    }
  }
  const res = await _call_x43(name, ...args);
  if (name === 'save_user' && args[0] && args[0].id && args[0].active === false) {
    dialog('Also take their PC off', `<p>${esc(args[0].name || 'This person')} can no longer sign in to Apex. Remove them from the shared office network folder today as well (the office network › the folder › Manage access), and note it in the next access review.</p>`, [{ label: 'OK', cls: 'primary', value: true }]);
  }
  return res;
};

/* ================================================================== Follow-ups: approvals waiting and late POs */
/* the figures at the top count every list on the page, not only the first two */
const fuKpi = (n, label) => { const b = $('#fuKpis'); if (b) b.insertAdjacentHTML('beforeend', `<div class="kpi"><div class="v${n ? ' errc' : ''}">${n}</div><div class="l">${esc(label)}</div></div>`); };
const _loadFollowups_x43 = loadFollowups;
loadFollowups = async function (...a) {
  const r = await _loadFollowups_x43.apply(this, a);
  const v = $('#view-followups'); if (!v) return r;
  let box = $('#x43Age'); if (!box) { box = document.createElement('div'); box.id = 'x43Age'; v.appendChild(box); }
  const x = await callRaw('ageing_list'); if (!x || !x.ok) return r;
  const ap = x.data.approvals, po = x.data.late_pos;
  fuKpi(ap.length, 'Approvals pending'); if (po.length || can('po')) fuKpi(po.length, 'Vendor POs overdue');
  box.innerHTML = `<div class="card"><h3>Approvals Pending</h3>${ap.length ? `<table class="tbl"><thead><tr><th>Document</th><th>Party</th><th class="num">Value (₹)</th><th>Asked by</th><th class="num">Waiting (days)</th><th>Why</th></tr></thead><tbody>${ap.map(a2 => `<tr><td><a href="#" data-x43open="${esc(a2.id)}" data-kind="${esc(a2.kind)}">${esc(a2.doc_no)}</a></td><td class="small">${esc(a2.party)}</td><td class="num">${money(a2.value)}</td><td class="small">${esc(a2.requested_by)}</td><td class="num ${a2.days > 2 ? 'errc' : ''}">${a2.days}</td><td class="small">${esc((a2.reasons || []).join('; '))}</td></tr>`).join('')}</tbody></table>` : '<div class="small muted">Nothing is pending approval.</div>'}</div>
    ${po.length || can('po') ? `<div class="card"><h3>Vendor POs Past Their Delivery Date</h3>${po.length ? `<table class="tbl"><thead><tr><th>PO</th><th>Vendor</th><th>Order</th><th>Due</th><th class="num">Late (days)</th><th>Status</th><th>Raised by</th></tr></thead><tbody>${po.map(p2 => `<tr><td><a href="#" data-x43open="${esc(p2.id)}" data-kind="vendor_po">${esc(p2.doc_no)}</a></td><td class="small">${esc(p2.vendor)}</td><td class="small">${esc(p2.so_no)}</td><td class="small">${esc(x43d(p2.due))}</td><td class="num errc">${p2.days_late}</td><td class="small">${esc(p2.status)}</td><td class="small">${esc(p2.owner)}</td></tr>`).join('')}</tbody></table>` : '<div class="small muted">No PO is past its delivery date.</div>'}</div>` : ''}`;
  return r;
};
VIEW_HOOKS.followups = loadFollowups;
document.addEventListener('click', async e => {
  const o = e.target.closest('[data-x43open]'); if (!o) return; e.preventDefault();
  if (typeof openAny === 'function') openAny(o.dataset.kind, o.dataset.x43open);
});

/* ================================================================== Home: what is due for Admin and Accounts */
const _loadHome_x43 = loadHome;
loadHome = async function (...a) {
  const r = await _loadHome_x43.apply(this, a);
  const box = $('#hmAttn'); if (!box || !me()) return r;
  const chip = (txt, go) => { const key = go + txt.slice(0, 6); if ([...box.querySelectorAll('[data-x43chip]')].some(b => b.dataset.x43chip === key)) return; const ok = box.querySelector('.attnok'); if (ok) ok.remove(); box.insertAdjacentHTML('beforeend', `<button class="attnchip warn" data-x43chip="${esc(key)}" data-hgo="${esc(go)}">${esc(txt)}<span class="chev">›</span></button>`); };
  if (hasF('close_period')) {
    const p = await callRaw('period_status');
    if (p && p.ok && (!p.data.lock_upto || p.data.lock_upto < p.data.suggest)) chip(`Close the books up to ${x43d(p.data.suggest)}`, 'apex:/accounts/close');
  }
  if (isAdmin()) {
    const [ac, er] = await Promise.all([callRaw('access_review'), callRaw('error_log')]);
    if (ac && ac.ok && ac.data.due) chip('Access review due', 'settings:controls');
    if (er && er.ok && er.data.due && er.data.new) chip(`${er.data.new} error${er.data.new > 1 ? 's' : ''} to review`, 'settings:controls');
  }
  return r;
};
VIEW_HOOKS.home = loadHome;

/* ================================================================== BANK RECONCILIATION */
VIEW_HOOKS.bankrec = brLoadList;
async function brLoadList() {
  try { X43.brList = await call('bank_list'); } catch (e) { uiErr(e, 'v43.brLoadList'); X43.brList = X43.brList || []; }
  $('#brList').innerHTML = X43.brList.length ? `<table class="tbl"><thead><tr><th>Statement</th><th>Period</th><th class="num">Lines</th><th class="num">Matched</th><th>Uploaded</th></tr></thead><tbody>${X43.brList.map(s => `<tr><td><a href="#" data-bropen="${esc(s.id)}">${esc(s.name)}</a></td><td class="small">${esc(x43d(s.from))} – ${esc(x43d(s.to))}</td><td class="num">${s.lines}</td><td class="num ${s.matched < s.lines ? 'errc' : ''}">${s.matched}</td><td class="small">${esc(s.uploaded_by || '')} ${esc(x43dt(s.uploaded_at))}</td></tr>`).join('')}</tbody></table>` : '<div class="small muted">No statements yet.</div>';
  if (X43.br) brPaint(); else $('#brCard').classList.add('hidden');
  if (typeof applyPerms === 'function') applyPerms();
}
$('#brUpload').onclick = () => $('#brFile').click();
$('#brFile').onchange = async () => {
  const f = $('#brFile').files[0]; $('#brFile').value = ''; if (!f) return;
  const nm = await promptDlg('Bank statement', 'Name it (bank and account, e.g. "HDFC current a/c, Nov 2026")', f.name.replace(/\.[^.]+$/, '')); if (nm === null) return;
  const r = await api('bank_import', f.name, await readFileB64(f), String(nm || '')); if (!r.ok) return toast(r.error, true, 9000);
  X43.br = r.data; toast(`${r.data.lines.length} lines read; ${r.data.auto_matched} matched automatically`); brLoadList();
};
$('#brList').addEventListener('click', async e => { const o = e.target.closest('[data-bropen]'); if (!o) return; e.preventDefault(); const r = await api('bank_get', o.dataset.bropen); if (!r.ok) return toast(r.error, true); X43.br = r.data; brPaint(); $('#brCard').scrollIntoView({ behavior: 'smooth' }); });
$('#brOnly').onchange = () => brPaint();
$('#brAuto').onclick = async () => { const r = await api('bank_automatch', X43.br.id); if (!r.ok) return toast(r.error, true); X43.br = r.data; toast(`${r.data.auto_matched} more matched`); brLoadList(); };
$('#brDel').onclick = async () => { if (!await confirmDlg('Delete statement', `Delete <b>${esc(X43.br.name)}</b> and its matches? The receipts and payments are not touched.`, 'Delete', 'danger')) return; const r = await api('bank_delete', X43.br.id); if (!r.ok) return toast(r.error, true); X43.br = null; brLoadList(); };
function brPaint() {
  const st = X43.br, s = st.summary; $('#brCard').classList.remove('hidden');
  $('#brTitle').textContent = `${st.name} · ${x43d(s.from)} to ${x43d(s.to)}`;
  $('#brKpis').innerHTML = [['Lines', s.lines], ['Matched', s.matched], ['To be reviewed', s.unmatched_lines], ['Receipts (₹)', money(s.credits)], ['Payments (₹)', money(s.debits)], ['In Apex, not in the bank', s.receipts_not_in_bank.length + s.payments_not_in_bank.length]]
    .map(([l, v]) => `<div class="kpi${l === 'To be reviewed' && v ? ' hot' : ''}"><div class="v">${esc(String(v))}</div><div class="l">${esc(l)}</div></div>`).join('');
  const only = $('#brOnly').checked, rows = st.lines.filter(l => !only || !l.match);
  $('#brLines').innerHTML = rows.length ? `<table class="tbl"><thead><tr><th>Date</th><th>Narration</th><th>Ref</th><th class="num">Out (₹)</th><th class="num">In (₹)</th><th>Matched to</th><th></th></tr></thead><tbody>${rows.map(l => `<tr><td class="small nowrap">${esc(x43d(l.date))}</td><td class="small">${esc(l.text)}</td><td class="small">${esc(l.ref)}</td><td class="num">${l.debit ? money(l.debit) : ''}</td><td class="num">${l.credit ? money(l.credit) : ''}</td>
    <td class="small">${l.match ? (l.match.kind === 'none' ? `<i>${esc(l.match.party)}</i>` : `${esc(l.match.doc_no)} · ${esc(l.match.party)}${l.match.difference ? ` · <b class="errc">differs by ₹ ${money(l.match.difference)}</b>` : ''}`) + `<div class="muted">${esc(l.match.how || '')}</div>` : '<span class="errc">not matched</span>'}</td>
    <td class="nowrap">${l.match ? `<button class="btn sm ghost" data-brun="${l.n}" data-need="receipt:I">Undo</button>` : `<button class="btn sm" data-brpick="${l.n}" data-need="receipt:I">Match…</button> <button class="btn sm ghost" data-brnone="${l.n}" data-need="receipt:I">No document</button>`}</td></tr>`).join('')}</tbody></table>` : '<div class="small muted">Every line is matched.</div>';
  const miss = [...s.receipts_not_in_bank, ...s.payments_not_in_bank];
  $('#brMissing').innerHTML = miss.length ? `<table class="tbl"><thead><tr><th>Document</th><th>Date</th><th>Party</th><th>Ref</th><th class="num">Amount (₹)</th></tr></thead><tbody>${miss.map(d => `<tr><td><a href="#" data-x43open="${esc(d.id)}" data-kind="${d.kind === 'receipt' ? 'receipt' : 'vendor_payment'}">${esc(d.doc_no || '(no number)')}</a> <span class="small muted">${d.kind === 'receipt' ? 'receipt' : 'payment to vendor'}</span></td><td class="small">${esc(x43d(d.date))}</td><td class="small">${esc(d.party)}</td><td class="small">${esc(d.ref)}</td><td class="num">${money(d.amount)}</td></tr>`).join('')}</tbody></table>` : '<div class="small muted">Every receipt and payment of this period is in the statement.</div>';
  if (typeof applyPerms === 'function') applyPerms();
}
$('#brLines').addEventListener('click', async e => {
  const st = X43.br; const un = e.target.closest('[data-brun]'), pk = e.target.closest('[data-brpick]'), no = e.target.closest('[data-brnone]');
  if (un) { const r = await api('bank_unmatch', st.id, +un.dataset.brun); if (!r.ok) return toast(r.error, true); X43.br = r.data; return brPaint(); }
  if (no) { const t = await promptDlg('No document', 'Nature of this transaction (bank charges, interest, transfer between own accounts…)', ''); if (!t) return; const r = await api('bank_match', st.id, +no.dataset.brnone, 'none', '', t); if (!r.ok) return toast(r.error, true); X43.br = r.data; return brPaint(); }
  if (pk) {
    const ln = st.lines.find(l => l.n === +pk.dataset.brpick); const kind = ln.credit ? 'receipt' : 'vendor_payment';
    const pool = ln.credit ? st.summary.receipts_not_in_bank : st.summary.payments_not_in_bank;
    const amt = Number(ln.credit || ln.debit);
    const list = pool.slice().sort((a2, b2) => Math.abs(Number(a2.amount) - amt) - Math.abs(Number(b2.amount) - amt));
    if (!list.length) return toast(`No ${ln.credit ? 'receipt' : 'payment to a vendor'} of this period is available to reconcile. Record it first, then reconcile again.`, true, 8000);
    const v = await dialog(`Match ₹ ${money(amt)} on ${x43d(ln.date)}`, `<p class="small muted">${esc(ln.text)}</p><label class="f">${ln.credit ? 'Receipt' : 'Payment to vendor'}<select id="brPickSel">${list.map(d => `<option value="${esc(d.id)}">${esc(d.doc_no || '(no number)')} · ${esc(x43d(d.date))} · ${esc(d.party)} · ₹ ${money(d.amount)}${d.ref ? ' · ' + esc(d.ref) : ''}</option>`).join('')}</select></label>`,
      [{ label: 'Cancel', value: null }, { label: 'Match', cls: 'primary', value: () => $('#brPickSel').value }], { wide: true });
    if (!v) return; const r = await api('bank_match', st.id, ln.n, kind, v, ''); if (!r.ok) return toast(r.error, true); X43.br = r.data; brPaint();
  }
});
