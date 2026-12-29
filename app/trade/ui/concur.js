/* "Being edited by" (v2.11): the document open in an editor is marked on the main PC while it is open
   (refreshed every minute). If a colleague already has it open, it opens read-only with a banner saying who and
   since when, and "Check again". Saving still warns if the file changed on disk since it was opened. */
const LK = { cur: null, other: null, t: 0 };
/* the other papers two people could open at once: [kind, area, the paper on screen] */
const LK_MORE = { dcedit: ['dc', 'so', () => V4.dc], miredit: ['mir', 'so', () => MI.d], grnedit: ['grn', 'po', () => V4.gr], dnedit: ['dn', 'vbill', () => V44.dn], vbedit: ['vbill', 'vbill', () => AP.vb], vpedit: ['vpay', 'vpay', () => AP.vp], project: ['costsheet', 'so', () => V44.pj && V44.pj.project] };
function lockWant() {
  if (S.view === 'editor' && S.q && S.q.id) return { kind: S.kind, id: S.q.id };
  if (S.view === 'raedit' && BL.ra && BL.ra.id) return { kind: 'ra', id: BL.ra.id };
  if (S.view === 'rcedit' && BL.rc && BL.rc.id) return { kind: 'rc', id: BL.rc.id };
  const x = LK_MORE[S.view], d = x && x[2](); if (d && d.id) return { kind: x[0], id: d.id };
  return null;
}
const lockKey = w => w ? w.kind + ':' + w.id : null;
const lockedOther = () => { const w = lockWant(); return !!(LK.other && w && LK.other.key === lockKey(w)); };
async function syncLock(force) {
  if (!me()) return;
  const w = lockWant(), key = lockKey(w);
  if (LK.cur && LK.cur.key !== key) { call('release_lock', LK.cur.kind, LK.cur.id).catch(() => { }); LK.cur = null; }
  if (!w) { LK.other = null; return; }
  if (!force && ((LK.cur && LK.cur.key === key) || (LK.other && LK.other.key === key))) return;
  const canEdit = typeof can !== 'function' || can(curArea(), 'E');
  if (!canEdit) { LK.other = null; return; }
  try {
    const r = await call('open_lock', w.kind, w.id);
    if (r.mine) { LK.cur = { ...w, key }; LK.other = null; } else LK.other = { ...r, key };
  } catch (e) { uiErr(e, 'concur.syncLock'); return; }
  applyPerms();
}
const syncLockSoon = () => { clearTimeout(LK.t); LK.t = setTimeout(() => syncLock(false), 250); };
setInterval(() => { if (LK.cur) call('open_lock', LK.cur.kind, LK.cur.id).catch(() => { }); else if (LK.other) syncLock(true); }, 60000);
function releaseLock() { if (LK.cur) { call('release_lock', LK.cur.kind, LK.cur.id).catch(() => { }); LK.cur = null; } LK.other = null; }
addEventListener('beforeunload', releaseLock);
onHook('nav:rendered', syncLockSoon);
document.addEventListener('click', e => { if (e.target.closest('#lkAgain')) { LK.other = null; syncLock(true); } });

/* status history: who changed the status and when, under the document's details (quotations and sales orders) */
function renderStatusHistory() {
  $$('.sthist').forEach(x => x.remove());
  const at = x => esc(dtfmt(x.at || ''));
  const where = S.view === 'editor' && S.q ? ['#edMeta', S.q] : S.view === 'raedit' && BL.ra ? ['#raMeta', BL.ra] : S.view === 'rcedit' && BL.rc ? ['#rcMeta', BL.rc] : null;
  if (!where) return;
  const m = $(where[0]), h = (where[1].status_history || []).slice().reverse();
  if (!m || !h.length) return;
  m.insertAdjacentHTML('beforeend', `<details id="stHist" class="sthist"><summary>Status <b>${esc(h[0].status)}</b> · changed by <b>${esc(h[0].by)}</b> ${at(h[0])}</summary>
    <ol>${h.map(x => `<li><b>${esc(x.status)}</b>${x.from ? ` <span class="muted">(was ${esc(x.from)})</span>` : ''} · ${esc(x.by)} · ${at(x)}${x.note ? `<div class="muted">${esc(x.note)}</div>` : ''}</li>`).join('')}</ol></details>`);
}
onHook('nav:rendered', renderStatusHistory);
$('#edSave').addEventListener('click', e => { if (lockedOther()) { e.preventDefault(); e.stopImmediatePropagation(); toast(`Read only: ${LK.other.by} has this document open`); } }, true);

/* bills, receipts: point at the status to see who changed it and when */
new MutationObserver(() => {
  $$('#bTable tbody tr[data-id]').forEach(tr => {
    const r = (BL.rows || []).find(x => x.id === tr.dataset.id); if (!r || !r.status_by) return;
    const chip = [...tr.querySelectorAll('.chip')].pop(); if (chip && !chip.title) chip.title = `Status ${r.status} · changed by ${r.status_by} on ${dtfmt(r.status_at)}`;
  });
}).observe($('#bTable tbody'), { childList: true });
