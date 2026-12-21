import base64
import datetime
import json
import math
import multiprocessing
import os
import random
import struct
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import zlib

W, H = 960, 640
HUD_H = 60

SANS, SERIF, MONO = "Helvetica", "Georgia", "Courier"

UI_BG = "#07080b"
GOLD, GOLD_HI, GOLD_DIM = "#d8b25e", "#f3d690", "#6f5a30"
IVORY, MUTED, FAINT = "#ece4d2", "#a39d90", "#5c5850"
GOOD, BAD, WARN = "#79c487", "#e5624c", "#e8b04a"
INK = "#1c1510"

ORDINAL = ["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th"]

MANORS = ["Ravenscroft Manor", "Blackwood Hall", "Thornfield House", "Ashcombe Abbey",
          "Wyvern Castle", "The Logician's Keep"]
ROOM_NAMES = ["The Study", "The Library", "The Parlour", "The Music Room", "The Grand Hall",
              "The Conservatory", "The Wine Cellar", "The Gallery", "The Billiard Room",
              "The Observatory", "The Chapel", "The Nursery", "The Map Room", "The Armoury",
              "The Clock Tower", "The Greenhouse", "The Laboratory", "The Ballroom",
              "The Kitchens", "The Scriptorium", "The Crypt", "The Treasury", "The Solar",
              "The Belfry", "The Throne Room", "The Alchemist's Den", "The Chart Room",
              "The Vault", "The Inner Sanctum", "The Logician's Chamber"]
LEVEL_COUNT = len(ROOM_NAMES)


DIFFICULTIES = ("easy", "normal", "hard")
DIFF_INFO = {
    "easy":   {"label": "Easy", "mult": 0.7, "colour": "#79c487",
               "blurb": "More time and hints, smaller puzzles, extra pieces given."},
    "normal": {"label": "Normal", "mult": 1.0, "colour": "#d8b25e",
               "blurb": "The manor as its builder intended."},
    "hard":   {"label": "Hard", "mult": 1.5, "colour": "#e5624c",
               "blurb": "Less time, fewer hints, bigger boards, subtler clues."},
}


