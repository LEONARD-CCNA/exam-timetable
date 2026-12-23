"""
Checks a finished timetable, wherever it comes from. It shares no code with the search, so a mistake there shows here. It's
also for timetables that were changed by hand.
"""

from __future__ import annotations

import csv
import itertools
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from timetable.problem import BadInput, Problem


@dataclass(frozen=True)
class Entry:
    course: str
    start: datetime
    room: str
    students: int


def read(path: str | Path) -> list[Entry]:
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for line, r in enumerate(csv.DictReader(f), 2):
            try:
                out.append(
                    Entry(
                        r["course"], datetime.fromisoformat(f"{r['date']} {r['start']}"), r["room"], int(r["students"])
                    )
                )
            except (KeyError, ValueError, TypeError) as e:
                raise BadInput(f"{path}, line {line} should have a course, date, start, room, and students") from e
    return out


def faults(p: Problem, entries: list[Entry]) -> list[str]:
    out = []
    slots = {s.start: s for s in p.slots}
    rooms = {r.name: r for r in p.rooms}
    when: dict[str, datetime] = {}
    seated: Counter[str] = Counter()
    used: dict[tuple[datetime, str], list[Entry]] = defaultdict(list)
    for e in entries:
        if e.course not in p.courses:
            out.append(f"{e.course} isn't one of the courses")
            continue
        if when.setdefault(e.course, e.start) != e.start:
            out.append(f"{e.course} is at two different times")
        seated[e.course] += e.students
        used[e.start, e.room].append(e)
        c = p.courses[e.course]
        if e.start not in slots:
            out.append(f"{e.course} is at {e.start:%Y-%m-%d %H:%M}, when there's no session")
        elif slots[e.start].minutes < c.minutes:
            out.append(f"{e.course} takes {c.minutes} minutes and the session has {slots[e.start].minutes}")
        elif list(slots).index(e.start) not in p.rules.allowed.get(e.course, range(len(p.slots))):
            out.append(f"{e.course} isn't allowed at {slots[e.start]}")
        if e.room not in rooms:
            out.append(f"{e.course} is in {e.room}, which isn't one of the rooms")
        elif rooms[e.room].kind != c.kind:
            out.append(f"{e.course} is in {e.room}, which is the wrong kind of room")
    for code in p.courses:
        if code not in when:
            if p.students[code]:
                out.append(f"{code} isn't in the timetable")
        elif seated[code] != len(p.students[code]):
            out.append(f"{code} has {len(p.students[code])} students and seats for {seated[code]}")
    for (start, room), own in used.items():
        n = sum(e.students for e in own)
        if room in rooms and n > rooms[room].seats:
            out.append(f"{room} has {rooms[room].seats} seats and {n} students at {start:%Y-%m-%d %H:%M}")
        if not p.rules.share_rooms and len({e.course for e in own}) > 1:
            out.append(f"{room} is shared at {start:%Y-%m-%d %H:%M} by {', '.join(e.course for e in own)}")
    people: dict[tuple[str, str], dict[datetime, list[str]]] = defaultdict(lambda: defaultdict(list))
    for code, start in when.items():
        for s in p.students[code]:
            people["student", s][start].append(code)
        if p.courses[code].lecturer:
            people["lecturer", p.courses[code].lecturer][start].append(code)
    together = [set(g) for g in p.rules.together]
    for (role, name), own_times in people.items():
        for start, codes in own_times.items():
            if len(codes) > 1 and not (role == "lecturer" and any(set(codes) <= g for g in together)):
                out.append(f"{role} {name} has {' and '.join(codes)} at the same time, {start:%Y-%m-%d %H:%M}")
    for g in p.rules.together:
        if len({when.get(c) for c in g}) > 1:
            out.append(f"{', '.join(g)} have to be at the same time")
    for a, b in p.rules.before:
        if a in when and b in when and when[a] >= when[b]:
            out.append(f"{a} has to come before {b}")
    return out


@dataclass
class Kindness:
    students: int
    in_a_row: int
    """Students who have two exams with nothing in between, at least once."""
    two_in_a_day: int
    three_in_a_day: int
    shortest_rest: Counter[int]
    """For each student, the fewest days between two exams, and how many students have that."""


def kindness(p: Problem, when: dict[str, datetime]) -> Kindness:
    order = {s.start: i for i, s in enumerate(p.slots)}
    own: dict[str, list[datetime]] = defaultdict(list)
    for code, start in when.items():
        for s in p.students[code]:
            own[s].append(start)
    k = Kindness(len(own), 0, 0, 0, Counter())
    for times in own.values():
        times.sort()
        a_day = Counter(t.date() for t in times)
        k.two_in_a_day += max(a_day.values()) >= 2
        k.three_in_a_day += max(a_day.values()) >= 3
        pairs = list(itertools.pairwise(times))
        k.in_a_row += any(a.date() == b.date() and order[b] == order[a] + 1 for a, b in pairs)
        if pairs:
            k.shortest_rest[min((b.date() - a.date()).days for a, b in pairs)] += 1
    return k
