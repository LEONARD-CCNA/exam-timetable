"""The command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from timetable.check import Kindness, faults, kindness, read
from timetable.problem import BadInput, Problem, load
from timetable.solve import Impossible, Solver
from timetable.write import calendar, page, table


def about(k: Kindness) -> str:
    def share(n: int) -> str:
        return f"{n:5,}  ({100 * n / max(1, k.students):.1f}%)"

    rest = [n for d, n in k.shortest_rest.items() if d >= 2]
    return "\n".join(
        [
            f"  students                                 {k.students:5,}",
            f"  with two exams in a row                  {share(k.in_a_row)}",
            f"  with two exams on a day                  {share(k.two_in_a_day)}",
            f"  with three or more on a day              {share(k.three_in_a_day)}",
            f"  with a free day between all their exams  {share(sum(rest))}",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="timetable",
        description="Builds exam timetables without clashes, and spreads the exams of each student out.",
    )
    todo = parser.add_subparsers(dest="do", required=True)
    p = todo.add_parser("make", help="build a timetable from a folder")
    p.add_argument("folder")
    p.add_argument("--out", type=Path, default=Path("out"))
    p.add_argument("--seed", type=int, default=1, help="another seed gives another timetable")
    p.add_argument("--steps", type=int, default=150_000, help="more steps take longer and may find a kinder one")
    p = todo.add_parser("check", help="check a timetable, for example after changing it by hand")
    p.add_argument("folder")
    p.add_argument("timetable")
    p = todo.add_parser("student", help="one student's exams")
    p.add_argument("folder")
    p.add_argument("timetable")
    p.add_argument("student")
    p.add_argument("--ics", metavar="FILE", help="write them as a calendar file")
    a = parser.parse_args(argv)
    try:
        problem = load(a.folder)
        return {"make": do_make, "check": do_check, "student": do_student}[a.do](a, problem)
    except Impossible as e:
        print(f"There's no such timetable: {e}.", file=sys.stderr)
    except (BadInput, OSError) as e:
        print(e, file=sys.stderr)
    return 1


def do_make(a: argparse.Namespace, p: Problem) -> int:
    solver = Solver(p, a.seed)
    solver.check()
    clashes = sum(len(e.beside) for e in solver.exams) // 2
    print(
        f"{len(p.courses)} exams, {len({s for own in p.students.values() for s in own}):,} students, {len(p.slots)} slots, {len(p.rooms)} rooms. {clashes} pairs of exams can't be at the same time."
    )
    left = solver.build()
    first = kindness(p, {c: p.slots[s].start for c, s in solver.solution(left).slot.items()})
    solver.improve(a.steps)
    s = solver.solution(left)
    a.out.mkdir(parents=True, exist_ok=True)
    table(p, s, a.out / "timetable.csv")
    page(p, s, a.out / "index.html")
    print(f"\nThe first one without clashes:\n{about(first)}")
    print(f"\nAfter making it kinder:\n{about(kindness(p, {c: p.slots[i].start for c, i in s.slot.items()}))}")
    if s.left_over:
        print(
            f"\nThese didn't fit: {', '.join(s.left_over)}. There may be a way that wasn't found: try another --seed. Otherwise add a session or a room, or drop a rule."
        )
        return 1
    wrong = faults(p, read(a.out / "timetable.csv"))
    if wrong:
        raise AssertionError("the search made a mistake: " + "; ".join(wrong))
    print(f"\nChecked, no clashes. See {a.out / 'timetable.csv'} and {a.out / 'index.html'}")
    return 0


def do_check(a: argparse.Namespace, p: Problem) -> int:
    entries = read(a.timetable)
    wrong = faults(p, entries)
    print("\n".join(wrong) or "No clashes, everyone has a seat, and all the rules are kept.")
    print(about(kindness(p, {e.course: e.start for e in entries if e.course in p.courses})))
    return 1 if wrong else 0


def do_student(a: argparse.Namespace, p: Problem) -> int:
    own = {c for c, who in p.students.items() if a.student in who}
    if not own:
        raise BadInput(f'nobody called "{a.student}" is enrolled')
    entries = sorted((e for e in read(a.timetable) if e.course in own), key=lambda e: (e.start, e.course, e.room))
    exams = []
    for code in dict.fromkeys(e.course for e in entries):
        mine = [e for e in entries if e.course == code]
        exams.append(
            (code, p.courses[code].title, mine[0].start, p.courses[code].minutes, " or ".join(e.room for e in mine))
        )
    for code, title, start, minutes, room in exams:
        print(f"{start:%a} {start.day:2} {start:%b %H:%M}  {code:8} {title:24} {minutes} min  {room}")
    if a.ics:
        with open(a.ics, "w", encoding="utf-8", newline="") as f:
            f.write(calendar(p, exams))
    return 0
