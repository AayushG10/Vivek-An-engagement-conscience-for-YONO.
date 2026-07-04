"""Meera — the synthetic customer used across every demo run.

She's 34, salaried, based in Pune, a regular YONO user. Her baseline
financial rhythm (salary day, average spend, typical EMI) anchors the
event generator so that "surprising" events (a bigger-than-usual salary
credit, a scam-shaped transfer) can be defined relative to her normal.
"""

from __future__ import annotations

from pydantic import BaseModel


class MeeraProfile(BaseModel):
    name: str = "Meera"
    age: int = 34
    city: str = "Pune"
    occupation: str = "Salaried, mid-level manager"
    avg_monthly_salary: float = 85_000.0
    salary_day: int = 1              # day-of-month salary usually lands
    avg_daily_spend: float = 900.0
    emi_amount: float = 12_500.0
    emi_due_day: int = 5
    typical_balance: float = 45_000.0


MEERA = MeeraProfile()