def level_config(k, diff="normal"):
    t = k / (LEVEL_COUNT - 1)
    rows, cols, regions = 5 + round(2 * t), 8 + round(3 * t), 10 + round(10 * t)
    cfg = {
        "level": k,
        "name": ROOM_NAMES[k],
        "manor": MANORS[k // 5],
        "map": (rows, cols, regions),
        "pieces": min(8, 4 + k // 6),
        "books": 4 + round(4 * t),
        "safe": 3 + round(2 * t),
        "hard_notes": 0 if k < 5 else (1 if k < 15 else 2),
        "hints": max(1, 5 - k // 6),
        "time": 360 + 8 * k,
        "theme": k % 10,
        "diff": diff,
        "extra_pins": 0,
    }
    if diff == "easy":
        cfg["map"] = (rows, cols, max(8, regions - 3))
        cfg["pieces"] = max(4, cfg["pieces"] - 1)
        cfg["books"] = max(4, cfg["books"] - 1)
        cfg["safe"] = max(3, cfg["safe"] - 1)
        cfg["hard_notes"] = 0
        cfg["hints"] += 2
        cfg["time"] = int(cfg["time"] * 1.35)
        cfg["extra_pins"] = 2
    elif diff == "hard":
        cfg["map"] = (rows, cols, min(rows * cols // 3, regions + 3))
        cfg["pieces"] = min(9, cfg["pieces"] + 1)
        cfg["books"] = min(8, cfg["books"] + 1)
        cfg["safe"] = min(6, cfg["safe"] + 1)
        cfg["hard_notes"] = 2
        cfg["hints"] = max(1, cfg["hints"] - 1)
        cfg["time"] = int(cfg["time"] * 0.82)
    return cfg


def blend(c1, c2, t):
    t = max(0.0, min(1.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def fmt_time(s):
    s = max(0, int(s))
    return "%02d:%02d" % (s // 60, s % 60)


def spaced(text):
    return " ".join(text.upper())


def pick_fonts(root):
    global SANS, SERIF, MONO
    fams = set(tkfont.families(root))

    def first(options, fallback):
        for f in options:
            if f in fams:
                return f
        return fallback
    SANS = first(["Segoe UI", "Avenir Next", "Helvetica Neue", "SF Pro Text", "Helvetica", "Arial",
                  "DejaVu Sans", "Liberation Sans"], "Helvetica")
    SERIF = first(["Palatino Linotype", "Book Antiqua", "Palatino", "Baskerville", "Constantia",
                   "Georgia", "DejaVu Serif", "Liberation Serif"], "Times")
    MONO = first(["Consolas", "Menlo", "SF Mono", "DejaVu Sans Mono", "Liberation Mono",
                  "Courier New"], "Courier")


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


class ScaledCanvas(tk.Canvas):
    def __init__(self, master, logical_w, logical_h, **kw):
        super().__init__(master, **kw)
        self.lw, self.lh = logical_w, logical_h
        self.s, self.ox, self.oy = 1.0, 0.0, 0.0
        self.mirror = False
        self.default_tag = None

    def fit(self, w, h):
        self.s = max(0.2, min(w / self.lw, h / self.lh))
        self.ox = (w - self.lw * self.s) / 2
        self.oy = (h - self.lh * self.s) / 2

    def to_logical(self, x, y):
        return (x - self.ox) / self.s, (y - self.oy) / self.s

    @staticmethod
    def _flat(args):
        out = []
        for a in args:
            if isinstance(a, (list, tuple)):
                out.extend(ScaledCanvas._flat(a))
            else:
                out.append(a)
        return out

    def _pts(self, args):
        s, ox, oy, lw, m = self.s, self.ox, self.oy, self.lw, self.mirror
        out = []
        for i, p in enumerate(self._flat(args)):
            if i % 2 == 0:
                out.append((lw - p if m else p) * s + ox)
            else:
                out.append(p * s + oy)
        return out

    def _opts(self, kw):
        s = self.s
        if self.default_tag and "tags" not in kw:
            kw["tags"] = self.default_tag
        for key in ("width", "activewidth"):
            if isinstance(kw.get(key), (int, float)):
                kw[key] = max(1.0, kw[key] * s)
        if isinstance(kw.get("dash"), tuple):
            kw["dash"] = tuple(max(1, int(round(d * s))) for d in kw["dash"])
        font = kw.get("font")
        if isinstance(font, tuple):
            px = abs(font[1]) * (4 / 3 if font[1] > 0 else 1) * s
            kw["font"] = (font[0], -max(6, int(round(px)))) + tuple(font[2:])
        return kw

    def create_line(self, *a, **kw):
        return super().create_line(*self._pts(a), **self._opts(kw))

    def create_rectangle(self, *a, **kw):
        return super().create_rectangle(*self._pts(a), **self._opts(kw))

    def create_oval(self, *a, **kw):
        return super().create_oval(*self._pts(a), **self._opts(kw))

    def create_polygon(self, *a, **kw):
        return super().create_polygon(*self._pts(a), **self._opts(kw))

    def create_arc(self, *a, **kw):
        return super().create_arc(*self._pts(a), **self._opts(kw))

    def create_text(self, *a, **kw):
        return super().create_text(*self._pts(a), **self._opts(kw))

    def create_image(self, x, y, **kw):
        px, py = self._pts((x, y))
        if self.default_tag and "tags" not in kw:
            kw["tags"] = self.default_tag
        return super().create_image(px, py, **kw)

    def move(self, tag, dx, dy):
        return super().move(tag, (-dx if self.mirror else dx) * self.s, dy * self.s)

    def coords(self, item, *a):
        if a:
            return super().coords(item, *self._pts(a))
        raw = super().coords(item)
        return [(v - (self.ox if i % 2 == 0 else self.oy)) / self.s for i, v in enumerate(raw)]

    def bbox(self, *items):
        b = super().bbox(*items)
        if not b:
            return b
        x0, y0 = self.to_logical(b[0], b[1])
        x1, y1 = self.to_logical(b[2], b[3])
        return (x0, y0, x1, y1)

    def round_rect(self, x0, y0, x1, y1, r=10, **kw):
        r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
               x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.create_polygon(pts, smooth=True, **kw)


def maximize(root):
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry("%dx%d+0+0" % (sw, sh))
    for attempt in (lambda: root.state("zoomed"),
                    lambda: root.attributes("-zoomed", True)):
        try:
            attempt()
            return
        except tk.TclError:
            pass


def enable_fullscreen_toggle(root):
    state = {"full": False}

    def toggle(_e=None):
        state["full"] = not state["full"]
        root.attributes("-fullscreen", state["full"])
    root.bind("<F11>", toggle)


class SaveFile:

    def __init__(self, filename, default):
        self.path = os.path.join(os.path.expanduser("~"), filename)
        self.data = default
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.data.update(loaded)
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass


class TextEntry:
    ALLOWED = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-.")

    def __init__(self, text="", limit=14):
        self.text, self.limit = text, limit

    def key(self, e):
        if e.keysym in ("Return", "KP_Enter"):
            return "done" if self.text.strip() else False
        if e.keysym == "BackSpace":
            self.text = self.text[:-1]
            return True
        if e.char and e.char in self.ALLOWED and len(self.text) < self.limit:
            self.text += e.char
            return True
        return False


class CSP:

    def __init__(self, variables, domains, constraints):
        self.variables = list(variables)
        self.domains = {v: list(domains[v]) for v in self.variables}
        self.cons_of = {v: [] for v in self.variables}
        self.neighbors = {v: set() for v in self.variables}
        for scope, predicate in constraints:
            for v in scope:
                self.cons_of[v].append(predicate)
                self.neighbors[v].update(w for w in scope if w != v)
        self.nodes = 0
        self.backtracks = 0

    def consistent(self, var, val, assignment):
        assignment[var] = val
        ok = all(pred(assignment) for pred in self.cons_of[var])
        del assignment[var]
        return ok

    def legal_values(self, var, assignment):
        return [x for x in self.domains[var] if self.consistent(var, x, assignment)]

    def solve(self, givens=None, limit=1, randomize=False):
        self.nodes = self.backtracks = 0
        assignment = {}
        domains = {v: list(d) for v, d in self.domains.items()}
        for var, val in (givens or {}).items():
            if val not in domains[var] or not self.consistent(var, val, assignment):
                return []
            assignment[var] = val
            domains[var] = [val]
        for var in self.variables:
            if var not in assignment:
                domains[var] = [x for x in domains[var] if self.consistent(var, x, assignment)]
                if not domains[var]:
                    return []
        solutions = []
        self._backtrack(assignment, domains, solutions, limit, randomize)
        return solutions

    def count(self, givens=None, limit=2):
        return len(self.solve(givens, limit=limit))

    def _select_variable(self, assignment, domains):
        best, best_key = None, None
        for v in self.variables:
            if v in assignment:
                continue
            degree = sum(1 for n in self.neighbors[v] if n not in assignment)
            key = (len(domains[v]), -degree)
            if best is None or key < best_key:
                best, best_key = v, key
        return best

    def _order_values(self, var, assignment, domains, randomize):
        values = list(domains[var])
        if randomize:
            random.shuffle(values)
            return values

        def ruled_out(val):
            assignment[var] = val
            n = sum(1 for nb in self.neighbors[var] if nb not in assignment
                    for w in domains[nb] if not self.consistent(nb, w, assignment))
            del assignment[var]
            return n
        return sorted(values, key=ruled_out)

    def _forward_check(self, var, assignment, domains):
        new_domains = dict(domains)
        new_domains[var] = [assignment[var]]
        for nb in self.neighbors[var]:
            if nb in assignment:
                continue
            remaining = [w for w in domains[nb] if self.consistent(nb, w, assignment)]
            if not remaining:
                return None
            new_domains[nb] = remaining
        return new_domains

    def _backtrack(self, assignment, domains, solutions, limit, randomize):
        if len(assignment) == len(self.variables):
            solutions.append(dict(assignment))
            return len(solutions) >= limit
        var = self._select_variable(assignment, domains)
        for val in self._order_values(var, assignment, domains, randomize):
            self.nodes += 1
            if not self.consistent(var, val, assignment):
                continue
            assignment[var] = val
            pruned = self._forward_check(var, assignment, domains)
            if pruned is not None and self._backtrack(assignment, pruned, solutions,
                                                      limit, randomize):
                del assignment[var]
                return True
            del assignment[var]
            self.backtracks += 1
        return False


def stats(csp):
    return "%d nodes, %d backtracks" % (csp.nodes, csp.backtracks)


class MapPuzzle:
    COLORS = ["red", "green", "blue"]
    HEX = {"red": "#b8432f", "green": "#4a8f55", "blue": "#3a6ea5"}

    def __init__(self, rows, cols, n_regions):
        self.rows, self.cols = rows, cols
        tries = 0
        while True:
            tries += 1
            if tries % 1500 == 0 and n_regions > 8:
                n_regions -= 1
            if self.grow(n_regions) and self.make_givens():
                break
        self.reset()

    def grow(self, k):
        rows, cols = self.rows, self.cols
        cells = {}
        for i, s in enumerate(random.sample([(r, c) for r in range(rows) for c in range(cols)], k)):
            cells[s] = chr(65 + i)
        frontier = list(cells)
        while len(cells) < rows * cols:
            r, c = random.choice(frontier)
            dr, dc = random.choice(((1, 0), (-1, 0), (0, 1), (0, -1)))
            n = (r + dr, c + dc)
            if 0 <= n[0] < rows and 0 <= n[1] < cols and n not in cells:
                cells[n] = cells[(r, c)]
                frontier.append(n)
        sizes = {}
        for g in cells.values():
            sizes[g] = sizes.get(g, 0) + 1
        if min(sizes.values()) < 2:
            return False
        self.cells = cells
        self.regions = sorted(sizes)
        self.adj = {g: set() for g in self.regions}
        for (r, c), g in cells.items():
            for dr, dc in ((1, 0), (0, 1)):
                h = cells.get((r + dr, c + dc))
                if h and h != g:
                    self.adj[g].add(h)
                    self.adj[h].add(g)
        self.label_cell = {}
        for g in self.regions:
            mine = [rc for rc, h in cells.items() if h == g]
            cr = sum(r for r, _ in mine) / len(mine)
            cc = sum(c for _, c in mine) / len(mine)
            self.label_cell[g] = min(mine, key=lambda rc: (rc[0] - cr) ** 2 + (rc[1] - cc) ** 2)
        return True

    def make_givens(self):
        sols = self.build_csp().solve(randomize=True)
        if not sols:
            return False
        self.solution = sols[0]
        self.givens = {}
        order = self.regions[:]
        random.shuffle(order)
        for g in order:
            if self.build_csp().count(self.givens) == 1:
                break
            self.givens[g] = self.solution[g]
            if len(self.givens) > 3:
                return False
        for g in random.sample(list(self.givens), len(self.givens)):
            trial = {k: v for k, v in self.givens.items() if k != g}
            if self.build_csp().count(trial) == 1:
                self.givens = trial
        return True

    def build_csp(self):
        cons = [((a, b), lambda s, a=a, b=b: a not in s or b not in s or s[a] != s[b])
                for a in self.regions for b in self.adj[a] if a < b]
        return CSP(self.regions, {g: list(self.COLORS) for g in self.regions}, cons)

    def reset(self):
        self.colors = dict(self.givens)

    def conflicts(self):
        return {(a, b) for a in self.regions for b in self.adj[a]
                if a < b and a in self.colors and b in self.colors
                and self.colors[a] == self.colors[b]}

    def solved(self):
        return len(self.colors) == len(self.regions) and not self.conflicts()

    def cycle(self, region):
        if region in self.givens:
            return
        order = self.COLORS + [None]
        nxt = order[(order.index(self.colors.get(region)) + 1) % len(order)]
        if nxt is None:
            self.colors.pop(region, None)
        else:
            self.colors[region] = nxt

    def hint(self):
        csp = self.build_csp()
        sols = csp.solve(self.colors)
        if sols:
            free = [g for g in self.regions if g not in self.colors]
            if not free:
                return "Nothing to hint: the painting is already complete."
            g = min(free, key=lambda g: (len(csp.legal_values(g, dict(self.colors))), g))
            self.colors[g] = sols[0][g]
            return ("CSP found a completion (%s). The most constrained blank region, "
                    "%s, must be %s." % (stats(csp), g, sols[0][g]))
        wrong = [g for g in self.colors
                 if g not in self.givens and self.colors[g] != self.solution[g]]
        g = random.choice(wrong)
        self.colors[g] = self.solution[g]
        return ("CSP proved your colouring cannot be completed (%s). Region %s "
                "was wrong; it is now %s." % (stats(csp), g, self.solution[g]))


PIECES = {
    "queen":  {"symbol": "\u265B", "rule": "Queens attack along rows, columns and diagonals."},
    "rook":   {"symbol": "\u265C", "rule": "Rooks attack along rows and columns."},
    "bishop": {"symbol": "\u265D", "rule": "Bishops attack along diagonals."},
    "knight": {"symbol": "\u265E", "rule": "Knights attack in an L: two squares one way, "
                                             "one square the other."},
    "king":   {"symbol": "\u265A", "rule": "Kings attack every touching square, "
                                           "diagonals included."},
}


def pieces_clash(piece, r1, c1, r2, c2):
    if r1 == r2 or c1 == c2:
        return True
    dr, dc = abs(r1 - r2), abs(c1 - c2)
    if piece in ("queen", "bishop"):
        return dr == dc
    if piece == "king":
        return dr <= 1 and dc <= 1
    if piece == "knight":
        return (dr, dc) in ((1, 2), (2, 1))
    return False


class PiecePuzzle:
    def __init__(self, piece="queen", n=8):
        self.piece, self.N = piece, n
        self.symbol = PIECES[piece]["symbol"]
        self.blocked = set()
        self.givens = {}
        self.solution = self.build_csp().solve(randomize=True)[0]
        p_block = 0.35 if piece in ("queen", "bishop") else 0.8
        while True:
            sols = self.build_csp().solve(self.givens, limit=2)
            other = next((s for s in sols if s != self.solution), None)
            if other is None:
                break
            rows = [r for r in range(n) if other[r] != self.solution[r] and r not in self.givens]
            r = random.choice(rows)
            if random.random() < p_block:
                self.blocked.add((r, other[r]))
            else:
                self.givens[r] = self.solution[r]
        clues = [("b", sq) for sq in self.blocked] + [("g", r) for r in self.givens]
        random.shuffle(clues)
        for kind, v in clues:
            if kind == "b":
                self.blocked.discard(v)
                if self.build_csp().count(self.givens) != 1:
                    self.blocked.add(v)
            else:
                val = self.givens.pop(v)
                if self.build_csp().count(self.givens) != 1:
                    self.givens[v] = val
        self.given_squares = {(r, c) for r, c in self.givens.items()}
        self.reset()

    @property
    def name(self):
        return self.piece

    def build_csp(self):
        n, piece = self.N, self.piece
        cons = [((a, b), lambda s, a=a, b=b: a not in s or b not in s or
                 not pieces_clash(piece, a, s[a], b, s[b]))
                for a in range(n) for b in range(a + 1, n)]
        doms = {r: [c for c in range(n) if (r, c) not in self.blocked] for r in range(n)}
        return CSP(range(n), doms, cons)

    def reset(self):
        self.pieces = set(self.given_squares)

    def square(self, r, c):
        return "abcdefghij"[c] + str(self.N - r)

    def attacked(self):
        bad = set()
        qs = list(self.pieces)
        for i, (r1, c1) in enumerate(qs):
            for r2, c2 in qs[i + 1:]:
                if pieces_clash(self.piece, r1, c1, r2, c2):
                    bad.update({(r1, c1), (r2, c2)})
        return bad

    def solved(self):
        return len(self.pieces) == self.N and not self.attacked()

    def toggle(self, r, c):
        if (r, c) in self.given_squares or (r, c) in self.blocked:
            return
        self.pieces ^= {(r, c)}

    def hint(self):
        rows = {}
        for r, c in self.pieces:
            rows.setdefault(r, []).append(c)
        partial = {r: cs[0] for r, cs in rows.items() if len(cs) == 1}
        csp = self.build_csp()
        sols = [] if len(partial) < len(self.pieces) else csp.solve(partial)
        if sols:
            free = [r for r in range(self.N) if r not in partial]
            if not free:
                return "Nothing to hint: the board is already solved."
            r = min(free, key=lambda r: (len(csp.legal_values(r, dict(partial))), r))
            self.pieces.add((r, sols[0][r]))
            return ("CSP found a completion (%s). Most constrained empty rank: a %s "
                    "belongs on %s." % (stats(csp), self.piece, self.square(r, sols[0][r])))
        wrong = [(r, c) for r, c in self.pieces
                 if (r, c) not in self.given_squares and self.solution[r] != c]
        r, c = random.choice(wrong)
        self.pieces.discard((r, c))
        return ("CSP proved no layout works with your %ss (%s). The %s on %s was removed."
                % (self.piece, stats(csp), self.piece, self.square(r, c)))


BOOKS = {"Red": "#a8322a", "Blue": "#2f5f97", "Green": "#3c7f47", "Gold": "#b8901e",
         "Violet": "#6c3f8f", "Teal": "#23807e", "Brown": "#7a4a26", "Black": "#2a2a30"}
BOOK_TITLES = {"Red": "On Arcs", "Blue": "Backtracking", "Green": "Heuristics",
               "Gold": "Forward Checks", "Violet": "Search Trees", "Teal": "Domains",
               "Brown": "Constraints", "Black": "Proofs"}
BOOK_HEIGHTS = {"Red": 270, "Blue": 300, "Green": 250, "Gold": 285, "Violet": 260,
                "Teal": 290, "Brown": 265, "Black": 280}


def book_clue_holds(clue, pos, n):
    kind, a = clue[0], clue[1]
    if a not in pos:
        return True
    if kind == "end":
        return pos[a] in (0, n - 1)
    if kind == "not_end":
        return pos[a] not in (0, n - 1)
    if kind == "at":
        return pos[a] == clue[2]
    b = clue[2]
    if b not in pos:
        return True
    d = pos[b] - pos[a]
    return {"left_of": d > 0, "imm_left": d == 1, "next_to": abs(d) == 1,
            "not_next": abs(d) > 1, "gap1": abs(d) == 2}[kind]


def book_clue_text(clue):
    kind, a = clue[0], clue[1]
    b = clue[2] if len(clue) > 2 else None
    if kind == "end":
        return "The %s book stands at one end of the shelf." % a
    if kind == "not_end":
        return "The %s book is not at either end." % a
    if kind == "at":
        return "The %s book is %s from the left." % (a, ORDINAL[b])
    if kind == "left_of":
        return "The %s book is somewhere left of the %s book." % (a, b)
    if kind == "imm_left":
        return "The %s book is directly right of the %s book." % (b, a)
    if kind == "next_to":
        return "The %s and %s books stand side by side." % (a, b)
    if kind == "not_next":
        return "The %s and %s books do not touch." % (a, b)
    return "Exactly one book stands between %s and %s." % (a, b)


class BookPuzzle:
    def __init__(self, n=5, hard=0):
        self.names = list(BOOKS)[:n]
        self.n = n
        self.hard = hard
        best = None
        for _ in range(40):
            perm = self.names[:]
            random.shuffle(perm)
            solution = {name: i for i, name in enumerate(perm)}
            clues = self.make_clues(solution)
            if best is None or len(clues) < len(best[1]):
                best = (solution, clues)
            if len(clues) <= n + 1:
                break
        self.solution, self.clues = best
        self.reset()

    def make_clues(self, pos):
        names = self.names
        n = len(names)
        relational, fixed = [], []
        for a in names:
            fixed.append(("at", a, pos[a]))
            if self.hard < 2:
                relational.append(("end", a) if pos[a] in (0, n - 1) else ("not_end", a))
            for b in names:
                if a == b:
                    continue
                d = pos[b] - pos[a]
                if d > 0:
                    relational.append(("left_of", a, b))
                if d == 1:
                    relational.append(("imm_left", a, b))
                if a < b:
                    relational.append(("next_to", a, b) if abs(d) == 1 else ("not_next", a, b))
                    if abs(d) == 2:
                        relational.append(("gap1", a, b))
        random.shuffle(relational)
        random.shuffle(fixed)
        clues = []
        for clue in relational + fixed:
            clues.append(clue)
            if self.build_csp(clues).count() == 1:
                break
        for clue in random.sample(clues, len(clues)):
            trial = [c for c in clues if c is not clue]
            if self.build_csp(trial).count() == 1:
                clues = trial
        return clues

    def build_csp(self, clues=None):
        names, n = self.names, self.n
        cons = [(names, lambda s: len(set(s.values())) == len(s))]
        for clue in (self.clues if clues is None else clues):
            scope = [x for x in clue[1:] if x in BOOKS]
            cons.append((scope, lambda s, cl=clue: book_clue_holds(cl, s, n)))
        return CSP(names, {b: list(range(n)) for b in names}, cons)

    def reset(self):
        names = self.names[:]
        while True:
            random.shuffle(names)
            if sum(1 for i, b in enumerate(names) if self.solution[b] == i) <= 1:
                break
        self.order = names
        self.selected = None

    def positions(self):
        return {b: i for i, b in enumerate(self.order)}

    def solved(self):
        return self.positions() == self.solution

    def click(self, index):
        if self.selected is None:
            self.selected = index
        elif self.selected == index:
            self.selected = None
        else:
            i, j = self.selected, index
            self.order[i], self.order[j] = self.order[j], self.order[i]
            self.selected = None

    def hint(self):
        csp = self.build_csp()
        sol = csp.solve()[0]
        wrong = [b for b in self.order if self.positions()[b] != sol[b]]
        if not wrong:
            return "Nothing to hint: the shelf is already in order."
        b = min(wrong, key=lambda b: sol[b])
        i, j = self.order.index(b), sol[b]
        self.order[i], self.order[j] = self.order[j], self.order[i]
        self.selected = None
        return ("CSP solved the clues (%s). The %s book belongs %s from the left; "
                "it has been moved there." % (stats(csp), b, ORDINAL[j]))


PRIMES = {2, 3, 5, 7}
DIGIT_WORDS = {3: "three", 4: "four", 5: "five", 6: "six"}


def safe_clue_holds(clue, d, n):
    kind = clue[0]
    if kind == "alldiff":
        return len(set(d.values())) == len(d)
    if kind == "sum":
        total = sum(d.values())
        if len(d) == n:
            return total == clue[1]
        return total <= clue[1] <= total + 9 * (n - len(d))
    if kind in ("max", "min"):
        i = clue[1]
        if i not in d:
            return True
        others = [v for j, v in d.items() if j != i]
        return all(d[i] > v for v in others) if kind == "max" else all(d[i] < v for v in others)
    i = clue[1]
    if i not in d:
        return True
    if kind == "parity":
        return (d[i] % 2 == 0) == clue[2]
    if kind == "prime":
        return (d[i] in PRIMES) == clue[2]
    if kind == "range":
        return (d[i] >= 5) == clue[2]
    if kind == "eq":
        return d[i] == clue[2]
    j = clue[2]
    if j not in d:
        return True
    if kind == "gt":
        return d[i] > d[j]
    if kind == "diff":
        return d[i] - d[j] == clue[3]
    if kind == "double":
        return d[i] == 2 * d[j]
    if kind == "pairsum":
        return d[i] + d[j] == clue[3]
    raise ValueError(kind)


def safe_clue_text(clue, n):
    kind = clue[0]
    o = lambda k: ORDINAL[k]
    if kind == "alldiff":
        return "No digit appears twice."
    if kind == "sum":
        return "The %s digits add up to %d." % (DIGIT_WORDS.get(n, str(n)), clue[1])
    if kind == "max":
        return "The %s digit is the largest." % o(clue[1])
    if kind == "min":
        return "The %s digit is the smallest." % o(clue[1])
    if kind == "parity":
        return "The %s digit is %s." % (o(clue[1]), "even" if clue[2] else "odd")
    if kind == "prime":
        return "The %s digit is %sa prime number." % (o(clue[1]), "" if clue[2] else "not ")
    if kind == "range":
        return "The %s digit is %s." % (o(clue[1]), "5 or more" if clue[2] else "4 or less")
    if kind == "eq":
        return "The %s digit is %d." % (o(clue[1]), clue[2])
    if kind == "gt":
        return "The %s digit is larger than the %s." % (o(clue[1]), o(clue[2]))
    if kind == "diff":
        return "The %s digit is %d more than the %s." % (o(clue[1]), clue[3], o(clue[2]))
    if kind == "double":
        return "The %s digit is double the %s." % (o(clue[1]), o(clue[2]))
    if kind == "pairsum":
        return "The %s and %s digits add up to %d." % (o(clue[1]), o(clue[2]), clue[3])
    raise ValueError(kind)


class SafePuzzle:
    def __init__(self, n=4, hard=0):
        self.n = n
        self.hard = hard
        best = None
        for _ in range(30):
            code = random.sample(range(10), n)
            clues = self.make_clues(code)
            if best is None or len(clues) < len(best[1]):
                best = (code, clues)
            if len(clues) <= n + 2:
                break
        self.code, self.clues = best
        self.entry = ""
        self.known = {}
        self.opened = False

    def make_clues(self, code):
        n = self.n
        d = dict(enumerate(code))
        pool, last = [("sum", sum(code)),
                      ("max", max(d, key=d.get)), ("min", min(d, key=d.get))], []
        for i in range(n):
            pool.append(("prime", i, d[i] in PRIMES))
            if self.hard < 1:
                pool.append(("range", i, d[i] >= 5))
            if self.hard < 2:
                pool.append(("parity", i, d[i] % 2 == 0))
            last.append(("eq", i, d[i]))
            for j in range(n):
                if i == j:
                    continue
                if d[i] > d[j]:
                    pool.append(("gt", i, j))
                    if d[i] - d[j] <= 6:
                        pool.append(("diff", i, j, d[i] - d[j]))
                if d[j] > 0 and d[i] == 2 * d[j]:
                    pool.append(("double", i, j))
                if i < j:
                    pool.append(("pairsum", i, j, d[i] + d[j]))
        random.shuffle(pool)
        random.shuffle(last)
        clues = [("alldiff",)]
        for clue in pool + last:
            clues.append(clue)
            if self.build_csp(clues).count() == 1:
                break
        for clue in random.sample(clues[1:], len(clues) - 1):
            trial = [c for c in clues if c is not clue]
            if self.build_csp(trial).count() == 1:
                clues = trial
        return clues

    def build_csp(self, clues=None):
        n = self.n
        cons = []
        for clue in (self.clues if clues is None else clues):
            if clue[0] in ("alldiff", "sum", "max", "min"):
                scope = list(range(n))
            elif clue[0] in ("gt", "diff", "double", "pairsum"):
                scope = [clue[1], clue[2]]
            else:
                scope = [clue[1]]
            cons.append((scope, lambda s, cl=clue: safe_clue_holds(cl, s, n)))
        return CSP(range(n), {i: list(range(10)) for i in range(n)}, cons)

    def broken_clues(self, digits):
        d = dict(enumerate(digits))
        return [k + 1 for k, cl in enumerate(self.clues) if not safe_clue_holds(cl, d, self.n)]

    def hint(self):
        csp = self.build_csp()
        sol = csp.solve(self.known)[0]
        free = [i for i in range(self.n) if i not in self.known]
        if not free:
            return "You already know every digit."
        i = min(free, key=lambda i: (len(csp.legal_values(i, dict(self.known))), i))
        self.known[i] = sol[i]
        return ("CSP deduced the combination (%s). Most constrained unknown: the %s "
                "digit is %d." % (stats(csp), ORDINAL[i], sol[i]))


def rgb(c):
    return (float(int(c[1:3], 16)), float(int(c[3:5], 16)), float(int(c[5:7], 16)))


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def scale_rgb(c, f):
    return (c[0] * f, c[1] * f, c[2] * f)


def to_hex(c):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in c)


def png_bytes(w, h, rows, alpha=False):
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))
    head = struct.pack(">IIBBBBB", w, h, 8, 6 if alpha else 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) +
            chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


def _smooth(t):
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return t * t * (3 - 2 * t)


def _tone_lut(gain, lift):
    lut = []
    for i in range(1400):
        v = (i - 100) / 255.0
        v = max(0.0, v)
        x = v * gain
        y = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)
        y = lift + (1 - lift) * max(0.0, min(1.0, y))
        lut.append(int(255 * y ** (1 / 1.12) + 0.5))
    return lut


TONE_R, TONE_G, TONE_B = _tone_lut(1.05, 0.010), _tone_lut(1.0, 0.012), _tone_lut(0.93, 0.022)


class Light:

    def __init__(self, x, y, rx, ry, color, power):
        self.x, self.y, self.rx, self.ry = x, y, rx, ry
        self.color, self.power = rgb(color) if isinstance(color, str) else color, power

    def at(self, x, y):
        return self.power * math.exp(-((x - self.x) / self.rx) ** 2 - ((y - self.y) / self.ry) ** 2)


class Raster:
    def __init__(self, k, w, h, seed=1):
        self.k, self.w, self.h = k, w, h
        self.R = [[0.0] * w for _ in range(h)]
        self.G = [[0.0] * w for _ in range(h)]
        self.B = [[0.0] * w for _ in range(h)]
        self.rnd = random.Random(seed)
        self.noise = [self.rnd.uniform(-1, 1) for _ in range(w + 1031)]
        self.lights = []
        self.ambient = (0.12, 0.12, 0.14)
        self.amb_row = None

    def fill(self, pts, c0, c1=None, tex=None, hshade=None, add=False, alpha=1.0):
        k, W = self.k, self.w
        P = [(x * k, y * k) for x, y in pts]
        n = len(P)
        edges = [(P[i][0], P[i][1], P[(i + 1) % n][0], P[(i + 1) % n][1]) for i in range(n)
                 if P[i][1] != P[(i + 1) % n][1]]
        ys = [p[1] for p in P]
        top, bot = min(ys), max(ys)
        c0 = rgb(c0) if isinstance(c0, str) else c0
        c1 = c0 if c1 is None else (rgb(c1) if isinstance(c1, str) else c1)
        grad = c0 != c1
        span_h = max(1e-6, bot - top)
        Rr, Gg, Bb = self.R, self.G, self.B
        for y in range(max(0, int(top)), min(self.h, int(math.ceil(bot)))):
            subs = []
            for sy in (y + 0.125, y + 0.375, y + 0.625, y + 0.875):
                xs = [xa + (sy - ya) * (xb - xa) / (yb - ya) for xa, ya, xb, yb in edges
                      if (ya <= sy < yb) or (yb <= sy < ya)]
                if len(xs) >= 2:
                    subs.append((min(xs), max(xs)))
            if not subs:
                continue
            l_out = min(s[0] for s in subs)
            r_out = max(s[1] for s in subs)
            xa, xb = max(0, int(l_out)), min(W, int(math.ceil(r_out)))
            if xb <= xa:
                continue
            if len(subs) == 4:
                ia = max(xa, int(math.ceil(max(s[0] for s in subs))))
                ib = min(xb, int(min(s[1] for s in subs)))
                if ib < ia:
                    ia = ib = xa
            else:
                ia = ib = xa
            if grad:
                t = (y + 0.5 - top) / span_h
                r, g, b = c0[0] + (c1[0] - c0[0]) * t, c0[1] + (c1[1] - c0[1]) * t, c0[2] + (c1[2] - c0[2]) * t
            else:
                r, g, b = c0
            m = tex(y, xa, xb) if tex else None
            if hshade:
                e0, e1 = hshade
                span = max(1e-6, r_out - l_out)
                hs = [e0 + (e1 - e0) * math.sin(math.pi * min(1.0, max(0.0, (x + 0.5 - l_out) / span))) ** 0.7
                      for x in range(xa, xb)]
                m = hs if m is None else [a * b for a, b in zip(m, hs)]
            if m is None:
                vr, vg, vb = [r] * (xb - xa), [g] * (xb - xa), [b] * (xb - xa)
            else:
                vr, vg, vb = [r * v for v in m], [g * v for v in m], [b * v for v in m]
            rowR, rowG, rowB = Rr[y], Gg[y], Bb[y]
            if ib > ia:
                s0, s1 = ia - xa, ib - xa
                if add:
                    rowR[ia:ib] = [p + q * alpha for p, q in zip(rowR[ia:ib], vr[s0:s1])]
                    rowG[ia:ib] = [p + q * alpha for p, q in zip(rowG[ia:ib], vg[s0:s1])]
                    rowB[ia:ib] = [p + q * alpha for p, q in zip(rowB[ia:ib], vb[s0:s1])]
                elif alpha >= 1.0:
                    rowR[ia:ib], rowG[ia:ib], rowB[ia:ib] = vr[s0:s1], vg[s0:s1], vb[s0:s1]
                else:
                    ia_ = 1 - alpha
                    rowR[ia:ib] = [p * ia_ + q * alpha for p, q in zip(rowR[ia:ib], vr[s0:s1])]
                    rowG[ia:ib] = [p * ia_ + q * alpha for p, q in zip(rowG[ia:ib], vg[s0:s1])]
                    rowB[ia:ib] = [p * ia_ + q * alpha for p, q in zip(rowB[ia:ib], vb[s0:s1])]
            for x in list(range(xa, ia)) + list(range(ib, xb)):
                cov = 0.0
                for sl, sr in subs:
                    o = min(x + 1, sr) - max(x, sl)
                    if o > 0:
                        cov += o if o < 1 else 1.0
                cov *= 0.25 * alpha
                if cov <= 0.002:
                    continue
                i = x - xa
                if add:
                    rowR[x] += vr[i] * cov
                    rowG[x] += vg[i] * cov
                    rowB[x] += vb[i] * cov
                else:
                    rowR[x] += (vr[i] - rowR[x]) * cov
                    rowG[x] += (vg[i] - rowG[x]) * cov
                    rowB[x] += (vb[i] - rowB[x]) * cov

    def rect(self, x0, y0, x1, y1, c0, c1=None, **kw):
        self.fill([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], c0, c1, **kw)

    def ellipse(self, cx, cy, rx, ry, c0, c1=None, seg=48, **kw):
        pts = [(cx + rx * math.cos(2 * math.pi * i / seg), cy + ry * math.sin(2 * math.pi * i / seg))
               for i in range(seg)]
        self.fill(pts, c0, c1, **kw)

    def bevel_rect(self, x0, y0, x1, y1, c, depth=3, light=1.35, dark=0.55, tex=None):
        c = rgb(c) if isinstance(c, str) else c
        self.rect(x0, y0, x1, y1, c, tex=tex)
        d = depth
        self.fill([(x0, y0), (x1, y0), (x1 - d, y0 + d), (x0 + d, y0 + d)], scale_rgb(c, light), tex=tex)
        self.fill([(x0, y0), (x0 + d, y0 + d), (x0 + d, y1 - d), (x0, y1)], scale_rgb(c, (light + 1) / 2), tex=tex)
        self.fill([(x0, y1), (x0 + d, y1 - d), (x1 - d, y1 - d), (x1, y1)], scale_rgb(c, dark), tex=tex)
        self.fill([(x1, y0), (x1, y1), (x1 - d, y1 - d), (x1 - d, y0 + d)], scale_rgb(c, (dark + 1) / 2), tex=tex)

    def inset_rect(self, x0, y0, x1, y1, c, depth=3, tex=None):
        self.bevel_rect(x0, y0, x1, y1, c, depth, light=0.6, dark=1.3, tex=tex)

    def shadow(self, x0, y0, x1, y1, blur, strength):
        k = self.k
        X0, Y0, X1, Y1, bl = x0 * k, y0 * k, x1 * k, y1 * k, max(0.5, blur * k)
        xa, xb = max(0, int(X0 - bl)), min(self.w, int(X1 + bl) + 1)
        ya, yb = max(0, int(Y0 - bl)), min(self.h, int(Y1 + bl) + 1)
        if xb <= xa or yb <= ya:
            return
        sx = [_smooth((x + 0.5 - (X0 - bl)) / (2 * bl)) * _smooth(((X1 + bl) - (x + 0.5)) / (2 * bl))
              for x in range(xa, xb)]
        for y in range(ya, yb):
            fy = _smooth((y + 0.5 - (Y0 - bl)) / (2 * bl)) * _smooth(((Y1 + bl) - (y + 0.5)) / (2 * bl))
            if fy <= 0.002:
                continue
            st = strength * fy
            mult = [1 - st * v for v in sx]
            for ch in (self.R, self.G, self.B):
                row = ch[y]
                row[xa:xb] = [p * q for p, q in zip(row[xa:xb], mult)]

    def glow(self, cx, cy, r, color, power, ry=None):
        k = self.k
        ry = r if ry is None else ry
        c = rgb(color) if isinstance(color, str) else color
        X, Y, RX, RY = cx * k, cy * k, r * k, ry * k
        xa, xb = max(0, int(X - 2.2 * RX)), min(self.w, int(X + 2.2 * RX) + 1)
        ya, yb = max(0, int(Y - 2.2 * RY)), min(self.h, int(Y + 2.2 * RY) + 1)
        ex = [math.exp(-((x + 0.5 - X) / RX) ** 2) for x in range(xa, xb)]
        for y in range(ya, yb):
            ey = power * math.exp(-((y + 0.5 - Y) / RY) ** 2)
            if ey < 0.004:
                continue
            for ch, cv in ((self.R, c[0]), (self.G, c[1]), (self.B, c[2])):
                kk = cv * ey
                row = ch[y]
                row[xa:xb] = [p + kk * e for p, e in zip(row[xa:xb], ex)]

    def light_at(self, x, y):
        f = self.amb_row(y) if self.amb_row else 1.0
        r, g, b = self.ambient[0] * f, self.ambient[1] * f, self.ambient[2] * f
        for L in self.lights:
            a = L.at(x, y)
            r += a * L.color[0] / 255
            g += a * L.color[1] / 255
            b += a * L.color[2] / 255
        return (r, g, b)

    def apply_lighting(self, y_from=0, y_to=None):
        k, W = self.k, self.w
        ya = max(0, int(y_from * k))
        yb = self.h if y_to is None else min(self.h, int(y_to * k))
        prepared = []
        for L in self.lights:
            X, RX = L.x * k, L.rx * k
            xa, xb = max(0, int(X - 2.6 * RX)), min(W, int(X + 2.6 * RX) + 1)
            ex = [math.exp(-((x + 0.5 - X) / RX) ** 2) for x in range(xa, xb)]
            prepared.append((L, xa, xb, ex))
        ar, ag, ab = self.ambient
        for y in range(ya, yb):
            ly = (y + 0.5) / k
            f = self.amb_row(ly) if self.amb_row else 1.0
            Lr, Lg, Lb = [ar * f] * W, [ag * f] * W, [ab * f] * W
            for L, xa, xb, ex in prepared:
                wy = L.power * math.exp(-((ly - L.y) / L.ry) ** 2)
                if wy < 0.003:
                    continue
                kr, kg, kb = wy * L.color[0] / 255, wy * L.color[1] / 255, wy * L.color[2] / 255
                Lr[xa:xb] = [a + kr * e for a, e in zip(Lr[xa:xb], ex)]
                Lg[xa:xb] = [a + kg * e for a, e in zip(Lg[xa:xb], ex)]
                Lb[xa:xb] = [a + kb * e for a, e in zip(Lb[xa:xb], ex)]
            self.R[y] = [p * q for p, q in zip(self.R[y], Lr)]
            self.G[y] = [p * q for p, q in zip(self.G[y], Lg)]
            self.B[y] = [p * q for p, q in zip(self.B[y], Lb)]

    def encode(self, dim=1.0, vignette=0.55, grain=0.6, mirror=False):
        W, H = self.w, self.h
        vx = [1 - vignette * 0.55 * (abs(2 * (x + 0.5) / W - 1) ** 2.4) for x in range(W)]
        noise = self.noise
        rows = []
        LR, LG, LB = TONE_R, TONE_G, TONE_B
        for y in range(H):
            fy = (1 - vignette * 0.75 * (abs(2 * (y + 0.5) / H - 1) ** 2.6)) * dim
            v = [fy * e for e in vx]
            o = (y * 389) % 1000
            nz = [100.0 + grain * q for q in noise[o:o + W]]
            r = bytes([LR[min(1399, int(a * m + z))] for a, m, z in zip(self.R[y], v, nz)])
            g = bytes([LG[min(1399, int(a * m + z))] for a, m, z in zip(self.G[y], v, nz)])
            b = bytes([LB[min(1399, int(a * m + z))] for a, m, z in zip(self.B[y], v, nz)])
            if mirror:
                r, g, b = r[::-1], g[::-1], b[::-1]
            row = bytearray(3 * W)
            row[0::3], row[1::3], row[2::3] = r, g, b
            rows.append(bytes(row))
        return png_bytes(W, H, rows)


def tex_noise(ras, amount):
    noise = ras.noise
    amount *= 0.45

    def f(y, xa, xb):
        o = (y * 577 + xa) % 1000
        return [1 + amount * q for q in noise[o:o + xb - xa]]
    return f


def tex_wood(ras, vertical=True, freq=0.9, amount=0.10, seed=0):
    k = ras.k
    ph = seed * 1.7
    noise = ras.noise

    if vertical:
        def f(y, xa, xb):
            yl = y / k
            w1 = 2.2 * math.sin(yl * 0.021 + ph)
            o = (y * 131 + xa) % 1000
            return [1 + amount * math.sin((x / k + w1 + 3 * math.sin(x / k * 0.05 + ph)) * freq) *
                    (0.6 + 0.4 * math.sin(x / k * 0.37 + ph)) + 0.03 * noise[o + x - xa]
                    for x in range(xa, xb)]
    else:
        def f(y, xa, xb):
            yl = y / k
            o = (y * 131 + xa) % 1000
            return [1 + amount * math.sin((yl + 2.2 * math.sin(x / k * 0.021 + ph) +
                                           2.5 * math.sin(yl * 0.07 + ph)) * freq) + 0.03 * noise[o + x - xa]
                    for x in range(xa, xb)]
    return f


def tex_fabric(ras, period=16, depth=0.35, x0=0, seed=0):
    k = ras.k
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, 6) for _ in range(3)]

    def f(y, xa, xb):
        yl = y / k
        return [1 - depth * (0.5 + 0.5 * math.sin((x / k - x0) / period * 2 * math.pi +
                                                    0.6 * math.sin(yl * 0.02 + ph[0]) + ph[1]))
                * (0.8 + 0.2 * math.sin(yl * 0.05 + ph[2]))
                for x in range(xa, xb)]
    return f


def tex_wallpaper(ras, period=44, contrast=0.16, stripe=0.05):
    k = ras.k
    P = max(4, int(round(period * k)))
    tile = []
    for j in range(P):
        v = j / P
        row = []
        for i in range(P):
            u = i / P
            du, dv = abs(u - 0.5), abs(v - 0.5)
            d = du + dv
            med = math.exp(-((du * 2.4) ** 2 + (dv * 1.5) ** 2) * 6)
            petal = 0.5 + 0.5 * math.cos(8 * math.atan2(v - 0.5, u - 0.5)) * math.exp(-d * 5)
            lattice = math.exp(-((d - 0.5) * 14) ** 2)
            m = 1 + contrast * (0.9 * med * petal + 0.6 * lattice - 0.25)
            m *= 1 - stripe * (1 if (i * 4 // P) % 4 == 0 else 0)
            row.append(m)
        tile.append(row)
    reps = ras.w // P + 2
    tiled = [row * reps for row in tile]

    def f(y, xa, xb):
        return tiled[y % P][xa:xb]
    return f


def combine(*texs):
    def f(y, xa, xb):
        out = None
        for t in texs:
            m = t(y, xa, xb)
            out = m if out is None else [a * b for a, b in zip(out, m)]
        return out
    return f


FLOOR_Y = 440
VP = (480.0, 120.0)
WINDOW = (72, 78, 208, 300)
SHELF = (242, 70, 410, 440)
SHELF_BOARDS = (148, 226, 302, 374)
PUZZLE_SHELF = (254, 234, 398, 302)
MANTEL = (412, 284, 608, 300)
FIRE_OPEN = (458, 340, 562, 440)
PAINT_FRAME = (432, 92, 588, 250)
PAINT_CANVAS = (448, 108, 572, 234)
SCONCES = ((412, 176), (608, 176))
DOOR = (694, 134, 826, 440)
KEYPAD = (846, 250, 874, 324)
CLOCK = (884, 112, 944, 440)
CLOCK_FACE = (914, 158, 19)
PENDULUM_WIN = (898, 222, 930, 372)
TABLE_TOP = ((108, 470), (300, 470), (330, 512), (78, 512))
BOARD = ((142, 474), (266, 474), (282, 507), (126, 507))
SAFE_FRONT = (652, 480, 800, 616)

ROOM_THEMES = [
    {"wall": "#2e4034", "wood": "#5a3822", "floor": "#6e4b2f", "rug": "#6a1f1c", "rug2": "#c49a4a",
     "curtain": "#5c1a22", "sky": "moon", "trim": "#3a2a1c", "stone": "#8a8278"},
    {"wall": "#4c2427", "wood": "#4a2618", "floor": "#5c3e27", "rug": "#1f2d4a", "rug2": "#b8923e",
     "curtain": "#1f3b2c", "sky": "rain", "trim": "#2e1a12", "stone": "#7f7a73"},
    {"wall": "#202d47", "wood": "#5b3b24", "floor": "#7a5a3a", "rug": "#4a2346", "rug2": "#c8a860",
     "curtain": "#6b5220", "sky": "dusk", "trim": "#2a2018", "stone": "#9a938a"},
    {"wall": "#363b42", "wood": "#2e2320", "floor": "#5e4330", "rug": "#6a1c22", "rug2": "#b0a078",
     "curtain": "#1f4a4c", "sky": "fog", "trim": "#1e1a18", "stone": "#77746f"},
    {"wall": "#5a4228", "wood": "#6a4a2a", "floor": "#7c5c38", "rug": "#23422c", "rug2": "#c9a24a",
     "curtain": "#6a1c1c", "sky": "moon", "trim": "#3a2816", "stone": "#9b907f"},
    {"wall": "#3c4a3a", "wood": "#6e5236", "floor": "#846444", "rug": "#6b3a1c", "rug2": "#d0b070",
     "curtain": "#4a4a22", "sky": "dusk", "trim": "#2c2418", "stone": "#8e8a80"},
    {"wall": "#4a3326", "wood": "#3e2a1c", "floor": "#4e3b2c", "rug": "#2e2a4f", "rug2": "#a8905a",
     "curtain": "#4a1a1c", "sky": "rain", "trim": "#241810", "stone": "#6f6a64"},
    {"wall": "#402634", "wood": "#553524", "floor": "#664630", "rug": "#1f4a45", "rug2": "#c8a868",
     "curtain": "#6a5420", "sky": "moon", "trim": "#2a1a20", "stone": "#8a8480"},
    {"wall": "#1f3a3a", "wood": "#4a2618", "floor": "#5a4030", "rug": "#6a2323", "rug2": "#c0a070",
     "curtain": "#1c3a24", "sky": "fog", "trim": "#16241f", "stone": "#7c7a74"},
    {"wall": "#1c2438", "wood": "#553826", "floor": "#6a4c34", "rug": "#3b1d4a", "rug2": "#d0b070",
     "curtain": "#1c2448", "sky": "moon", "trim": "#141a28", "stone": "#838088"},
]

SKY = {
    "moon": {"top": "#0a1430", "bot": "#2a4270", "light": "#86a8e8", "power": 0.62},
    "rain": {"top": "#0c1018", "bot": "#28323f", "light": "#7d8ea8", "power": 0.40},
    "dusk": {"top": "#1c1838", "bot": "#b0583a", "light": "#c08870", "power": 0.55},
    "fog":  {"top": "#2a3444", "bot": "#6e7c8a", "light": "#a0b0c0", "power": 0.52},
    "clear":    {"top": "#4f8fd8", "bot": "#c4e2f6", "light": "#fff1d6", "power": 1.30},
    "overcast": {"top": "#7c8898", "bot": "#c2cad2", "light": "#dfe6ee", "power": 1.00},
    "golden":   {"top": "#5c90d0", "bot": "#f6d49a", "light": "#ffdca8", "power": 1.25},
    "mist":     {"top": "#aab6c0", "bot": "#e2e6e8", "light": "#eef2f4", "power": 1.05},
}


DAY_SKY = {"moon": "clear", "rain": "overcast", "dusk": "golden", "fog": "mist"}
NIGHT_SKIES = ("moon", "rain", "dusk", "fog")


def sky_for(theme, day):
    return DAY_SKY[theme["sky"]] if day else theme["sky"]


def room_lights(theme, day=False):
    sky = SKY[sky_for(theme, day)]
    if day:
        return [Light(510, 470, 200, 160, "#ff9040", 0.45),
                Light(140, 300, 360, 420, sky["light"], sky["power"]),
                Light(360, 600, 300, 120, sky["light"], sky["power"] * 0.35),
                Light(480, 700, 760, 320, "#bcb2a4", 0.70),
                Light(800, 300, 260, 260, "#b8b0a6", 0.35)]
    return [Light(510, 470, 290, 220, "#ff8030", 1.25),
            Light(510, 480, 150, 60, "#ffa050", 0.45),
            Light(412, 170, 72, 84, "#ffc27a", 0.55),
            Light(608, 170, 72, 84, "#ffc27a", 0.55),
            Light(140, 230, 175, 270, sky["light"], sky["power"]),
            Light(480, 740, 720, 260, "#5e5046", 0.52),
            Light(790, 330, 170, 230, "#8a7462", 0.16)]


def room_ambient_row(y):
    if y < FLOOR_Y:
        return 0.55 + 0.45 * _smooth((y - 6) / 140.0)
    return 0.8 + 0.3 * _smooth((y - FLOOR_Y) / 200.0)


def paint_room(theme, k, w, h, seed=7, day=False, n=4):
    ras = Raster(k, w, h, seed)
    sky_kind = sky_for(theme, day)
    rnd = random.Random(seed)
    T = {key: (rgb(v) if isinstance(v, str) and v.startswith("#") else v) for key, v in theme.items()}
    wall, wood, trim = T["wall"], T["wood"], T["trim"]

    ras.rect(0, 0, 960, FLOOR_Y, scale_rgb(wall, 0.85), scale_rgb(wall, 1.05),
             tex=combine(tex_wallpaper(ras), tex_noise(ras, 0.03)))
    ras.rect(0, 0, 960, 14, scale_rgb(trim, 0.6), scale_rgb(trim, 0.9))
    ras.rect(0, 14, 960, 26, scale_rgb(wood, 1.15), scale_rgb(wood, 0.7), tex=tex_wood(ras, False, 1.3, 0.06))
    for x in range(0, 960, 16):
        ras.rect(x + 2, 26, x + 11, 34, scale_rgb(wood, 0.95), scale_rgb(wood, 0.6))
    ras.shadow(0, 30, 960, 42, 8, 0.35)
    ras.rect(0, 326, 960, 338, scale_rgb(wood, 1.2), scale_rgb(wood, 0.65), tex=tex_wood(ras, False, 1.1, 0.06))
    ras.rect(0, 338, 960, FLOOR_Y, scale_rgb(wood, 0.8), scale_rgb(wood, 0.72),
             tex=tex_wood(ras, True, 0.8, 0.08, 1))
    for x0 in range(10, 960, 118):
        ras.inset_rect(x0, 350, x0 + 104, 424, scale_rgb(wood, 0.86), 3,
                       tex=tex_wood(ras, True, 0.8, 0.07, x0))
    ras.shadow(0, 338, 960, 344, 5, 0.3)
    ras.rect(0, 426, 960, FLOOR_Y, scale_rgb(trim, 1.1), scale_rgb(trim, 0.7))

    paint_floor(ras, T["floor"], rnd)
    ras.shadow(0, FLOOR_Y - 2, 960, FLOOR_Y + 10, 9, 0.45)
    paint_rug(ras, T["rug"], T["rug2"])

    x0, y0, x1, y1 = WINDOW
    ras.shadow(x0 - 4, y0 - 2, x1 + 8, y1 + 14, 12, 0.5)
    ras.fill(arch(x0, y0, x1, y1, 10), scale_rgb(wood, 0.9), scale_rgb(wood, 0.7),
             tex=tex_wood(ras, True, 1.0, 0.08, 3))
    ras.fill(arch(x0 + 10, y0 + 12, x1 - 10, y1 - 10, 10), (10, 12, 18))
    ras.rect(x0 - 8, y1 - 6, x1 + 8, y1 + 8, scale_rgb(wood, 1.15), scale_rgb(wood, 0.7))
    for cx0, cx1, left in ((48, 100, True), (180, 232, False)):
        pts = [(cx0, 64), (cx1, 64), (cx1 - (8 if left else -4), 300), (cx1 + (2 if left else 4), 438),
               (cx0 - (4 if left else 0), 438), (cx0 + (2 if left else -6), 300)]
        ras.fill(pts, scale_rgb(T["curtain"], 1.1), scale_rgb(T["curtain"], 0.8),
                 tex=combine(tex_fabric(ras, 13, 0.45, cx0, int(cx0)), tex_noise(ras, 0.03)))
        ty = 300
        ras.rect(cx0 - 2, ty - 5, cx1 + 2, ty + 5, T["rug2"], scale_rgb(T["rug2"], 0.55))
    ras.fill([(40, 56), (240, 56), (240, 86), (220, 96), (190, 88), (140, 98), (90, 88),
              (60, 96), (40, 86)], scale_rgb(T["curtain"], 1.2), scale_rgb(T["curtain"], 0.75),
             tex=tex_fabric(ras, 22, 0.3, 0, 5))
    ras.rect(36, 50, 244, 58, T["rug2"], scale_rgb(T["rug2"], 0.5))
    ras.shadow(40, 92, 240, 100, 6, 0.35)

    paint_bookshelf(ras, wood, rnd)

    stone = T["stone"]
    ras.shadow(420, 290, 604, 446, 10, 0.55)
    stone = mix(scale_rgb(stone, 0.5), (60, 52, 48), 0.3)
    ras.rect(424, 296, 596, FLOOR_Y, scale_rgb(stone, 1.05), scale_rgb(stone, 0.85),
             tex=combine(tex_noise(ras, 0.07), tex_wood(ras, False, 0.35, 0.05, 9)))
    ras.bevel_rect(430, 302, 590, FLOOR_Y, scale_rgb(stone, 0.95), 4,
                   tex=tex_noise(ras, 0.06))
    fx0, fy0, fx1, fy1 = FIRE_OPEN
    ras.fill(arch(fx0 - 6, fy0 - 6, fx1 + 6, fy1, 16), scale_rgb(stone, 0.7))
    ras.rect(MANTEL[0], MANTEL[1], MANTEL[2], MANTEL[3], scale_rgb(wood, 1.25), scale_rgb(wood, 0.7),
             tex=tex_wood(ras, False, 1.2, 0.08, 4))
    ras.rect(418, 300, 602, 306, scale_rgb(wood, 0.6), scale_rgb(wood, 0.4))
    for cx in (428, 592):
        ras.fill([(cx - 8, 306), (cx + 8, 306), (cx + 5, 330), (cx - 5, 330)], scale_rgb(wood, 0.9),
                 scale_rgb(wood, 0.55))
    ras.fill([(440, FLOOR_Y), (580, FLOOR_Y), (598, 462), (422, 462)], scale_rgb(stone, 0.95),
             scale_rgb(stone, 0.7), tex=tex_noise(ras, 0.06))
    ras.shadow(422, 460, 598, 466, 5, 0.4)
    for sx, sy in SCONCES:
        ras.shadow(sx - 8, sy - 8, sx + 10, sy + 30, 6, 0.45)
        ras.ellipse(sx, sy + 12, 7, 12, (180, 140, 60), (90, 64, 24))
        ras.rect(sx - 2, sy + 16, sx + 2, sy + 26, (140, 105, 45))
        ras.ellipse(sx, sy + 6, 9, 3, (190, 150, 70), (110, 80, 30))
        ras.rect(sx - 3, sy - 16, sx + 3, sy + 4, (236, 226, 204), (200, 186, 160), hshade=(0.7, 1.05))

    x0, y0, x1, y1 = PAINT_FRAME
    ras.shadow(x0 + 3, y0 + 5, x1 + 8, y1 + 12, 10, 0.6)
    gold, gold_d = (196, 152, 64), (104, 72, 26)
    ras.rect(x0, y0, x1, y1, gold, gold_d, tex=tex_noise(ras, 0.08))
    ras.bevel_rect(x0, y0, x1, y1, (170, 128, 52), 6, 1.4, 0.45, tex=tex_noise(ras, 0.1))
    ras.inset_rect(x0 + 9, y0 + 9, x1 - 9, y1 - 9, (150, 112, 44), 4, tex=tex_noise(ras, 0.08))
    cx0, cy0, cx1, cy1 = PAINT_CANVAS
    ras.rect(cx0, cy0, cx1, cy1, (200, 190, 168), (180, 170, 150), tex=tex_noise(ras, 0.05))

    paint_door(ras, wood, trim, stone)

    paint_clock(ras, wood)

    paint_table(ras, wood, n)

    paint_safe(ras)

    ras.lights = room_lights(theme, day)
    ras.ambient = (0.40, 0.40, 0.42) if day else (0.10, 0.10, 0.13)
    ras.amb_row = room_ambient_row
    ras.apply_lighting()

    paint_window_sky(ras, sky_kind, rnd)
    paint_firebox(ras, day)
    if not day:
        for sx, sy in SCONCES:
            ras.glow(sx, sy - 22, 16, "#ffcf8a", 0.55)
    paint_moonlight(ras, rgb(SKY[sky_kind]["light"]), SKY[sky_kind]["power"] * (0.8 if day else 1.0))
    return ras


def paint_firebox(ras, day=False):
    fx0, fy0, fx1, fy1 = FIRE_OPEN
    ras.fill(arch(fx0, fy0, fx1, fy1, 16), (16, 9, 6), (34, 16, 8))
    for by in range(fy0 + 12, fy1 - 16, 10):
        off = 0 if (by // 10) % 2 else 11
        for bx in range(fx0 + 4 + off, fx1 - 6, 22):
            ras.rect(bx, by, bx + 20, by + 8, (26, 14, 9), (40, 20, 11))
    ras.glow(510, 434, 50, "#ff6a18", 0.45 if day else 0.7, 12)
    ras.glow(510, 420, 38, "#ff8a30", 0.08 if day else 0.14, 30)
    ras.rect(468, 426, 552, 436, (20, 12, 8), (10, 6, 4))
    for lx0, ly, lx1 in ((474, 418, 530), (494, 412, 548), (480, 424, 544)):
        ras.fill([(lx0, ly), (lx1, ly - 3), (lx1 + 2, ly + 7), (lx0 + 2, ly + 10)], (46, 24, 14),
                 (18, 9, 5), tex=tex_wood(ras, False, 2.0, 0.2, lx0))
        ras.fill([(lx0 + 2, ly + 7), (lx1, ly + 4), (lx1 + 1, ly + 8), (lx0 + 2, ly + 10)],
                 (190, 70, 18), (120, 30, 6), add=True, alpha=0.8)


def paint_moonlight(ras, col, power):
    f = power / 0.6
    for i in range(6):
        d = 16 - i * 4
        ras.fill([(92 + d, 292), (198 - d, 298), (440 - d * 1.6, 640), (150 + d * 1.6, 640)],
                 scale_rgb(col, 0.018 * f), scale_rgb(col, 0.004 * f), add=True)
    for (x0, x1) in ((0.0, 0.47), (0.53, 1.0)):
        for (v0, v1) in ((0.0, 0.3), (0.34, 0.62), (0.66, 1.0)):
            def P(u, v):
                bx = 150 + (440 - 150) * u - 10 * v
                return (bx + 70 * v * (1 - u * 0.2), 470 + 150 * v)
            ras.fill([P(x0, v0), P(x1, v0), P(x1, v1), P(x0, v1)],
                     scale_rgb(col, 0.055 * f), scale_rgb(col, 0.03 * f), add=True)


def arch(x0, y0, x1, y1, seg=10):
    cx, r = (x0 + x1) / 2, (x1 - x0) / 2
    pts = [(x0, y1), (x0, y0 + r)]
    for i in range(seg + 1):
        a = math.pi + math.pi * i / seg
        pts.append((cx + r * math.cos(a), y0 + r + r * math.sin(a)))
    pts += [(x1, y0 + r), (x1, y1)]
    return pts


def paint_floor(ras, base, rnd):
    k, W = ras.k, ras.w
    vx, vy = VP
    pw = 26.0 / (FLOOR_Y - vy)
    Z = 2600.0
    tones = [rnd.uniform(0.78, 1.12) for _ in range(64)]
    hue = [(rnd.uniform(0.96, 1.04), rnd.uniform(0.97, 1.03)) for _ in range(64)]
    offs = [rnd.random() for _ in range(64)]
    noise = ras.noise
    for y in range(int(FLOOR_Y * k), ras.h):
        yl = (y + 0.5) / k
        d = yl - vy
        z = Z / d
        seam_thr = 1.3 * Z / (d * d)
        n0 = int(math.floor(((0 - vx) / d) / pw)) - 1
        n1 = int(math.floor(((960 - vx) / d) / pw)) + 1
        R, G, B = ras.R[y], ras.G[y], ras.B[y]
        depth_shade = 0.78 + 0.22 * (yl - FLOOR_Y) / 200.0
        for n in range(n0, n1 + 1):
            xa = int(round((vx + n * pw * d) * k))
            xb = int(round((vx + (n + 1) * pw * d) * k))
            xa, xb = max(0, xa), min(W, xb)
            if xb <= xa:
                continue
            i = n % 64
            t = tones[i] * depth_shade
            cross = ((z + offs[i] * 3.7) % 3.7) < seam_thr * 1.0
            if cross:
                t *= 0.45
            r, g, b = base[0] * t * hue[i][0], base[1] * t, base[2] * t * hue[i][1]
            L = xb - xa
            o = (y * 97 + xa) % 1000
            m = [1 + 0.05 * math.sin(j * 0.9 / k + n * 3.1 + z * 0.8) + 0.035 * noise[o + j]
                 for j in range(L)]
            R[xa:xb] = [r * v for v in m]
            G[xa:xb] = [g * v for v in m]
            B[xa:xb] = [b * v for v in m]
            sw = max(1, int(round(1.1 * k)))
            for s in range(xa, min(xb, xa + sw)):
                R[s] *= 0.42
                G[s] *= 0.42
                B[s] *= 0.42


def paint_rug(ras, c, c2):
    cx, cy = 480, 556
    c = mix(c, (40, 34, 30), 0.35)
    c2 = mix(c2, (60, 50, 40), 0.45)
    pile = tex_noise(ras, 0.14)
    ras.shadow(cx - 262, cy - 56, cx + 262, cy + 62, 10, 0.4)
    ras.ellipse(cx, cy, 258, 58, scale_rgb(c, 0.7), scale_rgb(c, 0.85), tex=pile)
    ras.ellipse(cx, cy, 250, 55, scale_rgb(c2, 0.7), scale_rgb(c2, 0.8), tex=pile)
    ras.ellipse(cx, cy, 244, 52, scale_rgb(c, 0.55), scale_rgb(c, 0.7), tex=pile)
    for i in range(40):
        a = 2 * math.pi * i / 40
        px, py = cx + 226 * math.cos(a), cy + 48 * math.sin(a)
        ras.ellipse(px, py, 5, 2.2, scale_rgb(c2, 0.6), seg=10, tex=pile)
    ras.ellipse(cx, cy, 214, 45, scale_rgb(c2, 0.55), tex=pile)
    ras.ellipse(cx, cy, 210, 43, scale_rgb(c, 0.8), scale_rgb(c, 0.95), tex=pile)
    for i in range(24):
        a = 2 * math.pi * i / 24
        for rr in (170, 120):
            px, py = cx + rr * math.cos(a + rr), cy + rr * 0.212 * math.sin(a + rr)
            ras.ellipse(px, py, 9, 2.4, scale_rgb(c2, 0.5), seg=12, tex=pile)
    ras.ellipse(cx, cy, 78, 17, scale_rgb(c2, 0.6), tex=pile)
    ras.ellipse(cx, cy, 72, 15.5, scale_rgb(c, 0.6), tex=pile)
    for i in range(12):
        a = 2 * math.pi * i / 12
        ras.ellipse(cx + 48 * math.cos(a), cy + 10 * math.sin(a), 11, 2.6, scale_rgb(c2, 0.62),
                    seg=12, tex=pile)
    ras.ellipse(cx, cy, 20, 4.5, scale_rgb(c2, 0.7), tex=pile)


BOOK_COLORS = ["#5a1a18", "#233a2a", "#1e2a44", "#6a4a24", "#2a2420", "#6a5a3a", "#3a1a2a",
               "#40502e", "#7a3a1c", "#2c3440", "#4a2a18", "#5c5448"]


def paint_bookshelf(ras, wood, rnd):
    x0, y0, x1, y1 = SHELF
    ras.shadow(x0 - 8, y0 + 4, x1 + 6, y1 + 4, 12, 0.6)
    ras.rect(x0, y0, x1, y1, scale_rgb(wood, 0.95), scale_rgb(wood, 0.8), tex=tex_wood(ras, True, 0.9, 0.09, 11))
    ras.rect(x0 + 10, y0 + 16, x1 - 10, y1 - 14, scale_rgb(wood, 0.35), scale_rgb(wood, 0.3),
             tex=tex_wood(ras, True, 0.7, 0.08, 12))
    ras.rect(x0 - 6, y0 - 4, x1 + 6, y0 + 16, scale_rgb(wood, 1.2), scale_rgb(wood, 0.6),
             tex=tex_wood(ras, False, 1.2, 0.07, 13))
    ras.rect(x0 - 4, y1 - 14, x1 + 4, y1, scale_rgb(wood, 1.0), scale_rgb(wood, 0.55))
    tops = [y0 + 16] + [b + 8 for b in SHELF_BOARDS]
    bottoms = list(SHELF_BOARDS) + [y1 - 14]
    for top, bot in zip(tops, bottoms):
        ras.shadow(x0 + 10, top, x1 - 10, top + 8, 6, 0.55)
        if top == PUZZLE_SHELF[1]:
            continue
        x = x0 + 13
        while x < x1 - 20:
            bw = rnd.uniform(7, 14)
            bh = rnd.uniform((bot - top) * 0.62, (bot - top) * 0.94)
            col = rgb(rnd.choice(BOOK_COLORS))
            if rnd.random() < 0.08 and x < x1 - 40:
                ras.fill([(x, bot), (x + bw, bot), (x + bw + bh * 0.35, bot - bh * 0.93),
                          (x + bh * 0.35, bot - bh * 0.93)], col, scale_rgb(col, 0.8),
                         hshade=(0.55, 1.1))
                x += bw + bh * 0.35 + 2
                continue
            ras.rect(x, bot - bh, x + bw, bot, scale_rgb(col, 1.05), scale_rgb(col, 0.85),
                     hshade=(0.5, 1.12), tex=tex_noise(ras, 0.05))
            for band in (bot - bh + 5, bot - 8):
                ras.rect(x + 1, band, x + bw - 1, band + 1.6, (170, 130, 60), (140, 100, 40),
                         hshade=(0.5, 1.2))
            x += bw + rnd.uniform(0.5, 1.8)
    for b in SHELF_BOARDS:
        ras.rect(x0 + 8, b, x1 - 8, b + 8, scale_rgb(wood, 1.25), scale_rgb(wood, 0.7),
                 tex=tex_wood(ras, False, 1.3, 0.06, b))
    ras.rect(x0, y0 + 10, x0 + 11, y1 - 12, scale_rgb(wood, 1.1), scale_rgb(wood, 0.8),
             hshade=(0.75, 1.1), tex=tex_wood(ras, True, 0.9, 0.08, 14))
    ras.rect(x1 - 11, y0 + 10, x1, y1 - 12, scale_rgb(wood, 1.0), scale_rgb(wood, 0.75),
             hshade=(0.7, 1.05), tex=tex_wood(ras, True, 0.9, 0.08, 15))


def paint_door(ras, wood, trim, stone):
    x0, y0, x1, y1 = DOOR
    ras.shadow(x0 - 12, y0 - 10, x1 + 16, y1, 12, 0.5)
    ras.rect(x0 - 14, y0 - 16, x1 + 14, y1, scale_rgb(wood, 1.05), scale_rgb(wood, 0.8),
             tex=tex_wood(ras, True, 0.9, 0.07, 21))
    ras.bevel_rect(x0 - 14, y0 - 16, x1 + 14, y1, scale_rgb(wood, 0.95), 4, 1.35, 0.5,
                   tex=tex_wood(ras, True, 0.9, 0.07, 22))
    ras.rect(x0 - 20, y0 - 26, x1 + 20, y0 - 14, scale_rgb(wood, 1.2), scale_rgb(wood, 0.6),
             tex=tex_wood(ras, False, 1.2, 0.06, 23))
    ras.rect(x0, y0, x1, y1, scale_rgb(wood, 0.85), scale_rgb(wood, 0.7),
             tex=tex_wood(ras, True, 0.8, 0.1, 24))
    ras.shadow(x0, y0, x1, y0 + 6, 5, 0.5)
    for py0, py1 in ((150, 232), (248, 330), (346, 424)):
        for px0, px1 in ((706, 756), (764, 814)):
            ras.inset_rect(px0, py0, px1, py1, scale_rgb(wood, 0.78), 4,
                           tex=tex_wood(ras, True, 0.8, 0.09, px0 + py0))
            ras.bevel_rect(px0 + 7, py0 + 7, px1 - 7, py1 - 7, scale_rgb(wood, 0.86), 3,
                           tex=tex_wood(ras, True, 0.8, 0.09, px0 + py0 + 1))
    ras.shadow(806, 290, 822, 310, 4, 0.5)
    ras.ellipse(812, 298, 7, 7, (212, 170, 80), (110, 78, 28))
    ras.ellipse(810, 295, 2.5, 2.5, (255, 236, 180))
    ras.rect(806, 312, 818, 330, (150, 112, 44), (90, 64, 22))
    ras.rect(810, 318, 814, 326, (20, 14, 8))
    kx0, ky0, kx1, ky1 = KEYPAD
    ras.shadow(kx0, ky0 + 2, kx1 + 4, ky1 + 5, 5, 0.6)
    ras.bevel_rect(kx0, ky0, kx1, ky1, (92, 94, 98), 2, 1.5, 0.5, tex=tex_noise(ras, 0.06))
    ras.rect(kx0 + 4, ky0 + 16, kx1 - 4, ky0 + 22, (24, 40, 34))
    for r in range(4):
        for c in range(3):
            bx, by = kx0 + 4 + c * 7, ky0 + 28 + r * 10
            ras.bevel_rect(bx, by, bx + 5, by + 6, (150, 152, 156), 1, 1.4, 0.5)


def paint_clock(ras, wood):
    x0, y0, x1, y1 = CLOCK
    mah = mix(wood, (70, 20, 14), 0.35)
    ras.shadow(x0 - 6, y0 + 4, x1 + 8, y1 + 4, 10, 0.55)
    ras.fill(arch(x0 - 2, y0, x1 + 2, 204, 10), scale_rgb(mah, 1.1), scale_rgb(mah, 0.8),
             tex=tex_wood(ras, True, 1.0, 0.08, 31), hshade=(0.7, 1.1))
    cx, cy, r = CLOCK_FACE
    ras.ellipse(cx, cy, r + 4, r + 4, (190, 146, 60), (110, 76, 26))
    ras.ellipse(cx, cy, r, r, (236, 226, 200), (206, 194, 168))
    for i in range(12):
        a = i * math.pi / 6
        ras.fill([(cx + (r - 5) * math.sin(a) - 0.8, cy - (r - 5) * math.cos(a)),
                  (cx + (r - 1.5) * math.sin(a) - 0.8, cy - (r - 1.5) * math.cos(a)),
                  (cx + (r - 1.5) * math.sin(a) + 0.8, cy - (r - 1.5) * math.cos(a)),
                  (cx + (r - 5) * math.sin(a) + 0.8, cy - (r - 5) * math.cos(a))], (40, 30, 24))
    ras.rect(x0 + 4, 204, x1 - 4, 380, scale_rgb(mah, 1.0), scale_rgb(mah, 0.8),
             tex=tex_wood(ras, True, 0.9, 0.09, 32), hshade=(0.7, 1.08))
    px0, py0, px1, py1 = PENDULUM_WIN
    ras.rect(px0 - 3, py0 - 3, px1 + 3, py1 + 3, (170, 128, 52), (100, 70, 24))
    ras.rect(px0, py0, px1, py1, (22, 14, 10), (12, 8, 6))
    ras.rect(x0 - 3, 380, x1 + 3, y1, scale_rgb(mah, 1.05), scale_rgb(mah, 0.7),
             tex=tex_wood(ras, True, 0.9, 0.09, 33), hshade=(0.7, 1.08))
    ras.rect(x0 - 5, 376, x1 + 5, 384, scale_rgb(mah, 1.3), scale_rgb(mah, 0.7))
    ras.rect(x0 - 5, 198, x1 + 5, 206, scale_rgb(mah, 1.3), scale_rgb(mah, 0.7))


def paint_table(ras, wood, n=4):
    ras.shadow(70, 506, 340, 630, 16, 0.6)
    walnut = mix(wood, (60, 34, 20), 0.3)
    for lx, ly0, ly1, sh in ((118, 520, 606, 0.55), (284, 520, 606, 0.55),
                             (86, 524, 626, 0.85), (312, 524, 626, 0.85)):
        pts = []
        for i in range(12):
            t = i / 11
            y = ly0 + (ly1 - ly0) * t
            wdt = 5 + 2.5 * math.sin(t * math.pi * 3) ** 2
            pts.append((lx + wdt, y))
        pts += [(lx - p[0] + lx, p[1]) for p in reversed(pts)]
        ras.fill(pts, scale_rgb(walnut, sh * 1.1), scale_rgb(walnut, sh * 0.7), hshade=(0.5, 1.15))
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = TABLE_TOP
    ras.fill([(dx, dy), (cx, cy), (cx, cy + 18), (dx, dy + 18)], scale_rgb(walnut, 0.8),
             scale_rgb(walnut, 0.55), tex=tex_wood(ras, False, 1.2, 0.07, 41))
    ras.fill([(dx, dy + 18), (cx, cy + 18), (cx - 4, cy + 22), (dx + 4, dy + 22)], scale_rgb(walnut, 0.4))
    ras.fill(list(TABLE_TOP), scale_rgb(walnut, 1.05), scale_rgb(walnut, 1.2),
             tex=tex_wood(ras, False, 0.7, 0.1, 42))
    ras.fill([(dx, dy), (cx, cy), (cx, cy + 3), (dx, dy + 3)], scale_rgb(walnut, 1.45))
    p = BOARD
    ras.fill([(p[0][0] - 5, p[0][1] - 2), (p[1][0] + 5, p[1][1] - 2), (p[2][0] + 6, p[2][1] + 2),
              (p[3][0] - 6, p[3][1] + 2)], (44, 26, 16))
    for r in range(n):
        for c in range(n):
            q = board_quad(r, c, n)
            light = (r + c) % 2 == 0
            col = (214, 186, 140) if light else (98, 60, 34)
            ras.fill(q, col, scale_rgb(col, 1.08), tex=tex_noise(ras, 0.05))


def board_quad(r, c, n=4):
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = BOARD

    def pt(u, v):
        top = (ax + (bx - ax) * u, ay + (by - ay) * u)
        bot = (dx + (cx - dx) * u, dy + (cy - dy) * u)
        return (top[0] + (bot[0] - top[0]) * v, top[1] + (bot[1] - top[1]) * v)
    return [pt(c / n, r / n), pt((c + 1) / n, r / n), pt((c + 1) / n, (r + 1) / n), pt(c / n, (r + 1) / n)]


def paint_safe(ras):
    x0, y0, x1, y1 = SAFE_FRONT
    iron = (58, 66, 64)
    ras.shadow(x0 - 6, y1 - 20, x1 + 22, y1 + 12, 12, 0.7)
    ras.fill([(x0, y0), (x1, y0), (x1 + 14, y0 - 16), (x0 + 14, y0 - 16)], scale_rgb(iron, 1.5),
             scale_rgb(iron, 1.25), tex=tex_noise(ras, 0.06))
    ras.fill([(x1, y0), (x1 + 14, y0 - 16), (x1 + 14, y1 - 16), (x1, y1)], scale_rgb(iron, 0.7),
             scale_rgb(iron, 0.5), tex=tex_noise(ras, 0.06))
    ras.rect(x0, y0, x1, y1, scale_rgb(iron, 1.15), scale_rgb(iron, 0.85), tex=tex_noise(ras, 0.07))
    ras.bevel_rect(x0 + 10, y0 + 10, x1 - 10, y1 - 10, scale_rgb(iron, 1.05), 4, 1.5, 0.45,
                   tex=tex_noise(ras, 0.06))
    for rx in (x0 + 5, x1 - 5):
        for ry in range(y0 + 6, y1 - 2, 14):
            ras.ellipse(rx, ry, 1.8, 1.8, (140, 150, 148), (40, 44, 42), seg=10)
    ras.rect(x0 + 50, y0 + 18, x1 - 50, y0 + 28, (190, 150, 70), (110, 80, 30))
    cx, cy = (x0 + x1) / 2 - 8, (y0 + y1) / 2 + 6
    ras.ellipse(cx + 2, cy + 3, 25, 25, (18, 20, 20))
    ras.ellipse(cx, cy, 24, 24, (170, 176, 174), (80, 86, 84))
    ras.ellipse(cx, cy, 18, 18, (60, 66, 64), (30, 34, 34))
    ras.ellipse(cx - 1, cy - 1, 8, 8, (190, 196, 194), (110, 116, 114))
    for i in range(24):
        a = i * math.pi / 12
        ras.fill([(cx + 19 * math.cos(a) - 0.6, cy + 19 * math.sin(a)),
                  (cx + 23 * math.cos(a) - 0.6, cy + 23 * math.sin(a)),
                  (cx + 23 * math.cos(a) + 0.6, cy + 23 * math.sin(a)),
                  (cx + 19 * math.cos(a) + 0.6, cy + 19 * math.sin(a))], (230, 234, 230))
    hx = x1 - 26
    ras.rect(hx - 3, cy - 22, hx + 5, cy + 22, (150, 156, 154), (60, 66, 64), hshade=(0.5, 1.2))


def paint_window_sky(ras, sky_kind, rnd):
    sky = SKY[sky_kind]
    x0, y0, x1, y1 = WINDOW
    gx0, gy0, gx1, gy1 = x0 + 10, y0 + 12, x1 - 10, y1 - 10
    top, bot = rgb(sky["top"]), rgb(sky["bot"])
    panes = []
    mx = (gx0 + gx1) / 2
    for (a, b) in ((gx0, mx - 2), (mx + 2, gx1)):
        for (c, d) in ((gy0, 172), (176, 232), (236, gy1)):
            panes.append((a, c, b, d))
    full = arch(gx0, gy0, gx1, gy1, 12)
    for a, c, b, d in panes:
        clip = [(max(a, min(b, px)), max(c, min(d, py))) for px, py in full]
        ras.fill(clip if c == gy0 else [(a, c), (b, c), (b, d), (a, d)],
                 mix(top, bot, (c - gy0) / (gy1 - gy0)), mix(top, bot, (d - gy0) / (gy1 - gy0)))
    if sky_kind in ("moon", "fog"):
        mxc, myc = gx0 + 36, gy0 + 38
        ras.glow(mxc, myc, 34, sky["light"], 0.35)
        if sky_kind == "moon":
            ras.ellipse(mxc, myc, 11, 11, (246, 242, 222), (220, 214, 196))
            for _ in range(22):
                sx, sy = rnd.uniform(gx0 + 4, gx1 - 4), rnd.uniform(gy0 + 20, gy1 - 60)
                ras.glow(sx, sy, 0.8, "#ffffff", 0.9)
    if sky_kind == "dusk":
        ras.glow((gx0 + gx1) / 2, gy1 - 6, 70, "#ff8040", 0.45, 30)
    if sky_kind in ("clear", "golden"):
        ras.glow(gx0 + 30, gy0 + 34, 40, "#fff6d8", 0.9)
        ras.ellipse(gx0 + 30, gy0 + 34, 10, 10, (255, 252, 236))
        for _ in range(4):
            cx, cy = rnd.uniform(gx0 + 20, gx1), rnd.uniform(gy0 + 40, gy1 - 70)
            for j in range(4):
                ras.ellipse(cx + j * 9 - 14, cy + (j % 2) * 3, 12, 6, (250, 250, 252), (228, 232, 240))
    if sky_kind in ("overcast", "mist"):
        for _ in range(8):
            cx, cy = rnd.uniform(gx0, gx1), rnd.uniform(gy0 + 10, gy1 - 40)
            ras.glow(cx, cy, rnd.uniform(18, 34), "#ffffff", 0.18, rnd.uniform(6, 12))
    if sky_kind in ("rain", "fog"):
        for _ in range(8):
            cx, cy = rnd.uniform(gx0, gx1), rnd.uniform(gy0 + 10, gy1 - 40)
            ras.glow(cx, cy, rnd.uniform(18, 34), "#6a7a8a" if sky_kind == "fog" else "#3a4452",
                     0.25, rnd.uniform(6, 12))
    pts = [(gx0, gy1)]
    for i in range(25):
        x = gx0 + (gx1 - gx0) * i / 24
        pts.append((x, gy1 - 16 - 6 * math.sin(i * 0.9) - rnd.uniform(0, 5)))
    pts.append((gx1, gy1))
    daylit = sky_kind not in NIGHT_SKIES
    tree = ((58, 92, 60), (34, 60, 38)) if daylit else ((8, 11, 18), (5, 7, 10))
    ras.fill(pts, *tree)
    for i in range(7):
        tx = gx0 + 8 + i * (gx1 - gx0 - 16) / 6 + rnd.uniform(-5, 5)
        th = rnd.uniform(22, 44)
        ras.fill([(tx, gy1 - 14 - th), (tx + th * 0.28, gy1 - 12), (tx - th * 0.28, gy1 - 12)], *tree)
    wood_d = (40, 26, 16)
    ras.rect(mx - 2, gy0, mx + 2, gy1, wood_d)
    ras.rect(gx0, 172, gx1, 176, wood_d)
    ras.rect(gx0, 232, gx1, 236, wood_d)
    ras.fill([(gx0 + 6, gy1), (gx0 + 30, gy0 + 40), (gx0 + 40, gy0 + 40), (gx0 + 16, gy1)],
             (26, 30, 40), (4, 5, 8), add=True)


def room_frame_theme(level):
    return ROOM_THEMES[level % len(ROOM_THEMES)]


def blur_png(ras, dim=0.60, block=9.0, mirror=False, cool=0.10):
    k, W, Hh = ras.k, ras.w, ras.h
    B = max(2, int(round(block * k)))
    gw, gh = W // B + 2, Hh // B + 2
    vx = [1 - 0.55 * 0.55 * (abs(2 * (x + 0.5) / W - 1) ** 2.4) for x in range(W)]
    grid = [[[0.0] * gw for _ in range(gh)] for _ in range(3)]
    luts = (TONE_R, TONE_G, TONE_B)
    step = max(1, B // 3)
    for gy in range(gh):
        ys = [y for y in range(gy * B, min(Hh, gy * B + B), step)]
        if not ys:
            ys = [Hh - 1]
        for gx in range(gw):
            xs = [x for x in range(gx * B, min(W, gx * B + B), step)] or [W - 1]
            cnt = len(xs) * len(ys)
            for c, (ch, lut) in enumerate(zip((ras.R, ras.G, ras.B), luts)):
                tot = 0
                for y in ys:
                    row = ch[y]
                    fy = 1 - 0.55 * 0.75 * (abs(2 * (y + 0.5) / Hh - 1) ** 2.6)
                    for x in xs:
                        tot += lut[min(1399, int(row[x] * vx[x] * fy) + 100)]
                grid[c][gy][gx] = tot / cnt
    for c in range(3):
        g = grid[c]
        for _ in range(2):
            g = [[sum(g[min(gh - 1, max(0, j + dj))][min(gw - 1, max(0, i + di))]
                      for dj in (-1, 0, 1) for di in (-1, 0, 1)) / 9.0
                  for i in range(gw)] for j in range(gh)]
        grid[c] = g
    ix = []
    tx = []
    for x in range(W):
        sx = (x + 0.5) / B - 0.5
        i = max(0, min(gw - 2, int(math.floor(sx))))
        ix.append(i)
        tx.append(max(0.0, min(1.0, sx - i)))
    rows = []
    for y in range(Hh):
        sy = (y + 0.5) / B - 0.5
        j = max(0, min(gh - 2, int(math.floor(sy))))
        t = max(0.0, min(1.0, sy - j))
        chans = []
        for c in range(3):
            a, b = grid[c][j], grid[c][j + 1]
            chans.append([p + (q - p) * t for p, q in zip(a, b)])
        r0, g0, b0 = chans
        R = [r0[i] + (r0[i + 1] - r0[i]) * u for i, u in zip(ix, tx)]
        G = [g0[i] + (g0[i + 1] - g0[i]) * u for i, u in zip(ix, tx)]
        Bl = [b0[i] + (b0[i + 1] - b0[i]) * u for i, u in zip(ix, tx)]
        lum = [0.3 * p + 0.59 * q + 0.11 * s for p, q, s in zip(R, G, Bl)]
        rr = bytes([min(255, int((0.7 * p + 0.3 * l) * dim * (1 - cool))) for p, l in zip(R, lum)])
        gg = bytes([min(255, int((0.7 * p + 0.3 * l) * dim)) for p, l in zip(G, lum)])
        bb = bytes([min(255, int((0.7 * p + 0.3 * l) * dim * (1 + cool))) for p, l in zip(Bl, lum)])
        if mirror:
            rr, gg, bb = rr[::-1], gg[::-1], bb[::-1]
        row = bytearray(3 * W)
        row[0::3], row[1::3], row[2::3] = rr, gg, bb
        rows.append(bytes(row))
    return png_bytes(W, Hh, rows)


def rounded_rgba(wp, hp, rp, top, bottom, alpha_top, alpha_bottom):
    rows = []
    rp = max(1, min(rp, wp // 2, hp // 2))
    for y in range(hp):
        t = y / max(1, hp - 1)
        r = int(top[0] + (bottom[0] - top[0]) * t)
        g = int(top[1] + (bottom[1] - top[1]) * t)
        b = int(top[2] + (bottom[2] - top[2]) * t)
        a = alpha_top + (alpha_bottom - alpha_top) * t
        full = bytes((r, g, b, int(255 * a)))
        if rp <= y < hp - rp:
            rows.append(full * wp)
            continue
        cyc = rp if y < rp else hp - rp
        edge = []
        for x in range(rp):
            d = math.hypot(rp - (x + 0.5), (y + 0.5) - cyc)
            cov = max(0.0, min(1.0, rp - d + 0.5))
            edge.append(bytes((r, g, b, int(255 * a * cov))))
        left = b"".join(edge)
        right = b"".join(reversed(edge))
        rows.append(left + full * (wp - 2 * rp) + right)
    return png_bytes(wp, hp, rows, alpha=True)


def glow_rgba(rp, color, power=1.0, squash=1.0):
    wp, hp = 2 * rp, max(2, int(2 * rp * squash))
    rows = []
    cx, cy = wp / 2, hp / 2
    r, g, b = [int(v) for v in color]
    for y in range(hp):
        dy = (y + 0.5 - cy) / (rp * squash)
        row = bytearray()
        for x in range(wp):
            dx = (x + 0.5 - cx) / rp
            d2 = dx * dx + dy * dy
            a = power * math.exp(-d2 * 3.2) * (1 if d2 < 1 else max(0.0, 2 - d2))
            row += bytes((r, g, b, max(0, min(255, int(255 * a)))))
        rows.append(bytes(row))
    return png_bytes(wp, hp, rows, alpha=True)


def glow_fast(rp, color, power=1.0, squash=1.0):
    wp, hp = max(2, 2 * rp), max(2, int(2 * rp * squash))
    r, g, b = [int(v) for v in color]
    ex = [math.exp(-3.2 * ((x + 0.5 - wp / 2) / rp) ** 2) for x in range(wp)]
    rows = []
    for y in range(hp):
        ey = 255.0 * power * math.exp(-3.2 * ((y + 0.5 - hp / 2) / (rp * squash)) ** 2)
        al = bytes([min(255, int(ey * e)) for e in ex])
        row = bytearray(4 * wp)
        row[0::4] = bytes([r]) * wp
        row[1::4] = bytes([g]) * wp
        row[2::4] = bytes([b]) * wp
        row[3::4] = al
        rows.append(bytes(row))
    return png_bytes(wp, hp, rows, alpha=True)


FLAME_STOPS = ((0.00, (90, 12, 0, 0)), (0.12, (150, 32, 4, 60)), (0.30, (214, 74, 10, 165)),
               (0.50, (250, 132, 28, 228)), (0.70, (255, 190, 80, 250)), (0.88, (255, 236, 170, 255)),
               (1.00, (255, 250, 228, 255)))
FLAME_TONGUES = ((-30, 26, 10, 0.0), (-17, 40, 13, 1.3), (-3, 52, 15, 2.1), (11, 46, 14, 3.7),
                 (24, 34, 12, 4.4), (34, 22, 9, 5.2))
FLAME_W, FLAME_H, FLAME_BASE = 124, 88, 8
FLAME_FRAMES = 24


def _flame_lut():
    lut = []
    for i in range(256):
        v = i / 255.0
        for (a, ca), (b, cb) in zip(FLAME_STOPS, FLAME_STOPS[1:]):
            if v <= b:
                t = (v - a) / (b - a)
                lut.append(bytes(int(p + (q - p) * t) for p, q in zip(ca, cb)))
                break
    return lut


def flame_frames(s, n=24, scale=1.0):
    wp, hp = max(4, int(FLAME_W * s)), max(4, int(FLAME_H * s))
    xs = [(x + 0.5) / s - FLAME_W / 2 for x in range(wp)]
    lut = _flame_lut()
    clear = bytes(4 * wp)
    frames = []
    for f in range(n):
        T = 2 * math.pi * f / n
        tongues = [(dx + 2.2 * math.sin(T + ph),
                    h * scale * (0.80 + 0.17 * math.sin(2 * T + 1.7 * ph) + 0.07 * math.sin(3 * T + ph)),
                    w * (0.9 + 0.1 * scale), ph) for dx, h, w, ph in FLAME_TONGUES]
        rows = []
        for y in range(hp):
            v = (hp - FLAME_BASE * s - (y + 0.5)) / s
            if v < -6:
                rows.append(clear)
                continue
            prod = [1.0] * wp
            for cx, h, w, ph in tongues:
                if v >= h:
                    continue
                q = max(0.0, v) / h
                sway = (3.6 * math.sin(2 * T + ph + 3 * q) + 1.6 * math.sin(3 * T + 2 * ph - 5 * q)) * q ** 1.3
                width = 0.72 * w * (1 - q) ** 0.7 * (1 + 0.16 * math.sin(9 * q - 3 * T + ph)) + 0.5
                amp = 0.78 * (1 - q) ** 0.45 * (1.0 if v >= 0 else max(0.0, 1 + v / 5))
                c = cx + sway
                inv = 1.0 / width
                lo = max(0, int((c - 3 * width + FLAME_W / 2) * s))
                hi = min(wp, int((c + 3 * width + FLAME_W / 2) * s) + 1)
                prod[lo:hi] = [p * (1 - amp * math.exp(-((x - c) * inv) ** 2))
                               for p, x in zip(prod[lo:hi], xs[lo:hi])]
            bed = 0.62 * math.exp(-((v + 1.5) / 3.2) ** 2)
            if bed > 0.01:
                prod = [p * (1 - bed * math.exp(-(x / 44.0) ** 6) * (0.8 + 0.2 * math.sin(x * 0.7 + T)))
                        for p, x in zip(prod, xs)]
            heat = max(0.25, 1 - 0.62 * (max(0.0, v) / (52.0 * scale)) ** 1.1)
            rows.append(b"".join([lut[min(255, int(255 * (1 - p) * heat))][:3] + lut[min(255, int(255 * (1 - p)))][3:]
                                  for p in prod]))
        frames.append(png_bytes(wp, hp, rows, alpha=True))
    return frames


def weave_rgba(wp, hp, seed=3):
    rnd = random.Random(seed)
    noise = [rnd.uniform(-1, 1) for _ in range(wp + 1009)]
    sx = [math.sin(x * 1.7) for x in range(wp)]
    rows = []
    for y in range(hp):
        sy = math.sin(y * 1.7 + 0.8)
        o = (y * 613) % 1000
        vals = [0.55 * a * sy + 0.75 * n for a, n in zip(sx, noise[o:o + wp])]
        row = bytearray(4 * wp)
        c = bytes([236 if v > 0 else 20 for v in vals])
        row[0::4] = c
        row[1::4] = bytes([226 if v > 0 else 14 for v in vals])
        row[2::4] = bytes([200 if v > 0 else 10 for v in vals])
        row[3::4] = bytes([min(255, int(abs(v) * 46)) for v in vals])
        rows.append(bytes(row))
    return png_bytes(wp, hp, rows, alpha=True)


def solid_rgba(color, alpha):
    return png_bytes(1, 1, [bytes((int(color[0]), int(color[1]), int(color[2]), int(255 * alpha)))],
                     alpha=True)


def to_photo(png):
    return tk.PhotoImage(data=base64.b64encode(png))


def render_room(theme_index, mirror, k, w, h, day=False, n=4, blur=True):
    theme = ROOM_THEMES[theme_index]
    ras = paint_room(theme, k, w, h, seed=11 + theme_index, day=day, n=n)
    out = {"room": ras.encode(mirror=mirror, vignette=0.4 if day else 0.55),
           "lights": [(L.x, L.y, L.rx, L.ry, L.color, L.power) for L in ras.lights],
           "ambient": ras.ambient, "sky": sky_for(theme, day)}
    if blur:
        out["blur"] = blur_png(ras, dim=0.5 if day else 0.6, mirror=mirror)
    return out


def render_sprites(s):
    out = {}
    for i, p in enumerate((0.30, 0.40, 0.50)):
        out["fire%d" % i] = glow_fast(int(118 * s), (255, 120, 40), p, 0.72)
    out["candle"] = glow_fast(int(24 * s), (255, 200, 120), 0.55)
    out["led_red"] = glow_fast(int(10 * s), (255, 60, 40), 0.8)
    out["led_green"] = glow_fast(int(10 * s), (80, 255, 120), 0.8)
    out["window"] = glow_fast(int(90 * s), (200, 215, 255), 0.55, 1.4)
    for i in range(4):
        out["mote_w%d" % i] = glow_fast(max(3, int(5 * s)), (255, 214, 160), 0.22 + 0.2 * i)
        out["mote_c%d" % i] = glow_fast(max(3, int(5 * s)), (200, 222, 255), 0.22 + 0.2 * i)
        out["ember%d" % i] = glow_fast(max(3, int(4 * s)), (255, 150, 50), 0.3 + 0.23 * i)
        out["doorlight%d" % i] = glow_fast(int(150 * s), (255, 236, 196), 0.25 + 0.22 * i, 1.5)
        out["spill%d" % i] = glow_fast(int(170 * s), (255, 226, 170), 0.2 + 0.17 * i, 0.32)
    for i in range(5):
        out["firelight%d" % i] = glow_fast(int(250 * s), (255, 138, 60), 0.06 + 0.022 * i, 0.8)
    out["burst"] = glow_fast(int(22 * s), (255, 222, 150), 0.95)
    return out


def render_flames(s):
    out = {}
    for i, png in enumerate(flame_frames(s, FLAME_FRAMES)):
        out["flame%d" % i] = png
    for i, png in enumerate(flame_frames(s, FLAME_FRAMES, 0.62)):
        out["dflame%d" % i] = png
    return out


def generate_level(level, diff, piece, mirror):
    cfg = level_config(level, diff)
    mp = MapPuzzle(*cfg["map"])
    ch = PiecePuzzle(piece, cfg["pieces"])
    for _ in range(cfg["extra_pins"]):
        free = [g for g in mp.regions if g not in mp.givens]
        if free:
            g = random.choice(free)
            mp.givens[g] = mp.solution[g]
        rows = [r for r in range(ch.N) if r not in ch.givens]
        if rows and len(ch.givens) < ch.N - 2:
            r = random.choice(rows)
            ch.givens[r] = ch.solution[r]
            ch.given_squares.add((r, ch.solution[r]))
    mp.reset()
    ch.reset()
    return {"map": mp, "chess": ch,
            "books": BookPuzzle(cfg["books"], cfg["hard_notes"]),
            "safe": SafePuzzle(cfg["safe"], cfg["hard_notes"]),
            "code": [random.randint(0, 9) for _ in range(4)],
            "mirror": mirror}


RENDER_FUNCS = {"room": render_room, "sprites": render_sprites, "flames": render_flames,
                "puzzles": generate_level}


def _render_process(conn):
    while True:
        try:
            msg = conn.recv()
        except (EOFError, OSError):
            return
        if msg is None:
            return
        name, args = msg
        try:
            out = RENDER_FUNCS[name](*args)
        except Exception:
            out = None
        try:
            conn.send(out)
        except (EOFError, OSError):
            return


class RenderService:


    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = []
        self.done = {}
        self.thread = None
        self.proc = None
        self.conn = None
        self.use_process = True

    def request(self, key, spec, front=False):
        with self.lock:
            if key in self.done or any(k == key for k, _ in self.jobs):
                if front:
                    for i, (k2, j2) in enumerate(self.jobs):
                        if k2 == key and i > 0:
                            self.jobs.insert(0, self.jobs.pop(i))
                return
            if front:
                self.jobs.insert(0, (key, spec))
            else:
                self.jobs.append((key, spec))
        if self.thread is None or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def drop_queued(self, keep):
        with self.lock:
            self.jobs = self.jobs[:1] + [j for j in self.jobs[1:] if j[0][0] != "room" or keep(j[0])]

    def result(self, key):
        with self.lock:
            return self.done.get(key)

    def known(self, key):
        with self.lock:
            return key in self.done or any(k == key for k, _ in self.jobs)

    def take(self, key):
        with self.lock:
            return self.done.pop(key, None)

    def _execute(self, spec):
        if self.use_process:
            try:
                if self.proc is None or not self.proc.is_alive():
                    ctx = multiprocessing.get_context("spawn")
                    self.conn, child = ctx.Pipe()
                    self.proc = ctx.Process(target=_render_process, args=(child,), daemon=True)
                    self.proc.start()
                    child.close()
                self.conn.send(spec)
                return self.conn.recv()
            except Exception:
                self.use_process = False
                try:
                    if self.proc is not None:
                        self.proc.terminate()
                except Exception:
                    pass
        name, args = spec
        return RENDER_FUNCS[name](*args)

    def _run(self):
        while True:
            with self.lock:
                if not self.jobs:
                    return
                key, spec = self.jobs[0]
            try:
                out = self._execute(spec)
                if isinstance(out, dict) and "lights" in out:
                    out["lights"] = [Light(*t) for t in out["lights"]]
            except Exception:
                out = None
            with self.lock:
                if self.jobs and self.jobs[0][0] == key:
                    self.jobs.pop(0)
                    if out is None and spec[0] == "puzzles":
                        self.jobs.append((key, spec))
                if out is not None:
                    self.done[key] = out
                    rooms = [k for k in self.done if k[0] == "room"]
                    for old in rooms[:max(0, len(rooms) - 14)]:
                        del self.done[old]


import shutil
import subprocess
import tempfile
import wave

SOUND_RATE = 22050
SOUNDS = {
    "click":   [("tri", 1800, 0, 0.04, 0.25, 1), ("noise", 3000, 0, 0.03, 0.12, 1)],
    "open":    [("noise", 700, 0, 0.25, 0.25, 2.5), ("sine", 220, 0, 0.18, 0.2, 1.5)],
    "close":   [("noise", 1400, 0, 0.22, 0.22, 0.4)],
    "paint":   [("sine", 600, 0, 0.12, 0.4, 1.6), ("noise", 2500, 0, 0.08, 0.1, 1)],
    "place":   [("tri", 180, 0, 0.1, 0.6, 0.6), ("noise", 900, 0, 0.05, 0.3, 1)],
    "swap":    [("noise", 1800, 0, 0.18, 0.25, 0.5), ("tri", 140, 0.12, 0.08, 0.45, 1)],
    "key":     [("sq", 1320, 0, 0.06, 0.12, 1), ("tri", 90, 0, 0.04, 0.4, 1)],
    "wrong":   [("saw", 110, 0, 0.35, 0.3, 1), ("saw", 116, 0, 0.35, 0.25, 1)],
    "found":   [("sine", 784, 0, 0.5, 0.35, 1), ("sine", 988, 0.08, 0.5, 0.35, 1), ("sine", 1175, 0.16, 0.5, 0.35, 1),
                ("sine", 1568, 0.24, 0.55, 0.35, 1), ("sine", 2349, 0.34, 0.35, 0.12, 1)],
    "hint":    [("sine", 880, 0, 0.9, 0.35, 1), ("sine", 1320, 0.02, 0.9, 0.12, 1)],
    "tick":    [("sq", 1900, 0, 0.03, 0.15, 1), ("sine", 62, 0.05, 0.16, 0.7, 0.7)],
    "unlock":  [("tri", 160, 0, 0.08, 0.7, 1), ("noise", 600, 0, 0.06, 0.4, 1), ("noise", 420, 0.25, 1.1, 0.18, 1.6),
                ("saw", 95, 0.25, 1.0, 0.1, 1.5), ("tri", 523, 1.0, 0.9, 0.25, 1), ("tri", 659, 1.12, 0.9, 0.25, 1),
                ("tri", 784, 1.24, 0.9, 0.25, 1), ("tri", 1047, 1.36, 1.2, 0.25, 1)],
    "victory": [("tri", 523, 0, 0.5, 0.3, 1), ("tri", 659, 0.15, 0.5, 0.3, 1), ("tri", 784, 0.3, 0.5, 0.3, 1),
                ("tri", 1047, 0.45, 0.5, 0.3, 1), ("tri", 784, 0.65, 0.4, 0.3, 1), ("tri", 1047, 0.8, 1.6, 0.3, 1),
                ("sine", 523, 1.0, 1.6, 0.2, 1), ("sine", 659, 1.0, 1.6, 0.2, 1)],
    "gameover": [("saw", 392, 0, 0.4, 0.25, 1), ("saw", 370, 0.45, 0.4, 0.25, 1), ("saw", 349, 0.9, 0.4, 0.25, 1),
                 ("saw", 330, 1.35, 1.4, 0.28, 0.85), ("sine", 55, 0, 1.6, 0.8, 0.5), ("noise", 180, 0, 0.9, 0.35, 1)],
}


def synth_wav(parts, path):
    total = max(s + d for _, _, s, d, _, _ in parts) + 0.05
    n = int(total * SOUND_RATE)
    buf = [0.0] * n
    rnd = random.Random(7)
    for kind, freq, start, dur, vol, slide in parts:
        i0, cnt = int(start * SOUND_RATE), int(dur * SOUND_RATE)
        phase, lp = 0.0, 0.0
        for j in range(cnt):
            t = j / SOUND_RATE
            k = t / dur
            f = freq * (slide ** k)
            env = min(1.0, t / 0.006) * (1 - k) ** 2.2
            if kind == "noise":
                a = min(1.0, 2 * math.pi * f / SOUND_RATE)
                lp += a * (rnd.uniform(-1, 1) - lp)
                v = lp * 1.6
            else:
                phase += f / SOUND_RATE
                p = phase % 1.0
                v = (math.sin(2 * math.pi * p) if kind == "sine" else
                     (4 * abs(p - 0.5) - 1) if kind == "tri" else
                     (2 * p - 1) * 0.6 if kind == "saw" else (0.5 if p < 0.5 else -0.5))
            if i0 + j < n:
                buf[i0 + j] += v * vol * env
    peak = max(1.0, max(abs(v) for v in buf))
    data = struct.pack("<%dh" % n, *[int(28000 * v / peak) for v in buf])
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SOUND_RATE)
        w.writeframes(data)


class SoundFX:
    def __init__(self, muted=False):
        self.muted = muted
        self.files = {}
        self.player = None
        self.last = {}
        if sys.platform.startswith("win"):
            try:
                import winsound
                self.player = ("winsound", winsound)
            except ImportError:
                pass
        elif sys.platform == "darwin" and shutil.which("afplay"):
            self.player = ("cmd", ["afplay"])
        else:
            for cmd in (["paplay"], ["aplay", "-q"], ["pw-play"]):
                if shutil.which(cmd[0]):
                    self.player = ("cmd", cmd)
                    break
        if self.player:
            threading.Thread(target=self._build, daemon=True).start()

    def _build(self):
        try:
            folder = tempfile.mkdtemp(prefix="manor_sfx_")
            for name, parts in SOUNDS.items():
                path = os.path.join(folder, name + ".wav")
                synth_wav(parts, path)
                self.files[name] = path
        except Exception:
            self.player = None

    def play(self, name):
        if self.muted or not self.player or name not in self.files:
            return
        now = time.time()
        if now - self.last.get(name, 0) < 0.05:
            return
        self.last[name] = now
        try:
            if self.player[0] == "winsound":
                ws = self.player[1]
                ws.PlaySound(self.files[name], ws.SND_FILENAME | ws.SND_ASYNC | ws.SND_NODEFAULT)
            else:
                subprocess.Popen(self.player[1] + [self.files[name]], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        except Exception:
            pass


PUZZLE_SLOT = {"painting": 0, "chess": 1, "books": 2, "safe": 3}
IN_GAME = ("room", "painting", "chess", "books", "safe", "door")
PUZZLE_SCENES = ("painting", "chess", "books", "safe", "door")
HOTSPOTS = {
    "painting": ((426, 86, 594, 256), "Examine the painting"),
    "books":    ((236, 64, 416, 440), "Search the bookshelf"),
    "chess":    ((66, 460, 342, 630), "Study the chess table"),
    "safe":     ((644, 454, 822, 622), "Try the safe"),
    "door":     ((676, 110, 882, 440), "Go to the door"),
}
LAYERS = ("bg", "glow", "anim", "scene", "hud", "hudanim", "fx", "emoji", "card", "toast", "hover", "fade",
          "mask")
PAINT = {"red": "#a8412f", "green": "#4f7d52", "blue": "#3f6591", None: "#d6cdb4"}
PAINT_NAMES = {"red": "crimson", "green": "sage", "blue": "prussian blue"}
FLAMES = [(-30, 26, 10), (-17, 40, 13), (-3, 52, 15), (11, 46, 14), (24, 34, 12), (34, 22, 9)]


def light_at(lights, ambient, x, y):
    f = room_ambient_row(y)
    r, g, b = ambient[0] * f, ambient[1] * f, ambient[2] * f
    for L in lights:
        a = L.at(x, y)
        r += a * L.color[0] / 255
        g += a * L.color[1] / 255
        b += a * L.color[2] / 255
    return r, g, b


class EscapeRoom:
    def __init__(self, root):
        self.root = root
        root.title("The Logician's Manor")
        root.configure(bg=UI_BG)
        root.minsize(720, 480)
        self.canvas = ScaledCanvas(root, W, H, bg=UI_BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        root.bind("<Key>", self.on_key)
        self.save = SaveFile(".logicians_manor_save.json",
                             {"players": {}, "leaderboard": [], "last_player": "", "last_piece": ""})
        self.player_name = self.save.data.get("last_player") or ""
        self.name_entry = TextEntry(self.player_name)
        order = list(PIECES)
        random.shuffle(order)
        if order[0] == self.save.data.get("last_piece") and len(order) > 1:
            order.append(order.pop(0))
        self.piece_order, self.piece_i = order, 0
        self.save.data["last_piece"] = order[0]
        self.save.save()
        self.layout_flip = random.random() < 0.5
        self.renders = RenderService()
        self.puzzles = RenderService()
        self.sfx = SoundFX(bool(self.save.data.get("muted")))
        self.rain_t0, self.rain_kind, self.last_tick = None, None, None
        self.photos = {}
        self.ui_imgs = {}
        self.scene = "menu" if self.player_name else "name"
        self.prev_scene = "menu"
        self.buttons, self.hud_buttons = [], []
        self.paused = False
        self.level = 0
        self.cfg = level_config(0)
        self.run_score = 0
        self.mirror = False
        self.resize_job = None
        self.scale_key = None
        self.hover_key = None
        self.fade = None
        self.fade_alpha = 0.0
        self.toast_data = None
        self.card_t0 = None
        self.flash_until = 0.0
        self.next_lightning = time.time() + random.uniform(6, 12)
        self.pulse_until = 0.0
        self.escape = None
        self.fx = []
        self.slot_shown = {}
        self.enter_t0, self.enter_off = None, 0.0
        self.fade_color = (0, 0, 0)
        self.fade_in_secs = 0.30
        self.shown_second = None
        self.bg_key = None
        self.t_start = time.time()
        self.last_tick = time.perf_counter()
        self.rnd = random.Random(5)
        self.dust = [[self.rnd.random(), self.rnd.random(), self.rnd.uniform(0.2, 1.0),
                      self.rnd.uniform(0, 6.28)] for _ in range(22)]
        self.rain = [[self.rnd.random(), self.rnd.random()] for _ in range(34)]
        self.motes = [[self.rnd.uniform(0, W), self.rnd.uniform(0, H), self.rnd.uniform(1, 3.2),
                       self.rnd.uniform(4, 14), self.rnd.uniform(0, 6.28)] for _ in range(34)]
        self.tick()

    def profile(self):
        players = self.save.data.setdefault("players", {})
        return players.setdefault(self.player_name or "Player",
                                  {"best_level": 0, "checkpoint": 0, "checkpoint_score": 0,
                                   "best_score": 0})

    def record_score(self, result):
        if self.run_score <= 0 and result != "escaped":
            return
        board = self.save.data.setdefault("leaderboard", [])
        board.append({"name": self.player_name, "score": self.run_score, "level": self.level + 1,
                      "result": result, "date": datetime.date.today().isoformat(),
                      "difficulty": self.cfg.get("diff", "normal")})
        board.sort(key=lambda e: -e["score"])
        del board[50:]
        prof = self.profile()
        prof["best_score"] = max(prof.get("best_score", 0), self.run_score)
        self.save.save()

    def next_piece(self):
        piece = self.piece_order[self.piece_i % len(self.piece_order)]
        self.piece_i += 1
        return piece

    def mirror_for(self, level):
        return (level % 2 == 1) != self.layout_flip

    def prepare(self, level):
        if level >= LEVEL_COUNT:
            return
        self.request_room_render(level)
        key = ("puz", level, self.difficulty)
        if not self.puzzles.known(key):
            self.puzzles.request(key, ("puzzles", (level, self.difficulty, self.next_piece(),
                                                   self.mirror_for(level))))

    def render_geometry(self, full=True):
        s = self.canvas.s
        f = 1 if (full or s <= 1.15) else int(math.ceil(s / 1.15))
        k = s / f
        return f, k, int(round(W * k)), int(round(H * k))

    @property
    def day(self):
        return self.profile().get("mode") == "day" if self.player_name else False

    def room_key(self, level, full=True):
        f, k, w, h = self.render_geometry(full)
        current = level == self.level and self.scene in IN_GAME + ("loading", "cleared", "gameover", "victory")
        cfg = self.cfg if current else level_config(level, self.difficulty)
        return ("room", cfg["theme"], self.mirror_for(level), w, h, self.day, cfg["pieces"])

    def room_result(self, level):
        return self.renders.result(self.room_key(level)) or self.renders.result(self.room_key(level, False))

    def request_room_render(self, level, front=False):
        if self.scale_key is None:
            return
        fk, pk = self.room_key(level), self.room_key(level, False)
        k_full, k_prev = self.render_geometry(True)[1], self.render_geometry(False)[1]
        full_job = ("room", (fk[1], fk[2], k_full, fk[3], fk[4], fk[5], fk[6], fk == pk))
        if fk == pk:
            self.renders.request(fk, full_job, front)
            return
        prev_job = ("room", (pk[1], pk[2], k_prev, pk[3], pk[4], pk[5], pk[6], True))
        if front:
            self.renders.request(fk, full_job, True)
            self.renders.request(pk, prev_job, True)
        else:
            self.renders.request(pk, prev_job)
            self.renders.request(fk, full_job)

    def request_menu_render(self):
        if self.scale_key is None:
            return
        f, k, w, h = self.render_geometry(False)
        theme = level_config(self.profile().get("checkpoint", 0) if self.player_name else 0)["theme"]
        key = ("room", theme, False, w, h, self.day, 4)
        self.menu_key = key
        self.renders.request(key, ("room", (theme, False, k, w, h, self.day, 4, True)), front=True)

    def toggle_sound(self):
        self.sfx.muted = not self.sfx.muted
        self.save.data["muted"] = self.sfx.muted
        self.save.save()
        self.sfx.play("click")
        self.toast("Sound %s" % ("off" if self.sfx.muted else "on"), "Press M to switch it at any time.", "info", 3)
        self.draw()

    def toggle_mode(self):
        self.profile()["mode"] = "night" if self.day else "day"
        self.save.save()
        self.request_menu_render()
        if self.scene in IN_GAME or self.scene == "loading":
            self.request_room_render(self.level, front=True)
            self.request_room_render(self.level + 1)
        self.toast("%s mode" % ("Day" if self.day else "Night"),
                   "Relighting the manor\u2026" if self.scene in IN_GAME else None, "info", 3)
        self.draw()

    def request_sprites(self):
        s = self.canvas.s
        key = ("sprites", round(s, 4))
        self.sprite_key = key
        self.flame_key = ("flames", round(s, 4))

        self.renders.request(key, ("sprites", (s,)), front=True)
        self.renders.request(self.flame_key, ("flames", (s,)), front=False)

    def photo(self, key, kind):
        pk = (key, kind)
        if pk in self.photos:
            self.photos[pk] = self.photos.pop(pk)
            return self.photos[pk]
        res = self.renders.result(key)
        if not res or kind not in res:
            return None
        img = to_photo(res[kind])
        f = max(1, int(round(self.render_geometry(True)[2] / float(key[3])))) if key[0] == "room" else 1
        if f > 1:
            img = img.zoom(f)
        self.photos[pk] = img
        while len(self.photos) > 8:
            self.photos.pop(next(iter(self.photos)))
        return img

    @property
    def difficulty(self):
        d = self.profile().get("difficulty", "normal") if self.player_name else "normal"
        return d if d in DIFF_INFO else "normal"

    def set_difficulty(self, d):
        self.profile()["difficulty"] = d
        self.save.save()
        target = getattr(self, "diff_target", self.level)
        if target < LEVEL_COUNT:
            self.prepare(target)
        self.draw()

    def start_run(self, level):
        prof = self.profile()
        self.run_score = prof.get("checkpoint_score", 0) if level and level == prof.get(
            "checkpoint") else 0
        self.choose_difficulty(level)

    def choose_difficulty(self, level):
        self.diff_target = level
        self.prepare(level)
        self.go("difficulty")

    def start_room(self, level):
        self.level = level
        self.cfg = level_config(level, self.difficulty)
        self.mirror = self.mirror_for(level)
        self.prepare(level)
        self.request_room_render(level, front=True)
        wanted = {self.room_key(level), self.room_key(level, False), getattr(self, "menu_key", None)}
        self.renders.drop_queued(lambda key: key in wanted)
        self.scene = "loading"
        self.loading_t0 = time.time()
        self.draw()

    def setup_room(self, data):
        cfg = self.cfg
        self.map, self.chess, self.books, self.safe = (data["map"], data["chess"],
                                                       data["books"], data["safe"])
        self.code, self.mirror = data["code"], data["mirror"]
        self.found = [False] * 4
        self.room_time = cfg["time"]
        self.hints_left = cfg["hints"]
        self.door_entry = ""
        self.deadline = time.time() + self.room_time + 2.5
        self.paused = False
        self.warned = set()
        self.apply_render_info()
        self.escape = None
        self.fx, self.slot_shown = [], {}
        self.fade_in_secs = 0.9
        self.card_t0 = time.time()
        self.pulse_until = time.time() + 5.0
        self.toast_data = None
        self.prepare(self.level + 1)
        self.scene = "room"
        self.draw()

    def scene_titles(self):
        piece = self.chess.piece
        return {
            "painting": ("The Painting", "Colour every region so that no two neighbouring "
                         "regions share a colour. Brass pins mark fixed regions."),
            "chess": ("The Chess Table", "Place one %s in every row and every column of the "
                      "%d × %d board so that no two %ss attack each other." % (piece, self.chess.N, self.chess.N, piece)),
            "books": ("The Bookshelf", "Select two books to swap them. Arrange the shelf so that "
                      "every clue on the note is true."),
            "safe": ("The Safe", "Deduce the %d-digit combination from the note, then enter it "
                     "on the keypad or with your keyboard." % self.safe.n),
            "door": ("The Door", "Enter the four digits you have recovered from the room."),
        }

    def remaining(self):
        if self.escape:
            return self.escape["rem"]
        now = self.pause_start if self.paused else time.time()
        return self.deadline - now

    def toggle_pause(self):
        if self.scene not in IN_GAME:
            return
        if self.paused:
            self.deadline += time.time() - self.pause_start
            self.paused = False
        else:
            self.paused = True
            self.pause_start = time.time()
        self.draw()

    def go(self, scene, fade=True):
        def change():
            self.scene = scene
            self.enter_t0 = time.time()
            self.draw()
        if fade:
            self.transition(change)
        else:
            change()

    def mark_found(self, name):
        slot = PUZZLE_SLOT[name]
        if not self.found[slot]:
            self.found[slot] = True
            left = 4 - sum(self.found)
            self.sfx.play("found")
            if self.scene in PUZZLE_SCENES:
                sx, sy = 300, 360
            else:
                x0, y0, x1, y1 = self.mbox(HOTSPOTS[name][0])
                sx, sy = (x0 + x1) / 2, (y0 + y1) / 2
            self.slot_shown[slot] = False
            self.fx.append({"k": "fly", "slot": slot, "x": sx, "y": sy, "t0": time.time() + 0.15})
            self.toast("Digit %d of the door code is %d" % (slot + 1, self.code[slot]),
                       "%d digit%s still hidden." % (left, "" if left == 1 else "s") if left else
                       "All four digits found - try the door!", "good", 6)

    def use_hint(self, puzzle, name):
        if self.found[PUZZLE_SLOT[name]]:
            self.toast("Already solved", None, "info")
        elif self.hints_left <= 0:
            self.sfx.play("wrong")
            self.toast("No hints left in this room", "You will have to reason it out.", "bad")
        else:
            self.hints_left -= 1
            self.sfx.play("hint")
            text = puzzle.hint()
            self.toast("Hint", text, "info", 9)
            if name != "safe" and puzzle.solved():
                self.mark_found(name)
        self.draw()

    def room_escaped(self):
        rem = int(self.remaining())
        base = 250 + 25 * (self.level + 1)
        parts = [("Room bonus", base), ("Time left  %s \u00d7 2" % fmt_time(rem), 2 * rem),
                 ("Unused hints \u00d7 75", 75 * self.hints_left)]
        info = DIFF_INFO[self.cfg["diff"]]
        if info["mult"] != 1.0:
            sub = sum(v for _, v in parts)
            parts.append(("%s difficulty  \u00d7%s" % (info["label"], info["mult"]),
                          int(round(sub * info["mult"])) - sub))
        self.last_breakdown = parts
        self.run_score += sum(v for _, v in parts)
        prof = self.profile()
        prof["best_level"] = max(prof.get("best_level", 0), self.level + 1)
        if (self.level + 1) % 5 == 0 and self.level + 1 < LEVEL_COUNT:
            prof["checkpoint"] = self.level + 1
            prof["checkpoint_score"] = self.run_score
        self.save.save()
        self.paused = False
        self.toast_data = None
        if self.level + 1 >= LEVEL_COUNT:
            self.record_score("escaped")
            prof["checkpoint"], prof["checkpoint_score"] = 0, 0
            self.save.save()
            nxt = "victory"
        else:
            self.prepare(self.level + 1)
            nxt = "cleared"
        self.escape = {"next": nxt, "t0": None, "rem": rem}
        self.sfx.play("unlock")
        self.fx = [e for e in self.fx if e["k"] == "ripple"]
        self.go("room")

    def finish_escape(self):
        nxt = self.escape["next"]
        self.escape = None
        if nxt == "victory":
            self.sfx.play("victory")
            self.rain_t0, self.rain_kind = time.time(), "victory"
        self.scene = nxt
        self.enter_t0 = time.time()
        self.draw()
        self.fade_color = (255, 242, 214)
        self.fade_in_secs = 0.8
        self.fade = ("in", time.perf_counter(), None)

    def time_up(self):
        self.sfx.play("gameover")
        self.rain_t0, self.rain_kind = time.time(), "gameover"
        self.record_score("trapped")
        self.paused = False
        self.toast_data = None
        self.go("gameover")

    def quit_to_menu(self):
        if self.scene in IN_GAME:
            self.record_score("gave up")
        self.paused = False
        self.toast_data = None
        self.request_menu_render()
        self.go("menu")

    def confirm_name(self):
        name = self.name_entry.text.strip()[:14]
        if not name:
            return
        self.player_name = name
        self.save.data["last_player"] = name
        self.profile()
        self.save.save()
        self.request_menu_render()
        self.go("menu" if self.profile().get("seen_help") else "help")

    def close_help(self):
        self.profile()["seen_help"] = True
        self.save.save()
        if self.prev_scene in IN_GAME:
            self.scene = self.prev_scene
            self.toggle_pause()
        else:
            self.go("menu")

    def open_help(self):
        if self.scene in IN_GAME and not self.paused:
            self.paused = True
            self.pause_start = time.time()
        if self.scene != "help":
            self.prev_scene = self.scene
        self.go("help")

    def change_player(self):
        self.name_entry = TextEntry("")
        self.go("name")

    def back_to_room(self):
        self.sfx.play("close")
        self.go("room")

    def open_puzzle(self, name):
        self.sfx.play("open")
        self.go(name)

    def transition(self, callback):
        if self.fade is not None:
            callback()
            return
        self.fade_color = (0, 0, 0)
        self.fade = ("out", time.perf_counter(), callback)

    def ensure_fade_image(self):
        cw, ch = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        if getattr(self, "fade_size", None) != (cw, ch):
            self.fade_size = (cw, ch)
            self.fade_img = tk.PhotoImage(width=cw, height=ch)
            self.fade_src = {}
            self.canvas.delete("fade")
            tk.Canvas.create_image(self.canvas, 0, 0, image=self.fade_img, anchor="nw",
                                   tags="fade", state="hidden")
            self.fade_level = None

    def set_overlay(self, alpha, color=(0, 0, 0)):
        self.ensure_fade_image()
        q = int(round(max(0.0, min(1.0, alpha)) * 40))
        key = (q, tuple(color))
        if key == self.fade_level:
            return
        self.fade_level = key
        if q == 0:
            self.canvas.itemconfigure("fade", state="hidden")
            return
        if key not in self.fade_src:
            self.fade_src[key] = to_photo(solid_rgba(color, q / 40.0))
            if len(self.fade_src) > 90:
                self.fade_src.pop(next(iter(self.fade_src)))
        cw, ch = self.fade_size
        self.root.tk.call(self.fade_img, "copy", self.fade_src[key], "-to", 0, 0, cw, ch,
                          "-compositingrule", "set")
        self.canvas.itemconfigure("fade", state="normal")

    def step_fade(self):
        now = time.time()
        if self.fade is None:
            esc = self.escape
            if esc and esc["t0"] is not None:
                t = now - esc["t0"]
                self.set_overlay(max(0.0, min(1.0, (t - 1.45) / 0.75)), (255, 242, 214))
                if t >= 2.25:
                    self.finish_escape()
            elif now < self.flash_until and self.scene == "room" and not self.paused:
                self.set_overlay(0.16, (220, 230, 255))
            elif self.scene in IN_GAME and not self.paused and not esc and self.remaining() < 30:
                beat = max(0.0, math.sin(now * 6.6)) ** 6 + 0.6 * max(0.0, math.sin(now * 6.6 - 0.9)) ** 8
                self.set_overlay(0.13 * min(1.0, beat), (150, 12, 0))
            else:
                self.set_overlay(0.0)
            return
        phase, t0, cb = self.fade
        t = (time.perf_counter() - t0) / (0.20 if phase == "out" else self.fade_in_secs)
        if phase == "out":
            self.set_overlay(min(1.0, t), self.fade_color)
            if t >= 1:
                self.fade_in_secs = 0.30
                cb()
                self.fade = ("in", time.perf_counter(), None)
                self.set_overlay(1.0, self.fade_color)
        else:
            self.set_overlay(1 - ease(min(1.0, t)), self.fade_color)
            if t >= 1:
                self.fade = None
                self.fade_in_secs = 0.30
                self.fade_color = (0, 0, 0)
                self.set_overlay(0.0)

    def toast(self, title, body=None, kind="info", secs=5.0):
        self.toast_data = {"title": title, "body": body, "kind": kind, "t0": time.time(),
                           "secs": secs}

    def on_resize(self, e):
        self.canvas.fit(e.width, e.height)
        if self.resize_job is not None:
            self.root.after_cancel(self.resize_job)
        self.resize_job = self.root.after(120, self._after_resize)

    def _after_resize(self):
        self.resize_job = None
        key = (round(self.canvas.s, 4), self.canvas.winfo_width(), self.canvas.winfo_height())
        if key != self.scale_key:
            self.scale_key = key
            self.ui_imgs.clear()
            self.photos.clear()
            self.request_sprites()
            self.request_menu_render()
            if self.scene in IN_GAME or self.scene == "loading":
                self.request_room_render(self.level, front=True)
        self.canvas.delete("all")
        self.bg_key = None
        self.fade_size = None
        self.draw()

    def order_layers(self):
        for tag in LAYERS[1:]:
            self.canvas.tag_raise(tag)

    def draw_mask(self):
        self.canvas.delete("mask")
        m = 4000
        for box in ((-m, -m, 0, H + m), (W, -m, W + m, H + m), (-m, -m, W + m, 0),
                    (-m, H, W + m, H + m)):
            self.canvas.create_rectangle(*box, fill=UI_BG, outline="", tags="mask")

    def tick(self):
        t0 = time.perf_counter()
        dt = min(0.1, t0 - self.last_tick)
        self.last_tick = t0
        try:
            self.step(dt)
        except tk.TclError:
            return
        spent = (time.perf_counter() - t0) * 1000
        self.root.after(max(4, int(16.7 - spent)), self.tick)

    def step(self, dt):
        if self.resize_job is not None or self.scale_key is None:
            return
        self.step_fade()
        self.update_background()
        if self.scene == "loading":
            ready = self.puzzles.result(("puz", self.level, self.cfg["diff"])) is not None
            res = self.renders.result(self.room_key(self.level, False))
            if ready and res and time.time() - self.loading_t0 > 0.4:
                data = self.puzzles.take(("puz", self.level, self.cfg["diff"]))
                self.transition(lambda d=data: self.setup_room(d))
        if self.scene in IN_GAME and not self.paused and self.fade is None and not self.escape:
            rem = self.remaining()
            if rem <= 0:
                self.time_up()
                return
            sec = int(rem)
            if rem < 15 and sec != self.last_tick:
                self.last_tick = sec
                self.sfx.play("tick")
            for limit, text in ((60, "One minute left"), (30, "Thirty seconds!")):
                if rem < limit and limit not in self.warned:
                    self.warned.add(limit)
                    self.toast(text, "The doors seal when the clock runs out.", "bad", 4)
        self.draw_anim(dt)
        self.draw_emoji_rain(time.time())
        self.draw_hud_anim()
        self.draw_card()
        self.draw_toast()
        self.order_layers()

    def update_background(self):
        want = self.backdrop_want()
        if want == self.bg_key:
            return
        img = self.photo(*want) if want else None
        c = self.canvas
        if img is None:
            if self.bg_key is not None or not c.find_withtag("bgfallback"):
                c.delete("bg")
                self.bg_key = None
                for i in range(0, H, 16):
                    col = blend("#16130f", "#050506", i / H)
                    c.create_rectangle(0, i, W, i + 16, fill=col, outline="", tags=("bg", "bgfallback"))
                self.order_layers()
            return
        c.delete("bg")
        tk.Canvas.create_image(c, c.ox, c.oy, image=img, anchor="nw", tags="bg")
        c.tag_lower("bg")
        self.bg_key = want
        if self.scene in IN_GAME:
            self.apply_render_info()
        if self.scene == "room":
            self.draw()

    def apply_render_info(self):
        theme = ROOM_THEMES[self.cfg["theme"]]
        res = self.room_result(self.level)
        self.lights = res["lights"] if res else room_lights(theme, self.day)
        self.ambient = res["ambient"] if res else ((0.4, 0.4, 0.42) if self.day else (0.1, 0.1, 0.13))
        self.sky = res["sky"] if res else sky_for(theme, self.day)

    def backdrop_want(self):
        pk = self.room_key(self.level, False)
        if self.scene == "room" and not self.paused:
            fk = self.room_key(self.level)
            return (fk if self.renders.result(fk) else pk, "room")
        if self.scene in IN_GAME or self.scene in ("cleared", "gameover", "victory"):
            return (pk, "blur")
        if self.scene == "loading":
            return (pk, "blur") if self.renders.result(pk) else None
        if self.scene == "help" and self.prev_scene in IN_GAME:
            return (pk, "blur")
        return (getattr(self, "menu_key", None), "blur") if getattr(self, "menu_key", None) else None

    GLASS_STYLES = {
        "panel":   ((24, 26, 32), (12, 13, 16), 0.80, 0.86),
        "hud":     ((18, 19, 23), (9, 10, 12), 0.84, 0.74),
        "button":  ((46, 48, 54), (28, 29, 33), 0.80, 0.84),
        "hover":   ((78, 68, 44), (52, 44, 28), 0.86, 0.90),
        "primary": ((226, 190, 110), (170, 132, 62), 0.97, 0.97),
        "primary_hover": ((246, 214, 140), (196, 156, 80), 0.98, 0.98),
        "toast":   ((26, 27, 32), (14, 15, 18), 0.90, 0.92),
        "danger":  ((60, 20, 18), (30, 10, 9), 0.84, 0.88),
        "good":    ((22, 46, 30), (12, 26, 17), 0.88, 0.90),
        "shadow":  ((0, 0, 0), (0, 0, 0), 0.45, 0.55),
        "field":   ((8, 9, 11), (14, 15, 18), 0.90, 0.90),
        "chip":    ((40, 41, 46), (30, 31, 35), 0.85, 0.85),
    }

    def glass_img(self, w, h, r=14, style="panel"):
        s = self.canvas.s
        wp, hp, rp = max(2, int(round(w * s))), max(2, int(round(h * s))), max(1, int(round(r * s)))
        key = ("glass", wp, hp, rp, style)
        if key not in self.ui_imgs:
            top, bot, a0, a1 = self.GLASS_STYLES[style]
            self.ui_imgs[key] = to_photo(rounded_rgba(wp, hp, rp, top, bot, a0, a1))
        return self.ui_imgs[key]

    def glass(self, x0, y0, x1, y1, r=14, style="panel", border=True, tag=None, shadow=False):
        c = self.canvas
        kw = {"tags": tag} if tag else {}
        if shadow:
            c.create_image(x0 + 3, y0 + 6, image=self.glass_img(x1 - x0, y1 - y0, r + 4, "shadow"),
                           anchor="nw", **kw)
        c.create_image(x0, y0, image=self.glass_img(x1 - x0, y1 - y0, r, style), anchor="nw", **kw)
        if border:
            col = {"primary": "#f6dc9a", "primary_hover": "#fff0c0", "danger": "#7a3028",
                   "good": "#3c6a48", "hover": GOLD}.get(style, "#3b3a38")
            c.round_rect(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, r, fill="", outline=col, width=1,
                         **kw)
            if style in ("panel", "toast", "button", "hud"):
                c.create_line(x0 + r, y0 + 1.5, x1 - r, y0 + 1.5, fill="#4e4c48", **kw)

    def button(self, x0, y0, x1, y1, text, cb, kind="ghost", size=11, enabled=True,
               registry=None, tag=None, sub=None):
        c = self.canvas
        kw = {"tags": tag} if tag else {}
        style = {"ghost": "button", "primary": "primary", "danger": "danger"}.get(kind, "button")
        if kind == "text":
            c.create_text(x0, (y0 + y1) / 2, text=text, anchor="w", fill=IVORY if enabled else FAINT,
                          font=(SANS, size, "normal"), **kw)
        else:
            if not enabled:
                style = "chip"
            self.glass(x0, y0, x1, y1, (y1 - y0) / 2 if kind != "key" else 8, style, tag=tag)
            fg = INK if kind == "primary" else (IVORY if enabled else FAINT)
            c.create_text((x0 + x1) / 2, (y0 + y1) / 2 - (6 if sub else 0), text=text, fill=fg,
                          font=(SANS, size, "bold"), **kw)
            if sub:
                c.create_text((x0 + x1) / 2, (y0 + y1) / 2 + 9, text=sub, fill=MUTED if kind != "primary"
                              else "#4a3a1a", font=(SANS, 8), **kw)
        if enabled:
            (self.buttons if registry is None else registry).append(
                (x0, y0, x1, y1, cb, (kind, text, size, sub)))

    def label(self, x, y, text, color=GOLD, size=9, anchor="w", tag=None):
        kw = {"tags": tag} if tag else {}
        self.canvas.create_text(x, y, text=spaced(text), fill=color, anchor=anchor,
                                font=(SANS, size, "bold"), **kw)

    def draw(self):
        if self.resize_job is not None or self.scale_key is None:
            return
        c = self.canvas
        c.delete("scene", "hud", "hover", "card")
        self.buttons, self.hud_buttons = [], []
        self.hover_key = None
        if not c.find_withtag("mask"):
            self.draw_mask()
        c.default_tag = "scene"
        try:
            if self.scene == "room":
                if not self.paused:
                    self.draw_room()
            else:
                getattr(self, "draw_" + self.scene)()
        finally:
            c.default_tag = None
        if self.scene in IN_GAME:
            self.draw_hud()
            if self.paused:
                self.draw_pause()
        self.enter_off = 0.0
        self.apply_enter(time.time())
        self.order_layers()

    def draw_hud(self):
        c = self.canvas
        T = "hud"
        self.glass(-20, -20, W + 20, HUD_H, 0, "hud", border=False, tag=T)
        c.create_line(0, HUD_H - 0.5, W, HUD_H - 0.5, fill="#2c2a26", tags=T)
        c.create_line(0, HUD_H - 0.5, W * self.level / LEVEL_COUNT, HUD_H - 0.5, fill=GOLD_DIM,
                      width=2, tags=T)
        cfg = self.cfg
        self.label(24, 19, "Level %d of %d  \u00b7  %s" % (self.level + 1, LEVEL_COUNT,
                                                            DIFF_INFO[cfg["diff"]]["label"]),
                   GOLD, 8, tag=T)
        c.create_text(24, 40, text=cfg["name"], anchor="w", fill=IVORY, font=(SERIF, 16), tags=T)
        self.label(588, 20, "Hints", MUTED, 7, tag=T)
        c.create_text(588, 39, text=str(self.hints_left), anchor="w",
                      fill=IVORY if self.hints_left else BAD, font=(SANS, 13, "bold"), tags=T)
        self.label(636, 20, "Score", MUTED, 7, tag=T)
        c.create_text(636, 39, text=format(self.run_score, ","), anchor="w", fill=IVORY,
                      font=(SANS, 13, "bold"), tags=T)
        self.label(700, 14, "Door code", MUTED, 7, tag=T)
        for i in range(4):
            x = 700 + i * 32
            self.glass(x, 22, x + 27, 52, 6, "field", border=False, tag=T)
        icons = (("\u2600" if not self.day else "\u263e", self.toggle_mode, 13),
                 ("❚❚" if not self.paused else "▶", self.toggle_pause, 9), ("?", self.open_help, 12))
        for i, (sym, cb, fsz) in enumerate(icons):
            cx = 852 + i * 38
            self.glass(cx - 15, 15, cx + 15, 45, 15, "button", tag=T)
            c.create_text(cx, 30, text=sym, fill=GOLD_HI if i == 0 else IVORY, font=(SANS, fsz, "bold"),
                          tags=T)
            self.hud_buttons.append((cx - 15, 15, cx + 15, 45, cb, ("icon", sym, 10, None)))
        self.shown_second = None

    def draw_hud_anim(self):
        c = self.canvas
        c.delete("hudanim")
        if self.scene not in IN_GAME:
            return
        rem = self.remaining()
        total = getattr(self, "room_time", self.cfg["time"])
        frac = max(0.0, min(1.0, rem / total))
        urgent = rem < 60
        pulse = 0.5 + 0.5 * math.sin(time.time() * 6) if urgent else 0
        cx, cy, r = 434, 30, 17
        T = "hudanim"
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#2a2926", width=3, tags=T)
        col = blend(BAD, "#ff9a88", pulse) if urgent else (WARN if rem < 120 else GOLD)
        if frac > 0.002:
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-359.9 * frac,
                         style="arc", outline=col, width=3, tags=T)
        a = math.pi / 2 - 2 * math.pi * (1 - frac)
        c.create_oval(cx + r * math.cos(a) - 2.5, cy - r * math.sin(a) - 2.5,
                      cx + r * math.cos(a) + 2.5, cy - r * math.sin(a) + 2.5, fill=col, outline="",
                      tags=T)
        now = time.time()
        for i in range(4):
            x = 700 + i * 32
            shown = self.found[i] and self.slot_shown.get(i, True)
            pop = [e for e in self.fx if e["k"] == "pop" and e["slot"] == i]
            k = 0.0
            if pop:
                k = max(0.0, 1 - (now - pop[0]["t0"]) / 0.6)
            c.round_rect(x + 0.5, 22.5, x + 26.5, 51.5, 6, fill="",
                         outline=blend(GOLD, "#fff4d0", k) if shown else "#34322e", width=1 + 1.5 * k, tags=T)
            c.create_text(x + 13.5, 37, text=str(self.code[i]) if shown else "\u2022",
                          fill=GOLD_HI if shown else FAINT,
                          font=(SERIF if shown else SANS, int(15 + 7 * k) if shown else 11, "bold"), tags=T)
        c.create_text(cx + 28, cy + 1, text=fmt_time(rem), anchor="w",
                      fill=blend(IVORY, BAD, pulse) if urgent else IVORY,
                      font=(MONO, 19, "bold"), tags=T)

    def draw_card(self):
        c = self.canvas
        c.delete("card")
        if self.card_t0 is None or self.scene != "room":
            return
        t = time.time() - self.card_t0
        if t > 3.2:
            self.card_t0 = None
            return
        a = ease(t / 0.6) if t < 1.0 else (1 - ease((t - 2.4) / 0.8) if t > 2.4 else 1.0)
        T = "card"
        yb = 250
        step = max(0, min(4, int(a * 4 + 0.5)))
        if step:
            c.create_image(0, yb, image=self.band_img(step), anchor="nw", tags=T)
        wline = 150 * ease(min(1.0, t / 0.9))
        c.create_line(W / 2 - wline, yb + 20, W / 2 + wline, yb + 20, fill=blend("#000000", GOLD, a),
                      tags=T)
        c.create_line(W / 2 - wline, yb + 124, W / 2 + wline, yb + 124,
                      fill=blend("#000000", GOLD, a), tags=T)
        c.create_text(W / 2, yb + 42, text=spaced("Level %d  ·  %s" % (self.level + 1, self.cfg["manor"])),
                      fill=blend("#000000", GOLD, a), font=(SANS, 9, "bold"), tags=T)
        c.create_text(W / 2, yb + 76, text=self.cfg["name"], fill=blend("#000000", IVORY, a),
                      font=(SERIF, 30), tags=T)
        c.create_text(W / 2, yb + 106, text="%s  ·  %s on the clock  ·  %d hint%s  ·  the %s guards the board" %
                      (DIFF_INFO[self.cfg["diff"]]["label"], fmt_time(self.room_time), self.cfg["hints"],
                       "" if self.cfg["hints"] == 1 else "s",
                       self.chess.piece), fill=blend("#000000", MUTED, a), font=(SANS, 10), tags=T)

    def band_img(self, step):
        s = self.canvas.s
        key = ("band", step, round(s, 4))
        if key not in self.ui_imgs:
            wp, hp = int(W * s), int(144 * s)
            rows = []
            for y in range(hp):
                v = abs(2 * (y + 0.5) / hp - 1)
                a = (1 - v ** 3) * 0.62 * step / 4
                row = bytearray()
                for x in range(0, wp, 8):
                    u = abs(2 * (x + 4) / wp - 1)
                    aa = int(255 * a * (1 - u ** 4))
                    row += bytes((4, 4, 6, aa)) * min(8, wp - x)
                rows.append(bytes(row))
            self.ui_imgs[key] = to_photo(png_bytes(wp, hp, rows, alpha=True))
        return self.ui_imgs[key]

    def draw_toast(self):
        c = self.canvas
        c.delete("toast")
        d = self.toast_data
        if not d:
            return
        t = time.time() - d["t0"]
        if t < 0:
            return
        if t > d["secs"] + 0.4:
            self.toast_data = None
            return
        y_off = (1 - ease(t / 0.35)) * 50 if t < 0.35 else (ease((t - d["secs"]) / 0.4) * 70
                                                                  if t > d["secs"] else 0)
        T = "toast"
        body = d["body"]
        width = 440 if body and len(body) > 60 else 340
        per_line = (width - 86) / 7.4
        lines = 0 if not body else int(math.ceil(len(body) / per_line))
        h = max(52, 46 + lines * 17)
        x1 = 920
        x0 = x1 - width
        y1 = H - 20 + y_off
        y0 = y1 - h
        style = {"good": "good", "bad": "danger"}.get(d["kind"], "toast")
        self.glass(x0, y0, x1, y1, 12, style, tag=T, shadow=True)
        accent = {"good": GOOD, "bad": BAD}.get(d["kind"], GOLD)
        c.create_oval(x0 + 9, y0 + h / 2 - 20, x0 + 49, y0 + h / 2 + 20, outline=accent, width=2, tags=T)
        glyph = {"good": "\u2713", "bad": "!"}.get(d["kind"], "i")
        c.create_text(x0 + 29, y0 + h / 2, text=glyph, fill=accent,
                      font=(SERIF if glyph == "i" else SANS, 15, "bold"), tags=T)
        x0 += 34
        c.create_text(x0 + 28, y0 + 19, text=d["title"], anchor="w", fill=IVORY,
                      font=(SANS, 11, "bold"), tags=T)
        if body:
            c.create_text(x0 + 28, y0 + 32, text=body, anchor="nw", fill=MUTED, width=width - 84,
                          font=(SANS, 10), tags=T)

    def mx(self, x):
        return W - x if self.mirror else x

    def mbox(self, box):
        x0, y0, x1, y1 = box
        return (W - x1, y0, W - x0, y1) if self.mirror else box

    def lit(self, color, x, y, gain=1.0):
        L = light_at(self.lights, self.ambient, x, y)
        c = rgb(color)
        v = (1 - 0.55 * 0.55 * abs(2 * x / W - 1) ** 2.4) * (1 - 0.55 * 0.75 * abs(2 * y / H - 1) ** 2.6)
        v *= gain
        return "#%02x%02x%02x" % (TONE_R[min(1399, int(c[0] * L[0] * v) + 100)],
                                  TONE_G[min(1399, int(c[1] * L[1] * v) + 100)],
                                  TONE_B[min(1399, int(c[2] * L[2] * v) + 100)])

    def draw_room(self):
        c = self.canvas
        self.draw_room_painting()
        self.draw_room_books()
        self.draw_room_chess()
        self.draw_room_safe()
        for name, slot in PUZZLE_SLOT.items():
            if self.found[slot]:
                x0, y0, x1, y1 = self.mbox(HOTSPOTS[name][0])
                cx, cy = x1 - 6, y0 + 8
                c.create_oval(cx - 11, cy - 11, cx + 11, cy + 11, fill="#16301f", outline=GOOD, width=1.5)
                c.create_line(cx - 5, cy, cx - 1.5, cy + 4, cx + 5.5, cy - 4.5, fill=GOOD, width=2.2,
                              capstyle="round", joinstyle="round")
        if all(self.found) and not self.escape:
            x0, y0, x1, y1 = self.mbox(HOTSPOTS["door"][0])
            c.create_text((x0 + x1) / 2, y0 - 2, text=spaced("Enter the code"), fill=GOLD_HI,
                          font=(SANS, 8, "bold"))

    def room_x(self, x):
        return W - x if self.mirror else x

    def draw_room_painting(self):
        c = self.canvas
        p = self.map
        x0, y0, x1, y1 = self.mbox(PAINT_CANVAS)
        cw, ch = (x1 - x0) / p.cols, (y1 - y0) / p.rows
        cxm, cym = (PAINT_CANVAS[0] + PAINT_CANVAS[2]) / 2, (PAINT_CANVAS[1] + PAINT_CANVAS[3]) / 2
        cache = {}
        for (r, col), g in p.cells.items():
            base = PAINT[p.colors.get(g)]
            if base not in cache:
                cache[base] = self.lit(base, cxm, cym)
            x, y = x0 + col * cw, y0 + r * ch
            c.create_rectangle(x, y, x + cw + 0.4, y + ch + 0.4, fill=cache[base], outline="")
        edge = self.lit("#2a2018", cxm, cym)
        for (r, col), g in p.cells.items():
            x, y = x0 + col * cw, y0 + r * ch
            if p.cells.get((r, col + 1), g) != g:
                c.create_line(x + cw, y, x + cw, y + ch, fill=edge, width=1.2)
            if p.cells.get((r + 1, col), g) != g:
                c.create_line(x, y + ch, x + cw, y + ch, fill=edge, width=1.2)
        sheen = self.lit("#fff4dc", cxm, cym, 0.25)
        c.create_line(x0 + 6, y0 + 4, x0 + 40, y0 + 4, fill=sheen)

    def draw_room_books(self):
        c = self.canvas
        order = self.books.order
        n = len(order)
        sx0, sy0, sx1, sy1 = self.mbox(PUZZLE_SHELF)
        bw = min(15.0, (sx1 - sx0 - 8 - (n - 1) * 2.0) / n)
        x = sx0 + 6
        for name in order:
            h = BOOK_HEIGHTS[name] * 0.21
            col = BOOKS[name]
            mid = (self.room_x(x + bw / 2), sy1 - h / 2)
            for a, b, f in ((0.0, 0.25, 0.55), (0.25, 0.7, 1.0), (0.7, 1.0, 0.72)):
                c.create_rectangle(x + a * bw, sy1 - h, x + b * bw, sy1,
                                   fill=self.lit(blend("#000000", col, f), *mid), outline="")
            gold = self.lit("#c49a4a", *mid)
            for yy in (sy1 - h + 5, sy1 - 7):
                c.create_line(x + 1, yy, x + bw - 1, yy, fill=gold, width=1.4)
            x += bw + 2

    def board_quads(self):
        n = self.chess.N
        a, b, cc, d = BOARD
        if self.mirror:
            a, b, cc, d = (W - b[0], b[1]), (W - a[0], a[1]), (W - d[0], d[1]), (W - cc[0], cc[1])

        def pt(u, v):
            top = (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            bot = (d[0] + (cc[0] - d[0]) * u, d[1] + (cc[1] - d[1]) * u)
            return (top[0] + (bot[0] - top[0]) * v, top[1] + (bot[1] - top[1]) * v)
        return {(r, k): [pt(k / n, r / n), pt((k + 1) / n, r / n), pt((k + 1) / n, (r + 1) / n),
                         pt(k / n, (r + 1) / n)] for r in range(n) for k in range(n)}

    def draw_room_chess(self):
        c = self.canvas
        q = self.chess
        quads = self.board_quads()
        ivory = self.lit("#efe6d2", 200, 490)
        gold = self.lit("#e0b860", 200, 490)
        shadow = self.lit("#100a06", 200, 490)
        cracked = self.lit("#2a2420", 200, 490)
        for (r, col) in q.blocked:
            pts = quads[(r, col)]
            c.create_polygon(*[v for p in pts for v in p], fill=cracked, outline="")
        for (r, col) in sorted(q.pieces):
            pts = quads[(r, col)]
            cx = sum(p[0] for p in pts) / 4
            cy = sum(p[1] for p in pts) / 4
            size = (11 + 3 * r / max(1, q.N - 1)) * 4.0 / q.N + 2
            c.create_text(cx + 1, cy - 4, text=q.symbol, fill=shadow, font=(SANS, int(size)))
            c.create_text(cx, cy - 6, text=q.symbol,
                          fill=gold if (r, col) in q.given_squares else ivory, font=(SANS, int(size)))

    def draw_room_safe(self):
        if not self.safe.opened:
            return
        c = self.canvas
        x0, y0, x1, y1 = SAFE_FRONT
        mid = ((x0 + x1) / 2, (y0 + y1) / 2)
        inner = self.mbox((x0 + 10, y0 + 10, x1 - 10, y1 - 10))
        c.create_rectangle(*inner, fill="#0a0a0a", outline="")
        c.create_rectangle(inner[0] + 26, inner[3] - 40, inner[2] - 26, inner[3] - 8,
                           fill=self.lit("#d8c8a4", *mid), outline="")
        door = [(x0 + 10, y0 + 8), (x0 - 44, y0 - 6), (x0 - 44, y1 + 14), (x0 + 10, y1 - 6)]
        if self.mirror:
            door = [(W - px, py) for px, py in door]
        c.create_polygon(*[v for p in door for v in p], fill=self.lit("#4a5452", *mid),
                         outline=self.lit("#202624", *mid))

    def draw_anim(self, dt):
        c = self.canvas
        c.delete("anim")
        now = time.time()
        if self.scene == "room" and not self.paused:
            self.draw_fire(now)
            self.draw_clock(now)
            if self.sky in ("rain", "overcast"):
                self.draw_rain(now, dt)
            self.draw_dust(now, dt)
            if self.escape:
                if self.escape["t0"] is None and self.fade is None:
                    self.escape["t0"] = now
                self.draw_escape(now)
            elif self.pulse_until > now and self.card_t0 is None and self.fade is None:
                self.draw_hotspot_pulse(now)
        elif self.scene == "loading" or (self.scene in IN_GAME and self.bg_key is None):
            self.draw_spinner(now)
        elif self.scene in ("menu", "name", "help", "leaderboard", "cleared", "gameover", "victory",
                            "difficulty"):
            self.draw_motes(now, dt)
        self.draw_fx(now)
        self.apply_enter(now)

    def sprite(self, name):
        src = getattr(self, "flame_key", None) if "flame" in name else getattr(self, "sprite_key", None)
        key = ("sprite", name, src)
        img = self.ui_imgs.get(key)
        if img is not None:
            return img
        res = self.renders.result(src)
        if not res or name not in res:
            return None
        self.ui_imgs[key] = img = to_photo(res[name])
        return img

    def flicker(self, now, seed=0.0):
        return (0.55 + 0.25 * math.sin(now * 7.3 + seed) + 0.15 * math.sin(now * 13.1 + seed * 2)
                + 0.08 * math.sin(now * 23.7 + seed * 3))

    def draw_fire(self, now):
        c = self.canvas
        T = "anim"
        f = self.flicker(now)
        if not self.day:
            lvl = max(0, min(4, int((f - 0.25) / 0.65 * 5)))
            light = self.sprite("firelight%d" % lvl)
            if light:
                c.create_image(self.mx(510), 395, image=light, anchor="center", tags=T)
        img = self.sprite("fire%d" % (0 if f < 0.45 else (1 if f < 0.7 else 2)))
        if img:
            c.create_image(self.mx(510), 408, image=img, anchor="center", tags=T)
        frame = self.sprite("%sflame%d" % ("d" if self.day else "", int(now * 14) % FLAME_FRAMES))
        if frame:
            c.create_image(self.mx(510), 425 + FLAME_BASE, image=frame, anchor="s", tags=T)
        else:
            base = 425
            fscale = 0.62 if self.day else 1.0
            for i, (dx, hmax, w) in enumerate(FLAMES):
                n = self.flicker(now * 1.3, i * 1.9)
                h = hmax * (0.7 + 0.45 * n) * fscale
                sway = 3.5 * math.sin(now * 4.1 + i * 1.7) + 2 * math.sin(now * 9.3 + i)
                for scale, col in ((1.0, "#b8360c"), (0.78, "#ee7a1c"), (0.5, "#ffc550"), (0.26, "#fff0b8")):
                    hh, ww = h * scale, w * (0.55 + 0.45 * scale)
                    x = 510 + dx
                    pts = [(x - ww, base), (x - ww * 0.9, base - hh * 0.35), (x + sway * scale - ww * 0.25,
                           base - hh * 0.8), (x + sway * 1.3, base - hh), (x + sway * scale + ww * 0.3,
                           base - hh * 0.75), (x + ww * 0.85, base - hh * 0.3), (x + ww, base)]
                    c.create_polygon(*[v for p in pts for v in (self.mx(p[0]), p[1])], fill=col,
                                     outline="", smooth=True, tags=T)
        for i in range(8):
            ph = (now * (0.42 + 0.05 * (i % 3)) + i * 0.29) % 1.0
            sx = 510 + (i * 11 % 60 - 30) * (0.5 + 0.5 * ph) + 7 * math.sin(now * 1.7 + i * 2.1) * ph
            sy = 418 - ph * 88
            if sy > FIRE_OPEN[1] + 6:
                e = self.sprite("ember%d" % max(0, min(3, int((1 - ph) * 4))))
                if e:
                    c.create_image(self.mx(sx), sy, image=e, anchor="center", tags=T)
        cimg = self.sprite("candle")
        for i, (sx, sy) in enumerate(SCONCES if not self.day else ()):
            n = self.flicker(now * 1.7, 5 + i * 3)
            fh = 8 + 3 * n
            sw = 1.2 * math.sin(now * 5 + i)
            X = self.mx(sx)
            if cimg:
                c.create_image(X, sy - 22, image=cimg, anchor="center", tags=T)
            for scale, col in ((1.0, "#f09a38"), (0.62, "#ffe39a")):
                hh, ww = fh * scale, 3.2 * scale
                c.create_polygon(X - ww, sy - 16, X - ww * 0.8, sy - 16 - hh * 0.5, X + sw, sy - 16 - hh,
                                 X + ww * 0.8, sy - 16 - hh * 0.5, X + ww, sy - 16, fill=col,
                                 outline="", smooth=True, tags=T)
        led = "led_green" if all(self.found) else "led_red"
        limg = self.sprite(led)
        kx = self.mx((KEYPAD[0] + KEYPAD[2]) / 2)
        if limg:
            c.create_image(kx, KEYPAD[1] + 9, image=limg, anchor="center", tags=T)
        c.create_oval(kx - 2.6, KEYPAD[1] + 6.4, kx + 2.6, KEYPAD[1] + 11.6,
                      fill="#5cff8a" if all(self.found) else "#ff4a36", outline="", tags=T)

    def draw_clock(self, now):
        c = self.canvas
        T = "anim"
        cx, cy, r = CLOCK_FACE
        X = self.mx(cx)
        rem = self.remaining()
        dark = self.lit("#1a120c", cx, cy)
        for length, frac, width in ((10, (rem / 3600.0) % 1.0, 2.4), (15, (rem / 60.0) % 1.0, 1.4)):
            a = 2 * math.pi * frac
            c.create_line(X, cy, X + (length * math.sin(a) if not self.mirror else -length * math.sin(a)),
                          cy - length * math.cos(a), fill=dark, width=width, capstyle="round", tags=T)
        c.create_oval(X - 1.6, cy - 1.6, X + 1.6, cy + 1.6, fill=dark, outline="", tags=T)
        px0, py0, px1, py1 = PENDULUM_WIN
        pvx, pvy = (px0 + px1) / 2, py0 + 4
        ang = 0.20 * math.sin(now * math.pi)
        L = 112
        bx, by = pvx + L * math.sin(ang), pvy + L * math.cos(ang)
        brass = self.lit("#c49a4a", pvx, pvy + 70)
        brass_d = self.lit("#6a4c1c", pvx, pvy + 70)
        c.create_line(self.mx(pvx), pvy, self.mx(bx), by, fill=brass_d, width=1.6, tags=T)
        c.create_oval(self.mx(bx) - 9, by - 9, self.mx(bx) + 9, by + 9, fill=brass_d, outline="", tags=T)
        c.create_oval(self.mx(bx) - 7, by - 8, self.mx(bx) + 5, by + 4, fill=brass, outline="", tags=T)
        c.create_oval(self.mx(bx) - 4, by - 6, self.mx(bx), by - 2, fill=self.lit("#fff0c0", pvx, pvy + 70),
                      outline="", tags=T)

    def draw_rain(self, now, dt):
        c = self.canvas
        T = "anim"
        x0, y0, x1, y1 = WINDOW
        gx0, gy0, gx1, gy1 = x0 + 12, y0 + 70, x1 - 12, y1 - 12
        for d in self.rain:
            d[1] += dt * 1.8
            if d[1] > 1:
                d[1] -= 1
                d[0] = self.rnd.random()
            x = gx0 + d[0] * (gx1 - gx0)
            y = gy0 + d[1] * (gy1 - gy0)
            c.create_line(self.mx(x), y, self.mx(x - 2), y + 9, fill="#6c7c92", tags=T)
        if now > self.next_lightning and not self.day:
            self.next_lightning = now + random.uniform(9, 22)
            self.flash_until = now + 0.12
            self.flash2 = now + 0.28
        flashing = now < self.flash_until or (getattr(self, "flash2", 0) - 0.06 < now < getattr(self, "flash2", 0))
        if flashing:
            img = self.sprite("window")
            if img:
                c.create_image(self.mx((x0 + x1) / 2), (y0 + y1) / 2, image=img, anchor="center", tags=T)
            pts = arch(x0 + 10, y0 + 12, x1 - 10, y1 - 10, 12)
            c.create_polygon(*[v for p in pts for v in (self.mx(p[0]), p[1])], fill="#c8d4f0",
                             outline="", tags=T)

    def draw_dust(self, now, dt):
        c = self.canvas
        T = "anim"
        kind = "mote_c" if (not self.day and self.sky in ("moon", "fog", "rain")) else "mote_w"
        for d in self.dust:
            d[1] += dt * 0.012 * d[2]
            d[0] += dt * 0.01 * math.sin(now * 0.4 + d[3])
            if d[1] > 1:
                d[1] -= 1
            u, v = d[0] % 1.0, d[1]
            y = 300 + v * 320
            xl = 100 + (440 - 100) * (y - 292) / 348 * 0.2 + (150 - 100) * (y - 292) / 348
            xr = 196 + (440 - 196) * (y - 292) / 348
            x = xl + u * (xr - xl)
            tw = 0.5 + 0.5 * math.sin(now * 1.3 + d[3] * 3)
            img = self.sprite("%s%d" % (kind, max(0, min(3, int(tw * 3.99 * (0.5 + 0.5 * d[2]))))))
            if img:
                c.create_image(self.mx(x), y, image=img, anchor="center", tags=T)

    def draw_hotspot_pulse(self, now):
        a = 0.5 + 0.5 * math.sin(now * 4)
        col = blend("#3a2f18", GOLD, a)
        for name, (box, _) in HOTSPOTS.items():
            if not self.found[PUZZLE_SLOT[name]] if name in PUZZLE_SLOT else True:
                self.brackets(self.mbox(box), col, "anim", 10)

    def brackets(self, box, col, tag, L=14):
        c = self.canvas
        x0, y0, x1, y1 = box
        for (x, y, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            c.create_line(x + dx * L, y, x, y, x, y + dy * L, fill=col, width=2, capstyle="round",
                          tags=tag)

    def draw_spinner(self, now):
        c = self.canvas
        T = "anim"
        a = (now * 300) % 360
        c.create_oval(W / 2 - 22, 330 - 22, W / 2 + 22, 330 + 22, outline="#26241f", width=3, tags=T)
        c.create_arc(W / 2 - 22, 330 - 22, W / 2 + 22, 330 + 22, start=-a, extent=100, style="arc",
                     outline=GOLD, width=3, tags=T)

    def draw_motes(self, now, dt):
        c = self.canvas
        T = "anim"
        for m in self.motes:
            m[1] -= dt * m[3]
            m[0] += dt * 3 * math.sin(now * 0.3 + m[4])
            if m[1] < -10:
                m[1] = H + 10
                m[0] = self.rnd.uniform(0, W)
            tw = 0.5 + 0.5 * math.sin(now * 0.8 + m[4] * 2)
            img = self.sprite("mote_w%d" % max(0, min(3, int(tw * m[2] / 3.2 * 4))))
            if img:
                c.create_image(m[0], m[1], image=img, anchor="center", tags=T)

    def ripple(self, x, y):
        self.fx.append({"k": "ripple", "x": x, "y": y, "t0": time.time()})

    def draw_fx(self, now):
        c = self.canvas
        c.delete("fx")
        T = "fx"
        keep = []
        in_game = self.scene in IN_GAME
        for e in self.fx:
            t = now - e["t0"]
            if t < 0:
                keep.append(e)
                continue
            if e["k"] == "ripple":
                if t > 0.55:
                    continue
                u = t / 0.55
                for lag, grow in ((0.0, 30), (0.12, 18)):
                    v = max(0.0, (t - lag) / 0.55)
                    if 0 < v < 1:
                        r = 5 + grow * ease(v)
                        c.create_oval(e["x"] - r, e["y"] - r, e["x"] + r, e["y"] + r,
                                      outline=blend(GOLD_HI, "#3a3226", v), width=max(0.6, 2.2 * (1 - v)), tags=T)
                keep.append(e)
            elif e["k"] == "fly":
                if not in_game:
                    self.slot_shown[e["slot"]] = True
                    continue
                dur = 0.95
                u = min(1.0, t / dur)
                k = ease(u)
                tx, ty = 700 + e["slot"] * 32 + 13.5, 37
                cx, cy = (e["x"] + tx) / 2 + 70, (e["y"] + ty) / 2 + 50
                def at(q):
                    a, b, d = (1 - q) ** 2, 2 * q * (1 - q), q * q
                    return a * e["x"] + b * cx + d * tx, a * e["y"] + b * cy + d * ty
                for j in range(1, 6):
                    q = max(0.0, k - j * 0.045)
                    px, py = at(q)
                    img = self.sprite("ember%d" % max(0, 3 - j // 2))
                    if img:
                        c.create_image(px, py, image=img, anchor="center", tags=T)
                px, py = at(k)
                glow = self.sprite("burst")
                if glow:
                    c.create_image(px, py, image=glow, anchor="center", tags=T)
                c.create_text(px, py, text=str(self.code[e["slot"]]), fill="#fff6dc",
                              font=(SERIF, int(30 - 14 * k), "bold"), tags=T)
                if u >= 1:
                    self.slot_shown[e["slot"]] = True
                    keep.append({"k": "pop", "slot": e["slot"], "t0": now})
                    self.ripple(tx, ty)
                else:
                    keep.append(e)
            elif e["k"] == "pop":
                if t < 0.6:
                    keep.append(e)
        self.fx = keep

    def apply_enter(self, now):
        target = 0.0
        if self.enter_t0 is not None and self.scene not in ("room", "loading"):
            t = (now - self.enter_t0) / 0.5
            target = 0.0 if t >= 1 else 26.0 * (1 - ease(max(0.0, t)))
            if t >= 1:
                self.enter_t0 = None
        if abs(target - self.enter_off) > 0.01:
            self.canvas.move("scene", 0, target - self.enter_off)
            self.enter_off = target

    def draw_escape(self, now):
        esc = self.escape
        t = (now - esc["t0"]) if esc["t0"] is not None else 0.0
        c = self.canvas
        T = "anim"
        x0, y0, x1, y1 = DOOR
        p = ease(max(0.0, min(1.0, (t - 0.15) / 1.3)))
        th = p * 1.3
        cxl, cyl = (x0 + x1) / 2, (y0 + y1) / 2
        X = self.mx
        hole = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        c.create_polygon(*[v for q in hole for v in (X(q[0]), q[1])],
                         fill=blend("#120c08", "#ffe2b4", min(1.0, p * 1.7)), outline="", tags=T)
        inner = [(x0 + 14, y0 + 12), (x1 - 14, y0 + 12), (x1 - 8, y1), (x0 + 8, y1)]
        c.create_polygon(*[v for q in inner for v in (X(q[0]), q[1])],
                         fill=blend("#120c08", "#fff8ec", min(1.0, p * 2.0)), outline="", tags=T)
        if p > 0.04:
            lvl = max(0, min(3, int(p * 4)))
            for name, y in (("doorlight%d", cyl), ("spill%d", y1 + 40)):
                img = self.sprite(name % lvl)
                if img:
                    c.create_image(X(cxl), y, image=img, anchor="center", tags=T)
        xe = x0 + (x1 - x0) * math.cos(th)
        dy = 24 * math.sin(th)
        quad = [(x0, y0), (xe, y0 - dy * 0.45), (xe, y1 + dy * 0.55), (x0, y1)]

        def Q(u, v):
            top = (quad[0][0] + (quad[1][0] - quad[0][0]) * u, quad[0][1] + (quad[1][1] - quad[0][1]) * u)
            bot = (quad[3][0] + (quad[2][0] - quad[3][0]) * u, quad[3][1] + (quad[2][1] - quad[3][1]) * u)
            return X(top[0] + (bot[0] - top[0]) * v), top[1] + (bot[1] - top[1]) * v
        wood = ROOM_THEMES[self.cfg["theme"]]["wood"]
        dark = 0.5 * math.sin(th)
        face = blend(self.lit(wood, cxl, cyl, 0.95), "#000000", dark)
        c.create_polygon(*[v for u, w in ((0, 0), (1, 0), (1, 1), (0, 1)) for v in Q(u, w)],
                         fill=face, outline=blend(face, "#000000", 0.4), tags=T)
        inset = blend(face, "#000000", 0.28)
        rim = blend(face, "#ffe0b0", 0.10 * (1 - dark))
        for u0, u1 in ((0.09, 0.47), (0.53, 0.91)):
            for v0, v1 in ((0.052, 0.32), (0.37, 0.64), (0.69, 0.95)):
                pts = [Q(u0, v0), Q(u1, v0), Q(u1, v1), Q(u0, v1)]
                c.create_polygon(*[v for q in pts for v in q], fill=inset, outline=rim, tags=T)
        kx, ky = Q(0.894, 0.536)
        kr = 2 + 5 * math.cos(th)
        c.create_oval(kx - kr, ky - kr, kx + kr, ky + kr, fill=self.lit("#c49a4a", cxl, cyl),
                      outline="", tags=T)

    def draw_emoji_face(self, x, y, r, ang, kind, tag):
        c = self.canvas
        ca, sa = math.cos(ang), math.sin(ang)
        rot = lambda dx, dy: (x + dx * ca - dy * sa, y + dx * sa + dy * ca)
        if kind == "gameover":
            c.create_oval(x - r, y - r + r * 0.08, x + r, y + r + r * 0.08, fill="#7a4a10", outline="", tags=tag)
            c.create_oval(x - r, y - r, x + r, y + r, fill="#f6c43a", outline="#c98c14", width=max(1, r / 16), tags=tag)
            c.create_oval(x - r * 0.7, y - r * 0.85, x + r * 0.2, y - r * 0.2, fill="#ffe28a", outline="", tags=tag)
            for ex in (-0.36, 0.36):
                for sgn in (1, -1):
                    p0, p1 = rot(r * (ex - 0.16), -r * (0.3 + 0.16 * sgn)), rot(r * (ex + 0.16), -r * (0.3 - 0.16 * sgn))
                    c.create_line(*p0, *p1, fill="#4a2a08", width=max(2, r / 7), capstyle="round", tags=tag)
            mx, my = rot(0, r * 0.38)
            c.create_oval(mx - r * 0.2, my - r * 0.24, mx + r * 0.2, my + r * 0.24, fill="#4a2a08", outline="", tags=tag)
            for dx, dy in ((-0.62, 0.16), (0.62, 0.16)):
                sx, sy = rot(r * dx * 1.35, r * dy)
                c.create_oval(sx - r * 0.09, sy - r * 0.12, sx + r * 0.09, sy + r * 0.12, fill="#8fd0ff", outline="", tags=tag)
        else:
            gold, dark = "#f2c14e", "#9a6a10"
            pts = [rot(-r * 0.8, -r * 0.8), rot(r * 0.8, -r * 0.8), rot(r * 0.55, r * 0.05), rot(r * 0.15, r * 0.3),
                   rot(-r * 0.15, r * 0.3), rot(-r * 0.55, r * 0.05)]
            c.create_polygon(*[v for p in pts for v in p], fill=gold, outline=dark, width=2, smooth=True, tags=tag)
            for side in (-1, 1):
                p0, p1, p2 = rot(side * r * 0.78, -r * 0.62), rot(side * r * 1.1, -r * 0.4), rot(side * r * 0.62, -r * 0.05)
                c.create_line(*p0, *p1, *p2, fill=gold, width=max(2, r / 8), smooth=True, tags=tag)
            s0, s1 = rot(0, r * 0.3), rot(0, r * 0.65)
            c.create_line(*s0, *s1, fill=gold, width=max(3, r / 5), tags=tag)
            b = [rot(-r * 0.45, r * 0.65), rot(r * 0.45, r * 0.65), rot(r * 0.5, r * 0.9), rot(-r * 0.5, r * 0.9)]
            c.create_polygon(*[v for p in b for v in p], fill=dark, outline="", tags=tag)

    def draw_emoji_rain(self, now):
        c = self.canvas
        c.delete("emoji")
        if self.scene not in ("gameover", "victory") or self.rain_t0 is None or self.fade is not None:
            return
        t = now - self.rain_t0
        kind = self.rain_kind
        k = min(1.0, t / 0.6)
        wob = 0.22 * math.sin(t * 4.2) if kind == "gameover" else 0.0
        by = 88 - 70 * (1 - ease(k)) + (4 * math.sin(t * 5) if kind == "victory" else 0)
        self.draw_emoji_face(W / 2, by, 26, wob, kind, "emoji")
        if t < 5.0:
            for i in range(22):
                st = (i * 0.137) % 1.6
                y = -30 + (t - st) * (170 + (i * 37) % 110)
                if t < st or y > H + 30:
                    continue
                x = (i * 97 + 40) % W + 12 * math.sin(t * 2 + i)
                size = 9 + (i * 7) % 9
                if kind == "gameover" and i % 3:
                    self.draw_emoji_face(x, y, size, 0.4 * math.sin(t * 3 + i), "gameover", "emoji")
                elif kind == "gameover":
                    c.create_text(x, y, text="\u231b", fill="#e8b04a", font=(SANS, int(size * 1.6)), tags="emoji")
                else:
                    col = ("#f2c14e", "#e5624c", "#79c487", "#6fa8ff")[i % 4]
                    c.create_rectangle(x - size * 0.4, y - size * 0.2, x + size * 0.4, y + size * 0.2, fill=col,
                                       outline="", tags="emoji")

    def puzzle_frame(self, name, number, puzzle=None, reset=None):
        c = self.canvas
        title, desc = self.scene_titles()[name]
        self.label(44, 88, "Puzzle %d of 4" % number if number else "The exit", GOLD, 8)
        c.create_text(44, 116, text=title, anchor="w", fill=IVORY, font=(SERIF, 25))
        c.create_text(44, 146, text=desc, anchor="nw", fill=MUTED, width=520, font=(SANS, 10))
        y0 = 580
        self.button(40, y0, 196, y0 + 38, "←  Back to room", self.back_to_room)
        if puzzle is not None:
            solved = self.found[PUZZLE_SLOT[name]]
            self.button(208, y0, 360, y0 + 38, "Hint", lambda: self.use_hint(puzzle, name),
                        enabled=self.hints_left > 0 and not solved,
                        sub="%d left in this room" % self.hints_left)
        if reset is not None:
            self.button(372, y0, 470, y0 + 38, "Reset", reset,
                        enabled=not self.found[PUZZLE_SLOT[name]])

    def side_panel(self, heading, items, marks=None, y0=92, y1=566, footer=None, icon=None):
        c = self.canvas
        x0, x1 = 600, 920
        self.glass(x0, y0, x1, y1, 16, "panel", shadow=True)
        if icon:
            c.create_text(x1 - 34, y0 + 32, text=icon, fill=GOLD, font=(SANS, 26))
        c.create_text(x0 + 24, y0 + 32, text=heading, anchor="w", fill=IVORY, font=(SERIF, 16))
        c.create_line(x0 + 24, y0 + 54, x1 - 24, y0 + 54, fill="#34322d")
        y = y0 + 70
        size = 10 if len(items) <= 7 else 9
        for i, line in enumerate(items):
            tx = x0 + 24
            if marks is not None:
                ok = marks[i]
                col = GOOD if ok else BAD
                c.create_oval(tx, y + 1, tx + 16, y + 17, outline=col, width=1.5)
                if ok:
                    c.create_line(tx + 4, y + 9, tx + 7, y + 12, tx + 12.5, y + 5.5, fill=col, width=2,
                                  capstyle="round", joinstyle="round")
                else:
                    c.create_line(tx + 5, y + 5, tx + 11, y + 13, fill=col, width=1.8, capstyle="round")
                    c.create_line(tx + 11, y + 5, tx + 5, y + 13, fill=col, width=1.8, capstyle="round")
                tx += 26
            item = c.create_text(tx, y, text=line, anchor="nw", fill=IVORY if marks is None else
                                 (IVORY if marks[i] else "#d9cfbf"), width=x1 - tx - 22,
                                 font=(SANS, size))
            bb = c.bbox(item)
            y = (bb[3] if bb else y + 18) + (11 if size == 10 else 8)
        if footer:
            c.create_line(x0 + 24, y1 - 58, x1 - 24, y1 - 58, fill="#34322d")
            c.create_text(x0 + 24, y1 - 32, text=footer, anchor="w", fill=MUTED, width=x1 - x0 - 48,
                          font=(SANS, 10))

    def solved_chip(self, cx, cy, slot):
        c = self.canvas
        self.glass(cx - 150, cy - 38, cx + 150, cy + 38, 38, "good", shadow=True)
        c.create_oval(cx - 128, cy - 18, cx - 92, cy + 18, outline=GOOD, width=2)
        c.create_line(cx - 119, cy, cx - 112, cy + 7, cx - 100, cy - 7, fill=GOOD, width=3,
                      capstyle="round", joinstyle="round")
        self.label(cx - 78, cy - 12, "Solved", GOOD, 8)
        c.create_text(cx - 78, cy + 10, text="Door code digit %d is %d" % (slot + 1, self.code[slot]),
                      anchor="w", fill=IVORY, font=(SANS, 12, "bold"))

    def draw_painting(self):
        p = self.map
        c = self.canvas
        self.puzzle_frame("painting", 1, p, self.reset_map)
        cs = min(54.0, 440.0 / p.cols, 320.0 / p.rows)
        mw, mh = cs * p.cols, cs * p.rows
        ox, oy = 305 - mw / 2, 382 - mh / 2
        fr = 26
        self.glass(ox - fr - 4, oy - fr - 2, ox + mw + fr + 4, oy + mh + fr + 8, 6, "shadow", border=False)
        bands = [("#2e2010", 0), ("#7a5820", 2), ("#b8923e", 5), ("#e8cc7c", 8), ("#c6a04c", 10),
                 ("#8a6624", 14), ("#d6b464", 17), ("#a07c34", 20), ("#3a2a12", 23)]
        for col, inset in bands:
            c.create_rectangle(ox - fr + inset, oy - fr + inset, ox + mw + fr - inset,
                               oy + mh + fr - inset, fill=col, outline="")
        conflicts = p.conflicts()
        for (r, col), g in p.cells.items():
            x, y = ox + col * cs, oy + r * cs
            base = PAINT[p.colors.get(g)]
            c.create_rectangle(x, y, x + cs + 0.5, y + cs + 0.5, fill=base, outline="")
            c.create_rectangle(x, y, x + cs + 0.5, y + cs * 0.45, fill=blend(base, "#ffffff", 0.05),
                               outline="")
        tex = self.canvas_texture(mw, mh)
        if tex is not None:
            c.create_image(ox, oy, image=tex, anchor="nw")
        for (r, col), g in p.cells.items():
            x, y = ox + col * cs, oy + r * cs
            for (dr, dc), line in (((-1, 0), (x, y, x + cs, y)), ((1, 0), (x, y + cs, x + cs, y + cs)),
                                   ((0, -1), (x, y, x, y + cs)), ((0, 1), (x + cs, y, x + cs, y + cs))):
                h = p.cells.get((r + dr, col + dc))
                if h == g:
                    continue
                bad = h is not None and (min(g, h), max(g, h)) in conflicts
                c.create_line(*line, fill="#ff5a48" if bad else "#1e1712", width=3.2 if bad else 1.8,
                              capstyle="projecting")
        fs = 12 if cs >= 44 else 10
        for g, (r, col) in p.label_cell.items():
            x, y = ox + col * cs + cs / 2, oy + r * cs + cs / 2
            if g in p.givens:
                rr = min(12, cs * 0.28)
                c.create_oval(x - rr + 1, y - rr + 2, x + rr + 1, y + rr + 2, fill="#140e08", outline="")
                c.create_oval(x - rr, y - rr, x + rr, y + rr, fill="#b8923e", outline="#6a4c1c")
                c.create_oval(x - rr * 0.6, y - rr * 0.7, x + rr * 0.1, y - rr * 0.1, fill="#f0d890",
                              outline="")
                c.create_text(x, y + 1, text=g, fill=INK, font=(SERIF, fs - 1, "bold"))
            else:
                filled = g in p.colors
                c.create_text(x, y, text=g, fill="#f4ecdc" if filled else "#6a6050",
                              font=(SERIF, fs))
        self.map_geom = (ox, oy, cs)
        items = ["Click a region to cycle crimson → sage → prussian blue → bare canvas.",
                 "Neighbouring regions may never share a colour; clashing borders glow red.",
                 "%d region%s pinned in brass. Everything else must be deduced." %
                 (len(p.givens), " is" if len(p.givens) == 1 else "s are")]
        self.side_panel("The artist's note", items,
                        footer="Coloured %d / %d   ·   Clashes %d" % (len(p.colors), len(p.regions),
                                                                           len(conflicts)))
        for i, key in enumerate(("red", "green", "blue")):
            x = 624 + i * 96
            c.create_rectangle(x, 300, x + 18, 318, fill=PAINT[key], outline="#1e1712")
            c.create_text(x + 26, 309, text=PAINT_NAMES[key].split()[0].capitalize(), anchor="w",
                          fill=MUTED, font=(SANS, 9))
        if self.found[0]:
            self.solved_chip(305, oy + mh / 2, 0)

    def canvas_texture(self, mw, mh):
        base = None
        if base is None:
            return None
        s = self.canvas.s
        wp, hp = int(mw * s), int(mh * s)
        key = ("weave_crop", wp, hp, round(s, 4))
        if key not in self.ui_imgs:
            img = tk.PhotoImage(width=wp, height=hp)
            self.root.tk.call(img, "copy", base, "-from", 0, 0, min(wp, base.width()),
                              min(hp, base.height()))
            self.ui_imgs[key] = img
        return self.ui_imgs[key]

    def reset_map(self):
        if not self.found[0]:
            self.map.reset()
            self.toast("Painting reset", "Back to the pinned regions only.", "info", 3)
        self.draw()

    def click_painting(self, x, y):
        if self.found[0]:
            return
        ox, oy, cs = self.map_geom
        cell = (int((y - oy) // cs), int((x - ox) // cs))
        if y < oy or x < ox or cell not in self.map.cells:
            return
        region = self.map.cells[cell]
        if region in self.map.givens:
            self.sfx.play("wrong")
            self.toast("Region %s is pinned" % region, "Brass-pinned regions cannot change.", "info", 3)
        else:
            self.sfx.play("paint")
            self.map.cycle(region)
        if self.map.solved():
            self.mark_found("painting")
        self.draw()

    def draw_chess(self):
        q = self.chess
        c = self.canvas
        self.puzzle_frame("chess", 2, q, self.reset_chess)
        n = q.N
        cs = min(76.0, 330.0 / n)
        ox, oy = 305 - n * cs / 2, 368 - n * cs / 2
        self.glass(ox - 26, oy - 22, ox + n * cs + 30, oy + n * cs + 34, 8, "shadow", border=False)
        for col, inset in (("#241408", 0), ("#5a3620", 3), ("#7a4c2c", 7), ("#4a2c18", 13),
                           ("#c9a04c", 17), ("#2a180c", 19)):
            c.create_rectangle(ox - 22 + inset, oy - 22 + inset, ox + n * cs + 22 - inset,
                               oy + n * cs + 22 - inset, fill=col, outline="")
        attacked = q.attacked()
        rnd = random.Random(7)
        for r in range(n):
            for k in range(n):
                x, y = ox + k * cs, oy + r * cs
                if (r, k) in q.blocked:
                    c.create_rectangle(x, y, x + cs, y + cs, fill="#27211c", outline="")
                    pts = [(x + cs * 0.18, y + cs * 0.08), (x + cs * 0.42, y + cs * 0.44),
                           (x + cs * 0.3, y + cs * 0.7), (x + cs * 0.56, y + cs * 0.94)]
                    c.create_line(*[v for p in pts for v in p], fill="#0c0a08", width=2.5)
                    c.create_line(x + cs * 0.42, y + cs * 0.44, x + cs * 0.86, y + cs * 0.3,
                                  fill="#0c0a08", width=2)
                    c.create_line(*[v + 1 for p in pts for v in p], fill="#4a4038", width=1)
                    continue
                light = (r + k) % 2 == 0
                a, b = ("#dcc49a", "#cdb282") if light else ("#704a2c", "#5e3c22")
                c.create_rectangle(x, y, x + cs, y + cs, fill=a, outline="")
                c.create_rectangle(x, y + cs * 0.55, x + cs, y + cs, fill=b, outline="")
                for _ in range(3):
                    gy = y + rnd.uniform(4, cs - 4)
                    c.create_line(x + 2, gy, x + cs - 2, gy + rnd.uniform(-3, 3),
                                  fill=blend(b, "#000000", 0.12), width=1)
        for i in range(n):
            c.create_text(ox - 34, oy + i * cs + cs / 2, text=str(n - i), fill=MUTED, font=(SANS, 10))
            c.create_text(ox + i * cs + cs / 2, oy + n * cs + 36, text="abcdefgh"[i], fill=MUTED,
                          font=(SANS, 10))
        for r, k in q.pieces:
            x, y = ox + k * cs + cs / 2, oy + r * cs + cs / 2
            if (r, k) in attacked:
                for rr, colr in ((cs * 0.46, "#5a1a12"), (cs * 0.4, "#8a2a1a")):
                    c.create_oval(x - rr, y - rr, x + rr, y + rr, outline=colr, width=3)
            if (r, k) in q.given_squares:
                rg = cs * 0.43
                c.create_oval(x - rg, y - rg, x + rg, y + rg, outline="#c9a04c", width=2)
            fs = int(40 * cs / 76)
            c.create_text(x + 3, y + 5, text=q.symbol, fill="#140c06", font=(SANS, fs))
            col = "#ff9a86" if (r, k) in attacked else ("#e6c270" if (r, k) in q.given_squares
                                                        else "#f2eadb")
            c.create_text(x, y + 1, text=q.symbol, fill=col, font=(SANS, fs))
        self.chess_geom = (ox, oy, cs)
        piece = q.piece
        items = [PIECES[piece]["rule"],
                 "Exactly one %s in every row and every column." % piece,
                 "Cracked squares can't hold a piece. Gold-ringed %ss are fixed." % piece,
                 "Click a square to place or lift a %s." % piece]
        items.insert(0, "Board: %d \u00d7 %d \u2014 it grows as the levels rise." % (n, n))
        self.side_panel("The %s" % piece.capitalize(), items, icon=q.symbol,
                        footer="On the board %d / %d   ·   Clashing %d" %
                        (len(q.pieces), n, len(attacked)))
        if self.found[1]:
            self.solved_chip(305, 368, 1)

    def reset_chess(self):
        if not self.found[1]:
            self.chess.reset()
        self.draw()

    def click_chess(self, x, y):
        if self.found[1]:
            return
        ox, oy, cs = self.chess_geom
        n = self.chess.N
        if not (ox <= x < ox + n * cs and oy <= y < oy + n * cs):
            return
        r, k = int((y - oy) // cs), int((x - ox) // cs)
        if (r, k) in self.chess.given_squares:
            self.toast("That %s is fixed" % self.chess.piece, None, "info", 2.5)
        elif (r, k) in self.chess.blocked:
            self.sfx.play("wrong")
            self.toast("Cracked square", "Nothing can stand there.", "info", 2.5)
        else:
            self.sfx.play("place")
            self.chess.toggle(r, k)
        if self.chess.solved():
            self.mark_found("chess")
        self.draw()

    BOOK_BASE = 512

    def book_layout(self):
        n = len(self.books.order)
        gap = 10 if n <= 6 else 7
        w = min(64.0, (470 - (n - 1) * gap) / n)
        x0 = 305 - (n * w + (n - 1) * gap) / 2
        return x0, w, gap

    def draw_books(self):
        b = self.books
        c = self.canvas
        self.puzzle_frame("books", 3, b, self.reset_books)
        self.glass(34, 188, 578, 560, 8, "shadow", border=False)
        for i, col in enumerate(("#1c120b", "#241810", "#2a1c12", "#2e1f14", "#2a1c12")):
            c.create_rectangle(40, 190 + i * 66, 572, 190 + (i + 1) * 66, fill=col, outline="")
        for x in range(60, 572, 64):
            c.create_line(x, 192, x + 6, self.BOOK_BASE - 2, fill="#1a110a")
        c.create_rectangle(40, 190, 56, 556, fill="#3a2616", outline="")
        c.create_rectangle(556, 190, 572, 556, fill="#2c1c10", outline="")
        c.create_rectangle(40, self.BOOK_BASE, 572, self.BOOK_BASE + 16, fill="#6a4426", outline="")
        c.create_rectangle(40, self.BOOK_BASE, 572, self.BOOK_BASE + 3, fill="#9a6a3c", outline="")
        c.create_rectangle(40, self.BOOK_BASE + 16, 572, 556, fill="#1e140c", outline="")
        x0, bw, gap = self.book_layout()
        big = bw >= 52
        for i, name in enumerate(b.order):
            x = x0 + i * (bw + gap)
            lift = 24 if b.selected == i else 0
            top, bottom = self.BOOK_BASE - BOOK_HEIGHTS[name] - lift, self.BOOK_BASE - lift
            col = BOOKS[name]
            c.create_rectangle(x + 5, top + 6, x + bw + 5, bottom + (4 if lift else 0), fill="#0a0604",
                               outline="")
            for a, bb, f in ((0.0, 0.12, 0.45), (0.12, 0.3, 0.8), (0.3, 0.62, 1.05), (0.62, 0.86, 0.85),
                             (0.86, 1.0, 0.55)):
                c.create_rectangle(x + a * bw, top, x + bb * bw, bottom,
                                   fill=blend("#000000", col, min(1.0, f)) if f <= 1 else
                                   blend(col, "#ffffff", f - 1), outline="")
            for yy in (top + 14, top + 20, bottom - 20, bottom - 14):
                c.create_line(x + 3, yy, x + bw - 3, yy, fill="#c9a04c", width=1.6)
            c.create_text(x + bw / 2 - (bw * 0.13 if big else 0), (top + bottom) / 2, text=name.upper(),
                          angle=90, fill="#f0e2c0", font=(SERIF, 12 if big else 10, "bold"))
            if big:
                c.create_text(x + bw / 2 + bw * 0.2, (top + bottom) / 2, text=BOOK_TITLES[name],
                              angle=90, fill="#d8c8a0", font=(SERIF, 9, "italic"))
            if lift:
                c.round_rect(x - 3, top - 3, x + bw + 3, bottom + 3, 4, fill="", outline=GOLD_HI, width=2)
            c.create_text(x + bw / 2, self.BOOK_BASE + 32, text=ORDINAL[i], fill=MUTED, font=(SANS, 9))
        pos = b.positions()
        marks = [book_clue_holds(cl, pos, b.n) for cl in b.clues]
        self.side_panel("Tucked between the pages", [book_clue_text(cl) for cl in b.clues], marks,
                        footer="%d of %d clues satisfied" % (sum(marks), len(marks)))
        if self.found[2]:
            self.solved_chip(305, 330, 2)

    def reset_books(self):
        if not self.found[2]:
            self.books.reset()
        self.draw()

    def click_books(self, x, y):
        if self.found[2]:
            return
        x0, bw, gap = self.book_layout()
        for i, name in enumerate(self.books.order):
            bx = x0 + i * (bw + gap)
            top = self.BOOK_BASE - BOOK_HEIGHTS[name] - 30
            if bx <= x <= bx + bw and top <= y <= self.BOOK_BASE:
                self.sfx.play("swap")
                self.books.click(i)
                if self.books.solved():
                    self.mark_found("books")
                self.draw()
                return

    def keypad(self, x0, y0, on_key, style="steel", n_digits=4, entry=""):
        c = self.canvas
        face = {"steel": ("#5a625f", "#3e4543", "#2a302e"), "brass": ("#c9a04c", "#9a7432", "#5a4018")}[style]
        c.create_rectangle(x0 - 2, y0 - 70, x0 + 280, y0 - 16, fill="#081210", outline=face[2], width=2)
        shown = "  ".join(entry[i] if i < len(entry) else "–" for i in range(n_digits))
        c.create_text(x0 + 139, y0 - 42, text=shown, fill="#1e3a2c", font=(MONO, 26, "bold"))
        c.create_text(x0 + 139, y0 - 43, text=shown, fill="#8cf5b9", font=(MONO, 26, "bold"))
        for idx, k in enumerate(["1", "2", "3", "4", "5", "6", "7", "8", "9", "C", "0", "OK"]):
            r, col = divmod(idx, 3)
            x, y = x0 + col * 96, y0 + r * 62
            base = {"C": "#7a5a2a", "OK": "#2e6a3e"}.get(k, face[0])
            c.round_rect(x + 2, y + 4, x + 88, y + 54, 8, fill="#0c0e0e", outline="")
            c.round_rect(x, y, x + 86, y + 50, 8, fill=blend(base, "#000000", 0.25), outline="")
            c.round_rect(x, y, x + 86, y + 44, 8, fill=base, outline="")
            c.round_rect(x + 3, y + 2, x + 83, y + 18, 6, fill=blend(base, "#ffffff", 0.18), outline="")
            c.create_text(x + 43, y + 23, text=k, fill="#f4efe4" if k in ("C", "OK") or style == "steel"
                          else INK, font=(SANS, 16 if len(k) == 1 else 13, "bold"))
            self.buttons.append((x, y, x + 86, y + 50, (lambda k=k: on_key(k)), ("key", k, 16, None)))

    def draw_safe(self):
        s = self.safe
        c = self.canvas
        self.puzzle_frame("safe", 4, s)
        self.glass(48, 186, 564, 568, 10, "shadow", border=False)
        for i, col in enumerate(("#3c4442", "#465050", "#4e5857", "#465050", "#3a4240", "#323a38")):
            c.create_rectangle(52, 188 + i * 62, 560, 188 + (i + 1) * 62, fill=col, outline="")
        c.create_rectangle(52, 188, 560, 562, fill="", outline="#1c2020", width=3)
        c.create_rectangle(70, 206, 542, 544, fill="", outline="#6c7876", width=1)
        for bx, by in ((66, 202), (546, 202), (66, 548), (546, 548)):
            c.create_oval(bx - 5, by - 5, bx + 5, by + 5, fill="#8a9694", outline="#20262a")
        if s.opened:
            c.create_rectangle(80, 216, 532, 534, fill="#0b0c0c", outline="")
            c.create_rectangle(206, 360, 406, 480, fill="#e6d8b8", outline="#8a7a58")
            c.create_text(306, 392, text="Door code, digit 4", fill=INK, font=(SERIF, 12, "italic"))
            c.create_text(306, 440, text=str(self.code[3]), fill=INK, font=(SERIF, 34, "bold"))
        else:
            self.keypad(166, 300, self.safe_key, "steel", s.n, s.entry)
        known = "   ".join(str(s.known[i]) if i in s.known else "?" for i in range(s.n))
        self.side_panel("A note under the rug", [safe_clue_text(cl, s.n) for cl in s.clues],
                        footer="Digits already known:   %s" % known)

    def safe_key(self, k):
        s = self.safe
        if s.opened:
            return
        if k != "OK":
            self.sfx.play("key")
        if k == "C":
            s.entry = ""
        elif k == "OK":
            if len(s.entry) < s.n:
                self.toast("The safe needs %d digits" % s.n, None, "info", 2.5)
            elif [int(ch) for ch in s.entry] == s.code:
                s.opened = True
                self.mark_found("safe")
            else:
                broken = s.broken_clues([int(ch) for ch in s.entry])
                self.sfx.play("wrong")
                self.toast("The handle will not turn",
                           ("%s breaks clue%s %s." % (s.entry, "" if len(broken) == 1 else "s",
                                                      ", ".join(map(str, broken)))) if broken else None,
                           "bad", 4)
                s.entry = ""
        elif len(s.entry) < s.n:
            s.entry += k
        self.draw()

    def draw_door(self):
        c = self.canvas
        self.puzzle_frame("door", 0)
        self.glass(116, 186, 500, 568, 10, "shadow", border=False)
        for i, col in enumerate(("#8a6a2c", "#a88238", "#b89040", "#a88238", "#8a6a2c", "#6a5020")):
            c.create_rectangle(120, 188 + i * 62, 496, 188 + (i + 1) * 62, fill=col, outline="")
        c.create_rectangle(120, 188, 496, 562, fill="", outline="#3a2a0c", width=3)
        c.create_rectangle(134, 202, 482, 548, fill="", outline="#e0c070", width=1)
        self.keypad(168, 300, self.door_key, "brass", 4, self.door_entry)
        names = ["The painting", "The chess table", "The bookshelf", "The safe"]
        items = ["%s  →  %s" % (nm, str(self.code[i]) if self.found[i] else "not found yet")
                 for i, nm in enumerate(names)]
        self.side_panel("Recovered digits", items, marks=list(self.found),
                        footer="Enter the digits in this order, then press OK.")

    def door_key(self, k):
        if k != "OK":
            self.sfx.play("key")
        if k == "C":
            self.door_entry = ""
        elif k == "OK":
            if [int(ch) for ch in self.door_entry] == self.code:
                self.room_escaped()
                return
            missing = 4 - sum(self.found)
            self.sfx.play("wrong")
            self.toast("The lock buzzes", "Wrong code." + (" You still have %d digit%s to find." %
                       (missing, "" if missing == 1 else "s") if missing else ""), "bad", 4)
            self.door_entry = ""
        elif len(self.door_entry) < 4:
            self.door_entry += k
        self.draw()

    def title_block(self, x=72, y=150):
        c = self.canvas
        self.label(x, y, "The Logician's", GOLD, 12)
        c.create_text(x - 3, y + 50, text="Manor", anchor="w", fill=IVORY, font=(SERIF, 58))
        c.create_text(x, y + 100, text="An escape room in thirty locked rooms", anchor="w", fill=MUTED,
                      font=(SERIF, 13, "italic"))
        c.create_line(x, y + 124, x + 60, y + 124, fill=GOLD, width=2)

    def draw_name(self):
        c = self.canvas
        self.title_block(W / 2 - 150, 120)
        self.glass(W / 2 - 250, 300, W / 2 + 250, 500, 18, "panel", shadow=True)
        c.create_text(W / 2, 336, text="Who is entering the manor?", fill=IVORY, font=(SERIF, 16))
        c.create_text(W / 2, 362, text="Your name appears on the leaderboard.", fill=MUTED,
                      font=(SANS, 10))
        self.glass(W / 2 - 180, 386, W / 2 + 180, 432, 10, "field", border=False)
        c.round_rect(W / 2 - 179.5, 386.5, W / 2 + 179.5, 431.5, 10, fill="", outline=GOLD_DIM)
        c.create_text(W / 2, 409, text=(self.name_entry.text or "") + "|", fill=IVORY,
                      font=(SANS, 17))
        self.button(W / 2 - 90, 446, W / 2 + 90, 484, "Continue", self.confirm_name, "primary", 12,
                    enabled=bool(self.name_entry.text.strip()))

    def diff_pills(self, cx, y, width=456):
        c = self.canvas
        seg = width / 3
        x0 = cx - width / 2
        cur = self.difficulty
        for i, d in enumerate(DIFFICULTIES):
            info = DIFF_INFO[d]
            a, b = x0 + i * seg + 3, x0 + (i + 1) * seg - 3
            on = d == cur
            self.glass(a, y, b, y + 38, 19, "hover" if on else "button")
            if on:
                c.round_rect(a + 0.5, y + 0.5, b - 0.5, y + 37.5, 19, fill="", outline=info["colour"], width=2)
            c.create_oval(a + 12, y + 15, a + 20, y + 23, fill=info["colour"], outline="")
            c.create_text((a + b) / 2 + 8, y + 19, text="%s  \u00d7%s" % (info["label"], info["mult"]),
                          fill=GOLD_HI if on else IVORY, font=(SANS, 11, "bold"))
            self.buttons.append((a, y, b, y + 38, (lambda dd=d: self.set_difficulty(dd)),
                                 ("pill", info["label"], 11, None)))

    def draw_difficulty(self):
        c = self.canvas
        lvl = getattr(self, "diff_target", 0)
        self.label(W / 2, 70, "Level %d of %d  \u00b7  %s" % (lvl + 1, LEVEL_COUNT, MANORS[lvl // 5]), GOLD, 9,
                   "center")
        c.create_text(W / 2, 104, text="Choose the difficulty for %s" % ROOM_NAMES[lvl], fill=IVORY,
                      font=(SERIF, 24))
        c.create_text(W / 2, 134, text="You can pick a different difficulty before every room. "
                      "Use \u2190 \u2192 and Enter, or click.", fill=MUTED, font=(SANS, 10))
        for i, d in enumerate(DIFFICULTIES):
            info = DIFF_INFO[d]
            cfg = level_config(lvl, d)
            cx = W / 2 + (i - 1) * 290
            x0, x1, y0, y1 = cx - 132, cx + 132, 162, 530
            on = d == self.difficulty
            self.glass(x0, y0, x1, y1, 18, "hover" if on else "panel", shadow=True)
            if on:
                c.round_rect(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, 18, fill="", outline=info["colour"], width=2)
            c.create_oval(cx - 7, y0 + 26, cx + 7, y0 + 40, fill=info["colour"], outline="")
            c.create_text(cx, y0 + 66, text=info["label"], fill=GOLD_HI if on else IVORY, font=(SERIF, 22))
            c.create_text(cx, y0 + 100, text=info["blurb"], fill=MUTED, width=220, justify="center",
                          font=(SANS, 9, "italic"))
            rows = [("Time on the clock", fmt_time(cfg["time"])),
                    ("Hints", str(cfg["hints"])),
                    ("Chess board", "%d \u00d7 %d" % (cfg["pieces"], cfg["pieces"])),
                    ("Painting regions", str(cfg["map"][2])),
                    ("Books on the shelf", str(cfg["books"])),
                    ("Safe digits", str(cfg["safe"])),
                    ("Clues", ("plain", "trickier", "subtle")[cfg["hard_notes"]]),
                    ("Room score", "\u00d7%s" % info["mult"])]
            y = y0 + 142
            for label, val in rows:
                c.create_text(x0 + 24, y, text=label, anchor="w", fill=MUTED, font=(SANS, 10))
                c.create_text(x1 - 24, y, text=val, anchor="e", fill=IVORY, font=(SANS, 10, "bold"))
                c.create_line(x0 + 24, y + 13, x1 - 24, y + 13, fill="#2c2a26")
                y += 30
            self.buttons.append((x0, y0, x1, y1, (lambda dd=d: self.set_difficulty(dd)),
                                 ("card", info["label"], 0, None)))
        self.button(W / 2 - 150, 552, W / 2 + 150, 598, "Enter %s" % ROOM_NAMES[lvl],
                    lambda: self.transition(lambda: self.start_room(lvl)), "primary", 13)
        self.button(24, 24, 124, 56, "\u2190  Back", self.quit_to_menu, size=10)

    def draw_menu(self):
        c = self.canvas
        self.title_block(72, 136)
        prof = self.profile()
        best, cp = prof.get("best_level", 0), prof.get("checkpoint", 0)
        items = []
        if cp:
            items.append(("Continue", "Level %d · %s" % (cp + 1, ROOM_NAMES[cp]),
                          lambda: self.start_run(cp), True))
            items.append(("New game", "Start again from level 1", lambda: self.start_run(0), False))
        else:
            items.append(("Begin", "Level 1 · The Study", lambda: self.start_run(0), True))
        items += [("Leaderboard", None, lambda: self.go("leaderboard"), False),
                  ("How to play", None, self.open_help, False),
                  ("Switch to night mode  \u263e" if self.day else "Switch to day mode  \u2600", None,
                   self.toggle_mode, False),
                  ("Sound: %s   (M)" % ("off" if self.sfx.muted else "on"), None, self.toggle_sound, False),
                  ("Change player", None, self.change_player, False),
                  ("Quit", None, self.root.destroy, False)]
        y = 300
        for text, sub, cb, primary in items:
            if primary:
                self.button(72, y - 4, 312, y + 46, text, cb, "primary", 14, sub=sub)
                y += 66
            else:
                c.create_text(76, y + 12, text=text, anchor="w", fill=IVORY, font=(SANS, 13))
                if sub:
                    c.create_text(76, y + 31, text=sub, anchor="w", fill=MUTED, font=(SANS, 9))
                self.buttons.append((70, y - 2, 312, y + (40 if sub else 28), cb, ("text", text, 13, sub)))
                y += 44 if sub else 33
        x0, y0, x1, y1 = 560, 104, 904, 548
        self.glass(x0, y0, x1, y1, 18, "panel", shadow=True)
        self.label(x0 + 28, y0 + 34, "Progress", GOLD, 8)
        c.create_text(x0 + 28, y0 + 60, text="Welcome back, %s" % self.player_name, anchor="w",
                      fill=IVORY, font=(SERIF, 14 if len(self.player_name) <= 6 else (12 if len(self.player_name) <= 10 else 11)))
        c.create_text(x0 + 28, y0 + 84, text="Next room on %s difficulty" % DIFF_INFO[self.difficulty]["label"],
                      anchor="w", fill=MUTED, font=(SANS, 9))
        cx, cy, r = x0 + 78, y0 + 154, 40
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#2a2926", width=6)
        if best:
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-359.9 * best / LEVEL_COUNT,
                         style="arc", outline=GOLD, width=6)
        c.create_text(cx, cy - 6, text="%d%%" % (100 * best // LEVEL_COUNT), fill=IVORY,
                      font=(SANS, 17, "bold"))
        c.create_text(cx, cy + 16, text="complete", fill=MUTED, font=(SANS, 8))
        c.create_text(x0 + 146, y0 + 130, text="%d of %d rooms escaped" % (best, LEVEL_COUNT),
                      anchor="w", fill=IVORY, font=(SANS, 11, "bold"))
        c.create_text(x0 + 146, y0 + 152, text="%d still locked" % (LEVEL_COUNT - best), anchor="w",
                      fill=MUTED, font=(SANS, 10))
        c.create_text(x0 + 146, y0 + 176, text="Best run  %s" % format(prof.get("best_score", 0), ","),
                      anchor="w", fill=MUTED, font=(SANS, 10))
        for m, manor in enumerate(MANORS):
            y = y0 + 230 + m * 33
            unlocked = best >= m * 5
            c.create_text(x0 + 28, y, text=manor, anchor="w", fill=IVORY if unlocked else FAINT,
                          font=(SANS, 10))
            for rr in range(5):
                k = m * 5 + rr
                x = x0 + 206 + rr * 23
                done = k < best
                col = GOLD if done else ("#4a4232" if k == best else "#24231f")
                c.round_rect(x, y - 8, x + 17, y + 8, 4, fill=col,
                             outline=GOLD_HI if (k == cp and cp) else "")
        c.create_text(x0 + 28, y1 - 22, text="Gold outline = checkpoint you can continue from",
                      anchor="w", fill=FAINT, font=(SANS, 8))
        c.create_text(72, 610, text="F11 full screen   ·   P pause   ·   F1 help   ·   "
                      "Esc back", anchor="w", fill=FAINT, font=(SANS, 9))

    def draw_help(self):
        c = self.canvas
        self.glass(120, 60, 840, 590, 18, "panel", shadow=True)
        self.label(160, 98, "How to play", GOLD, 9)
        c.create_text(160, 128, text="Four puzzles. One door. Beat the clock.", anchor="w", fill=IVORY,
                      font=(SERIF, 20))
        rows = [("The painting", "Colour the regions so no two neighbours match."),
                ("The chess table", "One piece in every row and column of the board (4 \u00d7 4 up to 8 \u00d7 8), "
                                    "none attacking another. The board grows and the piece changes every level."),
                ("The bookshelf", "Swap books until every clue on the note is ticked."),
                ("The safe", "Deduce the combination from the note and enter it."),
                ("The door", "Each solved puzzle reveals one digit of its code.")]
        y = 172
        for head, body in rows:
            c.create_oval(160, y + 3, 168, y + 11, fill=GOLD, outline="")
            c.create_text(182, y, text=head, anchor="nw", fill=IVORY, font=(SANS, 11, "bold"))
            c.create_text(330, y, text=body, anchor="nw", fill=MUTED, width=470, font=(SANS, 10))
            y += 40
        c.create_line(160, y + 4, 800, y + 4, fill="#34322d")
        notes = ("When the countdown reaches zero the game is over. Finishing a whole manor (five "
                 "rooms) saves a checkpoint you can continue from.\n\nHints are limited: the CSP "
                 "solver either reveals the most constrained piece of your puzzle or proves which of "
                 "your moves is wrong.\n\nScore per room: 250 + 25 × level + 2 × seconds left "
                 "+ 75 \u00d7 unused hints.")
        c.create_text(160, y + 22, text=notes, anchor="nw", fill=MUTED, width=640, font=(SANS, 10))
        self.button(W / 2 - 90, 530, W / 2 + 90, 568, "Got it", self.close_help, "primary", 12)

    def draw_leaderboard(self, top=None, embedded=False, limit=10, x0=160, x1=800):
        c = self.canvas
        if not embedded:
            self.glass(120, 60, 840, 590, 18, "panel", shadow=True)
            self.label(160, 98, "Hall of fame", GOLD, 9)
            c.create_text(160, 128, text="Leaderboard", anchor="w", fill=IVORY, font=(SERIF, 20))
            top = 172
        board = self.save.data.get("leaderboard", [])
        span = x1 - x0
        cols = ((x0, "#"), (x0 + 36, "Player"), (x0 + span * 0.31, "Score"), (x0 + span * 0.43, "Level"),
                (x0 + span * 0.555, "Result"), (x0 + span * 0.69, "Mode"), (x0 + span * 0.83, "Date"))
        for x, head in cols:
            c.create_text(x, top, text=spaced(head), anchor="w", fill=MUTED, font=(SANS, 7, "bold"))
        c.create_line(x0 - 4, top + 14, x1, top + 14, fill="#34322d")
        for i, e in enumerate(board[:limit]):
            y = top + 38 + i * 32
            me = e.get("name") == self.player_name
            if me:
                c.round_rect(x0 - 10, y - 14, x1 + 6, y + 14, 8, fill="#2a261c", outline="")
            medal = {0: GOLD, 1: "#c8ccd0", 2: "#c08a5a"}.get(i)
            if medal:
                c.create_oval(x0 - 3, y - 10, x0 + 17, y + 10, fill=medal, outline="")
            vals = (str(i + 1), e.get("name", "?"), format(e.get("score", 0), ","),
                    "%d / %d" % (e.get("level", 0), LEVEL_COUNT),
                    e.get("result", ""),
                    DIFF_INFO.get(e.get("difficulty", "normal"), DIFF_INFO["normal"])["label"],
                    e.get("date", ""))
            for (x, _), v in zip(cols, vals):
                c.create_text(x + (7 if x == x0 else 0), y, text=v, anchor="w" if x != x0 else "center",
                              fill=INK if (medal and x == x0) else (GOLD_HI if me else IVORY),
                              font=(SANS, 10, "bold" if (me or x == x0) else "normal"))
        if not board:
            c.create_text((x0 + x1) / 2, top + 70, text="No runs yet — be the first.", fill=MUTED,
                          font=(SANS, 12))
        if not embedded:
            self.button(W / 2 - 90, 530, W / 2 + 90, 568, "Back", lambda: self.go("menu"))

    def draw_loading(self):
        c = self.canvas
        cfg = self.cfg
        self.label(W / 2, 236, "Level %d of %d" % (self.level + 1, LEVEL_COUNT), GOLD, 9, "center")
        c.create_text(W / 2, 272, text=cfg["name"], fill=IVORY, font=(SERIF, 28))
        c.create_text(W / 2, 390, text="Preparing the room…", fill=MUTED, font=(SANS, 10))
        tips = ["Tip: a pinned region in the painting decides its neighbours - start beside a pin.",
                "Tip: on the safe note, start with the clue that leaves the fewest possibilities.",
                "Tip: 'directly right of' clues are the strongest on the bookshelf.",
                "Tip: bigger chess boards arrive every six levels - the piece changes every level.",
                "Tip: hints are limited - save them for when you are truly stuck."]
        c.create_text(W / 2, 440, text=tips[self.level % len(tips)], fill=FAINT, font=(SANS, 10))

    def draw_cleared(self):
        c = self.canvas
        manor_done = (self.level + 1) % 5 == 0
        self.glass(W / 2 - 300, 70, W / 2 + 300, 600, 18, "panel", shadow=True)
        self.label(W / 2, 128, "Manor escaped" if manor_done else "Room escaped", GOOD, 9, "center")
        c.create_text(W / 2, 160, text=self.cfg["name"], fill=IVORY, font=(SERIF, 26))
        c.create_text(W / 2, 188, text="Level %d of %d%s" % (self.level + 1, LEVEL_COUNT,
                      "  ·  checkpoint saved" if manor_done else ""), fill=MUTED, font=(SANS, 10))
        rows = self.last_breakdown
        y = 222
        for label, val in rows:
            c.create_text(W / 2 - 200, y, text=label, anchor="w", fill=MUTED, font=(SANS, 11))
            c.create_text(W / 2 + 200, y, text=("+" if val >= 0 else "\u2212") + format(abs(val), ","),
                          anchor="e", fill=IVORY if val >= 0 else BAD, font=(SANS, 11, "bold"))
            y += 26
        c.create_line(W / 2 - 200, y - 4, W / 2 + 200, y - 4, fill="#34322d")
        c.create_text(W / 2 - 200, y + 16, text="Run score", anchor="w", fill=GOLD, font=(SANS, 12, "bold"))
        c.create_text(W / 2 + 200, y + 16, text=format(self.run_score, ","), anchor="e", fill=GOLD_HI,
                      font=(SANS, 15, "bold"))
        done = self.level + 1
        y += 48
        c.round_rect(W / 2 - 200, y, W / 2 + 200, y + 8, 4, fill="#24231f", outline="")
        c.round_rect(W / 2 - 200, y, W / 2 - 200 + 400 * done / LEVEL_COUNT, y + 8, 4, fill=GOLD,
                     outline="")
        c.create_text(W / 2, y + 24, text="%d of %d rooms escaped  ·  %d to go" %
                      (done, LEVEL_COUNT, LEVEL_COUNT - done), fill=MUTED, font=(SANS, 10))
        self.diff_target = self.level + 1
        nxt = level_config(self.level + 1, self.difficulty)
        c.create_text(W / 2, y + 48, fill=IVORY, font=(SANS, 11), justify="center",
                      text="Next: %s  \u00b7  %s\n%d-region painting  \u00b7  %d \u00d7 %d board  \u00b7  "
                           "%d-digit safe  \u00b7  %s  \u00b7  %d hint%s" %
                           (nxt["name"], nxt["manor"], nxt["map"][2], nxt["pieces"], nxt["pieces"],
                            nxt["safe"], fmt_time(nxt["time"]), nxt["hints"], "" if nxt["hints"] == 1 else "s"))
        self.label(W / 2, y + 86, "Difficulty of the next room", MUTED, 7, "center")
        self.diff_pills(W / 2, y + 98, 456)
        self.button(W / 2 - 150, 522, W / 2 + 150, 560, "Enter %s" % nxt["name"],
                    lambda: self.transition(lambda: self.start_room(self.level + 1)), "primary", 13)
        self.button(W / 2 - 70, 566, W / 2 + 70, 592, "Main menu", self.quit_to_menu, size=9)

    def draw_gameover(self):
        c = self.canvas
        self.glass(W / 2 - 330, 60, W / 2 + 330, 590, 18, "danger", shadow=True)
        self.label(W / 2, 128, "The doors are sealed", BAD, 9, "center")

        c.create_text(W / 2, 160, text="Time's up", fill=IVORY, font=(SERIF, 30))
        c.create_text(W / 2, 192, fill=MUTED, font=(SANS, 11),
                      text="%s  ·  level %d of %d  ·  run score %s" %
                      (self.cfg["name"], self.level + 1, LEVEL_COUNT, format(self.run_score, ",")))
        self.draw_leaderboard(top=226, embedded=True, limit=8, x0=W / 2 - 290, x1=W / 2 + 290)
        cp = self.profile().get("checkpoint", 0)
        self.button(W / 2 - 250, 526, W / 2 - 10, 570, "Retry from level %d" % (cp + 1),
                    lambda: self.start_run(cp), "primary", 12)
        self.button(W / 2 + 10, 526, W / 2 + 250, 570, "Main menu", self.quit_to_menu, size=12)

    def draw_victory(self):
        c = self.canvas
        self.glass(W / 2 - 330, 60, W / 2 + 330, 590, 18, "panel", shadow=True)
        self.label(W / 2, 128, "All thirty rooms", GOLD, 9, "center")
        c.create_text(W / 2, 160, text="You escaped the estate", fill=IVORY, font=(SERIF, 26))
        c.create_text(W / 2, 192, text="Final score  %s" % format(self.run_score, ","), fill=GOLD_HI,
                      font=(SANS, 13, "bold"))
        self.draw_leaderboard(top=226, embedded=True, limit=8, x0=W / 2 - 290, x1=W / 2 + 290)
        self.button(W / 2 - 110, 526, W / 2 + 110, 570, "Main menu", self.quit_to_menu, "primary", 12)

    def draw_pause(self):
        c = self.canvas
        T = "hud"
        self.glass(W / 2 - 200, 190, W / 2 + 200, 474, 18, "panel", tag=T, shadow=True)
        self.label(W / 2, 236, "Paused", GOLD, 9, "center", tag=T)
        c.create_text(W / 2, 270, text="The clock is stopped", fill=IVORY, font=(SERIF, 18), tags=T)
        c.create_text(W / 2, 298, text="Time left  %s" % fmt_time(self.remaining()), fill=MUTED,
                      font=(SANS, 10), tags=T)
        self.button(W / 2 - 130, 324, W / 2 + 130, 364, "Resume", self.toggle_pause, "primary", 12,
                    registry=self.hud_buttons, tag=T)
        self.button(W / 2 - 130, 376, W / 2 + 130, 412,
                    "Switch to %s mode" % ("night" if self.day else "day"), self.toggle_mode, size=11,
                    registry=self.hud_buttons, tag=T)
        self.button(W / 2 - 130, 422, W / 2 + 130, 458, "Quit to main menu", self.quit_to_menu, size=11,
                    registry=self.hud_buttons, tag=T)

    def hit(self, registry, x, y):
        for b in reversed(registry):
            if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                return b
        return None

    def on_click(self, e):
        if self.fade is not None or self.scale_key is None:
            return
        x, y = self.canvas.to_logical(e.x, e.y)
        if self.escape:
            return
        self.ripple(x, y)
        if self.scene in IN_GAME:
            b = self.hit(self.hud_buttons, x, y)
            if b:
                b[4]()
                return
            if self.paused:
                return
        b = self.hit(self.buttons, x, y)
        if b:
            if self.scene not in ("safe", "door"):
                self.sfx.play("click")
            b[4]()
            return
        if self.scene == "room" and self.card_t0 is None:
            rx = self.room_x(x)
            for name, (box, _) in HOTSPOTS.items():
                x0, y0, x1, y1 = box
                if x0 <= rx <= x1 and y0 <= y <= y1:
                    self.pulse_until = 0
                    self.open_puzzle(name)
                    return
        handler = getattr(self, "click_" + self.scene, None)
        if handler:
            handler(x, y)

    def on_motion(self, e):
        if self.scale_key is None or self.escape:
            return
        c = self.canvas
        x, y = c.to_logical(e.x, e.y)
        hover = None
        regs = (self.hud_buttons,) if (self.paused and self.scene in IN_GAME) else \
            (self.hud_buttons, self.buttons)
        for reg in regs:
            b = self.hit(reg, x, y)
            if b:
                hover = ("button", b)
                break
        if hover is None and self.scene == "room" and not self.paused and self.card_t0 is None:
            rx = self.room_x(x)
            for name, (box, label) in HOTSPOTS.items():
                x0, y0, x1, y1 = box
                if x0 <= rx <= x1 and y0 <= y <= y1:
                    hover = ("spot", name)
        key = (hover[0], hover[1][:4]) if hover and hover[0] == "button" else hover
        if key == self.hover_key:
            return
        self.hover_key = key
        c.delete("hover")
        if hover and hover[0] == "button":
            x0, y0, x1, y1, cb, meta = hover[1]
            kind, text, size, sub = meta
            if kind == "text":
                c.create_text(x0 + 6, (y0 + y1) / 2 - (8 if sub else 0) + (0 if sub else -2), text=text,
                              anchor="w", fill=GOLD_HI, font=(SANS, size), tags="hover")
                c.create_line(x0 - 8, y0 + 6, x0 - 8, y1 - 6, fill=GOLD, width=2, tags="hover")
            elif kind == "card":
                c.round_rect(x0 - 2, y0 - 2, x1 + 2, y1 + 2, 18, fill="", outline=GOLD_HI, width=2,
                             tags="hover")
            elif kind == "key":
                c.round_rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1, 9, fill="", outline=GOLD_HI, width=2,
                             tags="hover")
            elif kind == "icon":
                c.round_rect(x0, y0, x1, y1, 15, fill="", outline=GOLD, width=1.5, tags="hover")
            else:
                r = (y1 - y0) / 2
                if kind == "primary":
                    self.glass(x0, y0, x1, y1, r, "primary_hover", tag="hover")
                    fg = INK
                else:
                    self.glass(x0, y0, x1, y1, r, "hover", tag="hover")
                    fg = GOLD_HI
                c.create_text((x0 + x1) / 2, (y0 + y1) / 2 - (6 if sub else 0), text=text, fill=fg,
                              font=(SANS, size, "bold"), tags="hover")
                if sub:
                    c.create_text((x0 + x1) / 2, (y0 + y1) / 2 + 9, text=sub,
                                  fill="#4a3a1a" if kind == "primary" else IVORY, font=(SANS, 8),
                                  tags="hover")
        elif hover:
            name = hover[1]
            box, label = HOTSPOTS[name]
            bx = self.mbox(box)
            self.brackets(bx, GOLD_HI, "hover", 16)
            tw = 12 + 7.2 * len(label)
            tx = min(max(8, x + 14), W - tw - 8)
            ty = min(y + 18, H - 40)
            self.glass(tx, ty, tx + tw, ty + 28, 14, "toast", tag="hover")
            c.create_text(tx + tw / 2, ty + 14, text=label, fill=IVORY, font=(SANS, 10, "bold"),
                          tags="hover")
        self.order_layers()
        c.config(cursor="hand2" if hover else "")

    def on_key(self, e):
        k = e.keysym
        if self.fade is not None or self.escape:
            return
        if self.scene == "name":
            r = self.name_entry.key(e)
            if r == "done":
                self.confirm_name()
            elif r:
                self.draw()
            return
        if self.scene == "difficulty":
            if k in ("Left", "Right"):
                i = DIFFICULTIES.index(self.difficulty)
                self.set_difficulty(DIFFICULTIES[(i + (1 if k == "Right" else -1)) % 3])
            elif k in ("Return", "KP_Enter"):
                lvl = self.diff_target
                self.transition(lambda: self.start_room(lvl))
            elif k == "Escape":
                self.quit_to_menu()
            return
        if k == "F1":
            if self.scene != "help":
                self.open_help()
            return
        if k.lower() == "m" and self.scene != "name":
            self.toggle_sound()
            return
        if self.scene in IN_GAME and k.lower() == "p":
            self.toggle_pause()
            return
        if self.paused:
            return
        if k == "Escape":
            if self.scene in PUZZLE_SCENES:
                self.back_to_room()
            elif self.scene == "help":
                self.close_help()
            elif self.scene == "leaderboard":
                self.go("menu")
            return
        handler = {"safe": self.safe_key, "door": self.door_key}.get(self.scene)
        if handler is None:
            return
        if e.char and e.char.isdigit():
            handler(e.char)
        elif k in ("Return", "KP_Enter"):
            handler("OK")
        elif k == "BackSpace":
            if self.scene == "safe":
                self.safe.entry = self.safe.entry[:-1]
            else:
                self.door_entry = self.door_entry[:-1]
            self.draw()


def main():
    try:
        sys.setswitchinterval(0.002)
    except AttributeError:
        pass
    root = tk.Tk()
    pick_fonts(root)
    maximize(root)
    enable_fullscreen_toggle(root)
    EscapeRoom(root)
    root.mainloop()


if __name__ == "__main__":
    main()
