"""
Knuth's Algorithm X with Dancing Links (DLX)
Solving Sudoku, N-Queens and Pentomino tiling as exact cover problems.

Usage:
    python dlx.py             # tests + all experiments
    python dlx.py example     # trace Knuth's 7-column example from the paper
    python dlx.py sudoku      # Sudoku: DLX vs backtracking
    python dlx.py queens      # N-Queens: DLX vs backtracking
    python dlx.py heuristic   # min-column vs first-column analysis
    python dlx.py pentomino   # pentomino tiling with DLX
    python dlx.py test        # correctness tests only
"""

import sys
import time


# =====================================================================
# 1. Dancing Links data structure
# =====================================================================
class Node:
    """One '1' entry of the matrix. Linked left/right/up/down in circles."""
    __slots__ = ("L", "R", "U", "D", "C", "row_id")

    def __init__(self):
        self.L = self.R = self.U = self.D = self   # a lone node points to itself
        self.C = None                              # its column header
        self.row_id = None                         # which matrix row it belongs to


class Column(Node):
    """Column header: a Node plus a size counter and a name."""
    __slots__ = ("size", "name")

    def __init__(self, name):
        super().__init__()
        self.size = 0          # number of 1s currently in this column
        self.name = name
        self.C = self


class SearchAborted(Exception):
    """Raised when a search exceeds its call budget (used by benchmarks)."""


class DLX:
    """
    Exact cover solver using Dancing Links.

    primary   : columns that must be covered EXACTLY once
    secondary : columns that may be covered AT MOST once
                (e.g. the diagonals in N-Queens)
    """

    def __init__(self, primary, secondary=()):
        self.root = Column("root")
        self.cols = {}
        last = self.root
        for name in primary:                       # primary columns form the header ring
            c = Column(name)
            c.L, c.R = last, self.root
            last.R = c
            self.root.L = c
            last = c
            self.cols[name] = c
        for name in secondary:                     # secondary: NOT in the header ring
            self.cols[name] = Column(name)

        self.partial = []
        self.solutions = []
        self.max_calls = None
        self.aborted = False
        self.trace = False
        self.reset_stats()

    def reset_stats(self):
        self.calls = 0       # number of calls to _search (search-tree nodes)
        self.updates = 0     # number of pointer-removal operations in cover()

    # ---- building the matrix -----------------------------------------
    def add_row(self, row_id, col_names):
        """Add one matrix row whose 1s are in the given columns."""
        first = None
        for name in col_names:
            c = self.cols[name]
            n = Node()
            n.C, n.row_id = c, row_id
            n.U, n.D = c.U, c            # insert at bottom of column c
            c.U.D = n
            c.U = n
            c.size += 1
            if first is None:            # build the horizontal ring of this row
                first = n
            else:
                n.L, n.R = first.L, first
                first.L.R = n
                first.L = n

    # ---- cover / uncover: the "dancing" -------------------------------
    def cover(self, c):
        """Remove column c, and every row that has a 1 in c, from the matrix."""
        c.R.L = c.L                      # unlink header from the header ring
        c.L.R = c.R
        i = c.D
        while i is not c:                # for each row i in column c ...
            j = i.R
            while j is not i:            # ... unlink the OTHER nodes of that row
                j.D.U = j.U              #     from their columns
                j.U.D = j.D
                j.C.size -= 1
                self.updates += 1
                j = j.R
            i = i.D

    def uncover(self, c):
        """Exact reverse of cover(c): everything is done in the opposite order."""
        i = c.U
        while i is not c:
            j = i.L
            while j is not i:
                j.C.size += 1
                j.D.U = j                # removed nodes still remember their
                j.U.D = j                # neighbours, so we just point back at them
                j = j.L
            i = i.U
        c.R.L = c
        c.L.R = c

    # ---- column choice ------------------------------------------------
    def choose_column(self, heuristic):
        if heuristic == "first":         # leftmost column (no heuristic)
            return self.root.R
        best, best_size = None, 1 << 60  # Knuth's S heuristic: smallest column
        c = self.root.R
        while c is not self.root:
            if c.size < best_size:
                best, best_size = c, c.size
                if best_size <= 1:       # can't do better than 0 or 1
                    break
            c = c.R
        return best

    # ---- Algorithm X --------------------------------------------------
    def _search(self, heuristic, limit):
        self.calls += 1
        if self.max_calls is not None and self.calls > self.max_calls:
            raise SearchAborted

        if self.root.R is self.root:             # no primary columns left => solved
            self.solutions.append(list(self.partial))
            if self.trace:
                print(f"{'  ' * len(self.partial)}SOLUTION: {self.partial}")
            return limit is not None and len(self.solutions) >= limit

        c = self.choose_column(heuristic)
        if self.trace:
            pad = "  " * len(self.partial)
            print(f"{pad}choose column {c.name} (size {c.size})")
        if c.size == 0:                          # some column can't be covered: dead end
            if self.trace:
                print(f"{'  ' * len(self.partial)}dead end -> backtrack")
            return False

        self.cover(c)
        r = c.D
        stop = False
        while r is not c:                        # try each row in column c
            self.partial.append(r.row_id)
            if self.trace:
                print(f"{'  ' * (len(self.partial) - 1)}try row {r.row_id}")
            j = r.R
            while j is not r:                    # cover all other columns of this row
                self.cover(j.C)
                j = j.R

            stop = self._search(heuristic, limit)

            j = r.L                              # undo, in REVERSE order
            while j is not r:
                self.uncover(j.C)
                j = j.L
            self.partial.pop()
            if stop:
                break
            r = r.D
        self.uncover(c)
        return stop

    def solve(self, heuristic="min", limit=None, max_calls=None):
        """Return a list of solutions (each a list of row_ids).
        limit=None finds all solutions; limit=1 stops at the first.
        max_calls caps the search; self.aborted says if the cap was hit."""
        self.solutions = []
        self.partial = []
        self.reset_stats()
        self.max_calls = max_calls
        self.aborted = False
        try:
            self._search(heuristic, limit)
        except SearchAborted:
            self.aborted = True
        return self.solutions


