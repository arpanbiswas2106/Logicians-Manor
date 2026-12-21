const LEVEL_COUNT = 30;
const MANORS = ["Ravenscroft Manor", "Blackwood Hall", "Thornfield House", "Ashcombe Abbey",
  "Wyvern Castle", "The Logician's Keep"];
const ROOM_NAMES = ["The Study", "The Library", "The Parlour", "The Music Room", "The Grand Hall",
  "The Conservatory", "The Chapel", "The Gallery", "The Observatory", "The Armoury",
  "The Billiard Room", "The Map Room", "The Clock Tower", "The Wine Cellar", "The Nursery",
  "The Solar", "The Scriptorium", "The Orangery", "The Trophy Room", "The Chart Room",
  "The Long Gallery", "The Oratory", "The Buttery", "The Great Chamber", "The Undercroft",
  "The Alchemist's Den", "The Cartographer's Loft", "The Sealed Vault", "The Inner Sanctum", "The Final Door"];
const DIFFS = ["easy", "normal", "hard"];
const DIFF = {
  easy: { label: "Easy", mult: 0.7, colour: "#79c487", blurb: "More time and hints, smaller puzzles, extra pieces given." },
  normal: { label: "Normal", mult: 1.0, colour: "#d8b25e", blurb: "The manor as its builder intended." },
  hard: { label: "Hard", mult: 1.5, colour: "#e5624c", blurb: "Less time, fewer hints, bigger boards, subtler clues." },
};
const PIECES = {
  queen: { sym: "♛", rule: "Queens attack along rows, columns and diagonals." },
  rook: { sym: "♜", rule: "Rooks attack along rows and columns." },
  bishop: { sym: "♝", rule: "Bishops attack along diagonals." },
  knight: { sym: "♞", rule: "Knights attack in an L: two squares one way, one square the other." },
  king: { sym: "♚", rule: "Kings attack every touching square, diagonals included." },
};
const BOOKS = [
  { name: "Red", title: "On Arcs", col: "#a8322a", h: 270 }, { name: "Blue", title: "Backtracking", col: "#2f5f97", h: 300 },
  { name: "Green", title: "Heuristics", col: "#3c7f47", h: 250 }, { name: "Gold", title: "Forward Checks", col: "#b8901e", h: 285 },
  { name: "Violet", title: "Search Trees", col: "#6c3f8f", h: 260 }, { name: "Teal", title: "Domains", col: "#23807e", h: 290 },
  { name: "Brown", title: "Constraints", col: "#7a4a26", h: 265 }, { name: "Black", title: "Proofs", col: "#2a2a30", h: 280 }];

function levelConfig(k, diff) {
  diff = diff || "normal";
  const t = k / 29;
  let rows = Math.round(5 + 2 * t), cols = Math.round(8 + 3 * t), regions = Math.round(10 + 9.5 * t);
  let pieces = Math.min(8, 4 + Math.floor(k / 6)), books = Math.min(8, 4 + Math.floor(k / 5));
  let safe = Math.min(6, 3 + Math.floor(k / 10)), hints = Math.max(1, 5 - Math.floor(k / 7));
  let time = 360 + 8 * k, subtle = k >= 12 ? 1 : 0, pins = 0;
  if (diff === "easy") {
    regions -= 3; pieces = Math.max(4, pieces - 1); books = Math.max(4, books - 1); safe = Math.max(3, safe - 1);
    subtle = 0; hints += 2; time = Math.round(time * 1.35); pins = 2;
  } else if (diff === "hard") {
    regions = Math.min(Math.floor(rows * cols / 3), regions + 3); pieces = Math.min(9, pieces + 1);
    books = Math.min(8, books + 1); safe = Math.min(6, safe + 1); subtle = 2; hints = Math.max(1, hints - 1);
    time = Math.round(time * 0.82);
  }
  return { k, diff, rows, cols, regions, pieces, books, safe, hints, time, subtle, pins,
    theme: k % 10, name: ROOM_NAMES[k], manor: MANORS[Math.floor(k / 5)] };
}

