"""Pydantic v2 API DTOs with strict separation between public score-free and inspector payloads."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.engine.gemini_analyzer import ThreadAnalysis
from app.engine.neporank import EdgeWeightBreakdown
from app.models.honeypot import ApproachProspect, MatchEvent, MatchOutcome


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------


class AccountPublic(BaseModel):
    """Score-free demo persona summary."""

    id: str
    name: str
    role: str
    title: str
    company_id: str | None = None
    company: str | None = None
    is_operative: bool
    certified_nepo: bool


class AccountInspector(AccountPublic):
    """Inspector-mode persona summary exposing NepoScore and emergent Elo."""

    nepo_score: float
    elo: float | None = None


class AccountsPublicResponse(BaseModel):
    """Public /api/accounts payload."""

    accounts: list[AccountPublic]


class AccountsInspectorResponse(BaseModel):
    """Inspector /api/accounts payload."""

    accounts: list[AccountInspector]


# ---------------------------------------------------------------------------
# Feed & Relationship Rot Nudges
# ---------------------------------------------------------------------------


class RotNudgePublic(BaseModel):
    """Score-free qualitative prompt for a fading relationship."""

    edge_id: str
    user_id: str
    name: str
    title: str
    company: str | None = None
    prompt: str


class FeedPostPublic(BaseModel):
    """Score-free feed post ranked by hidden relationship strength."""

    id: str
    author_id: str
    author_name: str
    author_title: str
    author_company: str | None = None
    author_certified_nepo: bool
    content: str
    timestamp: datetime
    relationship_tag: str


class FeedPostInspector(FeedPostPublic):
    """Inspector-mode feed post exposing exact edge strength and 6-factor breakdown."""

    rank_position: int
    edge_strength: float
    weight_breakdown: EdgeWeightBreakdown | None = None


class FeedPublicResponse(BaseModel):
    """Public /api/feed payload."""

    user_id: str
    posts: list[FeedPostPublic]
    rot_nudges: list[RotNudgePublic]


class FeedInspectorResponse(BaseModel):
    """Inspector /api/feed payload."""

    user_id: str
    posts: list[FeedPostInspector]
    rot_nudges: list[RotNudgePublic]


class CreateFeedPostRequest(BaseModel):
    """Request body for publishing a new social feed post."""

    author_id: str
    content: str


# ---------------------------------------------------------------------------
# Jobs (nepo_fit)
# ---------------------------------------------------------------------------


class JobPublic(BaseModel):
    """Score-free job card ranked purely by nepotism (no skills, no numbers)."""

    id: str
    title: str
    company_id: str
    company_name: str
    department: str
    team: str
    level: int
    hiring_manager_id: str
    hiring_manager_name: str
    description: str
    narration: str


class JobConnectionRef(BaseModel):
    """Inspector-only reference to an insider anchor or sponsor on a job card."""

    id: str
    name: str
    title: str
    edge_strength: float
    within_company_influence: float


class JobInspector(JobPublic):
    """Inspector-mode job card exposing nepo_fit terms, anchor, sponsors, and org distance."""

    nepo_fit: float
    anchor_term: float
    sponsor_term: float
    anchor_user: JobConnectionRef | None = None
    sponsors: list[JobConnectionRef] = Field(default_factory=list)
    org_distance: int | None = None


class JobsPublicResponse(BaseModel):
    """Public /api/jobs payload."""

    user_id: str
    jobs: list[JobPublic]


class JobsInspectorResponse(BaseModel):
    """Inspector /api/jobs payload."""

    user_id: str
    jobs: list[JobInspector]


# ---------------------------------------------------------------------------
# Profiles & Family Confirmation
# ---------------------------------------------------------------------------


class ProfileConnectionPublic(BaseModel):
    """Score-free connection card on a user profile."""

    edge_id: str
    user_id: str
    name: str
    title: str
    company_name: str | None = None
    relationship_label: str
    family_status: str
    family_subtype: str | None = None
    certified_nepo: bool
    is_rotting: bool


class ProfileConnectionInspector(ProfileConnectionPublic):
    """Inspector-mode connection card exposing edge strength and Wright fam_factor."""

    edge_strength: float
    fam_factor: float
    weight_breakdown: EdgeWeightBreakdown


class PendingFamilyClaimPublic(BaseModel):
    """Pending one-sided family claim awaiting confirmation or rejection."""

    edge_id: str
    claimant_id: str
    claimant_name: str
    claimant_title: str
    family_subtype: str | None = None
    relationship_label: str


class ProfilePublicResponse(BaseModel):
    """Public score-free profile (no skills, endorsements, scores, or espionage hints)."""

    id: str
    name: str
    title: str
    company_id: str | None = None
    company_name: str | None = None
    certified_nepo: bool
    connections: list[ProfileConnectionPublic]
    pending_family_claims: list[PendingFamilyClaimPublic]


class ProfileInspectorResponse(BaseModel):
    """Inspector-mode profile exposing NepoScore, global rank, and company influence."""

    id: str
    name: str
    title: str
    company_id: str | None = None
    company_name: str | None = None
    certified_nepo: bool
    connections: list[ProfileConnectionInspector]
    pending_family_claims: list[PendingFamilyClaimPublic]
    nepo_score: float
    global_rank: int
    within_company_influence: float | None = None


class FamilyConfirmRequest(BaseModel):
    """Request body for confirming or rejecting a pending family claim."""

    user_id: str
    edge_id: str
    confirm: bool


class FamilyConfirmPublicResponse(BaseModel):
    """Public score-free response after confirming or rejecting a family claim."""

    edge_id: str
    user_id: str
    family_status: str
    certified_nepo: bool
    relationship_label: str


class FamilyConfirmInspectorResponse(FamilyConfirmPublicResponse):
    """Inspector-mode family confirm response with before/after fam_factor & NepoScore."""

    fam_factor_before: float
    fam_factor_after: float
    nepo_score_before: float
    nepo_score_after: float
    nepo_score_delta: float


# ---------------------------------------------------------------------------
# Honeypot Division (Operatives Only)
# ---------------------------------------------------------------------------


class HoneypotTargetPublic(BaseModel):
    """Score-free dating-app-style executive target card for operatives."""

    executive_id: str
    name: str
    title: str
    company_id: str
    company_name: str
    industry: str
    prospect: ApproachProspect
    dossier_summary: str
    dossier_bullets: list[str] = Field(default_factory=list)


class HoneypotTargetInspector(HoneypotTargetPublic):
    """Inspector-mode honeypot target card exposing Elo ratings, K-stakes, and probabilities."""

    operative_elo: float
    target_elo: float
    expected_win_prob: float
    k_stakes: float
    pairing_prob: float
    approach_difficulty_score: float
    industry_sim: float


class HoneypotTargetsPublicResponse(BaseModel):
    """Public /api/honeypot/targets payload."""

    operative_id: str
    targets: list[HoneypotTargetPublic]


class HoneypotTargetsInspectorResponse(BaseModel):
    """Inspector /api/honeypot/targets payload."""

    operative_id: str
    targets: list[HoneypotTargetInspector]


class HoneypotApproachRequest(BaseModel):
    """Request body for executing a live honeypot approach."""

    operative_id: str
    executive_id: str
    message: str | None = None


class HoneypotApproachPublicResponse(BaseModel):
    """Public score-free approach outcome."""

    operative_id: str
    executive_id: str
    outcome: MatchOutcome
    outcome_text: str
    edge_id: str | None = None


class HoneypotApproachInspectorResponse(HoneypotApproachPublicResponse):
    """Inspector-mode approach outcome exposing zero-sum Elo deltas and ledger entry."""

    elo_delta_op: float
    elo_delta_exec: float
    k_used: float
    operative_elo_after: float
    executive_elo_after: float
    ledger_entry: MatchEvent


# ---------------------------------------------------------------------------
# Inspector-Only Endpoints (/api/inspector/*)
# ---------------------------------------------------------------------------


class InspectorGraphNode(BaseModel):
    """Node payload for d3-force network visualization."""

    id: str
    name: str
    title: str
    company_id: str | None = None
    company_name: str | None = None
    level: int | None = None
    certified_nepo: bool
    nepo_score: float
    global_rank: int
    is_operative: bool
    within_company_influence: float | None = None
    elo: float | None = None


class InspectorGraphEdge(BaseModel):
    """Edge payload for d3-force network visualization."""

    id: str
    source: str
    target: str
    relationship_label: str
    family_status: str
    family_subtype: str | None = None
    is_verified_family: bool
    is_unverified_family: bool
    is_divorced: bool
    is_rotting: bool
    silent_days: float
    fam_factor: float
    edge_strength: float
    weight_breakdown: EdgeWeightBreakdown


class InspectorGraphResponse(BaseModel):
    """Full network payload for /api/inspector/graph."""

    focus_user_id: str | None = None
    nodes: list[InspectorGraphNode]
    edges: list[InspectorGraphEdge]


class InspectorPathHop(BaseModel):
    """Single hop along the shortest weighted Path to Power."""

    from_user_id: str
    to_user_id: str
    from_name: str
    to_name: str
    edge_id: str
    relationship_label: str
    weight: float
    fam_factor: float
    cost: float


class InspectorPathResponse(BaseModel):
    """Full Path to Power payload for /api/inspector/path."""

    from_id: str
    to_id: str
    hops: list[InspectorPathHop]
    total_cost: float
    total_strength: float


class InspectorLedgerResponse(BaseModel):
    """Canonical Elo match ledger and current ratings."""

    entries: list[MatchEvent]
    ratings: dict[str, float]


class InspectorResetResponse(BaseModel):
    """Confirmation payload after resetting world state."""

    status: str
    seed: int
    ledger_count: int


class AnalyzeThreadRequest(BaseModel):
    """Request body for live Gemini/fallback thread re-analysis."""

    edge_id: str


class AnalyzeThreadResponse(BaseModel):
    """Response payload for live thread re-analysis."""

    analysis: ThreadAnalysis
    edge_strength: float


# ---------------------------------------------------------------------------
# Direct Messaging & Conversation Threads
# ---------------------------------------------------------------------------


class MessageItem(BaseModel):
    """Single direct message inside a conversation thread."""

    id: str
    sender_id: str
    sender_name: str
    recipient_id: str
    content: str
    timestamp: datetime


class MessageThreadSummaryPublic(BaseModel):
    """Score-free conversation thread summary for the inbox list."""

    edge_id: str
    partner_id: str
    partner_name: str
    partner_title: str
    partner_company: str | None = None
    relationship_label: str
    last_message_preview: str
    last_message_at: datetime | None = None
    message_count: int
    is_rotting: bool
    is_verified_family: bool


class MessageThreadSummaryInspector(MessageThreadSummaryPublic):
    """Inspector-mode thread summary exposing edge strength and thread telemetry."""

    edge_strength: float
    fam_factor: float
    sentiment_polarity: float
    formality_a_to_b: float
    formality_b_to_a: float
    reciprocity_ratio: float


class MessageThreadsPublicResponse(BaseModel):
    """Public GET /api/messages/threads payload."""

    user_id: str
    threads: list[MessageThreadSummaryPublic]


class MessageThreadsInspectorResponse(BaseModel):
    """Inspector GET /api/messages/threads payload."""

    user_id: str
    threads: list[MessageThreadSummaryInspector]


class MessageThreadDetailPublicResponse(BaseModel):
    """Public GET /api/messages/threads/{edge_id} payload."""

    edge_id: str
    user_id: str
    partner_id: str
    partner_name: str
    partner_title: str
    partner_company: str | None = None
    relationship_label: str
    is_rotting: bool
    is_verified_family: bool
    messages: list[MessageItem]


class MessageThreadDetailInspectorResponse(MessageThreadDetailPublicResponse):
    """Inspector GET /api/messages/threads/{edge_id} payload with full 6-factor breakdown."""

    edge_strength: float
    weight_breakdown: EdgeWeightBreakdown


class SendMessageRequest(BaseModel):
    """Request body for sending a live direct message."""

    sender_id: str
    recipient_id: str
    content: str


class SendMessagePublicResponse(BaseModel):
    """Public score-free response after sending a direct message."""

    edge_id: str
    message: MessageItem
    is_rotting: bool


class SendMessageInspectorResponse(SendMessagePublicResponse):
    """Inspector-mode response after sending a direct message with before/after edge strength."""

    edge_strength_before: float
    edge_strength_after: float
