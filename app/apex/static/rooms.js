/* The twelve projects behind the sign-in card, drawn from boxes in half metres: x runs down to the right, y down to the left, z up.
   ApexRooms.draw() gives two pictures of the same scene, one in thin lines and one finished and lit. gate.js shows the second near the pointer. */
const ApexRooms = (() => {
  const N = 12, WALL = 4.2;      // the size of one room, and the height of its walls
  const TONE = { grey: [138, 125, 116], pale: [226, 216, 207], dark: [58, 51, 47], wood: [196, 138, 99], ember: [226, 96, 40], wall: [150, 128, 113], floor: [109, 78, 59], leaf: [150, 126, 92] };
  let g, lit, S, OX, OY, boxes, under, at;      // the drawing surface, the picture being made, scale and origin, what stands, what lies on the floor, the present corner

  /* ---- pen and paper */
  const P = (x, y, z = 0) => [OX + (x - y) * 0.866 * S, OY + (x + y) * 0.5 * S - z * S];
  const fill = (m, f = 1) => lit ? `rgb(${TONE[m].map((v) => Math.round(v * f)).join(",")})` : "#1b1b1a";
  const edge = () => lit ? "rgba(255,226,204,.5)" : "rgba(214,208,202,.42)", soft = () => lit ? "rgba(255,226,204,.26)" : "rgba(214,208,202,.2)", pen = () => lit ? "#b84c1a" : "rgba(214,208,202,.62)";
  const trace = (p) => { g.beginPath(); p.forEach((q, i) => g[i ? "lineTo" : "moveTo"](...P(...q))); };
  const poly = (p, f, s = edge(), w = 0.9) => { trace(p); g.closePath(); if (f) { g.fillStyle = f; g.fill(); } if (s) { g.strokeStyle = s; g.lineWidth = w * S / 12.4; g.stroke(); } };
  const line = (p, s = soft(), w = 0.8, dash = []) => { trace(p); g.strokeStyle = s; g.lineWidth = w * S / 12.4; g.setLineDash(dash); g.stroke(); g.setLineDash([]); };

  /* ---- a box, and things made of boxes. put() moves the corner; turned swaps x and y, so a thing can stand along either wall */
  const put = (x, y, turned, make, z = 0) => { const was = at; at = { x: was.x + x, y: was.y + y, z: was.z + z, turned }; make(); at = was; };
  const box = (x, y, z, w, d, h, tone, o = {}) => {
    const t = at.turned, X = at.x + (t ? y : x), Y = at.y + (t ? x : y), A = t ? d : w, C = t ? w : d, Z = z + at.z;
    boxes.push({ x: X, y: Y, z: Z, X: X + A, Y: Y + C, Z: Z + h, draw() {
      if (o.draw) return o.draw(X, Y, Z, A, C);
      poly([[X, Y, Z + h], [X + A, Y, Z + h], [X + A, Y + C, Z + h], [X, Y + C, Z + h]], fill(tone));
      poly([[X, Y + C, Z + h], [X + A, Y + C, Z + h], [X + A, Y + C, Z], [X, Y + C, Z]], fill(tone, t ? 0.62 : 0.8));
      poly([[X + A, Y, Z + h], [X + A, Y + C, Z + h], [X + A, Y + C, Z], [X + A, Y, Z]], fill(tone, t ? 0.8 : 0.62));
      if (o.face) o.face(t ? (u, v) => [X + A * u, Y + C, Z + h * v] : (u, v) => [X + A, Y + C * u, Z + h * v]);
      if (o.top) o.top(t ? (u, v) => [X + A * v, Y + C * u, Z + h] : (u, v) => [X + A * u, Y + C * v, Z + h]);
    } });
  };
  const dot = (p, c, r) => { const [a, b] = P(...p); g.fillStyle = c; g.beginPath(); g.arc(a, b, r * S / 12.4, 0, 7); g.fill(); };

  const seat = (x, y, back) => { box(x + 0.42, y + 0.42, 0.1, 0.16, 0.16, 0.75, "dark"); box(x + 0.1, y + 0.44, 0, 0.8, 0.12, 0.1, "dark"); box(x + 0.44, y + 0.1, 0, 0.12, 0.8, 0.1, "dark"); box(x + (back ? 0 : 0.1), y, 0.85, 1, 1, 0.16, "ember"); box(x + (back ? 0.98 : 0), y + 0.05, 1.05, 0.13, 0.9, 1.05, "ember"); };
  const chair = (x, y) => seat(x, y, true), facing = (x, y) => seat(x, y, false);
  const screen = (f) => { poly([f(0.06, 0.1), f(0.94, 0.1), f(0.94, 0.92), f(0.06, 0.92)], lit ? "#ffd9ba" : null, soft()); if (lit) [[0.72, 0.7], [0.52, 0.5], [0.32, 0.82]].forEach(([v, u]) => line([f(0.14, v), f(u, v)], "rgba(190,84,32,.9)", 1.1)); };
  const tv = (x, y, z, L) => box(x, y, z, 0.14, L, L * 0.55, "dark", { face: screen });
  const desk = (x, y) => put(x, y, false, () => {
    box(0.05, 0.05, 0, 1.4, 0.1, 1.38, "pale"); box(0.05, 3.05, 0, 1.4, 0.1, 1.38, "pale"); box(0.1, 2.2, 0.1, 1.1, 0.75, 1.2, "grey", { face: (f) => [0.34, 0.67].forEach((v) => line([f(0, v), f(1, v)])) });
    box(0, 0, 1.38, 1.5, 3.2, 0.12, "wood"); box(0.3, 1.2, 1.5, 0.35, 0.5, 0.06, "dark"); box(0.42, 1.4, 1.56, 0.08, 0.12, 0.25, "dark"); box(0.42, 0.85, 1.78, 0.1, 1.25, 0.8, "dark", { face: screen });
    box(0.95, 1.1, 1.5, 0.3, 0.8, 0.04, "pale"); box(0.85, 2.5, 1.5, 0.3, 0.3, 0.34, "ember"); chair(1.75, 1.05);
  });
  const meeting = (x, y, n) => put(x, y, false, () => {
    const L = n * 1.6 + 0.5; for (let i = 0; i < n; i++) { facing(-1.3, 0.5 + i * 1.6); chair(2.55, 0.5 + i * 1.6); }
    box(0.9, 0.7, 0, 0.6, 0.5, 1.38, "dark"); box(0.9, L - 1.2, 0, 0.6, 0.5, 1.38, "dark"); box(0, 0, 1.38, 2.4, L, 0.14, "wood"); for (let i = 0; i < n; i += 2) box(1.5, 0.75 + i * 1.6, 1.52, 0.45, 0.65, 0.04, "pale"); box(1.05, L / 2 - 0.3, 1.52, 0.3, 0.6, 0.1, "dark");
  });
  const sofa = (x, y, L, turned) => put(x, y, turned, () => {
    const n = Math.round((L - 0.8) / 1.6), w = (L - 0.8) / n; box(0, 0, 0, 0.45, L, 1.6, "grey"); box(0.45, 0, 0, 1.5, 0.4, 1.2, "grey"); box(0.45, L - 0.4, 0, 1.5, 0.4, 1.2, "grey");
    for (let i = 0; i < n; i++) box(0.45, 0.4 + i * w, 0, 1.5, w, 0.85, "pale"); box(0.5, 0.6, 0.85, 0.35, 0.8, 0.7, "ember");
  });
  const lowTable = (x, y, w, d) => { box(x + 0.15, y + 0.15, 0, 0.12, 0.12, 0.6, "dark"); box(x + w - 0.27, y + d - 0.27, 0, 0.12, 0.12, 0.6, "dark"); box(x, y, 0.6, w, d, 0.12, "wood"); box(x + 0.4, y + 0.4, 0.72, 0.5, 0.7, 0.08, "ember"); };
  const plant = (x, y, k = 1) => {
    box(x, y, 0, 0.8, 0.8, 0.8, "pale");
    box(x - 0.2, y - 0.2, 0.8, 1.2, 1.2, 1.9 * k, "leaf", { draw: (X, Y, Z) => { for (let i = 0; i < 9; i++) { const a = i * 0.698, h = 1.5 * k + (i % 3) * 0.25, tip = (t, r, v) => [X + 0.6 + Math.cos(t) * r, Y + 0.6 + Math.sin(t) * r, Z + v]; poly([tip(0, 0, 0), tip(a + 0.35, 0.6, h * 0.6), tip(a, 1, h), tip(a - 0.35, 0.6, h * 0.6)], fill("leaf", 0.75 + (i % 3) * 0.18), edge(), 0.7); } } });
  };
  const rack = (x, y) => put(x, y, true, () => box(0, 0, 0, 2, 1.25, 4.1, "dark", {
    face: (f) => { poly([f(0.08, 0.04), f(0.92, 0.04), f(0.92, 0.97), f(0.08, 0.97)], lit ? fill("dark", 0.8) : null, soft()); for (let i = 1; i < 14; i++) { const v = 0.04 + i * 0.066; line([f(0.12, v), f(0.88, v)]); if (i % 4 !== 3) { dot(f(0.78, v + 0.033), lit ? "#ffba8c" : "rgba(242,138,82,.75)", 1.4); dot(f(0.66, v + 0.033), lit ? "rgba(255,186,140,.6)" : "rgba(214,208,202,.3)", 1); } } },
    top: (t) => { for (let i = 1; i < 5; i++) line([t(i / 5, 0.2), t(i / 5, 0.8)]); },
  }));
  const shelf = (x, y, L) => put(x, y, true, () => box(0, 0, 0, 0.7, L, 3.6, "wood", { face: (f) => {
    const n = 4, c = Math.round(L / 1.6); for (let i = 1; i < n; i++) line([f(0, i / n), f(1, i / n)], edge()); for (let j = 1; j < c; j++) line([f(j / c, 0), f(j / c, 1)], edge());
    for (let i = 0; i < n; i++) for (let j = 0; j < c; j++) if ((i * 3 + j * 5) % 4) for (let k = 0; k < 3 + (i + j) % 3; k++) { const u = (j + 0.14 + k * 0.13) / c, v = i / n + 0.015, h = 0.17 - (k % 2) * 0.03; poly([f(u, v), f(u + 0.09 / c, v), f(u + 0.09 / c, v + h), f(u, v + h)], fill(k % 3 ? "pale" : "ember", 0.8), soft(), 0.6); }
  } }));
  const glass = (x, y, L, h) => put(x, y, true, () => box(0, 0, 0, 0.12, L, h, "grey", { draw: (X, Y, Z, A, C) => { const e = Y + C; poly([[X, e, 0], [X + A, e, 0], [X + A, e, h], [X, e, h]], lit ? "rgba(255,214,184,.13)" : "rgba(255,255,255,.035)"); const n = Math.round(L / 2.6); for (let i = 1; i < n; i++) line([[X + A * i / n, e, 0], [X + A * i / n, e, h]], edge()); } }));
  const sheet = (a, across, down, bold) => {      // a solar sheet with its cells; a(u, v) is a point on it
    if (lit) { const c = g.createLinearGradient(...P(...a(0, 0)), ...P(...a(1, 1))); c.addColorStop(0, "#4a3c37"); c.addColorStop(0.5, "#c07a50"); c.addColorStop(1, "#5a443b"); poly([a(0, 0), a(1, 0), a(1, 1), a(0, 1)], c); } else poly([a(0, 0), a(1, 0), a(1, 1), a(0, 1)], fill("dark"));
    for (let i = 1; i < across; i++) line([a(i / across, 0), a(i / across, 1)], i * 2 === across ? edge() : soft()); for (let i = 1; i < down; i++) line([a(0, i / down), a(1, i / down)], i % bold ? soft() : edge());
  };
  const solar = (x, y, w, d) => box(x, y, 0, w, d, 2, "dark", { draw: (X, Y) => {
    const a = (u, v) => [X + w * u, Y + d * v, 1.95 - 1.6 * v]; for (const u of [0.12, 0.88]) { line([[X + w * u, Y + 0.3, 0], a(u, 0.08)], edge(), 1.4); line([[X + w * u, Y + d - 0.4, 0], a(u, 0.9)], edge(), 1.4); }
    poly([a(0, 1), a(1, 1), [X + w, Y + d, 0.25], [X, Y + d, 0.25]], fill("pale", 0.7)); poly([a(1, 0), a(1, 1), [X + w, Y + d, 0.25], [X + w, Y, 1.85]], fill("pale", 0.55)); sheet(a, 6, 6, 9);
  } });
  const carport = (x, y, w, d) => box(x, y, 3.6, w, d, 0.9, "dark", { draw: (X, Y, Z) => { const a = (u, v) => [X + w * u, Y + d * v, Z + 0.9 - 0.9 * u]; poly([a(1, 0), a(1, 1), [X + w, Y + d, Z - 0.2], [X + w, Y, Z - 0.2]], fill("pale", 0.6)); poly([a(0, 1), a(1, 1), [X + w, Y + d, Z - 0.2], [X, Y + d, Z + 0.7]], fill("pale", 0.8)); sheet(a, 6, 12, 4); } });
  const inverter = (x, y) => put(x, y, true, () => box(0, 0, 0.7, 0.5, 1.2, 1.7, "pale", { face: (f) => { poly([f(0.2, 0.62), f(0.8, 0.62), f(0.8, 0.85), f(0.2, 0.85)], lit ? "#ffba8c" : "rgba(214,208,202,.36)", soft()); line([f(0.2, 0.4), f(0.8, 0.4)]); line([f(0.2, 0.3), f(0.8, 0.3)]); } }));
  const car = (x, y, tone) => { for (const [a, b] of [[0.5, -0.02], [2.9, -0.02], [0.5, 1.72], [2.9, 1.72]]) box(x + a, y + b, 0, 0.8, 0.3, 0.7, "dark"); box(x, y, 0.35, 4.2, 2, 0.75, tone); box(x + 0.9, y + 0.18, 1.1, 2.2, 1.64, 0.7, "dark"); };
  const drafting = (x, y) => put(x, y, false, () => {
    for (const a of [0.2, 2]) for (const b of [0.2, 4]) box(a, b, 0, 0.2, 0.2, 1.5, "dark");
    box(0, 0, 1.5, 2.5, 4.5, 0.14, "wood", { top: (t) => { const L = (...p) => line(p.map((q) => t(...q)), lit ? "rgba(120,52,20,.9)" : edge(), 1); poly([t(0.1, 0.08), t(0.9, 0.08), t(0.9, 0.92), t(0.1, 0.92)], lit ? fill("pale", 1.05) : null); L([0.2, 0.16], [0.8, 0.16], [0.8, 0.84], [0.2, 0.84], [0.2, 0.16]); L([0.2, 0.5], [0.45, 0.5]); L([0.6, 0.5], [0.8, 0.5]); L([0.55, 0.16], [0.55, 0.36]); L([0.45, 0.84], [0.45, 0.62]); } });
  });
  const model = (x, y) => { box(x, y, 0, 2.6, 2.6, 1.5, "pale"); box(x + 0.2, y + 0.2, 1.5, 2.2, 2.2, 0.1, "wood"); box(x + 0.5, y + 0.5, 1.6, 0.8, 0.8, 1.6, "pale"); box(x + 1.4, y + 0.6, 1.6, 0.7, 0.7, 0.9, "ember"); box(x + 0.6, y + 1.5, 1.6, 1.4, 0.5, 0.6, "pale"); };
  const lamp = (x, y, z = 4.2) => box(x - 0.45, y - 0.45, z, 0.9, 0.9, 2.6, "ember", { draw: (X, Y, Z) => { const c = [X + 0.45, Y + 0.45], [a, b] = P(...c, Z), r = 0.55 * S; line([[...c, Z + 0.55], [...c, Z + 2.6]], edge()); g.beginPath(); g.ellipse(a, b, r, r * 0.5, 0, 0, Math.PI); g.lineTo(a - r * 0.3, b - 0.6 * S); g.lineTo(a + r * 0.3, b - 0.6 * S); g.closePath(); g.fillStyle = fill("ember"); g.fill(); g.strokeStyle = edge(); g.stroke(); g.beginPath(); g.ellipse(a, b, r, r * 0.5, 0, 0, 7); g.fillStyle = lit ? "#ffe3c8" : fill("dark"); g.fill(); g.stroke(); } });
  const camera = (x, y) => box(x, y, 3.6, 0.7, 0.7, 0.4, "pale", { face: (f) => dot(f(0.5, 0.5), "#f28a52", 2) });
  const cable = (p) => { const q = p.map(([x, y]) => [x + at.x, y + at.y, 0.02]); under.push(() => line(q, lit ? "#ffc498" : "rgba(214,208,202,.5)", 1.3, [5, 4])); };
  const rug = (x, y, w, d) => { const X = x + at.x, Y = y + at.y, r = (i) => [[X + i, Y + i, 0], [X + w - i, Y + i, 0], [X + w - i, Y + d - i, 0], [X + i, Y + d - i, 0]]; under.push(() => { poly(r(0), fill("wood", 0.62)); poly(r(0.3), null, soft()); }); };

  /* ---- what is on the wall screens. m(u, v) runs from the bottom left */
  const board = (x, y, z, L, h, show, turned = false) => put(x, y, turned, () => box(0, 0, z, 0.14, L, h, "dark", { face: (f) => { const m = turned ? f : (u, v) => f(1 - u, v); poly([m(0.03, 0.05), m(0.97, 0.05), m(0.97, 0.95), m(0.03, 0.95)], lit ? "#ffd9ba" : null, soft()); show(m); } }));
  const code = (n) => (m) => [[0.1, 0.5], [0.18, 0.72], [0.26, 0.62], [0.26, 0.84], [0.18, 0.46], [0.1, 0.3], [0.1, 0.66]].slice(0, n).forEach(([a, b], i) => { const v = 0.86 - i * 0.74 / (n - 1); line([m(a, v), m(b, v)], pen(), n > 5 ? 1.5 : 1); });
  const brackets = (m) => [[[0.3, 0.76], [0.14, 0.5], [0.3, 0.24]], [[0.43, 0.18], [0.57, 0.82]], [[0.7, 0.76], [0.86, 0.5], [0.7, 0.24]]].forEach((p) => line(p.map((q) => m(...q)), pen(), 1.9));
  const cards = (m) => { for (const u of [0.34, 0.66]) line([m(u, 0.08), m(u, 0.92)], pen(), 0.8); [3, 2, 3].forEach((n, c) => { for (let i = 0; i < n; i++) { const u = 0.07 + c * 0.32, v = 0.72 - i * 0.27; poly([m(u, v), m(u + 0.21, v), m(u + 0.21, v + 0.19), m(u, v + 0.19)], lit ? fill("ember") : null, pen(), 0.8); } }); };
  const shield = (m) => {
    const c = lit ? "#fff3e8" : "rgba(214,208,202,.85)"; poly([[0.5, 0.94], [0.74, 0.82], [0.74, 0.46], [0.63, 0.24], [0.5, 0.1], [0.37, 0.24], [0.26, 0.46], [0.26, 0.82]].map((p) => m(...p)), lit ? fill("ember") : "rgba(242,138,82,.12)", lit ? "#8a3410" : pen(), 1.6);
    poly([m(0.41, 0.34), m(0.59, 0.34), m(0.59, 0.55), m(0.41, 0.55)], lit ? c : null, c, 1); line([m(0.445, 0.55), m(0.445, 0.66), m(0.475, 0.72), m(0.525, 0.72), m(0.555, 0.66), m(0.555, 0.55)], c, 1.7);
  };
  const coder = (x, y) => { box(x + 0.05, y + 0.05, 0, 1.4, 0.1, 1.38, "pale"); box(x + 0.05, y + 3.35, 0, 1.4, 0.1, 1.38, "pale"); box(x, y, 1.38, 1.5, 3.5, 0.12, "wood"); for (const o of [0.3, 1.8]) { box(x + 0.4, y + o + 0.6, 1.5, 0.08, 0.14, 0.25, "dark"); board(x + 0.4, y + o, 1.75, 1.4, 0.95, code(4)); } box(x + 0.95, y + 1.2, 1.5, 0.3, 1, 0.04, "pale"); chair(x + 1.75, y + 1.25); };

  /* ---- the projects */
  const walls = () => { box(0, 0, 0, 0.3, N, WALL, "wall"); put(0.3, 0, true, () => box(0, 0, 0, 0.3, N - 0.3, WALL, "wall")); }, rows = (a, b, make) => { for (const x of a) for (const y of b) make(x, y); };
  const ROOMS = {
    boardroom() { walls(); rug(2.4, 1.2, 7.6, 9.8); meeting(5, 2, 5); tv(0.35, 3.4, 1.5, 4.6); lamp(6.2, 4); lamp(6.2, 8); plant(10.4, 0.6, 0.8); },
    software() { walls(); board(0.35, 0.8, 1.1, 4.8, 2.7, brackets); board(0.35, 6.4, 1.1, 4.8, 2.7, code(7)); board(3.4, 0.35, 1, 5.6, 2.9, cards, true); rows([2.6, 7.3], [2.4, 7], coder); plant(10.7, 0.8, 0.7); },
    cafe() { walls(); box(1, 0.8, 0, 8, 1.3, 1.8, "wood"); box(1, 0.35, 2.6, 8, 0.4, 0.12, "wood"); rows([2.4, 5, 7.6], [1.6], (x, y) => lamp(x, y, 4.6)); rows([2, 7], [4.4, 8.4], (x, y) => { box(x + 0.75, y + 0.75, 0, 0.2, 0.2, 1.4, "dark"); box(x, y, 1.4, 1.7, 1.7, 0.12, "wood"); facing(x - 1.3, y + 0.35); chair(x + 1.9, y + 0.35); }); plant(10.6, 0.6, 0.8); },
    cybersecurity() { walls(); board(0.35, 3.4, 0.5, 5.4, 3.5, shield); board(0.35, 0.5, 1.2, 2.6, 2.2, code(5)); board(0.35, 9.1, 1.2, 2.6, 2.2, code(5)); rows([7.2, 8.5, 9.8], [0.7], rack); glass(6.7, 3.5, 5, 3); rows([3.4], [0.9, 4.5, 8.1], desk); rows([7.6], [4.9, 8.3], desk); camera(11, 0.45); },
    office() { walls(); rows([1, 6.2], [1, 4.6, 8.2], desk); plant(10.6, 10.6, 0.8); },
    reception() { walls(); box(2, 4, 0, 1.3, 5, 2.1, "wood"); box(1.9, 3.9, 2.1, 1.1, 5.2, 0.14, "pale"); facing(0.6, 6); rug(5.6, 2.8, 6, 4.4); sofa(6, 0.9, 5, true); lowTable(7.4, 4.2, 2.6, 1.5); plant(1, 1); plant(10.6, 7, 0.9); sofa(7, 8, 3.4, false); tv(0.35, 4.6, 2.2, 3.4); },
    servers() { walls(); rows([2, 3.3, 4.6, 5.9, 7.2, 8.5], [1, 5.6], rack); camera(10.8, 0.5); cable([[1, 4], [11, 4]]); cable([[1, 4], [1, 9.4], [11, 9.4]]); },
    studio() { walls(); rows([1.4], [1, 6.4], drafting); chair(4.4, 2.6); chair(4.4, 8); model(7.6, 1.8); shelf(6, 0.35, 5); desk(7.4, 7); },
    control() { walls(); rows([1, 2.7], [1.2, 4.5, 7.8], (z, y) => tv(0.35, y, z, 3.1)); rows([4, 8], [1, 4.5, 8], desk); camera(11, 0.5); },
    rooftop() { rows([0.4, 4.2, 8], [0.5, 5.5], (x, y) => solar(x, y, 3.3, 3.9)); box(0.6, 10.4, 0, 2.4, 1.2, 1.5, "pale"); inverter(4, 10.6); },
    auditorium() { walls(); box(0.3, 1, 0, 2.2, 10, 0.6, "wood"); tv(0.35, 3, 1.4, 5); box(1.3, 1.6, 0.6, 0.7, 0.9, 1.4, "ember"); for (let r = 0; r < 4; r++) { box(4 + r * 2, 1, 0, 2, 10.4, 0.35 * (r + 1), "grey"); for (let c = 0; c < 7; c++) put(4.4 + r * 2, 1.3 + c * 1.42, false, () => { box(0, 0, 0.45, 1, 1, 0.18, "ember"); box(0.95, 0, 0.45, 0.14, 1, 1.1, "ember"); }, 0.35 * (r + 1)); } },
    carpark() { car(1, 1, "pale"); car(1, 4.6, "ember"); car(1, 8.2, "grey"); rows([1, 5.4], [0.4, 11.2], (x, y) => box(x, y, 0, 0.3, 0.3, 3.6, "pale")); carport(0.2, 0, 6, N); car(7.4, 1, "grey"); car(7.4, 8.2, "ember"); box(6.9, 5.4, 0, 0.6, 0.7, 1.9, "pale"); },
  };
  /* where the back corner of each room stands, measured from the middle of its side of the window (512 by 900) */
  const PLACE = [["boardroom", -118, 78], ["software", -118, 340], ["cafe", -118, 602], ["cybersecurity", 122, 209], ["office", 122, 471], ["reception", 122, 733], ["servers", -122, 209], ["studio", -122, 471], ["control", -122, 733], ["rooftop", 118, 78], ["auditorium", 118, 340], ["carpark", 118, 602]];
  const LINKS = [[0, 3], [3, 1], [1, 4], [4, 2], [2, 5], [6, 9], [6, 10], [7, 10], [7, 11], [8, 11]];

  /* back to front: a box is drawn after every box that stands behind it and touches it on the screen */
  const sorted = (list) => {
    const seen = new Set(), out = [], near = (a, b) => a.X <= b.x + 0.01 || a.Y <= b.y + 0.01 || a.Z <= b.z + 0.01, on = list.map((b) => [P(b.x, b.Y)[0], P(b.X, b.y)[0], P(b.x, b.y, b.Z)[1], P(b.X, b.Y, b.z)[1]]);
    const meet = (i, j) => on[i][0] < on[j][1] && on[j][0] < on[i][1] && on[i][2] < on[j][3] && on[j][2] < on[i][3];
    const go = (i) => { if (seen.has(i)) return; seen.add(i); list.forEach((b, j) => { if (!seen.has(j) && meet(i, j) && near(b, list[i]) && !near(list[i], b)) go(j); }); out.push(list[i]); };
    list.map((b, i) => [b.x + b.y + b.z * 0.5, i]).sort((a, b) => a[0] - b[0]).forEach((v) => go(v[1])); return out;
  };
  const ground = () => {
    const z = -0.6, s = lit ? "rgba(255,214,184,.15)" : "rgba(214,208,202,.06)"; poly([[0, N, 0], [N, N, 0], [N, N, z], [0, N, z]], fill("grey", 0.8)); poly([[N, 0, 0], [N, N, 0], [N, N, z], [N, 0, z]], fill("grey", 0.6)); poly([[0, 0, 0], [N, 0, 0], [N, N, 0], [0, N, 0]], lit ? fill("floor") : "#1e1e1d");
    for (let k = 2; k < N; k += 2) { line([[k, 0, 0], [k, N, 0]], s); line([[0, k, 0], [N, k, 0]], s); }
  };

  /* both pictures for a window of w by h, and the middle of each room */
  const draw = (w, h, dpr) => {
    const side = Math.max(130, (w - 416) / 2), k = Math.max(0.6, Math.min(1.6, side / 505, h / 905)), spots = PLACE.map(([, x, y], i) => [(i < 6 ? side / 2 : w - side / 2) + x * k, h / 2 + (y - 452) * k]); S = 12.4 * k;
    const paint = (on) => {
      const cv = document.createElement("canvas"); cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); g = cv.getContext("2d"); g.scale(dpr, dpr); g.lineJoin = "round"; lit = on;
      g.strokeStyle = on ? "rgba(255,190,146,.95)" : "rgba(242,138,82,.38)"; g.lineWidth = 1.3; g.setLineDash([5, 5]); for (const [a, b] of LINKS) { g.beginPath(); g.moveTo(spots[a][0], spots[a][1] + 75 * k); g.lineTo(spots[b][0], spots[b][1] + 75 * k); g.stroke(); } g.setLineDash([]);
      PLACE.forEach(([name], i) => { [OX, OY] = spots[i]; boxes = []; under = []; at = { x: 0, y: 0, z: 0, turned: false }; ROOMS[name](); ground(); under.forEach((f) => f()); sorted(boxes).forEach((b) => b.draw()); }); return cv;
    };
    return { lines: paint(false), lit: paint(true), middles: spots.map(([x, y]) => [x, y + 55 * k]), reach: Math.max(190, 285 * k) };
  };
  return { draw };
})();
