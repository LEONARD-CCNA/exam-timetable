"""Makes up a campus with four programmes: python examples/make.py"""

import csv
import random
from pathlib import Path

rng = random.Random(7)
here = Path(__file__).parent / "campus"
PROGRAMMES = {
    "SD": (
        "Software Development",
        [
            "Programming",
            "Databases",
            "Web Development",
            "Data Structures",
            "Operating Systems",
            "Networks",
            "Mobile Apps",
            "Software Testing",
            "Security",
            "Cloud Systems",
            "Machine Learning",
            "Project Management",
            "Compilers",
            "Distributed Systems",
            "Computer Graphics",
            "Ethics in Computing",
        ],
    ),
    "BC": (
        "Commerce",
        [
            "Accounting I",
            "Microeconomics",
            "Business Law",
            "Marketing",
            "Accounting II",
            "Macroeconomics",
            "Taxation",
            "Auditing",
            "Finance",
            "Human Resources",
            "Cost Accounting",
            "Strategy",
            "Investments",
            "Insurance",
            "Public Finance",
            "Entrepreneurship",
        ],
    ),
    "ED": (
        "Education",
        [
            "Child Development",
            "Teaching Methods",
            "Sociology",
            "Curriculum Studies",
            "Assessment",
            "Special Needs",
            "Philosophy",
            "School Management",
            "Counselling",
            "Education Technology",
            "Comparative Education",
            "Research Methods",
            "Early Literacy",
            "Policy",
            "Adult Learning",
            "Practicum Theory",
        ],
    ),
    "NU": (
        "Nursing",
        [
            "Anatomy",
            "Physiology",
            "Biochemistry",
            "First Aid",
            "Pharmacology",
            "Microbiology",
            "Community Health",
            "Nutrition",
            "Surgery Nursing",
            "Paediatrics",
            "Midwifery",
            "Mental Health",
            "Epidemiology",
            "Critical Care",
            "Health Law",
            "Palliative Care",
        ],
    ),
}
COMMON = [
    ("GEN101", "Communication Skills", 120),
    ("GEN102", "Mathematics for All", 120),
    ("GEN201", "Statistics", 180),
    ("GEN301", "Research and Writing", 120),
]
surnames = [
    "Otieno",
    "Wanjiru",
    "Kiptoo",
    "Achieng",
    "Mutua",
    "Njoroge",
    "Chebet",
    "Omondi",
    "Wafula",
    "Hassan",
    "Muthoni",
    "Barasa",
]

courses, by_year = [], {}
for code, (_, titles) in PROGRAMMES.items():
    for i, title in enumerate(titles):
        year = i // 4 + 1
        c = f"{code}{year}0{i % 4 + 1}"
        lab = code == "SD" and title in (
            "Programming",
            "Databases",
            "Web Development",
            "Data Structures",
            "Mobile Apps",
            "Computer Graphics",
        )
        courses.append(
            (
                c,
                title,
                120 if year < 3 else 180,
                f"{'ABCDEFGHJK'[i % 10]}. {surnames[(i * 5 + len(code) + ord(code[0])) % 12]}",
                "lab" if lab else "",
            )
        )
        by_year.setdefault((code, year), []).append(c)
courses += [(c, t, m, "", "") for c, t, m in COMMON]

enrolments, number = [], 0
for (code, year), own in by_year.items():
    for _ in range(rng.randint(48, 78) if code != "SD" else rng.randint(50, 60)):
        number += 1
        student = f"{code}/{27 - year}/{number:04}"
        takes = set(own)
        takes |= {1: {"GEN101", "GEN102"}, 2: {"GEN201"}, 3: {"GEN301"}, 4: set()}[year]
        if year > 1 and rng.random() < 0.2:  # repeats something from the year before
            takes.add(rng.choice(by_year[code, year - 1]))
        if year > 2 and rng.random() < 0.3:  # and some are curious
            takes.add(
                rng.choice([c[0] for c in courses if c[0][:2] != code and c[4] == "" and not c[0].startswith("GEN")])
            )
        enrolments += [(student, c) for c in sorted(takes)]

for name, head, rows in (
    ("courses.csv", ("course", "title", "minutes", "lecturer", "kind"), courses),
    (
        "rooms.csv",
        ("room", "seats", "kind"),
        [
            ("Main Hall", 180, ""),
            ("Hall B", 90, ""),
            ("Room 12", 45, ""),
            ("Room 14", 40, ""),
            ("Lab 1", 36, "lab"),
            ("Lab 2", 32, "lab"),
        ],
    ),
    ("enrolments.csv", ("student", "course"), enrolments),
):
    with open(here / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)
