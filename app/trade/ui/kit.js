/* Apex UI kit (v2.10): the pieces every screen shares.
   - IC / icon(): one line-icon family (24-unit grid, 1.6 stroke) used everywhere instead of emoji
   - popMenu(): one menu for "More", row "⋯", right-click and status pills (keyboard: arrows, Home/End, Enter, Esc)
   - undoToast(): do it now, offer Undo for a few seconds (instead of "Are you sure?")
   - organiseToolbars(): each document toolbar shows one main button, Print Preview and a More menu
   - the toolbar of the open document sits in the page head, so it does not take a row of its own */

/* ------------------------------------------------------------------ icons */
const IC = {
  plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>', check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  more: '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
  chev: '<path d="M6 9l6 6 6-6"/>', up: '<path d="M12 19V5M6 11l6-6 6 6"/>', down: '<path d="M12 5v14M6 13l6 6 6-6"/>',
  grip: '<circle cx="9" cy="6" r="1.2"/><circle cx="15" cy="6" r="1.2"/><circle cx="9" cy="12" r="1.2"/><circle cx="15" cy="12" r="1.2"/><circle cx="9" cy="18" r="1.2"/><circle cx="15" cy="18" r="1.2"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
  box: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
  swap: '<path d="M7 7h12l-3-3M17 17H5l3 3"/>', trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
  print: '<path d="M7 8V3h10v5"/><rect x="3" y="8" width="18" height="9" rx="2"/><path d="M7 14h10v7H7z"/>',
  doc: '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4M10 12h5M10 16h5"/>', clip: '<path d="M20 11.5l-8.2 8.2a5 5 0 0 1-7-7L13 4.5a3.4 3.4 0 0 1 4.8 4.8l-8.1 8.1a1.7 1.7 0 0 1-2.4-2.4L15 7.3"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>', lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  warn: '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17v.5"/>', bolt: '<path d="M13 3L5 14h6l-1 7 8-11h-6z"/>',
  broom: '<path d="M14 4l6 6M12 6l6 6-5 5-6-6z"/><path d="M7 11l-4 9 9-4"/>', cols: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/>',
  rows: '<path d="M4 6h16M4 12h16M4 18h16"/>', key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3"/>', help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17v.5"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>', back: '<path d="M19 12H5M11 6l-6 6 6 6"/>', rupee: '<path d="M7 4h10M7 9h10M10 4c4 0 5 2.5 5 5s-2 5-6 5H7l8 7"/>',
  compare: '<path d="M10 3v18M14 3v18M4 7h6M14 17h6M4 7l3-3M4 7l3 3M20 17l-3-3M20 17l-3 3"/>', upload: '<path d="M12 16V4M6 10l6-6 6 6M4 20h16"/>',
  folder: '<path d="M3 6a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/>', users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/>',
  pin: '<path d="M9 4h6l-1 5 3 3v2H7v-2l3-3z"/><path d="M12 14v6"/>', switch: '<path d="M4 8h13l-3-3M20 16H7l3 3"/>', refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>', undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
  filter: '<path d="M4 5h16l-6 7v6l-4 2v-8z"/>', sheet: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 9h16M4 15h16M10 3v18"/>',
  download: '<path d="M12 4v11"/><path d="M7 10l5 5 5-5"/><path d="M5 20h14"/>', merge: '<path d="M5 5h5l4 7-4 7H5"/><path d="M14 12h6"/><path d="M17 9l3 3-3 3"/>',
  dot: '<circle cx="12" cy="12" r="4" fill="currentColor" stroke="none"/>', star: '<path d="M12 4l2.4 5 5.4.6-4 3.7 1.1 5.4L12 16l-4.9 2.7 1.1-5.4-4-3.7 5.4-.6z"/>', link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7L12 6.3M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
};
/* emoji and symbol glyphs in labels become the matching line icon, wherever they are drawn (one family, no colour emoji) */
const GLYPH = { '＋': 'plus', '📄': 'doc', '✕': 'x', '⚠': 'warn', '✓': 'check', '🔒': 'lock', '⇪': 'upload', '📁': 'folder', '⇆': 'compare', '⇄': 'swap',
  '⚡': 'bolt', '↗': 'link', '🖨': 'print', '🔍': 'search', '📦': 'box', '📎': 'clip', '☆': 'star', '⇔': 'cols', '🧹': 'broom', '🔑': 'key', '📌': 'pin',
  '👥': 'users', '👍': 'check', '⟳': 'refresh', '⇕': 'rows', '✎': 'edit' };
