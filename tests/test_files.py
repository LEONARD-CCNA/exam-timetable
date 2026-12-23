from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from timetable.check import read
from timetable.cli import main
from timetable.problem import BadInput, load

CAMPUS = Path(__file__).parent.parent / "examples" / "campus"


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("out")
    assert main(["make", str(CAMPUS), "--out", str(out), "--steps", "15000"]) == 0
    return out


def test_reading() -> None:
    p = load(CAMPUS)
    assert len(p.slots) == 18  # two weeks without weekends and one day off, twice a day
    assert not any(s.start.date().isoformat() == "2027-04-19" or s.start.weekday() > 4 for s in p.slots)
    assert p.fits("GEN201") == {0, 1, 2, 3}
    assert not p.fits("BC101") & {6, 7, 8, 9} and len(p.fits("BC101")) == 14


def test_making_and_checking(made: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(CAMPUS), str(made / "timetable.csv")]) == 0
    assert "No clashes" in capsys.readouterr().out
    # Now someone moves an exam by hand to where another one of the same year is.
    lines = (made / "timetable.csv").read_text().splitlines()
    other = next(x for x in lines if x.startswith("SD102,")).split(",")
    lines = [
        ",".join([*x.split(",")[:2], *other[2:5], *x.split(",")[5:]]) if x.startswith("SD101,") else x for x in lines
    ]
    (made / "moved.csv").write_text("\n".join(lines))
    assert main(["check", str(CAMPUS), str(made / "moved.csv")]) == 1
    assert "SD101 and SD102 at the same time" in capsys.readouterr().out.replace("SD102 and SD101", "SD101 and SD102")


def test_a_student(made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    p = load(CAMPUS)
    who = sorted(p.students["SD101"])[0]
    ics = tmp_path / "me.ics"
    assert main(["student", str(CAMPUS), str(made / "timetable.csv"), who, "--ics", str(ics)]) == 0
    own = {c for c, s in p.students.items() if who in s}
    assert len(capsys.readouterr().out.splitlines()) == len(own)
    text = ics.read_bytes().decode()
    assert text.count("BEGIN:VEVENT") == len(own) and "\n" not in text.replace("\r\n", "")
    start = next(e.start for e in read(made / "timetable.csv") if e.course == "SD101")
    assert f"DTSTART:{start:%Y%m%dT%H%M%S}" in text
    assert main(["student", str(CAMPUS), str(made / "timetable.csv"), "nobody"]) == 1


def test_the_page_names_no_students(made: Path) -> None:
    text = (made / "index.html").read_text()
    data = json.loads(re.search(r"const D = (.*);\n", text)[1])  # type: ignore[index]
    assert len(data["exams"]) == 68
    students = {s for own in load(CAMPUS).students.values() for s in own}
    assert not any(s in text for s in students)


@pytest.mark.parametrize(
    ("file", "old", "new", "says"),
    [
        ("exams.toml", "first_day = 2027-04-12", 'first_day = "12 April"', "isn't a day"),
        ("exams.toml", "last_day = 2027-04-23", "last_day = 2027-04-01", "last_day has to come after"),
        ("exams.toml", "start = 14:00:00", "start = 11:00:00", "isn't over when"),
        ("exams.toml", 'course = "GEN201"', 'course = "GEN999"', 'no course "GEN999"'),
        ("exams.toml", "not_on =", "never_on =", "means nothing"),
        ("exams.toml", 'lecturer = "A. Wafula"', 'lecturer = "Nobody"', "no course has the lecturer"),
        ("exams.toml", "title =", "titel =", "titel"),
        ("exams.toml", "[[rules]]", "[[rules", "exams.toml"),
        ("rooms.csv", "Hall B,90", "Hall B,many", 'line 3: "many"'),
        ("rooms.csv", "Hall B", "Main Hall", "there twice"),
        ("courses.csv", "course,title,minutes", "code,title,minutes", "no column course"),
        ("enrolments.csv", ",GEN101", ",GEN100", 'no course "GEN100"'),
        ("enrolments.csv", ",GEN101", ",", "is empty"),
    ],
)
def test_mistakes_in_the_files(tmp_path: Path, file: str, old: str, new: str, says: str) -> None:
    folder = tmp_path / "campus"
    shutil.copytree(CAMPUS, folder)
    text = (folder / file).read_text()
    assert old in text
    (folder / file).write_text(text.replace(old, new, 1))
    with pytest.raises(BadInput, match=re.escape(says)):
        load(folder)


def test_an_impossible_one_is_explained(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "campus"
    shutil.copytree(CAMPUS, folder)
    text = (folder / "exams.toml").read_text()
    (folder / "exams.toml").write_text(text.replace("last_day = 2027-04-23", "last_day = 2027-04-13"))
    assert main(["make", str(folder)]) == 1
    assert "There's no such timetable" in capsys.readouterr().err
