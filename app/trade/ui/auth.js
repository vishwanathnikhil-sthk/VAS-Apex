/* Users and roles (v2.9): sign-in screen, the name chip, what each role sees, and Settings › Users.
   The Python side checks every call again, so hiding a button here is for a simpler screen, not the only guard. */
const AU = { pick: null, team: [], users: [], roles: [] };
const KAREA = { quote: 'quote', so: 'so', vq: 'vq', po: 'po', pi: 'proforma', inv: 'invoice', cn: 'cn' };
const BAREA = { proforma: 'proforma', invoice: 'invoice', ra_bill: 'invoice', credit_note: 'cn', receipt: 'receipt' };
const LVL = { '': 0, V: 1, E: 2, I: 3 };
const auth = () => (S.init && S.init.auth) || {};
const me = () => auth().me || null;
const hasF = f => ((auth().funcs) || []).includes(f);
const isAdmin = () => !!me() && hasF('system');
const modOff = () => (S.init || {}).off || { areas: [], tabs: [] };      // modules disabled (core/modules.py)
const can = (area, l = 'V') => !modOff().areas.includes(area) && (isAdmin() || LVL[(auth().perms || {})[area] || ''] >= LVL[l]);
function curArea() {            // the document open on screen
  if (S.view === 'raedit') return 'invoice';
  if (S.view === 'rcedit') return 'receipt';
  if (LK_MORE[S.view]) return LK_MORE[S.view][1];
  return KAREA[S.kind] || 'quote';
}
function tabArea(t) {
  const [b, sub] = t.split(':');
  if (t.startsWith('#rep:')) return null;
  if (TAB_AREAS[b]) return TAB_AREAS[b];
  if (b === 'register' || t === 'editor:quote') return 'quote';
  if (b === 'orders' || b === 'orderview' || t === 'editor:so') return 'so';
  if (b === 'vqs' || t === 'editor:vq') return 'vq';
  if (b === 'pos' || t === 'editor:po' || b === 'p2p') return 'po';
  if (b === 'bills') return BAREA[sub] || 'invoice';
  if (b === 'billedit') return ['proforma', 'invoice', 'cn', 'receipt'].find(a => can(a)) || 'invoice';
  if (b === 'masters' || t === 'hsn:master') return 'masters';
  if (b === 'settings') return sub === 'folder' ? null : sub === 'rules' ? 'settings_tally' : 'admin';
  return null;
}
function canTab(t) {
  if (!me()) return t === 'home';
  if (modOff().tabs.includes(t)) return false;
  if (t.startsWith('#rep:')) return (S.init.reports || []).some(r => r.key === t.slice(5));
  if (t === 'projects' || t === 'project') return can('so') && hasF('see_margins');      // cost sheets show buying rates
  const a = tabArea(t);
  return !a || (a === 'admin' ? isAdmin() : can(a));
}
function needOk(n, lockOk) {
  if (n === 'admin') return isAdmin();
  if (n.startsWith('tab:')) return canTab(n.slice(4));
  const [a, l] = n.split(':');
  if (a === '@' && l !== 'V' && !lockOk && typeof lockedOther === 'function' && lockedOther()) return false;   // open elsewhere: read-only here
  return can(a === '@' ? curArea() : a, l);
}
/* hide what this role cannot use; editors become read-only for roles that may only look */
function applyPerms() {
  if (!S.init) return;
  { const b = $('#axTask'); if (b) b.classList.toggle('noperm', !canTab('apex:/workspace')); }
  $$('[data-need]').forEach(el => el.classList.toggle('noperm', !needOk(el.dataset.need, el.hasAttribute('data-lockok'))));
  $$('#bNewBtns [data-bnew], #bNewMenu').forEach(el => el.classList.toggle('noperm', !can(BAREA[BL.kind] || 'invoice', 'E')));
  const ed = ['editor', 'raedit', 'rcedit'].includes(S.view);
  const other = ed && typeof lockedOther === 'function' && lockedOther();
  const ro = ed && (!can(curArea(), 'E') || other);
  document.body.classList.toggle('ro-edit', ro);
  lockFields(ro);
  const v = $('#view-' + S.view);
  const tip = other ? `Currently being edited by <b>${esc(LK.other.by)}</b>${LK.other.since ? ' since ' + esc(dfmt(LK.other.since.slice(0, 10)) + ' ' + LK.other.since.slice(11, 16)) : ''}. Opened read-only, so nothing is overwritten. <button class="btn sm" id="lkAgain">Check again</button>`
    : 'Read only: your role can open these documents but not change them.';
  $$('.robanner').forEach(b => { if (!ro || b.parentElement !== v || b.dataset.kind !== (other ? 'lock' : 'role')) b.remove(); });
  if (ro && v && !v.querySelector('.robanner')) v.insertAdjacentHTML('afterbegin', `<div class="robanner" role="status" data-kind="${other ? 'lock' : 'role'}">🔒 ${tip}</div>`);   // the toolbar itself sits in the page head
  document.body.classList.toggle('nomargin', !auth().margins);
  /* Settings › Rules & Limits: Accounts may change only the Tally tolerance */
  if (S.view === 'settings') $$('#st-rules input, #st-rules select, #st-rules textarea').forEach(i => { i.disabled = !isAdmin() && i.id !== 'd_tally_tol'; });
  /* Home: module cards, their buttons and links follow the role too */
  $$('#hmMods .modcard, #hmUtil .modcard').forEach(c => {
    const m = NAV3.find(x => x.g === c.dataset.mod), ok = m && okCats(m).length;
    c.classList.toggle('noperm', !ok);
    const h = c.querySelector('.modhead'); if (ok && h) h.dataset.hgo = okPages(okCats(m)[0])[0][1];
  });
  $$('#hmMods .modlinks [data-hgo], #hmUtil .modlinks [data-hgo]').forEach(a => a.classList.toggle('noperm', !canTab(a.dataset.hgo)));
  const qc = $('#hmQuick'); if (qc && typeof CK_ACTIONS !== 'undefined') qc.classList.toggle('noperm', !CK_ACTIONS.some(a => (a.icon === 'plus' || a.icon === 'rupee') && (!a.need || needOk(a.need))));
  $$('#hmMods [data-hact], #hmUtil [data-hact]').forEach(b => { const t = b.textContent.replace(/^＋\s*/, '').trim().toLowerCase(), n = Object.entries(HOME_NEED).find(([k]) => k.toLowerCase() === t)?.[1]; b.classList.toggle('noperm', !!n && !needOk(n)); });
}
const HOME_NEED = { 'Quotation': 'quote:E', 'Sales order': 'so:E', 'RFQ': 'vq:E', 'Vendor PO': 'po:E',
  'Invoice': 'invoice:E', 'Payment': 'receipt:E', 'Products': 'masters:V', 'Company & Branding': 'admin', 'Document Numbering': 'admin' };
