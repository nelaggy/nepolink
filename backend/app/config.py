"""Configuration constants and algorithmic hyperparameters for NepoLink."""

from __future__ import annotations

import os
from pathlib import Path

# Synthetic world & determinism (PLAN.md Sections 1 & 4)
SEED: int = int(os.getenv("NEPOLINK_SEED", "67"))

# Paths & Gemini configuration (PLAN.md Section 5)
APP_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = APP_DIR / "data"
CACHE_DIR: Path = DATA_DIR / "cache"
THREAD_ANALYSIS_CACHE_PATH: Path = CACHE_DIR / "thread_analysis.json"

GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL: str = os.getenv("NEPOLINK_GEMINI_MODEL", "gemini-2.5-flash")

# FastAPI / CORS configuration
CORS_ORIGINS: list[str] = [
    origin.strip()
    for origin in os.getenv("NEPOLINK_CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]

# NepoRank edge strength hyperparameters (PLAN.md Section 3.1)
RECENCY_HALF_LIFE_DAYS: float = 90.0
RECENCY_SATURATION_ALPHA: float = 0.35

SENTIMENT_SLOPE: float = 0.45
SENTIMENT_MIN: float = 0.55
SENTIMENT_MAX: float = 1.35

FORMALITY_DECAY_BETA: float = 1.2
FORMALITY_MIN: float = 0.30
FORMALITY_MAX: float = 1.00

RECIPROCITY_SMOOTHING: float = 0.5
RECIPROCITY_BASELINE_FLOOR: float = 0.35
RECIPROCITY_MIN: float = 0.25
RECIPROCITY_MAX: float = 1.15

BASELINE_SHRINKAGE_M: int = 2

AGE_BASE: float = 0.35
AGE_GROWTH_SPAN: float = 0.65
AGE_PEAK_DAYS: float = 730.0

ROT_GRACE_DAYS: float = 30.0
ROT_ALERT_SILENT_DAYS: float = 90.0
ROT_RATE_NORMAL: float = 0.0045
ROT_RATE_BLOOD_FAMILY: float = 0.0
ROT_RATE_IN_LAW: float = 0.00225

# Wright's kinship coefficients: fam_factor = 1 + coefficient (PLAN.md Section 3.1)
WRIGHT_KINSHIP_COEFFICIENTS: dict[str, float] = {
    "parent_child": 0.50,
    "sibling": 0.50,
    "grandparent_grandchild": 0.25,
    "aunt_uncle": 0.25,
    "niece_nephew": 0.25,
    "first_cousin": 0.125,
    "first_cousin_once_removed": 0.0625,
    "in_law": 0.00,
}

# PageRank & Path to Power hyperparameters (PLAN.md Section 3.1)
PAGERANK_DAMPING: float = 0.85
PAGERANK_TOL: float = 1e-7
PAGERANK_MAX_ITER: int = 200
PATH_EPSILON: float = 1e-4

# Job NepoScore (nepo_fit) hyperparameters (PLAN.md Section 3.2)
JOB_GAMMA_UP: float = 0.85
JOB_PEER_RELEVANCE: float = 0.80
JOB_GAMMA_DOWN: float = 0.45

JOB_LATERAL_SAME_TEAM: float = 1.00
JOB_LATERAL_SAME_DEPT: float = 0.85
JOB_LATERAL_DIFF_DEPT: float = 0.60

JOB_ORG_EDGE_WEIGHT: float = 1.0
JOB_SPONSOR_LAMBDA: float = 0.35
JOB_SPONSOR_MIN_STRENGTH: float = 0.25

# Honeypot Division / True Elo hyperparameters (PLAN.md Section 3.3)
ELO_INITIAL_RATING: float = 1500.0
ELO_SCALE: float = 400.0
ELO_K_BASE: float = 16.0
ELO_K_RANGE: float = 48.0
ELO_BURN_K_MULTIPLIER: float = 1.75

ELO_STAKES_WEIGHT_SENIORITY: float = 0.45
ELO_STAKES_WEIGHT_CENTRALITY: float = 0.35
ELO_STAKES_WEIGHT_LEAK: float = 0.20

HONEYPOT_FAIRNESS_SCALE: float = 350.0
INDUSTRY_SIM_EXACT: float = 1.0
INDUSTRY_SIM_ADJACENT: float = 0.65
INDUSTRY_SIM_MISMATCH: float = 0.0
HISTORICAL_MATCH_COUNT: int = 300
