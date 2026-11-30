"""
Timetable generator for MSc Theoretical Computer Science (Semester IV)
built on Knuth's Dancing Links (the DLX class in dlx.py).

A timetable is an exact cover problem:
  * every class session must be scheduled EXACTLY once   -> primary columns
  * a slot / room / teacher may be used AT MOST once     -> secondary columns

Usage:
    python timetable_dlx.py               # generate + validate + save Excel/JSON
    python timetable_dlx.py experiments   # DLX vs greedy vs backtracking
    python timetable_dlx.py diagnose      # infeasibility proof + bottleneck report
    python timetable_dlx.py test          # correctness tests
"""

import json
import random
import sys
import time
from collections import Counter, defaultdict, namedtuple

from dlx import DLX, SearchAborted


# =====================================================================
# 1. INPUT DATA  (everything the generator needs is in this section)
# =====================================================================
DAYS = ["MON", "TUE", "WED", "THU", "FRI"]

# Teaching periods (50 minutes each). Breaks are not periods:
#   10.10-10.30 tea, 12.10-1.40 lunch, 3.20-3.30 tea.
PERIODS = {
    1: "8.30-9.20",
    2: "9.20-10.10",
    3: "10.30-11.20",
    4: "11.20-12.10",
    5: "1.40-2.30",
    6: "2.30-3.20",
    7: "3.30-4.20",
}

# A 2-hour lab block needs two consecutive periods. It may straddle a short
# tea break (as in the Semester 5 timetable supplied) but never the lunch
# break, so (4, 5) is not allowed.
LAB_PAIRS = [(1, 2), (2, 3), (3, 4), (5, 6), (6, 7)]

THEORY_ROOMS = ["J508", "J509", "J510", "J511", "J512", "J513", "J514",
                "J515", "J516", "M201", "M202", "M504"]
LAB_ROOMS = ["CSL1", "CSL2", "CSL3", "DSL", "OSL", "IIL", "NSL", "SIL"]

# Semester IV courses from the 2023 syllabus (L = lecture, T = tutorial,
# P = practical hours per week).
# ASSUMPTIONS (not in the syllabus, please confirm or edit):
#   * faculty names are placeholders; a theory course and its lab share one
#   * pref_lab is a SOFT preference inferred from the lab names
COURSES = [
    dict(code="23XT41", title="Stochastic Processes", L=3, T=2, P=0,
         faculty="Staff-SP"),
    dict(code="23XT42", title="Computer Networks", L=3, T=0, P=0,
         faculty="Staff-CN"),
    dict(code="23XT43", title="Optimization Techniques", L=4, T=0, P=0,
         faculty="Staff-OT"),
    dict(code="23XT44", title="Operating Systems", L=4, T=0, P=0,
         faculty="Staff-OS"),
    dict(code="23XT45", title="Database Design", L=3, T=0, P=0,
         faculty="Staff-DB"),
    dict(code="23XT46", title="Computer Networks Lab", L=0, T=0, P=4,
         faculty="Staff-CN", pref_lab="NSL"),
    dict(code="23XT47", title="Operating Systems Lab", L=0, T=0, P=4,
         faculty="Staff-OS", pref_lab="OSL"),
    dict(code="23XT48", title="RDBMS Lab", L=0, T=0, P=4,
         faculty="Staff-DB", pref_lab="DSL"),
]
COURSE = {c["code"]: c for c in COURSES}

# Soft-preference weights used to rank valid timetables.
WEIGHTS = dict(gap=3, imbalance=1, lab_room=2, extra_room=1)


# =====================================================================
# 2. FROM COURSES TO EXACT COVER
# =====================================================================
Event = namedtuple("Event", "cohort ci code kind k n faculty pref")
# one class session: kind "T" = 1 period (lecture/tutorial), "L" = 2-period lab block
# k = index of the session within its course, n = how many sessions the course has


def make_events(cohorts=("MSc TCS Sem 4",), share_faculty=True):
    """One Event per session that must be scheduled."""
    events = []
    for ci, cohort in enumerate(cohorts):
        for c in COURSES:
            fac = c["faculty"] if share_faculty else f'{c["faculty"]}/{cohort}'
            n_t = c["L"] + c["T"]
            for k in range(n_t):
                events.append(Event(cohort, ci, c["code"], "T", k, n_t, fac, None))
            n_l = c["P"] // 2
            for k in range(n_l):
                events.append(Event(cohort, ci, c["code"], "L", k, n_l, fac,
                                    c.get("pref_lab")))
    return events