/* read-only roles and issued / Tally-locked bills: the fields are read-only, not dead - the page still scrolls, text can
   be selected and copied, links and attachments open. Only fields this code locked are unlocked again. */
function lockFields(ro) {
  const v = $('#view-' + S.view);
  const locked = S.view === 'editor' && $('#view-editor').classList.contains('locked');
  const scope = !v ? null : ro ? v : locked ? v.querySelector('.edlayout') : null;
  $$('[data-lk]').forEach(el => { if (!scope || !scope.contains(el)) unlockField(el); });
  if (!scope) return;
  $$('input, textarea, select', scope).forEach(el => {
    if (el.dataset.lk || el.closest('.edbar, .unlock, .robanner') || ['hidden', 'file', 'button'].includes(el.type)) return;
    if (el.tagName === 'SELECT' || el.type === 'checkbox' || el.type === 'radio') { if (el.disabled) return; el.disabled = true; el.dataset.lk = 'd'; }
    else { if (el.readOnly) return; el.readOnly = true; el.dataset.lk = 'r'; }
    el.classList.add('lockfield');
  });
}
function unlockField(el) { if (el.dataset.lk === 'd') el.disabled = false; else el.readOnly = false; delete el.dataset.lk; el.classList.remove('lockfield'); }
let _apT = 0;
new MutationObserver(() => { cancelAnimationFrame(_apT); _apT = requestAnimationFrame(applyPerms); }).observe(document.body, { childList: true, subtree: true });

/* pages this role cannot open never show in the menus; going there anyway lands on My desk */
const _goTab = goTab;
goTab = async function (tab) {
  if (!canTab(tab)) { toast('Your role is not authorised to open this page. Ask Admin if you need it.', true); return _goTab('home'); }
  return _goTab(tab);
};
onHook('nav:rendered', applyPerms);

