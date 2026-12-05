"""Gemini sentiment and directional formality analyzer with deterministic fallback."""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    SEED,
    THREAD_ANALYSIS_CACHE_PATH,
)
from app.models.domain import FamilyStatus, FamilySubtype, Message, SocialEdge, WorldData

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_CONTRACTION_RE = re.compile(r"\b[a-z]+'(?:s|t|m|re|ve|ll|d)\b")

_CASUAL_WORDS: frozenset[str] = frozenset(
    {
        "hey",
        "hi",
        "haha",
        "hahaha",
        "lol",
        "lmao",
        "omg",
        "btw",
        "tbh",
        "idk",
        "gonna",
        "wanna",
        "gotta",
        "kinda",
        "sorta",
        "yeah",
        "yep",
        "yup",
        "nope",
        "nah",
        "cool",
        "awesome",
        "stoked",
        "super",
        "tacos",
        "brunch",
        "drinks",
        "coffee",
        "matcha",
        "ramen",
        "unhinged",
        "u",
        "ur",
        "thx",
        "ping",
        "hang",
        "chill",
        "bro",
        "dude",
        "folks",
        "yay",
        "woohoo",
    }
)

_FORMAL_WORDS: frozenset[str] = frozenset(
    {
        "dear",
        "madam",
        "sir",
        "correspondence",
        "kindly",
        "respectfully",
        "acknowledged",
        "understood",
        "noted",
        "received",
        "confirmed",
        "reviewed",
        "memorandum",
        "memo",
        "formal",
        "official",
        "portal",
        "application",
        "reconvene",
        "synergies",
        "trajectory",
        "regarding",
        "unable",
        "refrain",
        "informal",
        "sincerely",
        "regards",
        "attached",
        "receipt",
        "prior",
        "submit",
        "submitted",
        "proceed",
        "discussed",
        "request",
        "interview",
        "scheduling",
    }
)

_FORMAL_PHRASES: tuple[str, ...] = (
    "dear sir",
    "sir/madam",
    "finds you well",
    "please find",
    "prior to",
    "at this time",
    "confirm receipt",
    "submit your application",
    "careers portal",
    "informational interview",
    "informational calls",
    "proceed as discussed",
    "let us",
    "refrain from",
    "for your review",
    "unable to",
)

_POSITIVE_WORDS: frozenset[str] = frozenset(
    {
        "hey",
        "haha",
        "lol",
        "omg",
        "proud",
        "love",
        "thanks",
        "thank",
        "appreciate",
        "grateful",
        "glad",
        "happy",
        "excited",
        "stoked",
        "amazing",
        "awesome",
        "great",
        "good",
        "best",
        "congrats",
        "celebrate",
        "saved",
        "helpful",
        "trusted",
        "support",
        "miss",
        "brunch",
        "coffee",
        "tacos",
        "drinks",
        "ramen",
        "matcha",
        "fun",
        "classic",
        "laughing",
        "nail",
        "crushed",
        "solid",
        "smoothly",
        "yes",
        "definitely",
        "anytime",
        "sweet",
        "wonderful",
        "yay",
    }
)

_POSITIVE_PHRASES: tuple[str, ...] = (
    "got your back",
    "love that",
    "count me in",
    "catch up",
    "looking forward",
    "happy to",
    "proud of you",
    "thank you",
    "sounds good",
    "count on my support",
    "saved me",
)

_COLD_NEGATIVE_WORDS: frozenset[str] = frozenset(
    {
        "unable",
        "decline",
        "declined",
        "unfortunately",
        "sorry",
        "cannot",
        "can't",
        "won't",
        "reject",
        "rejected",
        "refrain",
        "never",
        "bad",
        "issue",
        "problem",
        "stressed",
        "unhappy",
        "cold",
        "awkward",
        "missed",
        "failed",
        "impossible",
    }
)

_COLD_NEGATIVE_PHRASES: tuple[str, ...] = (
    "unable to",
    "at this time",
    "submit your application",
    "careers portal",
    "dear sir",
    "sir/madam",
    "finds you well",
    "refrain from",
    "informational interview",
    "informational calls",
    "not interested",
    "no thanks",
)


