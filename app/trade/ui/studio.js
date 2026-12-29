/* Print Preview & Layout (v2.11): every PDF setting sits beside the page it changes - paper and orientation in the
   header; font sizes of each part, each column's font size and width on the right - and the page redraws as you
   change them. The editor itself holds only the document's data. Sizes left at the team default are shown plain;
   changed ones are marked and can be reset one by one or all together. */
const PV = { t: 0 };
function renderStudio() {
  const side = $('#pvSide');
  const ok = S.view === 'editor' && !!S.q;
  side.classList.toggle('hidden', !ok);
  $('#pvModal').classList.toggle('withside', ok);
  if (!ok) return;
  const locked = $('#view-editor').classList.contains('locked') || document.body.classList.contains('ro-edit');
  const secs = S.init.font_sections || [];
  const own = Object.keys(S.q.font_sizes || {}).length + Object.keys(S.q.col_font_pt || {}).length + Object.keys(S.q.col_widths_mm || {}).length;
  const cols = (S.calc && S.calc.pdf_widths && S.calc.pdf_widths.columns) || [];
  const colRows = ['sno', ...ITEM_COLS().map(c => c.tk), 'amount'].map(tk => {
    const key = pdfKey(tk), w = cols.find(c => c.key === key), fixed = (S.q.col_widths_mm || {})[key];
    const title = tk.startsWith('x') ? (S.q.extra_headers || [])[+tk.slice(1)] || 'Extra' : titleOf(tk);
    return `<tr><td>${esc(title)}</td><td>${fsInput(`data-fs="${tk}"`, fsOf(tk), !!(S.q.col_font_pt || {})[key], 'Font size of this column (pt)')}</td>
      <td>${key === 'desc' ? `<span class="muted small" title="The description takes the remaining width">${w ? w.mm + ' mm' : 'rest'}</span>`
        : `<input type="number" class="fsin${fixed ? ' changed' : ''}" data-wmm="${key}" step="0.5" min="5" value="${esc(fixed || '')}" placeholder="${w ? w.mm : 'auto'}" title="Width in the PDF (mm); empty = automatic"><span class="pt">mm</span>`}</td></tr>`;
  }).join('');
  side.innerHTML = `<div class="pvs-h"><b>Layout</b><span class="small muted">${own ? own + ' changed' : 'team defaults'}</span>
      ${own && !locked ? '<button class="btn sm" id="pvReset" title="Back to the team defaults (Settings › Documents & PDF Defaults)">Reset all</button>' : ''}</div>
    ${locked ? '<p class="small muted" style="margin:0 0 10px">This document is locked; its layout cannot be changed.</p>' : ''}
    <fieldset ${locked ? 'disabled' : ''}>
    <div class="pvs-sec"><div class="pvh">Font sizes (pt)</div>
      ${secs.map(x => `<div class="fontrow"><span>${esc(x.label)}</span>${secBox(x.key)}</div>`).join('')}</div>
    <div class="pvs-sec"><div class="pvh">Columns: font (pt) and width (mm)</div>
      <table class="pvcols"><thead><tr><th>Column</th><th>Font</th><th>Width</th></tr></thead><tbody>${colRows}</tbody></table>
      <p class="small muted" style="margin:6px 0 0">${S.calc && S.calc.pdf_widths ? `${S.calc.pdf_widths.orientation === 'landscape' ? 'Landscape' : 'Portrait'} page, ${S.calc.pdf_widths.page_width_mm} mm usable width. ` : ''}Empty width = automatic.</p></div>
    </fieldset>`;
  const r = $('#pvReset');
  if (r) r.onclick = () => { S.q.font_sizes = {}; S.q.col_font_pt = {}; S.q.col_widths_mm = {}; delete S.q.header_font_pt; setDirty(true); layoutChanged(); toast('Layout back to the team defaults'); };
}
/* any change: recalculate, redraw the side panel, and redraw the page shortly after the last change */
function layoutChanged() {
  recalc().then(renderStudio);
  clearTimeout(PV.t); PV.t = setTimeout(() => { if (!$('#pvModal').classList.contains('hidden')) _showPreview(); }, 650);
}
$('#pvSide').addEventListener('change', e => {
  const el = e.target;
  if (el.dataset.sec !== undefined) return setTimeout(layoutChanged, 0);         // the editor's own listener stores it first
  if (el.dataset.fs !== undefined) {
    S.q.col_font_pt = S.q.col_font_pt || {};
    const key = pdfKey(el.dataset.fs), v = Number(el.value);
    if (!el.value || !(v >= 6 && v <= 24) || Math.abs(v - colDefFs(el.dataset.fs)) < 0.05) delete S.q.col_font_pt[key]; else S.q.col_font_pt[key] = Math.round(v * 10) / 10;
    setDirty(true); renderItems(); layoutChanged();
  }
  if (el.dataset.wmm !== undefined) {
    S.q.col_widths_mm = S.q.col_widths_mm || {};
    const v = Number(el.value);
    if (v > 0) S.q.col_widths_mm[el.dataset.wmm] = el.value; else delete S.q.col_widths_mm[el.dataset.wmm];
    setDirty(true); layoutChanged();
  }
});
onHook('preview:before', async () => { await recalc(); renderStudio(); });
$('#edPdf').onclick = () => showPreview();
// other previews (RA bill, receipt) have no layout panel
onHook('previewdoc:before', () => { $('#pvSide').classList.add('hidden'); $('#pvModal').classList.remove('withside'); });
$('#btnOpenStudio').onclick = () => { if (typeof closePop === 'function') closePop(false); showPreview(); };
// the editor no longer shows the grey font row above the table
S.showFs = false;
onHook('items:before', () => { S.showFs = false; });
