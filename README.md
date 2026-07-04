# Vivek — an Engagement Conscience for YONO

**SBI @ GFF 2026 · Problem Statement 3 — Digital Engagement**

Most bank engagement systems answer one question: *what should we tell this
customer?* Vivek answers a second, usually-skipped question first: *should
we interrupt them at all, right now?*

It's a multi-agent decision graph (built with LangGraph) that sits between
"we detected something" and "we sent a push notification." On the same
simulated customer, the same 30-day event stream, and the same starting
state, it runs two policies side by side:

- **Naive Baseline** — "banks today." Sends a push on every candidate whose
  expected value clears a threshold. No fatigue tracking, no budget, no
  quiet hours.
- **Vivek** — routes every candidate through a silence brain that scores the
  cost of interrupting *this* customer *right now*, then arbitrates SEND vs
  DEFER vs DOWNGRADE vs SILENCE.

Across seeds, Vivek consistently sends ~45–50% fewer messages while showing
higher conversion, near-zero mute rate, and lower uninstall risk — and none
of that is hardcoded. It falls out of a single documented response model
(below) reacting differently to good decisions vs bad ones.

## Running it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# terminal report (fast, offline, no API key needed)
python run_sim.py --seed 42
python run_sim.py --seed 42 --export governance_log.csv

# the demo
streamlit run app.py
```

Same seed → identical run, every time. No LLM API key is required — `llm.py`
is an isolated, optional wrapper for nicer copy; every decision is 100%
deterministic and computed without it.

## Architecture: an explicit graph, not a monolith

### System diagram

`graph.py` compiles a LangGraph `StateGraph` with six nodes. Five do the
actual thinking; the sixth (`finalize`) is bookkeeping that has to happen
*after* the others for reasons explained below. One conditional edge lets
non-engagement-worthy events (an `app_open`) skip straight past the whole
decision pipeline:

```mermaid
flowchart LR
    S([Event in]) --> Sensing["sensing\nEvent → Moment?"]
    Sensing -- "moment found" --> Rec["recommendation\nMoment → Candidate"]
    Sensing -- "no moment\n(app_open, dormancy...)" --> Fin
    Rec --> Cost["interruption_cost\n★ THE SILENCE BRAIN ★"]
    Cost --> Arb["arbitration\n★ THE BRAIN ★\nverdict + reason"]
    Arb --> FB["feedback\nlearning loop + response sim"]
    FB --> Fin["finalize\nupdate_bookkeeping"]
    Fin --> E([END])

    style Cost fill:#6D28D9,color:#fff
    style Arb fill:#4C1D95,color:#fff
