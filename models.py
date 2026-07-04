"""Pydantic data models shared across the Vivek engagement engine."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class EventType(str, Enum):
    SALARY_CREDIT = "salary_credit"
    SURPLUS_DETECTED = "surplus_detected"
    LARGE_DEBIT = "large_debit"
    TRAVEL_SPEND = "travel_spend"
    EMI_DUE = "emi_due"
    EMI_BOUNCE_RISK = "emi_bounce_risk"
    LOW_BALANCE_BEFORE_BILL = "low_balance_before_bill"
    NEW_PAYEE_LARGE_TRANSFER = "new_payee_large_transfer"
    APP_OPEN = "app_open"
    NUDGE_DISMISSED = "nudge_dismissed"
    DORMANCY_TICK = "dormancy_tick"


class CategoryHint(str, Enum):
    SELL = "sell"
    HELP = "help"
    PROTECT = "protect"


class Verdict(str, Enum):
    SEND = "SEND"
    DEFER = "DEFER"
    DOWNGRADE = "DOWNGRADE"
    SILENCE = "SILENCE"


class Channel(str, Enum):
    PUSH = "push"
    INAPP = "inapp"
    NONE = "none"


class Event(BaseModel):
    id: str
    day: int
    timestamp: datetime
    type: EventType
    amount: float = 0.0
    meta: dict[str, Any] = Field(default_factory=dict)


class Moment(BaseModel):
    event: Event
    category_hint: CategoryHint
    signal_strength: float = Field(ge=0.0, le=1.0)


class Candidate(BaseModel):
    moment: Moment
    action_type: CategoryHint
    message: str
    expected_value: float = Field(ge=0.0, le=1.0)


class Decision(BaseModel):
    moment: Moment
    candidate: Candidate
    verdict: Verdict
    channel: Channel
    interruption_cost: float = Field(ge=0.0, le=1.0)
    net_score: float
    reason: str
    policy_name: str
    cost_breakdown: dict[str, float] = Field(default_factory=dict)


class CustomerState(BaseModel):
    nudges_last_24h: int = 0
    nudges_last_7d: int = 0
    dismiss_rate: float = Field(default=0.15, ge=0.0, le=1.0)
    engagement_budget_remaining: float = 5.0
    muted: bool = False
    uninstall_risk: float = Field(default=0.05, ge=0.0, le=1.0)
    last_event_type: Optional[EventType] = None
    last_event_day: Optional[int] = None
    last_app_open_day: Optional[int] = None
    trust_score: float = Field(default=0.7, ge=0.0, le=1.0)
    messages_sent: int = 0
    actions_taken: int = 0
    mutes: int = 0
    # per-category running fatigue sensitivity used by the learning loop
    category_fatigue: dict[str, float] = Field(
        default_factory=lambda: {"sell": 0.0, "help": 0.0, "protect": 0.0}
    )
    # days on which a nudge was delivered, used to recompute 24h/7d fatigue windows
    nudge_history: list[int] = Field(default_factory=list)