class ThreadAnalysis(BaseModel):
    """Structured sentiment, directional formality, and qualitative clue for an edge thread."""

    edge_id: str
    sentiment_polarity: float = Field(ge=-1.0, le=1.0)
    formality_a_to_b: float = Field(ge=0.0, le=1.0)
    formality_b_to_a: float = Field(ge=0.0, le=1.0)
    relationship_label: str = Field(min_length=1)
    summary_clue: str = Field(min_length=1)
    source: Literal["gemini", "fallback"]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _edge_priors(edge: SocialEdge) -> tuple[float, float]:
    """Return baseline (sentiment, formality) prior from edge metadata."""
    if edge.family_status == FamilyStatus.VERIFIED:
        return (0.35, 0.25)
    if edge.family_status == FamilyStatus.UNVERIFIED:
        return (0.10, 0.45)

    label = edge.relationship_label.lower()
    if "friend" in label or "college" in label:
        return (0.25, 0.30)
    if "cold" in label or "outreach" in label:
        return (-0.10, 0.75)
    return (0.05, 0.50)


def _score_message_formality(text: str) -> float:
    """Compute a [0.0, 1.0] register formality score for a single message."""
    lower = text.lower()
    tokens = _TOKEN_RE.findall(lower)

    casual_hits = sum(1 for tok in tokens if tok in _CASUAL_WORDS)
    contraction_hits = len(_CONTRACTION_RE.findall(lower))
    exclamations = min(text.count("!"), 4)

    formal_word_hits = sum(1 for tok in tokens if tok in _FORMAL_WORDS)
    formal_phrase_hits = sum(1 for phrase in _FORMAL_PHRASES if phrase in lower)

    casual_signal = 0.14 * casual_hits + 0.12 * contraction_hits + 0.08 * exclamations
    formal_signal = 0.15 * formal_word_hits + 0.18 * formal_phrase_hits
    if exclamations == 0 and contraction_hits == 0 and casual_hits == 0 and len(tokens) >= 6:
        formal_signal += 0.08

    raw = 0.50 + 0.48 * math.tanh(0.70 * (formal_signal - casual_signal))
    return round(_clamp(raw, 0.0, 1.0), 4)


def _score_directional_formality(
    messages: list[Message],
    default_formality: float,
) -> float:
    """Average formality score across one participant's outgoing messages."""
    if not messages:
        return round(_clamp(default_formality, 0.0, 1.0), 4)
    scores = [_score_message_formality(msg.content) for msg in messages]
    return round(_clamp(sum(scores) / len(scores), 0.0, 1.0), 4)


def _score_thread_sentiment(edge: SocialEdge, messages: list[Message]) -> float:
    """Compute [-1.0, 1.0] sentiment polarity across a thread's messages."""
    prior_sentiment, _ = _edge_priors(edge)
    if not messages:
        return round(_clamp(prior_sentiment, -1.0, 1.0), 4)

    msg_scores: list[float] = []
    for msg in messages:
        lower = msg.content.lower()
        tokens = _TOKEN_RE.findall(lower)

        pos_hits = sum(1 for tok in tokens if tok in _POSITIVE_WORDS) + 1.5 * sum(
            1 for phrase in _POSITIVE_PHRASES if phrase in lower
        )
        neg_hits = sum(1 for tok in tokens if tok in _COLD_NEGATIVE_WORDS) + 1.5 * sum(
            1 for phrase in _COLD_NEGATIVE_PHRASES if phrase in lower
        )
        exclam_boost = 0.25 * min(msg.content.count("!"), 3) if neg_hits == 0 else 0.0

        msg_scores.append(0.22 * pos_hits + 0.12 * exclam_boost - 0.28 * neg_hits)

    mean_score = sum(msg_scores) / len(msg_scores) + 0.15 * prior_sentiment
    return round(_clamp(math.tanh(0.85 * mean_score), -1.0, 1.0), 4)


def _derive_relationship_label(
    edge: SocialEdge,
    sentiment: float,
    formality_a_to_b: float,
    formality_b_to_a: float,
) -> str:
    """Derive a concise qualitative relationship label for the thread."""
    if edge.family_status == FamilyStatus.VERIFIED and edge.family_subtype is not None:
        if edge.family_subtype == FamilySubtype.IN_LAW:
            return "former in-law" if edge.is_divorced else "in-law"
        if edge.family_subtype in {FamilySubtype.PARENT_CHILD, FamilySubtype.SIBLING}:
            return "close family"
        if edge.family_subtype in {
            FamilySubtype.FIRST_COUSIN,
            FamilySubtype.FIRST_COUSIN_ONCE_REMOVED,
        }:
            return "cousin"
        return "extended family"

    if edge.family_status == FamilyStatus.UNVERIFIED:
        return "alleged family"

    avg_formality = 0.5 * (formality_a_to_b + formality_b_to_a)
    if sentiment >= 0.45 and avg_formality <= 0.45:
        return "close confidant"
    if sentiment >= 0.20:
        return "warm colleague" if "colleague" in edge.relationship_label.lower() else "trusted friend"
    if sentiment <= -0.20 or "cold" in edge.relationship_label.lower():
        return "cold contact"
    if avg_formality >= 0.65:
        return "formal colleague"

    cleaned = edge.relationship_label.replace("_", " ").strip()
    return cleaned if cleaned else "acquaintance"


