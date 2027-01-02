/* Apex – leads: the list and the board, the lead with its contacts, qualification and activities, and the pipeline figures */
'use strict';
const LD = { d: null, tab: 'details', chip: '', view: 'list', data: null };
try { LD.view = localStorage.getItem('apex-leads-view') === 'board' ? 'board' : 'list'; } catch (e) { LD.view = 'list'; }
const ldClosed = r => LD.data.closed.includes(r.stage), ldLines = () => (S.init || {}).lines || {};
const LD_CHIPS = [['', 'All'], ['mine', 'My Leads'], ['high', 'High Priority'], ['late', 'Next Action Overdue'], ['none', 'No Next Action'], ['idle', 'No Recent Activity']];
const ldFits = { '': () => true, mine: r => r.owner === me().name, high: r => r.priority === 'High', late: r => r.overdue, none: r => !ldClosed(r) && !r.next_date, idle: r => r.idle >= LD.data.idle_days };
const LD_SORT = { next: r => r.next_date || '9999', value: r => -num(r.est_value), priority: r => ({ High: 0, Medium: 1, Low: 2 })[r.priority] ?? 3, idle: r => -r.idle };
const ldPri = r => r.priority ? `<span class="chip ldpri-${esc(r.priority)}">${esc(r.priority)}</span>` : '';
const ldOpts = (list, cur, blank) => (blank ? `<option value="">${esc(blank)}</option>` : '') + list.map(x => { const [v, t] = Array.isArray(x) ? x : [x, x]; return `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(t)}</option>`; }).join('');
const ldKeep = (sel, html) => { const e = $(sel), v = e.value; e.innerHTML = html; e.value = v; if (e.selectedIndex < 0) e.selectedIndex = 0; };

async function loadLeads() {
  try { LD.data = await call('list_leads'); } catch (e) { uiErr(e, 'leads.load'); return; }
  const p = LD.data.pipeline;
  $('#ldKpis').innerHTML = kpi44([['Open leads', p.open], ['Pipeline value (₹)', money(p.open_value)], ['Weighted value (₹)', money(p.weighted)],
    ['Next action overdue', p.follow_up, p.follow_up > 0], [`No activity for ${LD.data.idle_days} days`, p.idle, p.idle > 0], ['Lead win rate', p.win_rate === null ? '—' : p.win_rate + '%']]);
  ldKeep('#ldStage', '<option value="">Open leads</option><option value="*">All leads</option>' + ldOpts(LD.data.stages.map(s => s[0])));
  ldKeep('#ldLine', ldOpts(Object.entries(ldLines()), '', 'All service lines'));
  ldKeep('#ldOwner', ldOpts([...new Set(LD.data.rows.map(r => r.owner).filter(Boolean))].sort(), '', 'All users'));
  const mx = Math.max(1, ...p.by_month.map(m => qn(m.weighted)));
  $('#ldMonths').innerHTML = `<table class="tbl"><thead><tr><th>Month</th><th class="num">Leads</th><th class="num">Value (₹)</th><th class="num">Weighted (₹)</th><th style="width:40%"></th></tr></thead><tbody>${p.by_month.map(m => `<tr><td>${esc(ldMonth(m.month))}</td><td class="num">${m.count}</td><td class="num">${money(m.value)}</td><td class="num">${money(m.weighted)}</td><td><div class="v44bar" style="width:${Math.round(qn(m.weighted) / mx * 100)}%"></div></td></tr>`).join('')}</tbody></table>` +
    (p.past_month ? `<p class="small warnc">${p.past_month} open lead${p.past_month > 1 ? 's are' : ' is'} past the expected order month. Revise the month, or close the lead.</p>` : '');
  $('#ldAnalysis').innerHTML = `<h3>Analysis by Source${p.first_response === null ? '' : `<span class="grow"></span><span class="small muted">Average time to first contact: ${p.first_response} day${p.first_response === 1 ? '' : 's'}</span>`}</h3>` +
    (p.by_source.length ? `<table class="tbl"><thead><tr><th>Source</th><th class="num">Leads</th><th class="num">Open</th><th class="num">Won</th><th class="num">Lost</th><th class="num">Win rate</th><th class="num">Value won (₹)</th></tr></thead><tbody>${p.by_source.map(s => `<tr><td>${esc(s.source)}</td><td class="num">${s.count}</td><td class="num">${s.open}</td><td class="num">${s.won}</td><td class="num">${s.lost}</td><td class="num">${s.win_rate === null ? '—' : s.win_rate + '%'}</td><td class="num">${money(s.won_value)}</td></tr>`).join('')}</tbody></table>` : '<p class="small muted">No leads recorded.</p>') +
    (p.reasons.length ? `<h3 style="margin-top:16px">Reasons for Lost and Disqualified Leads</h3><table class="tbl"><thead><tr><th>Reason</th><th>Outcome</th><th class="num">Leads</th></tr></thead><tbody>${p.reasons.map(r => `<tr><td>${esc(r.reason)}</td><td>${v4chip(r.stage)}</td><td class="num">${r.count}</td></tr>`).join('')}</tbody></table>` : '');
  renderLeads();
}
const ldMonth = m => m ? new Date(m + '-01').toLocaleDateString('en-IN', { month: 'short', year: 'numeric', timeZone: 'UTC' }) : '—';
VIEW_HOOKS.leads = loadLeads;

