const IN_GAME = ["room", "painting", "chess", "books", "safe", "door"];
const $ = s => document.querySelector(s);
const stage = $("#stage"), roomCv = $("#room"), fxCv = $("#fx"), ui = $("#ui"), hud = $("#hud"), fade = $("#fade"), tip = $("#tip");
const rctx = roomCv.getContext("2d"), fctx = fxCv.getContext("2d");
let SAVE = { player: "", players: {}, board: [] };
try { const s = JSON.parse(localStorage.getItem("logicians-manor") || "null"); if (s && s.players) SAVE = s; } catch (e) { }
function save() { try { localStorage.setItem("logicians-manor", JSON.stringify(SAVE)); } catch (e) { } }
const S = { scene: SAVE.player ? "menu" : "name", level: 0, cfg: levelConfig(0), found: [false, false, false, false], code: [0, 0, 0, 0],
  runScore: 0, hintsLeft: 0, paused: false, escape: null, fx: [], slotShown: {}, doorEntry: "", pieceOrder: shuffle(Object.keys(PIECES)), pieceI: 0,
  hover: null, toasts: [], diffTarget: 0, pulseUntil: 0, lightning: 0, nextLightning: performance.now() / 1000 + 8 };
function prof() { const n = SAVE.player || "Player"; return SAVE.players[n] || (SAVE.players[n] = { best_level: 0, checkpoint: 0, checkpoint_score: 0, best_score: 0, mode: "night", difficulty: "normal" }); }
const day = () => prof().mode === "day";
const difficulty = () => DIFF[prof().difficulty] ? prof().difficulty : "normal";
const mirrorFor = k => k % 2 === 1;
const now = () => performance.now() / 1000;
const fmt = s => { s = Math.max(0, Math.ceil(s)); return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); };
const esc = t => String(t).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function remaining() { if (S.escape) return S.escape.rem; return S.deadline - (S.paused ? S.pauseStart : now()); }

let lastSec = -1;
let scale = 1, R = 1, roomImg = null, roomKey = "";
function fit() {
  const w = window.innerWidth, h = window.innerHeight;
  scale = Math.min(w / W, h / H);
  stage.style.transform = `translate(${(w - W * scale) / 2}px,${(h - H * scale) / 2}px) scale(${scale})`;
  R = Math.min(3, scale * (window.devicePixelRatio || 1));
  for (const c of [roomCv, fxCv]) { c.width = Math.round(W * R); c.height = Math.round(H * R); }
  roomKey = "";
}
window.addEventListener("resize", fit);
function ensureRoom() {
  const inRoom = IN_GAME.includes(S.scene) || ["cleared", "gameover", "victory", "loading"].includes(S.scene);
  const theme = inRoom ? S.cfg.theme : (prof().checkpoint || 0) % 10;
  const mirror = inRoom ? mirrorFor(S.level) : false, N = inRoom && S.chess ? S.chess.N : 4;
  const key = [theme, day(), mirror, N, R].join("|");
  if (key !== roomKey) { roomKey = key; roomImg = buildRoom(theme, day(), mirror, N, R); S.mirror = mirror; S.sky = skyKind(THEMES[theme], day()); }
}

function go(scene, color, after) {
  fade.style.background = color || "#000"; fade.style.opacity = 1;
  setTimeout(() => { S.scene = scene; if (after) after(); render(); fade.style.opacity = 0; }, 230);
}
function toast(title, body, kind) {
  const el = document.createElement("div"); el.className = "toast " + (kind || "");
  el.innerHTML = `<i>${kind === "good" ? "✓" : kind === "bad" ? "!" : "i"}</i><div><b>${esc(title)}</b>${body ? `<p>${esc(body)}</p>` : ""}</div>`;
  $("#toasts").appendChild(el); setTimeout(() => el.classList.add("out"), 4200); setTimeout(() => el.remove(), 4700);
}
function startRun(level) {
  const p = prof(); S.runScore = level && level === p.checkpoint ? p.checkpoint_score : 0; S.diffTarget = level; go("difficulty");
}
function setDiff(d) { prof().difficulty = d; save(); render(); }
function enterRoom(level) {
  go("loading", "#000", () => {
    S.level = level; S.cfg = levelConfig(level, difficulty());
    setTimeout(() => {
      const piece = S.pieceOrder[S.pieceI++ % 5];
      Object.assign(S, genLevel(level, S.cfg.diff, piece));
      S.found = [false, false, false, false]; S.slotShown = {}; S.fx = []; S.escape = null; S.doorEntry = ""; S.paused = false;
      S.hintsLeft = S.cfg.hints; S.deadline = now() + S.cfg.time + 2.5; S.warned = {}; S.pulseUntil = now() + 6; S.cardT0 = now();
      go("room");
    }, 60);
  });
}
function markFound(name) {
  const slot = SLOT[name]; if (S.found[slot]) return;
  SFX.found();
  S.found[slot] = true; S.slotShown[slot] = false;
  S.fx.push({ k: "fly", slot, x: 300, y: 360, t0: now() + 0.15 });
  const left = S.found.filter(f => !f).length;
  toast(`Digit ${slot + 1} of the door code is ${S.code[slot]}`, left ? `${left} digit${left > 1 ? "s" : ""} still hidden.` : "All four digits found. Try the door!", "good");
}
function useHint(name) {
  const slot = SLOT[name];
  if (S.found[slot]) return toast("Already solved");
  if (S.hintsLeft <= 0) return SFX.wrong(), toast("No hints left in this room", "You will have to reason it out.", "bad");
  S.hintsLeft--; SFX.hint();
  if (name === "painting") {
    const m = S.map, bad = mapConflicts(m);
    const r = [...bad].find(i => !(i in m.givens)) ?? range(m.n).find(i => m.colors[i] !== m.sol[i]);
    m.colors[r] = m.sol[r]; toast("Hint", `One region must be ${PAINT_NAMES[m.sol[r]].toLowerCase()}. It is now painted.`);
    if (mapSolved(m)) markFound("painting");
  } else if (name === "chess") {
    const q = S.chess, r = range(q.N).find(i => q.board[i] !== q.sol[i]);
    q.board[r] = q.sol[r]; toast("Hint", `Row ${q.N - r}: the ${q.piece} belongs on ${"abcdefghi"[q.sol[r]]}${q.N - r}.`);
    if (chessSolved(q)) markFound("chess");
  } else if (name === "books") {
    const b = S.books, i = b.order.findIndex((x, p) => x !== b.sol[p]), j = b.order.indexOf(b.sol[i]);
    [b.order[i], b.order[j]] = [b.order[j], b.order[i]]; b.sel = -1;
    toast("Hint", `The ${BOOKS[b.sol[i]].name} book belongs ${ORD[i]} from the left.`);
    if (booksSolved(b)) markFound("books");
  } else {
    const s = S.safe, i = s.known.findIndex(v => v < 0); s.known[i] = s.code[i];
    toast("Hint", `The ${ORD[i]} digit of the combination is ${s.code[i]}.`);
  }
  render();
}
function roomEscaped() {
  const rem = Math.floor(remaining()), base = 250 + 25 * (S.level + 1);
  const parts = [["Room bonus", base], [`Time left ${fmt(rem)} × 2`, 2 * rem], ["Unused hints × 75", 75 * S.hintsLeft]];
  const info = DIFF[S.cfg.diff];
  if (info.mult !== 1) { const sub = parts.reduce((a, p) => a + p[1], 0); parts.push([`${info.label} difficulty ×${info.mult}`, Math.round(sub * info.mult) - sub]); }
  S.breakdown = parts; S.runScore += parts.reduce((a, p) => a + p[1], 0);
  const p = prof(); p.best_level = Math.max(p.best_level, S.level + 1);
  if ((S.level + 1) % 5 === 0 && S.level + 1 < LEVEL_COUNT) { p.checkpoint = S.level + 1; p.checkpoint_score = S.runScore; }
  let next = "cleared";
  if (S.level + 1 >= LEVEL_COUNT) { record("escaped"); p.checkpoint = 0; p.checkpoint_score = 0; next = "victory"; }
  save();
  S.fx = S.fx.filter(e => e.k === "ripple");
  SFX.unlock();
  go("room", "#000", () => { S.escape = { rem, t0: now() + 0.3, next }; });
}
function record(result) {
  if (S.runScore <= 0 && result !== "escaped") return;
  SAVE.board.push({ name: SAVE.player, score: S.runScore, level: S.level + 1, result, diff: S.cfg.diff, date: new Date().toISOString().slice(0, 10) });
  SAVE.board.sort((a, b) => b.score - a.score); SAVE.board.length = Math.min(SAVE.board.length, 30);
  prof().best_score = Math.max(prof().best_score, S.runScore); save();
}
function timeUp() { $("#toasts").innerHTML = ""; record("trapped"); SFX.gameover(); S.rain = { t0: now(), kind: "gameover" }; go("gameover"); }
function quitToMenu() { if (IN_GAME.includes(S.scene)) record("gave up"); S.paused = false; go("menu"); }
function togglePause() { if (!IN_GAME.includes(S.scene)) return; if (S.paused) { S.deadline += now() - S.pauseStart; S.paused = false; } else { S.paused = true; S.pauseStart = now(); } render(); }
function toggleMode() { SFX.click(); prof().mode = day() ? "night" : "day"; save(); toast(day() ? "Day mode" : "Night mode", "The manor is relit."); render(); }