function shuffle(a) { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
function pick(a) { return a[Math.floor(Math.random() * a.length)]; }
function range(n) { return Array.from({ length: n }, (_, i) => i); }
const ORD = ["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th"];

function solveMap(n, adj, fixed, limit) {
  const col = new Array(n).fill(-1), out = [];
  for (const r in fixed) col[r] = fixed[r];
  function domain(r) {
    const used = new Set(adj[r].map(q => col[q]).filter(c => c >= 0));
    return shuffle([0, 1, 2].filter(c => !used.has(c)));
  }
  function rec() {
    if (out.length >= limit) return;
    let best = -1, bestDom = null;
    for (let r = 0; r < n; r++) if (col[r] < 0) {
      const d = domain(r);
      if (!d.length) return;
      if (!bestDom || d.length < bestDom.length) { best = r; bestDom = d; if (d.length === 1) break; }
    }
    if (best < 0) { out.push(col.slice()); return; }
    for (const c of bestDom) { col[best] = c; rec(); col[best] = -1; if (out.length >= limit) return; }
  }
  for (const r in fixed) for (const q of adj[r]) if (fixed[q] === fixed[r]) return out;
  rec();
  return out;
}

function genMap(rows, cols, n, pins) {
  for (let attempt = 0; attempt < 80; attempt++) {
    const cell = new Array(rows * cols).fill(-1);
    const seeds = shuffle(range(rows * cols)).slice(0, n);
    const front = seeds.map((s, i) => { cell[s] = i; return [s]; });
    let left = rows * cols - n, guard = 0;
    while (left > 0 && guard++ < 100000) {
      const i = Math.floor(Math.random() * n), f = front[i];
      if (!f.length) continue;
      const s = pick(f), r = Math.floor(s / cols), c = s % cols;
      const nb = [[r - 1, c], [r + 1, c], [r, c - 1], [r, c + 1]].filter(([a, b]) => a >= 0 && b >= 0 && a < rows && b < cols)
        .map(([a, b]) => a * cols + b).filter(q => cell[q] < 0);
      if (!nb.length) { f.splice(f.indexOf(s), 1); continue; }
      const q = pick(nb); cell[q] = i; f.push(q); left--;
    }
    if (left > 0) continue;
    const adjSet = range(n).map(() => new Set());
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
      const a = cell[r * cols + c];
      if (c + 1 < cols && cell[r * cols + c + 1] !== a) { adjSet[a].add(cell[r * cols + c + 1]); adjSet[cell[r * cols + c + 1]].add(a); }
      if (r + 1 < rows && cell[(r + 1) * cols + c] !== a) { adjSet[a].add(cell[(r + 1) * cols + c]); adjSet[cell[(r + 1) * cols + c]].add(a); }
    }
    const adj = adjSet.map(s => [...s]);
    const first = solveMap(n, adj, {}, 1);
    if (!first.length) continue;
    const sol = first[0], givens = {};
    for (let guard2 = 0; guard2 < n; guard2++) {
      const sols = solveMap(n, adj, givens, 2);
      const other = sols.find(s => s.some((v, i) => v !== sol[i]));
      if (!other) break;
      const diff = range(n).filter(i => other[i] !== sol[i] && !(i in givens));
      const r = pick(diff); givens[r] = sol[r];
    }
    for (let p = 0; p < pins; p++) {
      const free = range(n).filter(i => !(i in givens));
      if (free.length > 2) { const r = pick(free); givens[r] = sol[r]; }
    }
    const anchor = range(n).map(i => {
      const cs = range(rows * cols).filter(q => cell[q] === i);
      let best = cs[0], bs = -1;
      for (const q of cs) {
        const r = Math.floor(q / cols), c = q % cols;
        const inner = [[r - 1, c], [r + 1, c], [r, c - 1], [r, c + 1]].filter(([a, b]) => a >= 0 && b >= 0 && a < rows && b < cols && cell[a * cols + b] === i).length;
        if (inner > bs) { bs = inner; best = q; }
      }
      return best;
    });
    const colors = new Array(n).fill(-1);
    for (const r in givens) colors[r] = givens[r];
    return { kind: "map", rows, cols, n, cell, adj, sol, givens, colors, anchor };
  }
  throw new Error("map generation failed");
}
function mapConflicts(m) {
  const bad = new Set();
  for (let r = 0; r < m.n; r++) if (m.colors[r] >= 0) for (const q of m.adj[r]) if (m.colors[q] === m.colors[r]) { bad.add(r); bad.add(q); }
  return bad;
}
function mapSolved(m) { return m.colors.every(c => c >= 0) && mapConflicts(m).size === 0; }

