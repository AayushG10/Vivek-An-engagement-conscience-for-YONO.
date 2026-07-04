"""All tunable weights and thresholds for Vivek, in one place.

Everything a judge might want to "turn a dial" on during the live demo
lives here. Nothing in agents/ should hardcode a magic number that
belongs here instead.
"""

# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------
SIM_DAYS = 30
DEFAULT_SEED = 42

# ---------------------------------------------------------------------------
# Business value per action_type (used to turn signal_strength into
# expected_value = signal_strength * business_value)
# ---------------------------------------------------------------------------
BUSINESS_VALUE = {
    "sell": 0.9,      # cross-sell / upsell — high commercial value
    "help": 0.55,     # proactive assistance — builds trust, moderate value
    "protect": 0.75,  # fraud/safety — high value, but never gated by cost
}

# ---------------------------------------------------------------------------
# Interruption cost — THE SILENCE BRAIN
# Sub-score weights must sum to 1.0
# ---------------------------------------------------------------------------
COST_WEIGHTS = {
    "fatigue": 0.25,
    "timing": 0.15,
    "dismiss_history": 0.15,
    "moment_sensitivity": 0.35,
    "session_context": 0.10,
}

# fatigue sub-score normalization caps
FATIGUE_24H_CAP = 3          # nudges/24h at which fatigue sub-score saturates
FATIGUE_7D_CAP = 8           # nudges/7d at which fatigue sub-score saturates
FATIGUE_24H_WEIGHT = 0.6     # split between the 24h and 7d components
FATIGUE_7D_WEIGHT = 0.4

# timing (quiet hours)
QUIET_HOUR_START = 22        # 22:00
QUIET_HOUR_END = 8           # 08:00
QUIET_HOUR_COST = 1.0
ACTIVE_HOUR_COST = 0.15

# moment sensitivity — events that mean "don't upsell into stress"
STRESS_EVENT_TYPES = {
    "large_debit",
    "emi_bounce_risk",
    "low_balance_before_bill",
}
STRESS_EVENT_COST = 0.95
STRESS_EVENT_RECENCY_DAYS = 1  # how many days the stress penalty lingers

# session context
APP_OPEN_RECENCY_DAYS = 1
IN_SESSION_COST = 0.1
COLD_PUSH_COST = 0.6

# ---------------------------------------------------------------------------
# Arbitration thresholds
# ---------------------------------------------------------------------------
SEND_THRESHOLD = 0.05        # net_score below this -> SILENCE
STRONG_THRESHOLD = 0.30      # net_score above this -> SEND (push); between -> DOWNGRADE
PROTECT_SIGNAL_MIN = 0.6     # signal_strength above which PROTECT always overrides

WEEKLY_ENGAGEMENT_BUDGET = 5.0   # budget units refilled every 7 days
BUDGET_COST_SEND = 1.0
BUDGET_COST_DOWNGRADE = 0.4

# ---------------------------------------------------------------------------
# Naive baseline policy
# ---------------------------------------------------------------------------
LOW_EV_THRESHOLD = 0.15      # baseline sends push if expected_value exceeds this

# ---------------------------------------------------------------------------
# Response model (documented in README) — governs simulated customer reaction
# ---------------------------------------------------------------------------
BASE_CTR = 0.55               # base click/act probability given a delivered message
MUTE_BASE = 0.12              # base probability of muting given a delivered message
UNINSTALL_RISK_STEP = 0.05    # increment to uninstall_risk on a bad-moment SEND
TRUST_DROP_BAD_SEND = 0.06    # trust_score drop on a bad-moment SEND
TRUST_RECOVERY_RESTRAINT = 0.01  # trust_score gain on SILENCE/DEFER
BAD_MOMENT_COST_THRESHOLD = 0.55  # interruption_cost above this = "bad moment"

# ---------------------------------------------------------------------------
# Learning loop (contextual-bandit-lite)
# ---------------------------------------------------------------------------
LEARNING_RATE = 0.15          # running-average update rate for dismiss_rate etc.
EPSILON = 0.05                # exploration rate for epsilon-greedy category nudges

# ---------------------------------------------------------------------------
# Fatigue window helpers
# ---------------------------------------------------------------------------
NUDGE_WINDOW_24H = 1
NUDGE_WINDOW_7D = 7
