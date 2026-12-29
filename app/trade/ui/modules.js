/* Settings, Modules: the Owner or an Admin enables or disables a module for the whole company (core/modules.py) */
NAV3.find(m => m.g === 'settings').cats.find(c => c.c === 'System').pages.unshift(['Modules', 'settings:modules']);
GROUPS.settings.push(['settings:modules', 'Modules']);
$('#st-controls').insertAdjacentHTML('beforebegin', `<div class="st-pane hidden" id="st-modules"><div class="card"><h3>Modules</h3>
  <p class="small muted" style="margin-top:0">A disabled module is hidden from every user and its steps are refused. No record is deleted, the accounts do not change, and it returns as it was when it is enabled.
  Quotations, Sales Orders, Customers, Accounts, Insights, Catalogue and Settings are always enabled.</p>
  <table class="tbl" id="moTable"><thead><tr><th style="width:80px">Enabled</th><th>Module</th><th>What it covers</th></tr></thead><tbody></tbody></table>
  <div class="row" style="margin-top:12px"><button class="btn primary" id="moSave" disabled>Save</button></div></div></div>`);
const MO = { rows: [] };
const moOff = () => $$('#moTable input').filter(i => !i.checked).map(i => i.value);
async function loadModules() {
  MO.rows = await call('list_modules');
  $('#moTable tbody').innerHTML = MO.rows.map(m => `<tr><td><input type="checkbox" id="mo_${esc(m.key)}" value="${esc(m.key)}"${m.on ? ' checked' : ''}></td>
    <td><label for="mo_${esc(m.key)}"><b>${esc(m.label)}</b></label><div class="small muted">${esc(m.group)}</div></td><td class="small">${esc(m.hint)}</td></tr>`).join('');
  $('#moSave').disabled = true;
}
ST_HOOKS.modules = () => { loadModules().catch(e => uiErr(e, 'modules.load')); };
$('#moTable').addEventListener('change', () => { $('#moSave').disabled = MO.rows.every(m => m.on === $('#mo_' + m.key).checked); });
$('#moSave').onclick = async () => {
  const off = moOff(), names = MO.rows.filter(m => m.on && off.includes(m.key)).map(m => esc(m.label));
  if (names.length && !await confirmDlg('Disable modules?', `<b>${names.join(', ')}</b> will be hidden from every user, on every PC. Work in progress there cannot be continued until it is enabled again. No record is deleted.`, 'Disable', 'danger')) return;
  await call('set_modules', off);
  location.replace('/app/#go=page:settings:modules'); location.reload();              // the menu, the home page and the rights are read again
};