/* the leads the filters leave, without the stage or without the quick filter where that is counted */
function ldRows(chip = LD.chip, stage = $('#ldStage').value) {
  const q = $('#ldSearch').value.trim().toLowerCase(), ow = $('#ldOwner').value, ln = $('#ldLine').value;
  return LD.data.rows.filter(r => (stage === '*' || (stage ? r.stage === stage : !ldClosed(r))) && (!ow || r.owner === ow) && (!ln || r.sline === ln) && ldFits[chip](r)
    && (!q || [r.doc_no, r.company, r.contact, r.phone, r.email, r.city, r.requirement, r.owner, r.category, r.sector].join(' ').toLowerCase().includes(q)));
}
function renderLeads() {
  if (!LD.data) return;
  const board = LD.view === 'board';
  $$('[data-ldview]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.ldview === LD.view)));
  $('#ldListBox').classList.toggle('hidden', board); $('#ldBoard').classList.toggle('hidden', !board); $('#ldStage').classList.toggle('hidden', board); $('#ldSort').classList.toggle('hidden', board);
  $('#ldChips').innerHTML = LD_CHIPS.map(([k, t]) => `<button type="button" class="fchip${k === LD.chip ? ' on' : ''}" aria-pressed="${k === LD.chip}" data-ldchip="${k}">${esc(t)} <span class="muted">${ldRows(k, board ? '' : undefined).length}</span></button>`).join('');
  const by = $('#ldSort').value, rows = ldRows(LD.chip, board ? '*' : undefined);
  if (by === 'new') rows.sort((a, b) => b.doc_no.localeCompare(a.doc_no)); else rows.sort((a, b) => { const x = LD_SORT[by](a), y = LD_SORT[by](b); return x < y ? -1 : x > y ? 1 : 0; });
  if (board) ldPaintBoard(rows);
  else {
    $('#ldTable tbody').innerHTML = rows.map(r => `<tr class="rowlink" data-ld="${esc(r.id)}" tabindex="0"><td class="qno">${esc(r.doc_no)}<div>${ldPri(r)}</div></td><td>${esc(r.company)}<div class="small muted">${esc([r.contact, r.city].filter(Boolean).join(', '))}</div></td>
      <td class="small">${esc(r.requirement)}<div class="muted">${esc([ldLines()[r.sline], r.source].filter(Boolean).join(' · '))}</div></td>
      <td>${v4chip(r.stage)}<div class="small muted">${ldClosed(r) ? esc(r.close_reason) : `${r.probability}% · ${r.checks} of ${LD.data.checks.length} confirmed`}</div>${r.hint ? `<div class="small warnc">${esc(r.hint)}</div>` : ''}</td>
      <td class="num">${money(r.est_value)}<div class="small muted">${esc(r.expected_close ? ldMonth(r.expected_close) : '')}</div></td>
      <td class="small ${r.overdue ? 'errc' : ''}">${esc(r.next_action || '')}${r.next_date ? `<div>${d44(r.next_date)}</div>` : ''}</td>
      <td class="small${r.idle >= LD.data.idle_days ? ' warnc' : ''}">${r.last_activity ? d44(r.last_activity) : 'None'}${r.idle >= LD.data.idle_days ? `<div>${r.idle} days ago</div>` : ''}</td><td class="small">${esc(r.owner)}</td>
      <td class="small">${r.quotes.map(x => `<a href="#" data-openq="${esc(x.id)}">${esc(x.no)}</a> ${esc(x.status)}`).join('<br>')}</td></tr>`).join('');
  }
  $('#ldEmpty').classList.toggle('hidden', board || !!rows.length);
  if (typeof applyPerms === 'function') applyPerms();
}

/* ------------------------------------------------------------------ the board */
function ldPaintBoard(rows) {
  const ed = can('quote', 'E'), all = LD.data.stages.map(s => s[0]);
  const card = r => `<article class="ldcard" data-ld="${esc(r.id)}"${ed ? ' draggable="true"' : ''}><button type="button" class="ldopen keepcase">${esc(r.company)}</button><div class="small">${esc(r.requirement)}</div>
    <div class="ldmeta"><b>₹ ${money(r.est_value)}</b>${ldPri(r)}</div>
    <div class="small ${r.overdue ? 'errc' : 'muted'}">${r.next_date ? `${esc(r.next_action || 'Next action')}, ${d44(r.next_date)}` : 'No next action'}</div>
    <div class="small muted">${esc(r.owner)} · ${r.stage_days} day${r.stage_days === 1 ? '' : 's'} in this stage</div>
    ${ed ? `<select class="ldmove" data-ldmove="${esc(r.id)}" aria-label="Move ${esc(r.company)} to another stage"><option value="">Move to…</option>${ldOpts(all.filter(s => s !== r.stage))}</select>` : ''}</article>`;
  $('#ldBoard').innerHTML = `<div class="ldcols">${all.filter(s => !LD.data.closed.includes(s)).map(s => { const rs = rows.filter(r => r.stage === s); return `<section class="ldcol" data-ldstage="${esc(s)}" aria-label="${esc(s)}"><h4>${esc(s)} <span class="muted">${rs.length}</span></h4><p class="small muted">₹ ${money(String(rs.reduce((a, r) => a + num(r.est_value), 0)))}</p>${rs.map(card).join('')}</section>`; }).join('')}</div>
    <div class="ldends">${LD.data.closed.map(s => `<button type="button" class="ldend" data-ldstage="${esc(s)}" data-ldshow="${esc(s)}">${esc(s)} <b>${rows.filter(r => r.stage === s).length}</b></button>`).join('')}</div>`;
}
async function ldMove(id, stage) {
  const r = await api('get_lead', id); if (!r.ok) return toast(r.error, true);
  const d = r.data; if (!stage || d.stage === stage) return;
  let more = {};
  if (LD.data.closed.includes(stage)) {
    more = await dialog(`${stage}: ${d.company}`, `<div class="grid g6"><label class="f span3">Reason<select id="lm_reason">${ldOpts(LD.data.reasons[stage], '', 'Select')}</select></label><label class="f span6 ldwide">Remarks<textarea id="lm_note" rows="2"></textarea></label></div>`,
      [{ label: 'Cancel', value: null }, { label: 'Save', cls: 'primary', value: () => ({ close_reason: val44('lm_reason'), lost_reason: val44('lm_note') }) }]);
    if (!more) return renderLeads();
  }
  const s = await api('save_lead', { ...d, ...more, stage, probability: '' }, d.version);
  toast(s.ok ? `${d.company} moved to ${stage}` : s.error, !s.ok); return loadLeads();
}

/* ------------------------------------------------------------------ one lead */
function ldBody() {
  const d = LD.d, L = LD.data, open = !L.closed.includes(d.stage), lines = Object.entries(ldLines()), acts = [...(d.activities || [])].sort((a, b) => (b.on + b.at).localeCompare(a.on + a.at));
  const sel = (label, id, list, cur, blank, cls = 'span2') => `<label class="f ${cls}">${esc(label)}<select id="${id}">${ldOpts(list, cur, blank)}</select></label>`;
  const tabs = [['details', 'Details'], ['people', 'Contacts and Qualification'], ...(d.id ? [['acts', `Activities (${acts.length})`], ['history', 'History']] : [])];
  const contact = (c, i) => `<div class="grid g6 ldperson">${f44('Name', `lp_n${i}`, c.name, '', 'span2')}${f44('Designation', `lp_d${i}`, c.designation, '', 'span2')}${sel('Role in the decision', `lp_r${i}`, L.roles, c.role, 'Not known')}${f44('Phone', `lp_p${i}`, c.phone, '', 'span2')}${f44('Email', `lp_e${i}`, c.email, '', 'span2')}<div class="f span2"><button type="button" class="btn sm" data-lpdel="${i}">Remove Contact</button></div></div>`;
  return `<div class="ldtabs" role="tablist">${tabs.map(([k, t]) => `<button type="button" role="tab" aria-selected="${k === LD.tab}" data-ldtab="${k}">${esc(t)}</button>`).join('')}</div>
  <div data-ldpane="details"><div class="grid g6">
    ${f44('Company or person', 'l_company', d.company, 'autocomplete="off" list="ldCust"', 'span3')}<datalist id="ldCust">${(S.customers || []).map(c => `<option value="${esc(c.name)}">`).join('')}</datalist>${sel('Service line', 'l_sline', lines, d.sline, 'Select', 'span3')}
    <div class="span6 ldwide small warnc" id="ldTwin"></div>
    ${f44('Contact person', 'l_contact', d.contact)}${f44('Phone', 'l_phone', d.phone)}${f44('Email', 'l_email', d.email)}
    <label class="f span6 ldwide">Requirement<textarea id="l_req" rows="2">${esc(d.requirement || '')}</textarea></label>
    ${sel('Stage', 'l_stage', L.stages.map(s => s[0]), d.stage)}${f44('Chance (%)', 'l_prob', d.probability ?? '', 'inputmode="numeric" placeholder="From the stage"')}${sel('Priority', 'l_pri', L.priorities, d.priority, 'Not set')}
    ${f44('Estimated value (₹)', 'l_val', num(d.est_value) ? d.est_value : '', 'inputmode="decimal"')}${f44('Expected order month', 'l_close', d.expected_close, '', 'span2', 'month')}${sel('Owner', 'l_owner', [...new Set([d.owner, ...L.people].filter(Boolean))], d.owner)}
    ${f44('Next action', 'l_next', d.next_action, '', 'span4')}${f44('Next action date', 'l_nextd', d.next_date, '', 'span2', 'date')}
    ${open ? '' : `${sel(d.stage === 'Won' ? 'Reason won' : 'Reason', 'l_why', L.reasons[d.stage], d.close_reason, 'Select', 'span3')}${f44('Closing remarks', 'l_lost', d.lost_reason, '', 'span3')}`}
    ${sel('Source', 'l_source', L.sources, d.source)}${f44('Source details', 'l_srcd', d.source_detail, 'placeholder="Who referred it, or which exhibition"', 'span4')}
    ${sel('Customer type', 'l_kind', L.kinds, d.customer_kind, 'Not set')}${sel('Sector', 'l_sector', L.sectors, d.sector, 'Not set')}${f44('Category (ELV, BMS, AV…)', 'l_cat', d.category)}
    ${f44('City', 'l_city', d.city)}${f44('Site address', 'l_site', d.site_address, '', 'span4')}
    ${f44('GSTIN', 'l_gstin', d.gstin, 'maxlength="15"')}${f44('Consultant or architect', 'l_cons', d.consultant)}${f44('Competitors', 'l_comp', d.competitor)}
    <label class="f span6 ldwide">Notes<textarea id="l_notes" rows="2">${esc(d.notes || '')}</textarea></label></div></div>
  <div data-ldpane="people"><h4>Qualification</h4><div class="ldchecks">${L.checks.map(([k, t]) => `<label><input type="checkbox" data-ldcheck="${k}"${(d.checks || []).includes(k) ? ' checked' : ''}> ${esc(t)}</label>`).join('')}</div>
    <h4>Main Contact</h4><div class="grid g6"><div class="f span2"><span>Name:</span> <b>${esc(d.contact || 'Not entered')}</b></div>${f44('Designation', 'l_desig', d.designation)}${sel('Role in the decision', 'l_role', L.roles, d.role, 'Not known')}</div>
    <h4>Additional Contacts</h4>${(d.contacts || []).map(contact).join('') || '<p class="small muted">None recorded.</p>'}${(d.contacts || []).length < 10 ? '<button type="button" class="btn sm" id="lpAdd">Add Contact</button>' : ''}</div>
  ${d.id ? `<div data-ldpane="acts">${can('quote', 'E') ? `<div class="grid g6">${sel('Activity', 'la_kind', L.activities, 'Call')}${f44('Date', 'la_on', todayISO(), '', 'span2', 'date')}${sel('With', 'la_with', [...new Set([d.contact, ...(d.contacts || []).map(c => c.name)].filter(Boolean))], d.contact, 'Not specified')}
    <label class="f span6 ldwide">Outcome or remarks<textarea id="la_note" rows="2"></textarea></label>${f44('Next action', 'la_next', '', '', 'span4')}${f44('Next action date', 'la_nextd', '', '', 'span2', 'date')}<div class="span6 ldwide"><button type="button" class="btn primary" id="laAdd">Record Activity</button></div></div>` : ''}
    <ul class="ldlog">${acts.map(a => `<li><b>${esc(a.kind)}</b> ${d44(a.on)}${a.with ? ` with ${esc(a.with)}` : ''}<div>${esc(a.note)}</div><div class="small muted">Recorded by ${esc(a.by)}</div></li>`).join('') || '<li class="muted">No activities recorded.</li>'}</ul></div>
  <div data-ldpane="history"><ul class="ldlog">${[...(d.history || [])].reverse().map(h => `<li>${esc(h.from || '')} to <b>${esc(h.stage)}</b> <span class="small muted">${d44(h.at)}, ${esc(h.by)}</span></li>`).join('')}<li>Lead recorded <span class="small muted">${d44(d.created_at)}, ${esc(d.created_by || '')}</span></li></ul>
    ${(d.quote_ids || []).length ? `<p class="small">Quotations: ${((L.rows.find(r => r.id === d.id) || {}).quotes || []).map(x => `${esc(x.no)} (${esc(x.status)})`).join(', ')}</p>` : ''}</div>` : ''}`;
}
function ldRead() {
  const d = LD.d, v = val44, was = id => document.getElementById(id);
  return { ...d, company: v('l_company'), sline: v('l_sline'), contact: v('l_contact'), phone: v('l_phone'), email: v('l_email'), requirement: v('l_req'), stage: v('l_stage'), probability: v('l_prob'), priority: v('l_pri'),
    est_value: v('l_val'), expected_close: v('l_close'), owner: v('l_owner'), next_action: v('l_next'), next_date: v('l_nextd'), source: v('l_source'), source_detail: v('l_srcd'), customer_kind: v('l_kind'), sector: v('l_sector'),
    category: v('l_cat'), city: v('l_city'), site_address: v('l_site'), gstin: v('l_gstin'), consultant: v('l_cons'), competitor: v('l_comp'), notes: v('l_notes'), designation: v('l_desig'), role: v('l_role'),
    close_reason: was('l_why') ? v('l_why') : d.close_reason, lost_reason: was('l_lost') ? v('l_lost') : d.lost_reason, checks: $$('[data-ldcheck]').filter(c => c.checked).map(c => c.dataset.ldcheck),
    contacts: (d.contacts || []).map((_, i) => ({ name: v(`lp_n${i}`), designation: v(`lp_d${i}`), role: v(`lp_r${i}`), phone: v(`lp_p${i}`), email: v(`lp_e${i}`) })) };
}
function ldPaint() {
  $('#dlgBody').innerHTML = ldBody(); ldTab(LD.tab); ldTwin();
  if (!can('quote', 'E')) $$('#dlgBody :is(input,select,textarea)').forEach(e => { e.disabled = true; });
  if (typeof runHooks === 'function') runHooks('dialog:open');
}
/* painted anew while an activity is being written: what was typed of it stays */
function ldRepaint() {
  const typed = [...document.querySelectorAll('#dlgBody [id^="la_"]')].map(e => [e.id, e.value]);
  ldPaint(); typed.forEach(([id, v]) => { const e = document.getElementById(id); if (e) e.value = v; });
}
function ldTab(k) {
  LD.tab = document.querySelector(`[data-ldpane="${k}"]`) ? k : 'details';
  $$('[data-ldpane]').forEach(p => p.classList.toggle('hidden', p.dataset.ldpane !== LD.tab)); $$('[data-ldtab]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.ldtab === LD.tab)));
}
/* the same company, phone or email on another open lead */
function ldTwin() {
  const box = $('#ldTwin'); if (!box) return;
  const c = val44('l_company').trim().toLowerCase(), digits = s => String(s || '').replace(/\D/g, '').slice(-10), p = digits(val44('l_phone')), m = val44('l_email').trim().toLowerCase();
  const hit = LD.data.rows.filter(r => r.id !== LD.d.id && !ldClosed(r) && ((c && r.company.trim().toLowerCase() === c) || (p.length === 10 && digits(r.phone) === p) || (m && r.email.toLowerCase() === m)));
  box.textContent = hit.length ? `Already on an open lead: ${hit.slice(0, 3).map(r => `${r.doc_no}, ${r.company}, ${r.requirement || 'no requirement entered'}`).join('; ')}.` : '';
}
async function leadDialog(d, tab = 'details') {
  if (!LD.data) await loadLeads();
  LD.d = { contacts: [], checks: [], ...d }; LD.tab = tab;
  const edit = can('quote', 'E'), btns = [{ label: 'Close', value: null }];
  if (edit && d.id && !(d.quote_ids || []).length) btns.push({ label: 'Delete', cls: 'ghost danger', value: () => ({ act: 'del', d: ldRead() }) });
  if (edit && d.id && !LD.data.closed.includes(d.stage)) btns.push({ label: 'Create Opportunity', value: () => ({ act: 'opp', d: ldRead() }) }, { label: 'Create Quotation', value: () => ({ act: 'quote', d: ldRead() }) });
  if (d.id) btns.push({ label: 'Assign Task', value: () => ({ act: 'task' }) });
  if (edit) btns.push({ label: 'Save', cls: 'primary', value: () => ({ act: 'save', d: ldRead() }) });
  const answer = dialog(d.doc_no ? `Lead ${d.doc_no}` : 'New lead', '', btns, { wide: true }); ldPaint();
  if (!d.id) setTimeout(() => { const e = $('#l_company'); if (e) e.focus(); }, 60);
  const res = await answer;
  if (!res) return loadLeads();
  if (res.act === 'task') return axAssign(['lead:' + d.id, d.doc_no || 'Lead', d.company || '']);
  if (res.act === 'del') { if (!await confirmDlg('Delete lead', `Delete lead <b>${esc(LD.d.company)}</b>?`, 'Delete', 'danger')) return leadDialog(res.d, LD.tab); const r = await api('delete_lead', d.id); if (!r.ok) return toast(r.error, true); return loadLeads(); }
  const r = await api('save_lead', res.d, res.d.version ?? null);
  if (!r.ok) { toast(r.error, true, 7000); return leadDialog(res.d, LD.tab); }
  if (res.act === 'opp') return goPage('apex:/opportunities/new?lead=' + encodeURIComponent(r.data.id));
  if (res.act === 'quote') {
    const q = await api('lead_to_quote', r.data.id, ''); if (!q.ok) { toast(q.error, true, 7000); return loadLeads(); }      // the lead itself was saved
    toast(`Quotation ${q.data.quote_no} started from the lead`); return openAny('quote', q.data.quote_id);
  }
  toast(`Lead ${r.data.doc_no} saved`); loadLeads();
}
async function openLead(id, tab) { const r = await api('get_lead', id); if (!r.ok) return toast(r.error, true); return leadDialog(r.data, tab); }

/* ------------------------------------------------------------------ what the page answers to */
$('#ldSearch').addEventListener('input', renderLeads);
['#ldStage', '#ldOwner', '#ldLine', '#ldSort'].forEach(id => $(id).addEventListener('change', renderLeads));
$('#ldNew').onclick = () => leadDialog({ stage: 'New', source: 'Website / enquiry', owner: me().name });
$('#view-leads').addEventListener('click', e => {
  const v = e.target.closest('[data-ldview]'), c = e.target.closest('[data-ldchip]'), s = e.target.closest('[data-ldshow]'), q = e.target.closest('[data-openq]');
  if (v) { LD.view = v.dataset.ldview; try { localStorage.setItem('apex-leads-view', LD.view); } catch (x) { uiErr(x, 'leads.view'); } return renderLeads(); }
  if (c) { LD.chip = c.dataset.ldchip; return renderLeads(); }
  if (s) { LD.view = 'list'; $('#ldStage').value = s.dataset.ldshow; return renderLeads(); }
  if (q) { e.preventDefault(); return openAny('quote', q.dataset.openq); }
  const r = e.target.closest('tr[data-ld], .ldcard'); if (r && !e.target.closest('select')) openLead(r.dataset.ld);
});
$('#ldTable').addEventListener('keydown', e => { const r = e.target.closest('tr[data-ld]'); if (r && e.key === 'Enter' && e.target === r) openLead(r.dataset.ld); });
$('#ldBoard').addEventListener('change', e => { const s = e.target.closest('[data-ldmove]'); if (s) ldMove(s.dataset.ldmove, s.value); });
$('#ldBoard').addEventListener('dragstart', e => { const c = e.target.closest('.ldcard'); if (c) { e.dataTransfer.setData('text/plain', c.dataset.ld); e.dataTransfer.effectAllowed = 'move'; c.classList.add('drag'); } });
$('#ldBoard').addEventListener('dragend', () => $$('.ldcard.drag, .ldover').forEach(x => x.classList.remove('drag', 'ldover')));
$('#ldBoard').addEventListener('dragover', e => { const t = e.target.closest('[data-ldstage]'); $$('.ldover').forEach(x => { if (x !== t) x.classList.remove('ldover'); }); if (t) { e.preventDefault(); t.classList.add('ldover'); } });
$('#ldBoard').addEventListener('drop', e => { const t = e.target.closest('[data-ldstage]'); if (!t) return; e.preventDefault(); const id = e.dataTransfer.getData('text/plain'); if (LD.data.rows.some(r => r.id === id)) ldMove(id, t.dataset.ldstage); });
$('#dlgBody').addEventListener('click', async e => {
  if (!e.target.closest('.modal') || !$('#dlgBody .ldtabs')) return;
  const t = e.target.closest('[data-ldtab]'), x = e.target.closest('[data-lpdel]');
  if (t) { if (LD.tab === 'details' && t.dataset.ldtab === 'people') { LD.d = ldRead(); LD.tab = 'people'; return ldRepaint(); } return ldTab(t.dataset.ldtab); }
  if (e.target.closest('#lpAdd')) { LD.d = ldRead(); LD.d.contacts.push({}); return ldRepaint(); }
  if (x) { LD.d = ldRead(); LD.d.contacts.splice(+x.dataset.lpdel, 1); return ldRepaint(); }
  const b = e.target.closest('#laAdd'); if (!b) return;
  const now = ldRead(), a = { kind: val44('la_kind'), on: val44('la_on'), with: val44('la_with'), note: val44('la_note') };
  if (val44('la_next')) a.next_action = val44('la_next');
  if (val44('la_nextd')) a.next_date = val44('la_nextd');
  b.disabled = true; const r = await api('add_lead_activity', LD.d.id, a);
  if (!r.ok) { b.disabled = false; return toast(r.error, true, 7000); }
  // what was typed on the other pages of this lead stays, with what this activity changed
  const n = r.data, keep = { version: n.version, activities: n.activities, history: n.history, updated_at: n.updated_at };
  if (n.stage !== LD.d.stage && now.stage === LD.d.stage) Object.assign(keep, { stage: n.stage, probability: n.probability });
  if ('next_action' in a) keep.next_action = n.next_action;
  if ('next_date' in a) keep.next_date = n.next_date;
  LD.d = { ...now, ...keep }; LD.tab = 'acts'; ldPaint(); toast(`${a.kind} recorded`);
});
$('#dlgBody').addEventListener('change', e => {
  if (['l_company', 'l_phone', 'l_email'].includes(e.target.id) && $('#ldTwin')) ldTwin();
  if (e.target.id === 'l_stage' && $('#ldTwin')) { LD.d = { ...ldRead(), probability: Object.fromEntries(LD.data.stages)[e.target.value] }; ldRepaint(); $('#l_stage').focus(); }      // a closed stage asks for its reason, and the chance follows the stage
});
