"use strict";
(function () {
  const f = document.getElementById("f"), hidden = document.getElementById("parts-json"), say = document.getElementById("rate-say");
  const cost = f.elements.cost, waste = f.elements.wastage_pct, margin = f.elements.margin_pct;
  const money = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const parts = window.ApexParts(document.getElementById("parts"), document.getElementById("add-part"), work);
  function work() {
    hidden.value = JSON.stringify(parts.get());
    if (parts.get().length) { cost.value = parts.cost(waste.value).toFixed(2); cost.readOnly = true; } else { cost.readOnly = false; }
    const m = parts.num(margin.value), c = parts.num(cost.value);
    say.textContent = c > 0 && m < 100 ? "₹" + money.format(Math.round(c * 1e4 / (100 - m) + 1e-6) / 100) : "–";
  }
  parts.set(JSON.parse(hidden.value || "[]"));
  [cost, waste, margin].forEach((x) => x.addEventListener("input", work));
  work();
})();
