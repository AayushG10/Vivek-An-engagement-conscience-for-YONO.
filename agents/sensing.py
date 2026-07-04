"""Sensing agent: turns a raw Event into a candidate engagement Moment.

This is where "is this even worth thinking about?" gets decided. Not
every event produces a Moment — an app_open, for instance, is bookkeeping
(it feeds session context for the interruption-cost agent) but never a
reason to message anyone.

Also responsible for the small piece of CustomerState bookkeeping that
must happen on *every* event regardless of whether a Moment is produced:
last_event_type and last_app_open_day, both of which the interruption
cost agent depends on.
"""

from __future__ import annotations

from config import QUIET_HOUR_END, QUIET_HOUR_START
from models import CustomerState, Event, EventType, Moment, CategoryHint
from simulator.customer import MEERA


def _is_quiet_hour(hour: int) -> bool:
    return hour >= QUIET_HOUR_START or hour < QUIET_HOUR_END


def update_bookkeeping(event: Event, customer_state: CustomerState) -> None:
    """Mutates customer_state with facts every downstream agent may need."""
    customer_state.last_event_type = event.type
    customer_state.last_event_day = event.day
    if event.type == EventType.APP_OPEN:
        customer_state.last_app_open_day = event.day


def sense(event: Event) -> Moment | None:
    """Map an Event to a candidate Moment, or None if it's not engagement-worthy."""

    etype = event.type
    hour = event.timestamp.hour

    if etype in (EventType.APP_OPEN, EventType.NUDGE_DISMISSED):
        return None

    if etype == EventType.SALARY_CREDIT:
        ratio = event.amount / MEERA.avg_monthly_salary if MEERA.avg_monthly_salary else 1.0
        if ratio <= 1.05:
            return None  # routine salary, nothing worth flagging
        signal = min(1.0, max(0.15, (ratio - 1.0) / 0.25))
        return Moment(event=event, category_hint=CategoryHint.SELL, signal_strength=signal)

    if etype == EventType.SURPLUS_DETECTED:
        signal = min(1.0, event.amount / 8000.0)
        return Moment(event=event, category_hint=CategoryHint.SELL, signal_strength=max(signal, 0.2))

    if etype == EventType.TRAVEL_SPEND:
        return Moment(event=event, category_hint=CategoryHint.SELL, signal_strength=0.3)

    if etype == EventType.LARGE_DEBIT:
        signal = min(1.0, event.amount / 25000.0)
        return Moment(event=event, category_hint=CategoryHint.HELP, signal_strength=max(signal, 0.4))

    if etype == EventType.EMI_DUE:
        return Moment(event=event, category_hint=CategoryHint.HELP, signal_strength=0.3)

    if etype == EventType.EMI_BOUNCE_RISK:
        return Moment(event=event, category_hint=CategoryHint.HELP, signal_strength=0.85)

    if etype == EventType.LOW_BALANCE_BEFORE_BILL:
        return Moment(event=event, category_hint=CategoryHint.HELP, signal_strength=0.8)

    if etype == EventType.NEW_PAYEE_LARGE_TRANSFER:
        scam_shaped = _is_quiet_hour(hour) and event.amount >= 20_000
        if scam_shaped:
            return Moment(event=event, category_hint=CategoryHint.PROTECT, signal_strength=0.95)
        return Moment(event=event, category_hint=CategoryHint.HELP, signal_strength=0.35)

    if etype == EventType.DORMANCY_TICK:
        return Moment(event=event, category_hint=CategoryHint.HELP, signal_strength=0.25)

    return None
