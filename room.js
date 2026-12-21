const W = 960, H = 640, HUD_H = 60;
const G = {
  WINDOW: [72, 78, 208, 300], SHELF: [242, 70, 410, 440], SHELF_BOARDS: [148, 226, 302, 374],
  PUZZLE_SHELF: [254, 234, 398, 302], MANTEL: [412, 284, 608, 300], FIRE_OPEN: [458, 340, 562, 440],
  PAINT_FRAME: [432, 92, 588, 250], PAINT_CANVAS: [448, 108, 572, 234], SCONCES: [[412, 176], [608, 176]],
  DOOR: [694, 134, 826, 440], KEYPAD: [846, 250, 874, 324], CLOCK: [884, 112, 944, 440], CLOCK_FACE: [914, 158, 19],
  PENDULUM_WIN: [898, 222, 930, 372], TABLE_TOP: [[108, 470], [300, 470], [330, 512], [78, 512]],
  BOARD: [[142, 474], [266, 474], [282, 507], [126, 507]], SAFE_FRONT: [652, 480, 800, 616], FLOOR_Y: 440,
};
const HOTSPOTS = {
  painting: [[426, 86, 594, 256], "Examine the painting"], books: [[236, 64, 416, 440], "Search the bookshelf"],
  chess: [[66, 460, 342, 630], "Study the chess table"], safe: [[644, 454, 822, 622], "Try the safe"],
  door: [[676, 110, 882, 440], "Go to the door"],
};
const SLOT = { painting: 0, chess: 1, books: 2, safe: 3 };
const THEMES = [
  { wall: "#2e4034", wood: "#5a3822", floor: "#6e4b2f", rug: "#6a1f1c", rug2: "#c49a4a", curtain: "#5c1a22", sky: "moon", stone: "#8a8278" },
  { wall: "#4c2427", wood: "#4a2618", floor: "#5c3e27", rug: "#1f2d4a", rug2: "#b8923e", curtain: "#1f3b2c", sky: "rain", stone: "#7f7a73" },
  { wall: "#202d47", wood: "#5b3b24", floor: "#7a5a3a", rug: "#4a2346", rug2: "#c8a860", curtain: "#6b5220", sky: "dusk", stone: "#9a938a" },
  { wall: "#363b42", wood: "#2e2320", floor: "#5e4330", rug: "#6a1c22", rug2: "#b0a078", curtain: "#1f4a4c", sky: "fog", stone: "#77746f" },
  { wall: "#5a4228", wood: "#6a4a2a", floor: "#7c5c38", rug: "#23422c", rug2: "#c9a24a", curtain: "#6a1c1c", sky: "moon", stone: "#9b907f" },
  { wall: "#3c4a3a", wood: "#6e5236", floor: "#846444", rug: "#6b3a1c", rug2: "#d0b070", curtain: "#4a4a22", sky: "dusk", stone: "#8e8a80" },
  { wall: "#4a3326", wood: "#3e2a1c", floor: "#4e3b2c", rug: "#2e2a4f", rug2: "#a8905a", curtain: "#4a1a1c", sky: "rain", stone: "#6f6a64" },
  { wall: "#402634", wood: "#553524", floor: "#664630", rug: "#1f4a45", rug2: "#c8a868", curtain: "#6a5420", sky: "moon", stone: "#8a8480" },
  { wall: "#1f3a3a", wood: "#4a2618", floor: "#5a4030", rug: "#6a2323", rug2: "#c0a070", curtain: "#1c3a24", sky: "fog", stone: "#7c7a74" },
  { wall: "#1c2438", wood: "#553826", floor: "#6a4c34", rug: "#3b1d4a", rug2: "#d0b070", curtain: "#1c2448", sky: "moon", stone: "#838088" }];
const SKY = {
  moon: { top: "#0a1430", bot: "#2a4270", light: [134, 168, 232] }, rain: { top: "#0c1018", bot: "#28323f", light: [125, 142, 168] },
  dusk: { top: "#1c1838", bot: "#b0583a", light: [192, 136, 112] }, fog: { top: "#2a3444", bot: "#6e7c8a", light: [160, 176, 192] },
  clear: { top: "#4f8fd8", bot: "#c4e2f6", light: [255, 241, 214] }, overcast: { top: "#7c8898", bot: "#c2cad2", light: [223, 230, 238] },
  golden: { top: "#5c90d0", bot: "#f6d49a", light: [255, 220, 168] }, mist: { top: "#aab6c0", bot: "#e2e6e8", light: [238, 242, 244] }};