/* ---------------------------------------------------------------- the name chip */
const _applyTheme = applyTheme;
applyTheme = function () {
  _applyTheme();
  const u = me(); if (!u) return;
  $('#who').innerHTML = `<button class="namechip" id="nameChip" aria-haspopup="true" title="${esc(u.name)} · ${esc(u.role_label)}"><span class="av">${esc(u.initials)}</span><span class="nm"><b>${esc(u.name.split(' ')[0])}</b><span>${esc(u.role_label)}</span></span></button>
    <div class="namemenu" id="nameMenu" role="menu"><div class="nmhead"><span class="av big">${esc(u.initials)}</span><div><b>${esc(u.name)}</b><div class="small">${esc(u.role_label)}</div></div></div>
      <button data-nm="switch">⇄ Sign out</button><button data-nm="pin">🔑 Change my password</button><button data-nm="keys">⌨ Keyboard shortcuts</button>
      ${isAdmin() ? '<button data-nm="users">👥 Users</button>' : ''}</div>`;
};
document.addEventListener('click', async e => {
  const m = $('#nameMenu'); if (!m) return;
  if (e.target.closest('#nameChip')) { m.classList.toggle('show'); return; }
  const b = e.target.closest('[data-nm]');
  if (!e.target.closest('#nameMenu')) { m.classList.remove('show'); return; }
  if (!b) return;
  m.classList.remove('show');
  const a = b.dataset.nm;
  if (a === 'switch') return switchUser();
  if (a === 'users') return goTab('apex:/users');
  if (a === 'pin') return changeMyPin();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') { const m = $('#nameMenu'); if (m) m.classList.remove('show'); } });

async function changeMyPin() {
    const r = await dialog('Change My PIN', `<label class="f">Current PIN <input type="password" inputmode="numeric" id="pinOld" maxlength="6" autocomplete="off"></label>
      <label class="f">New PIN (4–6 digits) <input type="password" inputmode="numeric" id="pinNew" maxlength="6" autocomplete="off"></label>
      <label class="f">New PIN Again <input type="password" inputmode="numeric" id="pinNew2" maxlength="6" autocomplete="off"></label>`,
      [{ label: 'Cancel', value: null }, { label: 'Change PIN', cls: 'primary', value: () => ({ o: $('#pinOld').value, n: $('#pinNew').value, n2: $('#pinNew2').value }) }]);
    if (!r) return;
    if (r.n !== r.n2) return toast('The two new PINs are not the same.', true);
    await call('change_my_pin', r.o, r.n); toast('Your PIN is changed.');
}
async function resetForUser() {
  S.q = null; S.dirty = false; S.stash = {}; S.kind = 'quote';
  if (typeof BL !== 'undefined') Object.assign(BL, { ra: null, rc: null, lastEditor: null, rep: null, repRes: null });
  if (typeof DD !== 'undefined') DD.ov = null;
  NAV.last = {}; S.view = 'register';
  $('#uTable tbody').innerHTML = ''; $('#aTable tbody').innerHTML = '';
}
async function switchUser() {
  if (typeof leaveAnyEditorOk === 'function' && !(await leaveAnyEditorOk())) return;
  if (typeof releaseLock === 'function') releaseLock();
  await call('sign_out');
  await resetForUser();
  location.hash = '';
  await boot();
}

/* ---------------------------------------------------------------- sign-in screen (v2.11)
   Username + PIN over a quiet network-fabric background. The screen is given no team list: nobody's name or role
   shows before a correct sign-in. The shared folder sits behind an icon at the bottom left, with a status dot. */
const SI = { mode: 'signin', fabric: null };
function siShell(card) {
  const a = auth(), f = a.folder || { state: 'red', path: S.init.shared_folder, message: '' };
  const label = { green: 'Shared folder connected', amber: 'Shared folder needs attention', red: 'Shared folder not reachable' }[f.state];
  return `<canvas id="siFabric" aria-hidden="true"></canvas><div class="sidrag" aria-hidden="true"></div>
    <section class="sicard" role="main" aria-labelledby="siTitle">
      <img src="compass-logo.svg" alt="" class="silogo"><img src="wordmark-ink.svg" alt="Apex" class="siwm"><div class="sisub">VijethaArc Synergies</div>
      ${card}
    </section>
    <div class="sifoot">
      <button type="button" class="sifolderbtn" id="siFolderBtn" aria-haspopup="dialog" aria-expanded="false" aria-label="${label}" title="${label}">${icon('folder')}<span class="sidot ${f.state}"></span></button>
      <span class="siver">Apex ${esc(a.version || S.init.version)}${a.edition === 'test' ? ' · TEST BUILD' : ''}</span>
      <div class="sifolderpop${f.state === 'red' ? '' : ' hidden'}" id="siFolderPop" role="dialog" aria-label="Shared folder">
        <div class="sifp-h"><span class="sidot ${f.state}"></span> ${esc(label)}</div>
        ${f.state !== 'green' && f.message ? `<div class="sifp-m">${esc(f.message)}</div>` : ''}
        <div class="sifp-path code" title="${esc(f.path)}">${esc(f.path)}</div>
        <button type="button" class="btn sm" id="siFolderChange">Change folder</button>
      </div>
    </div>`;
}
function showSignIn(mode) {
  const a = auth(), el = $('#signin');
  SI.mode = mode || (a.setup ? 'setup' : 'signin');
  document.body.classList.add('signing');
  el.classList.remove('hidden');
  if (a.error) {
    el.innerHTML = siShell(`<h1 id="siTitle">Cannot read the user list</h1><div class="sierr" role="alert">${esc(a.error)}</div><button class="btn sibtn" id="siRetry">Try again</button>`);
    $('#siRetry').onclick = () => boot();
  } else if (SI.mode === 'setup') {
    el.innerHTML = siShell(`<h1 id="siTitle">Create the Admin</h1>
      <p class="silead">You are the first to open this version on this Apex, so you become the Admin. You then add colleagues in Users &amp; Access.</p>
      <form id="siForm" novalidate>
        <label class="sif">Your name <input type="text" id="suName" autocomplete="name" value="${esc(a.suggest_name || '')}"></label>
        <label class="sif">Username <input type="text" id="suUser" autocomplete="username" autocapitalize="off" spellcheck="false" placeholder="nikhil.v"></label>
        <label class="sif">Email (optional) <input type="email" id="suMail" autocomplete="email"></label>
        <div class="sirow"><label class="sif">PIN (4–6 digits) <input type="password" inputmode="numeric" id="suPin" maxlength="6" autocomplete="new-password"></label>
        <label class="sif">PIN again <input type="password" inputmode="numeric" id="suPin2" maxlength="6" autocomplete="new-password"></label></div>
        <label class="sirem"><input type="checkbox" id="suRem" checked> Remember me on this PC</label>
        <div class="sierr" id="siErr" role="alert"></div>
        <button class="btn sibtn" type="submit">Create Admin and start</button>
      </form>`);
    const sug = () => { if (!$('#suUser').dataset.typed) $('#suUser').value = usernameFor($('#suName').value); };
    $('#suName').addEventListener('input', sug); $('#suUser').addEventListener('input', () => { $('#suUser').dataset.typed = '1'; }); sug();
    $('#siForm').onsubmit = async e => {
      e.preventDefault();
      if ($('#suPin').value !== $('#suPin2').value) return siError('The two PINs are not the same.', '#suPin2');
      const r = await callRaw('setup_admin', $('#suName').value, $('#suMail').value, $('#suPin').value, $('#suRem').checked, $('#suUser').value);
      if (!r.ok) return siError(r.error);
      await enterApp(); toast('You are the Admin. Add your colleagues in Users & Access.', false, 6000);
    };
    setTimeout(() => $('#suName').focus(), 50);
  } else {
    const locked = SI.mode === 'locked';
    el.innerHTML = siShell(`<h1 id="siTitle">${locked ? 'Apex is locked' : 'Sign in'}</h1>
      <p class="silead">${locked ? 'Locked after 15 minutes without use. Enter your PIN to carry on.' : 'Use your Apex username and PIN.'}</p>
      <form id="siForm" novalidate>
        <label class="sif">Username <input type="text" id="siUser" name="username" autocomplete="username" autocapitalize="off" spellcheck="false" value="${esc(a.last_username || '')}"></label>
        <label class="sif">PIN <input type="password" id="siPin" name="pin" inputmode="numeric" maxlength="6" autocomplete="current-password"></label>
        <label class="sirem"><input type="checkbox" id="siRem"> Remember me on this PC <span class="sihelp" title="Next time Apex opens straight in for this Windows login (${esc(a.pc || '')}). Leave it off on a shared PC.">${icon('help')}</span></label>
        <div class="sierr" id="siErr" role="alert"></div>
        <button class="btn sibtn" type="submit" id="siGo">Sign in</button>
      </form>
      <div class="sihint">Forgotten your PIN? Ask an Admin to set a new one.</div>`);
    $('#siForm').onsubmit = async e => {
      e.preventDefault();
      if (!$('#siUser').value.trim()) return siError('Enter your username.', '#siUser');
      if (!$('#siPin').value) return siError('Enter your PIN.', '#siPin');
      $('#siGo').disabled = true;
      const r = await callRaw('sign_in', $('#siUser').value, $('#siPin').value, $('#siRem').checked);
      $('#siGo').disabled = false;
      if (!r.ok) { siError(r.error, '#siPin'); $('#siPin').value = ''; return; }
      await enterApp();
    };
    setTimeout(() => (a.last_username ? $('#siPin') : $('#siUser')).focus(), 50);
  }
  bindSiFolder();
  startFabric();
}
function siError(msg, focus) { const e = $('#siErr'); e.textContent = msg; if (focus) $(focus).focus(); }
function usernameFor(name) {                       // the same rule as the Python side: first name + initial
  const p = (name || '').trim().toLowerCase().split(/\s+/).map(x => x.replace(/[^a-z0-9]/g, '')).filter(Boolean);
  return p.length ? p[0] + (p.length > 1 ? '.' + p.at(-1)[0] : '') : '';
}
function bindSiFolder() {
  const btn = $('#siFolderBtn'), pop = $('#siFolderPop');
  btn.onclick = () => { const open = pop.classList.toggle('hidden'); btn.setAttribute('aria-expanded', String(!open)); if (!open) $('#siFolderChange').focus(); };
  pop.addEventListener('keydown', e => { if (e.key === 'Escape') { pop.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); btn.focus(); } });
  $('#siFolderChange').onclick = async () => {
    const p = S.init.native ? await call('browse_folder') : await promptDlg('Shared folder', 'Folder path', S.init.shared_folder);
    if (!p) return;
    await call('set_local', p, auth().suggest_name || ''); await boot();
  };
}
/* the network fabric: a regular woven lattice - every node sits on an even triangular grid and is linked to its six
   neighbours, so the pattern is the same in every corner. It breathes very slowly; around the pointer the links
   brighten and warm towards crimson with a smooth fall-off, and the lattice gives way slightly. No random dots.
   30 frames a second at most, paused while hidden, frozen when Windows asks for less motion, stopped after sign-in. */
function startFabric() {
  stopFabric();
  const cv = $('#siFabric'); if (!cv) return;
  const ctx = cv.getContext('2d'), still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const F = { nodes: [], edges: [], cols: 0, rows: 0, mx: -9999, my: -9999, raf: 0, last: 0, t0: performance.now(), on: true };
  const GAP = 60, ROW = GAP * 0.866, NEAR = 230;
  const cs = getComputedStyle($('#signin')), rgb = (v, d) => ((cs.getPropertyValue(v) || '').trim() || d).split(',').map(Number);
  const B = rgb('--fab', '146,134,228'), H = rgb('--fab-hot', '220,74,98'), ND = rgb('--fab-node', '170,160,240');
  const LA = +(cs.getPropertyValue('--fab-a').trim() || .16), NA = +(cs.getPropertyValue('--fab-node-a').trim() || .35);
  const build = () => {
    const dpr = Math.min(2, devicePixelRatio || 1);
    cv.width = innerWidth * dpr; cv.height = innerHeight * dpr; cv.style.width = innerWidth + 'px'; cv.style.height = innerHeight + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    F.cols = Math.ceil(innerWidth / GAP) + 3; F.rows = Math.ceil(innerHeight / ROW) + 3;
    // centre the lattice so the margins match on all four sides
    const ox = (innerWidth - (F.cols - 1) * GAP) / 2, oy = (innerHeight - (F.rows - 1) * ROW) / 2;
    F.nodes = []; F.edges = [];
    for (let r = 0; r < F.rows; r++) for (let c = 0; c < F.cols; c++)
      F.nodes.push({ bx: ox + c * GAP + (r % 2 ? GAP / 2 : 0) - GAP / 4, by: oy + r * ROW, x: 0, y: 0, n: 0 });
    const id = (r, c) => r * F.cols + c;
    for (let r = 0; r < F.rows; r++) for (let c = 0; c < F.cols; c++) {
      if (c + 1 < F.cols) F.edges.push([id(r, c), id(r, c + 1)]);
      if (r + 1 < F.rows) {
        F.edges.push([id(r, c), id(r + 1, c)]);
        const d = r % 2 ? c + 1 : c - 1; if (d >= 0 && d < F.cols) F.edges.push([id(r, c), id(r + 1, d)]);
      }
    }
  };
  const ease = x => x * x * (3 - 2 * x);                                         // smooth fall-off, no hard edge
  const place = now => {
    const t = (now - F.t0) / 1000;
    for (const p of F.nodes) {
      // one slow, even swell across the whole lattice (the same everywhere, so no corner looks different)
      let x = p.bx + (still ? 0 : Math.sin(t * .25 + p.by * .012) * 2.2), y = p.by + (still ? 0 : Math.cos(t * .22 + p.bx * .012) * 2.2);
      const dx = x - F.mx, dy = y - F.my, d = Math.hypot(dx, dy);
      p.n = d < NEAR ? ease(1 - d / NEAR) : 0;
      if (p.n && d > 0) { const push = 10 * p.n; x += dx / d * push; y += dy / d * push; }
      p.x = x; p.y = y;
    }
  };
  const lerp = (a, b, k) => Math.round(a + (b - a) * k);
  const mix = k => `rgba(${lerp(B[0], H[0], k)},${lerp(B[1], H[1], k)},${lerp(B[2], H[2], k)},${(LA + .30 * k).toFixed(3)})`;
  const draw = now => {
    place(now);
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    const N = F.nodes;
    ctx.lineWidth = .7; ctx.strokeStyle = mix(0);
    ctx.beginPath();
    for (const [a, b] of F.edges) { if (N[a].n > .01 || N[b].n > .01) continue; ctx.moveTo(N[a].x, N[a].y); ctx.lineTo(N[b].x, N[b].y); }
    ctx.stroke();
    for (const [a, b] of F.edges) {                                              // links near the pointer, warming smoothly
      const k = (N[a].n + N[b].n) / 2; if (k <= .01) continue;
      ctx.strokeStyle = mix(k); ctx.lineWidth = .7 + .5 * k;
      ctx.beginPath(); ctx.moveTo(N[a].x, N[a].y); ctx.lineTo(N[b].x, N[b].y); ctx.stroke();
    }
    for (const p of N) {                                                         // every node the same size, brighter near the pointer
      ctx.fillStyle = `rgba(${lerp(ND[0], H[0], p.n)},${lerp(ND[1], H[1], p.n)},${lerp(ND[2], H[2], p.n)},${(NA + .35 * p.n).toFixed(3)})`;
      ctx.beginPath(); ctx.arc(p.x, p.y, 1.3 + .7 * p.n, 0, 6.283); ctx.fill();
    }
  };
  const loop = t => {
    if (!F.on) return;
    F.raf = requestAnimationFrame(loop);
    if (document.hidden || t - F.last < 33) return;                              // 30 frames a second at most
    F.last = t; draw(t);
  };
  F.move = e => { F.mx = e.clientX; F.my = e.clientY; if (still) draw(performance.now()); };
  F.leave = () => { F.mx = F.my = -9999; if (still) draw(performance.now()); };
  F.resize = () => { build(); draw(performance.now()); };
  addEventListener('pointermove', F.move); document.addEventListener('pointerleave', F.leave); addEventListener('resize', F.resize);
  build(); draw(performance.now());
  if (!still) F.raf = requestAnimationFrame(loop);
  SI.fabric = F;
}
function stopFabric() {
  const F = SI.fabric; if (!F) return;
  F.on = false; cancelAnimationFrame(F.raf);
  removeEventListener('pointermove', F.move); document.removeEventListener('pointerleave', F.leave); removeEventListener('resize', F.resize);
  SI.fabric = null;
}
async function enterApp() {
  try {
    stopFabric();
    $('#signin').classList.add('hidden'); $('#signin').innerHTML = ''; document.body.classList.remove('signing');
    await resetForUser();
    await boot();
  } catch (e) { uiErr(e, 'auth.enterApp'); throw e; }
}
/* call() shows errors as a toast and throws; the sign-in screen shows them in place */
async function callRaw(name, ...args) {
  try { const r = await api(name, ...args); return r || { ok: false, error: 'No response' }; } catch (e) { uiErr(e, 'auth.callRaw'); return { ok: false, error: e.message }; }
}
/* idle lock: a PC not marked "Remember me" asks for the PIN again after 15 minutes without use */
const IDLE = { t: 0, ms: 15 * 60 * 1000 };
function idleReset() {
  clearTimeout(IDLE.t);
  if (!me() || auth().remembered) return;
  IDLE.t = setTimeout(idleLock, IDLE.ms);
}
async function idleLock() {
  if (!me() || auth().remembered) return;
  if (typeof saveDraftNow === 'function') saveDraftNow();      // unsaved work is kept for recovery
  if (typeof releaseLock === 'function') releaseLock();
  S.init.auth = await call('lock');
  await resetForUser();
  showSignIn('locked');
}
['pointerdown', 'keydown', 'wheel', 'pointermove'].forEach(ev => addEventListener(ev, () => { if (!document.body.classList.contains('signing')) idleReset(); }, { passive: true }));

/* ---------------------------------------------------------------- Settings › Users */
ST_HOOKS.users = loadUsers;
async function loadUsers() {
  if (!isAdmin()) return;
  const d = await call('list_users'); AU.users = d.users; AU.roles = d.roles;
  const on = AU.users.filter(u => u.active).length;
  $('#uCount').textContent = `${on} active${AU.users.length > on ? `, ${AU.users.length - on} inactive` : ''}`;
  $('#uTable tbody').innerHTML = AU.users.map(u => `<tr class="${u.active ? '' : 'muted'}">
    <td><span class="av sm">${esc(u.initials)}</span> <b>${esc(u.name)}</b>${u.id === me().id ? ' <span class="chip">You</span>' : ''}</td><td class="code">${esc(u.username)}</td>
    <td>${u.roles.filter(r => r !== 'deputy').map(r => `<span class="chip rl-${r}">${esc((AU.roles.find(x => x.key === r) || {}).label || r)}</span>`).join(' ')}</td>
    <td>${esc(u.email)}</td><td class="small">${u.pcs.map(p => `<span class="code">${esc(p)}</span> <a href="#" data-forget="${esc(u.id)}|${esc(p)}" title="Stop remembering on this PC">✕</a>`).join('<br>') || '<span class="muted">–</span>'}</td>
    <td>${u.active ? '<span class="chip st-Won">Active</span>' : '<span class="chip st-Cancelled">Inactive</span>'}</td>
    <td class="right"><button class="btn sm" data-uedit="${esc(u.id)}">Edit</button> <button class="btn sm" data-upin="${esc(u.id)}" title="Lift a PIN lockout on every PC, and set a new PIN if they have forgotten it">Unlock / Reset PIN</button></td></tr>`).join('');
  $('#uRoles').innerHTML = `<table class="tbl"><tbody>${AU.roles.map(r => `<tr><td style="width:190px"><span class="chip rl-${r.key}">${esc(r.label)}</span></td><td>${esc(r.hint)}</td></tr>`).join('')}</tbody></table>
    `;
  $('#aUser').innerHTML = '<option value="">All users</option>' + AU.users.map(u => `<option value="${esc(u.id)}">${esc(u.name)}</option>`).join('');
  if (!$('#aFrom').value) { const t = new Date(); $('#aTo').value = t.toISOString().slice(0, 10); t.setDate(t.getDate() - 30); $('#aFrom').value = t.toISOString().slice(0, 10); }
  loadAudit();
}
async function editUser(u) {
  const isNew = !u;
  u = u || { name: '', email: '', roles: [], active: true, initials: '' };
  const r = await dialog(isNew ? 'Add User' : 'Edit User', `<div class="grid g2">
      <label class="f">Name <input type="text" id="ueName" value="${esc(u.name)}"></label>
      <label class="f">Initials <input type="text" id="ueIni" maxlength="3" value="${esc(u.initials)}" placeholder="auto"></label>
      <label class="f">Username <input type="text" id="ueUser" value="${esc(u.username || '')}" placeholder="first name + initial" autocapitalize="off" spellcheck="false"></label>
      <label class="f">Email <input type="email" id="ueMail" value="${esc(u.email)}"></label></div>
    <label class="f" style="margin:8px 0 10px">App access <select id="ueApps">${[['compass', 'Apex'], ['compass,atlas', 'Apex and Atlas'], ['atlas', 'Atlas only (site staff)']].map(([v, l]) => `<option value="${v}"${(u.apps || ['compass']).join(',') === v ? ' selected' : ''}>${l}</option>`).join('')}</select><span class="hint small">One sign-in and PIN for both apps. Atlas roles are given in Atlas, against the same username.</span></label>
    <div class="f ueroleblock" style="margin-top:8px">Roles in Apex<div class="ueroles">${AU.roles.map(x => `<label><input type="checkbox" value="${x.key}" ${u.roles.includes(x.key) ? 'checked' : ''}> <b>${esc(x.label)}</b><span class="small muted">${esc(x.hint)}</span></label>`).join('')}</div></div>
    ${isNew ? '<label class="f">Starting PIN (4–6 Digits) <input type="password" inputmode="numeric" id="uePin" maxlength="6" autocomplete="off"><span class="hint small">Tell the person; they can change it after signing in.</span></label>' : `<label class="small"><input type="checkbox" id="ueActive" ${u.active ? 'checked' : ''}> Active (untick when the person leaves: their name stays on old documents)</label>`}`,
    [{ label: 'Cancel', value: null }, { label: isNew ? 'Add User' : 'Save', cls: 'primary', value: () => ({
      id: u.id, name: $('#ueName').value, username: $('#ueUser').value, initials: $('#ueIni').value, email: $('#ueMail').value,
      apps: $('#ueApps').value.split(','), roles: $('#ueApps').value === 'atlas' ? [] : $$('.ueroles input:checked').map(x => x.value), active: isNew ? true : $('#ueActive').checked, pin: isNew ? $('#uePin').value : '' }) }]);
  if (!r) return;
  if (!isNew && u.active && !r.active && !await confirmDlg(`Deactivate ${u.name}?`,
    `<b>${esc(u.name)}</b> will not be able to sign in from any PC; if signed in now, Apex signs them out within a minute. Their name stays on the documents they made. You can make them active again later.`, 'Deactivate', 'danger')) return;
  if (!r.username) r.username = usernameFor(r.name);
  const { pin, ...rest } = r;
  await call('save_user', rest, pin);
  toast(isNew ? `${r.name} can now sign in.` : 'Saved.');
  if (rest.id === me().id) { S.init.auth = await call('auth_state'); applyTheme(); renderNav(); }
  loadUsers();
}
$('#uAdd').onclick = () => editUser(null);
$('#uTable').addEventListener('click', async e => {
  const ed = e.target.closest('[data-uedit]'); if (ed) return editUser(AU.users.find(u => u.id === ed.dataset.uedit));
  const pn = e.target.closest('[data-upin]');
  if (pn) {
    const u = AU.users.find(x => x.id === pn.dataset.upin);
    // v5.2.3: one click lifts a PIN lockout on every PC; a new PIN is optional (for a forgotten PIN)
    const v = await dialog(`Unlock / Reset PIN – ${u.name}`, `<p class="small">Lifts the wait after incorrect PINs on every PC (at ${esc(u.name)}'s next sign-in). Leave the PIN empty to keep the present one.</p>
      <label class="f">New PIN (optional, 4–6 Digits) <input type="password" inputmode="numeric" maxlength="6" id="upPin" autocomplete="off"></label>`,
      [{ label: 'Cancel', value: null }, { label: 'Unlock', cls: 'primary', value: () => ({ pin: $('#upPin').value }) }]);
    if (v) { await call('unlock_user', u.id, v.pin || ''); toast(v.pin ? `${u.name} is unlocked, with the new PIN.` : `${u.name} is unlocked.`); }
    return;
  }
  const f = e.target.closest('[data-forget]');
  if (f) { e.preventDefault(); const [id, pc] = f.dataset.forget.split('|'); await call('forget_user_pc', id, pc); loadUsers(); }
});
const ACT = { sign_in: 'Signed in', sign_out: 'Signed out', sign_in_failed: 'Incorrect PIN', setup_admin: 'Set up users',
  save_quote: 'Saved quotation', new_quote: 'New quotation', revise_quote: 'Revised quotation', duplicate_quote: 'Duplicated quotation', delete_quote: 'Deleted quotation',
  set_status: 'Changed quotation status', export_pdf: 'Saved quotation PDF', renumber_quote: 'Renumbered quotation', import_apply: 'Imported items',
  save_order: 'Saved sales order', new_order: 'New sales order', order_from_quote: 'Sales order from quotation', amend_order: 'Amended sales order', set_order_status: 'Changed order status',
  delete_order: 'Deleted sales order', attach_order_file: 'Attached file to order', remove_attachment: 'Removed attachment',
  save_vendor_doc: 'Saved vendor document', new_vendor_doc: 'New vendor document', vendor_doc_from_order: 'Vendor document from order', set_vendor_status: 'Changed vendor document status',
  delete_vendor_doc: 'Deleted vendor document', export_vendor_po_pdf: 'Saved vendor PO PDF', amend_vendor_po: 'Amended vendor PO', po_from_vendor_quote: 'PO from vendor quote', create_pos_from_award: 'POs from comparison',
  save_bill: 'Saved bill / payment', new_bill: 'New bill', bill_from_order: 'Bill from order', bill_from_quote: 'Proforma from quotation', invoice_from_proforma: 'Invoice from proforma',
  credit_note_from_invoice: 'Credit note from invoice', issue_bill: 'Issued', update_irn: 'Changed e-invoice details',
  set_modules: 'Enabled or disabled modules', cancel_bill: 'Cancelled', request_cancel: 'Requested cancellation', return_cancel: 'Returned a cancellation request', delete_bill: 'Deleted bill', export_bill_pdf: 'Saved bill PDF', save_master: 'Saved master record', delete_master: 'Deleted master record', master_import_apply: 'Imported masters',
  save_hsn_master: 'Saved HSN rules', reset_hsn_master: 'Reset HSN rules', import_hsn_official: 'Imported HSN list', save_entities: 'Changed company settings', save_terms: 'Changed terms',
  upload_asset: 'Uploaded logo / signature', save_series: 'Changed numbering', save_app_settings: 'Changed settings', save_user: 'Changed a user', reset_user_pin: 'Set a PIN', unlock_user: 'Unlocked a user',
  forget_user_pc: 'Forgot a PC', forget_this_pc: 'Forgot this PC', change_my_pin: 'Changed own PIN', set_local: 'Changed shared folder' };
async function loadAudit() {
  const rows = await call('read_audit', $('#aFrom').value, $('#aTo').value, $('#aUser').value);
  $('#aTable tbody').innerHTML = rows.map(r => `<tr class="${r.action === 'sign_in_failed' || r.action === 'cancel_bill' ? 'warnrow' : ''}">
    <td class="nowrap">${esc(dtfmt(r.t))}</td><td>${esc(r.name || r.user)}</td>
    <td>${esc(ACT[r.action] || r.action)}${r.detail ? ` <span class="muted small">${esc(r.detail)}</span>` : ''}</td>
    <td class="code">${esc(r.ref || '')}</td><td class="small muted">${esc(r.pc || '')}</td></tr>`).join('') || '<tr><td colspan="5" class="muted">Nothing in this period.</td></tr>';
}
$('#aRun').onclick = loadAudit;

/* ---------------------------------------------------------------- start
   v5.2.5: only once the whole page is in. Files load after this one, and the pages' own DOMContentLoaded steps extend the
   access rules (tabArea): starting earlier could stop with "Could not start" on a quick PC. */
function startWhenLoaded() { if (document.readyState === 'loading') window.addEventListener('DOMContentLoaded', start, { once: true }); else start(); }
/* called at the end of apex.js, the last file, so nothing starts before every file is in */