```

This is the literal shape of `build_vivek_graph()`:

```python
graph.set_entry_point("sensing")
graph.add_conditional_edges(
    "sensing", _route_after_sensing, {"continue": "recommendation", "stop": "finalize"}
)
graph.add_edge("recommendation", "interruption_cost")
graph.add_edge("interruption_cost", "arbitration")
graph.add_edge("arbitration", "feedback")
graph.add_edge("feedback", "finalize")
graph.add_edge("finalize", END)
```

`policies.py` invokes this compiled graph once per `Event`, in order, for
the whole 30-day stream — `CustomerState` is a mutable Pydantic object
passed by reference, so budget/trust/fatigue evolve across invocations
exactly as they would in a real stateful engagement service. The graph
itself is compiled exactly once and reused (`get_compiled_graph()`), not
rebuilt per event.

### `GraphState` — what flows through the graph

Every node reads from and writes back into one shared `TypedDict`
(`graph.py:GraphState`). Nodes return only the keys they change; LangGraph
merges the rest forward:

| Field | Set by | Consumed by |
|---|---|---|
| `event`, `customer_state`, `policy_name`, `rng` | caller (`run_event_through_graph`) | every node |
| `moment` | `sensing` | `recommendation`, routing |
| `candidate` | `recommendation` | `interruption_cost`, `arbitration` |
| `interruption_cost`, `cost_breakdown` | `interruption_cost` | `arbitration`, governance log |
| `decision` | `arbitration` | `feedback`, caller |
| `outcome` | `feedback` | caller (metrics) |

### Agent-by-agent

- **`agents/sensing.py`** — turns a raw `Event` into a candidate `Moment`
  (or nothing — an `app_open` is bookkeeping, never a reason to message
  anyone). Maps each `EventType` to a `CategoryHint` (sell/help/protect)
  and a `signal_strength ∈ [0,1]` — e.g. a salary credit only becomes a
  SELL moment once it's >5% above Meera's average, and a new-payee
  transfer only becomes PROTECT if it's both large *and* at an odd hour.
- **`agents/recommendation.py`** — turns a `Moment` into a `Candidate`:
  `expected_value = signal_strength × business_value(category)`, gently
  discounted by `customer_state.category_fatigue[category]` — anything the
  learning loop has picked up about that category's recent fatigue.
- **`agents/interruption_cost.py`** — **the silence brain.** A weighted sum
  of five sub-scores, each in `[0, 1]` (weights in `config.COST_WEIGHTS`,
  sum to 1.0):
  - `fatigue` (0.25) — nudges already sent in the last 24h / 7d
  - `timing` (0.15) — quiet hours (22:00–08:00) cost far more than daytime
  - `dismiss_history` (0.15) — has this person been ignoring us lately?
  - `moment_sensitivity` (0.35) — never sell into financial stress: a SELL
    candidate is expensive both *during* a stress event (large debit, EMI
    bounce risk, low balance before a bill) and for a short recency window
    right after one. A HELP/PROTECT response *to* that same stress event is
    not penalized for it — it's the appropriate response, not the problem.
  - `session_context` (0.10) — cheap to reach someone already in-app,
    expensive to cold-push them
  - `moment_sensitivity` carries the heaviest weight deliberately: it's the
    "never kick someone when they're down" rule, and it's the one sub-score
    a judge is most likely to poke at.
- **`agents/arbitration.py`** — **the brain.** The only place in the
  codebase allowed to emit a verdict. Fixed priority order, every branch
  writes a reason:
  1. PROTECT override — safety always beats fatigue/budget/timing.
  2. Weekly engagement budget exhausted → SILENCE.
  3. Quiet hours (non-protect) → DEFER.
  4. `net_score = expected_value − interruption_cost` below `SEND_THRESHOLD`
     → SILENCE.
  5. Moderate net_score (between `SEND_THRESHOLD` and `STRONG_THRESHOLD`) →
     DOWNGRADE to in-app inbox only.
  6. High net_score → SEND via push.
- **`agents/feedback.py`** — closes the loop: runs the response-model
  simulation and updates `dismiss_rate` / `category_fatigue` (see Learning
  loop below).
- **`finalize`** (in `graph.py`, not its own agent module) — calls
  `sensing.update_bookkeeping()` to set `last_event_type` / `last_event_day`
  / `last_app_open_day` for the *next* event. This deliberately runs last:
  if bookkeeping updated before `interruption_cost` ran, the current
  event would always see itself as its own "last event," and the
  debit-then-sell suppression teaching moment (below) would never fire —
  the moment_sensitivity sub-score would never see the *prior* event.

### Data model relationships (`models.py`)

```
Event  →  Moment  →  Candidate  →  Decision
(raw     (category   (action_type,   (verdict, channel,
 signal)  hint +      message,        interruption_cost,
          signal_     expected_       net_score, reason,
          strength)   value)          cost_breakdown)
```

`CustomerState` isn't part of that chain — it's the mutable context every
stage reads and (for `arbitration`/`feedback`) writes: budget, fatigue
counters, `dismiss_rate`, `category_fatigue`, `trust_score`,
`uninstall_risk`, and `nudge_history` (used to recompute the 24h/7d fatigue
windows on every event).

### Two policies, one graph

```python
class NaiveBaselinePolicy:
    # sense() → recommend() → compute_interruption_cost() [computed but ignored]
    # → a one-line threshold check → run_feedback()
    ...

class VivekPolicy:
    # run_event_through_graph() — the full 6-node graph above
    ...
```

Both call the *same* `sense`, `recommend`, `compute_interruption_cost`, and
`run_feedback` functions from `agents/` — the baseline just substitutes a
one-line `_naive_decision()` for the arbitration node, and never checks
`engagement_budget_remaining` or quiet hours. This is deliberate: the
comparison has to share every piece of machinery except the one thing
being tested (does the sender consult interruption cost or not), or the
result wouldn't mean anything.

### Traced example: the PROTECT override firing (seed 42, day 18)

A real `graph.invoke()` from this run, field by field:

```
Event      new_payee_large_transfer · day 18, 23:10 · amount ₹48,000
             (brand-new payee, odd hour, large amount)

sensing    → Moment(category_hint=PROTECT, signal_strength=0.95)
             odd hour (23:10, inside 22:00–08:00) + amount ≥ ₹20,000
             ⇒ scam-shaped, per agents/sensing.py

recommend  → Candidate(action_type=PROTECT,
                        expected_value=0.95 × 0.75 = 0.7125)

interruption_cost → breakdown:
    fatigue=0.75  timing=1.0  dismiss_history=0.367
    moment_sensitivity=0.10  session_context=0.60
             → total interruption_cost = 0.4876
             (quiet hours + fatigue from prior sends make this a
              genuinely expensive moment to interrupt)

arbitration → net_score = 0.7125 − 0.4876 = 0.2249
             action_type == PROTECT and signal_strength (0.95) ≥
             PROTECT_SIGNAL_MIN (0.6)
             ⇒ SEND / push, bypassing steps 2–6 entirely
             reason: "protective interruption — overrides engagement
                      budget, fatigue, and quiet hours."

feedback   → response model rolls the dice: acted=False, muted=False
             (P(act)=0.201, P(mute)=0.067 for this roll)
