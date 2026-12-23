"""Writes a timetable down: as a table, as a page, and as calendars."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta
from importlib.resources import files
from pathlib import Path

from timetable.problem import Problem
from timetable.rooms import seat
from timetable.solve import Solution


def rows(p: Problem, s: Solution) -> list[tuple[str, str, datetime, int, str, int]]:
    """Course, title, start, minutes, room, and students in that room, in order of time."""
    out = []
    for i, slot in enumerate(p.slots):
        seating = seat(p, [c for c, at in s.slot.items() if at == i])
        assert seating is not None  # the search has made sure of it
        for code in sorted(seating):
            c = p.courses[code]
            out += [(code, c.title, slot.start, c.minutes, room, n) for room, n in seating[code]]
    return out


def table(p: Problem, s: Solution, path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["course", "title", "date", "start", "end", "room", "students"])
        for code, title, start, minutes, room, n in rows(p, s):
            w.writerow(
                [code, title, start.date(), f"{start:%H:%M}", f"{start + timedelta(minutes=minutes):%H:%M}", room, n]
            )


def page(p: Problem, s: Solution, path: Path) -> None:
    """
    The page has courses and rooms in it, but no students: it's meant to be put where everyone can see it. Students pick
    their courses and get their own timetable, and the choice stays in the address.
    """
    exams: dict[str, dict[str, object]] = {}
    for code, title, start, minutes, room, _ in rows(p, s):
        e = exams.setdefault(
            code, {"code": code, "title": title, "start": f"{start:%Y-%m-%dT%H:%M}", "minutes": minutes, "rooms": []}
        )
        assert isinstance(e["rooms"], list)
        e["rooms"].append(room)
    data = {"title": p.title, "slots": [f"{x.start:%Y-%m-%dT%H:%M}" for x in p.slots], "exams": list(exams.values())}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    path.write_text(
        (files("timetable") / "page.html").read_text(encoding="utf-8").replace("/*data*/null", text), encoding="utf-8"
    )


def calendar(p: Problem, exams: list[tuple[str, str, datetime, int, str]]) -> str:
    """An iCalendar file. Times have no zone, so they show as written wherever the calendar is."""

    def clean(text: str) -> str:
        return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")

    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//exam-timetable//EN"]
    for code, title, start, minutes, room in exams:
        out += [
            "BEGIN:VEVENT",
            f"UID:{code}-{start:%Y%m%d}@exam-timetable",
            f"DTSTAMP:{p.slots[0].start:%Y%m%dT%H%M%S}Z",
            f"DTSTART:{start:%Y%m%dT%H%M%S}",
            f"DTEND:{start + timedelta(minutes=minutes):%Y%m%dT%H%M%S}",
            f"SUMMARY:{clean(f'Exam {code} {title}'.strip())}",
            f"LOCATION:{clean(room)}",
            "END:VEVENT",
        ]
    return "\r\n".join([*out, "END:VCALENDAR", ""])
