/* The sign-in screen: twelve of VijethaArc's kinds of project, in thin lines, behind a white card (rooms.js draws them). A light follows the pointer and
   shows the finished rooms where it falls. When the pointer rests, the light goes slowly from room to room.
   After a correct password every room lights up, the card closes into the Apex mark, and the dashboard opens from it (trade/ui/intro.js).
   With "less motion" set in Windows nothing moves by itself. 30 frames a second at most, and none while the window is hidden. */
(() => {
  const gate = document.getElementById("gate"), back = gate && gate.querySelector("canvas"); if (!back) return;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches, all = document.createElement("canvas"), light = document.createElement("canvas"), bg = back.getContext("2d"), lg = light.getContext("2d");
  all.className = "all"; light.className = "light"; light.setAttribute("aria-hidden", "true"); all.setAttribute("aria-hidden", "true"); back.after(all, light);
  let scene, mask, dpr = 1, R = 0, x = 0, y = 0, aim = null, seen = -1e9, last = 0, on = true, later = 0; const ORDER = [3, 4, 6, 10, 7, 11, 9, 8, 5, 2, 1, 0], PACE = 5200;
  const build = () => {
    dpr = Math.min(2, devicePixelRatio || 1); scene = ApexRooms.draw(innerWidth, innerHeight, dpr); R = Math.round(scene.reach); [back, all].forEach((c) => { c.width = scene.lines.width; c.height = scene.lines.height; }); bg.drawImage(scene.lines, 0, 0); all.getContext("2d").drawImage(scene.lit, 0, 0);
    light.width = light.height = 2 * R * dpr; light.style.width = light.style.height = `${2 * R}px`; mask = lg.createRadialGradient(R * dpr, R * dpr, 0, R * dpr, R * dpr, R * dpr); [[0, 1], [0.55, 0.88], [1, 0]].forEach(([p, v]) => mask.addColorStop(p, `rgba(0,0,0,${v})`));
    if (!aim) [x, y] = scene.middles[ORDER[0]]; draw();
  };
  const draw = () => {      // the finished picture, cut to the round of light
    const s = light.width, l = Math.round((x - R) * dpr), t = Math.round((y - R) * dpr); lg.globalCompositeOperation = "source-over"; lg.clearRect(0, 0, s, s); lg.drawImage(scene.lit, -l, -t); lg.globalCompositeOperation = "destination-over"; lg.fillStyle = "rgba(217,85,31,.1)"; lg.fillRect(0, 0, s, s);
    lg.globalCompositeOperation = "destination-in"; lg.fillStyle = mask; lg.fillRect(0, 0, s, s); light.style.transform = `translate(${l / dpr}px,${t / dpr}px)`;
  };
  const loop = (t) => {
    if (!on) return; requestAnimationFrame(loop); if (document.hidden || t - last < 33) return; last = t;
    const own = aim && t - seen < 4000, [ax, ay] = own ? aim : scene.middles[ORDER[Math.floor(t / PACE) % ORDER.length]], ease = own ? 0.2 : 0.045, dx = (ax - x) * ease, dy = (ay - y) * ease; if (Math.hypot(dx, dy) < 0.05) return; x += dx; y += dy; draw();
  };
  addEventListener("pointermove", (e) => { if (!on || e.target.closest && e.target.closest("main")) return; aim = [e.clientX, e.clientY]; seen = performance.now(); if (still) { [x, y] = aim; draw(); } });
  addEventListener("resize", () => { if (!on) return; clearTimeout(later); later = setTimeout(build, 120); });
  build(); if (!still) requestAnimationFrame(loop);

  /* the way in: the answer is asked for in the background, so the card can close while the dashboard is fetched */
  const close = async () => {
    on = false; await all.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 380, fill: "forwards", easing: "ease-out" }).finished; await new Promise((r) => setTimeout(r, 140));
    const card = gate.querySelector("main"), mark = gate.querySelector(".gate-brand img"), c = card.getBoundingClientRect(), m = mark.getBoundingClientRect(), paper = document.createElement("div"), dark = document.createElement("div"), fly = mark.cloneNode(), s = 72, cx = innerWidth / 2, cy = innerHeight / 2, how = { duration: 480, fill: "both", easing: "cubic-bezier(.65,0,.35,1)" };
    paper.className = "fly paper"; fly.className = "fly"; paper.style.left = `${c.left}px`; paper.style.top = `${c.top}px`; paper.style.width = `${c.width}px`; paper.style.height = `${c.height}px`; dark.className = "fly back"; gate.append(dark, paper, fly); gate.classList.add("shut");
    dark.animate([{ opacity: 0 }, { opacity: 1 }], how);      // the rooms go dark, so the next page begins on the same plain dark
    paper.animate([{ transform: "none", opacity: 1 }, { opacity: 1, offset: 0.7 }, { transform: `translate(${cx - c.left - c.width / 2}px,${cy - c.top - c.height / 2}px) scale(${s / c.width},${s / c.height})`, opacity: 0 }], how);
    return fly.animate([{ transform: `translate(${m.left}px,${m.top}px)` }, { transform: `translate(${cx - s / 2}px,${cy - s / 2}px) scale(${m.width ? s / m.width : 1})` }], how).finished;
  };
  let busy = false;
  gate.addEventListener("submit", async (e) => {
    const f = e.target; if (!f.matches("[data-sign-in]") || still || !f.animate) return;
    e.preventDefault(); if (busy) return; busy = true;
    try {
      const r = await fetch("/sign-in", { method: "POST", body: new URLSearchParams(new FormData(f)), credentials: "same-origin", redirect: "manual" });
      if (r.type === "opaqueredirect") {
        const to = new URL(f.elements.next.value || "/", location.href), home = to.origin === location.origin && ["/", "/app", "/app/"].includes(to.pathname), skip = new Promise((go) => ["pointerdown", "keydown"].forEach((n) => addEventListener(n, () => go(true), { once: true, capture: true })));
        const cut = await Promise.race([close(), skip]);      // a click or a key goes straight on
        try { if (home && cut !== true) sessionStorage.setItem("apex-intro", String(Date.now())); else sessionStorage.removeItem("apex-intro"); } catch { /* storage is off: it opens without the movement */ }
        location.replace("/sign-in?next=" + encodeURIComponent(f.elements.next.value || "/")); return;      // signed in now, so this leads on to the page
      }
      const page = new DOMParser().parseFromString(await r.text(), "text/html"), said = page.querySelector(".note.bad") || page.querySelector("main > p:not(.quiet), main > :not(.gate-brand, form) p:not(.quiet)");
      gate.querySelectorAll("main .note").forEach((n) => n.remove()); const n = document.createElement("div"); n.className = "note bad"; n.setAttribute("role", "alert"); n.textContent = said ? said.textContent : "The action could not be completed. Try again."; f.before(n);
      f.elements.password.value = ""; f.elements.password.focus(); gate.querySelector("main").animate([0, -7, 6, -4, 2, 0].map((x) => ({ transform: `translateX(${x}px)` })), { duration: 320 });
    } catch { location.reload(); }
    busy = false;
  });
})();
