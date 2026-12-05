"""Pydantic v2 models for the NepoLink Honeypot Division."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class MatchOutcome(str, Enum):
    """Possible outcomes of an operative's approach toward an executive."""

    ATTENTION_WON = "attention_won"
    REBUFFED = "rebuffed"
    BURNED = "burned"


class ApproachProspect(str, Enum):
    """Score-free qualitative prospect label shown to operatives."""

    PROMISING = "promising"
    DELICATE = "delicate"
    DIFFICULT = "difficult"
    BURNED = "burned"


class OperativeProfile(BaseModel):
    """Cover identity and matchmaking attributes for a honeypot operative."""

    cover_title: str
    cover_industry: str
    attractiveness: float = Field(ge=0.0, le=1.0)
    cover_sophistication: float = Field(ge=0.0, le=1.0)


class ExecutiveSignals(BaseModel):
    """Observable access and leak-plausibility signals for target executives."""

    conferences_per_year: int = Field(ge=0)
    nda_complaints: int = Field(ge=0)
    insecure_messaging: bool = False


class MatchEvent(BaseModel):
    """Single canonical zero-sum Elo match ledger entry."""

    match_id: str
    timestamp: datetime
    operative_id: str
    executive_id: str
    outcome: MatchOutcome
    k_used: float
    r_op_before: float
    r_op_after: float
    r_exec_before: float
    r_exec_after: float
    note: str = ""
