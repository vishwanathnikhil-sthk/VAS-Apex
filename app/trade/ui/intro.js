/* The second half of the way in (the first is apex/static/gate.js). It runs before anything is painted: the screen stays dark with the Apex mark in the
   middle while the first page loads. Then the mark flies to its place at the top left, and the dashboard opens from the middle.
   Any click or key ends it. Nothing waits for it, and after 6 seconds the page is shown whatever happened. */
const AXI = { on: false, box: null };
(() => {
  let t = 0; try { t = +sessionStorage.getItem('apex-intro'); sessionStorage.removeItem('apex-intro'); } catch (e) { return; }      // storage is off: no movement
  if (!t || Date.now() - t > 15000 || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  AXI.on = true; document.documentElement.classList.add('axintro');
  const box = AXI.box = document.createElement('div'); box.id = 'axIntro'; box.setAttribute('aria-hidden', 'true');
  const mark = document.createElement('img'); mark.src = 'apex-mark.svg'; mark.alt = ''; box.append(mark); document.documentElement.append(box);
  AXI.end = () => { if (!AXI.on) return; AXI.on = false; clearTimeout(AXI.t); removeEventListener('keydown', AXI.end, true); box.remove(); document.documentElement.classList.remove('axintro'); };
  box.addEventListener('pointerdown', AXI.end); addEventListener('keydown', AXI.end, true); AXI.t = setTimeout(AXI.end, 6000);
  /* called when the first page is painted. It gives nothing back: the dashboard opens under the mark while it flies */
  AXI.go = () => {
    if (!AXI.on || AXI.gone) return; AXI.gone = true;
    const m = mark.getBoundingClientRect(), to = ['#brandLogo', '.v5side img'].map(s => document.querySelector(s)).filter(Boolean).map(e => e.getBoundingClientRect()).find(r => r.width && r.top >= 0), how = { fill: 'both', easing: 'cubic-bezier(.65,0,.35,1)' };
    box.classList.add('go'); box.animate([{ backgroundColor: '#191919' }, { backgroundColor: 'rgba(25,25,25,0)' }], { ...how, duration: 320 });
    const fly = mark.animate(to ? [{ transform: 'none' }, { transform: `translate(${to.left - m.left}px,${to.top - m.top}px) scale(${m.width ? to.width / m.width : 1})` }] : [{ opacity: 1 }, { opacity: 0 }], { ...how, duration: to ? 760 : 260 });
    fly.finished.then(AXI.end, AXI.end);
  };
})();
