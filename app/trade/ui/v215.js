/* v2.15: Insights › Analytics - three dashboards (Sales, Billing & collections, Procurement) for a financial year
   and a company. Each shows four headline figures (with the change against the year before) and four charts; every
   chart has a hover tooltip and a Table view, and the figures open the report behind them. */
const AN = { tab: 'sales', data: null, fy: '', ent: '' };

function anDelta(k) {
  if (!k.prev || !Number(k.prev) || k.value === '') return '';
  const d = (Number(k.value) - Number(k.prev)) / Math.abs(Number(k.prev)) * 100;
  const up = d >= 0, good = up;                          // more quoted / booked / billed / received / bought is "up"
  return `<span class="an-d ${good ? 'up' : 'down'}" title="FY ${esc(AN.data.prev_fy)}: ${esc(vzMoney(k.prev, true))}">${up ? '▲' : '▼'} ${Math.abs(d).toFixed(0)}% vs ${esc(AN.data.prev_fy)}</span>`;
}
function anKpi(k) {
  const v = k.value === '' ? '—' : k.money ? vzMoney(k.value) : k.unit === '%' ? `${k.value}%` : Number(k.value).toLocaleString('en-IN');
  return `<div class="an-kpi${k.bad ? ' bad' : ''}"><div class="l">${esc(k.label)}</div><div class="v" title="${k.money && k.value !== '' ? esc(vzMoney(k.value, true)) : ''}">${esc(v)}</div>
    <div class="s">${anDelta(k)}${k.note ? `<span class="muted">${esc(k.note)}</span>` : ''}</div></div>`;
}
function anCard(id, wide) { return `<section class="card an-card${wide ? ' wide' : ''}" id="${id}"></section>`; }
const repGo = key => () => goPage('#rep:' + key);

