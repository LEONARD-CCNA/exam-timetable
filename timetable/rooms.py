"""Finds rooms for all the exams of one slot."""

from __future__ import annotations

from collections.abc import Iterable

from timetable.problem import Problem

Seating = dict[str, list[tuple[str, int]]]
"""For each course, the rooms and how many students go into each."""


def seat(p: Problem, courses: Iterable[str]) -> Seating | None:
    """
    The largest exams choose first. Each takes the smallest room that holds it, and if none does, it fills the largest
    one and goes on with the rest. With shared rooms this always finds a way if there are enough seats. Without them it
    may miss one in rare cases, when rooms are very tight.
    """
    free = {r.name: r.seats for r in p.rooms}
    out: Seating = {}
    for c in sorted(courses, key=lambda c: (-len(p.students[c]), c)):
        left, out[c] = len(p.students[c]), []
        names = [r.name for r in p.rooms_for(c)]
        while left:
            there = [n for n in names if free[n]]
            if not there:
                return None
            enough = [n for n in there if free[n] >= left]
            room = min(enough, key=lambda n: (free[n], n)) if enough else max(there, key=lambda n: (free[n], n))
            n = min(left, free[room])
            out[c].append((room, n))
            left -= n
            free[room] = free[room] - n if p.rules.share_rooms else 0
    return out
