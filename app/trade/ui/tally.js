/* Bill step bar: tax invoices, RA bills and credit notes show where they are -
   1 Prepare · 2 Issue · 3 In the accounts · 4 Collected (credit notes stop at 3) - with what is still missing before issuing. */
const TS = {};
function tallyDoc() {
  if (S.view === 'editor' && S.q && (S.kind === 'inv' || S.kind === 'cn')) return { kind: S.kind, d: S.q, host: $('#view-editor') };
  if (S.view === 'raedit' && BL.ra) return { kind: 'ra', d: BL.ra, host: $('#view-raedit') };
  return null;
}
function tallyStage(k, d) {
  const st = d.status || 'Draft';
  if (st === 'Cancelled') return { cur: -1 };
  if (st === 'Draft') return { cur: d.id ? 1 : 0 };
  const rec = d._receivable;
  if (k !== 'cn' && rec && /^paid$/i.test(rec.pay_status || '')) return { cur: 4 };
  return { cur: k === 'cn' ? 3 : 2 };            // recorded: the next step is collecting the money
}
function tallyChecks(k, d) {
  const items = (d.items || d.lines || []).filter(i => i.type !== 'section');
  const c = [
    [!!d.id, 'Saved'],
    [!!((d.customer || {}).name || d.customer_name), 'Customer named'],
    [k === 'ra' || items.length > 0, 'At least one line'],
    [k === 'ra' || items.every(i => (i.hsn || '').trim()), 'HSN / SAC on every line'],
    [!((S.calc && S.calc.warnings) || []).length || k === 'ra', 'No warnings on the lines'],
  ];
  const g = ((d.customer || {}).gstin || '').trim();
  if (g) c.push([/^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(g.toUpperCase()), 'Customer GSTIN valid']);
  return c;
}
function renderTallySteps() {
  $$('.tsteps').forEach(x => { const t = tallyDoc(); if (!t || !t.host.contains(x)) x.remove(); });
  const t = tallyDoc(); if (!t) return;
  const { kind: k, d, host } = t, s = tallyStage(k, d);
  let box = host.querySelector(':scope > .tsteps');
  if (!box) { box = document.createElement('section'); box.className = 'tsteps'; box.setAttribute('aria-label', 'Progress of this bill'); host.prepend(box); }
  if (s.cur < 0) { box.innerHTML = `<div class="ts-cancel">${icon('x')} Cancelled${d.cancel_reason ? ': ' + esc(d.cancel_reason) : ''}</div>`; return; }
  const steps = ['Prepare', 'Issue', 'In the accounts', ...(k === 'cn' ? [] : ['Collected'])];
  const checks = tallyChecks(k, d), ready = checks.every(c => c[0]);
  const hint = [
    'Fill in the bill and save it.',
    ready ? 'Ready: verify it, then select Issue.' : 'Finish the items marked with a cross, then click Issue.',
    k === 'cn' ? 'Issued and posted to the accounts. No further action required.' : 'Issued and posted to the accounts. Record receipts as they are received.',
    'Issued and posted to the accounts. Record receipts as they are received.', 'Paid in full.'][Math.min(s.cur, 4)];
  box.innerHTML = `<ol class="ts-list">${steps.map((l, i) => {
      const state = i < s.cur || (s.cur === 4 && i === 3) ? 'done' : i === s.cur ? ('cur') : 'todo';
      return `<li class="ts ${state}"${i === s.cur ? ' aria-current="step"' : ''}><span class="ts-n">${state === 'done' ? icon('check') : i + 1}</span><span class="ts-l">${l}</span></li>`;
    }).join('')}</ol>
    <div class="ts-foot"><span class="ts-hint">${esc(hint)}</span>
      ${s.cur <= 1 ? `<span class="ts-checks">${checks.map(([ok, l]) => `<span class="ts-c ${ok ? 'ok' : 'no'}">${icon(ok ? 'check' : 'x')} ${esc(l)}</span>`).join('')}</span>` : ''}</div>`;
}
onHook('nav:rendered', renderTallySteps);
onHook('bill:header', renderTallySteps);
const _recalc_tally = recalc;
recalc = async function () { const r = await _recalc_tally(); renderTallySteps(); return r; };