function clash(piece, r1, c1, r2, c2) {
  if (r1 === r2 || c1 === c2) return true;
  const dr = Math.abs(r1 - r2), dc = Math.abs(c1 - c2);
  if (piece === "queen" || piece === "bishop") return dr === dc;
  if (piece === "knight") return (dr === 1 && dc === 2) || (dr === 2 && dc === 1);
  if (piece === "king") return dr <= 1 && dc <= 1;
  return false;
}
function solveChess(N, piece, blocked, givens, limit) {
  const pos = [], out = [], usedCol = new Array(N).fill(false);
  function rec(r) {
    if (out.length >= limit) return;
    if (r === N) { out.push(pos.slice()); return; }
    const opts = (r in givens) ? [givens[r]] : shuffle(range(N));
    for (const c of opts) {
      if (usedCol[c] || blocked.has(r * N + c)) continue;
      let ok = true;
      for (let q = 0; q < r; q++) if (clash(piece, q, pos[q], r, c)) { ok = false; break; }
      if (!ok) continue;
      pos.push(c); usedCol[c] = true; rec(r + 1); pos.pop(); usedCol[c] = false;
      if (out.length >= limit) return;
    }
  }
  rec(0);
  return out;
}
function genChess(piece, N, pins) {
  const sol = solveChess(N, piece, new Set(), {}, 1)[0];
  const blocked = new Set(), givens = {};
  for (let guard = 0; guard < 4 * N; guard++) {
    const other = solveChess(N, piece, blocked, givens, 2).find(s => s.some((v, i) => v !== sol[i]));
    if (!other) break;
    const rows = range(N).filter(r => other[r] !== sol[r] && !(r in givens));
    const r = pick(rows);
    if (blocked.size < N + 1 && Math.random() < 0.72) blocked.add(r * N + other[r]);
    else givens[r] = sol[r];
  }
  for (let p = 0; p < pins; p++) {
    const free = range(N).filter(r => !(r in givens));
    if (free.length > 2 && Object.keys(givens).length < N - 2) { const r = pick(free); givens[r] = sol[r]; }
  }
  const board = new Array(N).fill(-1);
  for (const r in givens) board[r] = givens[r];
  return { kind: "chess", piece, N, sol, blocked, givens, board };
}
function chessConflicts(q) {
  const bad = new Set(), pts = [];
  q.board.forEach((c, r) => { if (c >= 0) pts.push([r, c]); });
  const colCount = {};
  pts.forEach(([, c]) => colCount[c] = (colCount[c] || 0) + 1);
  for (let i = 0; i < pts.length; i++) for (let j = i + 1; j < pts.length; j++)
    if (clash(q.piece, pts[i][0], pts[i][1], pts[j][0], pts[j][1])) { bad.add(pts[i][0]); bad.add(pts[j][0]); }
  pts.forEach(([r, c]) => { if (q.blocked.has(r * q.N + c)) bad.add(r); });
  return bad;
}
function chessSolved(q) { return q.board.every(c => c >= 0) && chessConflicts(q).size === 0; }

