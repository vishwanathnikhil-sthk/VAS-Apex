/* Overlay scroll bars: the native bars are hidden so nothing shifts when a bar appears or disappears.
   A thin bar floats over the right (and bottom) edge of whatever is being scrolled, shows while scrolling or
   when the mouse is near that edge, and fades out when not in use. It can be dragged like a normal bar. */
const NATIVE_X = '.items-wrap, main div[style*="overflow-x"], .hscroll';
(function () {
  const root = document.scrollingElement || document.documentElement;
  const mk = cls => { const d = document.createElement('div'); d.className = 'ovsb ' + cls; return d; };
  let v, h, cur = null, hideT = 0, drag = null;
  function canY(el) { return el.scrollHeight - el.clientHeight > 2; }
  function canX(el) { return el.scrollWidth - el.clientWidth > 2; }
  function box(el) {
    if (el === root) return { left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight, width: window.innerWidth, height: window.innerHeight };
    return el.getBoundingClientRect();
  }
  function place(el) {
    const b = box(el);
    if (canY(el)) {
      const th = Math.max(28, b.height * el.clientHeight / el.scrollHeight);
      const top = b.top + (b.height - th) * (el.scrollTop / (el.scrollHeight - el.clientHeight));
      Object.assign(v.style, { display: 'block', top: top + 'px', height: th + 'px', left: (b.right - 10) + 'px' });
    } else v.style.display = 'none';
    if (canX(el) && !(el.matches && el.matches(NATIVE_X))) {      // wide tables have their own thin bar
      const tw = Math.max(28, b.width * el.clientWidth / el.scrollWidth);
      const left = b.left + (b.width - tw) * (el.scrollLeft / (el.scrollWidth - el.clientWidth));
      Object.assign(h.style, { display: 'block', left: left + 'px', width: tw + 'px', top: (b.bottom - 10) + 'px' });
    } else h.style.display = 'none';
  }
  /* the bar belongs to one scrolling box; when that box closes or hides (the search window, a dialog, a menu)
     the bar goes at once instead of fading out over empty space */
  let watchT = 0, offAt = 0;
  function gone(el) {
    if (el === root) return false;
    if (!el.isConnected || !el.getClientRects().length) return true;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || +st.opacity === 0) return true;
    for (let p = el; p && p !== document.body; p = p.parentElement)
      if (p.classList && (p.classList.contains('hidden') || p.hidden)) return true;
    return false;
  }
  function hideNow() {
    clearTimeout(hideT); cancelAnimationFrame(watchT); watchT = 0;
    [v, h].forEach(b => { b.style.transition = 'none'; b.classList.remove('on', 'drag'); b.style.display = 'none'; void b.offsetWidth; b.style.transition = ''; });
    cur = null; drag = null;
  }
  function watch() {
    watchT = 0;
    if (!cur || (!v.classList.contains('on') && performance.now() - offAt > 400)) { watchT = 0; return; }
    if (gone(cur)) return hideNow();
    if (!drag) place(cur);                       // follows the box if it moves (a dialog sliding in, the page reflowing)
    watchT = requestAnimationFrame(watch);
  }
  function show(el, ms) {
    if (!v) return;
    if (gone(el)) return;
    cur = el; place(el);
    v.classList.add('on'); h.classList.add('on');
    if (!watchT) watchT = requestAnimationFrame(watch);
    clearTimeout(hideT);
    if (!drag) hideT = setTimeout(() => { v.classList.remove('on'); h.classList.remove('on'); offAt = performance.now(); }, ms || 900);
  }
  function scroller(t) {
    for (let el = t; el && el !== document.body && el.nodeType === 1; el = el.parentElement) {
      const st = getComputedStyle(el);
      if ((/(auto|scroll)/.test(st.overflowY) && canY(el)) || (/(auto|scroll)/.test(st.overflowX) && canX(el))) return el;
    }
    return canY(root) ? root : null;
  }
  function init() {
    v = mk('ovsb-v'); h = mk('ovsb-h');
    document.body.append(v, h);
    document.addEventListener('scroll', ev => {
      const el = ev.target === document ? root : ev.target;
      if (el && (el === root || el.nodeType === 1)) show(el);
    }, true);
    window.addEventListener('resize', () => cur && place(cur));
    ['keydown', 'mousedown'].forEach(t => document.addEventListener(t, ev => {
      if (ev.target === v || ev.target === h) return;
      setTimeout(() => { if (cur && gone(cur)) hideNow(); }, 0);
    }, true));
    document.addEventListener('mousemove', ev => {
      if (drag || ev.target === v || ev.target === h) return;
      const el = scroller(ev.target); if (!el) return;
      const b = box(el);
      if ((canY(el) && b.right - ev.clientX < 16 && b.right - ev.clientX >= 0) ||
          (canX(el) && b.bottom - ev.clientY < 16 && b.bottom - ev.clientY >= 0)) show(el, 1400);
    }, { passive: true });
    [v, h].forEach(bar => {
      bar.addEventListener('mouseenter', () => { clearTimeout(hideT); v.classList.add('on'); h.classList.add('on'); });
      bar.addEventListener('mouseleave', () => { if (!drag && cur) show(cur, 600); });
      bar.addEventListener('mousedown', ev => {
        if (!cur) return; ev.preventDefault();
        drag = { y: bar === v, start: bar === v ? ev.clientY : ev.clientX, pos: bar === v ? cur.scrollTop : cur.scrollLeft, el: cur };
        bar.classList.add('drag'); clearTimeout(hideT);
      });
    });
    document.addEventListener('mousemove', ev => {
      if (!drag) return;
      const el = drag.el, b = box(el);
      if (drag.y) {
        const th = Math.max(28, b.height * el.clientHeight / el.scrollHeight);
        el.scrollTop = drag.pos + (ev.clientY - drag.start) * (el.scrollHeight - el.clientHeight) / Math.max(1, b.height - th);
      } else {
        const tw = Math.max(28, b.width * el.clientWidth / el.scrollWidth);
        el.scrollLeft = drag.pos + (ev.clientX - drag.start) * (el.scrollWidth - el.clientWidth) / Math.max(1, b.width - tw);
      }
      place(el);
    });
    document.addEventListener('mouseup', () => {
      if (!drag) return;
      drag = null; v.classList.remove('drag'); h.classList.remove('drag');
      if (cur) show(cur, 700);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();

/* Tables wider than their box: fade the edge that has more to scroll to, so it is clear the table continues sideways. */
(function () {
  const SEL = '.items-wrap, main div[style*="overflow-x"], .hscroll';
  function mark(el) {
    const max = el.scrollWidth - el.clientWidth;
    el.classList.toggle('hfade-l', max > 2 && el.scrollLeft > 2);
    el.classList.toggle('hfade-r', max > 2 && el.scrollLeft < max - 2);
  }
  let t = 0;
  const all = () => { cancelAnimationFrame(t); t = requestAnimationFrame(() => document.querySelectorAll(SEL).forEach(mark)); };
  document.addEventListener('scroll', e => { if (e.target.matches && e.target.matches(SEL)) mark(e.target); }, true);
  window.addEventListener('resize', all);
  new MutationObserver(all).observe(document.body, { childList: true, subtree: true });
  all();
})();
