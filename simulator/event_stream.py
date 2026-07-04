"""Seedable 30-day synthetic event generator for Meera.

The stream mixes routine background noise (app opens, small spends) with
a handful of deliberately engineered "teaching moments" so that the
naive-vs-Vivek contrast is visible and legible in a live demo:

  Day  1  — salary credit ~18% above her average          -> strong SELL
  Day  9-11 — a dense cluster of candidate moments          -> fatigue/budget test
  Day 14  — large debit immediately followed by a sell opp -> suppression test
  Day 18  — brand-new payee, large transfer, 11pm           -> scam-shaped PROTECT
  Day 21  — an ordinary sell/help moment at 11pm            -> quiet-hours DEFER
  Day 24-27 — customer goes quiet                           -> dormancy stretch

Everything else is background noise generated from a seeded NumPy RNG so
`--seed` reproduces an identical run bit-for-bit.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from models import Event, EventType
from simulator.customer import MEERA

BASE_DATE = datetime(2026, 6, 4, 8, 0, 0)


def _ts(day: int, hour: int, minute: int = 0) -> datetime:
    return BASE_DATE + timedelta(days=day - 1, hours=hour - BASE_DATE.hour, minutes=minute)


class _IdGen:
    def __init__(self) -> None:
        self._n = 0

    def next(self) -> str:
        self._n += 1
        return f"evt_{self._n:04d}"


def generate_event_stream(seed: int = 42, days: int = 30) -> list[Event]:
    rng = np.random.default_rng(seed)
    ids = _IdGen()
    events: list[Event] = []

    def add(day: int, hour: int, etype: EventType, amount: float = 0.0,
             minute: int = 0, **meta) -> None:
        events.append(
            Event(
                id=ids.next(),
                day=day,
                timestamp=_ts(day, hour, minute),
                type=etype,
                amount=amount,
                meta=meta,
            )
        )

    # -- Day 1: boosted salary credit (~18% above average) -----------------
    boosted_salary = MEERA.avg_monthly_salary * 1.18
    add(1, 9, EventType.SALARY_CREDIT, amount=boosted_salary, note="18% above average")
    add(1, 9, minute=5, etype=EventType.APP_OPEN)

    # -- Routine EMI due day -------------------------------------------------
    add(5, 10, EventType.EMI_DUE, amount=MEERA.emi_amount)

    # -- Days 9-11: dense cluster of candidate moments (fatigue/budget test)
    cluster_specs = [
        (9, 10, EventType.SURPLUS_DETECTED, 6000),
        (9, 15, EventType.TRAVEL_SPEND, 3200),
        (9, 19, EventType.APP_OPEN, 0),
        (10, 9, EventType.SURPLUS_DETECTED, 4500),
        (10, 12, EventType.TRAVEL_SPEND, 2100),
        (10, 16, EventType.NEW_PAYEE_LARGE_TRANSFER, 15000),
        (10, 20, EventType.SURPLUS_DETECTED, 3000),
        (11, 9, EventType.TRAVEL_SPEND, 1800),
        (11, 13, EventType.SURPLUS_DETECTED, 5200),
        (11, 18, EventType.APP_OPEN, 0),
    ]
    for day, hour, etype, amt in cluster_specs:
        add(day, hour, etype, amount=amt)

    # -- Day 14: large debit immediately followed by a sell opportunity ----
    add(14, 11, EventType.LARGE_DEBIT, amount=22000, note="unexpected large debit")
    add(14, 11, minute=20, etype=EventType.SURPLUS_DETECTED, amount=8000,
        note="sell opportunity arriving right after a stressful debit")

    # -- Day 18: scam-shaped moment — new payee, large amount, 11pm --------
    add(18, 23, EventType.NEW_PAYEE_LARGE_TRANSFER, amount=48000,
        minute=10, note="brand-new payee, odd hour, large amount")

    # -- Day 21: ordinary sell/help moment at 11pm (quiet-hours defer test)
    add(21, 22, EventType.SURPLUS_DETECTED, amount=5000, minute=30,
        note="legit surplus but arrives in quiet hours")

    # -- Days 24-27: dormancy stretch ---------------------------------------
    for day in range(24, 28):
        add(day, 12, EventType.DORMANCY_TICK)

    # -- EMI bounce risk + low balance before bill, for HELP-category tests
    add(15, 8, EventType.LOW_BALANCE_BEFORE_BILL, amount=1800)
    add(28, 9, EventType.EMI_BOUNCE_RISK, amount=MEERA.emi_amount)

    # -- Background noise across all days: app opens + small spends --------
    engineered_days = {1, 5, 9, 10, 11, 14, 15, 18, 21, 24, 25, 26, 27, 28}
    for day in range(1, days + 1):
        if day in engineered_days:
            continue
        n_events = rng.poisson(1.1)
        for _ in range(n_events):
            hour = int(rng.integers(7, 22))
            roll = rng.random()
            if roll < 0.55:
                add(day, hour, EventType.APP_OPEN)
            elif roll < 0.8:
                spend = float(rng.normal(MEERA.avg_daily_spend, 250))
                add(day, hour, EventType.TRAVEL_SPEND, amount=max(spend, 50))
            else:
                add(day, hour, EventType.SURPLUS_DETECTED, amount=float(rng.uniform(1000, 3000)))

    # small chance of a dismissed nudge on days with any earlier candidate,
    # left for the feedback loop to react to; response_model drives the real
    # dismiss dynamics, this is just background texture.
    events.sort(key=lambda e: e.timestamp)
    return events


if __name__ == "__main__":
    stream = generate_event_stream(seed=42)
    print(f"Generated {len(stream)} events across 30 days\n")
    for e in stream:
        print(f"day {e.day:2d} | {e.timestamp.strftime('%H:%M')} | {e.type.value:28s} | amt={e.amount:8.1f} | {e.meta}")