const DAY_SKY = { moon: "clear", rain: "overcast", dusk: "golden", fog: "mist" };
const BOOK_COLORS = ["#5a1a18", "#233a2a", "#1e2a44", "#6a4a24", "#2a2420", "#6a5a3a", "#3a1a2a", "#40502e", "#7a3a1c", "#2c3440", "#4a2a18", "#5c5448"];
const PAINT = ["#a8412f", "#4f7d52", "#3f6591"], PAINT_NAMES = ["Crimson", "Sage", "Prussian"];

function hex(h) { h = h.replace("#", ""); return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)]; }
function shade(h, f) { const c = hex(h); return `rgb(${c.map(v => Math.max(0, Math.min(255, Math.round(v * f)))).join(",")})`; }
function mix(a, b, t) { const x = hex(a), y = hex(b); return `rgb(${x.map((v, i) => Math.round(v + (y[i] - v) * t)).join(",")})`; }
function ease(t) { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); }
function seeded(seed) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }
function vgrad(g, y0, y1, a, b) { const gr = g.createLinearGradient(0, y0, 0, y1); gr.addColorStop(0, a); gr.addColorStop(1, b); return gr; }
function hgrad(g, x0, x1, stops) { const gr = g.createLinearGradient(x0, 0, x1, 0); stops.forEach(([t, c]) => gr.addColorStop(t, c)); return gr; }
function poly(g, pts, fill) { g.beginPath(); g.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) g.lineTo(pts[i][0], pts[i][1]); g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } }
function rrect(g, x0, y0, x1, y1, r) { g.beginPath(); g.roundRect ? g.roundRect(x0, y0, x1 - x0, y1 - y0, r) : g.rect(x0, y0, x1 - x0, y1 - y0); }
function woodRect(g, x0, y0, x1, y1, base, vertical, rnd) {
  g.fillStyle = vgrad(g, y0, y1, shade(base, 1.08), shade(base, 0.82)); g.fillRect(x0, y0, x1 - x0, y1 - y0);
  g.save(); g.beginPath(); g.rect(x0, y0, x1 - x0, y1 - y0); g.clip(); g.globalAlpha = 0.12; g.strokeStyle = shade(base, 0.55); g.lineWidth = 0.8;
  const n = Math.max(3, Math.floor((vertical ? x1 - x0 : y1 - y0) / 5));
  for (let i = 0; i < n; i++) {
    g.beginPath();
    if (vertical) { const x = x0 + (i + rnd()) * (x1 - x0) / n; g.moveTo(x, y0); g.bezierCurveTo(x + 3 * (rnd() - .5), y0 + (y1 - y0) / 3, x + 3 * (rnd() - .5), y0 + 2 * (y1 - y0) / 3, x + 2 * (rnd() - .5), y1); }
    else { const y = y0 + (i + rnd()) * (y1 - y0) / n; g.moveTo(x0, y); g.bezierCurveTo(x0 + (x1 - x0) / 3, y + 2 * (rnd() - .5), x0 + 2 * (x1 - x0) / 3, y + 2 * (rnd() - .5), x1, y + (rnd() - .5)); }
    g.stroke();
  }
  g.restore();
}
function bevel(g, x0, y0, x1, y1, base, d) {
  g.fillStyle = shade(base, 1.25); poly(g, [[x0, y0], [x1, y0], [x1 - d, y0 + d], [x0 + d, y0 + d]]); g.fill();
  poly(g, [[x0, y0], [x0 + d, y0 + d], [x0 + d, y1 - d], [x0, y1]]); g.fill();
  g.fillStyle = shade(base, 0.6); poly(g, [[x1, y0], [x1, y1], [x1 - d, y1 - d], [x1 - d, y0 + d]]); g.fill();
  poly(g, [[x0, y1], [x1, y1], [x1 - d, y1 - d], [x0 + d, y1 - d]]); g.fill();
}
function softShadow(g, x0, y0, x1, y1, blur, a) {
  g.save(); g.shadowColor = `rgba(0,0,0,${a})`; g.shadowBlur = blur; g.shadowOffsetY = blur * 0.3; g.fillStyle = `rgba(0,0,0,${a * 0.6})`;
  g.fillRect(x0, y0, x1 - x0, y1 - y0); g.restore();
}
function skyKind(theme, day) { return day ? DAY_SKY[theme.sky] : theme.sky; }