def _derive_summary_clue(
    edge: SocialEdge,
    messages: list[Message],
    sentiment: float,
    formality_a_to_b: float,
    formality_b_to_a: float,
) -> str:
    """Generate a deterministic short qualitative summary clue for the thread."""
    if not messages:
        label = edge.relationship_label.replace("_", " ").strip() or "connection"
        return f"No direct messages recorded yet ({label})."

    tone = "warm" if sentiment >= 0.25 else ("cool" if sentiment <= -0.15 else "neutral")
    avg_formality = 0.5 * (formality_a_to_b + formality_b_to_a)
    if abs(formality_a_to_b - formality_b_to_a) >= 0.25:
        register = "asymmetric register"
    elif avg_formality <= 0.35:
        register = "casual register"
    elif avg_formality >= 0.65:
        register = "formal register"
    else:
        register = "balanced register"

    latest = sorted(messages, key=lambda m: m.timestamp)[-1].content.strip()
    snippet = latest[:57].rstrip() + "..." if len(latest) > 60 else latest
    return f"{len(messages)} msg(s); {tone}, {register}: {snippet}"


def analyze_thread_fallback(
    edge: SocialEdge,
    messages: list[Message],
) -> ThreadAnalysis:
    """Deterministically estimate thread sentiment and directional formality without an LLM."""
    _, prior_formality = _edge_priors(edge)

    msgs_a_to_b = [
        m for m in messages if m.sender_id == edge.user_a and m.recipient_id == edge.user_b
    ]
    msgs_b_to_a = [
        m for m in messages if m.sender_id == edge.user_b and m.recipient_id == edge.user_a
    ]

    formality_a_to_b = _score_directional_formality(msgs_a_to_b, prior_formality)
    formality_b_to_a = _score_directional_formality(msgs_b_to_a, prior_formality)
    sentiment = _score_thread_sentiment(edge, messages)

    relationship_label = _derive_relationship_label(
        edge, sentiment, formality_a_to_b, formality_b_to_a
    )
    summary_clue = _derive_summary_clue(
        edge, messages, sentiment, formality_a_to_b, formality_b_to_a
    )

    return ThreadAnalysis(
        edge_id=edge.id,
        sentiment_polarity=sentiment,
        formality_a_to_b=formality_a_to_b,
        formality_b_to_a=formality_b_to_a,
        relationship_label=relationship_label,
        summary_clue=summary_clue,
        source="fallback",
    )


def _build_gemini_prompt(edge: SocialEdge, messages: list[Message]) -> str:
    """Build the structured JSON extraction prompt for a social edge thread."""
    ordered = sorted(messages, key=lambda m: m.timestamp)
    transcript_lines: list[str] = []
    for msg in ordered:
        speaker = "user_a" if msg.sender_id == edge.user_a else "user_b"
        transcript_lines.append(f"- {speaker} ({msg.timestamp.date().isoformat()}): {msg.content}")
    transcript = "\n".join(transcript_lines) if transcript_lines else "(no messages)"

    return (
        "Analyze the relationship dynamics in this message thread between user_a and user_b.\n"
        f"Declared relationship metadata: {edge.relationship_label} "
        f"(family_status={edge.family_status.value}).\n\n"
        "Thread:\n"
        f"{transcript}\n\n"
        "Return a single JSON object with these exact keys:\n"
        '- "sentiment_polarity": float in [-1.0, 1.0] (warmth/affection vs coldness/hostility)\n'
        '- "formality_a_to_b": float in [0.0, 1.0] (0=very casual, 1=stiff/formal)\n'
        '- "formality_b_to_a": float in [0.0, 1.0] (0=very casual, 1=stiff/formal)\n'
        '- "relationship_label": short qualitative phrase (e.g. "owes you a favor", "close family")\n'
        '- "summary_clue": concise 1-sentence clue summarizing the interpersonal dynamic\n'
    )


