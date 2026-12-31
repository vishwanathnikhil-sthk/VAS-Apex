/* Small behaviours shared by every page. Pages work without the extras; the server checks everything again. */
"use strict";
(function () {
  const $ = (s, r) => (r || document).querySelector(s);
  try { sessionStorage.removeItem("apex-intro"); } catch { /* storage is off */ }      // the opening movement is only for the page right after signing in
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { const f = $("#find"); if (f) { e.preventDefault(); f.focus(); f.select(); } }
    if (e.key === "Escape" && document.body.classList.contains("menu-on")) sideBar(false);
    if (e.key === "F1") { const h = $("#help-link"); if (h) { e.preventDefault(); h.click(); } }
  });
  document.addEventListener("click", (e) => {
    const open = e.target.closest("[data-open]");
    if (open) { const d = document.getElementById(open.dataset.open); if (d) { e.preventDefault(); d.showModal(); const f = $("input:not([type=hidden]), select, textarea", d); if (f) f.focus(); } }
    const shut = e.target.closest("[data-close]");
    if (shut) shut.closest("dialog").close();
    if (e.target.closest("[data-back]")) history.back();
    if (e.target.closest("#menu-open")) sideBar(!document.body.classList.contains("menu-on"));
    if (e.target.closest("[data-menu-shut]")) sideBar(false);
    const row = e.target.closest(".mod[aria-expanded], .sub[aria-expanded]");
    if (row) unfold(row, row.getAttribute("aria-expanded") !== "true");
  });
  /* the sidebar: one module and one sub-module open at a time; arrow keys move and open, as in any tree */
  const sideBar = (on) => { const b = $("#menu-open"); if (!b) return; document.body.classList.toggle("menu-on", on); b.setAttribute("aria-expanded", on); if (on) $(".menu a, .menu button").focus(); else b.focus(); };
  const unfold = (row, on) => {
    const kind = row.classList.contains("mod") ? ".mod" : ".sub";
    row.parentElement.querySelectorAll(":scope > " + kind + "[aria-expanded]").forEach((r) => { const open = r === row && on; r.setAttribute("aria-expanded", open); document.getElementById(r.getAttribute("aria-controls")).hidden = !open; });
  };
  const menu = $(".menu");
  if (menu) menu.addEventListener("keydown", (e) => {
    const rows = [...menu.querySelectorAll("a, button")].filter((r) => r.offsetParent), i = rows.indexOf(document.activeElement), row = rows[i];
    if (i < 0) return;
    const go = { ArrowDown: rows[i + 1], ArrowUp: rows[i - 1], Home: rows[0], End: rows[rows.length - 1] }[e.key];
    if (go) { e.preventDefault(); go.focus(); return; }
    const open = row.getAttribute("aria-expanded");
    if (e.key === "ArrowRight" && open) { e.preventDefault(); if (open === "true") rows[i + 1].focus(); else unfold(row, true); }
    if (e.key === "ArrowLeft") { e.preventDefault(); if (open === "true") unfold(row, false); else { const box = row.closest(".pages, .subs"); const up = box && menu.querySelector("[aria-controls='" + box.id + "']"); if (up) up.focus(); } }
  });
  /* inside the Apex program: its own title bar. Without it these buttons are not on the page. */
  const tell = (what, arg) => { if (window.chrome && window.chrome.webview) window.chrome.webview.postMessage(["apex", JSON.stringify([what, arg || ""]), ""]); };
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-win]"); if (!b) return;
    if (b.dataset.win === "close") { const ask = new Event("beforeunload", { cancelable: true }); window.dispatchEvent(ask); if (ask.defaultPrevented && !confirm("Close Apex without saving what you typed?")) return; }
    tell(b.dataset.win); });
  document.querySelectorAll("[data-edge]").forEach((x) => {
    let from = null;
    x.addEventListener("pointerdown", (e) => { from = [e.screenX, e.screenY]; x.setPointerCapture(e.pointerId); tell("grab"); });
    x.addEventListener("pointermove", (e) => { if (from) tell("pull", [x.dataset.edge, e.screenX - from[0], e.screenY - from[1]]); });
    ["pointerup", "pointercancel"].forEach((n) => x.addEventListener(n, () => { from = null; }));
  });
  /* one press, one save */
  document.addEventListener("submit", (e) => {
    const f = e.target;
    if (f.dataset.sent) { e.preventDefault(); return; }
    if (f.method === "post" && !e.defaultPrevented) { f.dataset.sent = "1"; setTimeout(() => { delete f.dataset.sent; }, 60000); }      // until the next page is here; a minute at most, for a press on Stop
  });
  window.addEventListener("pageshow", (e) => { if (e.persisted) document.querySelectorAll("form[data-sent]").forEach((f) => { delete f.dataset.sent; }); });
  /* warn before leaving a form that was changed */
  let dirty = false;
  document.querySelectorAll("form[data-guard]").forEach((f) => { f.addEventListener("input", () => { dirty = true; }); f.addEventListener("submit", () => { dirty = false; }); });
  window.addEventListener("beforeunload", (e) => { if (dirty) e.preventDefault(); });
  /* GSTIN checked as it is typed (X13) */
  const g = $("[data-gstin]");
  if (g) {
    const say = $("#gstin-say"), state = $("[name=state_code]");
    const check = async () => {
      const v = g.value.trim();
      if (!v) { say.textContent = "Leave blank if the customer is unregistered."; g.removeAttribute("aria-invalid"); return; }
      if (v.length < 15) { say.textContent = v.length + " of 15 characters"; return; }
      try {
        const r = await (await fetch("/gstin?v=" + encodeURIComponent(v))).json();
        if (g.value.trim() !== v) return;                          // typed again meanwhile
        say.textContent = r.ok ? "Valid, " + r.message : r.message;
        g.setAttribute("aria-invalid", String(!r.ok));
        if (r.ok && state) state.value = r.state_code;
      } catch { say.textContent = "Could not check now. It is checked again when you save."; }
    };
    g.addEventListener("input", check); check();
  }
  /* inside the Apex window: tell it which page this is, and let it open sales, purchase and billing pages */
  let up = null;
  try { up = window.parent !== window && window.parent.apexGo ? window.parent : null; } catch { up = null; }
  if (up) {
    up.apexShown(location.pathname + location.search);
    if (up.sentenceWords) for (const b of document.querySelectorAll(".btn, .acts button, nav.tabs a, dialog h2, .step")) for (const n of b.childNodes) if (!b.matches(".keepcase") && n.nodeType === 3 && n.nodeValue.trim()) n.nodeValue = up.sentenceWords(n.nodeValue, true);
    const lead = $("[data-go]");
    if (lead) { up.apexGo(lead.dataset.go, lead.dataset.more ? JSON.parse(lead.dataset.more) : null); return; }
    document.addEventListener("click", (e) => { const a = e.target.closest("a[href^='/app/#']"); if (a) { e.preventDefault(); up.apexGo(decodeURIComponent(a.getAttribute("href").slice(6))); } });
    document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && up.openCmdk) { e.preventDefault(); up.openCmdk(); } });
  }
  const err = $(".note.bad"); if (err) { err.setAttribute("tabindex", "-1"); err.focus(); }
  if (document.body.dataset.signedOut) { try { Object.keys(localStorage).filter((k) => k.startsWith("apex-draft-")).forEach((k) => localStorage.removeItem(k)); } catch { /* storage is off */ } }
})();
