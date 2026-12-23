"""Reads what has to be planned from a folder: exams.toml, courses.csv, rooms.csv, and enrolments.csv."""

from __future__ import annotations

import csv
import itertools
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any


class BadInput(Exception):
    """Something in the folder isn't right. The message says what and where."""


@dataclass(frozen=True)
class Slot:
    start: datetime
    minutes: int

    def __str__(self) -> str:
        return f"{self.start:%a} {self.start.day} {self.start:%b %H:%M}"


@dataclass(frozen=True)
class Room:
    name: str
    seats: int
    kind: str = ""


@dataclass(frozen=True)
class Course:
    code: str
    title: str
    minutes: int
    lecturer: str = ""
    kind: str = ""
    """The kind of room it needs, such as a computer lab. Without one it goes into any room that isn't special."""


@dataclass
class Rules:
    """What can't be read from the enrolments."""

    allowed: dict[str, set[int]] = field(default_factory=dict)
    """For courses that can't be in every slot."""
    together: list[list[str]] = field(default_factory=list)
    before: list[tuple[str, str]] = field(default_factory=list)
    share_rooms: bool = True


@dataclass
class Problem:
    title: str
    slots: list[Slot]
    rooms: list[Room]
    courses: dict[str, Course]
    students: dict[str, set[str]]
    """Who takes each course."""
    rules: Rules

    def fits(self, course: str) -> set[int]:
        """The slots that are long enough and not ruled out."""
        c = self.courses[course]
        return {i for i, s in enumerate(self.slots) if s.minutes >= c.minutes} & self.rules.allowed.get(
            course, set(range(len(self.slots)))
        )

    def rooms_for(self, course: str) -> list[Room]:
        return [r for r in self.rooms if r.kind == self.courses[course].kind]


def _table(path: Path, needed: tuple[str, ...]) -> Iterable[tuple[int, dict[str, str]]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in needed if c not in (reader.fieldnames or [])]
        if missing:
            raise BadInput(f"{path.name} has no column {', '.join(missing)}")
        for line, row in enumerate(reader, 2):
            row = {k: (v or "").strip() for k, v in row.items() if isinstance(k, str)}
            if not all(row[c] for c in needed):
                raise BadInput(f"{path.name}, line {line}: {', '.join(c for c in needed if not row[c])} is empty")
            yield line, row


def _number(text: str, where: str) -> int:
    if not text.isdigit() or int(text) < 1:
        raise BadInput(f'{where}: "{text}" isn\'t a whole number above 0')
    return int(text)


def _day(value: Any, where: str) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    raise BadInput(f"{where}: {value!r} isn't a day. Write 2027-04-12, without quotes.")


def _slots(data: dict[str, Any]) -> list[Slot]:
    first, last = (_day(data.get(k), k) for k in ("first_day", "last_day"))
    off = {_day(d, "days_off") for d in data.get("days_off", [])}
    if not 0 <= (last - first).days <= 366:
        raise BadInput("last_day has to come after first_day, by a year at most")
    out = []
    for n in range((last - first).days + 1):
        day = first + timedelta(n)
        if (
            day in off
            or (day.weekday() == 6 and not data.get("sundays"))
            or (day.weekday() == 5 and not data.get("saturdays"))
        ):
            continue
        for s in data.get("sessions", []):
            if not isinstance(s.get("start"), time) or not isinstance(s.get("minutes"), int) or s["minutes"] < 1:
                raise BadInput("each session needs a start, like 09:00:00, and minutes")
            out.append(Slot(datetime.combine(day, s["start"]), s["minutes"]))
    out.sort(key=lambda s: s.start)
    for a, b in itertools.pairwise(out):
        if a.start + timedelta(minutes=a.minutes) > b.start:
            raise BadInput(f"the session at {a.start:%H:%M} isn't over when the one at {b.start:%H:%M} begins")
    if not out:
        raise BadInput("there are no sessions, or no days to have them on")
    return out


def _rules(data: dict[str, Any], slots: list[Slot], courses: dict[str, Course]) -> Rules:
    rules = Rules(share_rooms=bool(data.get("share_rooms", True)))
    everything = set(range(len(slots)))

    def known(code: Any, where: str) -> str:
        if code not in courses:
            raise BadInput(f'{where}: there\'s no course "{code}"')
        return str(code)

    for i, r in enumerate(data.get("rules", []), 1):
        where = f"rule {i}"
        extra = set(r) - {"course", "lecturer", "on", "not_on", "at", "together", "before"}
        if extra:
            raise BadInput(f"{where} has {', '.join(sorted(extra))} in it, which means nothing here")
        if "together" in r:
            rules.together.append([known(c, where) for c in r["together"]])
        elif "before" in r:
            if len(r["before"]) != 2:
                raise BadInput(f'{where}: before takes two courses, like ["first", "later"]')
            rules.before.append((known(r["before"][0], where), known(r["before"][1], where)))
        else:
            if "lecturer" in r:
                codes = [c.code for c in courses.values() if c.lecturer == r["lecturer"]]
                if not codes:
                    raise BadInput(f'{where}: no course has the lecturer "{r["lecturer"]}"')
            else:
                codes = [known(r.get("course"), where)]
            ok = set(everything)
            if "on" in r:
                days = {_day(d, where) for d in r["on"]}
                ok &= {n for n in everything if slots[n].start.date() in days}
            if "not_on" in r:
                days = {_day(d, where) for d in r["not_on"]}
                ok -= {n for n in everything if slots[n].start.date() in days}
            if "at" in r:
                ok &= {n for n in everything if slots[n].start.time() == r["at"]}
            for c in codes:
                rules.allowed[c] = rules.allowed.get(c, set(everything)) & ok
    return rules


def load(folder: str | Path) -> Problem:
    folder = Path(folder)
    try:
        with open(folder / "exams.toml", "rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise BadInput(f"exams.toml: {e}") from e
    unknown = set(data) - {
        "title",
        "first_day",
        "last_day",
        "days_off",
        "saturdays",
        "sundays",
        "sessions",
        "share_rooms",
        "rules",
    }
    if unknown:
        raise BadInput(f"exams.toml has {', '.join(sorted(unknown))} in it, which means nothing here")
    slots = _slots(data)
    rooms: dict[str, Room] = {}
    for line, r in _table(folder / "rooms.csv", ("room", "seats")):
        if r["room"] in rooms:
            raise BadInput(f"rooms.csv, line {line}: {r['room']} is there twice")
        rooms[r["room"]] = Room(r["room"], _number(r["seats"], f"rooms.csv, line {line}"), r.get("kind", ""))
    courses: dict[str, Course] = {}
    for line, r in _table(folder / "courses.csv", ("course", "minutes")):
        if r["course"] in courses:
            raise BadInput(f"courses.csv, line {line}: {r['course']} is there twice")
        courses[r["course"]] = Course(
            r["course"],
            r.get("title", ""),
            _number(r["minutes"], f"courses.csv, line {line}"),
            r.get("lecturer", ""),
            r.get("kind", ""),
        )
    if not courses or not rooms:
        raise BadInput("there are no courses, or no rooms")
    students: dict[str, set[str]] = {c: set() for c in courses}
    for line, r in _table(folder / "enrolments.csv", ("student", "course")):
        if r["course"] not in courses:
            raise BadInput(f'enrolments.csv, line {line}: there\'s no course "{r["course"]}"')
        students[r["course"]].add(r["student"])
    return Problem(
        data.get("title", "Exams"), slots, list(rooms.values()), courses, students, _rules(data, slots, courses)
    )
