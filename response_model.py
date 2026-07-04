"""The response model: how a simulated customer reacts to a delivered nudge.

This is what keeps the demo honest. Nothing here is rigged to make Vivek
win — it's a small, documented probability model of notification fatigue,
and the contrast between policies *emerges* from running the same model
against each policy's decisions.

    P(act)  = BASE_CTR * expected_value * (1 - interruption_cost)
    P(mute) = MUTE_BASE * interruption_cost * fatigue_factor

Acting is *less* likely the worse the moment (high interruption_cost).
Muting is *more* likely the worse the moment. A DOWNGRADE (in-app inbox)
is inherently less intrusive than a push, so it scales mute probability
down by CHANNEL_MUTE_FACTOR — the customer has to go looking for it, so
it can't annoy them the way a push notification can.

On a SEND/DOWNGRADE delivered at a "bad moment" (interruption_cost above
BAD_MOMENT_COST_THRESHOLD), uninstall_risk ticks up and trust_score drops.
On SILENCE/DEFER, nothing is delivered, so nothing can be dismissed or
acted on — but trust_score recovers slightly, because restraint is
rewarded over time exactly the way ignoring a chatty app is rewarded with
continued installs in real life.
"""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel

from config import (
    BAD_MOMENT_COST_THRESHOLD,
    BASE_CTR,
    MUTE_BASE,
    TRUST_DROP_BAD_SEND,
    TRUST_RECOVERY_RESTRAINT,
    UNINSTALL_RISK_STEP,
)
from models import Candidate, Channel, CustomerState, Decision, Verdict

CHANNEL_MUTE_FACTOR = {
    Channel.PUSH: 1.0,
    Channel.INAPP: 0.4,
    Channel.NONE: 0.0,
}


class ResponseOutcome(BaseModel):
    delivered: bool
    acted: bool = False
    muted: bool = False
    p_act: float = 0.0
    p_mute: float = 0.0


def _fatigue_factor(customer_state: CustomerState) -> float:
    """Higher recent nudge volume makes muting more likely per delivery."""
    return 1.0 + 0.15 * customer_state.nudges_last_24h


def simulate_response(
    decision: Decision, customer_state: CustomerState, rng: np.random.Generator
) -> ResponseOutcome:
    if decision.verdict not in (Verdict.SEND, Verdict.DOWNGRADE):
        return ResponseOutcome(delivered=False)

    candidate: Candidate = decision.candidate
    cost = decision.interruption_cost
    channel_factor = CHANNEL_MUTE_FACTOR[decision.channel]

    p_act = BASE_CTR * candidate.expected_value * (1 - cost)
    p_mute = MUTE_BASE * cost * _fatigue_factor(customer_state) * channel_factor
    p_act = float(np.clip(p_act, 0.0, 1.0))
    p_mute = float(np.clip(p_mute, 0.0, 1.0))

    acted = bool(rng.random() < p_act)
    muted = (not acted) and bool(rng.random() < p_mute)

    if cost >= BAD_MOMENT_COST_THRESHOLD:
        customer_state.uninstall_risk = min(1.0, customer_state.uninstall_risk + UNINSTALL_RISK_STEP)
        customer_state.trust_score = max(0.0, customer_state.trust_score - TRUST_DROP_BAD_SEND)

    return ResponseOutcome(delivered=True, acted=acted, muted=muted, p_act=p_act, p_mute=p_mute)


def apply_restraint(customer_state: CustomerState) -> None:
    """Reward SILENCE/DEFER: trust slowly recovers when we hold back."""
    customer_state.trust_score = min(1.0, customer_state.trust_score + TRUST_RECOVERY_RESTRAINT)