const GLYPH_RE = new RegExp('(' + Object.keys(GLYPH).join('|') + ')\\uFE0F?\\s?', 'u');
function iconBefore(t) {
  let p = t.previousSibling;
  while (p && p.nodeType === 3 && !p.nodeValue.trim()) p = p.previousSibling;
  return !!(p && p.nodeType === 1 && (p.matches('svg.ic, .glyph') || (p.matches('span') && p.querySelector(':scope > svg.ic') && !p.textContent.trim())));
}
function iconize(root) {
  if (!root || root.nodeType !== 1 || root.closest('textarea,select,option,script,style,input,[contenteditable],.noico')) return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, { acceptNode: n => GLYPH_RE.test(n.nodeValue) && !n.parentElement.closest('textarea,select,option,script,style,.noico') ? 1 : 3 });
  const hits = []; let n; while ((n = w.nextNode())) hits.push(n);
  hits.forEach(t => {
    const frag = document.createDocumentFragment(); let rest = t.nodeValue, m;
    while ((m = GLYPH_RE.exec(rest))) {
      if (m.index) frag.appendChild(document.createTextNode(rest.slice(0, m.index)));
      // a label that already starts with a drawn icon keeps just that one (no "+ +" when code adds the icon and the text has ＋ too)
      if (!m.index && !frag.childNodes.length && iconBefore(t)) { rest = rest.slice(m[0].length); continue; }
      const sp = document.createElement('span'); sp.className = 'glyph'; sp.setAttribute('aria-hidden', 'true'); sp.innerHTML = icon(GLYPH[m[1]]);
      frag.appendChild(sp); rest = rest.slice(m.index + m[0].length);
    }
    if (rest) frag.appendChild(document.createTextNode(rest));
    t.replaceWith(frag);
  });
}
/* wording (v2.11 decision): buttons and field labels in sentence case ("Record payment", "Customer / company
   name"); page titles, card headings, report names, navigation and data (statuses, names) keep their own case.
   Only the label's own text is changed - never what someone typed or a value from the main PC. */
const KEEPCASE = new Set(['Apex', 'Excel', 'Word', 'Windows', 'OneDrive', 'Google', 'VijethaArc', 'Synergies', 'India', 'Indian',
  'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December', 'Admin', 'Approver', 'Viewer', 'Roboto', 'Tally', 'Make', 'Model'].map(w => w.toLowerCase()));
const PROPER_FORM = { make: 'make', model: 'model' };
function sentence(t, first) {
  return t.replace(/[A-Za-z][A-Za-z'’]*/g, (w, i) => {
    const start = first && !t.slice(0, i).trim().replace(/[^A-Za-z0-9]/g, '');
    const after = /[.:?!]\s*$/.test(t.slice(0, i));
    if (start || after) return w;
    if (!/^[A-Z][a-z'’]+$/.test(w)) return w;                 // GST, PDF, OneDrive, e-mail: left alone
    const lw = w.toLowerCase();
    if (KEEPCASE.has(lw)) return PROPER_FORM[lw] || w;
    return lw;
  });
}
const SENT_SKIP = '#rail,.p2pstep,#navPanel,#navFly,.pills,.catmenu,.catbtn,.modhead,.modlinks,h1,h2,h3,h4,h5,.pvh,.chip,.qcard,.sitile,.ck-l,.popmenu,table,.kpi,.hkpi,.repbtn,.fchip,#openDocsMenu,.ueroles,.noico,.keepcase,select,option,.code,.attnchip,.tsteps,.namemenu .nmhead,.sicard h1,.brand';
function sentenceize(root) {
  if (!root || root.nodeType !== 1) return;
  const els = root.matches && root.matches('button,label,.btn') ? [root, ...root.querySelectorAll('button,label,.btn')] : [...root.querySelectorAll('button,label,.btn')];
  els.forEach(el => {
    const skip = el.closest(SENT_SKIP);          // a button beside a card's heading is still a button
    if (skip && !(/^H[1-5]$/.test(skip.tagName) && el.matches('button,.btn') && el !== skip)) return;
    let first = true;
    el.childNodes.forEach(n => {
      if (n.nodeType === 1 && n.tagName === 'SPAN' && !n.matches('.hint,.ferr,.muted,.code,.chip,.keepcase,.pt,.fsmm,.av,.lbl-keep') && !n.querySelector('input,select,textarea')) {
        n.childNodes.forEach(m => { if (m.nodeType === 3 && m.nodeValue.trim()) { const v = sentence(m.nodeValue, first); if (v !== m.nodeValue) m.nodeValue = v; first = false; } });
        if (n.textContent.trim()) first = false; return;
      }
      if (n.nodeType !== 3 || !n.nodeValue.trim()) { if (n.nodeType === 1 && n.textContent.trim()) first = false; return; }
      const v = sentence(n.nodeValue, first); if (v !== n.nodeValue) n.nodeValue = v; first = false;
    });
  });
}
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(x => { if (x.nodeType === 1) { iconize(x); sentenceize(x); } else if (x.nodeType === 3 && x.parentElement) { const pe = x.parentElement; iconize(pe); if (!pe.closest('h1,h2,h3,h4,.pvh,.modhead,thead')) sentenceize(pe.closest('button,label,.btn') || pe); } })))
  .observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener('DOMContentLoaded', () => iconize(document.body));
