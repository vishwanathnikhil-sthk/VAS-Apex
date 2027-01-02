/* My Desk as a map (from Option D of the home concepts): the four service lines on the left run into the live projects,
   and from there to bills, money and results. The ring stands in the exact middle of its panel. Every figure is live and opens its page.
   On a small window, or by choice, the same desk is a list (v5Paint). */
const MAP = { hot: '', pick: '', ro: null, shown: false, raf: 0 };
const MAP_IC = {
  in: '<path d="M4 20V9l8-5 8 5v11M4 20h16M9 20v-6h6v6"/>', it: '<rect x="3.5" y="4" width="17" height="6" rx="2"/><rect x="3.5" y="14" width="17" height="6" rx="2"/><path d="M7 7h.01M7 17h.01M11 7h5M11 17h5"/>',
  re: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6L7 7M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4"/>', co: '<path d="M4 17.5L15.5 6a2.1 2.1 0 0 1 3 3L7 20.5H4zM13.5 8l3 3"/>',
};
/* node: where it stands (share of the panel's width and height), its page, and its links. The figures are filled in from the desk's data */
const MAP_NODES = {
  sales: { at: [.17, .21], name: 'Sales', go: 'apex:/overview/sales', links: [['Leads', 'leads'], ['Opportunities', 'apex:/opportunities'], ['Quotations', 'register']] },
  projects: { at: [.5, .5], name: 'Projects', go: 'apex:/overview/projects', links: [['All Projects', 'apex:/projects'], ['Line Status', 'apex:/lines'], ['Timeline', 'apex:/timeline']] },
  purchase: { at: [.17, .79], name: 'Purchase', go: 'apex:/overview/purchase', links: [['Requests', 'apex:/requests'], ['Vendor POs', 'pos'], ['Deliveries', 'apex:/deliveries']] },
  billing: { at: [.83, .21], name: 'Billing', go: 'apex:/overview/billing', links: [['Ready To Bill', 'apex:/ready'], ['Invoices', 'bills:invoice'], ['Collection', 'apex:/collections']] },
  insights: { at: [.83, .5], name: 'Insights', go: 'apex:/overview/insights', links: [['Process KPIs', 'apex:/kpis'], ['Monthly Review', 'apex:/review']] },
  accounts: { at: [.83, .79], name: 'Accounts', go: 'apex:/overview/accounts', links: [['Profit And Loss', 'apex:/accounts'], ['By Project', 'apex:/accounts/projects'], ['Bank', 'apex:/accounts/bank']] },
};
/* is this module busy for this service line? It decides which connections are lit */
function mapBusy(d, line, m) {
  const l = (d.lines || []).find(x => x.line === line) || {}, a = (d.active || {})[line] || {};
  return !!{ sales: l.quoted || l.orders, projects: (a.projects || []).length, purchase: a.pay || a.pos, billing: l.receive || a.unbilled, accounts: a.revenue || a.margin, insights: a.revenue }[m];
}
/* the other modules stand at the foot, since this view has no sidebar */
const MAP_MORE = [['Tasks', 'apex:/overview/tasks', 'tasks'], ['Design And Pricing', 'apex:/overview/pricing', 'pricing'], ['Subcontracting', 'apex:/overview/subcon', 'subcon'], ['Master Data', 'apex:/overview/master', 'catalogue'], ['Office', 'apex:/overview/office', 'office'], ['Settings', 'apex:/overview/settings', 'settings']];
const MAP_LINES = ['in', 'it', 're', 'co'], MAP_Y = { in: .19, it: .42, re: .65, co: .88 };
/* which module a task belongs to, for the red counts */
const MAP_OF = { lead: 'sales', quote: 'sales', order: 'sales', delivery_challan: 'sales', mir: 'sales', vendor_po: 'purchase', vendor_bill: 'purchase', vendor_payment: 'purchase', invoice: 'billing', ra_bill: 'billing', proforma: 'billing', credit_note: 'billing', receipt: 'billing' };
function mapModule(t) {
  if (t.open) return MAP_OF[t.open.kind] || '';
  const go = String(t.go || '').split('#')[0], path = go.split('?')[0], on = ([, , pages]) => pages.some(p => p === go || path.startsWith(p.split('?')[0] + '/') || path === p), hit = Object.entries(V5_TREE).find(([, gs]) => gs.some(on));
  return hit ? { pricing: 'sales', subcon: 'projects' }[hit[0]] || hit[0] : '';
}
const mapWide = () => innerWidth >= 1120 && innerHeight >= 640;
/* each person's own choice is kept on this PC. Before the first choice, a small window gets the list */
const mapKey = () => 'home.' + (me() || {}).id, mapOn = () => { const v = v5store.get(mapKey(), ''); return v ? v === 'map' : mapWide(); };
const mapMoney = (d, name) => { const m = (d.money || []).find(x => x.name === name); return m ? m.value : null; };
const mapFact = (v, words) => v == null ? '' : `<b>${axRs(v)}</b> ${words}`;
function mapFacts(d) {
  const k = MAP.pick;
  if (k) {                                             // one service line is chosen: its own figures
    const l = (d.lines || []).find(x => x.line === k) || {}, a = (d.active || {})[k] || {}, nil = 'No active items on this service line', some = xs => xs.some(Boolean) ? xs : [`<span>${nil}</span>`];
    const f = (v, w) => v ? mapFact(v, w) : '';
    return { sales: some([f(l.quoted, 'quoted and open'), f(l.orders, 'order book')]), billing: some([f(l.receive, 'receivable'), f(a.unbilled, 'unbilled revenue')]), projects: [],
      purchase: some([a.pay || a.pos ? [f(a.pay, 'payable'), a.pos ? `<b>${a.pos}</b> PO${a.pos > 1 ? 's' : ''} open` : ''].filter(Boolean).join(', ') : '']), accounts: some([f(a.margin, 'margin this year')]), insights: some([a.revenue ? `<b>${Math.round(a.margin * 100 / a.revenue)}%</b> margin on ${axRs(a.revenue)} revenue` : '']) };
  }
  const L = d.lines || [], sum = k => L.length ? L.reduce((a, l) => a + l[k], 0) : null, un = mapMoney(d, 'Unbilled revenue'), late = mapMoney(d, 'Of which overdue');
  const ring = (d.rings || []).find(r => r.pct != null);
  return {
    sales: [mapFact(sum('quoted'), 'quoted and open'), mapFact(sum('orders'), 'order book')],
    billing: [mapFact(sum('receive'), 'receivable') + (late ? ` <em>${axRs(late)} overdue</em>` : ''), mapFact(un, 'unbilled revenue')],
    purchase: [mapFact(mapMoney(d, 'Trade payables'), 'payable to vendors')], accounts: [mapFact(mapMoney(d, 'Bank and cash'), 'in bank and cash')],
    insights: [ring ? `<b>${esc(ring.value_text || ring.value)}</b> ${esc(ring.label.replace(/^[A-Z](?=[a-z ])/, x => x.toLowerCase()))}` : ''], projects: [],
  };
}
function mapPaint() {
  const d = V5.data, h = $('#v5home'); if (!d || !h || !h.querySelector('.v5hello')) return;
  cancelAnimationFrame(MAP.raf);
  const on = mapOn(); h.classList.toggle('asmap', on); document.body.classList.toggle('axmap-on', on && S.view === 'home');
  const seg = document.createElement('div'); seg.className = 'v5seg axseg'; seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', 'Show the desk as');
  seg.innerHTML = [['map', 'Dashboard view'], ['list', 'List view']].map(([k, n]) => `<button type="button" data-axview="${k}" aria-pressed="${(k === 'map') === on}">${n}</button>`).join('');
  h.querySelector('.v5hello .v5sp').insertAdjacentElement('afterend', seg);
  if (!on) return;
  const all = d.lines && d.lines.length ? d.lines : MAP_LINES.map(k => ({ line: k, name: ((S.init || {}).lines || {})[k] || k, none: true }));
  if (MAP.uid !== me().id) { MAP.uid = me().id; MAP.pick = ''; }
  const one = MAP.pick && (d.active || {})[MAP.pick], live = one ? one.projects.length : d.live || 0;
  const facts = mapFacts(d), jobs = (d.jobs || []).filter(j => !one || one.projects.includes(j.id)), next = jobs[0], done = jobs.length ? Math.round(jobs.reduce((a, j) => a + +j.done, 0) / jobs.length) : 0, count = {};
  d.tasks.flatMap(t => t.items || [t]).forEach(t => { const m = mapModule(t); if (m) count[m] = (count[m] || 0) + 1; });
  const badge = k => count[k] && !one ? `<em class="axn" title="${count[k]} pending">${count[k]}<span class="v5vh"> pending</span></em>` : '';
  const links = n => n.links.filter(l => canTab(l[1])).slice(0, 3).map(l => `<li><button type="button" data-mapgo="${esc(l[1])}">${esc(l[0])}</button></li>`).join('');
  const lines = all;
  const node = ([k, n]) => {
    if (!n.links.some(l => canTab(l[1]))) return '';
    const go = canTab(n.go) ? n.go : n.links.find(l => canTab(l[1]))[1], at = `style="left:${n.at[0] * 100}%;top:calc(50% + ${(n.at[1] - .5).toFixed(2)} * var(--axspan))"`;
    if (k === 'projects') return `<section class="axhub" data-node="projects" ${at}><button type="button" class="axring" data-mapgo="${esc(go)}" aria-label="Projects: ${jobs.length ? `${live} live, ${done}% done on average` : 'none live'}"><svg viewBox="0 0 150 150" aria-hidden="true"><circle cx="75" cy="75" r="67" class="bg"/><circle cx="75" cy="75" r="67" class="fg" stroke-dasharray="${(421 * done / 100).toFixed(1)} 421" transform="rotate(-90 75 75)"/></svg><b>${live}</b><span>active project${live === 1 ? '' : 's'}</span></button>
      <h2>Projects${badge('projects')}</h2>${next ? `<button type="button" class="axnext keepcase" data-mapgo="apex:/projects/${+next.id}" title="${esc(next.title)}"><span>Next handover: <b>${esc(next.title)}</b></span><span>${dfmt(next.handover)}${next.late ? `, <em>${+next.late} day${next.late > 1 ? 's' : ''} late</em>` : ''}</span></button>` : `<p>${one ? 'No active project on this line' : 'No active project yet'}</p>`}<ul>${links(n)}</ul></section>`;
    return `<section class="axnode" data-node="${k}" ${at}><button type="button" class="axhead" data-mapgo="${esc(go)}"><span class="axtile">${v5ic(k)}</span><span class="axname">${esc(n.name)}${badge(k)}</span></button><div class="axfacts keepcase">${facts[k].filter(Boolean).map(f => `<p>${f}</p>`).join('')}</div><ul>${links(n)}</ul></section>`;
  };
  const line = l => `<button type="button" class="axline" data-node="${l.line}" data-pick="${l.line}" aria-pressed="${MAP.pick === l.line}" title="Show only ${esc(l.name)}" style="top:${MAP_Y[l.line] * 100}%"><span class="axtile"><svg viewBox="0 0 24 24" aria-hidden="true">${MAP_IC[l.line]}</svg></span><span><b>${esc(l.name)}</b>${l.none ? '' : `<span><strong>${l.orders ? axRs(l.orders) : 'Nil'}</strong> order book</span><span>${l.quoted ? axRs(l.quoted) : 'Nil'} quoted</span>`}</span></button>`;
  const wait = d.tasks.slice(0, 3).map((t, i) => `<button type="button" class="axwait keepcase t-${esc(t.tone)}" data-i="${i}" title="${esc(t.title)}"><i aria-hidden="true"></i><span class="v5vh">${esc(V5_TONE[t.tone] || '')}: </span><span class="keepcase">${esc(t.title)}</span></button>`).join('');
  const rest = d.tasks.length - Math.min(3, d.tasks.length);
  h.insertAdjacentHTML('beforeend', `<div class="axmap"><div class="axstage" id="axStage"><div class="axpanel left" aria-hidden="true"></div><div class="axpanel right" aria-hidden="true"></div><canvas aria-hidden="true"></canvas>
    <section class="axside left" aria-labelledby="axLinesH"><h2 id="axLinesH" class="axph">Service Lines</h2>${lines.map(line).join('')}</section>
    <section class="axside right" aria-labelledby="axModsH"><h2 id="axModsH" class="axph">${one ? esc(all.find(x => x.line === MAP.pick).name) : 'All Modules'}</h2>${one ? '<button type="button" class="axall" data-pick="">Show All Lines</button>' : ''}${Object.entries(MAP_NODES).map(node).join('')}</section></div>
    <div class="axfoot"><b>Pending actions</b>${wait || '<span class="axclear">Nothing. New work shows here as it comes in.</span>'}${rest > 0 ? `<button type="button" class="axwait" data-axview="list">${rest} more</button>` : ''}<span class="axmore">${MAP_MORE.filter(x => canTab(x[1])).map(x => `<button type="button" class="axwait" data-mapgo="${x[1]}">${v5ic(x[2])}${x[0]}</button>`).join('')}<button type="button" class="axwait axtolist" data-axview="list">List view</button></span></div></div>`);
  mapStart();
}
/* ------------------------------------------------------------------ the bands between them, on one canvas behind the words */
const MAP_N = 44, mapOpen = t => Math.sin(Math.PI * t) ** 1.25, mapMix = (a, b, k) => a + (b - a) * k, mapClamp = x => Math.max(0, Math.min(1, x)), mapEase = x => { x = mapClamp(x); return x < .5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2; };
function mapCurve(c, tail) {      // tail: after the bend, straight on to this point
  const bend = tail ? 34 : MAP_N;
  return Array.from({ length: MAP_N + 1 }, (_, i) => {
    if (i > bend) { const q = (i - bend) / (MAP_N - bend); return [mapMix(c[6], tail[0], q), mapMix(c[7], tail[1], q), 0, 1]; }
    const t = i / bend, u = 1 - t, f = o => u * u * u * c[o] + 3 * u * u * t * c[2 + o] + 3 * u * t * t * c[4 + o] + t * t * t * c[6 + o], g = o => 3 * u * u * (c[2 + o] - c[o]) + 6 * u * t * (c[4 + o] - c[2 + o]) + 3 * t * t * (c[6 + o] - c[4 + o]), x = g(0), y = g(1), n = Math.hypot(x, y) || 1;
    return [f(0), f(1), -y / n, x / n];
  });
}
/* where each band starts and ends, read from the page, so it always meets its tile. `on` lists the service lines it is lit for */
function mapBands() {
  const st = $('#axStage'), o = st.getBoundingClientRect(), box = s => { const e = typeof s === 'string' ? st.querySelector(s) : s; if (!e) return null; const up = []; for (let n = e; n && n !== st; n = n.parentElement) up.unshift(n);
    let still = (x, y) => [x, y];                       // while the desk opens its parts are on the move, and grow a little: measure where they will stand
    for (const n of up) { const c = getComputedStyle(n); if (!c.transform || c.transform === 'none') continue; const q = new DOMMatrix(c.transform), a = q.a || 1, d = q.d || 1, [ox, oy] = c.transformOrigin.split(' ').map(parseFloat), was = still, w = n.getBoundingClientRect(), [l, t] = was(w.left, w.top), X = l + ox * a - q.e, Y = t + oy * d - q.f;      // X, Y: the point that the growing leaves in place
      still = (x, y) => { [x, y] = was(x, y); return [(x - X - q.e) / a + X, (y - Y - q.f) / d + Y]; }; }
    const r = e.getBoundingClientRect(), [l, t] = still(r.left, r.top), [R, b] = still(r.right, r.bottom);
    return { l: l - o.left, r: R - o.left, t: t - o.top, b: b - o.top, x: (l + R) / 2 - o.left, y: (t + b) / 2 - o.top }; };
  const d = V5.data, T = Object.fromEntries(Object.keys(MAP_NODES).map(k => [k, k === 'projects' ? box('.axring') : box(`[data-node="${k}"] .axtile`)])), out = [], H = T.projects, r = H ? (H.r - H.l) / 2 : 0;
  const rim = deg => [H.x + r * Math.cos(deg * Math.PI / 180), H.y + r * Math.sin(deg * Math.PI / 180)];                  // a point on the ring
  const D = d.lines || [], most = Math.max(1, ...D.map(l => l.orders)), add = (a, b, c, w = 8) => out.push({ a, b, c, w, on: MAP_LINES.filter(k => mapBusy(d, k, a) && mapBusy(d, k, b)) });
  const side = box('.axside.right').l + 14;
  MAP_LINES.forEach((k, i) => {                        // across the gap: each service line to the modules it can be busy in. It bends in the gap only and then runs level, clear of the words
    const e = box(`.axline[data-node="${k}"]`); if (!e) return;
    [['sales', -12], ['projects', 0], ['purchase', 12]].forEach(([m, from]) => {
      const t = T[m]; if (!t) return;
      const [x, y] = m === 'projects' ? rim(180 - (i - 1.5) * 8) : [t.l, t.y + (i - 1.5) * 7], dx = side - e.r;
      out.push({ a: k, b: m, c: [e.r, e.y + from, e.r + dx * .55, e.y + from, side - dx * .55, y, side, y], tail: [x, y], w: m === 'projects' ? 5 + 5 * Math.sqrt(((D.find(l => l.line === k) || {}).orders || 0) / most) : 5, on: mapBusy(d, k, m) ? [k] : [], cross: true });
    });
  });
  const S_ = T.sales, P = T.purchase, B = T.billing, I = T.insights, A = T.accounts, foot = k => Math.max(...[...st.querySelectorAll(`[data-node="${k}"] :is(p, li, .axname)`)].map(e => box(e).b)) + 7;
  const ring = (T_, left, s) => { const [x, y] = rim(left ? 180 - s * 38 : s * 38), e = left ? T_.r : T_.l, dx = x - e, v = T_.y - s * 8; return s < 0 ? [e, v, e + dx * .8, v, e + dx * .72, y, x, y] : [e, v, e + dx * .22, v, e + dx * .26, y, x, y]; }, back = c => [6, 7, 4, 5, 2, 3, 0, 1].map(i => c[i]);      // left and right mirror each other. Above, the bend is near the ring, and below it is near the module, so both keep clear of the words
  if (S_ && H) add('sales', 'projects', ring(S_, true, -1));
  if (P && H) add('purchase', 'projects', ring(P, true, 1));
  if (H && B) add('projects', 'billing', back(ring(B, false, -1)));
  if (H && A) add('projects', 'accounts', back(ring(A, false, 1)));
  const sweep = (p, q, s) => { const y = p.y + s * 8, L = q.l - p.r; return [p.r, y, p.r + L * .3, y + s * 66, q.l - L * .3, y + s * 66, q.l, y]; }, drop = (k, q) => { const y = foot(k); return [q.x, y, q.x, y + 4, q.x, q.t - 4, q.x, q.t]; };
  if (S_ && B) add('sales', 'billing', sweep(S_, B, -1), 9);
  if (P && A) add('purchase', 'accounts', sweep(P, A, 1), 9);
  if (H && I) add('projects', 'insights', [H.r, H.y, H.r + 30, H.y, I.l - 30, I.y, I.l, I.y]);
  if (B && I && I.t - foot('billing') > 9) add('billing', 'insights', drop('billing', I), 4);
  if (A && I && A.t - foot('insights') > 9) add('insights', 'accounts', drop('insights', A), 4);
  return out.map(b => ({ ...b, mid: mapCurve(b.c, b.tail), threads: mapThreads(b.w * Math.min(1, .25 + Math.hypot(b.c[6] - b.c[0], b.c[7] - b.c[1]) / 400)) }));
}
/* a line is woven from fine threads. They cross once on the way, start and end as one, and never leave the line by more than w pixels (10 at the most) */
const mapThreads = w => Array.from({ length: 8 }, (_, i) => { const q = i / 3.5 - 1; return { a: .35 + .65 * (1 - Math.abs(q)), off: t => mapOpen(t) * w * q * Math.cos(Math.PI * t * .9) }; });
/* how bright a band is: 2 lit, 1 as usual, 0 only a hair line. h is what is pointed at, or the chosen service line */
function mapLit(b, h) {
  if (!b.on.length) return MAP_LINES.includes(b.a) || !(V5.data.lines || []).length ? (h && b.a !== h && b.b !== h ? -1 : 0) : h ? (b.a === h || b.b === h ? 0 : -1) : 1;
  if (!h) return 1;
  if (MAP_LINES.includes(h)) return b.on.includes(h) ? 2 : -1;
  if (b.a === h || b.b === h) return 2;
  return b.b === 'projects' && b.cross && ['billing', 'accounts', 'insights'].includes(h) && mapBusy(V5.data, b.a, h) ? 2 : -1;
}
function mapStart() {
  const st = $('#axStage'), cv = st.querySelector('canvas'), g = cv.getContext('2d'); MAP.hot = '';
  let bands = [], W = 0, H = 0;
  const line = (p, off, k) => { const n = k * MAP_N, m = Math.floor(n), at = i => { const o = off(i / MAP_N); return [p[i][0] + p[i][2] * o, p[i][1] + p[i][3] * o]; }; g.beginPath(); g.moveTo(...at(0)); for (let i = 1; i <= m; i++) g.lineTo(...at(i)); if (m < MAP_N) { const a = at(m), b = at(m + 1); g.lineTo(mapMix(a[0], b[0], n - m), mapMix(a[1], b[1], n - m)); } g.stroke(); };
  const draw = k => {
    g.clearRect(0, 0, W, H); g.lineCap = g.lineJoin = 'round';
    const ring = st.querySelector('.axring') || st, hub = ring.getBoundingClientRect(), cx = (hub.left + hub.width / 2) - st.getBoundingClientRect().left, cy = (hub.top + hub.height / 2) - st.getBoundingClientRect().top, glow = g.createRadialGradient(cx, cy, 0, cx, cy, W * .42); glow.addColorStop(0, 'rgba(242,138,82,.13)'); glow.addColorStop(.5, 'rgba(217,85,31,.05)'); glow.addColorStop(1, 'rgba(217,85,31,0)'); g.fillStyle = glow; g.fillRect(0, 0, W, H);
    const pr = st.querySelector('.axpanel.right').getBoundingClientRect(), so = st.getBoundingClientRect(); g.save(); g.beginPath(); g.roundRect(pr.left - so.left, 0, pr.width, H, 26); g.clip();
    const px = pr.left - so.left + pr.width / 2, py = pr.top - so.top + pr.height / 2; for (let n = 1; n < 8; n++) { const z = n / 8 * mapEase(.45 + k * .55), w = pr.width / 2 * z, l = pr.height / 2 * z; g.strokeStyle = `rgba(255,255,255,${(.014 + .026 * z).toFixed(3)})`; g.lineWidth = 1; g.beginPath(); g.roundRect(px - w, py - l, w * 2, l * 2, 26 * z); g.stroke(); }      // the panel's own shape, smaller and smaller, round its middle
    g.restore(); const h = MAP.hot || MAP.pick;
    bands.map((b, z) => [b, z, mapLit(b, h)]).sort((x, y) => x[2] - y[2]).forEach(([b, z, lit]) => {      // the lit ones on top
      const on = mapEase(k * 1.7 - z * .035), warm = lit === 2 || lit === 1 && b.cross, rgb = warm ? '242,138,82' : '214,208,202'; if (on <= 0) return;
      const ink = v => `rgba(${rgb},${v})`;
      if (lit < 1) { g.strokeStyle = ink(lit ? .05 : .13); g.lineWidth = 1; line(b.mid, () => 0, on); return; }
      const top = lit === 2; for (const [w, v] of [[2.4, .022], [1.2, .03]]) { g.strokeStyle = ink(top ? v * 1.5 : v * .6); g.lineWidth = b.w * w; line(b.mid, () => 0, on); }
      g.lineWidth = .7; for (const s of b.threads) { g.strokeStyle = ink((s.a * (top ? .5 : .25)).toFixed(3)); line(b.mid, s.off, on); }
      g.strokeStyle = ink(top ? .62 : warm ? .3 : .24); g.lineWidth = 1.1; line(b.mid, () => 0, on);
    });
  };
  const size = () => { if (!st.isConnected) return MAP.ro && MAP.ro.disconnect(); const r = st.getBoundingClientRect(), dpr = Math.min(2, devicePixelRatio || 1); if (!r.width) return; W = r.width; H = r.height; cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); g.setTransform(dpr, 0, 0, dpr, 0, 0); bands = mapBands(); if (!st.classList.contains('axin')) draw(1); };
  size(); if (MAP.ro) MAP.ro.disconnect(); MAP.ro = new ResizeObserver(size); MAP.ro.observe(st);
  if (!MAP.shown && !matchMedia('(prefers-reduced-motion:reduce)').matches) {      // once after signing in: the bands run from the service lines to the money
    MAP.shown = true; st.classList.add('axin'); const t0 = performance.now(), step = n => { const k = mapClamp((n - t0) / 1500); draw(k); if (k < 1 && st.isConnected) MAP.raf = requestAnimationFrame(step); else { st.classList.remove('axin'); size(); } }; draw(0); MAP.raf = requestAnimationFrame(step);
  }
  const point = k => {
    MAP.hot = k; const h = k || MAP.pick, d = V5.data, near = n => !h || n === h || n === MAP.pick || (MAP_LINES.includes(h) ? !MAP_LINES.includes(n) && mapBusy(d, h, n) : MAP_LINES.includes(n) ? mapBusy(d, n, h) : bands.some(b => (b.a === h && b.b === n) || (b.b === h && b.a === n)));
    st.querySelectorAll('[data-node]').forEach(e => e.classList.toggle('dim', !near(e.dataset.node))); draw(1);
  };
  if (MAP.pick) point('');
  const over = e => { const n = e.target.closest('[data-node]'); point(n ? n.dataset.node : ''); }, out = () => point('');
  st.addEventListener('pointerover', over); st.addEventListener('focusin', over); st.addEventListener('pointerleave', out); st.addEventListener('focusout', out);
}
$('#view-home').addEventListener('click', e => {
  const v = e.target.closest('[data-axview]'); if (v) { v5store.set(mapKey(), v.dataset.axview); v5Paint(); const b = document.querySelector(`.axseg [data-axview="${v.dataset.axview}"]`); if (b) b.focus(); return; }
  const p = e.target.closest('[data-pick]'); if (p) { const k = p.dataset.pick; MAP.pick = MAP.pick === k ? '' : k; v5Paint(); const b = document.querySelector(`.axline[data-pick="${k || 'in'}"]`); if (b) b.focus({ preventScroll: true }); return; }
  const go = e.target.closest('[data-mapgo]'); if (go) return goPage(go.dataset.mapgo).catch(x => toast(String(x.message || x), true));
  const w = e.target.closest('.axwait[data-i]'); if (w) v5Open(w);
});
/* only the dashboard view is dark and without the sidebar. This holds from the first moment, before its figures are in */
onHook('nav:rendered', () => document.body.classList.toggle('axmap-on', S.view === 'home' && !!me() && mapOn()));
let mapWas = mapWide(); addEventListener('resize', () => { if (mapWide() !== mapWas) { mapWas = mapWide(); if (S.view === 'home' && V5.data) v5Paint(); } });