function permutations(n) {
  const out = [], a = range(n);
  function rec(k) { if (k === n) { out.push(a.slice()); return; } for (let i = k; i < n; i++) { [a[k], a[i]] = [a[i], a[k]]; rec(k + 1); [a[k], a[i]] = [a[i], a[k]]; } }
  rec(0); return out;
}
function bookClue(n, sol, subtle) {
  const pos = []; sol.forEach((b, p) => pos[b] = p);
  const nm = b => BOOKS[b].name;
  const a = Math.floor(Math.random() * n); let b = Math.floor(Math.random() * (n - 1)); if (b >= a) b++;
  const kinds = subtle ? ["left", "left", "next", "notnext", "between", "right", "notend", "end"] :
    ["left", "right", "right", "next", "at", "at", "end", "notend", "between"];
  const kind = pick(kinds);
  const P = o => { const p = []; o.forEach((bk, i) => p[bk] = i); return p; };
  switch (kind) {
    case "left": { const [x, y] = pos[a] < pos[b] ? [a, b] : [b, a];
      return { text: `The ${nm(x)} book stands somewhere left of the ${nm(y)} book.`, f: o => { const p = P(o); return p[x] < p[y]; } }; }
    case "right": { const x = sol[pos[a]], p0 = pos[a]; if (p0 === 0) return null; const y = sol[p0 - 1];
      return { text: `The ${nm(x)} book is directly right of the ${nm(y)} book.`, f: o => { const p = P(o); return p[x] === p[y] + 1; } }; }
    case "next": { const p0 = pos[a], q = p0 + 1 < n ? p0 + 1 : p0 - 1, y = sol[q];
      return { text: `The ${nm(a)} and ${nm(y)} books stand side by side.`, f: o => { const p = P(o); return Math.abs(p[a] - p[y]) === 1; } }; }
    case "notnext": if (Math.abs(pos[a] - pos[b]) === 1) return null;
      return { text: `The ${nm(a)} and ${nm(b)} books are not next to each other.`, f: o => { const p = P(o); return Math.abs(p[a] - p[b]) !== 1; } };
    case "between": { const d = Math.abs(pos[a] - pos[b]) - 1;
      return { text: d === 0 ? `No book stands between the ${nm(a)} and ${nm(b)} books.` : `Exactly ${d} book${d > 1 ? "s stand" : " stands"} between the ${nm(a)} and ${nm(b)} books.`,
        f: o => { const p = P(o); return Math.abs(p[a] - p[b]) - 1 === d; } }; }
    case "at": return { text: `The ${nm(a)} book is ${ORD[pos[a]]} from the left.`, f: o => o[pos[a]] === a };
    case "end": if (pos[a] !== 0 && pos[a] !== n - 1) return null;
      return { text: `The ${nm(a)} book stands at one end of the shelf.`, f: o => { const p = P(o)[a]; return p === 0 || p === n - 1; } };
    case "notend": if (pos[a] === 0 || pos[a] === n - 1) return null;
      return { text: `The ${nm(a)} book is not at either end.`, f: o => { const p = P(o)[a]; return p !== 0 && p !== n - 1; } };
  }
  return null;
}
function genBooks(n, subtle) {
  const sol = shuffle(range(n));
  let cands = permutations(n);
  const clues = [];
  for (let guard = 0; guard < 400 && cands.length > 1; guard++) {
    const cl = bookClue(n, sol, subtle);
    if (!cl || !cl.f(sol)) continue;
    const next = cands.filter(cl.f);
    if (next.length === cands.length) continue;
    if (next.length > 1 && cands.length > 8 && next.length < cands.length / 12 && Math.random() < 0.5) continue;
    cands = next; clues.push(cl);
  }
  while (cands.length > 1) {
    const p = range(n).find(i => cands.some(c => c[i] !== sol[i]));
    const cl = { text: `The ${BOOKS[sol[p]].name} book is ${ORD[p]} from the left.`, f: o => o[p] === sol[p] };
    cands = cands.filter(cl.f); clues.push(cl);
  }
  let order = shuffle(range(n));
  while (order.every((b, i) => b === sol[i])) order = shuffle(range(n));
  return { kind: "books", n, sol, clues, order, sel: -1 };
}
function booksSolved(b) { return b.order.every((x, i) => x === b.sol[i]); }