def _strip_json_fences(raw_text: str) -> str:
    """Remove optional markdown code fences around JSON responses."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def analyze_thread(
    edge: SocialEdge,
    messages: list[Message],
    api_key: str | None = None,
    client: Any = None,
) -> ThreadAnalysis:
    """Analyze a thread using Gemini structured JSON output, falling back deterministically."""
    if not api_key or not api_key.strip():
        return analyze_thread_fallback(edge, messages)

    try:
        from google import genai
        from google.genai import types

        active_client = client if client is not None else genai.Client(api_key=api_key)
        prompt = _build_gemini_prompt(edge, messages)
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1,
        )
        response = active_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=config,
        )

        raw_text = getattr(response, "text", None)
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise ValueError("Empty Gemini response text")

        payload = json.loads(_strip_json_fences(raw_text))
        if not isinstance(payload, dict):
            raise ValueError("Gemini response JSON is not an object")

        relationship_label = str(payload["relationship_label"]).strip()
        summary_clue = str(payload["summary_clue"]).strip()
        if not relationship_label or not summary_clue:
            raise ValueError("Missing non-empty relationship_label or summary_clue")

        return ThreadAnalysis(
            edge_id=edge.id,
            sentiment_polarity=float(payload["sentiment_polarity"]),
            formality_a_to_b=float(payload["formality_a_to_b"]),
            formality_b_to_a=float(payload["formality_b_to_a"]),
            relationship_label=relationship_label,
            summary_clue=summary_clue,
            source="gemini",
        )
    except Exception:
        return analyze_thread_fallback(edge, messages)


def _load_cached_analyses(cache_path: Path) -> dict[str, ThreadAnalysis] | None:
    """Load and validate cached ThreadAnalysis entries from disk, or return None on failure."""
    if not cache_path.exists():
        return None
    try:
        raw_data = json.loads(cache_path.read_text(encoding="utf-8"))
        if not isinstance(raw_data, dict):
            return None
        return {
            str(edge_id): ThreadAnalysis.model_validate(entry)
            for edge_id, entry in raw_data.items()
        }
    except Exception:
        return None


def _group_messages_by_pair(
    messages: list[Message],
) -> dict[tuple[str, str], list[Message]]:
    """Index messages by sorted (user_1, user_2) pair in O(|messages|) time."""
    grouped: dict[tuple[str, str], list[Message]] = {}
    for msg in messages:
        pair = (
            (msg.sender_id, msg.recipient_id)
            if msg.sender_id <= msg.recipient_id
            else (msg.recipient_id, msg.sender_id)
        )
        grouped.setdefault(pair, []).append(msg)
    for pair_msgs in grouped.values():
        pair_msgs.sort(key=lambda m: m.timestamp)
    return grouped


def load_or_compute_thread_analyses(
    world: WorldData,
    cache_path: Path | str | None = None,
    api_key: str | None = None,
    force_refresh: bool = False,
) -> dict[str, ThreadAnalysis]:
    """Load thread analyses from disk cache or compute and persist them for every world edge."""
    resolved_path = Path(cache_path) if cache_path is not None else THREAD_ANALYSIS_CACHE_PATH
    expected_ids = {edge.id for edge in world.edges}

    if not force_refresh:
        cached = _load_cached_analyses(resolved_path)
        if cached is not None and expected_ids.issubset(cached.keys()):
            return {edge.id: cached[edge.id] for edge in world.edges}

    grouped_messages = _group_messages_by_pair(world.messages)
    analyses: dict[str, ThreadAnalysis] = {}

    for edge in world.edges:
        pair = (edge.user_a, edge.user_b) if edge.user_a <= edge.user_b else (edge.user_b, edge.user_a)
        thread_msgs = grouped_messages.get(pair, [])
        analyses[edge.id] = analyze_thread(edge, thread_msgs, api_key=api_key)

    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = {edge_id: analysis.model_dump() for edge_id, analysis in analyses.items()}
    resolved_path.write_text(json.dumps(serialized, indent=2), encoding="utf-8")

    return analyses


def main(argv: list[str] | None = None) -> int:
    """CLI entry point to pre-populate the thread analysis cache."""
    from app.data.generator import generate_world

    parser = argparse.ArgumentParser(
        description="Compute and cache Gemini/fallback thread sentiment & formality analyses."
    )
    parser.add_argument("--seed", type=int, default=SEED, help="Synthetic world seed.")
    parser.add_argument(
        "--cache-path",
        type=Path,
        default=THREAD_ANALYSIS_CACHE_PATH,
        help="Output JSON cache path.",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Recompute analyses even if the cache file already exists.",
    )
    args = parser.parse_args(argv)

    world = generate_world(seed=args.seed)
    api_key = GEMINI_API_KEY.strip() or None
    analyses = load_or_compute_thread_analyses(
        world=world,
        cache_path=args.cache_path,
        api_key=api_key,
        force_refresh=args.force_refresh,
    )
    gemini_count = sum(1 for item in analyses.values() if item.source == "gemini")
    fallback_count = len(analyses) - gemini_count
    print(
        f"Cached {len(analyses)} thread analyses "
        f"(gemini={gemini_count}, fallback={fallback_count}) -> {args.cache_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