function buildRoom(themeIndex, day, mirror, N, scale) {
  const theme = THEMES[themeIndex], rnd = seeded(11 + themeIndex * 97);
  const c = document.createElement("canvas"); c.width = Math.round(W * scale); c.height = Math.round(H * scale);
  const g = c.getContext("2d"); g.scale(scale, scale);
  if (mirror) { g.translate(W, 0); g.scale(-1, 1); }
  const sk = SKY[skyKind(theme, day)];
  g.fillStyle = vgrad(g, 0, 440, shade(theme.wall, 0.95), shade(theme.wall, 0.7)); g.fillRect(0, 0, W, 440);
  const pc = document.createElement("canvas"); pc.width = pc.height = 28; const pg = pc.getContext("2d");
  pg.strokeStyle = shade(theme.wall, 1.35); pg.globalAlpha = 0.35; pg.lineWidth = 1;
  pg.beginPath(); pg.moveTo(14, 2); pg.quadraticCurveTo(22, 14, 14, 26); pg.quadraticCurveTo(6, 14, 14, 2); pg.stroke();
  pg.fillStyle = shade(theme.wall, 1.3); pg.beginPath(); pg.arc(0, 0, 2, 0, 7); pg.arc(28, 28, 2, 0, 7); pg.arc(0, 28, 2, 0, 7); pg.arc(28, 0, 2, 0, 7); pg.fill();
  g.fillStyle = g.createPattern(pc, "repeat"); g.globalAlpha = 0.5; g.fillRect(0, 26, W, 304); g.globalAlpha = 1;
  woodRect(g, 0, 0, W, 26, theme.wood, false, rnd); g.fillStyle = shade(theme.wood, 1.3); g.fillRect(0, 22, W, 3);
  woodRect(g, 0, 330, W, 440, theme.wood, true, rnd);
  g.fillStyle = shade(theme.wood, 1.3); g.fillRect(0, 326, W, 6); g.fillStyle = shade(theme.wood, 0.6); g.fillRect(0, 332, W, 2);
  for (let x = 10; x < W; x += 92) { g.strokeStyle = shade(theme.wood, 0.55); g.lineWidth = 2; g.strokeRect(x + 6, 346, 78, 78); g.strokeStyle = shade(theme.wood, 1.2); g.lineWidth = 1; g.strokeRect(x + 8, 348, 78, 78); }
  const VP = [480, 120];
  g.fillStyle = shade(theme.floor, 0.9); g.fillRect(0, 440, W, 200);
  for (let i = -16; i <= 16; i++) {
    const xb0 = 480 + i * 64, xb1 = xb0 + 64, f = (440 - VP[1]) / (640 - VP[1]);
    const xt0 = VP[0] + (xb0 - VP[0]) * f, xt1 = VP[0] + (xb1 - VP[0]) * f;
    const tone = 0.82 + 0.25 * rnd();
    g.fillStyle = vgrad(g, 440, 640, shade(theme.floor, tone * 0.75), shade(theme.floor, tone * 1.05));
    poly(g, [[xt0, 440], [xt1, 440], [xb1, 640], [xb0, 640]]); g.fill();
    g.strokeStyle = "rgba(0,0,0,0.35)"; g.lineWidth = 1; g.beginPath(); g.moveTo(xt0, 440); g.lineTo(xb0, 640); g.stroke();
    for (let j = 0; j < 3; j++) { const t = rnd(), y = 440 + 200 * t * t, xa = xt0 + (xb0 - xt0) * ((y - 440) / 200), xb = xt1 + (xb1 - xt1) * ((y - 440) / 200); g.strokeStyle = "rgba(0,0,0,0.25)"; g.beginPath(); g.moveTo(xa, y); g.lineTo(xb, y); g.stroke(); }
  }
  woodRect(g, 0, 430, W, 444, theme.wood, false, rnd);
  g.save(); g.translate(500, 560); g.scale(1, 0.24);
  g.fillStyle = "rgba(0,0,0,0.35)"; g.beginPath(); g.arc(0, 30, 330, 0, 7); g.fill();
  g.fillStyle = theme.rug; g.beginPath(); g.arc(0, 0, 320, 0, 7); g.fill();
  g.strokeStyle = theme.rug2; g.lineWidth = 10; g.beginPath(); g.arc(0, 0, 296, 0, 7); g.stroke();
  g.lineWidth = 4; g.beginPath(); g.arc(0, 0, 250, 0, 7); g.stroke();
  g.fillStyle = theme.rug2; for (let a = 0; a < 48; a++) { g.beginPath(); g.arc(272 * Math.cos(a / 48 * 6.283), 272 * Math.sin(a / 48 * 6.283), 7, 0, 7); g.fill(); }
  g.beginPath(); g.ellipse(0, 0, 120, 110, 0, 0, 7); g.lineWidth = 6; g.stroke(); g.globalAlpha = 0.5; g.beginPath(); g.ellipse(0, 0, 60, 55, 0, 0, 7); g.fill(); g.restore();
  (function windowArt() {
    const [x0, y0, x1, y1] = G.WINDOW, cx = (x0 + x1) / 2, r = (x1 - x0) / 2;
    softShadow(g, x0 - 10, y0 - 8, x1 + 10, y1 + 8, 14, 0.5);
    g.fillStyle = shade(theme.wood, 0.9); rrect(g, x0 - 10, y0 - 10, x1 + 10, y1 + 8, [r + 10, r + 10, 0, 0]); g.fill();
    g.save(); g.beginPath(); g.moveTo(x0, y1); g.lineTo(x0, y0 + r); g.arc(cx, y0 + r, r, Math.PI, 0); g.lineTo(x1, y1); g.closePath(); g.clip();
    g.fillStyle = vgrad(g, y0, y1, sk.top, sk.bot); g.fillRect(x0, y0, x1 - x0, y1 - y0);
    if (!day) {
      g.fillStyle = "#fff"; for (let i = 0; i < 40; i++) { g.globalAlpha = 0.3 + 0.7 * rnd(); g.fillRect(x0 + rnd() * (x1 - x0), y0 + rnd() * 150, 1.2, 1.2); } g.globalAlpha = 1;
      if (theme.sky === "moon") { const mg = g.createRadialGradient(cx + 30, y0 + 50, 2, cx + 30, y0 + 50, 60); mg.addColorStop(0, "rgba(220,230,255,0.9)"); mg.addColorStop(0.2, "rgba(200,215,255,0.5)"); mg.addColorStop(1, "rgba(200,215,255,0)"); g.fillStyle = mg; g.fillRect(x0, y0, x1 - x0, 160); g.fillStyle = "#f4f2e6"; g.beginPath(); g.arc(cx + 30, y0 + 50, 12, 0, 7); g.fill(); }
    } else {
      if (theme.sky !== "fog") { g.fillStyle = "rgba(255,255,255,0.8)"; for (let i = 0; i < 5; i++) { const x = x0 + rnd() * (x1 - x0), y = y0 + 40 + rnd() * 90; g.beginPath(); g.ellipse(x, y, 22, 8, 0, 0, 7); g.ellipse(x + 14, y - 5, 14, 8, 0, 0, 7); g.fill(); } }
      if (theme.sky === "moon") { const sg = g.createRadialGradient(cx - 30, y0 + 45, 2, cx - 30, y0 + 45, 70); sg.addColorStop(0, "rgba(255,250,220,1)"); sg.addColorStop(0.25, "rgba(255,240,200,0.6)"); sg.addColorStop(1, "rgba(255,240,200,0)"); g.fillStyle = sg; g.fillRect(x0, y0, x1 - x0, 170); }
    }
    g.fillStyle = day ? "#3f6a3c" : "#0a1210"; g.beginPath(); g.moveTo(x0, y1);
    for (let x = x0; x <= x1 + 10; x += 10) { const h = 26 + 26 * rnd(); g.lineTo(x, y1 - 50 + 30 * rnd()); g.lineTo(x + 5, y1 - 50 - h * 0.6); }
    g.lineTo(x1, y1); g.fill();
    if (day) { g.fillStyle = "#58804c"; g.fillRect(x0, y1 - 18, x1 - x0, 18); }
    g.restore();
    g.strokeStyle = shade(theme.wood, 0.75); g.lineWidth = 6;
    g.beginPath(); g.moveTo(cx, y0); g.lineTo(cx, y1); g.moveTo(x0, 196); g.lineTo(x1, 196); g.stroke();
    g.lineWidth = 3; g.beginPath(); g.moveTo(x0, 250); g.lineTo(x1, 250); g.stroke();
    woodRect(g, x0 - 16, y1, x1 + 16, y1 + 10, theme.wood, false, rnd);
    for (const [a, b] of [[40, 100], [180, 240]]) {
      g.fillStyle = hgrad(g, a, b, [[0, shade(theme.curtain, 0.55)], [0.25, shade(theme.curtain, 1.15)], [0.5, shade(theme.curtain, 0.7)], [0.75, shade(theme.curtain, 1.1)], [1, shade(theme.curtain, 0.5)]]);
      g.beginPath(); g.moveTo(a, 58); g.lineTo(b, 58); g.quadraticCurveTo(b - 12, 200, b + (a < 100 ? 4 : -10), 300); g.lineTo(b + (a < 100 ? 6 : -4), 438); g.lineTo(a - 4, 438); g.closePath(); g.fill();
    }
    g.fillStyle = "#b08a3a"; g.fillRect(30, 52, 220, 6); g.beginPath(); g.arc(30, 55, 6, 0, 7); g.arc(250, 55, 6, 0, 7); g.fill();
  })();
  (function shelf() {
    const [x0, y0, x1, y1] = G.SHELF;
    softShadow(g, x0 - 6, y0, x1 + 6, y1, 18, 0.55);
    woodRect(g, x0, y0, x1, y1, theme.wood, true, rnd);
    g.fillStyle = vgrad(g, y0, y1, shade(theme.wood, 0.38), shade(theme.wood, 0.28)); g.fillRect(x0 + 10, y0 + 16, x1 - x0 - 20, y1 - y0 - 30);
    woodRect(g, x0 - 6, y0 - 4, x1 + 6, y0 + 16, theme.wood, false, rnd);
    const tops = [y0 + 16, ...G.SHELF_BOARDS], bots = [...G.SHELF_BOARDS, y1 - 14];
    for (let s = 0; s < 5; s++) {
      const bot = bots[s], top = tops[s];
      const puzzle = bot === G.PUZZLE_SHELF[3];
      let x = x0 + 12;
      while (x < x1 - 16 && !(puzzle)) {
        const bw = 7 + rnd() * 7, bh = Math.min(bot - top - 6, 44 + rnd() * 24), col = BOOK_COLORS[Math.floor(rnd() * BOOK_COLORS.length)];
        if (x + bw > x1 - 12) break;
        g.fillStyle = hgrad(g, x, x + bw, [[0, shade(col, 0.6)], [0.4, shade(col, 1.15)], [1, shade(col, 0.7)]]); g.fillRect(x, bot - bh, bw, bh);
        g.fillStyle = "rgba(200,160,80,0.7)"; g.fillRect(x + 1, bot - bh + 5, bw - 2, 1.4); g.fillRect(x + 1, bot - 8, bw - 2, 1.4);
        x += bw + 0.5 + rnd() * 1.4;
        if (rnd() < 0.06) x += 14;
      }
      g.fillStyle = "rgba(0,0,0,0.45)"; g.fillRect(x0 + 10, top, x1 - x0 - 20, 6);
      woodRect(g, x0 + 4, bot, x1 - 4, bot + 8, theme.wood, false, rnd); g.fillStyle = shade(theme.wood, 1.35); g.fillRect(x0 + 4, bot, x1 - x0 - 8, 1.5);
    }
  })();
  (function fireplace() {
    const st = theme.stone;
    softShadow(g, 404, 280, 616, 440, 16, 0.5);
    g.fillStyle = vgrad(g, 300, 440, shade(st, 1.0), shade(st, 0.72)); g.fillRect(412, 300, 196, 140);
    g.strokeStyle = "rgba(0,0,0,0.12)"; for (let y = 312; y < 440; y += 16) { g.beginPath(); g.moveTo(412, y); g.lineTo(458, y); g.moveTo(562, y); g.lineTo(608, y); g.stroke(); }
    const [fx0, fy0, fx1, fy1] = G.FIRE_OPEN, fr = (fx1 - fx0) / 2;
    g.save(); g.beginPath(); g.moveTo(fx0, fy1); g.lineTo(fx0, fy0 + fr * 0.6); g.quadraticCurveTo(fx0, fy0, (fx0 + fx1) / 2, fy0); g.quadraticCurveTo(fx1, fy0, fx1, fy0 + fr * 0.6); g.lineTo(fx1, fy1); g.closePath(); g.clip();
    g.fillStyle = vgrad(g, fy0, fy1, "#120a07", "#2a150c"); g.fillRect(fx0, fy0, fx1 - fx0, fy1 - fy0);
    g.strokeStyle = "rgba(90,40,24,0.55)"; g.lineWidth = 1;
    for (let y = fy0 + 4, row = 0; y < fy1; y += 9, row++) { g.beginPath(); g.moveTo(fx0, y); g.lineTo(fx1, y); g.stroke(); for (let x = fx0 + (row % 2) * 9; x < fx1; x += 18) { g.beginPath(); g.moveTo(x, y); g.lineTo(x, y + 9); g.stroke(); } }
    const inner = g.createRadialGradient(510, 420, 5, 510, 420, 70); inner.addColorStop(0, "rgba(255,120,40,0.45)"); inner.addColorStop(1, "rgba(255,120,40,0)"); g.fillStyle = inner; g.fillRect(fx0, fy0, fx1 - fx0, fy1 - fy0);
    g.restore();
    g.fillStyle = "#1a100a"; rrect(g, 474, 418, 546, 428, 4); g.fill(); g.fillStyle = "#3a2214"; rrect(g, 480, 414, 540, 422, 4); g.fill();
    g.fillStyle = "#0c0806"; g.fillRect(468, 428, 84, 4);
    woodRect(g, 404, 284, 616, 300, theme.wood, false, rnd); g.fillStyle = shade(theme.wood, 1.4); g.fillRect(404, 284, 212, 2);
    g.fillStyle = "rgba(0,0,0,0.4)"; g.fillRect(412, 300, 196, 4);
    poly(g, [[404, 440], [616, 440], [636, 470], [384, 470]], vgrad(g, 440, 470, shade(st, 0.9), shade(st, 0.65)));
  })();
  (function frame() {
    const [x0, y0, x1, y1] = G.PAINT_FRAME;
    softShadow(g, x0, y0, x1, y1, 16, 0.6);
    g.fillStyle = vgrad(g, y0, y1, "#d8b060", "#8a6420"); g.fillRect(x0, y0, x1 - x0, y1 - y0);
    bevel(g, x0, y0, x1, y1, "#b08434", 7);
    g.strokeStyle = "#f0d088"; g.lineWidth = 1; g.strokeRect(x0 + 10.5, y0 + 10.5, x1 - x0 - 21, y1 - y0 - 21);
    for (const [sx, sy] of G.SCONCES) {
      g.fillStyle = vgrad(g, sy - 12, sy + 12, "#d8b060", "#6a4a18"); rrect(g, sx - 6, sy - 12, sx + 6, sy + 12, 4); g.fill();
      g.strokeStyle = "#a88438"; g.lineWidth = 3; g.beginPath(); g.moveTo(sx, sy); g.quadraticCurveTo(sx, sy - 14, sx, sy - 16); g.stroke();
      g.fillStyle = "#8a6420"; g.beginPath(); g.ellipse(sx, sy - 16, 9, 3, 0, 0, 7); g.fill();
      g.fillStyle = hgrad(g, sx - 3, sx + 3, [[0, "#cfc6b0"], [0.5, "#fbf6e8"], [1, "#b8ae98"]]); g.fillRect(sx - 3, sy - 38, 6, 22);
    }
  })();
  (function door() {
    const [x0, y0, x1, y1] = G.DOOR;
    softShadow(g, x0 - 14, y0 - 16, x1 + 14, y1, 14, 0.5);
    woodRect(g, x0 - 14, y0 - 16, x1 + 14, y1, theme.wood, true, rnd); bevel(g, x0 - 14, y0 - 16, x1 + 14, y1, shade(theme.wood, 1) , 4);
    woodRect(g, x0 - 20, y0 - 26, x1 + 20, y0 - 14, theme.wood, false, rnd);
    woodRect(g, x0, y0, x1, y1, "#" + hex(theme.wood).map(v => Math.round(v * 0.85).toString(16).padStart(2, "0")).join(""), true, rnd);
    g.fillStyle = "rgba(0,0,0,0.5)"; g.fillRect(x0, y0, x1 - x0, 5);
    for (const [py0, py1] of [[150, 232], [248, 330], [346, 424]]) for (const [px0, px1] of [[706, 756], [764, 814]]) {
      g.fillStyle = "rgba(0,0,0,0.3)"; g.fillRect(px0, py0, px1 - px0, py1 - py0);
      bevel(g, px0 + 3, py0 + 3, px1 - 3, py1 - 3, theme.wood, 5);
      g.fillStyle = vgrad(g, py0, py1, shade(theme.wood, 0.9), shade(theme.wood, 0.72)); g.fillRect(px0 + 8, py0 + 8, px1 - px0 - 16, py1 - py0 - 16);
    }
    const kg = g.createRadialGradient(810, 295, 1, 812, 298, 8); kg.addColorStop(0, "#fff0b8"); kg.addColorStop(0.4, "#d4aa50"); kg.addColorStop(1, "#6e4e1c");
    g.fillStyle = kg; g.beginPath(); g.arc(812, 298, 7, 0, 7); g.fill();
    g.fillStyle = "#96702c"; g.fillRect(806, 312, 12, 18); g.fillStyle = "#140e08"; g.fillRect(810, 318, 4, 8);
    const [kx0, ky0, kx1, ky1] = G.KEYPAD;
    softShadow(g, kx0, ky0 + 2, kx1 + 2, ky1 + 4, 6, 0.6);
    g.fillStyle = vgrad(g, ky0, ky1, "#8e9096", "#5a5c62"); rrect(g, kx0, ky0, kx1, ky1, 3); g.fill();
    g.fillStyle = "#18281f"; g.fillRect(kx0 + 4, ky0 + 16, kx1 - kx0 - 8, 6);
    for (let r = 0; r < 4; r++) for (let cc = 0; cc < 3; cc++) { g.fillStyle = "#b8bac0"; g.fillRect(kx0 + 4 + cc * 7, ky0 + 28 + r * 10, 5, 6); g.fillStyle = "#6a6c72"; g.fillRect(kx0 + 4 + cc * 7, ky0 + 33 + r * 10, 5, 1); }
  })();
  (function clock() {
    const [x0, y0, x1, y1] = G.CLOCK, [fx, fy, fr] = G.CLOCK_FACE;
    softShadow(g, x0, y0, x1, y1, 14, 0.55);
    woodRect(g, x0, y0 + 20, x1, y1, theme.wood, true, rnd);
    g.fillStyle = shade(theme.wood, 0.95); g.beginPath(); g.moveTo(x0 - 4, y0 + 76); g.lineTo(x0 - 4, y0 + 20); g.quadraticCurveTo(fx, y0 - 24, x1 + 4, y0 + 20); g.lineTo(x1 + 4, y0 + 76); g.closePath(); g.fill();
    woodRect(g, x0 - 6, y0 + 74, x1 + 6, y0 + 82, theme.wood, false, rnd); woodRect(g, x0 - 6, y1 - 60, x1 + 6, y1, theme.wood, false, rnd);
    const cf = g.createRadialGradient(fx - 4, fy - 5, 2, fx, fy, fr); cf.addColorStop(0, "#fbf4e2"); cf.addColorStop(1, "#cdbf9e");
    g.fillStyle = "#a88438"; g.beginPath(); g.arc(fx, fy, fr + 3, 0, 7); g.fill(); g.fillStyle = cf; g.beginPath(); g.arc(fx, fy, fr, 0, 7); g.fill();
    g.strokeStyle = "#3a2a1a"; for (let i = 0; i < 12; i++) { const a = i / 12 * 6.283; g.lineWidth = i % 3 ? 0.8 : 1.6; g.beginPath(); g.moveTo(fx + Math.sin(a) * (fr - 2), fy - Math.cos(a) * (fr - 2)); g.lineTo(fx + Math.sin(a) * (fr - 5), fy - Math.cos(a) * (fr - 5)); g.stroke(); }
    const [px0, py0, px1, py1] = G.PENDULUM_WIN;
    g.fillStyle = vgrad(g, py0, py1, "#0e0c0a", "#1c1510"); g.fillRect(px0, py0, px1 - px0, py1 - py0);
    g.strokeStyle = "#b08a3a"; g.lineWidth = 2; g.strokeRect(px0, py0, px1 - px0, py1 - py0);
    g.fillStyle = "rgba(255,255,255,0.05)"; poly(g, [[px0 + 3, py0 + 3], [px0 + 12, py0 + 3], [px0 + 3, py0 + 60]]); g.fill();
  })();
  (function table() {
    const T = G.TABLE_TOP;
    g.save(); g.filter = "blur(10px)"; g.fillStyle = "rgba(0,0,0,0.55)"; g.beginPath(); g.ellipse(204, 628, 140, 14, 0, 0, 7); g.fill(); g.restore();
    for (const [lx, ly0, ly1, w] of [[118, 512, 590, 8], [290, 512, 590, 8], [92, 526, 628, 11], [316, 526, 628, 11]]) {
      g.fillStyle = hgrad(g, lx - w / 2, lx + w / 2, [[0, shade(theme.wood, 0.55)], [0.5, shade(theme.wood, 1.1)], [1, shade(theme.wood, 0.6)]]);
      g.beginPath(); g.moveTo(lx - w / 2, ly0); g.lineTo(lx + w / 2, ly0); g.lineTo(lx + w / 3, ly1); g.lineTo(lx - w / 3, ly1); g.fill();
    }
    g.fillStyle = vgrad(g, 512, 528, shade(theme.wood, 0.85), shade(theme.wood, 0.55)); g.fillRect(78, 512, 252, 16);
    poly(g, T, vgrad(g, 470, 512, shade(theme.wood, 1.05), shade(theme.wood, 1.25)));
    g.strokeStyle = shade(theme.wood, 1.5); g.lineWidth = 1; g.beginPath(); g.moveTo(78, 512); g.lineTo(330, 512); g.stroke();
    const [a, b, cc, d] = G.BOARD;
    const pt = (u, v) => { const top = [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u], bot = [d[0] + (cc[0] - d[0]) * u, d[1] + (cc[1] - d[1]) * u]; return [top[0] + (bot[0] - top[0]) * v, top[1] + (bot[1] - top[1]) * v]; };
    poly(g, [pt(-0.04, -0.08), pt(1.04, -0.08), pt(1.04, 1.08), pt(-0.04, 1.08)], "#2a1a10");
    for (let r = 0; r < N; r++) for (let k = 0; k < N; k++) poly(g, [pt(k / N, r / N), pt((k + 1) / N, r / N), pt((k + 1) / N, (r + 1) / N), pt(k / N, (r + 1) / N)], (r + k) % 2 ? "#6e4628" : "#e2cda2");
  })();
  (function safe() {
    const [x0, y0, x1, y1] = G.SAFE_FRONT, iron = "#5a6462";
    g.save(); g.filter = "blur(8px)"; g.fillStyle = "rgba(0,0,0,0.6)"; g.fillRect(x0 - 4, y1 - 6, x1 - x0 + 24, 14); g.restore();
    poly(g, [[x0, y0], [x0 + 16, y0 - 14], [x1 + 16, y0 - 14], [x1, y0]], shade(iron, 1.3));
    poly(g, [[x1, y0], [x1 + 16, y0 - 14], [x1 + 16, y1 - 14], [x1, y1]], shade(iron, 0.55));
    g.fillStyle = vgrad(g, y0, y1, shade(iron, 1.12), shade(iron, 0.8)); g.fillRect(x0, y0, x1 - x0, y1 - y0);
    bevel(g, x0 + 8, y0 + 8, x1 - 8, y1 - 8, iron, 4);
    g.fillStyle = vgrad(g, y0, y1, shade(iron, 1.05), shade(iron, 0.85)); g.fillRect(x0 + 12, y0 + 12, x1 - x0 - 24, y1 - y0 - 24);
    g.fillStyle = "#c49a4a"; g.fillRect(704, 492, 44, 9);
    const dg = g.createRadialGradient(722, 544, 2, 726, 548, 26); dg.addColorStop(0, "#e8e8e0"); dg.addColorStop(0.5, "#9a9c98"); dg.addColorStop(1, "#4a4c4a");
    g.fillStyle = "#2a2e2c"; g.beginPath(); g.arc(726, 548, 29, 0, 7); g.fill(); g.fillStyle = dg; g.beginPath(); g.arc(726, 548, 25, 0, 7); g.fill();
    g.strokeStyle = "#2a2a28"; for (let i = 0; i < 24; i++) { const an = i / 24 * 6.283; g.beginPath(); g.moveTo(726 + Math.cos(an) * 20, 548 + Math.sin(an) * 20); g.lineTo(726 + Math.cos(an) * 24, 548 + Math.sin(an) * 24); g.stroke(); }
    g.fillStyle = "#d8d8d0"; g.fillRect(772, 528, 7, 42); g.fillStyle = "#6a6c68"; g.fillRect(777, 528, 2, 42);
    g.fillStyle = "#8a8c88"; for (const [rx, ry] of [[x0 + 5, y0 + 5], [x1 - 5, y0 + 5], [x0 + 5, y1 - 5], [x1 - 5, y1 - 5]]) { g.beginPath(); g.arc(rx, ry, 2, 0, 7); g.fill(); }
  })();
  g.globalCompositeOperation = "multiply";
  g.fillStyle = day ? "rgb(236,232,226)" : "rgb(112,106,122)"; g.fillRect(0, 0, W, H);
  g.globalCompositeOperation = "lighter";
  const glow = (x, y, r, rgb, a) => { const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, `rgba(${rgb},${a})`); gr.addColorStop(1, `rgba(${rgb},0)`); g.fillStyle = gr; g.fillRect(x - r, y - r, 2 * r, 2 * r); };
  glow(510, 420, 430, "255,130,50", day ? 0.07 : 0.22);
  if (!day) G.SCONCES.forEach(([x, y]) => glow(x, y - 40, 130, "255,190,110", 0.16));
  const L = sk.light.join(",");
  glow(140, 190, day ? 330 : 240, L, day ? 0.22 : 0.12);
  g.fillStyle = vgrad(g, 180, 640, `rgba(${L},${day ? 0.14 : 0.09})`, `rgba(${L},0)`);
  poly(g, [[80, 200], [205, 200], [440, 640], [150, 640]]); g.fill();
  g.globalCompositeOperation = "source-over";
  if (mirror) { g.setTransform(scale, 0, 0, scale, 0, 0); }
  const vg = g.createRadialGradient(W / 2, H / 2 + 20, 220, W / 2, H / 2, 640);
  vg.addColorStop(0, "rgba(0,0,0,0)"); vg.addColorStop(1, `rgba(0,0,0,${day ? 0.35 : 0.6})`); g.fillStyle = vg; g.fillRect(0, 0, W, H);
  return c;
}
