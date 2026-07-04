"""CLI: run both policies over the same 30-day event stream and compare.

    python run_sim.py --seed 42 [--export governance_log.csv]
"""

from __future__ import annotations

import argparse

from config import DEFAULT_SEED, SIM_DAYS
from governance import GovernanceLog
from models import Verdict
from policies import NaiveBaselinePolicy, RunResult, VivekPolicy
from simulator.event_stream import generate_event_stream


def compute_metrics(result: RunResult) -> dict:
    cs = result.customer_state
    messages = cs.messages_sent
    actions = cs.actions_taken
    mutes = cs.mutes
    conversion = actions / messages if messages else 0.0
    mute_rate = mutes / messages if messages else 0.0
    silence_count = sum(1 for d in result.decisions if d.verdict == Verdict.SILENCE)
    total_moments = len(result.decisions)
    silence_rate = silence_count / total_moments if total_moments else 0.0

    return {
        "policy": result.policy_name,
        "candidate_moments": total_moments,
        "messages_sent": messages,
        "actions_taken": actions,
        "conversion_rate": conversion,
        "mutes": mutes,
        "mute_rate": mute_rate,
        "uninstall_risk": cs.uninstall_risk,
        "trust_score": cs.trust_score,
        "silence_rate": silence_rate,
    }


def print_report(baseline_metrics: dict, vivek_metrics: dict) -> None:
    cols = ["policy", "candidate_moments", "messages_sent", "actions_taken",
            "conversion_rate", "mutes", "mute_rate", "uninstall_risk", "trust_score", "silence_rate"]
    labels = {
        "policy": "Policy", "candidate_moments": "Candidate moments",
        "messages_sent": "Messages sent", "actions_taken": "Actions taken",
        "conversion_rate": "Conversion rate", "mutes": "Mutes",
        "mute_rate": "Mute rate", "uninstall_risk": "Uninstall risk",
        "trust_score": "Trust score", "silence_rate": "Silence rate",
    }
    print("\n" + "=" * 70)
    print(f"{'Metric':<20}{'Naive Baseline':>20}{'Vivek':>20}")
    print("-" * 70)
    for c in cols[1:]:
        b, v = baseline_metrics[c], vivek_metrics[c]
        if isinstance(b, float):
            print(f"{labels[c]:<20}{b:>20.3f}{v:>20.3f}")
        else:
            print(f"{labels[c]:<20}{b:>20}{v:>20}")
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Vivek vs naive-baseline simulation")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--days", type=int, default=SIM_DAYS)
    parser.add_argument("--export", type=str, default=None, help="path to export governance CSV")
    args = parser.parse_args()

    events = generate_event_stream(seed=args.seed, days=args.days)
    print(f"Simulating {len(events)} events over {args.days} days for Meera (seed={args.seed})")

    baseline_result = NaiveBaselinePolicy().run(events, seed=args.seed)
    vivek_result = VivekPolicy().run(events, seed=args.seed)

    baseline_metrics = compute_metrics(baseline_result)
    vivek_metrics = compute_metrics(vivek_result)
    print_report(baseline_metrics, vivek_metrics)

    log = GovernanceLog()
    log.record_all(baseline_result.decisions)
    log.record_all(vivek_result.decisions)

    if args.export:
        path = log.export_csv(args.export)
        print(f"\nGovernance log exported to {path} ({len(log.rows)} rows)")

    print("\nSample Vivek reasoning feed:")
    for d in vivek_result.decisions[:12]:
        print(
            f"  Day {d.moment.event.day:2d} · {d.moment.event.type.value:24s} -> "
            f"{d.verdict.value:10s} | {d.reason}"
        )


if __name__ == "__main__":
    main()