function anRender() {
  const d = AN.data; if (!d) return;
  const avail = ['sales', 'collections', 'procurement'].filter(t => d[t]);
  $$('.an-tabs [data-an]').forEach(b => { b.hidden = !avail.includes(b.dataset.an); b.classList.toggle('on', b.dataset.an === AN.tab); b.setAttribute('aria-selected', String(b.dataset.an === AN.tab)); });
  if (!avail.includes(AN.tab)) AN.tab = avail[0];
  if (!AN.tab) { $('#anKpis').innerHTML = ''; $('#anGrid').innerHTML = '<div class="state first">Your role does not include any of these dashboards.</div>'; return; }
  const s = d[AN.tab], fyLabel = `FY ${d.fy}`;
  $('#anKpis').innerHTML = s.kpis.map(anKpi).join('');
  const yearOf = i => { const y = 2000 + Number(d.fy.slice(0, 2)) + (i >= 9 ? 1 : 0); return String(y); };
  if (AN.tab === 'sales') {
    $('#anGrid').innerHTML = anCard('anC1', true) + anCard('anC2') + anCard('anC3') + anCard('anC4') + anCard('anC5');
    vzColumns($('#anC1'), { title: 'Quoted and booked, by month', sub: `${fyLabel} · taxable value; quotations sent (not drafts), sales orders by order date`, cats: s.quoted_vs_ordered.cats, series: s.quoted_vs_ordered.series, money: true, year: yearOf, height: 260 });
    vzLine($('#anC2'), { title: 'Win rate', sub: 'Won ÷ (won + lost), by the month the quotation was made', cats: s.win_rate.cats, values: s.win_rate.values, unit: '%', name: 'Win rate' });
    vzBars($('#anC3'), { title: 'Open pipeline by status', sub: 'Value of quotations not yet decided; the count follows the dot', rows: s.pipeline.map(p => ({ label: p.label, value: p.value, count: p.count })), money: true, countLabel: 'quotations', labelHead: 'Status', valueHead: 'Value', onClick: () => goTab('register') });
    vzBars($('#anC4'), { title: 'Top customers by orders booked', sub: fyLabel, rows: s.top_customers, money: true, labelHead: 'Customer', valueHead: 'Orders (taxable)', empty: 'No sales orders in this year yet.', onClick: repGo('order_book') });
    vzBars($('#anC5'), { title: 'Reasons for lost quotations', sub: `${fyLabel} · number of quotations`, rows: s.lost_reasons, labelHead: 'Reason', valueHead: 'Quotations', empty: 'No lost quotations in this year.' });
  } else if (AN.tab === 'collections') {
    $('#anGrid').innerHTML = anCard('anC1', true) + anCard('anC2') + anCard('anC3') + anCard('anC4', true);
    vzColumns($('#anC1'), { title: 'Billed and received, by month', sub: `${fyLabel} · both including GST: billed = tax invoices and RA bills less credit notes; received = payments recorded`, cats: s.billed_vs_received.cats, series: s.billed_vs_received.series, money: true, year: yearOf, height: 260 });
    vzBars($('#anC2'), { title: 'Receivables by age', sub: 'Outstanding by days past the due date', rows: s.ageing, money: true, ordinal: true, countLabel: 'bills', labelHead: 'Age', valueHead: 'Outstanding', onClick: repGo('receivables') });
    vzLine($('#anC3'), { title: 'Days sales outstanding (DSO), month end', sub: 'Outstanding ÷ billed in the 90 days before × 90', cats: s.dso.cats, values: s.dso.values, unit: 'days', name: 'DSO', ref: 45, refLabel: '45-day terms' });
    vzBars($('#anC4'), { title: 'Largest receivables', sub: 'Outstanding by customer', rows: s.top_outstanding, money: true, labelHead: 'Customer', valueHead: 'Outstanding', empty: 'No outstanding balance.', onClick: repGo('receivables') });
  } else {
    $('#anGrid').innerHTML = anCard('anC1', true) + anCard('anC2', true) + anCard('anC3') + anCard('anC4') + (s.ap_ageing ? anCard('anC5') + anCard('anC6') : '');
    vzColumns($('#anC1'), { title: 'Purchases by month', sub: `${fyLabel} · vendor POs issued (taxable), by PO date`, cats: s.spend_monthly.cats, series: [{ name: 'Vendor POs', values: s.spend_monthly.values }], money: true, year: yearOf, height: 240 });
    vzBars($('#anC2'), { title: 'Margin by order, lowest first', sub: `Orders with vendor POs · the line marks the ${s.min_margin}% minimum`, rows: s.margin_by_order, unit: '%', ref: Number(s.min_margin), refLabel: `${s.min_margin}% minimum`, labelW: 300, flag: r => r.v < Number(s.min_margin), flagLabel: 'below minimum', labelHead: 'Order · customer', valueHead: 'Margin', empty: 'No orders with vendor POs yet.', onClick: repGo('order_margin') });
    vzBars($('#anC3'), { title: 'Top vendors', sub: `${fyLabel} · vendor POs issued (taxable)`, rows: s.top_vendors, money: true, labelHead: 'Vendor', valueHead: 'Purchased', empty: 'No vendor POs issued in this year.', onClick: repGo('purchase_register') });
    vzBars($('#anC4'), { title: 'Vendor POs by step', sub: 'Number of POs at each stage', rows: s.po_status, labelHead: 'Step', valueHead: 'POs', onClick: () => goTab('p2p') });
    if (s.ap_ageing) {
      vzBars($('#anC5'), { title: 'Payables by age', sub: 'Vendor payables (including GST), by days past the due date', rows: s.ap_ageing, money: true, ordinal: true, countLabel: 'bills', labelHead: 'Age', valueHead: 'Payable', onClick: repGo('payables') });
      vzBars($('#anC6'), { title: 'Largest payables', sub: 'Outstanding payables by vendor', rows: s.ap_top, money: true, labelHead: 'Vendor', valueHead: 'Payable', empty: 'No payables outstanding.', onClick: repGo('payables') });
    }
  }
  $('#anNote').textContent = `Figures for FY ${d.fy}${AN.ent ? ' · ' + ($('#anEnt').selectedOptions[0] || {}).textContent : ''}, as of ${dfmt(d.today)}. Amounts are taxable values (before GST) unless they say otherwise. Point at any bar or point for its figure; Table shows every number.`;
}
async function loadAnalytics() {
  const sel = $('#anEnt');
  if (sel.options.length < 2) sel.insertAdjacentHTML('beforeend', (S.init.entities || []).map(e => `<option value="${esc(e.id)}">${esc(e.short || e.name)}</option>`).join(''));
  try { AN.data = await call('analytics', AN.fy, AN.ent); } catch (e) { uiErr(e, 'v215.loadAnalytics'); return; }
  const fs = $('#anFy'); fs.innerHTML = AN.data.fys.map(f => `<option value="${esc(f)}">${esc(f)}</option>`).join(''); fs.value = AN.data.fy;
  anRender();
}
VIEW_HOOKS.analytics = loadAnalytics;
$('.an-tabs').addEventListener('click', e => { const b = e.target.closest('[data-an]'); if (!b) return; AN.tab = b.dataset.an; anRender(); });
$('#anFy').onchange = e => { AN.fy = e.target.value; loadAnalytics(); };
$('#anEnt').onchange = e => { AN.ent = e.target.value; loadAnalytics(); };
$('#anRefresh').onclick = loadAnalytics;
