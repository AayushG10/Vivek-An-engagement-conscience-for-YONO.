"""Two policies run over the identical event stream from an identical
starting CustomerState:

  NaiveBaselinePolicy — "banks today". SEND (push) on every candidate
  whose expected_value clears LOW_EV_THRESHOLD. No interruption-cost
  gating, no budget, no quiet hours. It still has the real-world
  interruption cost *computed* for it (that's an objective property of
  the moment, not something the bank is choosing to look at) — the
  response model uses that real cost to decide whether the simulated
  customer acts or mutes, exactly as it would in reality. The baseline
  just never consults it before hitting send.

  VivekPolicy — runs the full LangGraph pipeline in graph.py: sensing,
  recommendation, the interruption-cost silence brain, arbitration, and
  the feedback/learning loop.

Both policies also refill Vivek's weekly engagement budget every 7 days
(the baseline never uses a budget at all, so refilling it is a no-op for
its own decisions but keeps the field meaningful if ever inspected).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from agents.feedback import run_feedback
from agents.interruption_cost import compute_interruption_cost
from agents.recommendation import recommend
from agents.sensing import sense, update_bookkeeping
from config import DEFAULT_SEED, LOW_EV_THRESHOLD, WEEKLY_ENGAGEMENT_BUDGET
from graph import run_event_through_graph
from models import Candidate, Channel, CustomerState, Decision, Event, Verdict
from response_model import ResponseOutcome


@dataclass
class RunResult:
    policy_name: str
    customer_state: CustomerState
    decisions: list[Decision] = field(default_factory=list)
    outcomes: list[ResponseOutcome] = field(default_factory=list)


def _refill_weekly_budget(customer_state: CustomerState, day: int, seen_weeks: set[int]) -> None:
    week = (day - 1) // 7
    if week not in seen_weeks:
        seen_weeks.add(week)
        customer_state.engagement_budget_remaining = WEEKLY_ENGAGEMENT_BUDGET


def _naive_decision(
    candidate: Candidate, interruption_cost: float, cost_breakdown: dict[str, float]
) -> Decision:
    if candidate.expected_value > LOW_EV_THRESHOLD:
        verdict, channel = Verdict.SEND, Channel.PUSH
        reason = "expected value above threshold — send now (fatigue/timing/budget not considered)."
    else:
        verdict, channel = Verdict.SILENCE, Channel.NONE
        reason = "expected value below threshold — nothing to send."

    return Decision(
        moment=candidate.moment,
        candidate=candidate,
        verdict=verdict,
        channel=channel,
        interruption_cost=interruption_cost,
        net_score=candidate.expected_value,
        reason=reason,
        policy_name="Naive Baseline",
        cost_breakdown=cost_breakdown,
    )


class NaiveBaselinePolicy:
    name = "Naive Baseline"

    def run(self, events: list[Event], seed: int = DEFAULT_SEED) -> RunResult:
        customer_state = CustomerState()
        rng = np.random.default_rng(seed)
        seen_weeks: set[int] = set()
        result = RunResult(policy_name=self.name, customer_state=customer_state)

        for event in events:
            _refill_weekly_budget(customer_state, event.day, seen_weeks)
            moment = sense(event)
            if moment is None:
                update_bookkeeping(event, customer_state)
                continue

            candidate = recommend(moment, customer_state)
            cost, breakdown = compute_interruption_cost(moment, customer_state)
            decision = _naive_decision(candidate, cost, breakdown)
            outcome = run_feedback(decision, customer_state, rng)
            update_bookkeeping(event, customer_state)

            result.decisions.append(decision)
            result.outcomes.append(outcome)

        return result


class VivekPolicy:
    name = "Vivek"

    def run(self, events: list[Event], seed: int = DEFAULT_SEED) -> RunResult:
        customer_state = CustomerState()
        rng = np.random.default_rng(seed)
        seen_weeks: set[int] = set()
        result = RunResult(policy_name=self.name, customer_state=customer_state)

        for event in events:
            _refill_weekly_budget(customer_state, event.day, seen_weeks)
            decision, outcome = run_event_through_graph(event, customer_state, rng, policy_name=self.name)
            if decision is not None:
                result.decisions.append(decision)
                result.outcomes.append(outcome)

        return result
