"""Append-only explainability log — the compliance artifact.

Every Decision either policy makes — including every SILENCE — is
recorded as a row here with a plain-English reason. This is the artifact
that answers "why did (or didn't) the bank message this customer at this
moment?" for any point in a run, mapped in the README to DBS's PURE
framework (Purposeful, Unsurprising, Respectful, Explainable) and to
India's DPDP Act 2023 / RBI digital-lending and outsourcing guidance on
customer communication and consent.

Deliberately dumb and append-only: no row is ever edited or deleted once
written, matching the audit-log expectations a real bank's compliance
team would have.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from models import Decision


@dataclass
class GovernanceLog:
    rows: list[dict] = field(default_factory=list)

    def record(self, decision: Decision) -> None:
        event = decision.moment.event
        self.rows.append(
            {
                "day": event.day,
                "timestamp": event.timestamp.isoformat(),
                "policy": decision.policy_name,
                "event_type": event.type.value,
                "category": decision.candidate.action_type.value,
                "verdict": decision.verdict.value,
                "channel": decision.channel.value,
                "expected_value": round(decision.candidate.expected_value, 4),
                "interruption_cost": round(decision.interruption_cost, 4),
                "net_score": round(decision.net_score, 4),
                "reason": decision.reason,
                "fatigue": round(decision.cost_breakdown.get("fatigue", 0.0), 4),
                "timing": round(decision.cost_breakdown.get("timing", 0.0), 4),
                "dismiss_history": round(decision.cost_breakdown.get("dismiss_history", 0.0), 4),
                "moment_sensitivity": round(decision.cost_breakdown.get("moment_sensitivity", 0.0), 4),
                "session_context": round(decision.cost_breakdown.get("session_context", 0.0), 4),
            }
        )

    def record_all(self, decisions: list[Decision]) -> None:
        for d in decisions:
            self.record(d)

    def as_dataframe(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows)

    def export_csv(self, path: str | Path) -> str:
        path = Path(path)
        self.as_dataframe().to_csv(path, index=False)
        return str(path)
