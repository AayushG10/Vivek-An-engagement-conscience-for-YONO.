"""Arbitration agent: THE BRAIN.

Takes the recommendation agent's Candidate and the silence brain's
interruption_cost and turns them into a single Decision. This is the only
place in the codebase that is allowed to say SEND, DEFER, DOWNGRADE, or
SILENCE — every other agent just produces evidence for this one to weigh.

Branches are evaluated in a fixed priority order and every branch writes
a plain-English reason so the governance log can answer "why (or why
not)" for any decision in the run:

  1. PROTECT override   — safety always beats fatigue/budget.
  2. Budget check        — no engagement currency left this week -> SILENCE.
  3. Quiet hours         — never push a non-protect nudge at 2am -> DEFER.
  4. net_score too low   — the moment isn't worth the interruption -> SILENCE.
  5. net_score moderate  — worth saying, not worth interrupting -> DOWNGRADE.
  6. net_score high      — SEND via push.
"""

from __future__ import annotations

from config import (
    BUDGET_COST_DOWNGRADE,
    BUDGET_COST_SEND,
    PROTECT_SIGNAL_MIN,
    QUIET_HOUR_END,
    QUIET_HOUR_START,
    SEND_THRESHOLD,
    STRONG_THRESHOLD,
)
from llm import enhance_reason
from models import CategoryHint, Channel, Candidate, CustomerState, Decision, Verdict


def _is_quiet_hour(hour: int) -> bool:
    return hour >= QUIET_HOUR_START or hour < QUIET_HOUR_END


def arbitrate(
    candidate: Candidate,
    interruption_cost: float,
    cost_breakdown: dict[str, float],
    customer_state: CustomerState,
    policy_name: str = "Vivek",
) -> Decision:
    moment = candidate.moment
    net_score = candidate.expected_value - interruption_cost

    def decision(verdict: Verdict, channel: Channel, reason: str) -> Decision:
        return Decision(
            moment=moment,
            candidate=candidate,
            verdict=verdict,
            channel=channel,
            interruption_cost=interruption_cost,
            net_score=net_score,
            reason=enhance_reason(reason, {"verdict": verdict.value}),
            policy_name=policy_name,
            cost_breakdown=cost_breakdown,
        )

    # 1. PROTECT override — safety beats fatigue/budget/timing, full stop.
    if candidate.action_type == CategoryHint.PROTECT and moment.signal_strength >= PROTECT_SIGNAL_MIN:
        return decision(
            Verdict.SEND,
            Channel.PUSH,
            "protective interruption — overrides engagement budget, fatigue, and quiet hours.",
        )

    # 2. Weekly engagement budget exhausted.
    if customer_state.engagement_budget_remaining <= 0:
        return decision(Verdict.SILENCE, Channel.NONE, "weekly engagement budget spent.")

    # 3. Quiet hours — hold non-protect nudges for a better moment.
    if _is_quiet_hour(moment.event.timestamp.hour):
        return decision(Verdict.DEFER, Channel.NONE, "deferred to a better moment (quiet hours).")

    # 4. Not worth the interruption at all.
    if net_score < SEND_THRESHOLD:
        return decision(Verdict.SILENCE, Channel.NONE, "nudge value below interruption cost.")

    # 5. Worth saying, not worth interrupting for.
    if net_score < STRONG_THRESHOLD:
        customer_state.engagement_budget_remaining -= BUDGET_COST_DOWNGRADE
        return decision(
            Verdict.DOWNGRADE,
            Channel.INAPP,
            "worth saying, not worth interrupting for — sent to in-app inbox only.",
        )

    # 6. High value, low enough cost — send now.
    customer_state.engagement_budget_remaining -= BUDGET_COST_SEND
    return decision(Verdict.SEND, Channel.PUSH, "high value, acceptable interruption cost — send now.")
