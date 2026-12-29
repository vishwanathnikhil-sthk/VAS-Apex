/* Registers (v2.10): the same behaviour on every list of documents.
   - click anywhere on a row (not on a link or button) to open it; Enter on the focused number does the same
   - only PDF and ⋯ stay on the row (they show when the row is pointed at); every other row action is in the ⋯ menu
   - the status of a quotation is a pill that opens a small menu, not a drop-down
   - one-click filter chips above the table (statuses, plus "Expiring in 7 Days" for quotations)
   The existing click handlers of each register do the work: this file only arranges and forwards. */
const REGS = [
  { t: '#regTable', a: 'act', open: 'open', keep: ['pdf', 'more'], status: '#fStatus', bar: '#fSearch' },
  { t: '#bTable', a: 'bact', open: 'open', keep: ['pdf', 'more'], status: '#bStatus', bar: '#bSearch' },
  { t: '#vqTable', a: 'vact', open: 'open', keep: ['more'], status: '#vqStatus', bar: '#vqSearch' },
  { t: '#poTable', a: 'pact', open: 'open', keep: ['pdf', 'more'], status: '#poStatus', bar: '#poSearch' },
  { t: '#oTable', a: 'oact', open: 'view', keep: ['pdf', 'more'], status: '#oStatus', bar: '#oSearch' },
];
const REG_LABEL = { revise: 'Revise', dup: 'Duplicate', toso: 'Create Sales Order', so: 'Open Sales Order', topo: 'Create Vendor PO', edit: 'Edit Order' };
const REG_ICON = { revise: 'edit', dup: 'copy', toso: 'arrow', so: 'doc', topo: 'arrow', edit: 'edit', open: 'doc', view: 'doc' };

function decorateRegister(R) {
  const tb = $(R.t + ' tbody'); if (!tb) return;
  $$('tr[data-id]', tb).forEach(tr => {
    if (tr.dataset.deco) return; tr.dataset.deco = '1';
    tr.classList.add('rowlink');
    $$(`[data-${R.a}]`, tr).forEach(el => {
      const k = el.dataset[R.a];
      if (el.tagName === 'BUTTON' && !R.keep.includes(k)) el.classList.add('inmenu');
      if (k === 'more') { el.innerHTML = icon('more'); el.classList.add('rowmore2'); el.setAttribute('aria-haspopup', 'menu'); el.setAttribute('aria-label', 'Actions'); }
      if (k === 'pdf') el.classList.add('hoverbtn');
    });
    // the number opens the row from the keyboard too
    const num = tr.querySelector(`.qno, [data-${R.a}="${R.open}"]:not(button)`) || tr.querySelector('td');
    if (num && !num.matches('button,a,input,select')) { num.tabIndex = 0; num.setAttribute('role', 'link'); num.classList.add('rowkey'); }
    // quotation status: a pill instead of a drop-down (the drop-down stays, hidden, so the old handler still runs)
    const sel = tr.querySelector('select[data-act="status"]');
    if (sel && !sel.dataset.pill) {
      sel.dataset.pill = '1'; sel.classList.add('hidden');
      const pill = document.createElement('button');
      pill.type = 'button'; pill.className = 'chip chipbtn ' + stCls(sel.value); pill.textContent = sel.value;
      pill.setAttribute('aria-haspopup', 'menu');
      const row = (S.rows || []).find(r => r.id === tr.dataset.id);
      pill.title = row && row.status_by ? `Changed by ${row.status_by} on ${dfmt(row.status_at.slice(0, 10))} ${row.status_at.slice(11, 16)} · click to change` : 'Click to change the status';
      pill.onclick = () => popMenu(pill, [...sel.options].map(o => ({ label: o.value, checked: o.value === sel.value,
        act: () => { if (o.value === sel.value) return; sel.value = o.value; sel.dispatchEvent(new Event('change', { bubbles: true })); } })));
      sel.after(pill);
      if (typeof can === 'function' && !can('quote', 'I')) pill.disabled = true;
    }
  });
}
['pointerdown', 'keydown'].forEach(n => document.addEventListener(n, () => { REGMORE = null; }, true));      // the next click or key is about something else
let REGMORE = null;          // set while a row's ⋯ is being answered, so its question appears as a menu at the ⋯
for (const R of REGS) {
  const tbl = $(R.t); if (!tbl) continue;
  new MutationObserver(() => decorateRegister(R)).observe(tbl.querySelector('tbody'), { childList: true });
  tbl.addEventListener('click', e => {
    const more = e.target.closest(`[data-${R.a}="more"]`);
    if (more) {
      const tr = more.closest('tr');
      REGMORE = { at: more, t: Date.now(), items: $$('.inmenu', tr).filter(b => b.dataset[R.a] !== R.open && !b.classList.contains('hidden'))
        .map(b => ({ label: REG_LABEL[b.dataset[R.a]] || b.textContent.trim(), icon: REG_ICON[b.dataset[R.a]], hint: b.title || '', act: () => b.click() })) };
      return;
    }
    if (e.target.closest('a,button,select,input,label,textarea,.chipbtn,[contenteditable]')) return;
    if (getSelection().toString()) return;                     // selecting text to copy is not a click to open
    const tr = e.target.closest('tbody tr[data-id]'); if (!tr) return;
    const o = tr.querySelector(`[data-${R.a}="${R.open}"]`); if (o) o.click();
  }, true);
  tbl.addEventListener('keydown', e => {
    if (e.key !== 'Enter' || !e.target.classList.contains('rowkey')) return;
    e.preventDefault(); const o = e.target.closest('tr').querySelector(`[data-${R.a}="${R.open}"]`); if (o) o.click();
  });
  decorateRegister(R);
}
/* the old ⋯ handlers ask "More actions…" in a dialog; while REGMORE is set that question becomes a menu at the ⋯,
   with the row's other actions (Revise, Duplicate, → SO …) on top */