function safeCands(n) {
  const out = [], cur = [], used = new Array(10).fill(false);
  (function rec() {
    if (cur.length === n) { out.push(cur.slice()); return; }
    for (let d = 0; d < 10; d++) if (!used[d]) { used[d] = true; cur.push(d); rec(); cur.pop(); used[d] = false; }
  })();
  return out;
}
const PRIMES = new Set([2, 3, 5, 7]);
function safeClue(code, subtle) {
  const n = code.length, i = Math.floor(Math.random() * n); let j = Math.floor(Math.random() * (n - 1)); if (j >= i) j++;
  const kinds = subtle ? ["pairsum", "diff", "double", "parity", "prime", "largest", "smallest", "sum", "gt"] :
    ["pairsum", "diff", "double", "parity", "prime", "largest", "sum", "is", "gt"];
  const k = pick(kinds), a = code[i], b = code[j];
  switch (k) {
    case "pairsum": return { text: `The ${ORD[i]} and ${ORD[j]} digits add up to ${a + b}.`, f: c => c[i] + c[j] === a + b };
    case "diff": if (a <= b) return null; return { text: `The ${ORD[i]} digit is ${a - b} more than the ${ORD[j]}.`, f: c => c[i] - c[j] === a - b };
    case "double": if (a !== 2 * b) return null; return { text: `The ${ORD[i]} digit is double the ${ORD[j]}.`, f: c => c[i] === 2 * c[j] };
    case "parity": return { text: `The ${ORD[i]} digit is ${a % 2 ? "odd" : "even"}.`, f: c => c[i] % 2 === a % 2 };
    case "prime": return { text: `The ${ORD[i]} digit is ${PRIMES.has(a) ? "" : "not "}a prime number.`, f: c => PRIMES.has(c[i]) === PRIMES.has(a) };
    case "largest": if (Math.max(...code) !== a) return null; return { text: `The ${ORD[i]} digit is the largest.`, f: c => Math.max(...c) === c[i] };
    case "smallest": if (Math.min(...code) !== a) return null; return { text: `The ${ORD[i]} digit is the smallest.`, f: c => Math.min(...c) === c[i] };
    case "sum": { const s = code.reduce((x, y) => x + y, 0); return { text: `All ${n} digits add up to ${s}.`, f: c => c.reduce((x, y) => x + y, 0) === s }; }
    case "is": return { text: `The ${ORD[i]} digit is ${a}.`, f: c => c[i] === a };
    case "gt": if (a <= b) return null; return { text: `The ${ORD[i]} digit is bigger than the ${ORD[j]}.`, f: c => c[i] > c[j] };
  }
  return null;
}
function genSafe(n, subtle) {
  let cands = safeCands(n);
  const code = pick(cands).slice(), clues = [{ text: "No digit appears twice.", f: () => true }];
  for (let guard = 0; guard < 600 && cands.length > 1; guard++) {
    const cl = safeClue(code, subtle);
    if (!cl || !cl.f(code)) continue;
    const next = cands.filter(cl.f);
    if (next.length === cands.length) continue;
    cands = next; clues.push(cl);
  }
  while (cands.length > 1) {
    const i = range(n).find(p => cands.some(c => c[p] !== code[p]));
    const cl = { text: `The ${ORD[i]} digit is ${code[i]}.`, f: c => c[i] === code[i] };
    cands = cands.filter(cl.f); clues.push(cl);
  }
  return { kind: "safe", n, code, clues, entry: "", known: new Array(n).fill(-1), opened: false, broken: [] };
}

function genLevel(k, diff, piece) {
  const cfg = levelConfig(k, diff);
  return {
    map: genMap(cfg.rows, cfg.cols, cfg.regions, cfg.pins),
    chess: genChess(piece, cfg.pieces, cfg.pins),
    books: genBooks(cfg.books, cfg.subtle),
    safe: genSafe(cfg.safe, cfg.subtle),
    code: range(4).map(() => Math.floor(Math.random() * 10)),
  };
}
