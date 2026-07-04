"""THE SILENCE BRAIN.

Every other agent in this pipeline answers "what could we say?". This one
answers the question banks almost never ask: "what does it cost the
customer if we say it right now?"

interruption_cost is a weighted sum of five sub-scores, each in [0, 1],
combined with weights from config.COST_WEIGHTS (which sum to 1.0, so the
final cost is itself naturally bounded in [0, 1]):

  fatigue            — have we already been in this person's face today/this week?
  timing             — is it the middle of the night?
  dismiss_history    — has this person been ignoring us lately?
  moment_sensitivity — did something stressful *just* happen to them?
  session_context     — are they already in the app (cheap to reach) or are we
                         cold-pushing a notification at them (expensive)?

Each sub-score is returned alongside the total so the UI/governance log
can show a judge exactly *why* a moment was expensive to interrupt, not
just the final number.
"""

from __future__ import annotations

from config import (
    ACTIVE_HOUR_COST,
    APP_OPEN_RECENCY_DAYS,
    COLD_PUSH_COST,
    COST_WEIGHTS,
    FATIGUE_24H_CAP,
    FATIGUE_24H_WEIGHT,
    FATIGUE_7D_CAP,
    FATIGUE_7D_WEIGHT,
    IN_SESSION_COST,
    QUIET_HOUR_COST,
    QUIET_HOUR_END,
    QUIET_HOUR_START,
    STRESS_EVENT_COST,
    STRESS_EVENT_RECENCY_DAYS,
    STRESS_EVENT_TYPES,
)
from models import CategoryHint, CustomerState, Moment


def _is_quiet_hour(hour: int) -> bool:
    return hour >= QUIET_HOUR_START or hour < QUIET_HOUR_END


def _fatigue_score(customer_state: CustomerState) -> float:
    """Rises with how many nudges we've already sent today and this week."""
    h24 = min(1.0, customer_state.nudges_last_24h / FATIGUE_24H_CAP)
    d7 = min(1.0, customer_state.nudges_last_7d / FATIGUE_7D_CAP)
    return FATIGUE_24H_WEIGHT * h24 + FATIGUE_7D_WEIGHT * d7


def _timing_score(moment: Moment) -> float:
    """Interrupting at 2am costs a lot more trust than interrupting at 2pm."""
    hour = moment.event.timestamp.hour
    return QUIET_HOUR_COST if _is_quiet_hour(hour) else ACTIVE_HOUR_COST


def _dismiss_history_score(customer_state: CustomerState) -> float:
    """A customer who's been dismissing nudges is telling us something."""
    return customer_state.dismiss_rate


def _moment_sensitivity_score(moment: Moment, customer_state: CustomerState) -> float:
    """Never sell into a moment of financial stress.

    A HELP/PROTECT moment that exists *because of* a stress event (e.g. the
    EMI-bounce-risk warning itself) is the appropriate response to that
    stress — it should not be penalized for being about the very thing it's
    trying to help with. A SELL moment, on the other hand, should be
    expensive to push both when it *is* a stress event and when a stress
    event just happened moments earlier and the customer is still raw.
    """
    is_own_stress_event = moment.event.type.value in STRESS_EVENT_TYPES
    recent_stress = (
        customer_state.last_event_type is not None
        and customer_state.last_event_type.value in STRESS_EVENT_TYPES
        and customer_state.last_event_day is not None
        and (moment.event.day - customer_state.last_event_day) <= STRESS_EVENT_RECENCY_DAYS
    )

    if moment.category_hint == CategoryHint.SELL:
        return STRESS_EVENT_COST if (is_own_stress_event or recent_stress) else 0.1

    # HELP / PROTECT: only a *preceding* stress event adds friction; the
    # moment's own stress-flagged type never counts against itself.
    return STRESS_EVENT_COST * 0.5 if recent_stress else 0.1


def _session_context_score(moment: Moment, customer_state: CustomerState) -> float:
    """Reaching someone already in-app is cheap; cold-pushing them is not."""
    if customer_state.last_app_open_day is None:
        return COLD_PUSH_COST
    recency = moment.event.day - customer_state.last_app_open_day
    if 0 <= recency <= APP_OPEN_RECENCY_DAYS:
        return IN_SESSION_COST
    return COLD_PUSH_COST


def compute_interruption_cost(
    moment: Moment, customer_state: CustomerState
) -> tuple[float, dict[str, float]]:
    """Return (total_cost, breakdown) where total_cost is in [0, 1]."""

    breakdown = {
        "fatigue": _fatigue_score(customer_state),
        "timing": _timing_score(moment),
        "dismiss_history": _dismiss_history_score(customer_state),
        "moment_sensitivity": _moment_sensitivity_score(moment, customer_state),
        "session_context": _session_context_score(moment, customer_state),
    }

    total = sum(breakdown[k] * COST_WEIGHTS[k] for k in breakdown)
    total = max(0.0, min(1.0, total))
    return total, breakdown