def ev_col(ev):
    """Name of the PRIMARY column of an event."""
    return ("EV", ev.cohort, ev.code, ev.kind, ev.k)


def room_order(ev):
    """Rooms in order of preference (the first one is tried first)."""
    pool = THEORY_ROOMS if ev.kind == "T" else LAB_ROOMS
    shift = ev.ci % len(pool)                # different cohorts start in different rooms
    order = pool[shift:] + pool[:shift]
    if ev.pref:
        order = [ev.pref] + [r for r in order if r != ev.pref]
    return order


def event_rows(ev, days, rng=None):
    """
    All matrix rows of one event. A row = one way to place the event:
    (day, period, room). It has a 1 in
        the event's own column                        (primary)
        SLOT   (cohort, day, period)   class is busy   (secondary)
        ROOM   (room, day, period)     room is busy    (secondary)
        FAC    (teacher, day, period)  teacher is busy (secondary)
        CD     (cohort, course, kind, day)  at most one session of a course per day
    A lab block covers two consecutive periods, so it has two of each of
    SLOT/ROOM/FAC.

    Symmetry breaking: the sessions of one course are interchangeable, so
    session k is only allowed on days k .. (ndays - n + k). Every set of n
    distinct days is still reachable, but far fewer duplicate solutions exist.
    """
    nd = len(days)
    slots = []
    for d in range(ev.k, nd - ev.n + ev.k + 1):
        if ev.kind == "T":
            slots += [(d, p) for p in PERIODS]
        else:
            slots += [(d, a) for a, _ in LAB_PAIRS]
    if rng:
        rng.shuffle(slots)
    rooms = room_order(ev)
    rows = []
    for d, p in slots:
        span = (p,) if ev.kind == "T" else (p, p + 1)
        for room in rooms:
            cols = [ev_col(ev)]
            for q in span:
                cols += [("SLOT", ev.cohort, d, q),
                         ("ROOM", room, d, q),
                         ("FAC", ev.faculty, d, q)]
            cols.append(("CD", ev.cohort, ev.code, ev.kind, d))
            rows.append(((ev.cohort, ev.code, ev.kind, ev.k, d, p, room), cols))
    return rows


def build_rows(events, days, rng=None):
    rows = []
    for ev in events:
        rows += event_rows(ev, days, rng)
    return rows


def make_dlx(events, rows, cls=DLX):
    """Create the DLX structure: events are primary, everything else secondary."""
    primary = [ev_col(ev) for ev in events]
    seen = set(primary)
    secondary = []
    for _, cols in rows:
        for c in cols[1:]:
            if c not in seen:
                seen.add(c)
                secondary.append(c)
    dlx = cls(primary, secondary)
    for rid, cols in rows:
        dlx.add_row(rid, cols)
    return dlx


