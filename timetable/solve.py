"""
Looks for a timetable in three steps: check whether it can be done at all, find one without clashes, and make it kinder.

Exams that share a student can't be at the same time. So this is the colouring of a map, with exams for countries and
slots for colours. That's a hard problem in general: no known way is always fast. In practice, good guesses and patience
go a long way.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import combinations

from timetable.problem import Problem
from timetable.rooms import seat


class Impossible(Exception):
    """There's no such timetable, and here's why."""


@dataclass
class Weights:
    """How bad it is for one student to have two exams so close."""

    in_a_row: int = 16
    same_day: int = 8
    next_day: int = 2


@dataclass
class Solution:
    slot: dict[str, int]
    left_over: list[str] = field(default_factory=list)
    """What didn't fit. Only if nothing better was found in the time."""


@dataclass
class Exam:
    """One course, or several that must be written together."""

    courses: list[str]
    slots: set[int]
    beside: dict[int, int] = field(default_factory=dict)
    """Exams that can't be at the same time, with how many students they share (0 if it's only the lecturer)."""


class Solver:
    def __init__(self, p: Problem, seed: int = 1, weights: Weights | None = None) -> None:
        self.p, self.rng = p, random.Random(seed)
        self.exams = self._exams()
        self.of = {c: i for i, e in enumerate(self.exams) for c in e.courses}
        self.order = [(self.of[a], self.of[b]) for a, b in p.rules.before]
        self.linked: dict[int, list[tuple[int, int]]] = {}
        """For each exam, the others whose order matters: 1 if they come later, -1 if they come earlier."""
        for a, b in self.order:
            self.linked.setdefault(a, []).append((b, 1))
            self.linked.setdefault(b, []).append((a, -1))
        self.cost = self._costs(weights or Weights())
        self.slot = [-1] * len(self.exams)
        self.there: list[set[int]] = [set() for _ in p.slots]

    # ---- Setting up

    def _exams(self) -> list[Exam]:
        p = self.p
        parent = {c: c for c in p.courses}

        def root(c: str) -> str:
            while parent[c] != c:
                c = parent[c]
            return c

        for group in p.rules.together:
            for c in group[1:]:
                parent[root(c)] = root(group[0])
        groups: dict[str, list[str]] = {}
        for c in p.courses:
            groups.setdefault(root(c), []).append(c)
        exams = [Exam(cs, set.intersection(*(p.fits(c) for c in cs))) for cs in groups.values()]
        takes: dict[str, set[int]] = {}
        teaches: dict[str, set[int]] = {}
        for i, e in enumerate(exams):
            for c in e.courses:
                for s in p.students[c]:
                    takes.setdefault(s, set()).add(i)
                if p.courses[c].lecturer:
                    teaches.setdefault(p.courses[c].lecturer, set()).add(i)
        shared = Counter(pair for own in takes.values() for pair in combinations(sorted(own), 2))
        for own in teaches.values():
            shared.update(dict.fromkeys(combinations(sorted(own), 2), 0))
        for (a, b), n in shared.items():
            exams[a].beside[b] = exams[b].beside[a] = n
        return exams

    def _costs(self, w: Weights) -> list[list[int]]:
        slots = self.p.slots
        out = [[0] * len(slots) for _ in slots]
        for a, b in combinations(range(len(slots)), 2):
            days = (slots[b].start.date() - slots[a].start.date()).days
            cost = (w.in_a_row if b == a + 1 else w.same_day) if days == 0 else w.next_day if days == 1 else 0
            out[a][b] = out[b][a] = cost
        return out

    # ---- Can it be done?

    def check(self) -> None:
        """Finds the plain reasons why there can't be a timetable. If it finds none, there may still not be one."""
        p = self.p
        for e in self.exams:
            name = " with ".join(e.courses)
            for c in e.courses:
                if not any(s.minutes >= p.courses[c].minutes for s in p.slots):
                    raise Impossible(f"{c} takes {p.courses[c].minutes} minutes and no session is that long")
            if not e.slots:
                raise Impossible(f"the rules leave no slot for {name}")
            if seat(p, e.courses) is None:
                raise Impossible(
                    f"{name} has {sum(len(p.students[c]) for c in e.courses)} students, and there aren't enough seats even with all the rooms to itself"
                )
            both = [s for a, b in combinations(e.courses, 2) for s in p.students[a] & p.students[b]]
            if both:
                raise Impossible(f"{name} must be together, but {both[0]} takes more than one of them")
        self._check_order()
        for kind in {c.kind for c in p.courses.values()}:
            need = sum(len(p.students[c.code]) for c in p.courses.values() if c.kind == kind)
            have = sum(r.seats for r in p.rooms if r.kind == kind)
            if need > have * len(p.slots):
                raise Impossible(
                    f"{need:,} seats are needed{f' in rooms of the kind {kind}' if kind else ''}, and {len(p.slots)} slots have only {have * len(p.slots):,}"
                )
        for clique in self._cliques():
            stuck = self._too_few_slots(clique)
            if stuck:
                exams, slots = stuck
                names = ", ".join(self.exams[i].courses[0] for i in exams)
                raise Impossible(
                    f"each two of these {len(exams)} exams share a student or a lecturer, so each needs a slot of its own, and there are only {len(slots)} for them: {names}"
                )

    def _check_order(self) -> None:
        # How early can each one be, if those before it are as early as they can be?
        first = [min(e.slots) for e in self.exams]
        for _ in range(len(self.exams) + 1):
            moved = False
            for a, b in self.order:
                later = [s for s in self.exams[b].slots if s > first[a]]
                if not later:
                    raise Impossible(
                        f"{self.exams[b].courses[0]} has to come after {self.exams[a].courses[0]}, and there's no slot left for that"
                    )
                if min(later) > first[b]:
                    first[b], moved = min(later), True
            if not moved:
                return
        raise Impossible("the rules about what comes before what go round in a circle")

    def _cliques(self) -> list[list[int]]:
        """Groups of exams in which each two clash. From each exam it grows one, taking the best connected first."""
        seen = set()
        for i in range(len(self.exams)):
            clique, others = [i], set(self.exams[i].beside)
            while others:
                best = max(
                    others, key=lambda j: (len(others & self.exams[j].beside.keys()), -len(self.exams[j].slots), -j)
                )
                clique.append(best)
                others &= self.exams[best].beside.keys()
            seen.add(tuple(sorted(clique)))
        return [list(c) for c in sorted(seen, key=lambda c: (-len(c), c))]

    def _too_few_slots(self, clique: list[int]) -> tuple[list[int], set[int]] | None:
        """Tries to give each exam its own slot. If that fails, it returns the exams and the slots that they fight over."""
        holds: dict[int, int] = {}
        for i in clique:
            seen: set[int] = set()

            def place(exam: int, seen: set[int] = seen) -> bool:
                for s in sorted(self.exams[exam].slots):
                    if s not in seen:
                        seen.add(s)
                        if s not in holds or place(holds[s]):
                            holds[s] = exam
                            return True
                return False

            if not place(i):
                # Everything that was tried on the way is taken, by these exams, and they want nothing else.
                return sorted({i, *(holds[s] for s in seen)}), seen
        return None

    # ---- Moving exams about

    def _free(self, i: int, s: int, but: frozenset[int] = frozenset()) -> bool:
        """Whether nothing but room stands in the way."""
        e = self.exams[i]
        if s not in e.slots:
            return False
        if any(
            self.slot[j] >= 0 and j not in but and (self.slot[j] - s) * side <= 0 for j, side in self.linked.get(i, ())
        ):
            return False
        return not any(j in e.beside and j not in but for j in self.there[s])

    def _seats(self, s: int) -> bool:
        return seat(self.p, (c for i in self.there[s] for c in self.exams[i].courses)) is not None

    def _put(self, i: int, s: int) -> None:
        if self.slot[i] >= 0:
            self.there[self.slot[i]].discard(i)
        self.slot[i] = s
        if s >= 0:
            self.there[s].add(i)

    def _price(self, i: int, s: int) -> int:
        row, slot = self.cost[s], self.slot
        return sum(n * row[slot[j]] for j, n in self.exams[i].beside.items() if n and slot[j] >= 0)

    def total(self) -> int:
        return sum(self._price(i, s) for i, s in enumerate(self.slot) if s >= 0) // 2

    # ---- Finding one without clashes

    def build(self, tries: int = 20_000) -> list[int]:
        """
        Places the hardest exam next, the one with the fewest slots left. If there's none, it goes in anyway and throws
        out those in its way. An exam that's thrown out often gets heavier, so that it isn't always the same one.
        """
        weight = [1.0] * len(self.exams)
        waiting = set(range(len(self.exams)))
        best, best_slots = set(waiting), list(self.slot)
        last: dict[int, int] = {}
        for _ in range(tries):
            if not waiting:
                return []
            open_to = {i: [s for s in self.exams[i].slots if self._free(i, s)] for i in waiting}
            i = min(waiting, key=lambda i: (len(open_to[i]) / weight[i], -len(self.exams[i].beside), i))
            placed = False
            for s in sorted(open_to[i], key=lambda s: (self._price(i, s), s)):
                self._put(i, s)
                if self._seats(s):
                    placed = True
                    break
                self._put(i, -1)
            if not placed:
                self._force(i, weight, last, waiting)
            waiting.discard(i)
            if len(waiting) < len(best):
                best, best_slots = set(waiting), list(self.slot)
        for i, s in enumerate(best_slots):
            self._put(i, s)
        return sorted(best)

    def _force(self, i: int, weight: list[float], last: dict[int, int], waiting: set[int]) -> None:
        e = self.exams[i]

        def in_the_way(s: int) -> set[int]:
            order = {j for j, side in self.linked.get(i, ()) if self.slot[j] >= 0 and (self.slot[j] - s) * side <= 0}
            return {j for j in self.there[s] if j in e.beside} | order

        choices = {s: in_the_way(s) for s in e.slots if s != last.get(i) or len(e.slots) == 1}
        s = min(choices, key=lambda s: (sum(weight[j] for j in choices[s]), self.rng.random()))
        for j in choices[s]:
            self._put(j, -1)
            weight[j] += 0.3
            waiting.add(j)
        self._put(i, s)
        while not self._seats(s):
            j = self.rng.choice(sorted(self.there[s] - {i}))
            self._put(j, -1)
            waiting.add(j)
        last[i] = s

    # ---- Making it kinder

    def improve(self, steps: int = 150_000, watch: Callable[[int, int], None] | None = None) -> None:
        """
        Simulated annealing. It tries small changes and keeps those that help. At first it also keeps some that do harm,
        and ever fewer as it goes on. Otherwise it would get stuck in the first timetable that no single change improves.
        """
        now = self.total()
        best, best_slots = now, list(self.slot)
        movable = [i for i, s in enumerate(self.slot) if s >= 0]
        if len(self.p.slots) < 2 or not movable or now == 0:
            return
        heat = self._heat(movable)
        for step in range(steps):
            t = heat * (0.002 ** (step / steps))
            i = self.rng.choice(movable)
            s = self.rng.randrange(len(self.p.slots))
            if s == self.slot[i] or s not in self.exams[i].slots:
                continue
            change = self._try(i, s, lambda d, t=t: d <= 0 or self.rng.random() < math.exp(-d / t))  # type: ignore[misc]
            now += change
            if now < best:
                best, best_slots = now, list(self.slot)
                if watch:
                    watch(step, best)
                if best == 0:
                    break
        for i, s in enumerate(best_slots):
            self._put(i, s)

    def _heat(self, movable: list[int]) -> float:
        """Hot enough at first that a typical bad change is kept one time in five."""
        worse = []
        for _ in range(400):
            i = self.rng.choice(movable)
            s = self.rng.randrange(len(self.p.slots))
            d = self._price(i, s) - self._price(i, self.slot[i])
            if d > 0:
                worse.append(d)
        return sorted(worse)[len(worse) // 2] / math.log(5) if worse else 1.0

    def _try(self, i: int, s: int, keep: Callable[[int], bool]) -> int:
        """
        Moves exam i to slot s. Those in its way go to where it came from, and those in *their* way come here, and so on
        (a Kempe chain). It undoes everything if that breaks a rule or if it isn't worth keeping.
        """
        old = self.slot[i]
        chain, todo = {i}, [i]
        while todo:
            j = todo.pop()
            other = s if self.slot[j] == old else old
            for k in self.exams[j].beside.keys() & self.there[other]:
                if k not in chain:
                    chain.add(k)
                    todo.append(k)
        if len(chain) > 12:
            return 0
        goes = {j: s if self.slot[j] == old else old for j in chain}
        if any(to not in self.exams[j].slots for j, to in goes.items()):
            return 0
        # Two of the chain that share students only swap places, so what they cost each other stays the same and cancels out.
        before = sum(self._price(j, self.slot[j]) for j in chain)
        for j, to in goes.items():
            self._put(j, to)
        change = sum(self._price(j, self.slot[j]) for j in chain) - before
        in_order = all(
            (self.slot[k] - self.slot[j]) * side > 0
            for j in chain
            for k, side in self.linked.get(j, ())
            if self.slot[k] >= 0
        )
        if in_order and keep(change) and self._seats(s) and self._seats(old):
            return change
        for j, to in goes.items():
            self._put(j, old if to == s else s)
        return 0

    def solution(self, left_over: list[int]) -> Solution:
        return Solution(
            {c: s for e, s in zip(self.exams, self.slot, strict=True) if s >= 0 for c in e.courses},
            [c for i in left_over for c in self.exams[i].courses],
        )


def solve(p: Problem, seed: int = 1, steps: int = 150_000, weights: Weights | None = None) -> Solution:
    solver = Solver(p, seed, weights)
    solver.check()
    left_over = solver.build()
    solver.improve(steps)
    return solver.solution(left_over)
