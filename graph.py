"""LangGraph wiring of the agent pipeline.

Explicit graph, not a monolith: each node is a single agent with one job.

    sensing -> recommendation -> interruption_cost -> arbitration -> feedback

If sensing decides an event isn't engagement-worthy, the graph short-circuits
straight to END (an app_open, for instance, updates session-context
bookkeeping but never reaches recommendation/arbitration).

The graph is compiled once and re-invoked per event; CustomerState is a
mutable Pydantic object passed by reference, so its evolution (budget,
trust, fatigue) persists across invocations exactly as it would in a real
stateful engagement service.
"""

from __future__ import annotations

from typing import Any, Optional, TypedDict

import numpy as np
from langgraph.graph import END, StateGraph

from agents.arbitration import arbitrate
from agents.feedback import run_feedback
from agents.interruption_cost import compute_interruption_cost
from agents.recommendation import recommend
from agents.sensing import sense, update_bookkeeping
from models import Candidate, CustomerState, Decision, Event, Moment
from response_model import ResponseOutcome


class GraphState(TypedDict, total=False):
    event: Event
    customer_state: CustomerState
    policy_name: str
    rng: Any
    moment: Optional[Moment]
    candidate: Optional[Candidate]
    interruption_cost: float
    cost_breakdown: dict[str, float]
    decision: Optional[Decision]
    outcome: Optional[ResponseOutcome]


def _sensing_node(state: GraphState) -> dict:
    # Deliberately does NOT update bookkeeping yet: interruption_cost needs
    # to see last_event_type/last_app_open_day as of *before* this event,
    # so bookkeeping is only applied in _finalize_node, once this event's
    # own cost has already been computed against the prior state.
    moment = sense(state["event"])
    return {"moment": moment}


def _finalize_node(state: GraphState) -> dict:
    update_bookkeeping(state["event"], state["customer_state"])
    return {}


def _recommendation_node(state: GraphState) -> dict:
    moment = state["moment"]
    if moment is None:
        return {"candidate": None}
    candidate = recommend(moment, state["customer_state"])
    return {"candidate": candidate}


def _interruption_cost_node(state: GraphState) -> dict:
    candidate = state["candidate"]
    if candidate is None:
        return {"interruption_cost": 0.0, "cost_breakdown": {}}
    cost, breakdown = compute_interruption_cost(candidate.moment, state["customer_state"])
    return {"interruption_cost": cost, "cost_breakdown": breakdown}


def _arbitration_node(state: GraphState) -> dict:
    candidate = state["candidate"]
    if candidate is None:
        return {"decision": None}
    decision = arbitrate(
        candidate,
        state["interruption_cost"],
        state["cost_breakdown"],
        state["customer_state"],
        policy_name=state.get("policy_name", "Vivek"),
    )
    return {"decision": decision}


def _feedback_node(state: GraphState) -> dict:
    decision = state["decision"]
    if decision is None:
        return {"outcome": None}
    outcome = run_feedback(decision, state["customer_state"], state["rng"])
    return {"outcome": outcome}


def _route_after_sensing(state: GraphState) -> str:
    return "continue" if state["moment"] is not None else "stop"


def build_vivek_graph():
    graph = StateGraph(GraphState)
    graph.add_node("sensing", _sensing_node)
    graph.add_node("recommendation", _recommendation_node)
    graph.add_node("interruption_cost", _interruption_cost_node)
    graph.add_node("arbitration", _arbitration_node)
    graph.add_node("feedback", _feedback_node)
    graph.add_node("finalize", _finalize_node)

    graph.set_entry_point("sensing")
    graph.add_conditional_edges(
        "sensing", _route_after_sensing, {"continue": "recommendation", "stop": "finalize"}
    )
    graph.add_edge("recommendation", "interruption_cost")
    graph.add_edge("interruption_cost", "arbitration")
    graph.add_edge("arbitration", "feedback")
    graph.add_edge("feedback", "finalize")
    graph.add_edge("finalize", END)

    return graph.compile()


_COMPILED_GRAPH = None


def get_compiled_graph():
    global _COMPILED_GRAPH
    if _COMPILED_GRAPH is None:
        _COMPILED_GRAPH = build_vivek_graph()
    return _COMPILED_GRAPH


def run_event_through_graph(
    event: Event,
    customer_state: CustomerState,
    rng: np.random.Generator,
    policy_name: str = "Vivek",
) -> tuple[Optional[Decision], Optional[ResponseOutcome]]:
    """Run a single event through the full Vivek agent graph.

    Returns (decision, outcome) — both None if the event wasn't even a
    candidate Moment (e.g. an app_open).
    """
    graph = get_compiled_graph()
    result: GraphState = graph.invoke(
        {
            "event": event,
            "customer_state": customer_state,
            "policy_name": policy_name,
            "rng": rng,
        }
    )
    return result.get("decision"), result.get("outcome")
