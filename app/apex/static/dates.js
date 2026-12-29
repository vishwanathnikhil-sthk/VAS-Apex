/* Dates are typed and shown as 07-Dec-2026 on every page. The browser's own date box stays behind it: it holds the value that is sent, and its calendar. */
"use strict";
(function () {
  const MON = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
  const show = (iso) => { const p = /^(\d{4})-(\d\d)-(\d\d)$/.exec(iso || ""); return p ? p[3] + "-" + MON[p[2] - 1].replace(/^./, (c) => c.toUpperCase()) + "-" + p[1] : ""; };
  const iso = (y, m, d) => {
    y = +y < 100 ? +y + 2000 : +y;
    const t = new Date(Date.UTC(y, m - 1, +d));
    return t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === +d && y >= 1990 && y <= 2100 ? t.toISOString().slice(0, 10) : "";
  };
  const read = (v) => {                                     // day first, as in India
    const s = v.trim().toLowerCase(), now = new Date();
    if (s === "t" || s === "today") return iso(now.getFullYear(), now.getMonth() + 1, now.getDate());
    let p = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
    if (p) return iso(p[1], p[2], p[3]);
    p = /^(\d{1,2})[\s\-./]*([a-z]{3,9})[\s\-./,]*(\d{4}|\d{2})?$/.exec(s);
    if (p) { const m = MON.indexOf(p[2].slice(0, 3)); return m < 0 ? "" : iso(p[3] || now.getFullYear(), m + 1, p[1]); }
    p = /^(\d{1,2})[-./](\d{1,2})(?:[-./](\d{4}|\d{2}))?$/.exec(s);
    return p ? iso(p[3] || now.getFullYear(), p[2], p[1]) : "";
  };
  const make = (box) => {
    const wrap = document.createElement("span"), t = document.createElement("input"), b = document.createElement("button");
    wrap.className = "dfield"; t.type = "text"; t.placeholder = "DD-Mon-YYYY"; t.autocomplete = "off"; t.required = box.required; t.disabled = b.disabled = box.disabled; t.value = show(box.value);
    if (box.getAttribute("aria-label")) t.setAttribute("aria-label", box.getAttribute("aria-label"));
    b.type = "button"; b.className = "dpick"; b.tabIndex = -1; b.setAttribute("aria-label", "Open the calendar");
    box.replaceWith(wrap); wrap.append(t, b, box); box.required = false; box.tabIndex = -1; box.setAttribute("aria-hidden", "true"); box.setAttribute("aria-label", "Calendar");
    const limits = () => (box.min && box.value < box.min ? "Enter " + show(box.min) + " or a later date." : box.max && box.value > box.max ? "Enter " + show(box.max) + " or an earlier date." : "");
    const take = () => { const v = read(t.value); box.value = v; t.setCustomValidity(t.value.trim() && !v ? "Enter a date, such as 07-Dec-2026." : v ? limits() : ""); };
    t.addEventListener("input", take);
    t.addEventListener("blur", () => { if (box.value) t.value = show(box.value); });
    box.addEventListener("change", () => { t.value = show(box.value); t.setCustomValidity(box.value ? limits() : ""); t.dispatchEvent(new Event("input", { bubbles: true })); });
    b.addEventListener("click", () => { try { box.showPicker(); } catch { t.focus(); } });
  };
  document.querySelectorAll('input[type="date"]').forEach(make);
})();
