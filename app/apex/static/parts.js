/* The cost build-up editor, shared by the item page and the quotation builder. The server adds it up again on every save. */
"use strict";
window.ApexParts = function (box, addButton, changed) {
  const kinds = box.dataset.kinds.split("|");
  let list = [];
  const num = (v) => { const n = parseFloat(String(v || "").trim().replace(/^\((.*)\)$/, "-$1").replace(/rs\.?|inr|[,\s₹]/gi, "")); return Number.isFinite(n) ? n : 0; };
  function el(tag, props) { return Object.assign(document.createElement(tag), props); }
  function draw() {
    box.replaceChildren(...list.map((p, i) => {
      const row = el("div", { className: "part" });
      const name = el("input", { type: "text", className: "p-name", value: p.name, maxLength: 80, placeholder: "Such as gypsum boards" });
      name.setAttribute("aria-label", "Cost line " + (i + 1) + ", name");
      const kind = el("select", {}); kind.setAttribute("aria-label", "Cost line " + (i + 1) + ", kind");
      kinds.forEach((k) => kind.add(new Option(k, k, false, k === p.kind)));
      const amt = el("input", { type: "text", inputMode: "decimal", value: p.amount, className: "num" }); amt.setAttribute("aria-label", "Cost line " + (i + 1) + ", amount in rupees");
      const x = el("button", { type: "button", className: "icon-btn", textContent: "×" }); x.setAttribute("aria-label", "Remove cost line " + (i + 1));
      name.oninput = () => { p.name = name.value; changed(list); };
      kind.onchange = () => { p.kind = kind.value; changed(list); };
      amt.oninput = () => { p.amount = amt.value; changed(list); };
      x.onclick = () => { list.splice(i, 1); draw(); changed(list); addButton.focus(); };
      row.append(name, x, kind, amt);
      return row;
    }));
  }
  addButton.addEventListener("click", () => { list.push({ name: "", kind: "Material", amount: "" }); draw(); box.lastElementChild.querySelector("input").focus(); });
  return {
    set(v) { list = v; draw(); }, get() { return list; }, num,
    cost(wastage) {
      const mat = list.filter((p) => p.kind === "Material").reduce((s, p) => s + num(p.amount), 0);
      const rest = list.filter((p) => p.kind !== "Material").reduce((s, p) => s + num(p.amount), 0);
      return Math.round((mat + Math.round(mat * num(wastage) + 1e-7) / 100 + rest + 1e-9) * 100) / 100;
    }
  };
};
