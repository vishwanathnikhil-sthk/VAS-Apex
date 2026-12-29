/* Rows typed in a form: add, remove, move with Enter, and a running total. The server works every figure out again. */
"use strict";
(function () {
  const money = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const num = (v) => { const n = parseFloat(String(v || "").trim().replace(/^\((.*)\)$/, "-$1").replace(/rs\.?|inr|[,\s₹]/gi, "")); return Number.isFinite(n) ? n : 0; };
  document.querySelectorAll("[data-rows]").forEach((box) => {
    const body = box.querySelector("tbody"), tpl = box.querySelector("template"), out = box.querySelector("[data-total]");
    const val = (r, n) => { const e = r.querySelector("[name=" + n + "]"); return e ? num(e.value) : 0; };
    const sum = () => {
      if (!out) return;
      const how = out.dataset.total, rs = [...body.rows];
      if (how === "drcr") { const d = rs.reduce((a, r) => a + val(r, "dr"), 0), c = rs.reduce((a, r) => a + val(r, "cr"), 0); out.textContent = Math.abs(d - c) < 0.005 ? "Balanced at ₹" + money.format(d) : "Differs by ₹" + money.format(Math.abs(d - c)); return; }
      if (how === "amount") { out.textContent = "₹" + money.format(rs.reduce((a, r) => a + val(r, "amount"), 0)); return; }
      let base = 0, tax = 0;
      rs.forEach((r) => { const a = Math.round((val(r, "qty") * val(r, "rate") * (1 - num(r.dataset.disc) / 100) + Number.EPSILON) * 100) / 100; base += a; tax += Math.round((a * (r.dataset.gst ? num(r.dataset.gst) : val(r, "gst_pct")) / 100 + Number.EPSILON) * 100) / 100; const c = r.querySelector("[data-amount]"); if (c) c.textContent = a ? money.format(a) : ""; });
      out.textContent = "₹" + money.format(base) + " excluding GST, ₹" + money.format(tax) + " GST";
    };
    const add = () => { body.appendChild(tpl.content.cloneNode(true)); const r = body.rows[body.rows.length - 1]; const f = r.querySelector("input:not([type=hidden]), select"); if (f) f.focus(); sum(); };
    box.addEventListener("click", (e) => {
      if (e.target.closest("[data-add]")) add();
      const x = e.target.closest("[data-remove]");
      if (x) { const r = x.closest("tr"), next = r.nextElementSibling || r.previousElementSibling; r.remove(); if (!body.rows.length && tpl) add(); else if (next) { const f = next.querySelector("input:not([type=hidden]), select"); if (f) f.focus(); } sum(); box.dispatchEvent(new Event("input", { bubbles: true })); }
    });
    box.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || !e.target.matches("tbody input")) return;
      e.preventDefault();
      const r = e.target.closest("tr"), i = [...r.cells].indexOf(e.target.closest("td")), n = r.nextElementSibling;
      if (n) { const f = n.cells[i] && n.cells[i].querySelector("input:not([type=hidden])"); if (f) { f.focus(); f.select(); } } else if (tpl) add();
    });
    box.addEventListener("input", sum);
    sum();
  });
  /* "pay in full" buttons beside open bills */
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-fill]"); if (b) { const f = b.closest("tr").querySelector("[name=pay]"); f.value = b.dataset.fill; f.dispatchEvent(new Event("input", { bubbles: true })); f.focus(); } });
})();