# =====================================================================
# 2. Knuth's example from the paper (7 columns, 6 rows)
# =====================================================================
def knuth_example(trace=True):
    rows = {
        "r1": "CEF", "r2": "ADG", "r3": "BCF",
        "r4": "AD",  "r5": "BG",  "r6": "DEG",
    }
    dlx = DLX(list("ABCDEFG"))
    for rid, cols in rows.items():
        dlx.add_row(rid, list(cols))
    dlx.trace = trace
    sols = dlx.solve()
    return sols, dlx


# =====================================================================
# 3. Sudoku
# =====================================================================
def sudoku_dlx(grid, heuristic="min", max_calls=None):
    """
    grid: 81-char string ('0' or '.' = blank).
    Returns (solution string or None, stats dict).

    324 constraint columns:
      ("cell", r, c): cell (r,c) holds exactly one digit
      ("row",  r, d): row r contains digit d exactly once
      ("col",  c, d): column c contains digit d exactly once
      ("box",  b, d): box b contains digit d exactly once
    Each candidate 'digit d in cell (r,c)' is a row covering four of them.
    """
    grid = grid.replace(".", "0")
    assert len(grid) == 81

    cols = ([("cell", r, c) for r in range(9) for c in range(9)]
            + [("row", r, d) for r in range(9) for d in range(1, 10)]
            + [("col", c, d) for c in range(9) for d in range(1, 10)]
            + [("box", b, d) for b in range(9) for d in range(1, 10)])
    dlx = DLX(cols)

    for r in range(9):
        for c in range(9):
            v = int(grid[9 * r + c])
            digits = [v] if v else range(1, 10)  # a given clue has ONE candidate row
            b = 3 * (r // 3) + c // 3
            for d in digits:
                dlx.add_row((r, c, d),
                            [("cell", r, c), ("row", r, d),
                             ("col", c, d), ("box", b, d)])

    t = time.perf_counter()
    sols = dlx.solve(heuristic=heuristic, limit=1, max_calls=max_calls)
    elapsed = time.perf_counter() - t
    stats = {"calls": dlx.calls, "updates": dlx.updates,
             "time": elapsed, "aborted": dlx.aborted}
    if not sols:
        return None, stats
    out = [0] * 81
    for r, c, d in sols[0]:
        out[9 * r + c] = d
    return "".join(map(str, out)), stats


def _sudoku_peers():
    peers = []
    for pos in range(81):
        r, c = divmod(pos, 9)
        s = set()
        for i in range(9):
            s.add(9 * r + i)
            s.add(9 * i + c)
        br, bc = 3 * (r // 3), 3 * (c // 3)
        for i in range(3):
            for j in range(3):
                s.add(9 * (br + i) + bc + j)
        s.discard(pos)
        peers.append(sorted(s))
    return peers


_PEERS = _sudoku_peers()


def sudoku_backtrack(grid, max_calls=None, mrv=False):
    """
    Conventional backtracking baseline.
      mrv=False: take the first blank cell, try 1..9 (naive).
      mrv=True : take the blank cell with the fewest legal digits
                 (the same 'fail-first' idea DLX uses, but done by scanning).
    """
    g = [int(ch) for ch in grid.replace(".", "0")]
    calls = 0

    def candidates(pos):
        used = {g[p] for p in _PEERS[pos]}
        return [d for d in range(1, 10) if d not in used]

    def solve():
        nonlocal calls
        calls += 1
        if max_calls is not None and calls > max_calls:
            raise SearchAborted
        best, best_c = None, None
        for pos in range(81):
            if g[pos] == 0:
                cand = candidates(pos)
                if best is None or len(cand) < len(best_c):
                    best, best_c = pos, cand
                if not mrv or len(cand) <= 1:   # naive takes the first blank
                    break
        if best is None:
            return True
        for d in best_c:
            g[best] = d
            if solve():
                return True
            g[best] = 0
        return False

    t = time.perf_counter()
    aborted = False
    try:
        solved = solve()
    except SearchAborted:
        solved, aborted = False, True
    elapsed = time.perf_counter() - t
    return ("".join(map(str, g)) if solved else None), \
        {"calls": calls, "time": elapsed, "aborted": aborted}


def print_grid(s):
    for r in range(9):
        if r % 3 == 0 and r:
            print("------+-------+------")
        row = s[9 * r: 9 * r + 9]
        print(" ".join(("| " if c % 3 == 0 and c else "") + row[c] for c in range(9)))


def valid_sudoku(s):
    if not s:
        return False
    units = [[9 * r + c for c in range(9)] for r in range(9)]
    units += [[9 * r + c for r in range(9)] for c in range(9)]
    units += [[9 * (3 * (b // 3) + i) + 3 * (b % 3) + j for i in range(3) for j in range(3)]
              for b in range(9)]
    return all({s[p] for p in u} == set("123456789") for u in units)


# =====================================================================
# 4. N-Queens
# =====================================================================
def queens_dlx(n, heuristic="min", limit=None):
    """
    Primary columns   : ("R", i) one queen per row, ("C", j) one queen per column
    Secondary columns : ("D", r+c) and ("A", r-c+n-1): at most one queen per diagonal
    """
    primary = [("R", i) for i in range(n)] + [("C", j) for j in range(n)]
    secondary = ([("D", k) for k in range(2 * n - 1)]
                 + [("A", k) for k in range(2 * n - 1)])
    dlx = DLX(primary, secondary)
    for r in range(n):
        for c in range(n):
            dlx.add_row((r, c), [("R", r), ("C", c), ("D", r + c), ("A", r - c + n - 1)])

    t = time.perf_counter()
    sols = dlx.solve(heuristic=heuristic, limit=limit)
    elapsed = time.perf_counter() - t
    result = []
    for s in sols:
        placement = [0] * n
        for r, c in s:
            placement[r] = c
        result.append(tuple(placement))
    return result, {"calls": dlx.calls, "updates": dlx.updates, "time": elapsed}


def queens_backtrack(n, limit=None):
    """Conventional row-by-row backtracking with column/diagonal sets."""
    cols, d1, d2 = set(), set(), set()
    place = [0] * n
    sols = []
    calls = 0

    def go(r):
        nonlocal calls
        calls += 1
        if r == n:
            sols.append(tuple(place))
            return limit is not None and len(sols) >= limit
        for c in range(n):
            if c in cols or (r + c) in d1 or (r - c) in d2:
                continue
            cols.add(c); d1.add(r + c); d2.add(r - c)
            place[r] = c
            stop = go(r + 1)
            cols.discard(c); d1.discard(r + c); d2.discard(r - c)
            if stop:
                return True
        return False

    t = time.perf_counter()
    go(0)
    return sols, {"calls": calls, "time": time.perf_counter() - t}


def print_board(placement):
    n = len(placement)
    for r in range(n):
        print(" ".join("Q" if placement[r] == c else "." for c in range(n)))


# =====================================================================
# 5. Pentomino tiling (polyomino tiling, as in the abstract)
# =====================================================================
PENTOMINOES = {
    "F": [(0, 1), (0, 2), (1, 0), (1, 1), (2, 1)],
    "I": [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)],
    "L": [(0, 0), (1, 0), (2, 0), (3, 0), (3, 1)],
    "N": [(0, 1), (1, 1), (2, 0), (2, 1), (3, 0)],
    "P": [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0)],
    "T": [(0, 0), (0, 1), (0, 2), (1, 1), (2, 1)],
    "U": [(0, 0), (0, 2), (1, 0), (1, 1), (1, 2)],
    "V": [(0, 0), (1, 0), (2, 0), (2, 1), (2, 2)],
    "W": [(0, 0), (1, 0), (1, 1), (2, 1), (2, 2)],
    "X": [(0, 1), (1, 0), (1, 1), (1, 2), (2, 1)],
    "Y": [(0, 1), (1, 0), (1, 1), (2, 1), (3, 1)],
    "Z": [(0, 0), (0, 1), (1, 1), (2, 1), (2, 2)],
}


def _normalize(cells):
    mr = min(r for r, _ in cells)
    mc = min(c for _, c in cells)
    return tuple(sorted((r - mr, c - mc) for r, c in cells))


def _orientations(cells):
    """All distinct rotations/reflections of a piece (up to 8)."""
    seen, cur = set(), list(cells)
    for _ in range(4):
        cur = [(c, -r) for r, c in cur]           # rotate 90 degrees
        seen.add(_normalize(cur))
        seen.add(_normalize([(r, -c) for r, c in cur]))   # and its mirror image
    return seen


def pentomino_dlx(rows, cols, limit=1):
    """
    Tile a rows x cols board with the 12 pentominoes (each used once).
    Needs rows*cols == 60. Columns: 12 piece names + rows*cols cells (all primary).
    A matrix row = one placement of one piece in one orientation at one position.
    """
    assert rows * cols == 60
    primary = list(PENTOMINOES) + [(r, c) for r in range(rows) for c in range(cols)]
    dlx = DLX(primary)
    for name, shape in PENTOMINOES.items():
        for orient in _orientations(shape):
            for r0 in range(rows):
                for c0 in range(cols):
                    cells = [(r0 + r, c0 + c) for r, c in orient]
                    if all(r < rows and c < cols for r, c in cells):
                        dlx.add_row((name, tuple(cells)), [name] + cells)
    t = time.perf_counter()
    sols = dlx.solve(limit=limit)
    stats = {"calls": dlx.calls, "updates": dlx.updates,
             "time": time.perf_counter() - t}
    boards = []
    for sol in sols:
        board = [["." for _ in range(cols)] for _ in range(rows)]
        for name, cells in sol:
            for r, c in cells:
                board[r][c] = name
        boards.append(board)
    return boards, stats


# =====================================================================
# 6. Tests
# =====================================================================
PUZZLES = {
    "easy":   "003020600900305001001806400008102900700000008006708200002609500800203009005010300",
    "medium": "000000907000420180000705026100904000050000040000507009920108000034059000507000000",
    "hard":   "800000000003600000070090200050007000000045700000100030001000068008500010090000400",
}
KNOWN_COUNTS = {1: 1, 2: 0, 3: 0, 4: 2, 5: 10, 6: 4, 7: 40, 8: 92, 9: 352, 10: 724}


def run_tests():
    print("Running correctness tests ...")
    sols, _ = knuth_example(trace=False)
    assert sols == [["r4", "r1", "r5"]], sols
    for n, k in KNOWN_COUNTS.items():
        assert len(queens_dlx(n)[0]) == k, n
        assert len(queens_dlx(n, "first")[0]) == k, n
        assert len(queens_backtrack(n)[0]) == k, n
    for name, p in PUZZLES.items():
        s, _ = sudoku_dlx(p)
        assert valid_sudoku(s), name
        for i, ch in enumerate(p):                       # clues preserved
            assert ch == "0" or ch == s[i]
    boards, _ = pentomino_dlx(3, 20, limit=None)
    assert len(boards) == 8, len(boards)                 # 2 solutions x 4 board symmetries
    print("All tests passed.\n")


# =====================================================================
# 7. Experiments
# =====================================================================
CAP = 300_000     # call budget for the slow methods


def _fmt_calls(st):
    return f">{CAP}" if st.get("aborted") else str(st["calls"])


def run_example():
    print("=" * 70)
    print("KNUTH'S EXAMPLE (columns A-G, rows r1..r6) - search trace")
    print("=" * 70)
    sols, _ = knuth_example(trace=True)
    print("\nSolution (rows that cover every column exactly once):", sols[0])


def run_sudoku():
    print("=" * 76)
    print(f"SUDOKU: DLX vs conventional backtracking (call cap = {CAP})")
    print("=" * 76)
    print(f"{'puzzle':<8}{'method':<26}{'calls':>10}{'time (ms)':>12}{'result':>10}")
    for name, p in PUZZLES.items():
        methods = [
            ("DLX (min column)",    lambda: sudoku_dlx(p, "min", CAP)),
            ("DLX (first column)",  lambda: sudoku_dlx(p, "first", CAP)),
            ("Backtracking (naive)", lambda: sudoku_backtrack(p, CAP)),
            ("Backtracking (MRV)",  lambda: sudoku_backtrack(p, CAP, mrv=True)),
        ]
        for i, (label, fn) in enumerate(methods):
            sol, st = fn()
            res = "gave up" if st["aborted"] else str(valid_sudoku(sol))
            print(f"{name if i == 0 else '':<8}{label:<26}{_fmt_calls(st):>10}"
                  f"{st['time'] * 1000:>12.2f}{res:>10}")
    print("\nSolution of the 'hard' puzzle:")
    print_grid(sudoku_dlx(PUZZLES["hard"])[0])


def run_queens(max_n=10):
    print("\n" + "=" * 70)
    print("N-QUEENS: count ALL solutions")
    print("=" * 70)
    print(f"{'N':>3}{'#sol':>7}  {'method':<20}{'calls':>10}{'time (ms)':>12}")
    for n in range(4, max_n + 1):
        for i, (label, fn) in enumerate([
                ("DLX (min column)",   lambda: queens_dlx(n, "min")),
                ("DLX (first column)", lambda: queens_dlx(n, "first")),
                ("Backtracking",       lambda: queens_backtrack(n))]):
            sols, st = fn()
            assert len(sols) == KNOWN_COUNTS[n]
            print(f"{n if i == 0 else '':>3}{len(sols) if i == 0 else '':>7}  "
                  f"{label:<20}{st['calls']:>10}{st['time'] * 1000:>12.2f}")
    print("\nOne 8-queens solution (found by DLX):")
    print_board(queens_dlx(8, "min", limit=1)[0][0])


def run_heuristic(max_n=10):
    print("\n" + "=" * 70)
    print("HEURISTIC ANALYSIS: search-tree size, min-column vs first-column")
    print("=" * 70)
    print(f"{'N':>3}{'calls(min)':>13}{'calls(first)':>14}{'ratio':>8}")
    for n in range(4, max_n + 1):
        _, a = queens_dlx(n, "min")
        _, b = queens_dlx(n, "first")
        print(f"{n:>3}{a['calls']:>13}{b['calls']:>14}{b['calls'] / a['calls']:>8.2f}")
    print()
    print(f"{'puzzle':<8}{'calls(min)':>13}{'calls(first)':>14}{'ratio':>8}")
    for name, p in PUZZLES.items():
        _, a = sudoku_dlx(p, "min", CAP)
        _, b = sudoku_dlx(p, "first", CAP)
        ratio = (f">{CAP / a['calls']:.0f}" if b["aborted"]
                 else f"{b['calls'] / a['calls']:.2f}")
        print(f"{name:<8}{a['calls']:>13}{_fmt_calls(b):>14}{ratio:>8}")


def run_pentomino():
    print("\n" + "=" * 70)
    print("PENTOMINO TILING (12 pieces on a 60-cell board)")
    print("=" * 70)
    boards, st = pentomino_dlx(6, 10, limit=1)
    print(f"6x10: first tiling found in {st['time'] * 1000:.1f} ms, "
          f"{st['calls']} calls")
    for row in boards[0]:
        print(" ".join(row))
    boards, st = pentomino_dlx(3, 20, limit=None)
    print(f"\n3x20: {len(boards)} tilings in total (2 up to symmetry), "
          f"{st['calls']} calls, {st['time'] * 1000:.0f} ms")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    sys.setrecursionlimit(10000)
    if mode in ("all", "test"):
        run_tests()
    if mode in ("all", "example"):
        run_example()
    if mode in ("all", "sudoku"):
        run_sudoku()
    if mode in ("all", "queens"):
        run_queens()
    if mode in ("all", "heuristic"):
        run_heuristic()
    if mode in ("all", "pentomino"):
        run_pentomino()