const icon = (k, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${IC[k] || ''}</svg>`;

/* ------------------------------------------------------------------ menus */
const MENU = { el: null, back: null, t: 0 };
function closeMenu(refocus = true) {
  if (!MENU.el) return;
  MENU.el.remove(); MENU.el = null;
  if (refocus && MENU.back && document.contains(MENU.back)) MENU.back.focus();
  if (MENU.back) MENU.back.setAttribute('aria-expanded', 'false');
  MENU.back = null;
}
/* items: [{label, icon, act, danger, disabled, hint, checked}] and '-' for a divider. at: an element (menu below it) or {x, y}. */
function popMenu(at, items, opts = {}) {
  closeMenu(false);
  items = items.filter(Boolean);
  while (items[0] === '-') items.shift();
  while (items.at(-1) === '-') items.pop();
  items = items.filter((x, i) => !(x === '-' && items[i - 1] === '-'));
  if (!items.length) return;
  const m = document.createElement('div');
  m.className = 'popmenu' + (opts.cls ? ' ' + opts.cls : ''); m.setAttribute('role', 'menu');
  m.innerHTML = items.map((x, i) => x === '-' ? '<div class="sep" role="separator"></div>'
    : `<button role="menuitem${x.checked !== undefined ? 'radio' : ''}" data-i="${i}" class="${x.danger ? 'danger' : ''}${x.checked ? ' on' : ''}" ${x.disabled ? 'disabled' : ''}
        ${x.checked !== undefined ? `aria-checked="${!!x.checked}"` : ''}>${x.icon ? icon(x.icon) : x.checked !== undefined ? icon(x.checked ? 'check' : 'dot', x.checked ? '' : 'blank') : '<span class="ic"></span>'}
        <span class="l">${esc(x.label)}${x.hint ? `<span class="h">${esc(x.hint)}</span>` : ''}</span>${x.key ? `<kbd>${esc(x.key)}</kbd>` : ''}</button>`).join('');
  document.body.appendChild(m);
  const r = at instanceof Element ? at.getBoundingClientRect() : { left: at.x, right: at.x, top: at.y, bottom: at.y };
  const W = m.offsetWidth, H = m.offsetHeight;
  let x = opts.alignRight ? r.right - W : r.left, y = r.bottom + 4;
  if (x + W > innerWidth - 8) x = innerWidth - W - 8;
  if (y + H > innerHeight - 8) y = Math.max(8, r.top - H - 4);
  Object.assign(m.style, { left: Math.max(8, x) + 'px', top: y + 'px' });
  MENU.el = m; MENU.t = Date.now(); MENU.back = at instanceof Element ? at : document.activeElement;
  if (at instanceof Element) at.setAttribute('aria-expanded', 'true');
  m.addEventListener('click', e => {
    const b = e.target.closest('[data-i]'); if (!b || b.disabled) return;
    const it = items[+b.dataset.i]; closeMenu(); it.act && it.act();
  });
  m.addEventListener('keydown', e => {
    const bs = $$('button:not([disabled])', m), i = bs.indexOf(document.activeElement);
    if (e.key === 'ArrowDown') { e.preventDefault(); bs[(i + 1) % bs.length].focus(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); bs[(i - 1 + bs.length) % bs.length].focus(); }
    else if (e.key === 'Home') { e.preventDefault(); bs[0].focus(); }
    else if (e.key === 'End') { e.preventDefault(); bs.at(-1).focus(); }
    else if (e.key === 'Escape' || e.key === 'Tab') { e.preventDefault(); closeMenu(); }
  });
  const first = m.querySelector('button.on:not([disabled])') || m.querySelector('button:not([disabled])');
  if (first) first.focus({ preventScroll: true });
}
document.addEventListener('mousedown', e => { if (MENU.el && !MENU.el.contains(e.target) && e.target !== MENU.back && !(MENU.back && MENU.back.contains(e.target))) closeMenu(false); }, true);
window.addEventListener('resize', () => closeMenu(false));
document.addEventListener('scroll', e => { if (MENU.el && !MENU.el.contains(e.target) && Date.now() - MENU.t > 400) closeMenu(false); }, true);   // not the scroll its own opening caused

/* ------------------------------------------------------------------ undo */
let _undoT = 0;
function undoToast(msg, undo, ms = 6000) {
  $$('.toast.undo').forEach(t => t.remove());
  clearTimeout(_undoT);
  const t = document.createElement('div');
  t.className = 'toast undo'; t.setAttribute('role', 'status'); t.setAttribute('aria-live', 'polite');
  t.innerHTML = `<span>${esc(msg)}</span><button class="undobtn">${icon('undo')} Undo</button>`;
  document.body.appendChild(t);
  const done = () => { t.remove(); document.removeEventListener('keydown', key); };
  const key = e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !e.target.closest('input,textarea')) { e.preventDefault(); go(); } };
  const go = () => { done(); clearTimeout(_undoT); undo(); };
  t.querySelector('.undobtn').onclick = go;
  document.addEventListener('keydown', key);
  _undoT = setTimeout(done, ms);
}

/* ------------------------------------------------------------------ document toolbars */
/* For each toolbar: which button is the main one (first visible wins), which is Print Preview, and the More menu's
   groups in order. Buttons keep their own handlers and their own show / hide rules; they only move into the menu. */
const BAR_SPEC = [
  { bar: '#view-editor', main: ['edIssue', 'edSave'], tonal: ['edPdf'], keep: ['edSave'],
    groups: [['edConvert', 'edToPo', 'edToInv', 'edToCn', 'edPay', 'edOrderView', 'edCompare'], ['edMail', 'edFollow', 'edRevise', 'edDuplicate', 'edAmend', 'edParts'], ['edCancel']] },
  { bar: '#view-orderview', main: [], tonal: ['ovPdf'], groups: [['ovCompare', 'ovPoUp'], ['ovAmend']] },
  { bar: '#view-raedit', main: ['raIssue', 'raSave'], tonal: ['raPreview'], keep: ['raSave'], groups: [['raToCn', 'raPay', 'raParts'], ['raCancel']] },
  { bar: '#view-rcedit', main: ['rcSave'], tonal: ['rcPdf'], groups: [[], ['rcCancel']] },
];
const BAR_ICON = { edConvert: 'arrow', edToPo: 'arrow', edToInv: 'arrow', edToCn: 'doc', edPay: 'rupee', edOrderView: 'doc', edCompare: 'compare',
  edRevise: 'edit', edDuplicate: 'copy', edAmend: 'edit', edCancel: 'x', ovCompare: 'compare', ovPoUp: 'upload', ovAmend: 'edit',
  edMail: 'mail', edParts: 'doc', raParts: 'doc', edFollow: 'calendar', raToCn: 'doc', raPay: 'rupee', raCancel: 'x', rcCancel: 'x' };
const shown = el => el && !['hidden', 'noperm', 'kind-off'].some(c => el.classList.contains(c)) && el.style.display !== 'none';
function organiseToolbars() {
  for (const sp of BAR_SPEC) {
    const bar = $(sp.bar + ' .edbar'); if (!bar || bar.dataset.org) continue;
    bar.dataset.org = '1';
    sp.home = bar.parentElement;
    const more = document.createElement('button');
    more.className = 'btn morebtn'; more.type = 'button'; more.setAttribute('aria-haspopup', 'menu'); more.setAttribute('aria-expanded', 'false');
    more.innerHTML = `More ${icon('chev')}`;
    const tray = document.createElement('div'); tray.className = 'moretray hidden';
    sp.groups.flat().forEach(id => { const b = $('#' + id); if (b) tray.appendChild(b); });
    const tonal = $('#' + sp.tonal[0]);
    bar.insertBefore(more, tonal || null);
    bar.appendChild(tray);
    const mains = sp.main.map(id => $('#' + id)).filter(Boolean);
    [...mains].reverse().forEach(b => bar.appendChild(b));        // the main button ends up right-most
    more.onclick = () => popMenu(more, sp.groups.flatMap((g, gi) => [gi ? '-' : null,
      ...g.map(id => $('#' + id)).filter(shown).map(b => ({ label: b.textContent.replace(/^[^\p{L}₹]+/u, '').replace(/^₹\s*/, '').trim(), icon: BAR_ICON[b.id], hint: b.title || '',
        danger: b.classList.contains('danger-ghost'), act: () => b.click() }))]), { alignRight: true, cls: 'moremenu' });
    sp.more = more; sp.mains = mains;
    $$('.btn', bar).forEach(b => {                    // label text in a span: narrow windows show the icon only
      if (b.querySelector('.lbl')) return;
      const txt = sentence(b.textContent.trim().replace(/^[^\p{L}\p{N}]+/u, ''), true); if (!b.getAttribute('aria-label')) b.setAttribute('aria-label', txt);
      if (!b.title) b.title = txt;
      b.childNodes.forEach(n => { if (n.nodeType === 3 && n.nodeValue.trim()) { const sp = document.createElement('span'); sp.className = 'lbl'; sp.textContent = n.nodeValue; n.replaceWith(sp); } });
    });
  }
  refreshToolbars();
}
function refreshToolbars() {
  for (const sp of BAR_SPEC) {
    if (!sp.more) continue;
    sp.more.classList.toggle('hidden', !sp.groups.flat().some(id => shown($('#' + id))));
    const main = sp.mains.find(shown);
    sp.mains.forEach(b => {
      b.classList.toggle('primary', b === main);
      // a second candidate stays visible as an ordinary button (Save beside Issue); otherwise hide it
      b.classList.toggle('hidden-by-bar', b !== main && !(sp.keep || []).includes(b.id));
    });
  }
  // status is shown once: the chip; for quotations it is a button that changes the status
  const sel = $('#edStatus'), chip = $('#edStatusChip');
  if (sel && chip) {
    const can = S.kind === 'quote' && !sel.classList.contains('hidden') && !sel.classList.contains('noperm') && !document.body.classList.contains('ro-edit');
    chip.classList.toggle('chipbtn', can);
    if (can) { chip.setAttribute('role', 'button'); chip.tabIndex = 0; chip.title = 'Change status'; chip.setAttribute('aria-haspopup', 'menu'); }
    else { chip.removeAttribute('role'); chip.removeAttribute('tabindex'); chip.title = ''; chip.removeAttribute('aria-haspopup'); }
  }
}
function statusMenu() {
  const sel = $('#edStatus'), chip = $('#edStatusChip');
  if (!chip.classList.contains('chipbtn')) return;
  popMenu(chip, [...sel.options].map(o => ({ label: o.value, checked: o.value === sel.value,
    act: () => { sel.value = o.value; sel.dispatchEvent(new Event('change')); } })));
}
document.addEventListener('click', e => { if (e.target.closest('#edStatusChip')) statusMenu(); });
document.addEventListener('keydown', e => { if (e.target.id === 'edStatusChip' && (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown')) { e.preventDefault(); statusMenu(); } });

/* the open document's toolbar sits in the page head, beside the category button (the head is redrawn on every change
   of page, so the toolbars are kept by reference and put back in their own view when another page shows) */
const EDBARS = [];
onHook('nav:rendered', () => {
  if (!EDBARS.length) $$('.view > .edbar').forEach(b => EDBARS.push({ bar: b, home: b.parentElement }));
  const v = $('#view-' + S.view), cur = EDBARS.find(x => x.home === v);
  EDBARS.forEach(x => { if (x !== cur && x.bar.parentElement !== x.home) x.home.prepend(x.bar); });
  $('#subnav').classList.toggle('docmode', !!cur);
  if (cur) {
    ['.pills', '.favbtn'].forEach(q => { const el = $('#subnav ' + q); if (el) el.remove(); });
    const cat = $('#subnav .catpick');
    if (cat) cat.after(cur.bar); else $('#subnav').prepend(cur.bar);
  }
  refreshToolbars();
  const ab = $('.appbar'); if (ab) document.documentElement.style.setProperty('--apph', ab.offsetHeight + 'px');
});
let _tbT = 0;
new MutationObserver(() => { if (_tbT) return; _tbT = requestAnimationFrame(() => { _tbT = 0; refreshToolbars(); }); })
  .observe(document.body, { attributes: true, attributeFilter: ['class'], subtree: true });
organiseToolbars();
iconize(document.body);
sentenceize(document.body);

/* ------------------------------------------------------------------ one searchable card picker for every "from which …?" question
   rows: the documents; show(r) -> {no, chips, party, sub, amt, date}; chips: quick filters [{label, test}] */
async function cardPicker({ title, ok, rows, show, chips = [], note = '' }) {
  if (!rows.length) return null;
  let pick = null, chip = -1;
  const card = r => { const v = show(r); return `<label class="qcard" data-qid="${esc(r.id)}"><input type="radio" name="pq" value="${esc(r.id)}">
      <div class="qc-main"><div class="qc-top"><b class="code">${esc(v.no || '(no number)')}</b>${(v.chips || []).join('')}</div>
        <div class="qc-cust">${esc(v.party || '')}</div><div class="qc-sub">${esc(v.sub || '')}</div></div>
      <div class="qc-side"><div class="qc-amt">${v.amt != null ? '₹ ' + money(v.amt) : ''}</div><div class="small muted">${v.date ? dfmt(v.date) : ''}</div></div></label>`; };
  const body = `<div class="qpick"><input type="search" id="pqSearch" placeholder="Search number, party, reference" autocomplete="off">
      ${chips.length ? `<div class="pqchips">${['All', ...chips.map(c => c.label)].map((l, i) => `<button type="button" class="fchip${i === 0 ? ' on' : ''}" data-chip="${i - 1}">${esc(l)}</button>`).join('')}</div>` : ''}
      ${note ? `<div class="small muted" style="margin:6px 2px 4px">${note}</div>` : ''}
      <div class="qlist" id="pqList" role="radiogroup" aria-label="${esc(title)}"></div></div>`;
  const p = dialog(title, body, [{ label: 'Cancel', value: null }, { label: ok, cls: 'primary', value: 'ok' }], { wide: true });
  const lst = $('#pqList');
  const draw = () => {
    const q = $('#pqSearch').value.trim().toLowerCase();
    const vis = rows.filter(r => (chip < 0 || chips[chip].test(r)) && (!q || JSON.stringify(show(r)).toLowerCase().includes(q))).slice(0, 300);
    lst.innerHTML = vis.map(card).join('') || '<div class="empty">No matches found.</div>';
    if (!vis.some(r => r.id === pick)) pick = vis.length === 1 ? vis[0].id : null;
    $$('.qcard', lst).forEach(c => { const on = c.dataset.qid === pick; c.classList.toggle('on', on); c.querySelector('input').checked = on; });
  };
  lst.addEventListener('change', e => { pick = e.target.value; $$('.qcard', lst).forEach(c => c.classList.toggle('on', c.dataset.qid === pick)); });
  lst.addEventListener('dblclick', e => { const c = e.target.closest('.qcard'); if (c) { pick = c.dataset.qid; $('#dlgFoot .btn.primary').click(); } });
  $('#pqSearch').addEventListener('input', draw);
  $('#pqSearch').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (pick) $('#dlgFoot .btn.primary').click(); } if (e.key === 'ArrowDown') { e.preventDefault(); const f = lst.querySelector('input'); if (f) f.focus(); } });
  const cb = $('.pqchips'); if (cb) cb.addEventListener('click', e => { const b = e.target.closest('[data-chip]'); if (!b) return; chip = +b.dataset.chip; $$('.fchip', cb).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  draw(); setTimeout(() => $('#pqSearch').focus(), 30);
  const v = await p;
  if (v === 'ok' && !pick) { toast('Select one first', true); return null; }
  return v === 'ok' ? pick : null;
}
