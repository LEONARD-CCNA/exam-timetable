from __future__ import annotations

from datetime import datetime, timedelta

from timetable.problem import Course, Problem, Room, Rules, Slot


def problem(
    takes: dict[str, str],
    days: int = 2,
    sessions: int = 2,
    rooms: list[Room] | None = None,
    rules: Rules | None = None,
    **more: Course,
) -> Problem:
    """`takes` gives each course's students as letters: {"maths": "ab"} means that a and b take it."""
    slots = [
        Slot(datetime(2027, 4, 12, 9) + timedelta(days=d, hours=4 * s), 180)
        for d in range(days)
        for s in range(sessions)
    ]
    courses = {c: more.get(c, Course(c, c.title(), 120)) for c in takes}
    return Problem(
        "Test",
        slots,
        rooms or [Room("Hall", 100)],
        courses,
        {c: set(who) for c, who in takes.items()},
        rules or Rules(),
    )
