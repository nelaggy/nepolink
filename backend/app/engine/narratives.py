"""Score-free qualitative narration for jobs, rot nudges, and social edges."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from app.models.domain import Company, FamilyStatus, FamilySubtype, Job, SocialEdge, User

if TYPE_CHECKING:
    from app.engine.neporank import EdgeWeightBreakdown


_FAMILY_PHRASES: dict[FamilySubtype, str] = {
    FamilySubtype.PARENT_CHILD: "parent",
    FamilySubtype.SIBLING: "sibling",
    FamilySubtype.GRANDPARENT_GRANDCHILD: "grandparent",
    FamilySubtype.AUNT_UNCLE: "uncle or aunt",
    FamilySubtype.NIECE_NEPHEW: "niece or nephew",
    FamilySubtype.FIRST_COUSIN: "cousin",
    FamilySubtype.FIRST_COUSIN_ONCE_REMOVED: "cousin",
    FamilySubtype.IN_LAW: "in-law",
}


def _family_callout(edge: SocialEdge) -> str:
    """Return a clean human-readable family role phrase without raw numbers."""
    raw_label = edge.relationship_label.strip().lower()
    if raw_label in {"uncle", "aunt", "cousin", "first cousin", "sibling", "parent", "brother-in-law", "sister-in-law"}:
        return raw_label
    if edge.family_subtype is not None:
        return _FAMILY_PHRASES.get(edge.family_subtype, "family member")
    return "family member"


def narrate_rot_nudge(target_user: User, last_contact: datetime) -> str:
    """Generate a score-free, digit-free qualitative prompt for a fading tie."""
    parts = target_user.name.strip().split()
    first_name = parts[0] if parts else target_user.id
    month_name = last_contact.strftime("%B")
    return f"You haven't spoken to {first_name} since {month_name}."


def narrate_edge_relationship(
    edge: SocialEdge,
    breakdown: EdgeWeightBreakdown | None = None,
    thread_analysis_label: str | None = None,
) -> str:
    """Return a score-free qualitative relationship label for public UI cards."""
    if edge.family_status == FamilyStatus.UNVERIFIED:
        if edge.relationship_label.strip():
            return edge.relationship_label.strip()
        subtype_name = _FAMILY_PHRASES.get(edge.family_subtype, "relative") if edge.family_subtype else "relative"
        return f"alleged {subtype_name}, unverified"

    if edge.family_status == FamilyStatus.REJECTED:
        return "unconfirmed family claim"

    if edge.family_status == FamilyStatus.VERIFIED and edge.family_subtype is not None:
        if edge.family_subtype == FamilySubtype.IN_LAW:
            return "former in-law" if edge.is_divorced else "in-law"
        if edge.family_subtype in {FamilySubtype.PARENT_CHILD, FamilySubtype.SIBLING}:
            return "close family"
        return edge.relationship_label.strip() or _FAMILY_PHRASES.get(edge.family_subtype, "family")

    base_label = (
        thread_analysis_label.strip()
        if thread_analysis_label and thread_analysis_label.strip()
        else edge.relationship_label.strip() or "connection"
    )
    if breakdown is not None and breakdown.is_rotting:
        if "fading" not in base_label.lower():
            return f"{base_label}, fading"
    return base_label


def narrate_job_fit(
    company: Company | None,
    job: Job,
    connections: list[tuple[User, SocialEdge]],
    anchor_user: User | None,
    anchor_edge: SocialEdge | None,
    sponsors: list[tuple[User, SocialEdge]],
) -> str:
    """Emit punchy, strictly score-free job card copy based on insider connections."""
    company_name = company.name if company is not None else "this company"

    if not connections or anchor_user is None or anchor_edge is None:
        return "No one here knows you. Good luck with the portal."

    conn_count = len(connections)
    count_prefix = (
        f"1 connection at {company_name}."
        if conn_count == 1
        else f"{conn_count} connections at {company_name}."
    )

    is_hm = anchor_user.id == job.hiring_manager_id
    is_verified_family = (
        anchor_edge.family_status == FamilyStatus.VERIFIED
        and anchor_edge.family_subtype is not None
        and not anchor_edge.is_divorced
    )

    if is_verified_family and is_hm:
        fam_role = _family_callout(anchor_edge)
        anchor_sentence = f"Your {fam_role} is the hiring manager. Don't bother updating your resume."
    elif is_hm:
        anchor_sentence = f"{anchor_user.name} is the hiring manager and already in your corner."
    elif is_verified_family:
        fam_role = _family_callout(anchor_edge)
        anchor_sentence = f"Your {fam_role} ({anchor_user.title}) can push your name straight to the top."
    else:
        role_hint = anchor_user.title if anchor_user.title else "An insider"
        anchor_sentence = f"{role_hint} {anchor_user.name} owes you a favor."

    sponsor_sentence = ""
    if sponsors:
        family_sponsor = next(
            (
                (u, e)
                for u, e in sponsors
                if e.family_status == FamilyStatus.VERIFIED
                and e.family_subtype is not None
                and not e.is_divorced
            ),
            None,
        )
        if family_sponsor is not None:
            sp_user, sp_edge = family_sponsor
            fam_role = _family_callout(sp_edge)
            dept = sp_user.department or company_name
            sponsor_sentence = f" Your {fam_role} in {dept} vouches for you."
        elif len(sponsors) == 1:
            sp_user = sponsors[0][0]
            dept = sp_user.department or company_name
            sponsor_sentence = f" {sp_user.name} in {dept} also vouches for you."
        else:
            sponsor_sentence = f" Plus {len(sponsors)} more insiders ready to vouch for you."

    return f"{count_prefix} {anchor_sentence}{sponsor_sentence}".strip()