function progressRing(pct, r) {
  const c = 2 * Math.PI * r;
  return `<svg width="${2 * r + 12}" height="${2 * r + 12}" viewBox="0 0 ${2 * r + 12} ${2 * r + 12}"><circle cx="${r + 6}" cy="${r + 6}" r="${r}" class="ring-bg"/><circle cx="${r + 6}" cy="${r + 6}" r="${r}" class="ring-fg" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - pct)}" transform="rotate(-90 ${r + 6} ${r + 6})"/></svg>`;
}
function pills(y) {
  return `<div class="pills" style="top:${y}px">${DIFFS.map(d => `<button class="pill ${d === difficulty() ? "on" : ""}" style="--c:${DIFF[d].colour}" data-act="diff" data-arg="${d}"><i></i>${DIFF[d].label} <span>×${DIFF[d].mult}</span></button>`).join("")}</div>`;
}
function board(limit) {
  const rows = SAVE.board.slice(0, limit);
  return `<table class="lb"><thead><tr><th>#</th><th>Player</th><th>Score</th><th>Level</th><th>Result</th><th>Mode</th><th>Date</th></tr></thead><tbody>${rows.length ? rows.map((e, i) => `<tr class="${e.name === SAVE.player ? "me" : ""}"><td><span class="medal m${i}">${i + 1}</span></td><td>${esc(e.name)}</td><td>${e.score.toLocaleString()}</td><td>${e.level} / ${LEVEL_COUNT}</td><td>${e.result}</td><td>${DIFF[e.diff] ? DIFF[e.diff].label : "Normal"}</td><td>${e.date}</td></tr>`).join("") : `<tr><td colspan="7" class="empty">No runs yet. Be the first.</td></tr>`}</tbody></table>`;
}
function puzzleFrame(name, idx, title, desc, left, right) {
  const solved = S.found[SLOT[name]];
  return `<div class="pz glide"><div class="pz-head"><div class="eyebrow">Puzzle ${idx} of 4</div><h2>${title}</h2><p>${desc}</p></div>
  <div class="pz-left">${left}${solved ? `<div class="solved-chip">Door code, digit ${SLOT[name] + 1}<b>${S.code[SLOT[name]]}</b></div>` : ""}</div>
  <div class="pz-right panel">${right}</div>
  <div class="pz-foot"><button class="btn" data-act="back">← Back to room</button>${name !== "door" ? `<button class="btn" data-act="hint" data-arg="${name}" ${S.hintsLeft && !solved ? "" : "disabled"}>Hint<small>${S.hintsLeft} left in this room</small></button>` : ""}${name === "painting" || name === "chess" ? `<button class="btn" data-act="reset" data-arg="${name}" ${solved ? "disabled" : ""}>Clear</button>` : ""}</div></div>`;
}
function keypad(entry, n, act) {
  return `<div class="display">${range(n).map(i => `<span>${entry[i] ?? ""}</span>`).join("")}</div><div class="keys">${["1", "2", "3", "4", "5", "6", "7", "8", "9", "C", "0", "OK"].map(k => `<button class="key ${k === "OK" ? "ok" : ""}" data-act="${act}" data-arg="${k}">${k}</button>`).join("")}</div>`;
}
function render() {
  ensureRoom();
  const sc = S.scene, blur = sc !== "room";
  roomCv.style.filter = blur ? (sc === "menu" || sc === "name" || sc === "difficulty" ? "blur(7px) brightness(.5)" : "blur(9px) brightness(.45)") : "none";
  stage.dataset.scene = sc;
  let h = "";
  if (sc === "name") {
    h = `<div class="title glide" style="left:50%;top:110px;transform:translateX(-50%);text-align:center"><div class="eyebrow big">The Logician's</div><h1>Manor</h1><p class="sub">An escape room in thirty locked rooms</p></div>
    <form class="panel namebox glide" data-form="name"><h3>Who is entering the manor?</h3><p class="muted">Your name appears on the leaderboard.</p><input id="pname" maxlength="14" autocomplete="off" placeholder="Your name" value="${esc(SAVE.player || "")}"><button class="btn primary" type="submit">Continue</button></form>`;
  } else if (sc === "menu") {
    const p = prof(), best = p.best_level, cp = p.checkpoint;
    const items = cp ? [["Continue", `Level ${cp + 1} · ${ROOM_NAMES[cp]}`, `run:${cp}`], ["New game", "Start again from level 1", "run:0"]] : [["Begin", "Level 1 · The Study", "run:0"]];
    h = `<div class="title glide" style="left:72px;top:118px"><div class="eyebrow big">The Logician's</div><h1>Manor</h1><p class="sub">An escape room in thirty locked rooms</p><hr></div>
    <div class="menu glide" style="left:72px;top:300px">${items.map(([t, s, a], i) => `<button class="${i === 0 ? "btn primary tall" : "link"}" data-act="${a}">${t}${i === 0 ? `<small>${s}</small>` : `<small>${s}</small>`}</button>`).join("")}
      <button class="link" data-act="lb">Leaderboard</button><button class="link" data-act="help">How to play</button><button class="link" data-act="mode">Switch to ${day() ? "night" : "day"} mode</button><button class="link" data-act="sound">Sound: ${SFX.muted ? "off" : "on"}</button><button class="link" data-act="player">Change player</button></div>
    <div class="panel progress glide"><div class="eyebrow">Progress</div><h3>Welcome back, ${esc(SAVE.player)}</h3><p class="muted">Next room on ${DIFF[difficulty()].label} difficulty</p>
      <div class="pr-row"><div class="ringbox">${progressRing(best / LEVEL_COUNT, 40)}<div><b>${Math.round(100 * best / LEVEL_COUNT)}%</b><small>complete</small></div></div><div><b>${best} of ${LEVEL_COUNT} rooms escaped</b><p class="muted">${LEVEL_COUNT - best} still locked<br>Best run ${p.best_score.toLocaleString()}</p></div></div>
      ${MANORS.map((m, i) => `<div class="manor ${best >= i * 5 ? "" : "locked"}"><span>${m}</span><span class="sq">${range(5).map(r => { const k = i * 5 + r; return `<i class="${k < best ? "done" : k === best ? "next" : ""} ${k === cp && cp ? "cp" : ""}"></i>`; }).join("")}</span></div>`).join("")}
      <p class="faint">Gold outline marks the checkpoint you can continue from.</p></div>
    <p class="keys-hint">P pause · Esc back · digits type on keypads</p>`;
  } else if (sc === "difficulty") {
    const lvl = S.diffTarget;
    h = `<button class="btn back" data-act="menu">← Back</button><div class="center-head glide"><div class="eyebrow">Level ${lvl + 1} of ${LEVEL_COUNT} · ${MANORS[Math.floor(lvl / 5)]}</div><h2>Choose the difficulty for ${ROOM_NAMES[lvl]}</h2><p class="muted">You can pick a different difficulty before every room.</p></div>
    <div class="cards glide">${DIFFS.map(d => { const c = levelConfig(lvl, d), on = d === difficulty(); return `<button class="card ${on ? "on" : ""}" style="--c:${DIFF[d].colour}" data-act="diff" data-arg="${d}"><i></i><h3>${DIFF[d].label}</h3><p class="blurb">${DIFF[d].blurb}</p>
      <dl><dt>Time on the clock</dt><dd>${fmt(c.time)}</dd><dt>Hints</dt><dd>${c.hints}</dd><dt>Chess board</dt><dd>${c.pieces} × ${c.pieces}</dd><dt>Painting regions</dt><dd>${c.regions}</dd><dt>Books on the shelf</dt><dd>${c.books}</dd><dt>Safe digits</dt><dd>${c.safe}</dd><dt>Clues</dt><dd>${c.subtle ? "subtle" : "plain"}</dd><dt>Room score</dt><dd>×${DIFF[d].mult.toFixed(1)}</dd></dl></button>`; }).join("")}</div>
    <button class="btn primary enter" data-act="enter" data-arg="${lvl}">Enter ${ROOM_NAMES[lvl]}</button>`;
  } else if (sc === "loading") {
    h = `<div class="center-head" style="top:250px"><div class="eyebrow">Level ${S.level + 1} of ${LEVEL_COUNT}</div><h2>${S.cfg.name}</h2><p class="muted">Preparing the room…</p></div>`;
  } else if (sc === "room") {
    if (S.cardT0 && now() - S.cardT0 < 3.4) h = `<div class="card-title"><div class="eyebrow">Level ${S.level + 1} · ${S.cfg.manor}</div><h2>${S.cfg.name}</h2><p>${DIFF[S.cfg.diff].label} · ${fmt(S.cfg.time)} on the clock · ${S.cfg.hints} hint${S.cfg.hints > 1 ? "s" : ""} · the ${S.chess.piece} guards the board</p></div>`;
    if (S.found.every(Boolean) && !S.escape) h += `<div class="door-hint" style="left:${S.mirror ? W - 780 : 780}px">Enter the code</div>`;
  } else if (sc === "painting") {
    const m = S.map, bad = mapConflicts(m), done = m.colors.filter(c => c >= 0).length;
    h = puzzleFrame("painting", 1, "The Painting", "Colour every region so that no two neighbouring regions share a colour. Brass pins mark fixed regions. Click a region to cycle its colour.",
      `<canvas id="mapc" class="mapc"></canvas>`,
      `<h3>Restorer's notes</h3><ul class="notes"><li>Three pigments: ${PAINT_NAMES.map((n, i) => `<span class="sw" style="background:${PAINT[i]}"></span>${n}`).join(" ")}</li><li>Neighbouring regions share an edge, not just a corner.</li><li>Exactly one colouring fits the pins.</li></ul><div class="stat-line">Regions coloured <b>${done} / ${m.n}</b></div><div class="stat-line ${bad.size ? "bad" : ""}">Clashing regions <b>${bad.size}</b></div>`);
  } else if (sc === "chess") {
    const q = S.chess, bad = chessConflicts(q), cs = Math.min(58, Math.floor(372 / q.N));
    const cells = range(q.N * q.N).map(i => { const r = Math.floor(i / q.N), c = i % q.N, blocked = q.blocked.has(i), has = q.board[r] === c;
      return `<button class="sq ${(r + c) % 2 ? "dk" : "lt"} ${blocked ? "blk" : ""} ${has && bad.has(r) ? "bad" : ""} ${has && r in q.givens ? "given" : ""}" data-act="cell" data-arg="${r},${c}" style="font-size:${cs * 0.7}px">${has ? PIECES[q.piece].sym : ""}</button>`; }).join("");
    h = puzzleFrame("chess", 2, "The Chess Table", `Place one ${q.piece} in every row and every column of the ${q.N} × ${q.N} board so that no two ${q.piece}s attack each other.`,
      `<div class="board" style="grid-template-columns:repeat(${q.N},${cs}px);grid-auto-rows:${cs}px">${cells}</div>`,
      `<h3>The ${q.piece}</h3><ul class="notes"><li>${PIECES[q.piece].rule}</li><li>Cracked squares cannot hold a piece.</li><li>Gold pieces are fixed.</li><li>Clicking another square in a row moves that row's piece.</li></ul><div class="stat-line">Placed <b>${q.board.filter(c => c >= 0).length} / ${q.N}</b></div><div class="stat-line ${bad.size ? "bad" : ""}">Under attack <b>${bad.size}</b></div>`);
  } else if (sc === "books") {
    const b = S.books, pos = []; b.order.forEach((bk, p) => pos[bk] = p);
    h = puzzleFrame("books", 3, "The Bookshelf", "Select two books to swap them. Arrange the shelf so that every clue on the note is true.",
      `<div class="shelf">${b.order.map((bk, p) => `<button class="book ${b.sel === p ? "sel" : ""}" style="--c:${BOOKS[bk].col};height:${BOOKS[bk].h * 0.8}px" data-act="book" data-arg="${p}"><span>${BOOKS[bk].title}</span><em>${BOOKS[bk].name}</em></button>`).join("")}</div>`,
      `<h3>A note tucked in the shelf</h3><ul class="clues">${b.clues.map(c => `<li class="${c.f(b.order) ? "ok" : ""}">${c.text}</li>`).join("")}</ul>`);
  } else if (sc === "safe") {
    const s = S.safe;
    h = puzzleFrame("safe", 4, "The Safe", `Deduce the ${s.n}-digit combination from the note, then enter it on the keypad or with your keyboard.`,
      `<div class="safebox ${s.opened ? "open" : ""}">${s.opened ? `<p class="muted">The door swings open.</p>` : keypad(s.entry, s.n, "skey")}</div>`,
      `<h3>A note under the rug</h3><ul class="clues">${s.clues.map((c, i) => `<li class="${s.broken.includes(i) ? "badc" : ""}">${c.text}</li>`).join("")}</ul><div class="stat-line">Digits already known <b>${s.known.map(v => v < 0 ? "?" : v).join(" ")}</b></div>`);
  } else if (sc === "door") {
    const names = ["The painting", "The chess table", "The bookshelf", "The safe"];
    h = puzzleFrame("door", "—", "The Door", "Enter the four digits you have recovered from the room.",
      `<div class="safebox brass">${keypad(S.doorEntry, 4, "dkey")}</div>`,
      `<h3>Recovered digits</h3><ul class="clues">${names.map((n, i) => `<li class="${S.found[i] ? "ok" : ""}">${n} → ${S.found[i] ? S.code[i] : "not found yet"}</li>`).join("")}</ul><p class="muted">Enter the digits in this order, then press OK.</p>`);
  } else if (sc === "cleared") {
    const nxt = levelConfig(S.level + 1, difficulty()), done = S.level + 1; S.diffTarget = S.level + 1;
    h = `<div class="panel endp glide"><div class="eyebrow good">${done % 5 ? "Room escaped" : "Manor escaped"}</div><h2>${S.cfg.name}</h2><p class="muted">Level ${done} of ${LEVEL_COUNT}${done % 5 ? "" : " · checkpoint saved"}</p>
      <div class="rows">${S.breakdown.map(([l, v]) => `<div><span>${l}</span><b class="${v < 0 ? "neg" : ""}">${v < 0 ? "−" : "+"}${Math.abs(v).toLocaleString()}</b></div>`).join("")}<div class="total"><span>Run score</span><b>${S.runScore.toLocaleString()}</b></div></div>
      <div class="bar"><i style="width:${100 * done / LEVEL_COUNT}%"></i></div><p class="muted c">${done} of ${LEVEL_COUNT} rooms escaped · ${LEVEL_COUNT - done} to go</p>
      <p class="c">Next: ${nxt.name} · ${nxt.manor}<br><span class="muted">${nxt.regions}-region painting · ${nxt.pieces} × ${nxt.pieces} board · ${nxt.safe}-digit safe · ${fmt(nxt.time)} · ${nxt.hints} hint${nxt.hints > 1 ? "s" : ""}</span></p>
      <div class="eyebrow c">Difficulty of the next room</div>${pills(0)}
      <button class="btn primary wide" data-act="enter" data-arg="${S.level + 1}">Enter ${nxt.name}</button><button class="btn small" data-act="menu">Main menu</button></div>`;
  } else if (sc === "gameover" || sc === "victory") {
    const cp = prof().checkpoint;
    h = `<div class="panel endp wide2 ${sc === "gameover" ? "danger" : ""} glide"><div class="big-emoji ${sc}" aria-hidden="true">${sc === "gameover" ? "\u{1F635}" : "\u{1F3C6}"}</div><div class="eyebrow ${sc === "gameover" ? "bad" : ""}">${sc === "gameover" ? "The doors are sealed" : "All thirty rooms"}</div><h2>${sc === "gameover" ? "Time's up" : "You escaped the estate"}</h2>
      <p class="muted">${S.cfg.name} · level ${S.level + 1} of ${LEVEL_COUNT} · run score ${S.runScore.toLocaleString()}</p>${board(5)}
      <div class="btnrow">${sc === "gameover" ? `<button class="btn primary" data-act="run:${cp}">Retry from level ${cp + 1}</button>` : ""}<button class="btn" data-act="menu">Main menu</button></div></div>`;
  } else if (sc === "leaderboard") {
    h = `<div class="panel endp wide2 glide"><div class="eyebrow">Hall of fame</div><h2>Leaderboard</h2><p class="muted">Runs played in this browser.</p>${board(10)}<div class="btnrow"><button class="btn" data-act="menu">Back</button></div></div>`;
  } else if (sc === "help") {
    h = `<div class="panel endp wide2 glide"><div class="eyebrow">How to play</div><h2>Four puzzles. One door. Beat the clock.</h2>
      <ul class="helpl"><li><b>The painting</b> Colour the regions so no two neighbours match.</li><li><b>The chess table</b> One piece in every row and column (4 × 4 up to 9 × 9), none attacking another. The piece changes every level.</li><li><b>The bookshelf</b> Swap books until every clue on the note is ticked.</li><li><b>The safe</b> Deduce the combination from the note and enter it.</li><li><b>The door</b> Each solved puzzle reveals one digit of its code.</li></ul>
      <p class="muted">Every room has a countdown. If it reaches zero the doors stay sealed. Every fifth room is a checkpoint. Each puzzle is generated fresh by a constraint solver and proven to have exactly one answer. Hints are limited.<br><br>Score per room: 250 + 25 × level + 2 × seconds left + 75 × unused hints, multiplied by the difficulty.</p>
      <div class="btnrow"><button class="btn primary" data-act="helpclose">Got it</button></div></div>`;
  }
  if (S.paused && IN_GAME.includes(sc)) h += `<div class="panel pause glide"><div class="eyebrow">Paused</div><h3>The clock is stopped</h3><p class="muted">Time left ${fmt(remaining())}</p><button class="btn primary wide" data-act="pause">Resume</button><button class="btn wide" data-act="mode">Switch to ${day() ? "night" : "day"} mode</button><button class="btn wide" data-act="menu">Quit to main menu</button></div>`;
  ui.innerHTML = h;
  renderHud();
  if (sc === "painting") drawMap();
  if (sc === "name") setTimeout(() => { const i = $("#pname"); if (i) i.focus(); }, 50);
}
function renderHud() {
  lastSec = -1;
  if (!IN_GAME.includes(S.scene)) { hud.innerHTML = ""; return; }
  hud.innerHTML = `<div class="hud-l"><div class="eyebrow">Level ${S.level + 1} of ${LEVEL_COUNT} · ${DIFF[S.cfg.diff].label}</div><div class="rname">${S.cfg.name}</div></div>
  <svg class="tring" width="40" height="40" viewBox="0 0 40 40"><circle cx="20" cy="20" r="16" class="ring-bg"/><circle id="tr" cx="20" cy="20" r="16" class="ring-fg" stroke-dasharray="100.5" transform="rotate(-90 20 20)"/></svg><div id="clock" class="clock">--:--</div>
  <div class="st" style="left:572px"><small>Hints</small><b>${S.hintsLeft}</b></div><div class="st" style="left:620px"><small>Score</small><b>${S.runScore.toLocaleString()}</b></div>
  <div class="codes"><small>Door code</small>${range(4).map(i => `<span id="slot${i}" class="${S.found[i] && S.slotShown[i] !== false ? "got" : ""}">${S.found[i] && S.slotShown[i] !== false ? S.code[i] : "•"}</span>`).join("")}</div>
  <button class="ic" style="left:860px" data-act="mode" aria-label="Day or night">${day() ? "☾" : "☀"}</button><button class="ic" style="left:894px" data-act="pause" aria-label="Pause">${S.paused ? "▶" : "❚❚"}</button><button class="ic" style="left:928px" data-act="help" aria-label="Help">?</button><button class="ic" style="left:826px" data-act="sound" aria-label="Sound on or off">${SFX.muted ? "\u{1F507}" : "\u{1F50A}"}</button>`;
}