```

Even though this is objectively an expensive moment to interrupt (high
fatigue, dead of night, mediocre net_score), the PROTECT branch never even
reaches the cost/budget checks — which is exactly the point: safety is not
a cost/benefit decision.

## The response model — what keeps the demo honest

This is the one piece of "physics" both policies are judged against. It's
deliberately simple and fully described here so a judge can check it isn't
rigged:

```
P(act)  = BASE_CTR × expected_value × (1 − interruption_cost)
P(mute) = MUTE_BASE × interruption_cost × fatigue_factor × channel_factor
```

- Acting is **less** likely the worse the moment (high interruption cost).
- Muting is **more** likely the worse the moment, and more likely under
  fatigue (`fatigue_factor = 1 + 0.15 × nudges_last_24h`).
- A DOWNGRADE (in-app inbox) is inherently less intrusive than a push, so
  `channel_factor` scales mute probability down (0.4× for in-app, vs 1.0×
  for push) — the customer has to go looking for it, so it can't annoy them
  the way an unsolicited push can.
- On a delivery at a "bad moment" (`interruption_cost ≥
  BAD_MOMENT_COST_THRESHOLD`), `uninstall_risk` ticks up and `trust_score`
  drops.
- On SILENCE/DEFER, nothing is delivered — nothing can be acted on or
  dismissed — but `trust_score` recovers slightly. Restraint is rewarded.

The **naive baseline's own decision rule ignores interruption cost** (that's
the whole point — it's what banks do today). But the real interruption cost
of each moment is still computed and fed into the response model, because
it's an objective property of the situation, not something the sender is
choosing to look at. The baseline pays the cost of moments it never
considered; Vivek doesn't, because it looked.

Note: with Vivek sending far fewer messages, per-message conversion rate can
be noisier at small sample sizes (occasionally lower on an unlucky seed) —
but mute rate, uninstall risk, and trust score are consistently better for
Vivek across seeds (verified by averaging 40 seeds during development:
Vivek's conversion rate beat baseline's in 28/40 runs, and its mean
conversion, mute rate, uninstall risk, and trust score all beat baseline's).

## Learning loop — a contextual bandit, not RL

Framed honestly, not oversold: this is a running-average update, not a value
function or replay buffer.

- **action** = the verdict arbitration already chose (SEND/DEFER/DOWNGRADE/
  SILENCE)
- **reward** = a long-term-engagement proxy — did the customer's simulated
  reaction (act/dismiss/mute) push `trust_score` up or down?

After every delivered nudge, `agents/feedback.py` nudges two running
averages towards the observed outcome at `config.LEARNING_RATE`:
`customer_state.dismiss_rate` (feeds straight back into next-turn
interruption cost) and `customer_state.category_fatigue[category]` (feeds
back into `recommendation.py`'s `expected_value` for that category). Over
30 days this visibly makes Vivek more conservative about a category the
customer keeps dismissing or muting — without pretending to be more than a
simple epsilon-greedy-style bandit.

## Governance — the compliance artifact

`governance.py` is an append-only log. Every `Decision` — SILENCE included —
is recorded with `day, verdict, category, reason, interruption_cost,
net_score`, exportable via `export_csv()`. It answers "why did (or didn't)
the bank message this customer at this moment?" for any point in the run.

Mapped to two real frameworks a judge may ask about:

- **DBS's PURE framework** — Purposeful (every send ties to a real signal,
  never a blast), Unsurprising (quiet hours + fatigue prevent surprise
  interruptions), Respectful (the engagement budget and mute-sensitivity are
  literally a respect budget), Explainable (every row has a plain-English
  reason, including every silence).
- **India's DPDP Act 2023 + RBI expectations** — purpose limitation (each
  message maps to one detected moment, not a standing license to nudge),
  data minimisation in what triggers a message, and an auditable record of
  every customer-facing decision a regulator or ombudsman could request.

## Project structure

```
vivek/
├── config.py                 # every tunable weight/threshold, one place
├── models.py                 # Pydantic: Event, Moment, Candidate, Decision, CustomerState
├── simulator/
│   ├── customer.py           # Meera's profile
│   └── event_stream.py       # seedable 30-day event generator + teaching moments
├── agents/
│   ├── sensing.py
│   ├── recommendation.py
│   ├── interruption_cost.py  # the silence brain
│   ├── arbitration.py        # the brain
│   └── feedback.py           # the learning loop
├── graph.py                   # LangGraph wiring
├── policies.py                 # NaiveBaselinePolicy vs VivekPolicy
├── response_model.py           # simulated customer reaction
├── governance.py               # append-only explainability log
├── run_sim.py                  # CLI report
└── app.py                      # Streamlit two-panel demo
```

## Guardrails honored

- No hardcoded win numbers — the baseline/Vivek gap emerges from the
  response model reacting to different decisions, not from a scoreboard
  fudge.
- Every weight/threshold lives in `config.py`, tunable live during a demo.
- The PROTECT override (scam-shaped new-payee transfer, quiet hours, large
  amount) always fires regardless of budget/fatigue/quiet-hours.
- No real customer data. Meera is fully synthetic.