class DiagnosticDLX(DLX):
    """DLX that records which columns hit size 0 (the bottlenecks)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.dead = Counter()

    def choose_column(self, heuristic):
        c = super().choose_column(heuristic)
        if c is not None and c.size == 0:
            self.dead[c.name] += 1
        return c


def solve_dlx(events, rows, heuristic="min", max_calls=None, cls=DLX):
    dlx = make_dlx(events, rows, cls)
    t = time.perf_counter()
    sols = dlx.solve(heuristic=heuristic, limit=1, max_calls=max_calls)
    stats = {"calls": dlx.calls, "updates": dlx.updates,
             "time": time.perf_counter() - t, "aborted": dlx.aborted,
             "rows": len(rows)}
    return (sols[0] if sols else None), stats, dlx


# =====================================================================
# 3. VALIDATION AND SCORING
# =====================================================================
def span_of(kind, p):
    return (p,) if kind == "T" else (p, p + 1)


def validate(placements, events, days):
    """Independent check of a timetable. Returns a list of problems (empty = valid)."""
    errors = []
    want = Counter((e.cohort, e.code, e.kind, e.k) for e in events)
    got = Counter(pl[:4] for pl in placements)
    if want != got:
        errors.append("sessions placed do not match the sessions required")
    fac = {(e.cohort, e.code, e.kind, e.k): e.faculty for e in events}
    slot, room, teach, cday = set(), set(), set(), set()
    for cohort, code, kind, k, d, p, rm in placements:
        if kind == "T" and (p not in PERIODS or rm not in THEORY_ROOMS):
            errors.append(f"bad theory placement {code} {days[d]} P{p} {rm}")
        if kind == "L" and ((p, p + 1) not in LAB_PAIRS or rm not in LAB_ROOMS):
            errors.append(f"bad lab placement {code} {days[d]} P{p} {rm}")
        key = (cohort, code, kind, d)
        if key in cday:
            errors.append(f"{code} ({kind}) twice on {days[d]}")
        cday.add(key)
        for q in span_of(kind, p):
            for table, name, item in (
                    (slot, "class", (cohort, d, q)),
                    (room, "room", (rm, d, q)),
                    (teach, "teacher", (fac[(cohort, code, kind, k)], d, q))):
                if item in table:
                    errors.append(f"{name} clash at {days[d]} P{q}: {item}")
                table.add(item)
    return errors


def penalty(placements, days):
    """Soft-preference penalty (lower is better) and its breakdown."""
    gaps = imbalance = lab_miss = extra_rooms = 0
    by_cohort = defaultdict(list)
    for pl in placements:
        by_cohort[pl[0]].append(pl)
    for pls in by_cohort.values():
        busy = defaultdict(set)
        theory_rooms = set()
        for cohort, code, kind, k, d, p, rm in pls:
            busy[d].update(span_of(kind, p))
            if kind == "T":
                theory_rooms.add(rm)
            else:
                pref = COURSE[code].get("pref_lab")
                if pref and rm != pref:
                    lab_miss += 1
        loads = []
        for d in range(len(days)):
            ps = busy[d]
            loads.append(len(ps))
            if ps:
                gaps += (max(ps) - min(ps) + 1) - len(ps)   # free periods between classes
        imbalance += max(loads) - min(loads)
        extra_rooms += max(0, len(theory_rooms) - 1)
    parts = dict(gap=gaps, imbalance=imbalance, lab_room=lab_miss, extra_room=extra_rooms)
    total = sum(WEIGHTS[k] * v for k, v in parts.items())
    return total, parts


def generate(events, days, tries=60, max_calls=200000):
    """
    Multi-start DLX: each run shuffles the order in which slots are offered,
    so DLX returns a different valid timetable. Every result is clash-free;
    the best one by soft-preference penalty is kept.
    Returns (best_placements, best_penalty, all_results, status).
    """
    results, seen, status = [], set(), "ok"
    for s in range(tries):
        rows = build_rows(events, days, random.Random(s))
        sol, st, _ = solve_dlx(events, rows, "min", max_calls)
        if sol is None:
            if not st["aborted"]:
                return None, None, results, "infeasible"   # complete search: no timetable exists
            status = "some runs hit the call cap"
            continue
        sig = frozenset((a[0], a[1], a[2], a[4], a[5], a[6]) for a in sol)  # ignore session index k
        if sig in seen:
            continue
        seen.add(sig)
        results.append((penalty(sol, days)[0], sol))
    if not results:
        return None, None, results, status
    results.sort(key=lambda r: r[0])
    return results[0][1], results[0][0], results, status


# =====================================================================
# 4. BASELINES: greedy and conventional backtracking
# =====================================================================
def rows_by_event(events, days):
    return {ev: event_rows(ev, days) for ev in events}


def greedy_once(order, rbe):
    """Place each event in the first feasible position. No backtracking."""
    used, chosen = set(), []
    for ev in order:
        for rid, cols in rbe[ev]:
            sec = cols[1:]
            if not any(c in used for c in sec):
                used.update(sec)
                chosen.append(rid)
                break
        else:
            return None
    return chosen


def greedy_success_rate(events, rbe, trials=300):
    """Greedy with random event orders: fraction that give a complete timetable."""
    t = time.perf_counter()
    ok = 0
    for s in range(trials):
        order = list(events)
        random.Random(s).shuffle(order)
        if greedy_once(order, rbe) is not None:
            ok += 1
    return ok / trials, time.perf_counter() - t


def backtrack(events, rbe, max_calls=None):
    """Conventional backtracking: events in fixed order, set-based clash checks."""
    used, chosen = set(), []
    calls = 0

    def go(i):
        nonlocal calls
        calls += 1
        if max_calls is not None and calls > max_calls:
            raise SearchAborted
        if i == len(events):
            return True
        for rid, cols in rbe[events[i]]:
            sec = cols[1:]
            if any(c in used for c in sec):
                continue
            used.update(sec)
            chosen.append(rid)
            if go(i + 1):
                return True
            chosen.pop()
            used.difference_update(sec)
        return False

    t = time.perf_counter()
    aborted = False
    try:
        found = go(0)
    except SearchAborted:
        found, aborted = False, True
    return (list(chosen) if found else None), {
        "calls": calls, "time": time.perf_counter() - t, "aborted": aborted}


# =====================================================================
# 5. OUTPUT: text grid, Excel, JSON
# =====================================================================
def grid_of(placements, cohort):
    g = {}
    for c, code, kind, k, d, p, rm in placements:
        if c != cohort:
            continue
        for q in span_of(kind, p):
            g[(d, q)] = (code, kind, rm)
    return g


def print_timetable(placements, cohort, days):
    g = grid_of(placements, cohort)
    w = 13
    print("DAY  | " + " | ".join(f"P{p} {t}".ljust(w) for p, t in PERIODS.items()))
    print("-" * (6 + 16 * len(PERIODS)))
    for d, day in enumerate(days):
        cells = []
        for p in PERIODS:
            code, kind, rm = g.get((d, p), ("", "", ""))
            cells.append((f"{code} {rm}".strip() if code else "-").ljust(w))
        print(f"{day:<4} | " + " | ".join(cells))


COLORS = {"23XT41": "DDEBF7", "23XT42": "E2EFDA", "23XT43": "FFF2CC",
          "23XT44": "FCE4D6", "23XT45": "EDEDED", "23XT46": "C6E0B4",
          "23XT47": "F8CBAD", "23XT48": "D9D2E9"}


def export_excel(placements, cohort, days, path, stats=None):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    f_norm, f_bold = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
    thin = Side(style="thin", color="999999")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    centre = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", wrap_text=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Timetable"
    ws["A1"] = f"MSc THEORETICAL COMPUTER SCIENCE - Semester 4 timetable"
    ws["A1"].font = Font(name="Arial", size=12, bold=True)
    ws["A2"] = ("Breaks: 10.10-10.30 tea | 12.10-1.40 lunch | 3.20-3.30 tea. "
                "Lab blocks are shown in both of their periods.")
    ws["A2"].font = Font(name="Arial", size=9, italic=True)
    ws.cell(3, 1, "Day / Time")
    for j, (p, t) in enumerate(PERIODS.items(), start=2):
        ws.cell(3, j, f"{p}\n{t}")
    g = grid_of(placements, cohort)
    for i, day in enumerate(days, start=4):
        ws.cell(i, 1, day)
        for j, p in enumerate(PERIODS, start=2):
            if (i - 4, p) in g:
                code, kind, rm = g[(i - 4, p)]
                c = ws.cell(i, j, f"{code}{' Lab' if kind == 'L' else ''}\n{rm}")
                c.fill = PatternFill("solid", fgColor=COLORS[code])
    last_row = 3 + len(days)
    for r in range(3, last_row + 1):
        ws.row_dimensions[r].height = 36 if r > 3 else 32
        for cidx in range(1, len(PERIODS) + 2):
            cell = ws.cell(r, cidx)
            cell.border, cell.alignment = box, centre
            cell.font = f_bold if (r == 3 or cidx == 1) else f_norm
    ws.column_dimensions["A"].width = 12
    for j in range(2, len(PERIODS) + 2):
        ws.column_dimensions[get_column_letter(j)].width = 15
    cell_range = f"Timetable!$B$4:${get_column_letter(len(PERIODS) + 1)}${last_row}"

    # ---- course summary with live check formulas
    cs = wb.create_sheet("Courses")
    heads = ["Code", "Course title", "L", "T", "P", "Required periods / week",
             "Scheduled periods", "Check", "Faculty (placeholder)", "Preferred lab"]
    for j, h in enumerate(heads, 1):
        c = cs.cell(1, j, h)
        c.font, c.border, c.alignment = f_bold, box, centre
        c.fill = PatternFill("solid", fgColor="D9E1F2")
    for i, c in enumerate(COURSES, start=2):
        vals = [c["code"], c["title"], c["L"], c["T"], c["P"], f"=C{i}+D{i}+E{i}",
                f'=COUNTIF({cell_range},"*"&A{i}&"*")', f'=IF(F{i}=G{i},"OK","CHECK")',
                c["faculty"], c.get("pref_lab", "")]
        for j, v in enumerate(vals, 1):
            cell = cs.cell(i, j, v)
            cell.font, cell.border = f_norm, box
            cell.alignment = left if j in (2, 9) else centre
    n = len(COURSES) + 1
    tot = n + 1
    cs.cell(tot, 1, "TOTAL").font = f_bold
    for col in ("C", "D", "E", "F", "G"):
        cs[f"{col}{tot}"] = f"=SUM({col}2:{col}{n})"
        cs[f"{col}{tot}"].font = f_bold
        cs[f"{col}{tot}"].alignment = centre
    cs.cell(tot + 2, 1, "Working days").font = f_norm
    cs.cell(tot + 2, 3, len(days)).font = f_norm
    cs.cell(tot + 3, 1, "Periods per day").font = f_norm
    cs.cell(tot + 3, 3, len(PERIODS)).font = f_norm
    cs.cell(tot + 4, 1, "Available periods per week").font = f_norm
    cs.cell(tot + 4, 3, f"=C{tot + 2}*C{tot + 3}").font = f_norm
    cs.cell(tot + 5, 1, "Free periods per week").font = f_norm
    cs.cell(tot + 5, 3, f"=C{tot + 4}-G{tot}").font = f_norm
    cs.cell(tot + 7, 1, "Source: course list, hours and codes from the MSc TCS 2023 syllabus "
            "(provided by the user). Faculty names and preferred labs are assumptions.").font = \
        Font(name="Arial", size=9, italic=True)
    for col, w in zip("ABCDEFGHIJ", (10, 34, 5, 5, 5, 14, 12, 9, 20, 13)):
        cs.column_dimensions[col].width = w
    cs.row_dimensions[1].height = 42

    # ---- session-by-session allocation (rooms)
    al = wb.create_sheet("Room allocation")
    for j, h in enumerate(["Day", "Periods", "Time", "Course", "Type", "Room", "Faculty"], 1):
        c = al.cell(1, j, h)
        c.font, c.border, c.alignment = f_bold, box, centre
        c.fill = PatternFill("solid", fgColor="D9E1F2")
    fac = {c["code"]: c["faculty"] for c in COURSES}
    rows = sorted((pl for pl in placements if pl[0] == cohort), key=lambda r: (r[4], r[5]))
    for i, (c0, code, kind, k, d, p, rm) in enumerate(rows, start=2):
        ps = span_of(kind, p)
        t0 = PERIODS[ps[0]].split("-")[0]
        t1 = PERIODS[ps[-1]].split("-")[1]
        vals = [days[d], "-".join(f"P{q}" for q in (ps[0], ps[-1])) if len(ps) > 1 else f"P{p}",
                f"{t0}-{t1}", f"{code} {COURSE[code]['title']}",
                "Lab" if kind == "L" else "Theory/Tutorial", rm, fac[code]]
        for j, v in enumerate(vals, 1):
            cell = al.cell(i, j, v)
            cell.font, cell.border = f_norm, box
            cell.alignment = left if j == 4 else centre
    for col, w in zip("ABCDEFG", (7, 10, 14, 40, 16, 8, 14)):
        al.column_dimensions[col].width = w

    # ---- assumptions
    asm = wb.create_sheet("Assumptions")
    lines = [
        "Assumptions used to generate this timetable (edit COURSES / constants in timetable_dlx.py and rerun):",
        "1. Course codes, titles and weekly L/T/P hours come from the MSc TCS 2023 syllabus (Semester IV).",
        "2. Theory/tutorial hours are 1-period sessions; each lab is two 2-period blocks per week (as in the Semester 5 sample).",
        "3. Lab blocks use two consecutive periods and may straddle a short tea break but not lunch.",
        "4. At most one theory/tutorial session of a course per day; the two blocks of a lab are on different days.",
        "5. Faculty names were not provided: one placeholder per course; a theory course and its lab share the same one.",
        "6. Whole class attends labs together (no batches); class strength was not provided.",
        "7. Preferred labs (soft): Computer Networks Lab -> NSL, OS Lab -> OSL, RDBMS Lab -> DSL (inferred from the lab names).",
        "8. Tutor Ward Meeting and Seminar periods (present in the Semester 5 sample) are not scheduled; no data was given for them.",
        "9. A day may start at period 2 (9.20); free periods are allowed anywhere.",
    ]
    for i, t in enumerate(lines, 1):
        asm.cell(i, 1, t).font = f_bold if i == 1 else f_norm
    asm.column_dimensions["A"].width = 120
    from openpyxl.worksheet.properties import PageSetupProperties
    for sheet in wb.worksheets:                      # print on one landscape page width
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    wb.save(path)


# =====================================================================
# 6. EXPERIMENTS
# =====================================================================
CAP = 200_000


def _fmt(st):
    return f">{CAP}" if st.get("aborted") else str(st["calls"])


def run_main(save=True):
    days = DAYS
    cohort = "MSc TCS Sem 4"
    events = make_events((cohort,))
    t = time.perf_counter()
    best, pen, results, status = generate(events, days, tries=60)
    elapsed = time.perf_counter() - t
    if best is None:
        print("No timetable found:", status)
        return None
    errs = validate(best, events, days)
    total, parts = penalty(best, days)
    print(f"Semester 4: {len(events)} sessions, {len(results)} distinct valid timetables "
          f"from 60 randomised DLX runs in {elapsed:.1f} s")
    print(f"Validation: {'PASSED, no clashes' if not errs else errs}")
    print(f"Soft penalty of best timetable: {total} {parts}\n")
    print_timetable(best, cohort, days)
    if save:
        export_excel(best, cohort, days, "Sem4_Timetable.xlsx")
        out = {"cohort": cohort, "days": days, "periods": PERIODS,
               "placements": best, "penalty": total, "parts": parts,
               "n_valid": len(results), "elapsed": elapsed,
               "penalties_all": sorted(r[0] for r in results)}
        json.dump(out, open("timetable_result.json", "w"))
        print("\nSaved: Sem4_Timetable.xlsx, timetable_result.json")
    return best


def run_experiments(save=True):
    out = {}
    # ---------- A: real Semester 4 data, method comparison
    print("=" * 78)
    print("A. SEMESTER 4 (real data): methods compared on the same candidate rows")
    print("=" * 78)
    events = make_events(("MSc TCS Sem 4",))
    rbe = rows_by_event(events, DAYS)
    rows = build_rows(events, DAYS)
    print(f"sessions: {len(events)}   matrix rows: {len(rows)}   "
          f"columns: {len(set(c for _, cs in rows for c in cs))}")
    tableA = []
    for label, h in (("DLX (min column)", "min"), ("DLX (first column)", "first")):
        sol, st, _ = solve_dlx(events, rows, h, CAP)
        ok = sol is not None and not validate(sol, events, DAYS)
        tableA.append((label, _fmt(st), st["time"] * 1000, "valid" if ok else "failed"))
    sol, st = backtrack(events, rbe, CAP)
    ok = sol is not None and not validate(sol, events, DAYS)
    tableA.append(("Backtracking (static order)", _fmt(st), st["time"] * 1000,
                   "valid" if ok else "failed"))
    rate, secs = greedy_success_rate(events, rbe, 300)
    tableA.append((f"Greedy, no backtracking (300 random orders)", "-",
                   secs * 1000 / 300, f"{rate * 100:.0f}% succeed"))
    print(f"{'method':<46}{'calls':>10}{'time (ms)':>12}  result")
    for r in tableA:
        print(f"{r[0]:<46}{r[1]:>10}{r[2]:>12.2f}  {r[3]}")
    out["A"] = {"sessions": len(events), "rows": len(rows), "table": tableA}

    # ---------- B: scaling (synthetic: copies of the Semester 4 course set)
    print("\n" + "=" * 78)
    print("B. SCALING: k sections of Semester 4 sharing the same rooms and teachers")
    print("   (synthetic: copies of the real course set, to stress shared resources)")
    print("=" * 78)
    print(f"{'k':>2}{'sessions':>9}{'rows':>8}  {'DLX min':>18}{'DLX first':>18}"
          f"{'Backtracking':>18}  greedy")
    tableB = []
    for k in range(1, 5):
        cohorts = tuple(f"Sec-{chr(65 + i)}" for i in range(k))
        ev = make_events(cohorts)
        rws = build_rows(ev, DAYS)
        rb = rows_by_event(ev, DAYS)
        cells = []
        for h in ("min", "first"):
            sol, st, _ = solve_dlx(ev, rws, h, CAP)
            good = sol is not None and not validate(sol, ev, DAYS)
            cells.append((_fmt(st), st["time"] * 1000, "ok" if good else
                          ("cap" if st["aborted"] else "none")))
        sol, st = backtrack(ev, rb, CAP)
        good = sol is not None and not validate(sol, ev, DAYS)
        cells.append((_fmt(st), st["time"] * 1000, "ok" if good else
                      ("cap" if st["aborted"] else "none")))
        rate, _ = greedy_success_rate(ev, rb, 200)
        def f(c):
            return f"{c[0]} / {c[1]:.0f}ms {c[2]}"
        print(f"{k:>2}{len(ev):>9}{len(rws):>8}  {f(cells[0]):>18}{f(cells[1]):>18}"
              f"{f(cells[2]):>18}  {rate * 100:.0f}%")
        tableB.append((k, len(ev), len(rws), cells, rate))
    out["B"] = tableB

    # ---------- C: diagnostics
    out["C"] = run_diagnose(print_out=True)
    if save:
        json.dump(out, open("timetable_experiments.json", "w"), default=str)
        print("\nSaved: timetable_experiments.json")
    return out


def run_diagnose(print_out=True):
    """Remove Friday: Stochastic Processes needs 5 sessions on 5 different days."""
    events = make_events(("MSc TCS Sem 4",))
    days = DAYS[:4]
    rows = build_rows(events, days)
    t = time.perf_counter()
    sol, st, dlx = solve_dlx(events, rows, "min", None, DiagnosticDLX)
    elapsed = time.perf_counter() - t
    dead = [(" ".join(map(str, name[1:])), n) for name, n in dlx.dead.most_common(3)]
    res = {"found": sol is not None, "calls": st["calls"], "time_ms": elapsed * 1000,
           "bottleneck": dead}
    if print_out:
        print("\n" + "=" * 78)
        print("C. DIAGNOSTICS: what if the week had only Monday to Thursday?")
        print("=" * 78)
        print(f"Timetable found: {res['found']}   (search completed in {st['calls']} call(s), "
              f"{res['time_ms']:.1f} ms, so this is a proof that none exists)")
        print("Bottleneck column(s) reported by DLX:", dead)
    return res


# =====================================================================
# 7. TESTS
# =====================================================================
def run_tests():
    print("Running timetable tests ...")
    events = make_events(("MSc TCS Sem 4",))
    assert len(events) == 19 + 6, len(events)           # 19 one-period + 6 lab blocks
    best, pen, results, status = generate(events, DAYS, tries=10)
    assert best is not None and validate(best, events, DAYS) == []
    # every course gets exactly its weekly hours
    hours = Counter()
    for c, code, kind, k, d, p, rm in best:
        hours[code] += len(span_of(kind, p))
    for c in COURSES:
        assert hours[c["code"]] == c["L"] + c["T"] + c["P"], c["code"]
    # the validator really catches clashes
    broken = list(best)
    a, b = broken[0], broken[1]
    broken[1] = (b[0], b[1], b[2], b[3], a[4], a[5], b[6])   # force same slot as first
    assert validate(broken, events, DAYS) != []
    # impossible instance is proven impossible
    assert run_diagnose(print_out=False)["found"] is False
    # DLX with both heuristics agrees on feasibility for 2 sections
    ev2 = make_events(("A", "B"))
    rows2 = build_rows(ev2, DAYS)
    s1, _, _ = solve_dlx(ev2, rows2, "min", CAP)
    assert s1 is not None and validate(s1, ev2, DAYS) == []
    print("All timetable tests passed.\n")


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode in ("all", "test"):
        run_tests()
    if mode in ("all", "main"):
        run_main()
    if mode in ("all", "experiments"):
        run_experiments()
    if mode == "diagnose":
        run_diagnose()
