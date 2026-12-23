"""Small problems are also solved by trying everything, and the answers have to agree."""

from __future__ import annotations

import random
from datetime import datetime
from itertools import product

import pytest
from conftest import problem

from timetable.check import Entry, faults
from timetable.problem import Course, Problem, Room, Rules
from timetable.rooms import seat
from timetable.solve import Impossible, Solution, Solver, Weights, solve
from timetable.write import rows


def entries(p: Problem, s: Solution) -> list[Entry]:
    return [Entry(code, start, room, n) for code, _, start, _, room, n in rows(p, s)]


def cost(p: Problem, slot: dict[str, int]) -> int:
    """How unkind it is, counted student by student."""
    w, total = Weights(), 0
    for s in {s for who in p.students.values() for s in who}:
        own = sorted(slot[c] for c in p.courses if s in p.students[c])
        for i, a in enumerate(own):
            for b in own[i + 1 :]:
                days = (p.slots[b].start.date() - p.slots[a].start.date()).days
                total += w.next_day if days == 1 else 0 if days else w.in_a_row if b == a + 1 else w.same_day
    return total


def by_trying_everything(p: Problem) -> int | None:
    """The best cost there is, or None if there's no timetable."""
    best = None
    codes = list(p.courses)
    for choice in product(range(len(p.slots)), repeat=len(codes)):
        slot = dict(zip(codes, choice, strict=True))
        there = [[c for c in codes if slot[c] == i] for i in range(len(p.slots))]
        if any(seat(p, cs) is None for cs in there):
            continue
        s = Solution(slot)
        if not faults(p, entries(p, s)):
            c = cost(p, slot)
            best = c if best is None else min(best, c)
    return best


def draw(rng: random.Random) -> Problem:
    codes = [f"C{i}" for i in range(rng.randint(3, 6))]
    takes = {c: "".join(rng.sample("abcdefgh", rng.randint(1, 4))) for c in codes}
    rules = Rules(share_rooms=rng.random() < 0.7)
    n = 4
    if rng.random() < 0.5:
        rules.allowed[rng.choice(codes)] = set(rng.sample(range(n), rng.randint(1, 3)))
    if rng.random() < 0.4:
        a, b = rng.sample(codes, 2)
        rules.before.append((a, b))
    if rng.random() < 0.3:
        rules.together.append(rng.sample(codes, 2))
    more = {c: Course(c, "", 120, lecturer=rng.choice(["", "", "X", "Y"])) for c in codes}
    return problem(takes, rooms=[Room("Hall", rng.randint(4, 8)), Room("Small", 2)], rules=rules, **more)


@pytest.mark.parametrize("seed", range(120))
def test_as_good_as_trying_everything(seed: int) -> None:
    p = draw(random.Random(seed))
    best = by_trying_everything(p)
    try:
        s = solve(p, steps=4000)
    except Impossible:
        assert best is None
        return
    if s.left_over:
        assert best is None
    else:
        assert faults(p, entries(p, s)) == []
        assert best == cost(p, s.slot)


def test_the_seeds_above_cover_both_kinds() -> None:
    kinds = [by_trying_everything(draw(random.Random(seed))) is None for seed in range(120)]
    assert 15 < sum(kinds) < 105


def test_the_running_total_is_right() -> None:
    """The search only adds up changes. After thousands of them the sum still has to be the real cost."""
    rng = random.Random(3)
    takes = {f"C{i}": "".join(rng.sample("abcdefghijklmnopqrstuvwxyz", 8)) for i in range(16)}
    p = problem(takes, days=7, sessions=3, rooms=[Room("Hall", 40)])
    solver = Solver(p, 1)
    assert solver.build() == []
    first = solver.total()
    seen: list[int] = []
    solver.improve(20_000, lambda _, best: seen.append(best))
    s = solver.solution([])
    assert seen[-1] == solver.total() == cost(p, s.slot) < first
    assert faults(p, entries(p, s)) == []


def test_the_same_seed_gives_the_same_timetable() -> None:
    p = draw(random.Random(5))
    assert solve(p, seed=4, steps=500).slot == solve(p, seed=4, steps=500).slot


def test_a_tight_one_that_needs_throwing_out() -> None:
    """Groups of 9 students who take all 9 exams of their group, 9 slots, and one link between each two groups."""
    takes: dict[str, set[str]] = {f"{g}{i}": {f"{g}{n}" for n in range(9)} for g in "ABCD" for i in range(9)}
    for g, h in ("AB", "BC", "CD", "AC"):
        for i in range(8):
            takes[f"{g}{i}"].add(f"{g}{h}{i}")
            takes[f"{h}{i}"].add(f"{g}{h}{i}")
    p = problem({}, days=3, sessions=3, rooms=[Room("Hall", 100)])
    p.courses = {c: Course(c, "", 60) for c in takes}
    p.students = takes
    s = solve(p, steps=0)
    assert s.left_over == [] and faults(p, entries(p, s)) == []


