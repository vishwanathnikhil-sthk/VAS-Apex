/* vz.js - the small chart kit behind Insights › Analytics (v2.15). Offline, plain SVG, no library.
   Rules it follows (dataviz method): one axis only; thin marks with 4px rounded data-ends anchored to the baseline;
   2px gaps between bars; colour by identity in a fixed order (indigo, aqua, orange - validated for colour-blind
   separation); a legend for two series plus direct labels where few; text in text colours, never series colour;
   a hover tooltip on every mark; every chart has a Table view; Windows High Contrast keeps marks visible. */
const VZ = {
  series: ['var(--vz-1)', 'var(--vz-2)', 'var(--vz-3)'],
  ordinal: ['var(--vz-o1)', 'var(--vz-o2)', 'var(--vz-o3)', 'var(--vz-o4)', 'var(--vz-o5)'],
};
const vzNum = v => (v === null || v === undefined || v === '') ? null : Number(v);
function vzMoney(v, exact) {                       // Indian units: 1.25 Cr, 45.3 L, 12.5 K
  const n = vzNum(v); if (n === null) return '—';
  if (exact) return '₹ ' + Math.round(n).toLocaleString('en-IN');
  const a = Math.abs(n), s = n < 0 ? '−' : '';
  if (a >= 1e7) return `${s}₹ ${(a / 1e7).toFixed(a >= 1e8 ? 1 : 2).replace(/\.?0+$/, '')} Cr`;
  if (a >= 1e5) return `${s}₹ ${(a / 1e5).toFixed(a >= 1e6 ? 1 : 2).replace(/\.?0+$/, '')} L`;
  if (a >= 1e3) return `${s}₹ ${(a / 1e3).toFixed(1).replace(/\.0$/, '')} K`;
  return `${s}₹ ${Math.round(a)}`;
}
function vzFmt(v, o) { const n = vzNum(v); if (n === null) return '—'; return o.money ? vzMoney(n) : o.unit === '%' ? `${n}%` : o.unit === 'days' ? `${n} days` : n.toLocaleString('en-IN'); }
function vzNice(max) {                             // a round top for the axis and 4 steps
  if (!(max > 0)) return { top: 1, step: 0.25 };
  const raw = max / 4, p = Math.pow(10, Math.floor(Math.log10(raw))), m = raw / p;
  const step = (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
  return { top: step * Math.ceil(max / step), step };
}
const vzEsc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
// a bar whose data-end is rounded (4px) and whose base sits square on the axis
function vzBar(x, y, w, h, dir) {
  w = Math.max(0, w); if (w <= 0.2) return '';
  if (dir === 'left') { const q = Math.min(4, w / 2, h / 2); return `M${x + w},${y}h-${w - q}a${q},${q} 0 0 0 -${q},${q}v${h - 2 * q}a${q},${q} 0 0 0 ${q},${q}h${w - q}z`; }      // below zero: grows to the left
  const r = Math.min(4, w / 2, Math.abs(h) / 2);
  if (h <= 0.5) return '';
  if (dir === 'h') return `M${x},${y}h${w - r}a${r},${r} 0 0 1 ${r},${r}v${h - 2 * r}a${r},${r} 0 0 1 -${r},${r}h-${w - r}z`;
  return `M${x},${y + h}v-${h - r}a${r},${r} 0 0 1 ${r},-${r}h${w - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${h - r}z`;
}

/* the frame: title, legend, Chart / Table switch, tooltip; draws again when its box changes size */
function vzMount(el, opt, draw, table) {
  el.classList.add('vz');
  el.innerHTML = `<div class="vz-head"><div><h3 class="vz-t">${vzEsc(opt.title)}</h3>${opt.sub ? `<div class="vz-sub">${vzEsc(opt.sub)}</div>` : ''}</div>
      <div class="vz-tools">${opt.legend ? `<ul class="vz-legend">${opt.legend.map((l, i) => `<li><span class="vz-key" style="background:${VZ.series[i]}"></span>${vzEsc(l)}</li>`).join('')}</ul>` : ''}
      <div class="vz-seg" role="group" aria-label="View"><button type="button" class="on" data-v="chart" aria-pressed="true">Chart</button><button type="button" data-v="table" aria-pressed="false">Table</button></div></div></div>
    <div class="vz-body"><div class="vz-plot"></div><div class="vz-table hidden"></div><div class="vz-tip" role="tooltip" hidden></div></div>
    ${opt.foot ? `<div class="vz-foot">${vzEsc(opt.foot)}</div>` : ''}`;
  const plot = el.querySelector('.vz-plot'), tip = el.querySelector('.vz-tip');
  el.querySelector('.vz-table').innerHTML = table();
  el.querySelector('.vz-seg').addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    el.querySelectorAll('.vz-seg button').forEach(x => { x.classList.toggle('on', x === b); x.setAttribute('aria-pressed', String(x === b)); });
    plot.classList.toggle('hidden', b.dataset.v !== 'chart'); el.querySelector('.vz-table').classList.toggle('hidden', b.dataset.v !== 'table');
  });
  let tips = {};                   // what each mark says, by its data-k. Kept here as plain values and written as text, never read back from the page as HTML
  const redraw = () => { const w = plot.clientWidth; if (w > 0 && w !== plot._w) { plot._w = w; tips = {}; plot.innerHTML = draw(w, tips); } };
  if (el._ro) el._ro.disconnect();
  el._ro = new ResizeObserver(redraw); el._ro.observe(plot); redraw();
  // tooltip: the hit area is the whole slot (a transparent rect with data-tip)
  plot.onmousemove = e => {
    const t = e.target.closest('[data-tip]');
    if (!t) { tip.hidden = true; plot.querySelectorAll('.hot').forEach(x => x.classList.remove('hot')); return; }
    plot.querySelectorAll('.hot').forEach(x => x.classList.remove('hot'));
    plot.querySelectorAll(`[data-k="${t.dataset.k}"]`).forEach(x => x.classList.add('hot'));
    vzTip(tip, tips[t.dataset.k]); tip.hidden = false;
    const r = el.querySelector('.vz-body').getBoundingClientRect();
    let x = e.clientX - r.left + 14, y = e.clientY - r.top + 12;
    if (x + tip.offsetWidth > r.width) x = e.clientX - r.left - tip.offsetWidth - 14;
    tip.style.left = x + 'px'; tip.style.top = Math.max(0, y) + 'px';
  };
  plot.onmouseleave = () => { tip.hidden = true; plot.querySelectorAll('.hot').forEach(x => x.classList.remove('hot')); };
  plot.onclick = e => { const t = e.target.closest('[data-go]'); if (t && opt.onClick) opt.onClick(t.dataset.go); };
}
/* what the tooltip shows: {title, rows: [{color, name, value}]} */
function vzTip(tip, d) {
  tip.replaceChildren(); if (!d) return;
  const add = (to, tag, text) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = text; to.append(n); return n; };
  add(tip, 'b', d.title);
  d.rows.forEach(r => { const row = add(tip, 'div'); if (r.color) { const k = add(row, 'span'); k.className = 'vz-key'; k.style.background = r.color; } if (r.name) row.append((r.color ? ' ' : '') + r.name + ' '); if (r.name) add(row, 'b', r.value); else row.append(r.value); });
}
function vzTable(head, rows) {
  return `<table class="tbl vz-tbl"><thead><tr>${head.map((h, i) => `<th${i ? ' class="num"' : ''}>${vzEsc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map((c, i) => `<td${i ? ' class="num"' : ''}>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}
function vzAxis(top, step, x0, x1, y, h, fmt) {     // recessive horizontal grid with labels on the left
  let g = '';
  for (let v = 0; v <= top + 1e-9; v += step) {
    const yy = y + h - (v / top) * h;
    g += `<line class="vz-grid${v === 0 ? ' base' : ''}" x1="${x0}" x2="${x1}" y1="${yy}" y2="${yy}"/><text class="vz-yl" x="${x0 - 8}" y="${yy + 4}" text-anchor="end">${vzEsc(fmt(v))}</text>`;
  }
  return g;
}

/* grouped columns over months (one or two series) */
function vzColumns(el, o) {
  const S = o.series.map(s => ({ ...s, v: s.values.map(vzNum) }));
  const max = Math.max(0, ...S.flatMap(s => s.v.filter(x => x !== null)));
  const { top, step } = vzNice(max);
  const fmtA = v => o.money ? vzMoney(v).replace('₹ ', '') : vzFmt(v, o);
  vzMount(el, { ...o, legend: S.length > 1 ? S.map(s => s.name) : null }, (w, tips) => {
    const H = o.height || 240, L = 56, R = 8, T = 10, B = 26, pw = w - L - R, ph = H - T - B, n = o.cats.length, slot = pw / n;
    const gw = Math.min(slot * 0.72, 18 * S.length + 4), bw = (gw - 2 * (S.length - 1)) / S.length;
    let g = vzAxis(top, step, L, w - R, T, ph, fmtA);
    o.cats.forEach((c, i) => {
      const x0 = L + i * slot + (slot - gw) / 2;
      tips['c' + i] = { title: String(c) + (o.year ? ' ' + o.year(i) : ''), rows: S.map((s, k) => ({ color: VZ.series[k], name: s.name, value: vzFmt(s.v[i], o) })) };
      S.forEach((s, k) => { const h = s.v[i] ? (s.v[i] / top) * ph : 0; g += `<path class="vz-m" data-k="c${i}" fill="${VZ.series[k]}" d="${vzBar(x0 + k * (bw + 2), T + ph - h, bw, h)}"/>`; });
      g += `<rect class="vz-hit" data-k="c${i}" x="${L + i * slot}" y="${T}" width="${slot}" height="${ph}" data-tip${o.onClick ? ` data-go="${i}"` : ''}/>`;
      g += `<text class="vz-xl" x="${L + i * slot + slot / 2}" y="${H - 8}" text-anchor="middle">${vzEsc(c)}</text>`;
    });
    return `<svg width="${w}" height="${H}" role="img" aria-label="${vzEsc(o.title)}. Use the Table button for the figures.">${g}</svg>`;
  }, () => vzTable(['Month', ...S.map(s => s.name)], o.cats.map((c, i) => [vzEsc(c), ...S.map(s => vzEsc(vzFmt(s.v[i], { ...o, money: false }) === '—' ? '—' : o.money ? vzMoney(s.v[i], true) : vzFmt(s.v[i], o)))])));
}

/* a line over months (gaps where there is no value), with an optional reference line */
function vzLine(el, o) {
  const v = o.values.map(vzNum), max = Math.max(o.ref || 0, ...v.filter(x => x !== null));
  let { top, step } = vzNice(max * 1.05);
  if (o.unit === '%' && top > 100) { top = 100; step = 25; }
  vzMount(el, o, (w, tips) => {
    const H = o.height || 220, L = 48, R = 12, T = 12, B = 26, pw = w - L - R, ph = H - T - B, n = o.cats.length, slot = pw / n;
    const X = i => L + slot * i + slot / 2, Y = x => T + ph - (x / top) * ph;
    let g = vzAxis(top, step, L, w - R, T, ph, x => vzFmt(x, o).replace(' days', ''));
    if (o.ref) g += `<line class="vz-ref" x1="${L}" x2="${w - R}" y1="${Y(o.ref)}" y2="${Y(o.ref)}"/><text class="vz-refl" x="${w - R}" y="${Y(o.ref) - 6}" text-anchor="end">${vzEsc(o.refLabel || '')}</text>`;
    let d = '', pen = false;
    v.forEach((x, i) => { if (x === null) { pen = false; return; } d += `${pen ? 'L' : 'M'}${X(i)},${Y(x)}`; pen = true; });
    g += `<path class="vz-line" d="${d}" stroke="${VZ.series[0]}"/>`;
    v.forEach((x, i) => {
      if (x !== null) g += `<circle class="vz-dot" data-k="p${i}" cx="${X(i)}" cy="${Y(x)}" r="4.5" fill="${VZ.series[0]}"/>`;
      g += `<rect class="vz-hit" data-k="p${i}" x="${L + i * slot}" y="${T}" width="${slot}" height="${ph}" data-tip/>`;
      tips['p' + i] = { title: o.cats[i], rows: [{ name: o.name || o.title, value: vzFmt(x, o) }] };
      g += `<text class="vz-xl" x="${X(i)}" y="${H - 8}" text-anchor="middle">${vzEsc(o.cats[i])}</text>`;
    });
    const last = v.map((x, i) => [x, i]).filter(p => p[0] !== null).pop();
    if (last) g += `<text class="vz-dl" x="${X(last[1])}" y="${Y(last[0]) - 10}" text-anchor="middle">${vzEsc(vzFmt(last[0], o))}</text>`;
    return `<svg width="${w}" height="${H}" role="img" aria-label="${vzEsc(o.title)}">${g}</svg>`;
  }, () => vzTable(['Month', o.name || o.title], o.cats.map((c, i) => [vzEsc(c), vzEsc(vzFmt(v[i], o))])));
}

/* horizontal bars, largest first, each labelled with its value (rankings, ageing buckets, status counts) */
function vzBars(el, o) {
  const rows = o.rows.map(r => ({ ...r, v: vzNum(r.value) || 0 }));
  const min = Math.min(o.ref || 0, ...rows.map(r => r.v), 0), max = Math.max(o.ref || 0, ...rows.map(r => r.v), 0) || (min ? 0 : 1);
  vzMount(el, o, (w, tips) => {
    if (!rows.length) return `<div class="vz-empty">${vzEsc(o.empty || 'Nothing to show yet.')}</div>`;
    const lw = Math.min(o.labelW || 190, w * 0.42), vw = 92, rowH = o.rowH || 28, T = 4, H = T + rows.length * rowH + 6;
    const pw = Math.max(40, w - lw - vw - 12), X = x => lw + 8 + (x - min) / (max - min) * pw;
    let g = '';
    rows.forEach((r, i) => {
      const y = T + i * rowH, bh = Math.min(16, rowH - 10), bad = o.flag && o.flag(r), col = bad ? 'var(--vz-bad)' : o.ordinal ? VZ.ordinal[Math.min(i, 4)] : r.other ? 'var(--vz-other)' : VZ.series[0];
      const lab = r.label.length > 30 && lw < 200 ? r.label.slice(0, 28) + '…' : r.label;
      g += `<text class="vz-cl" x="${lw}" y="${y + rowH / 2 + 4}" text-anchor="end"><title>${vzEsc(r.label)}</title>${vzEsc(lab)}</text>`;
      g += `<path class="vz-m" data-k="r${i}" fill="${col}" d="${vzBar(Math.min(X(0), X(r.v)), y + (rowH - bh) / 2, Math.abs(X(r.v) - X(0)), bh, r.v < 0 ? 'left' : 'h')}"/>`;
      const lx = o.ref && X(r.v) > X(o.ref) - 70 && X(r.v) < X(o.ref) + 2 ? X(o.ref) + 8 : Math.max(X(r.v), X(0)) + 6;   // never across the reference line
      g += `<text class="vz-dl" x="${lx}" y="${y + rowH / 2 + 4}">${vzEsc(vzFmt(r.v, o))}${bad && o.flagLabel ? ` <tspan class="vz-dim">${vzEsc(o.flagLabel)}</tspan>` : ''}${r.count !== undefined ? ` <tspan class="vz-dim">· ${vzEsc(r.count)}</tspan>` : ''}</text>`;
      g += `<rect class="vz-hit" data-k="r${i}" x="0" y="${y}" width="${w}" height="${rowH}" data-tip${o.onClick ? ` data-go="${i}"` : ''}/>`;
    });
    rows.forEach((r, i) => { tips['r' + i] = { title: r.label, rows: [{ value: (o.money ? vzMoney(r.v, true) : vzFmt(r.v, o)) + (r.count !== undefined ? ` · ${r.count} ${o.countLabel || ''}` : '') }] }; });
    if (min < 0) g = `<line class="vz-ref" x1="${X(0)}" x2="${X(0)}" y1="0" y2="${H}"/>` + g;
    if (o.ref) g = `<line class="vz-ref" x1="${X(o.ref)}" x2="${X(o.ref)}" y1="0" y2="${H}"/><text class="vz-refl" x="${X(o.ref) + 4}" y="${H - 2}">${vzEsc(o.refLabel || '')}</text>` + g;
    return `<svg width="${w}" height="${H}" role="img" aria-label="${vzEsc(o.title)}">${g}</svg>`;
  }, () => vzTable([o.labelHead || 'Item', o.valueHead || 'Value', ...(rows.some(r => r.count !== undefined) ? [o.countLabel || 'Count'] : [])],
    rows.map(r => [vzEsc(r.label), vzEsc(o.money ? vzMoney(r.v, true) : vzFmt(r.v, o)), ...(r.count !== undefined ? [vzEsc(r.count)] : [])])));
}
