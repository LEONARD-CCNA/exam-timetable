# exam-timetable

Builds an exam timetable in which nobody has two exams at once, everyone has a seat, and as few students as possible have two exams on the same day. You give it the courses, the rooms, and who takes what. It gives back a table for the exams office and a page where students find their own exams.

```
$ timetable make examples/campus

68 exams, 960 students, 18 slots, 6 rooms. 860 pairs of exams can't be at the same time.

The first one without clashes:
  with two exams on a day                    141  (14.7%)
  with a free day between all their exams     65  (6.8%)

After making it kinder:
  with two exams on a day                     53  (5.5%)
  with a free day between all their exams    364  (37.9%)

Checked, no clashes. See out/timetable.csv and out/index.html
```

![The page for students](docs/page.png)

## Try it

It needs Python 3.12 or newer and nothing else. The example is a made-up campus.

```bash
pip install .
timetable make examples/campus                                      # about 7 seconds
timetable check examples/campus out/timetable.csv                   # after changing something by hand
timetable student examples/campus out/timetable.csv STUDENT --ics my-exams.ics
```

## What you give it

A folder with four files:

- `courses.csv`: course, title, minutes, lecturer, and the kind of room if it needs a special one, like a lab
- `rooms.csv`: room, seats, and kind
- `enrolments.csv`: student and course
- `exams.toml`: the days, the sessions, and your rules

```toml
title = "April exams"
first_day = 2027-04-12
last_day = 2027-04-23
days_off = [2027-04-19]
sessions = [{ start = 09:00:00, minutes = 180 }, { start = 14:00:00, minutes = 180 }]
share_rooms = true                       # may two exams sit in the same room?

[[rules]]
course = "GEN201"                        # on, not_on (days), and at (a time), for a course or a lecturer
on = [2027-04-12, 2027-04-13]

[[rules]]
before = ["SD203", "SD204"]

[[rules]]
together = ["BC301", "BC104"]            # at the same time, because they share questions
```

A lecturer never has two exams at once either, unless they're together.

## When it can't be done

It says why, so that you know what to change:

```
There's no such timetable: each two of these 5 exams share a student or a lecturer, so each needs a slot of its own,
and there are only 4 for them: BC104, BC202, BC303, ED301, ED302.
```

It also finds rules that go round in a circle, exams that are longer than any session, and too few seats. If it finds no reason and no timetable either, it says which exams were left over.

## How it works

Exams that share a student can't be at the same time. That makes it the same puzzle as colouring a map so that no two neighbours have the same colour, and no way is known that's always fast.

1. **Can it be done?** It looks for groups of exams that all clash with each other, and tries to give each its own slot.
2. **One without clashes.** The exam with the fewest slots left goes first. If one has none left, it goes in anyway and throws out what's in its way, and those are placed again. An exam that's often thrown out gets heavier, so that it isn't the same one each time.
3. **A kinder one.** It makes 150,000 small changes: moves an exam, and swaps along those that are then in the way. Changes that help are kept. At first some that harm are kept too, so that it doesn't get stuck (simulated annealing). Two exams in a row for one student count 16, two on a day 8, and two on days that follow each other 2.

At the end a separate checker goes over the result. It shares no code with the search, so it would show a mistake there.

## The page

`out/index.html` is one file that you can put on any website. Students pick their courses, see their days, and save them to their calendar. The choice stays in the page's address, so nobody signs in, and there are no names or student numbers in the page.

## What it leaves out

It doesn't say which student sits in which room when an exam has several, it doesn't plan who watches over the exams, and extra time for some students has to be put into the course's minutes. If rooms can't be shared and are very tight, it may miss a way to divide them. The timetable is a good one and not surely the best: on small cases it matches the best there is, and on large ones that can't be checked this way.

## Tests

```bash
pip install . pytest
pytest
```

120 small random problems are also solved by trying every possible timetable. Each time the search has to find one that's just as good, or say that there's none. Other tests break a good timetable in every way the checker should notice, and put mistakes in each of the files.

## Licence

MIT