function mapGeom() { const m = S.map, cs = Math.floor(Math.min(440 / m.cols, 330 / m.rows)); return { cs, w: cs * m.cols, h: cs * m.rows }; }
function drawMap() {
  const cv = $("#mapc"); if (!cv) return;
  const m = S.map, { cs, w, h } = mapGeom(), k = Math.min(3, R);
  cv.width = w * k; cv.height = h * k; cv.style.width = w + "px"; cv.style.height = h + "px";
  const g = cv.getContext("2d"); g.scale(k, k);
  const bad = mapConflicts(m);
  for (let i = 0; i < m.rows * m.cols; i++) { const r = Math.floor(i / m.cols), c = i % m.cols, reg = m.cell[i]; g.fillStyle = m.colors[reg] >= 0 ? PAINT[m.colors[reg]] : "#d6cdb4"; g.fillRect(c * cs, r * cs, cs + 0.5, cs + 0.5); }
  g.strokeStyle = "#2a2018"; g.lineWidth = 2; g.lineCap = "round";
  for (let r = 0; r < m.rows; r++) for (let c = 0; c < m.cols; c++) {
    const a = m.cell[r * m.cols + c];
    if (c + 1 < m.cols && m.cell[r * m.cols + c + 1] !== a) { g.beginPath(); g.moveTo((c + 1) * cs, r * cs); g.lineTo((c + 1) * cs, (r + 1) * cs); g.stroke(); }
    if (r + 1 < m.rows && m.cell[(r + 1) * m.cols + c] !== a) { g.beginPath(); g.moveTo(c * cs, (r + 1) * cs); g.lineTo((c + 1) * cs, (r + 1) * cs); g.stroke(); }
  }
  for (let reg = 0; reg < m.n; reg++) {
    const q = m.anchor[reg], x = (q % m.cols + 0.5) * cs, y = (Math.floor(q / m.cols) + 0.5) * cs;
    if (reg in m.givens) { const pg = g.createRadialGradient(x - 2, y - 2, 1, x, y, 7); pg.addColorStop(0, "#fff0b8"); pg.addColorStop(1, "#8a6420"); g.fillStyle = pg; g.beginPath(); g.arc(x, y, 6, 0, 7); g.fill(); }
    else if (bad.has(reg)) { g.fillStyle = "#fff"; g.beginPath(); g.arc(x, y, 9, 0, 7); g.fill(); g.fillStyle = "#c0301f"; g.font = "bold 13px Manrope, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("!", x, y + 1); }
  }
  g.strokeStyle = "#1a120c"; g.lineWidth = 3; g.strokeRect(0, 0, w, h);
}

stage.addEventListener("submit", e => { e.preventDefault(); const n = ($("#pname").value || "").trim().slice(0, 14); if (!n) return; SAVE.player = n; prof(); save(); go(prof().seen_help ? "menu" : "help"); });
function logical(e) { const r = stage.getBoundingClientRect(); return [(e.clientX - r.left) / scale, (e.clientY - r.top) / scale]; }
function hotspotAt(x, y) { const rx = S.mirror ? W - x : x; for (const [n, [[x0, y0, x1, y1]]] of Object.entries(HOTSPOTS)) if (rx >= x0 && rx <= x1 && y >= y0 && y <= y1) return n; return null; }
stage.addEventListener("pointermove", e => {
  if (S.scene !== "room" || S.paused || S.escape) { tip.hidden = true; S.hover = null; return; }
  const [x, y] = logical(e), hs = y > HUD_H ? hotspotAt(x, y) : null; S.hover = hs;
  stage.style.cursor = hs ? "pointer" : "";
  if (hs) { tip.hidden = false; tip.textContent = HOTSPOTS[hs][1]; tip.style.left = Math.min(x + 16, W - 190) + "px"; tip.style.top = Math.min(y + 18, H - 40) + "px"; } else tip.hidden = true;
});
stage.addEventListener("pointerdown", () => SFX.init());
window.addEventListener("keydown", () => SFX.init());
stage.addEventListener("click", e => {
  if (S.escape) return;
  const [x, y] = logical(e); S.fx.push({ k: "ripple", x, y, t0: now() });
  const b = e.target.closest("[data-act]");
  if (b) { if (!b.disabled) { if (!["cell", "book", "skey", "dkey", "hint", "mode", "sound"].includes(b.dataset.act)) SFX.click(); act(b.dataset.act, b.dataset.arg); } return; }
  if (S.scene === "room" && !S.paused && y > HUD_H) { const hs = hotspotAt(x, y); if (hs) { tip.hidden = true; SFX.open(); go(hs); } }
  if (S.scene === "painting" && e.target.id === "mapc") {
    const r = e.target.getBoundingClientRect(), { cs } = mapGeom(), m = S.map;
    const c = Math.floor((e.clientX - r.left) / scale / cs), rr = Math.floor((e.clientY - r.top) / scale / cs);
    if (c < 0 || rr < 0 || c >= m.cols || rr >= m.rows || S.found[0]) return;
    const reg = m.cell[rr * m.cols + c]; if (reg in m.givens) return toast("That region is pinned", "Brass pins mark fixed colours.");
    m.colors[reg] = m.colors[reg] >= 2 ? -1 : m.colors[reg] + 1; SFX.paint();
    if (mapSolved(m)) markFound("painting");
    render();
  }
});
function act(a, arg) {
  if (a.startsWith("run:")) return startRun(+a.slice(4));
  switch (a) {
    case "lb": return go("leaderboard");
    case "help": if (IN_GAME.includes(S.scene) && !S.paused) togglePause(); S.prevScene = S.scene; return go("help");
    case "helpclose": prof().seen_help = true; save(); return go(S.prevScene && IN_GAME.includes(S.prevScene) ? S.prevScene : "menu");
    case "mode": return toggleMode();
    case "player": SAVE.player = ""; save(); return go("name");
    case "menu": return quitToMenu();
    case "diff": return setDiff(arg);
    case "enter": return enterRoom(+arg);
    case "pause": return togglePause();
    case "back": SFX.close(); return go("room");
    case "sound": SFX.toggleMute(); return render();
    case "hint": return useHint(arg);
    case "reset": if (arg === "painting") S.map.colors = S.map.colors.map((c, i) => i in S.map.givens ? c : -1); else S.chess.board = S.chess.board.map((c, r) => r in S.chess.givens ? c : -1); return render();
    case "cell": { const q = S.chess, [r, c] = arg.split(",").map(Number); if (S.found[1] || r in q.givens) return; if (q.blocked.has(r * q.N + c)) return SFX.wrong(), toast("A cracked square", "No piece can stand there.");
      (q.board[r] === c ? SFX.lift : SFX.place)(); q.board[r] = q.board[r] === c ? -1 : c; if (chessSolved(q)) markFound("chess"); return render(); }
    case "book": { const b = S.books, p = +arg; if (S.found[2]) return; if (b.sel < 0) { b.sel = p; SFX.lift(); } else if (b.sel === p) b.sel = -1; else { SFX.swap(); [b.order[b.sel], b.order[p]] = [b.order[p], b.order[b.sel]]; b.sel = -1; if (booksSolved(b)) markFound("books"); } return render(); }
    case "skey": return safeKey(arg);
    case "dkey": return doorKey(arg);
  }
}
function safeKey(k) {
  const s = S.safe; if (s.opened) return;
  if (k !== "OK") SFX.key();
  if (k === "C") s.entry = "";
  else if (k === "OK") {
    if (s.entry.length < s.n) toast(`The safe needs ${s.n} digits`);
    else if (s.entry === s.code.join("")) { s.opened = true; s.broken = []; markFound("safe"); }
    else { const d = s.entry.split("").map(Number); s.broken = s.clues.map((c, i) => (i === 0 ? new Set(d).size === d.length : c.f(d)) ? -1 : i).filter(i => i >= 0);
      SFX.wrong(); toast("The handle will not turn", s.broken.length ? `${s.entry} breaks clue${s.broken.length > 1 ? "s" : ""} ${s.broken.map(i => i + 1).join(", ")}.` : "Wrong combination.", "bad"); s.entry = ""; }
  } else if (s.entry.length < s.n) s.entry += k;
  render();
}
function doorKey(k) {
  if (k !== "OK") SFX.key();
  if (k === "C") S.doorEntry = "";
  else if (k === "OK") { if (S.doorEntry === S.code.join("")) return roomEscaped();
    const miss = S.found.filter(f => !f).length; SFX.wrong(); toast("The lock buzzes", "Wrong code." + (miss ? ` You still have ${miss} digit${miss > 1 ? "s" : ""} to find.` : ""), "bad"); S.doorEntry = ""; }
  else if (S.doorEntry.length < 4) S.doorEntry += k;
  render();
}
window.addEventListener("keydown", e => {
  const sc = S.scene;
  if (sc === "name") return;
  if (e.key === "Escape") { if (["painting", "chess", "books", "safe", "door"].includes(sc)) go("room"); else if (sc === "help") act("helpclose"); else if (["leaderboard", "difficulty"].includes(sc)) go("menu"); return; }
  if ((e.key === "p" || e.key === "P") && IN_GAME.includes(sc)) return togglePause();
  if (S.paused) return;
  const h = sc === "safe" ? safeKey : sc === "door" ? doorKey : null; if (!h) return;
  if (/^\d$/.test(e.key)) h(e.key); else if (e.key === "Enter") h("OK");
  else if (e.key === "Backspace") { if (sc === "safe") S.safe.entry = S.safe.entry.slice(0, -1); else S.doorEntry = S.doorEntry.slice(0, -1); render(); }
});

const FLAMES = [[-30, 26, 10], [-17, 40, 13], [-3, 52, 15], [11, 46, 14], [24, 34, 12], [34, 22, 9]];
const flick = (t, s) => 0.55 + 0.25 * Math.sin(t * 7.3 + s) + 0.15 * Math.sin(t * 13.1 + s * 2) + 0.08 * Math.sin(t * 23.7 + s * 3);
const dust = range(26).map(() => [Math.random(), Math.random(), 0.3 + Math.random() * 0.7, Math.random() * 6.28]);
const rain = range(34).map(() => [Math.random(), Math.random()]);
const motes = range(30).map(() => [Math.random() * W, Math.random() * H, 0.6 + Math.random() * 1.6, 4 + Math.random() * 10, Math.random() * 6.28]);
function glowDot(g, x, y, r, rgb, a) { const gr = g.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, `rgba(${rgb},${a})`); gr.addColorStop(1, `rgba(${rgb},0)`); g.fillStyle = gr; g.fillRect(x - r, y - r, 2 * r, 2 * r); }
function drawFire(g, t) {
  const f = flick(t, 0), d = day(), fs = d ? 0.62 : 1, base = 425;
  g.globalCompositeOperation = "lighter";
  if (!d) glowDot(g, 510, 400, 320, "255,130,50", 0.05 + 0.07 * f);
  glowDot(g, 510, 410, 90, "255,120,40", 0.25 + 0.15 * f);
  for (const [layer, sc] of [[0, 1], [1, 0.55]]) FLAMES.forEach(([dx, hm, w], i) => {
    const n = flick(t * 1.3, i * 1.9), hh = hm * (0.7 + 0.45 * n) * fs * sc, ww = w * (layer ? 0.55 : 1) * (0.8 + 0.2 * fs);
    const sw = (3.5 * Math.sin(t * 4.1 + i * 1.7) + 2 * Math.sin(t * 9.3 + i)) * (layer ? 0.6 : 1), x = 510 + dx;
    const gr = g.createLinearGradient(0, base, 0, base - hh);
    if (layer) { gr.addColorStop(0, "rgba(255,250,225,0.95)"); gr.addColorStop(0.6, "rgba(255,210,110,0.6)"); gr.addColorStop(1, "rgba(255,160,60,0)"); }
    else { gr.addColorStop(0, "rgba(255,190,80,0.85)"); gr.addColorStop(0.45, "rgba(250,100,20,0.6)"); gr.addColorStop(1, "rgba(150,30,5,0)"); }
    g.fillStyle = gr; g.beginPath(); g.moveTo(x - ww, base);
    g.bezierCurveTo(x - ww, base - hh * 0.5, x + sw - ww * 0.2, base - hh * 0.8, x + sw * 1.3, base - hh);
    g.bezierCurveTo(x + sw + ww * 0.3, base - hh * 0.75, x + ww, base - hh * 0.45, x + ww, base); g.fill();
  });
  glowDot(g, 510, 424, 40, "255,150,60", 0.5);
  for (let i = 0; i < 9; i++) {
    const ph = (t * (0.42 + 0.05 * (i % 3)) + i * 0.29) % 1, sx = 510 + ((i * 11) % 60 - 30) * (0.5 + 0.5 * ph) + 7 * Math.sin(t * 1.7 + i * 2.1) * ph, sy = 418 - ph * 88;
    if (sy > 346) glowDot(g, sx, sy, 3.5, "255,160,60", 0.9 * (1 - ph));
  }
  if (!d) G.SCONCES.forEach(([sx, sy], i) => {
    const n = flick(t * 1.7, 5 + i * 3), fh = 8 + 3 * n, s2 = 1.2 * Math.sin(t * 5 + i);
    glowDot(g, sx, sy - 44, 26, "255,200,120", 0.35 + 0.1 * n);
    const gr = g.createLinearGradient(0, sy - 38, 0, sy - 38 - fh); gr.addColorStop(0, "rgba(255,240,190,1)"); gr.addColorStop(1, "rgba(255,140,40,0)");
    g.fillStyle = gr; g.beginPath(); g.moveTo(sx - 3, sy - 38); g.quadraticCurveTo(sx - 3, sy - 38 - fh * 0.6, sx + s2, sy - 38 - fh); g.quadraticCurveTo(sx + 3, sy - 38 - fh * 0.6, sx + 3, sy - 38); g.fill();
  });
  g.globalCompositeOperation = "source-over";
}
function drawAmbience(g, t, dt) {
  const [px0, py0, px1] = G.PENDULUM_WIN, pv = (px0 + px1) / 2, a = 0.2 * Math.sin(t * Math.PI), bx = pv + 112 * Math.sin(a), by = py0 + 4 + 112 * Math.cos(a);
  g.strokeStyle = "#6a4c1c"; g.lineWidth = 1.6; g.beginPath(); g.moveTo(pv, py0 + 4); g.lineTo(bx, by); g.stroke();
  const pg = g.createRadialGradient(bx - 3, by - 3, 1, bx, by, 9); pg.addColorStop(0, "#fff0c0"); pg.addColorStop(0.5, "#c49a4a"); pg.addColorStop(1, "#5a3c14"); g.fillStyle = pg; g.beginPath(); g.arc(bx, by, 9, 0, 7); g.fill();
  const sk = S.sky, L = SKY[sk].light.join(",");
  g.globalCompositeOperation = "lighter";
  for (const d of dust) {
    d[1] += dt * 0.012 * d[2]; d[0] += dt * 0.01 * Math.sin(t * 0.4 + d[3]); if (d[1] > 1) d[1] -= 1;
    const y = 300 + d[1] * 320, xl = 100 + (y - 292) * 0.35, xr = 196 + (440 - 196) * (y - 292) / 348, x = xl + (d[0] % 1) * (xr - xl);
    glowDot(g, x, y, 3.5, L, (0.25 + 0.3 * Math.sin(t * 1.3 + d[3] * 3) + 0.3) * d[2]);
  }
  g.globalCompositeOperation = "source-over";
  const [x0, y0, x1, y1] = G.WINDOW;
  if (sk === "rain" || sk === "overcast") {
    g.save(); g.beginPath(); g.rect(x0, y0 + 60, x1 - x0, y1 - y0 - 60); g.clip(); g.strokeStyle = "rgba(150,165,190,0.55)"; g.lineWidth = 1;
    for (const d of rain) { d[1] += dt * 1.8; if (d[1] > 1) { d[1] -= 1; d[0] = Math.random(); } const x = x0 + 10 + d[0] * (x1 - x0 - 20), y = y0 + 70 + d[1] * (y1 - y0 - 80); g.beginPath(); g.moveTo(x, y); g.lineTo(x - 2, y + 9); g.stroke(); }
    g.restore();
    if (!day() && t > S.nextLightning) { S.nextLightning = t + 9 + Math.random() * 13; S.lightning = t; if (S.scene === "room") setTimeout(() => SFX.thunder(), 700); }
    if (t - S.lightning < 0.12 || (t - S.lightning > 0.22 && t - S.lightning < 0.3)) { g.globalCompositeOperation = "lighter"; glowDot(g, 140, 190, 260, "200,215,255", 0.45); g.globalCompositeOperation = "source-over"; }
  }
  const [kx0, ky0, kx1] = G.KEYPAD, all = S.found.every(Boolean);
  g.globalCompositeOperation = "lighter"; glowDot(g, (kx0 + kx1) / 2, ky0 + 9, 10, all ? "80,255,120" : "255,60,40", 0.8); g.globalCompositeOperation = "source-over";
}
function drawEscape(g, t) {
  const e = S.escape, et = Math.max(0, t - e.t0), [x0, y0, x1, y1] = G.DOOR;
  const p = ease((et - 0.15) / 1.3), th = p * 1.3, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  poly(g, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], mix("#120c08", "#ffe2b4", Math.min(1, p * 1.7)));
  poly(g, [[x0 + 14, y0 + 12], [x1 - 14, y0 + 12], [x1 - 8, y1], [x0 + 8, y1]], mix("#120c08", "#fff8ec", Math.min(1, p * 2)));
  if (p > 0.04) { g.globalCompositeOperation = "lighter"; glowDot(g, cx, cy, 170, "255,236,196", 0.5 * p); g.save(); g.translate(cx, y1 + 40); g.scale(1, 0.32); glowDot(g, 0, 0, 200, "255,226,170", 0.55 * p); g.restore(); g.globalCompositeOperation = "source-over"; }
  const xe = x0 + (x1 - x0) * Math.cos(th), dy = 24 * Math.sin(th), Q = [[x0, y0], [xe, y0 - dy * 0.45], [xe, y1 + dy * 0.55], [x0, y1]];
  const at = (u, v) => { const tp = [Q[0][0] + (Q[1][0] - Q[0][0]) * u, Q[0][1] + (Q[1][1] - Q[0][1]) * u], bt = [Q[3][0] + (Q[2][0] - Q[3][0]) * u, Q[3][1] + (Q[2][1] - Q[3][1]) * u]; return [tp[0] + (bt[0] - tp[0]) * v, tp[1] + (bt[1] - tp[1]) * v]; };
  const face = shade(THEMES[S.cfg.theme].wood, 0.9 * (1 - 0.5 * Math.sin(th)));
  poly(g, Q, face); g.strokeStyle = "rgba(0,0,0,0.5)"; g.stroke();
  for (const [u0, u1] of [[0.09, 0.47], [0.53, 0.91]]) for (const [v0, v1] of [[0.052, 0.32], [0.37, 0.64], [0.69, 0.95]]) { poly(g, [at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)], "rgba(0,0,0,0.28)"); }
  const [kx, ky] = at(0.894, 0.536); g.fillStyle = "#c49a4a"; g.beginPath(); g.arc(kx, ky, 2 + 5 * Math.cos(th), 0, 7); g.fill();
  if (et > 1.45) { fade.style.background = "#fff2d6"; fade.style.transition = "none"; fade.style.opacity = Math.min(1, (et - 1.45) / 0.75); }
  if (et > 2.25 && !e.done) { e.done = true; const nx = e.next; S.escape = null; if (nx === "victory") { SFX.victory(); S.rain = { t0: now(), kind: "victory" }; } S.scene = nx; render(); fade.style.transition = "opacity .8s"; requestAnimationFrame(() => { fade.style.opacity = 0; setTimeout(() => fade.style.transition = "", 850); }); }
}
function mbox([x0, y0, x1, y1]) { return S.mirror ? [W - x1, y0, W - x0, y1] : [x0, y0, x1, y1]; }
function drawLive(g, t) {
  const dim = day() ? "rgba(40,30,20,0.12)" : "rgba(10,8,20,0.38)";
  if (S.map) {
    const m = S.map, [x0, y0, x1, y1] = mbox(G.PAINT_CANVAS), cw = (x1 - x0) / m.cols, ch = (y1 - y0) / m.rows;
    for (let i = 0; i < m.rows * m.cols; i++) { const reg = m.cell[i]; g.fillStyle = m.colors[reg] >= 0 ? PAINT[m.colors[reg]] : "#d6cdb4"; g.fillRect(x0 + (i % m.cols) * cw, y0 + Math.floor(i / m.cols) * ch, cw + 0.4, ch + 0.4); }
    g.strokeStyle = "#2a2018"; g.lineWidth = 1;
    for (let r = 0; r < m.rows; r++) for (let c = 0; c < m.cols; c++) { const a = m.cell[r * m.cols + c];
      if (c + 1 < m.cols && m.cell[r * m.cols + c + 1] !== a) { g.beginPath(); g.moveTo(x0 + (c + 1) * cw, y0 + r * ch); g.lineTo(x0 + (c + 1) * cw, y0 + (r + 1) * ch); g.stroke(); }
      if (r + 1 < m.rows && m.cell[(r + 1) * m.cols + c] !== a) { g.beginPath(); g.moveTo(x0 + c * cw, y0 + (r + 1) * ch); g.lineTo(x0 + (c + 1) * cw, y0 + (r + 1) * ch); g.stroke(); } }
    g.fillStyle = dim; g.fillRect(x0, y0, x1 - x0, y1 - y0);
  }
  if (S.books) {
    const b = S.books, [sx0, , sx1, sy1] = mbox(G.PUZZLE_SHELF), bw = Math.min(15, (sx1 - sx0 - 8 - (b.n - 1) * 2) / b.n); let x = sx0 + 6;
    for (const bk of b.order) { const bh = BOOKS[bk].h * 0.21; g.fillStyle = hgrad(g, x, x + bw, [[0, shade(BOOKS[bk].col, 0.55)], [0.45, BOOKS[bk].col], [1, shade(BOOKS[bk].col, 0.7)]]); g.fillRect(x, sy1 - bh, bw, bh); g.fillStyle = "rgba(196,154,74,0.8)"; g.fillRect(x + 1, sy1 - bh + 5, bw - 2, 1.4); g.fillRect(x + 1, sy1 - 7, bw - 2, 1.4); x += bw + 2; }
    g.fillStyle = dim; g.fillRect(sx0, sy1 - 70, sx1 - sx0, 70);
  }
  if (S.chess) {
    const q = S.chess, N = q.N; let [a, b, c, d] = G.BOARD;
    if (S.mirror) [a, b, c, d] = [[W - b[0], b[1]], [W - a[0], a[1]], [W - d[0], d[1]], [W - c[0], c[1]]];
    const pt = (u, v) => { const tp = [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u], bt = [d[0] + (c[0] - d[0]) * u, d[1] + (c[1] - d[1]) * u]; return [tp[0] + (bt[0] - tp[0]) * v, tp[1] + (bt[1] - tp[1]) * v]; };
    g.textAlign = "center"; g.textBaseline = "alphabetic";
    q.blocked.forEach(i => { const r = Math.floor(i / N), k = i % N; poly(g, [pt(k / N, r / N), pt((k + 1) / N, r / N), pt((k + 1) / N, (r + 1) / N), pt(k / N, (r + 1) / N)], "rgba(30,24,20,0.85)"); });
    q.board.forEach((k, r) => { if (k < 0) return; const [x, y] = pt((k + 0.5) / N, (r + 0.5) / N), size = (11 + 3 * r / Math.max(1, N - 1)) * 4 / N + 4;
      g.font = `${size}px serif`; g.fillStyle = "rgba(0,0,0,0.6)"; g.fillText(PIECES[q.piece].sym, x + 1, y + 1); g.fillStyle = r in q.givens ? "#e0b860" : "#f2eadb"; g.fillText(PIECES[q.piece].sym, x, y); });
  }
  if (S.safe && S.safe.opened) {
    const [x0, y0, x1, y1] = G.SAFE_FRONT, [ix0, iy0, ix1, iy1] = mbox([x0 + 10, y0 + 10, x1 - 10, y1 - 10]);
    g.fillStyle = "#0a0a0a"; g.fillRect(ix0, iy0, ix1 - ix0, iy1 - iy0); g.fillStyle = "#c8b894"; g.fillRect(ix0 + 26, iy1 - 40, ix1 - ix0 - 52, 32);
    const door = [[x0 + 10, y0 + 8], [x0 - 44, y0 - 6], [x0 - 44, y1 + 14], [x0 + 10, y1 - 6]].map(([px, py]) => [S.mirror ? W - px : px, py]); poly(g, door, "#4a5452");
  }
  const [cx, cy, cr] = G.CLOCK_FACE, X = S.mirror ? W - cx : cx, rem = remaining();
  g.strokeStyle = "#1a120c"; g.lineCap = "round";
  for (const [len, fr, w] of [[10, (rem / 3600) % 1, 2.4], [15, (rem / 60) % 1, 1.4]]) { const an = 2 * Math.PI * fr; g.lineWidth = w; g.beginPath(); g.moveTo(X, cy); g.lineTo(X + len * Math.sin(an), cy - len * Math.cos(an)); g.stroke(); }
  for (const [n, slot] of Object.entries(SLOT)) if (S.found[slot]) { const [, y0, x1] = mbox(HOTSPOTS[n][0]); g.fillStyle = "#16301f"; g.strokeStyle = "#79c487"; g.lineWidth = 1.5; g.beginPath(); g.arc(x1 - 6, y0 + 8, 11, 0, 7); g.fill(); g.stroke(); g.lineWidth = 2.2; g.beginPath(); g.moveTo(x1 - 11, y0 + 8); g.lineTo(x1 - 7.5, y0 + 12); g.lineTo(x1 - 0.5, y0 + 3.5); g.stroke(); }
  const pulse = t < S.pulseUntil && !S.cardT0 ? 0.5 + 0.5 * Math.sin(t * 4) : 0;
  for (const [n, [box]] of Object.entries(HOTSPOTS)) {
    const on = S.hover === n; if (!on && !(pulse && !(n in SLOT && S.found[SLOT[n]]))) continue;
    const [x0, y0, x1, y1] = mbox(box), L = on ? 16 : 10; g.strokeStyle = on ? "#f1d58c" : `rgba(216,178,94,${0.3 + 0.6 * pulse})`; g.lineWidth = 2;
    for (const [x, y, dx, dy] of [[x0, y0, 1, 1], [x1, y0, -1, 1], [x0, y1, 1, -1], [x1, y1, -1, -1]]) { g.beginPath(); g.moveTo(x + dx * L, y); g.lineTo(x, y); g.lineTo(x, y + dy * L); g.stroke(); }
  }
}
function drawFx(t) {
  const g = fctx; g.setTransform(R, 0, 0, R, 0, 0); g.clearRect(0, 0, W, H);
  const keep = [];
  for (const e of S.fx) {
    const et = t - e.t0; if (et < 0) { keep.push(e); continue; }
    if (e.k === "ripple") { if (et > 0.55) continue; for (const [lag, grow] of [[0, 30], [0.12, 18]]) { const v = (et - lag) / 0.55; if (v > 0 && v < 1) { g.strokeStyle = `rgba(241,213,140,${1 - v})`; g.lineWidth = 2.2 * (1 - v) + 0.4; g.beginPath(); g.arc(e.x, e.y, 5 + grow * ease(v), 0, 7); g.stroke(); } } keep.push(e); }
    else if (e.k === "fly") {
      if (!IN_GAME.includes(S.scene)) { S.slotShown[e.slot] = true; continue; }
      const u = Math.min(1, et / 0.95), k = ease(u), tx = 684 + e.slot * 32 + 13.5, ty = 37, cx = (e.x + tx) / 2 + 70, cy = (e.y + ty) / 2 + 50;
      const at = q => [(1 - q) ** 2 * e.x + 2 * q * (1 - q) * cx + q * q * tx, (1 - q) ** 2 * e.y + 2 * q * (1 - q) * cy + q * q * ty];
      g.globalCompositeOperation = "lighter";
      for (let j = 1; j < 7; j++) { const [px, py] = at(Math.max(0, k - j * 0.04)); glowDot(g, px, py, 7 - j * 0.7, "255,170,70", 0.8 - j * 0.1); }
      const [px, py] = at(k); glowDot(g, px, py, 26, "255,222,150", 0.8); g.globalCompositeOperation = "source-over";
      g.font = `600 ${Math.round(34 - 16 * k)}px "EB Garamond", serif`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = "#3a2408"; g.fillText(S.code[e.slot], px + 1, py + 2); g.fillStyle = "#fff6dc"; g.fillText(S.code[e.slot], px, py);
      if (u >= 1) { S.slotShown[e.slot] = true; renderHud(); const el = $("#slot" + e.slot); if (el) { el.classList.add("pop"); } keep.push({ k: "ripple", x: tx, y: ty, t0: t }); } else keep.push(e);
    }
  }
  S.fx = keep;
  if (S.rain && (S.scene === "gameover" || S.scene === "victory")) {
    const rt = t - S.rain.t0, set = S.rain.kind === "gameover" ? ["\u{1F635}", "\u231B", "\u{1F480}", "\u{1F62D}", "\u{1F512}"] : ["\u{1F389}", "\u{1F3C6}", "\u2728", "\u{1F511}", "\u{1F38A}"];
    if (rt < 4.5) { g.textAlign = "center"; g.textBaseline = "middle";
      for (let i = 0; i < 26; i++) { const st = (i * 0.137) % 1.6, y = -30 + (rt - st) * (260 + (i * 37) % 140); if (rt < st || y > H + 40) continue;
        g.globalAlpha = Math.max(0, Math.min(1, (4.5 - rt) / 0.8)); g.font = `${22 + (i * 7) % 20}px serif`;
        g.save(); g.translate((i * 97 + 40) % W + 14 * Math.sin(rt * 2 + i), y); g.rotate(0.3 * Math.sin(rt * 3 + i)); g.fillText(set[i % set.length], 0, 0); g.restore(); }
      g.globalAlpha = 1; } else S.rain = null;
  }
  if (IN_GAME.includes(S.scene) && !S.paused && !S.escape && remaining() < 30) {
    const beat = Math.max(0, Math.sin(t * 6.6)) ** 6 + 0.6 * Math.max(0, Math.sin(t * 6.6 - 0.9)) ** 8;
    const vg = g.createRadialGradient(W / 2, H / 2, 260, W / 2, H / 2, 620); vg.addColorStop(0, "rgba(150,12,0,0)"); vg.addColorStop(1, `rgba(150,12,0,${0.45 * Math.min(1, beat)})`); g.fillStyle = vg; g.fillRect(0, 0, W, H);
  }
}
let last = now();
function frame() {
  const t = now(), dt = Math.min(0.1, t - last); last = t;
  ensureRoom();
  const g = rctx; g.setTransform(R, 0, 0, R, 0, 0);
  if (roomImg) g.drawImage(roomImg, 0, 0, W, H);
  g.save(); if (S.mirror) { g.translate(W, 0); g.scale(-1, 1); }
  drawFire(g, t); drawAmbience(g, t, dt);
  if (S.escape) drawEscape(g, t);
  g.restore();
  if (IN_GAME.includes(S.scene) || S.scene === "cleared" || S.scene === "gameover" || S.scene === "victory") drawLive(g, t);
  else { g.globalCompositeOperation = "lighter"; for (const m of motes) { m[1] -= dt * m[3]; m[0] += dt * 3 * Math.sin(t * 0.3 + m[4]); if (m[1] < -10) { m[1] = H + 10; m[0] = Math.random() * W; } glowDot(g, m[0], m[1], 5 * m[2], "255,214,160", 0.2 + 0.25 * Math.sin(t * 0.8 + m[4] * 2) + 0.25); } g.globalCompositeOperation = "source-over"; }
  if (S.cardT0 && S.scene === "room" && t - S.cardT0 > 3.4) { S.cardT0 = null; render(); }
  if (IN_GAME.includes(S.scene) && !S.paused && !S.escape && S.scene !== "loading") {
    const rem = remaining();
    if (rem <= 0) timeUp();
    else {
      for (const [lim, txt] of [[60, "One minute left"], [30, "Thirty seconds!"]]) if (rem < lim && !S.warned[lim]) { S.warned[lim] = 1; toast(txt, "The doors seal when the clock runs out.", "bad"); }
      const sec = Math.ceil(rem), ck = $("#clock"), tr = $("#tr");
      if (ck && sec !== lastSec) { if (lastSec > 0 && rem < 30) { SFX.tick(rem < 10); if (sec % 2 === 0) SFX.heartbeat(); } lastSec = sec; ck.textContent = fmt(rem); ck.classList.toggle("urgent", rem < 60); }
      if (tr) { tr.style.strokeDashoffset = 100.5 * (1 - Math.max(0, rem / S.cfg.time)); tr.classList.toggle("warn", rem < 120); tr.classList.toggle("urgent", rem < 60); }
    }
  }
  SFX.fire(S.scene === "room" && !S.paused);
  drawFx(t);
  requestAnimationFrame(frame);
}
fit(); render(); requestAnimationFrame(frame);
requestAnimationFrame(() => { fade.style.opacity = 0; });
