"""Made-up campaign data for trying the app without real student records."""
from __future__ import annotations

import csv
import io
import random


def sample_files() -> tuple[tuple[str, bytes], tuple[str, bytes]]:
    rng = random.Random(7)
    numbers = [f"{rng.choice('6789')}0000{i:05d}" for i in range(1200)]
    formats = [lambda n: n, lambda n: "91" + n, lambda n: f"+91 {n[:5]} {n[5:]}", lambda n: f"91{n}.0"]
    people = [(f"Sample Student {i + 1}", n) for i, n in enumerate(numbers)]

    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(["name", "mobile"])
    w.writerows([(n, rng.choice(formats)(m)) for n, m in people])
    w.writerows([(n, m) for n, m in people[:25]] + [("Sample Student X", ""), ("Sample Student Y", "12345")])

    catalogue = [("Complete Physics Batch", 2999), ("Maths Crash Course", 1499), ("Chemistry Test Series", 499),
                 ("Biology Foundation", 1999), ("Current Affairs PDF", 199)]
    s = io.StringIO()
    w = csv.writer(s)
    w.writerow(["CourseName", "TransDate", "PaymentID", "Amount_Paid", "transactionid", "name", "mobile",
                "cpshare", "IHC", "Payment Status"])
    rows = []
    for i in range(64):
        name, mobile = people[rng.randrange(len(people))] if i < 54 else (f"Walk-in {i}", f"98111{i:05d}")
        course, price = rng.choices(catalogue, weights=[3, 4, 6, 2, 5])[0]
        rows.append([course, f"2026-12-{rng.randint(15, 24)}", 500000 + i, price, f"pay_{i:04d}", name, "91" + mobile,
                     round(price * .05, 2), round(price * .024, 2), "Refunded" if i in (5, 31) else "Success"])
    w.writerows(rows + rows[:2])  # two repeated records to show duplicate handling
    return ("sample_broadcast.csv", b.getvalue().encode()), ("sample_sales.csv", s.getvalue().encode())
