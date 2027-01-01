/* The quotation builder. It holds what is typed; every figure shown comes back from the server, so there is one set of rules. */
"use strict";
(function () {
  const $ = (id) => document.getElementById(id), box = $("builder"), body = $("rows"), state = $("state"), say = $("say");
  const doc = JSON.parse($("data").textContent), lists = JSON.parse($("lists").textContent), csrf = box.dataset.csrf;
  const KEY = "apex-draft-" + doc.id + "-" + box.dataset.user, HEAD = ["title", "site", "dated", "valid_until", "terms", "disc_pct"];
  const money = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  let lines = doc.lines, rev = doc.rev, picked = -1, dirty = false, seq = 0, timer = 0, saving = null;
  const parts = window.ApexParts($("parts"), $("add-part"), () => { const x = lines[picked]; if (!x) return; x.parts = parts.get(); recost(x); touch(); });
  const num = parts.num, el = (t, p, ...kids) => { const e = Object.assign(document.createElement(t), p); e.append(...kids); return e; };
  const isItem = (x) => x && x.kind === "item";

  function message(text, kind, action) {
    say.replaceChildren();
    if (!text) return;
    const n = el("div", { className: "note " + (kind || "bad") }, text);
    if (action) n.append(" ", el("button", { type: "button", className: "link", textContent: action[0], onclick: action[1] }));
    say.append(n);
  }
  async function call(url, data, form) {
    let r;
    try { r = await fetch(url, { method: "POST", headers: form ? { "X-CSRF": csrf } : { "Content-Type": "application/json", "X-CSRF": csrf }, body: form || JSON.stringify(data), signal: AbortSignal.timeout(form ? 90000 : 15000) }); }
    catch { throw new Error("Apex could not be reached. Your entries are retained on this PC. Check the network, then save again."); }
    const out = await r.json().catch(() => ({ error: "Apex gave an answer that could not be read. Try again." }));
    if (!r.ok) throw Object.assign(new Error(out.error || "The action could not be completed."), out);
    return out;
  }

  /* ---- typing */
  function touch(quietly) {
    dirty = true; state.textContent = "Not saved yet"; state.className = "save-state bad";
    try { localStorage.setItem(KEY, JSON.stringify({ rev, at: new Date().toISOString(), head: head(), lines })); } catch { /* storage is full or off: saving still works */ }
    if (!quietly) { clearTimeout(timer); timer = setTimeout(figure, 250); }
  }
  function head() { return Object.fromEntries(HEAD.map((k) => [k, $("h-" + k).value])); }
  function recost(x) {
    if (!x.parts.length) return;
    x.cost = parts.cost(x.wastage_pct).toFixed(2);
    const c = row(picked); if (c) c.querySelector("[data-k=cost]").value = x.cost;
  }
  const row = (i) => body.children[i];

  function draw(focus) {
    body.replaceChildren(...lines.map((x, i) => (x.kind === "section" ? sectionRow(x, i) : itemRow(x, i))));
    if (!lines.length) body.append(el("tr", {}, el("td", { colSpan: 9, className: "empty", textContent: "Add a section to begin, or read the customer’s Excel BoQ." })));
    body.querySelectorAll("textarea").forEach(grow);
    if (picked >= lines.length) picked = -1;
    pick(picked, true);
    if (focus) { const r = row(focus[0]), t = r && r.querySelector("[data-k=" + focus[1] + "]"); if (t) { t.focus(); if (t.select && t.tagName === "INPUT") t.select(); } }
    figure();
  }
  function grow(t) { t.style.height = "auto"; t.style.height = Math.max(32, t.scrollHeight + 2) + "px"; }
  function cell(cls, ...kids) { return el("td", { className: cls || "" }, ...kids); }
  function input(x, i, k, label, extra) {
    const e = el("input", Object.assign({ type: "text", value: x[k] }, extra)); e.dataset.k = k; e.setAttribute("aria-label", "Line " + (i + 1) + ", " + label);
    e.addEventListener("input", () => { x[k] = e.value; touch(); }); return e;
  }
  function select(x, i, k, label, opts) {
    const e = el("select", {}); e.dataset.k = k; e.setAttribute("aria-label", "Line " + (i + 1) + ", " + label);
    if (!opts.some((o) => o[0] === x[k])) opts = [[x[k], x[k] || "Choose"], ...opts];
    opts.forEach((o) => e.add(new Option(o[1], o[0], false, o[0] === x[k]))); e.addEventListener("change", () => { x[k] = e.value; touch(); }); return e;
  }
  function remover(i) { const b = el("button", { type: "button", className: "icon-btn", textContent: "×", onclick: () => remove(i) }); b.setAttribute("aria-label", "Remove line " + (i + 1)); return cell("c-x", b); }
  function area(x, i) {
    const t = el("textarea", { rows: 1, value: x.descr, maxLength: 4000 }); t.dataset.k = "descr"; t.setAttribute("aria-label", "Line " + (i + 1) + ", description");
    t.addEventListener("input", () => { x.descr = t.value; grow(t); touch(true); }); return t;
  }
  function sectionRow(x, i) {
    const tr = el("tr", { className: "section" });
    const amt = cell("num"); amt.dataset.out = "amount";
    const ln = cell(""); ln.colSpan = 4; ln.append(select(x, i, "line", "service line", Object.entries(lists.lines)));
    const mar = cell("num"); mar.dataset.out = "margin";
    tr.append(cell("", el("span", { textContent: x.no || "" })), cell("", input(x, i, "descr", "section name", { maxLength: 200 })), ln, mar, amt, remover(i));
    tr.children[0].dataset.out = "no"; return tr;
  }
  function itemRow(x, i) {
    const tr = el("tr", {}), margin = el("input", { type: "text", inputMode: "decimal", value: "" });
    margin.dataset.k = "margin"; margin.setAttribute("aria-label", "Line " + (i + 1) + ", margin percent");
    margin.addEventListener("change", () => {
      const m = num(margin.value), c = num(x.cost);
      if (c <= 0) { message("Line " + (x.no || i + 1) + " has no cost yet. Enter the cost first, then the margin.", "warn"); return; }
      if (m >= 100 || m < -900) { message("Margin must be below 100%.", "warn"); return; }
      x.rate = (Math.round(c * 1e4 / (100 - m) + 1e-6) / 100).toFixed(2); tr.querySelector("[data-k=rate]").value = x.rate; message(""); touch();
    });
    const cost = input(x, i, "cost", "our cost", { inputMode: "decimal" });
    cost.addEventListener("focus", () => { cost.readOnly = x.parts.length > 0; cost.title = cost.readOnly ? "Added up from the cost lines on the right" : ""; });
    const amt = cell("num"); amt.dataset.out = "amount";
    tr.append(cell("", input(x, i, "no", "number", { maxLength: 20 })), cell("", area(x, i)), cell("num", input(x, i, "qty", "quantity", { inputMode: "decimal" })), cell("", select(x, i, "unit", "unit", lists.units.map((u) => [u, u]))),
      cell("num", cost), cell("num c-m", margin), cell("num", input(x, i, "rate", "rate", { inputMode: "decimal" })), amt, remover(i));
    tr.addEventListener("focusin", () => pick(i)); return tr;
  }
  function pick(i, force) {
    if (i === picked && !force) return;
    if (row(picked)) row(picked).removeAttribute("aria-selected");
    picked = i; const x = lines[i], on = isItem(x);
    $("side-none").hidden = on; $("side-body").hidden = !on;
    $("side-head").textContent = on ? "How " + (x.no || "this item") + " is priced" : "Item price build-up";
    if (!on) return;
    row(i).setAttribute("aria-selected", "true");
    $("s-make").value = x.make; $("s-hsn").value = x.hsn; $("s-wastage").value = x.wastage_pct; parts.set(x.parts);
    const rates = lists.gst.includes(x.gst_pct) ? lists.gst : [x.gst_pct, ...lists.gst]; $("s-gst").replaceChildren(...rates.map((g) => new Option(g + "%", g, false, g === x.gst_pct)));
  }
  [["s-make", "make"], ["s-hsn", "hsn"], ["s-wastage", "wastage_pct"]].forEach(([id, k]) => $(id).addEventListener("input", () => { const x = lines[picked]; if (!x) return; x[k] = $(id).value; if (k === "wastage_pct") recost(x); touch(); }));
  $("s-gst").addEventListener("change", () => { const x = lines[picked]; if (x) { x.gst_pct = $("s-gst").value; touch(); } });
  HEAD.forEach((k) => $("h-" + k).addEventListener("input", () => touch(k !== "disc_pct")));

  /* ---- figures, always from the server */
  async function figure() {
    const mine = ++seq;
    try {
      const out = await call("/quotes/calc", { id: doc.id, disc_pct: $("h-disc_pct").value, lines });
      if (mine === seq) { show(out.figures, out.numbers); if (say.dataset.calc) { message(""); delete say.dataset.calc; } }
    } catch (e) { if (mine === seq) { message(e.message, "warn"); say.dataset.calc = "1"; } }
  }
  function show(t, numbers) {
    let sec = null, cost = 0, sum = 0; const keep = 1 - num($("h-disc_pct").value) / 100;
    const close = () => { if (sec) { sec.querySelector("[data-out=amount]").textContent = money.format(sum); sec.querySelector("[data-out=margin]").textContent = cost && sum * keep > 0 ? ((sum * keep - cost) * 100 / (sum * keep)).toFixed(1) + "%" : ""; } };
    lines.forEach((x, i) => {
      const r = row(i), f = t.lines[i]; if (!r || !f) return;
      if (x.kind === "section") { close(); sec = r; cost = 0; sum = 0; r.querySelector("[data-out=no]").textContent = numbers[i]; x.no = numbers[i]; return; }
      cost += num(x.qty) * num(x.cost); sum += num(f.amount);
      r.querySelector("[data-out=amount]").textContent = money.format(f.amount);
      const m = r.querySelector("[data-k=margin]"); if (document.activeElement !== m) m.value = f.margin === null ? "" : f.margin;
      const td = m.parentElement; td.classList.toggle("low", f.low); m.title = f.low ? "Below " + box.dataset.min + "%, so it needs approval" : "";
      r.querySelector("[data-k=no]").placeholder = numbers[i];
    });
    close();
    const facts = [["Excluding GST", money.format(t.taxable)]];
    if (num(t.discount)) facts.unshift(["Items", money.format(t.subtotal)], ["Discount", "−" + money.format(t.discount)]);
    t.tax_rows.filter((r) => r.rate !== "0").forEach((r) => facts.push([r.label, money.format(r.amount)]));
    if (num(t.round_off)) facts.push(["Round off", money.format(t.round_off)]);
    facts.push(["Total", "₹" + money.format(t.grand), "total"], ["Cost", money.format(t.cost)], ["Margin", t.margin === null ? "Not known" : t.margin + "%" + (t.margin_low ? ", low" : ""), "total"]);
    t.by_line.length > 1 && t.by_line.forEach((b) => facts.push([lists.lines[b.line], b.margin === null ? "Not known" : b.margin + "%"]));
    $("totals").replaceChildren(...facts.map(([a, b, c]) => el("div", { className: c || "" }, el("dt", { textContent: a }), el("dd", { textContent: b }))));
  }

  /* ---- lines */
  const blank = () => ({ kind: "item", no: "", descr: "", make: "", hsn: "", unit: lists.units[0], qty: "1", cost: "0", rate: "0", gst_pct: lists.gst.includes("18") ? "18" : lists.gst[0], parts: [], wastage_pct: "0", item_id: null });
  const section = (line, name) => ({ kind: "section", line, descr: name || lists.lines[line], no: "" });
  function insert(x) { if (!lines.length && x.kind === "item") lines.push(section(Object.keys(lists.lines)[0])); const at = picked >= 0 ? picked + 1 : lines.length; lines.splice(at, 0, x); picked = at; touch(true); draw([at, "descr"]); }
  function remove(i) { const gone = lines.splice(i, 1)[0]; if (picked >= i) picked -= 1; touch(true); draw(); const after = lines[i - 1]; message("Line removed.", "ok", ["Undo", () => { const at = after ? lines.indexOf(after) + 1 : 0; lines.splice(at, 0, gone); picked = at; message(""); touch(true); draw([at, "descr"]); }]); }
  $("b-item").onclick = () => insert(blank());
  $("b-section").onclick = () => { picked = -1; insert(section(lines.length ? (lines.filter((x) => x.kind === "section").pop() || { line: "in" }).line : "in", "New section")); };
  body.addEventListener("keydown", (e) => {
    const t = e.target, i = [...body.children].indexOf(t.closest("tr")), k = t.dataset.k; if (i < 0 || !k) return;
    if (e.key === "Enter" && !e.shiftKey && t.tagName !== "SELECT") {
      e.preventDefault(); t.dispatchEvent(new Event("change"));
      let n = i + 1; while (n < lines.length && !row(n).querySelector("[data-k=" + k + "]")) n += 1;
      if (n < lines.length) { const c = row(n).querySelector("[data-k=" + k + "]"); c.focus(); if (c.select) c.select(); } else { picked = lines.length - 1; insert(blank()); }
    }
    if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
      e.preventDefault(); const to = i + (e.key === "ArrowUp" ? -1 : 1);
      if (to < 0 || to >= lines.length || (to === 0 && isItem(lines[i])) || (i === 0 && isItem(lines[1]))) return;
      lines.splice(to, 0, lines.splice(i, 1)[0]); picked = to; touch(true); draw([to, k]);
    }
  });

  /* ---- price list and Excel */
  let ft = 0, fn = 0;
  async function find() {
    let rows = []; const asked = ++fn;
    try { rows = await (await fetch("/items/find?q=" + encodeURIComponent($("find-q").value), { signal: AbortSignal.timeout(8000) })).json(); } catch { /* shown as nothing found */ }
    if (asked !== fn) return;                                      // a later search is on its way
    $("found").replaceChildren(...(rows.length ? rows.map((r) => el("li", {}, el("button", { type: "button", onclick: () => {
      insert({ kind: "item", no: "", descr: r.name, make: r.make, hsn: r.hsn, unit: r.unit, qty: "1", cost: r.cost, rate: r.rate, gst_pct: r.gst_pct, parts: r.parts, wastage_pct: r.wastage_pct, item_id: r.id });
      $("d-find").close(); const q = row(picked).querySelector("[data-k=qty]"); q.focus(); q.select(); } }, el("b", { textContent: r.name }), el("div", { className: "small quiet", textContent: r.code + ", " + lists.lines[r.line] + ", ₹" + money.format(r.rate) + " per " + r.unit })))) : [el("li", { className: "quiet", textContent: "Nothing matches. Close this and add a blank item." })]));
  }
  $("find-q").addEventListener("input", () => { clearTimeout(ft); ft = setTimeout(find, 180); }); $("b-find").addEventListener("click", find);
  $("import-form").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target, go = f.querySelector(".main"); go.disabled = true;
    try {
      const out = await call("/quotes/" + doc.id + "/import", null, new FormData(f));
      const empty = lines.length === 1 && lines[0].kind === "section"; lines = empty ? out.lines : lines.concat(out.lines); lines.forEach((x) => { x.no = x.no || ""; x.make = x.make || ""; x.parts = x.parts || []; });
      picked = -1; touch(true); draw(); f.reset(); $("d-import").close();
      const n = out.lines.filter(isItem).length;
      message(n + " items read, " + out.matched + " found in your price list. " + out.notes.slice(0, 6).join(" "), "ok");
    } catch (err) { $("d-import").close(); message(err.message); } finally { go.disabled = false; }
  });

  /* ---- saving */
  function save() { if (!saving) saving = really().finally(() => { saving = null; }); return saving; }
  async function really() {
    clearTimeout(timer); state.textContent = "Saving"; state.className = "save-state"; dirty = false;       // anything typed from here on sets it again
    try {
      const out = await call("/quotes/" + doc.id + "/save", Object.assign({ rev, lines }, head()));
      rev = out.rev; document.querySelectorAll("#submit-form [name=rev]").forEach((x) => { x.value = rev; });
      if (!dirty) lines.forEach((x, i) => { if (isItem(x)) { x.no = out.numbers[i]; const c = row(i) && row(i).querySelector("[data-k=no]"); if (c && document.activeElement !== c) c.value = x.no; } });
      if (!dirty) { seq += 1; show(out.figures, out.numbers); } message(""); if ($("stop")) $("stop").remove();
      if (dirty) touch(true); else { state.textContent = "Saved"; try { localStorage.removeItem(KEY); } catch { /* nothing kept */ } }
      return true;
    } catch (e) {
      dirty = true; state.textContent = "Not saved"; state.className = "save-state bad";
      message(e.message, "bad", e.conflict ? ["Open the saved version", () => { dirty = false; location.reload(); }] : null); return false;
    }
  }
  $("save").onclick = save;
  document.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(); } });
  $("submit-form").addEventListener("submit", async (e) => { if (!dirty) return; e.preventDefault(); const f = e.target; delete f.dataset.sent; let ok = true;
    for (let n = 0; ok && dirty && n < 5; n += 1) ok = await save();      // also what was typed while it was saving
    if (ok && !dirty) f.submit(); else delete f.dataset.sent; });
  $("pdf").addEventListener("click", async (e) => { if (!dirty) return; e.preventDefault(); if (await save()) window.open($("pdf").href, "_blank", "noopener"); });
  window.addEventListener("beforeunload", (e) => { if (dirty) e.preventDefault(); });

  /* ---- work kept from last time (X11) */
  try {
    const kept = JSON.parse(localStorage.getItem(KEY) || "null");
    if (kept) {
      const when = new Date(kept.at).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
      const back = () => { lines = kept.lines; HEAD.forEach((k) => { $("h-" + k).value = kept.head[k]; }); message(""); touch(true); draw(); };
      message("Unsaved work from " + when + " was retained on this PC." + (kept.rev === rev ? "" : " The quotation has been saved since then, so verify before saving."), "warn", ["Restore it", back]);
    }
  } catch { /* nothing kept */ }
  draw();
})();
