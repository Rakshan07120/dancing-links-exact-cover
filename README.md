# Dancing Links for Exact Cover

A three-member collaborative project implementing Knuth’s Algorithm X with Dancing Links (DLX), with exact-cover models for Sudoku, N-Queens, pentomino tiling, and academic timetable generation.

## Core implementation

`dlx.py` implements circular doubly linked nodes, reversible cover/uncover operations, primary constraints (exactly once), and secondary constraints (at most once). It includes minimum-column and first-column search strategies, conventional backtracking baselines, correctness tests, and experiments measuring recursive calls, pointer updates, and elapsed time.

## Getting started

Use Python 3.8 or newer. The core solver uses only the Python standard library.

```bash
git clone https://github.com/Rakshan07120/dancing-links-exact-cover.git
cd dancing-links-exact-cover
python dlx.py test
python dlx.py example
```

| Command | Purpose |
| --- | --- |
| `python dlx.py` | Run correctness tests and all core experiments |
| `python dlx.py sudoku` | Compare Sudoku solvers |
| `python dlx.py queens` | Count N-Queens solutions and compare solvers |
| `python dlx.py heuristic` | Compare column-selection strategies |
| `python dlx.py pentomino` | Solve pentomino tiling problems |

The Sudoku experiments apply a search-call budget to slower methods; aborted runs are reported explicitly. Timing varies by machine.

## Timetable and plotting components

These components were completed as part of the collaborative project and will be added by their respective contributors in separate commits. Commands below become available after those files are committed.

```bash
python -m pip install -r requirements.txt
python timetable_dlx.py
python timetable_dlx.py test
python timetable_dlx.py experiments
python timetable_dlx.py diagnose
python plot_results.py
```

`openpyxl` supports timetable Excel export; `matplotlib` supports experiment plots. The timetable script models sessions as primary constraints and slot, room, and teacher conflicts as secondary constraints. Its input includes documented assumptions and placeholder faculty names.

## Contributors

This project was completed collaboratively by three members. The following table records the agreed file commit allocation, rather than claiming exclusive authorship of the collaborative work. Each member will commit their assigned files through their own GitHub account.

| Contributor | GitHub | Assigned files |
| --- | --- | --- |
| Rakshan Udhayakumar | [@Rakshan07120](https://github.com/Rakshan07120) | `dlx.py`, `requirements.txt`, `README.md`, `.gitignore` |
| Sathyaa Nandhagopal | [@sathyaanandhagopal21-ux](https://github.com/sathyaanandhagopal21-ux) | `timetable_dlx.py`, `Sem4_Timetable.xlsx`, `timetable_result.json`, `timetable_experiments.json` |
| Mikhul JSR | [@24pt15-arch](https://github.com/24pt15-arch) | `plot_results.py`, `queens_calls.png`, `queens_time.png`, `heuristic_ratio.png`, `sudoku_calls.png` |

## Reference

Donald E. Knuth, *Dancing Links*. This project implements the Algorithm X and Dancing Links techniques described in that work and applies them to the problems above.
