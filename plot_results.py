"""
Generates report figures from the experiments in dlx.py.
Run:  python plot_results.py      (needs matplotlib)
Outputs: queens_calls.png, queens_time.png, heuristic_ratio.png, sudoku_calls.png
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from dlx import (queens_dlx, queens_backtrack, sudoku_dlx, sudoku_backtrack,
                 PUZZLES)

NS = list(range(4, 11))
CAP = 300_000

dlx_min = [queens_dlx(n, "min")[1] for n in NS]
dlx_first = [queens_dlx(n, "first")[1] for n in NS]
bt = [queens_backtrack(n)[1] for n in NS]

# 1. search-tree size (calls) for N-Queens
plt.figure(figsize=(6, 4))
plt.plot(NS, [s["calls"] for s in dlx_min], "o-", label="DLX (min column)")
plt.plot(NS, [s["calls"] for s in dlx_first], "s--", label="DLX (first column)")
plt.plot(NS, [s["calls"] for s in bt], "^:", label="Backtracking")
plt.yscale("log"); plt.xlabel("N"); plt.ylabel("recursive calls (log scale)")
plt.title("N-Queens: search-tree size"); plt.legend(); plt.grid(alpha=.3)
plt.tight_layout(); plt.savefig("queens_calls.png", dpi=160); plt.close()

# 2. running time for N-Queens
plt.figure(figsize=(6, 4))
plt.plot(NS, [s["time"] * 1000 for s in dlx_min], "o-", label="DLX (min column)")
plt.plot(NS, [s["time"] * 1000 for s in dlx_first], "s--", label="DLX (first column)")
plt.plot(NS, [s["time"] * 1000 for s in bt], "^:", label="Backtracking")
plt.yscale("log"); plt.xlabel("N"); plt.ylabel("time in ms (log scale)")
plt.title("N-Queens: running time (pure Python)"); plt.legend(); plt.grid(alpha=.3)
plt.tight_layout(); plt.savefig("queens_time.png", dpi=160); plt.close()

# 3. effect of the heuristic: calls(first) / calls(min)
plt.figure(figsize=(6, 4))
plt.plot(NS, [f["calls"] / m["calls"] for f, m in zip(dlx_first, dlx_min)], "o-")
plt.axhline(1, color="gray", lw=.8)
plt.xlabel("N"); plt.ylabel("calls(first) / calls(min)")
plt.title("Min-column heuristic: search-tree reduction"); plt.grid(alpha=.3)
plt.tight_layout(); plt.savefig("heuristic_ratio.png", dpi=160); plt.close()

# 4. Sudoku calls per method (bars, capped methods shown at the cap)
names = list(PUZZLES)
methods = {
    "DLX (min)":      lambda p: sudoku_dlx(p, "min", CAP)[1],
    "DLX (first)":    lambda p: sudoku_dlx(p, "first", CAP)[1],
    "Backtrack naive": lambda p: sudoku_backtrack(p, CAP)[1],
    "Backtrack MRV":  lambda p: sudoku_backtrack(p, CAP, mrv=True)[1],
}
w = 0.2
plt.figure(figsize=(7, 4))
for k, (label, fn) in enumerate(methods.items()):
    vals = [fn(PUZZLES[n])["calls"] for n in names]
    plt.bar([i + k * w for i in range(len(names))], vals, w, label=label)
plt.yscale("log")
plt.xticks([i + 1.5 * w for i in range(len(names))], names)
plt.ylabel(f"recursive calls (log scale, cap = {CAP})")
plt.title("Sudoku: search-tree size"); plt.legend(fontsize=8)
plt.tight_layout(); plt.savefig("sudoku_calls.png", dpi=160); plt.close()
print("Saved: queens_calls.png, queens_time.png, heuristic_ratio.png, sudoku_calls.png")
