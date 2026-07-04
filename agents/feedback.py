"""Feedback agent: closes the loop.

Framed as a lightweight contextual bandit — not full RL, just an honest
running-average update, documented here so it isn't oversold:

  action  = the verdict already chosen by arbitration (SEND/DEFER/DOWNGRADE/SILENCE)
  reward  = a long-term-engagement proxy: did trust_score go up or down as
            a result of this action, given how the simulated customer reacted?

After every delivered nudge we nudge two running averages towards the
observed outcome at LEARNING_RATE:

  * customer_state.dismiss_rate       — overall "are we annoying this person" signal,
                                         fed straight back into next-turn interruption cost.
  * customer_state.category_fatigue[c] — a per-category version of the same idea,
                                          fed back into the recommendation agent's
                                          expected_value for category `c`.

This is deliberately simple (epsilon-greedy / running-average, no value
function, no replay buffer) — enough to show the system gets more
conservative about a category the customer keeps dismissing, without
overstating what it is.
"""

from __future__ import annotations

import numpy as np

from config import LEARNING_RATE, NUDGE_WINDOW_7D
from models import CustomerState, Decision, Verdict
from response_model import ResponseOutcome, apply_restraint, simulate_response


def record_nudge(customer_state: CustomerState, day: int) -> None:
    """Track delivered-nudge days so fatigue windows can be recomputed."""
    customer_state.nudge_history.append(day)
    history = customer_state.nudge_history
    customer_state.nudges_last_24h = sum(1 for d in history if d == day)
    customer_state.nudges_last_7d = sum(1 for d in history if day - NUDGE_WINDOW_7D < d <= day)


def _outcome_signal(outcome: ResponseOutcome) -> float:
    """1.0 = bad outcome (muted), 0.5 = neutral/dismissed, 0.0 = good (acted)."""
    if outcome.muted:
        return 1.0
    if outcome.acted:
        return 0.0
    return 0.5


def run_feedback(decision: Decision, customer_state: CustomerState, rng: np.random.Generator) -> ResponseOutcome:
    day = decision.moment.event.day

    if decision.verdict in (Verdict.SEND, Verdict.DOWNGRADE):
        record_nudge(customer_state, day)

    outcome = simulate_response(decision, customer_state, rng)

    if outcome.delivered:
        customer_state.messages_sent += 1
        if outcome.acted:
            customer_state.actions_taken += 1
        if outcome.muted:
            customer_state.mutes += 1
            customer_state.muted = True

        signal = _outcome_signal(outcome)
        customer_state.dismiss_rate = (
            (1 - LEARNING_RATE) * customer_state.dismiss_rate + LEARNING_RATE * signal
        )
        customer_state.dismiss_rate = min(1.0, max(0.0, customer_state.dismiss_rate))

        category = decision.candidate.action_type.value
        prev = customer_state.category_fatigue.get(category, 0.0)
        customer_state.category_fatigue[category] = min(
            1.0, max(0.0, (1 - LEARNING_RATE) * prev + LEARNING_RATE * signal)
        )
    else:
        apply_restraint(customer_state)

    return outcome
