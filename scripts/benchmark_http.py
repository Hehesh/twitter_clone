#!/usr/bin/env python3

import statistics
import sys
import time

from urllib.request import urlopen


BASE = (
    sys.argv[1].rstrip("/")
    if len(sys.argv) > 1
    else "http://127.0.0.1:1132"
)

REPETITIONS = 20

ROUTES = [
    ("Homepage", "/"),
    ("Login form", "/login"),
    ("Account registration", "/create_account"),
    ("Empty search form", "/search"),
    ("Search: database", "/search?q=database"),
    ("Search: people", "/search?q=people"),
    ("Search: page 2", "/search?q=people&page=2"),
    ("Spelling suggestion", "/search?q=databse"),
    ("Database health", "/health"),
]


def measure(route):

    started = time.perf_counter()

    with urlopen(BASE + route, timeout=120) as response:

        if response.status != 200:
            raise RuntimeError(
                f"Unexpected status {response.status}"
            )

        response.read()

    return (time.perf_counter() - started) * 1000


print(f"Environment: {BASE}")
print(f"Requests per route: {REPETITIONS}")
print()

print(
    f"{'Route':<25}"
    f"{'Median ms':>12}"
    f"{'P95 ms':>12}"
    f"{'Max ms':>12}"
)

print("-" * 61)

for label, route in ROUTES:

    # Warm up the database and application.

    measure(route)

    timings = sorted(
        measure(route)
        for _ in range(REPETITIONS)
    )

    p95 = timings[
        min(len(timings) - 1, 18)
    ]

    print(
        f"{label:<25}"
        f"{statistics.median(timings):>12.2f}"
        f"{p95:>12.2f}"
        f"{max(timings):>12.2f}"
    )
