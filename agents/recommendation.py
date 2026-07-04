"""Recommendation agent: turns a Moment into a concrete Candidate action.

expected_value = signal_strength * business_value(category)

business_value is a static per-category commercial weight (config.py);
signal_strength is how strong/urgent this specific moment is. Multiplying
them keeps "how good is this opportunity" and "how commercially valuable
is this category" as separately tunable knobs.
"""

from __future__ import annotations

from config import BUSINESS_VALUE
from llm import enhance_message
from models import Candidate, CustomerState, EventType, Moment

_TEMPLATES: dict[EventType, str] = {
    EventType.SALARY_CREDIT: "Your salary landed a little higher this month — want to see a top-up SIP that fits it?",
    EventType.SURPLUS_DETECTED: "Looks like you have some surplus balance — want a quick auto-save suggestion?",
    EventType.TRAVEL_SPEND: "Traveling? Your card's forex fee waiver is active — want to see travel offers?",
    EventType.LARGE_DEBIT: "We noticed a large debit today. Everything okay? Here's your balance snapshot.",
    EventType.EMI_DUE: "Your EMI is due soon — here's a quick balance check so it goes through smoothly.",
    EventType.EMI_BOUNCE_RISK: "Your EMI may not go through with your current balance — want to add funds now?",
    EventType.LOW_BALANCE_BEFORE_BILL: "A bill is coming up and your balance looks tight — want a low-balance alert set up?",
    EventType.NEW_PAYEE_LARGE_TRANSFER: "That's a large transfer to a new payee. Please confirm this was you.",
    EventType.DORMANCY_TICK: "It's been a while — here's a 1-minute look at where your money went this month.",
}


def recommend(moment: Moment, customer_state: CustomerState | None = None) -> Candidate:
    template = _TEMPLATES.get(
        moment.event.type, "We spotted something worth a quick look in your account."
    )
    message = enhance_message(template, {"event": moment.event.model_dump(), "category": moment.category_hint})

    business_value = BUSINESS_VALUE[moment.category_hint.value]
    expected_value = moment.signal_strength * business_value

    # Learning loop: categories that have recently drawn dismissals/mutes
    # are gently discounted, so Vivek gets more conservative about a
    # category the customer keeps showing us they don't want.
    if customer_state is not None:
        fatigue = customer_state.category_fatigue.get(moment.category_hint.value, 0.0)
        expected_value *= (1 - 0.3 * fatigue)

    expected_value = min(1.0, max(0.0, expected_value))

    return Candidate(
        moment=moment,
        action_type=moment.category_hint,
        message=message,
        expected_value=expected_value,
    )