@pytest.mark.parametrize(
    ("p", "says"),
    [
        (problem({c: "a" for c in "VWXYZ"}), "each two of these 5 exams"),
        (
            problem({"A": "a", "B": "a", "C": "a", "D": "x"}, rules=Rules(allowed={c: {0, 1} for c in "ABC"})),
            "each two of these 3 exams .* only 2 for them: A, B, C",
        ),
        (problem({"A": "abc"}, rooms=[Room("Hall", 2)]), "aren't enough seats"),
        (
            problem({c: "abc"[i] * 1 for i, c in enumerate("ABC")}, days=1, rooms=[Room("Hall", 1)]),
            "3 seats are needed, and 2 slots have only 2",
        ),
        (problem({"A": "a"}, A=Course("A", "", 240)), "no session is that long"),
        (
            problem({"A": "a", "B": "b"}, rules=Rules(before=[("A", "B"), ("B", "A")])),
            "A has to come after B|B has to come after A|circle",
        ),
        (problem({"A": "a", "B": "ab"}, rules=Rules(together=[["A", "B"]])), "a takes more than one"),
        (problem({"A": "a"}, rules=Rules(allowed={"A": set()})), "leave no slot for A"),
        (problem({"A": "a"}, A=Course("A", "", 60, kind="lab")), "aren't enough seats"),
    ],
)
def test_it_says_why_it_cant_be_done(p: Problem, says: str) -> None:
    with pytest.raises(Impossible, match=says):
        solve(p)


def test_rooms() -> None:
    rooms = [Room("Big", 50), Room("Middle", 30), Room("Small", 10), Room("Lab", 20, "lab")]
    p = problem({"X": "", "Y": "", "L": ""}, rooms=rooms, L=Course("L", "", 60, kind="lab"))
    p.students = {"X": set(map(str, range(28))), "Y": set(map(str, range(55))), "L": set("abc")}
    assert seat(p, ["X"]) == {"X": [("Middle", 28)]}  # the smallest that holds them
    assert seat(p, ["Y"]) == {"Y": [("Big", 50), ("Small", 5)]}
    assert seat(p, ["X", "Y", "L"]) == {"Y": [("Big", 50), ("Small", 5)], "X": [("Middle", 28)], "L": [("Lab", 3)]}
    p.students["X"] = set(map(str, range(35)))
    both = seat(p, ["X", "Y"])
    assert both and sum(n for _, n in both["X"]) == 35
    p.rules.share_rooms = False
    assert seat(p, ["X", "Y"]) is None


def test_the_checker_sees_everything() -> None:
    rules = Rules(allowed={"C": {0, 1}}, together=[["A", "D"]], before=[("A", "B")])
    more = {"B": Course("B", "", 120, "Prof"), "C": Course("C", "", 120, "Prof"), "E": Course("E", "", 60, kind="lab")}
    p = problem(
        {"A": "ab", "B": "ac", "C": "d", "D": "e", "E": "f"},
        rooms=[Room("Hall", 3), Room("Lab", 5, "lab")],
        rules=rules,
        **more,
    )
    t = [s.start for s in p.slots]
    good = {
        "A": (t[0], "Hall", 2),
        "D": (t[0], "Hall", 1),
        "B": (t[2], "Hall", 2),
        "C": (t[1], "Hall", 1),
        "E": (t[0], "Lab", 1),
    }

    def wrong(**change: tuple[datetime, str, int] | None) -> str:
        return "\n".join(faults(p, [Entry(c, *e) for c, e in {**good, **change}.items() if e]))

    assert wrong() == ""
    assert "student a has A and B at the same time" in wrong(B=(t[0], "Hall", 2))
    assert "Hall has 3 seats and 5 students" in wrong(B=(t[0], "Hall", 2))
    assert "A has to come before B" in wrong(A=(t[3], "Hall", 2), D=(t[3], "Hall", 1))
    assert "A, D have to be at the same time" in wrong(D=(t[1], "Hall", 1))
    assert "lecturer Prof has B and C at the same time" in wrong(B=(t[1], "Hall", 2))
    assert "C isn't allowed at Tue 13 Apr 09:00" in wrong(C=(t[2], "Hall", 1))
    assert "E isn't in the timetable" in wrong(E=None)
    assert "wrong kind of room" in wrong(E=(t[1], "Hall", 1))
    assert "B has 2 students and seats for 1" in wrong(B=(t[2], "Hall", 1))
    assert "when there's no session" in wrong(C=(t[1].replace(hour=7), "Hall", 1))
    assert "isn't one of the rooms" in wrong(C=(t[1], "Garden", 1))
    p.rules.share_rooms = False
    assert "is shared" in wrong()
