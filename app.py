"""Vivek — an Engagement Conscience for YONO.

Streamlit demo: run the identical 30-day event stream through the naive
"always nudge" baseline and through Vivek side by side, on the same
simulated customer, from the same starting state.
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from config import BAD_MOMENT_COST_THRESHOLD, DEFAULT_SEED, SIM_DAYS
from config import TRUST_DROP_BAD_SEND, TRUST_RECOVERY_RESTRAINT, UNINSTALL_RISK_STEP
from governance import GovernanceLog
from models import Channel, Verdict
from policies import NaiveBaselinePolicy, RunResult, VivekPolicy
from simulator.customer import MEERA
from simulator.event_stream import generate_event_stream

VIVEK_COLOR = "#6D28D9"
VIVEK_COLOR_SOFT = "#EDE9FE"
BASELINE_COLOR = "#9CA3AF"
BASELINE_COLOR_SOFT = "#F3F4F6"
DANGER_COLOR = "#DC2626"

st.set_page_config(page_title="Vivek — Engagement Conscience", layout="wide", page_icon="🤍")

st.markdown(
    f"""
    <style>
    .block-container {{ padding-top: 2rem; max-width: 1200px; }}
    div[data-testid="stMetricValue"] {{ font-size: 2rem; }}
    .vivek-card {{
        background: {VIVEK_COLOR_SOFT}; border-radius: 12px; padding: 1.2rem 1.5rem;
        border: 1px solid {VIVEK_COLOR}33;
    }}
    .baseline-card {{
        background: {BASELINE_COLOR_SOFT}; border-radius: 12px; padding: 1.2rem 1.5rem;
        border: 1px solid {BASELINE_COLOR}55;
    }}
    .feed-line {{
        font-family: 'SFMono-Regular', Consolas, monospace; font-size: 0.85rem;
        padding: 0.35rem 0.6rem; margin-bottom: 0.3rem; border-radius: 6px;
        background: white; border-left: 3px solid {VIVEK_COLOR};
    }}
    .muted-badge {{
        background: {DANGER_COLOR}; color: white; padding: 0.15rem 0.6rem;
        border-radius: 999px; font-size: 0.8rem; font-weight: 600;
    }}
    .ok-badge {{
        background: #16A34A; color: white; padding: 0.15rem 0.6rem;
        border-radius: 999px; font-size: 0.8rem; font-weight: 600;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Vivek — an Engagement Conscience for YONO")
st.caption(
    "SBI @ GFF 2026 · Problem Statement 3 — Digital Engagement · "
    f"Simulated customer: {MEERA.name}, {MEERA.age}, {MEERA.city}"
)

seed_col, btn_col, _ = st.columns([2, 1, 3])
seed = seed_col.number_input("Seed", value=DEFAULT_SEED, step=1, help="Same seed → identical run, every time.")
run_clicked = btn_col.button("▶ Run 30-day simulation", use_container_width=True, type="primary")

if run_clicked or "results" not in st.session_state:
    events = generate_event_stream(seed=int(seed), days=SIM_DAYS)
    baseline_result = NaiveBaselinePolicy().run(events, seed=int(seed))
    vivek_result = VivekPolicy().run(events, seed=int(seed))
    st.session_state["results"] = {
        "events": events,
        "baseline": baseline_result,
        "vivek": vivek_result,
        "seed": int(seed),
    }

if "results" not in st.session_state:
    st.stop()

state = st.session_state["results"]
events = state["events"]
baseline_result: RunResult = state["baseline"]
vivek_result: RunResult = state["vivek"]


# ---------------------------------------------------------------------------
# Replay helpers: recompute cumulative counters up to a given day by
# replaying the exact same side effects response_model/feedback already
# applied, so the "reveal up to day N" slider never needs separate
# snapshotting of CustomerState.
# ---------------------------------------------------------------------------
def cumulative_snapshot(result: RunResult, up_to_day: int) -> dict:
    messages = actions = mutes = silences = total = 0
    trust = 0.7
    uninstall = 0.05
    muted_flag = False
    for decision, outcome in zip(result.decisions, result.outcomes):
        if decision.moment.event.day > up_to_day:
            continue
        total += 1
        if decision.verdict == Verdict.SILENCE:
            silences += 1
        if outcome.delivered:
            messages += 1
            if outcome.acted:
                actions += 1
            if outcome.muted:
                mutes += 1
                muted_flag = True
            if decision.interruption_cost >= BAD_MOMENT_COST_THRESHOLD:
                uninstall = min(1.0, uninstall + UNINSTALL_RISK_STEP)
                trust = max(0.0, trust - TRUST_DROP_BAD_SEND)
        else:
            trust = min(1.0, trust + TRUST_RECOVERY_RESTRAINT)

    return {
        "messages": messages,
        "actions": actions,
        "mutes": mutes,
        "silences": silences,
        "total": total,
        "trust": trust,
        "uninstall": uninstall,
        "muted": muted_flag,
        "conversion": actions / messages if messages else 0.0,
        "mute_rate": mutes / messages if messages else 0.0,
        "silence_rate": silences / total if total else 0.0,
    }


def feed_line(decision) -> str:
    ev = decision.moment.event
    channel_tag = f" · {decision.channel.value}" if decision.channel != Channel.NONE else ""
    return (
        f"Day {ev.day:2d} · {ev.type.value.replace('_', ' ')} "
        f"→ {decision.verdict.value}{channel_tag} — {decision.reason}"
    )


max_day = max((e.day for e in events), default=SIM_DAYS)
day = st.slider("Reveal simulation up to day", 1, max_day, max_day)

b_snap = cumulative_snapshot(baseline_result, day)
v_snap = cumulative_snapshot(vivek_result, day)

left, right = st.columns(2)

with left:
    st.markdown('<div class="baseline-card">', unsafe_allow_html=True)
    st.subheader("Banks today (always-nudge)")
    m1, m2 = st.columns(2)
    m1.metric("Messages sent", b_snap["messages"])
    m2.metric("Actions taken", b_snap["actions"])
    st.markdown(
        f"**Muted?** {'<span class=\"muted-badge\">MUTED</span>' if b_snap['muted'] else '<span class=\"ok-badge\">active</span>'}",
        unsafe_allow_html=True,
    )
    st.caption("Uninstall risk")
    st.progress(min(1.0, b_snap["uninstall"]))
    st.caption(f"{b_snap['uninstall']*100:.1f}% · trust score {b_snap['trust']:.2f}")
    st.markdown("</div>", unsafe_allow_html=True)

with right:
    st.markdown('<div class="vivek-card">', unsafe_allow_html=True)
    st.subheader("Vivek")
    m1, m2 = st.columns(2)
    m1.metric("Messages sent", v_snap["messages"])
    m2.metric("Actions taken", v_snap["actions"])
    st.markdown(
        f"**Muted?** {'<span class=\"muted-badge\">MUTED</span>' if v_snap['muted'] else '<span class=\"ok-badge\">active</span>'}",
        unsafe_allow_html=True,
    )
    st.caption("Uninstall risk")
    st.progress(min(1.0, v_snap["uninstall"]))
    st.caption(f"{v_snap['uninstall']*100:.1f}% · trust score {v_snap['trust']:.2f}")

    st.markdown("**Live reasoning feed**")
    visible_decisions = [d for d in vivek_result.decisions if d.moment.event.day <= day]
    for d in reversed(visible_decisions[-8:]):
        st.markdown(f'<div class="feed-line">{feed_line(d)}</div>', unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Scoreboard — always reflects the full 30-day run, regardless of slider.
# ---------------------------------------------------------------------------
st.divider()
st.subheader("Scoreboard — full 30-day run")

b_final = cumulative_snapshot(baseline_result, max_day)
v_final = cumulative_snapshot(vivek_result, max_day)

card_cols = st.columns(5)
card_cols[0].metric("Messages sent", v_final["messages"], delta=v_final["messages"] - b_final["messages"])
card_cols[1].metric("Conversion rate", f"{v_final['conversion']*100:.1f}%",
                     delta=f"{(v_final['conversion']-b_final['conversion'])*100:+.1f}pp")
card_cols[2].metric("Mute rate", f"{v_final['mute_rate']*100:.1f}%",
                     delta=f"{(v_final['mute_rate']-b_final['mute_rate'])*100:+.1f}pp", delta_color="inverse")
card_cols[3].metric("Uninstall risk", f"{v_final['uninstall']*100:.1f}%",
                     delta=f"{(v_final['uninstall']-b_final['uninstall'])*100:+.1f}pp", delta_color="inverse")
card_cols[4].metric("Vivek's SILENCE rate", f"{v_final['silence_rate']*100:.1f}%")

fig = go.Figure()
categories = ["Messages sent", "Actions taken", "Mutes"]
fig.add_trace(go.Bar(
    name="Banks today", x=categories,
    y=[b_final["messages"], b_final["actions"], b_final["mutes"]],
    marker_color=BASELINE_COLOR,
))
fig.add_trace(go.Bar(
    name="Vivek", x=categories,
    y=[v_final["messages"], v_final["actions"], v_final["mutes"]],
    marker_color=VIVEK_COLOR,
))
fig.update_layout(
    barmode="group", height=380, margin=dict(t=30, l=10, r=10, b=10),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    plot_bgcolor="white", paper_bgcolor="white",
)
st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# Governance log — the explainability / compliance artifact.
# ---------------------------------------------------------------------------
log = GovernanceLog()
log.record_all(baseline_result.decisions)
log.record_all(vivek_result.decisions)
gov_df = log.as_dataframe().sort_values(["day", "policy"]).reset_index(drop=True)

with st.expander(f"Governance log — every decision, every reason ({len(gov_df)} rows)"):
    st.dataframe(gov_df, use_container_width=True, height=400)
    st.download_button(
        "Download governance log (CSV)",
        data=gov_df.to_csv(index=False).encode("utf-8"),
        file_name=f"vivek_governance_log_seed{state['seed']}.csv",
        mime="text/csv",
    )

st.caption(
    "Response model: P(act) = base_ctr × expected_value × (1 − interruption_cost); "
    "P(mute) = mute_base × interruption_cost × fatigue_factor × channel_factor. "
    "See README for the full formula and the PURE / DPDP mapping."
)
