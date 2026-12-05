"""Pydantic v2 domain models for NepoLink's synthetic social & org graph."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from app.models.honeypot import ExecutiveSignals, OperativeProfile


class FamilySubtype(str, Enum):
    """Kinship categories mapped to Wright's kinship coefficients."""

    PARENT_CHILD = "parent_child"
    SIBLING = "sibling"
    GRANDPARENT_GRANDCHILD = "grandparent_grandchild"
    AUNT_UNCLE = "aunt_uncle"
    NIECE_NEPHEW = "niece_nephew"
    FIRST_COUSIN = "first_cousin"
    FIRST_COUSIN_ONCE_REMOVED = "first_cousin_once_removed"
    IN_LAW = "in_law"


class FamilyStatus(str, Enum):
    """Verification state of a claimed family relationship."""

    NONE = "none"
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    REJECTED = "rejected"


class Company(BaseModel):
    """Employer entity in the synthetic network."""

    id: str
    name: str
    industry: str


class User(BaseModel):
    """User account (employee, job-seeker, or honeypot operative)."""

    id: str
    name: str
    title: str
    company_id: str | None = None
    level: int | None = Field(default=None, ge=1, le=6)
    department: str | None = None
    team: str | None = None
    manager_id: str | None = None
    is_operative: bool = False
    operative_profile: OperativeProfile | None = None
    executive_signals: ExecutiveSignals | None = None


class SocialEdge(BaseModel):
    """Undirected social or family relationship between two users."""

    id: str
    user_a: str
    user_b: str
    relationship_label: str
    family_subtype: FamilySubtype | None = None
    family_status: FamilyStatus = FamilyStatus.NONE
    claimed_by: str | None = None
    is_divorced: bool = False
    created_at: datetime


class Message(BaseModel):
    """Direct message sent along an existing social edge."""

    id: str
    sender_id: str
    recipient_id: str
    content: str
    timestamp: datetime


class Job(BaseModel):
    """Open role at a company; ranked purely by nepotism (`nepo_fit`)."""

    id: str
    title: str
    company_id: str
    hiring_manager_id: str
    level: int = Field(ge=1, le=6)
    department: str
    team: str
    description: str = ""


class Post(BaseModel):
    """Social feed post authored by a user."""

    id: str
    author_id: str
    content: str
    timestamp: datetime


class WorldData(BaseModel):
    """Complete deterministic snapshot of the NepoLink synthetic world."""

    seed: int
    reference_time: datetime
    companies: list[Company]
    users: list[User]
    edges: list[SocialEdge]
    messages: list[Message]
    jobs: list[Job]
    posts: list[Post]