const _dialog_reg = dialog;
dialog = function (title, body, btns, opts) {
  const m = REGMORE; REGMORE = null;
  if (!m || Date.now() - m.t > 3000 || !btns || btns[0].value !== null || String(body).length > 400 || /<(input|select|textarea|table)/i.test(body)) return _dialog_reg(title, body, btns, opts);
  return new Promise(res => {
    const rest = btns.slice(1);
    const items = [...m.items, m.items.length && rest.length ? '-' : null,
      ...rest.filter(b => !/danger/.test(b.cls || '')).map(b => ({ label: b.label, act: () => end(b.value) })),
      rest.some(b => /danger/.test(b.cls || '')) ? '-' : null,
      ...rest.filter(b => /danger/.test(b.cls || '')).map(b => ({ label: b.label, icon: 'trash', danger: true, act: () => end(b.value) }))];
    popMenu(m.at, items, { alignRight: true });
    // closing the menu without a choice answers "Close"
    const watch = setInterval(() => { if (!MENU.el) end(null); }, 150);
    function end(v) { clearInterval(watch); setTimeout(() => res(v), 0); }
  });
};

/* ---------------------------------------------------------------- one-click filter chips */
const CHIP_EXTRA = { '#regTable': [{ label: 'Expiring in 7 Days', key: 'expiring' }] };
const REGF = { expiring: false };
const _filteredRows_reg = filteredRows;
filteredRows = function () {
  const rows = _filteredRows_reg();
  if (!REGF.expiring) return rows;
  const today = todayISO(), soon = addDays(today, 7);
  return rows.filter(r => ['Sent', 'Under Negotiation', 'On Hold'].includes(r.status) && r.valid_until && r.valid_until >= today && r.valid_until <= soon);
};
function drawChips(R) {
  const sel = $(R.status); if (!sel || !sel.options.length) return;
  let box = $(R.t).closest('.card').querySelector('.fchips');
  if (!box) { box = document.createElement('div'); box.className = 'fchips'; box.setAttribute('role', 'toolbar'); box.setAttribute('aria-label', 'Quick filters'); sel.closest('.row').after(box); }
  const opts = [...sel.options].filter(o => o.value);
  const extra = CHIP_EXTRA[R.t] || [];
  const anyExtra = extra.some(x => REGF[x.key]);
  const sig = opts.map(o => o.value).join('|') + '#' + sel.value + '#' + anyExtra;
  if (box.dataset.sig === sig) return; box.dataset.sig = sig;
  box.innerHTML = `<button type="button" class="fchip${!sel.value && !anyExtra ? ' on' : ''}" data-v="">All</button>` +
    opts.map(o => `<button type="button" class="fchip${sel.value === o.value && !anyExtra ? ' on' : ''}" data-v="${esc(o.value)}">${esc(o.textContent)}</button>`).join('') +
    extra.map(x => `<button type="button" class="fchip${REGF[x.key] ? ' on' : ''}" data-x="${x.key}">${esc(x.label)}</button>`).join('');
  box.onclick = e => {
    const b = e.target.closest('.fchip'); if (!b) return;
    extra.forEach(x => { REGF[x.key] = b.dataset.x === x.key; });
    sel.value = b.dataset.x ? '' : b.dataset.v;
    REGF._chip = true;
    sel.dispatchEvent(new Event('input', { bubbles: true })); sel.dispatchEvent(new Event('change', { bubbles: true }));
    REGF._chip = false;
    box.dataset.sig = ''; drawChips(R);
  };
}
for (const R of REGS) {
  const sel = $(R.status); if (!sel) continue;
  new MutationObserver(() => drawChips(R)).observe(sel, { childList: true });
  sel.addEventListener('change', () => { if (!REGF._chip) (CHIP_EXTRA[R.t] || []).forEach(x => { REGF[x.key] = false; }); drawChips(R); });
  drawChips(R);
}
