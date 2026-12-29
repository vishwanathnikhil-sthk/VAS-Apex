/* Command search (Ctrl+K, or the search box in the title bar): one place to jump to a page, open a document or
   customer by number or name, or start an action. Pages and actions are matched here; documents and parties come
   from the main PC (search_all), limited to what the signed-in role may open. Arrow keys, Enter, Esc. */
const CK = { items: [], at: 0, seq: 0, back: null };
const CK_ACTIONS = [
  { label: 'New quotation', need: 'quote:E', icon: 'plus', on: 'register', go: async () => { await goTab('register'); newQuote(); } },
  { label: 'New sales order', need: 'so:E', icon: 'plus', on: 'orders', go: async () => { await goTab('orders'); $('#oNew').click(); } },
  { label: 'New vendor RFQ', need: 'vq:E', icon: 'plus', on: 'vqs', go: async () => { await goTab('vqs'); $('#vqNew').click(); } },
  { label: 'New vendor PO', need: 'po:E', icon: 'plus', on: 'pos', go: async () => { await goTab('pos'); $('#poNew').click(); } },
  { label: 'New tax invoice from a sales order', need: 'invoice:E', icon: 'plus', on: 'bills:invoice', go: async () => { await goTab('bills:invoice'); const b = $('#bNewBtns [data-bnew="so"]'); if (b) b.click(); } },
  { label: 'Record a customer receipt', need: 'receipt:E', icon: 'rupee', on: 'bills:receipt', go: async () => { await goTab('bills:receipt'); const b = $('#bNewBtns [data-bnew]'); if (b) b.click(); } },
  { label: 'New letter', need: 'letter:E', icon: 'plus', on: 'letters', go: async () => { await goTab('letters'); $('#ltNew').click(); } },
  { label: 'Sign out', icon: 'switch', go: () => switchUser() },
  { label: 'Change my password', icon: 'key', go: () => changeMyPin() },
  { label: 'Users', need: 'admin', icon: 'users', go: () => goTab('apex:/users') },
];
const OPENER = {
  quote: id => openQuote(id), order: id => openOrderView(id),
  vendor_quote: id => openVendor('vq', id), vendor_po: id => openVendor('po', id),
  proforma: id => openBill('pi', id), invoice: id => openBill('inv', id), credit_note: id => openBill('cn', id),
  ra_bill: id => openRa(id), receipt: id => openRc(id),
  m_customer: () => goTab('masters:customer'), m_vendor: () => goTab('masters:vendor'),
};
function openCmdk() {
  CK.back = document.activeElement;
  $('#cmdk').classList.remove('hidden'); $('#cmdkIn').value = ''; ckRender([]);
  setTimeout(() => $('#cmdkIn').focus(), 0);
}
function closeCmdk() { $('#cmdk').classList.add('hidden'); if (CK.back && document.contains(CK.back)) CK.back.focus(); }
const ckMatch = (q, txt) => q.split(/\s+/).every(w => txt.toLowerCase().includes(w));
function ckLocal(q) {
  q = q.trim().toLowerCase();
  const acts = CK_ACTIONS.filter(a => (!a.need || needOk(a.need)) && (!q || ckMatch(q, a.label))).map(a => ({ group: 'Actions', label: a.label, icon: a.icon, go: a.go }));
  const pages = q ? allPages().filter(p => !PAGE_PARENT[p.tab]).map(p => ({ ...p, score: pageScore(q, p.tab, p.label) }))
    .filter(p => p.score).sort((a, b) => b.score - a.score).slice(0, 8)
    .map(p => ({ group: 'Pages', label: p.label, sub: pagePlace(p.tab), icon: 'arrow', go: () => goPage(p.tab) })) : [];
  const recent = !q ? (store.get('recent', []) || []).filter(t => pageLabel(t) && tabOk(t) && !PAGE_PARENT[t]).slice(0, 5).map(t => ({ group: 'Recent pages', label: pageLabel(t), icon: 'refresh', go: () => goPage(t) })) : [];
  return q ? [...pages, ...acts.slice(0, 4)] : [...recent, ...acts];
}
function ckRender(docs) {
  const q = $('#cmdkIn').value;
  const docItems = docs.map(d => ({ group: 'Documents', label: d.no ? `${d.label} ${d.no}` : `${d.label}: ${d.party}`, sub: [d.no ? d.party : '', d.sub, d.date ? dfmt(d.date) : '', d.status].filter(Boolean).join(' · '),
    icon: d.kind.startsWith('m_') ? 'users' : 'doc', code: !!d.no, go: () => OPENER[d.kind] && OPENER[d.kind](d.id) }));
  CK.items = [...docItems, ...ckLocal(q)];
  if (q.trim() && !docItems.length) CK.items = ckLocal(q);
  CK.at = Math.min(CK.at, Math.max(0, CK.items.length - 1));
  let g = '';
  $('#cmdkList').innerHTML = CK.items.map((it, i) => {
    const head = it.group !== g ? `<div class="ck-g" role="presentation">${esc(it.group)}</div>` : ''; g = it.group;
    return `${head}<div class="ck-i${i === CK.at ? ' on' : ''}" role="option" id="ck${i}" aria-selected="${i === CK.at}" data-i="${i}">${icon(it.icon || 'arrow')}<span class="ck-l"><span class="${it.code ? 'code' : ''}">${esc(it.label)}</span>${it.sub ? `<span class="ck-s">${esc(it.sub)}</span>` : ''}</span></div>`;
  }).join('') || `<div class="ck-none">No match for “${esc(q)}”.</div>`;
  $('#cmdkIn').setAttribute('aria-activedescendant', CK.items.length ? 'ck' + CK.at : '');
}
const ckSearch = debounce(async (q, seq) => {
  let docs = [];
  if (q.trim().length >= 2) { try { docs = await call('search_all', q, 10); } catch (e) { uiErr(e, 'cmdk.ckRender'); docs = []; } }
  if (seq === CK.seq && !$('#cmdk').classList.contains('hidden')) ckRender(docs);
}, 200);
$('#cmdkIn').addEventListener('input', () => { CK.at = 0; ckRender([]); CK.seq++; ckSearch($('#cmdkIn').value, CK.seq); });
async function ckGo(i) {
  const it = CK.items[i]; if (!it) return;
  closeCmdk();
  if (typeof leaveAnyEditorOk === 'function' && /Documents/.test(it.group) && !(await leaveAnyEditorOk())) return;
  it.go();
}
$('#cmdkIn').addEventListener('keydown', e => {
  const n = CK.items.length;
  if (e.key === 'ArrowDown') { e.preventDefault(); if (n) { CK.at = (CK.at + 1) % n; ckMove(); } }
  else if (e.key === 'ArrowUp') { e.preventDefault(); if (n) { CK.at = (CK.at - 1 + n) % n; ckMove(); } }
  else if (e.key === 'Enter') { e.preventDefault(); ckGo(CK.at); }
  else if (e.key === 'Escape') { e.preventDefault(); closeCmdk(); }
  else if (e.key === 'Tab') e.preventDefault();                       // focus stays in the search
});
function ckMove() {
  $$('#cmdkList .ck-i').forEach((x, i) => { x.classList.toggle('on', i === CK.at); x.setAttribute('aria-selected', i === CK.at); });
  $('#cmdkIn').setAttribute('aria-activedescendant', 'ck' + CK.at);
  const el = $('#ck' + CK.at); if (el) el.scrollIntoView({ block: 'nearest' });
}
$('#cmdkList').addEventListener('click', e => { const it = e.target.closest('[data-i]'); if (it) ckGo(+it.dataset.i); });
$('#cmdkList').addEventListener('mousemove', e => { const it = e.target.closest('[data-i]'); if (it && +it.dataset.i !== CK.at) { CK.at = +it.dataset.i; ckMove(); } });
$('#cmdk').addEventListener('mousedown', e => { if (e.target.id === 'cmdk') closeCmdk(); });
$('#navSearchBtn').onclick = () => openCmdk();
