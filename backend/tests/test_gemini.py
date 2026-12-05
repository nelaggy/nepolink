"""RED-step contract tests for Phase 4: Gemini Sentiment & Formality Layer."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import BaseModel, ValidationError

import app.engine.gemini_analyzer as gemini_analyzer
from app.config import GEMINI_MODEL, SEED
from app.data.generator import generate_world
from app.engine.gemini_analyzer import (
    ThreadAnalysis,
    analyze_thread,
    analyze_thread_fallback,
    load_or_compute_thread_analyses,
    main as gemini_main,
)
from app.models.domain import (
    Company,
    FamilyStatus,
    Message,
    SocialEdge,
    User,
    WorldData,
)

BASE_TIME = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)


def _make_edge(
    edge_id: str = "edge-1",
    user_a: str = "user-a",
    user_b: str = "user-b",
    relationship_label: str = "colleague",
) -> SocialEdge:
    return SocialEdge(
        id=edge_id,
        user_a=user_a,
        user_b=user_b,
        relationship_label=relationship_label,
        family_subtype=None,
        family_status=FamilyStatus.NONE,
        claimed_by=None,
        is_divorced=False,
        created_at=BASE_TIME - timedelta(days=180),
    )


def _make_message(
    msg_id: str,
    sender_id: str,
    recipient_id: str,
    content: str,
    days_after_base: int = 0,
) -> Message:
    return Message(
        id=msg_id,
        sender_id=sender_id,
        recipient_id=recipient_id,
        content=content,
        timestamp=BASE_TIME + timedelta(days=days_after_base),
    )


class _FakeModels:
    def __init__(self, text: str | None = None, error: Exception | None = None) -> None:
        self._text = text
        self._error = error
        self.calls: list[dict[str, object]] = []

    def generate_content(self, *args: object, **kwargs: object) -> SimpleNamespace:
        self.calls.append({"args": args, "kwargs": kwargs})
        if self._error is not None:
            raise self._error
        return SimpleNamespace(text=self._text, parsed=None)


class _FakeGeminiClient:
    def __init__(self, text: str | None = None, error: Exception | None = None) -> None:
        self.models = _FakeModels(text=text, error=error)


def test_thread_analysis_model_validation_and_bounds() -> None:
    assert issubclass(ThreadAnalysis, BaseModel)

    valid = ThreadAnalysis(
        edge_id="edge-1",
        sentiment_polarity=0.72,
        formality_a_to_b=0.25,
        formality_b_to_a=0.22,
        relationship_label="owes you a favor",
        summary_clue="Helped rescue their Q3 board deck",
        source="gemini",
    )
    assert valid.edge_id == "edge-1"
    assert valid.source == "gemini"

    # Boundary values should succeed
    ThreadAnalysis(
        edge_id="edge-bounds",
        sentiment_polarity=-1.0,
        formality_a_to_b=0.0,
        formality_b_to_a=1.0,
        relationship_label="cold contact",
        summary_clue="Minimal reply",
        source="fallback",
    )

    # Out-of-bounds sentiment_polarity
    with pytest.raises(ValidationError):
        ThreadAnalysis(
            edge_id="edge-bad",
            sentiment_polarity=1.25,
            formality_a_to_b=0.5,
            formality_b_to_a=0.5,
            relationship_label="friend",
            summary_clue="Too positive",
            source="fallback",
        )

    with pytest.raises(ValidationError):
        ThreadAnalysis(
            edge_id="edge-bad",
            sentiment_polarity=-1.1,
            formality_a_to_b=0.5,
            formality_b_to_a=0.5,
            relationship_label="enemy",
            summary_clue="Too negative",
            source="fallback",
        )

    # Out-of-bounds formality
    with pytest.raises(ValidationError):
        ThreadAnalysis(
            edge_id="edge-bad",
            sentiment_polarity=0.0,
            formality_a_to_b=-0.01,
            formality_b_to_a=0.5,
            relationship_label="colleague",
            summary_clue="Negative formality",
            source="fallback",
        )

    with pytest.raises(ValidationError):
        ThreadAnalysis(
            edge_id="edge-bad",
            sentiment_polarity=0.0,
            formality_a_to_b=0.5,
            formality_b_to_a=1.05,
            relationship_label="colleague",
            summary_clue="Formality above 1",
            source="fallback",
        )

    # Invalid source literal
    with pytest.raises(ValidationError):
        ThreadAnalysis(
            edge_id="edge-bad",
            sentiment_polarity=0.0,
            formality_a_to_b=0.5,
            formality_b_to_a=0.5,
            relationship_label="colleague",
            summary_clue="Invalid source",
            source="other",  # type: ignore[arg-type]
        )


def test_analyze_thread_fallback_deterministic_and_bounded() -> None:
    edge = _make_edge()
    messages = [
        _make_message("m1", "user-a", "user-b", "Hey! Let's grab coffee this week.", 1),
        _make_message("m2", "user-b", "user-a", "Sounds good, how about Thursday?", 2),
    ]

    first = analyze_thread_fallback(edge, messages)
    second = analyze_thread_fallback(edge, messages)

    assert first == second
    assert isinstance(first, ThreadAnalysis)
    assert first.edge_id == edge.id
    assert first.source == "fallback"
    assert -1.0 <= first.sentiment_polarity <= 1.0
    assert 0.0 <= first.formality_a_to_b <= 1.0
    assert 0.0 <= first.formality_b_to_a <= 1.0
    assert first.relationship_label.strip() != ""
    assert first.summary_clue.strip() != ""

    empty_result = analyze_thread_fallback(edge, [])
    assert empty_result.edge_id == edge.id
    assert empty_result.source == "fallback"
    assert -1.0 <= empty_result.sentiment_polarity <= 1.0
    assert 0.0 <= empty_result.formality_a_to_b <= 1.0
    assert 0.0 <= empty_result.formality_b_to_a <= 1.0


def test_analyze_thread_fallback_warm_casual_vs_stiff_cold() -> None:
    warm_edge = _make_edge(edge_id="edge-warm", relationship_label="friend")
    warm_messages = [
        _make_message(
            "w1",
            "user-a",
            "user-b",
            "Hey!! Haha so proud of you!! Let's grab coffee and celebrate this weekend lol",
            1,
        ),
        _make_message(
            "w2",
            "user-b",
            "user-a",
            "Omg thank you!! Always got your back — miss hanging out, brunch soon!",
            2,
        ),
        _make_message(
            "w3",
            "user-a",
            "user-b",
            "Count me in! Love that for us haha",
            3,
        ),
    ]

    cold_edge = _make_edge(edge_id="edge-cold", relationship_label="cold_outreach")
    cold_messages = [
        _make_message(
            "c1",
            "user-a",
            "user-b",
            "Dear Sir/Madam, I hope this correspondence finds you well. Kindly review my formal request for an informational interview.",
            1,
        ),
        _make_message(
            "c2",
            "user-b",
            "user-a",
            "Please submit your application through our official careers portal. I am unable to take calls at this time.",
            2,
        ),
    ]

    warm = analyze_thread_fallback(warm_edge, warm_messages)
    cold = analyze_thread_fallback(cold_edge, cold_messages)

    warm_avg_formality = 0.5 * (warm.formality_a_to_b + warm.formality_b_to_a)
    cold_avg_formality = 0.5 * (cold.formality_a_to_b + cold.formality_b_to_a)

    assert warm.sentiment_polarity > cold.sentiment_polarity
    assert warm_avg_formality < cold_avg_formality


def test_analyze_thread_fallback_asymmetric_register() -> None:
    edge = _make_edge(edge_id="edge-asym", user_a="casual-u", user_b="formal-u")
    messages_a_casual_b_formal = [
        _make_message(
            "a1",
            "casual-u",
            "formal-u",
            "hey!! haha thanks so much for the intro, super stoked for friday lol!!",
            1,
        ),
        _make_message(
            "a2",
            "casual-u",
            "formal-u",
            "btw gonna grab tacos after if u wanna join!",
            2,
        ),
        _make_message(
            "b1",
            "formal-u",
            "casual-u",
            "Acknowledged. Please find the formal memorandum attached prior to our 2:00 PM review.",
            3,
        ),
        _make_message(
            "b2",
            "formal-u",
            "casual-u",
            "Understood. Kindly confirm receipt and refrain from informal scheduling at this time.",
            4,
        ),
    ]

    result = analyze_thread_fallback(edge, messages_a_casual_b_formal)
    assert result.formality_b_to_a > result.formality_a_to_b

    # Verify directional reversal swaps the formality comparison cleanly
    reversed_edge = _make_edge(edge_id="edge-asym-rev", user_a="formal-u", user_b="casual-u")
    reversed_result = analyze_thread_fallback(reversed_edge, messages_a_casual_b_formal)
    assert reversed_result.formality_a_to_b > reversed_result.formality_b_to_a


def test_analyze_thread_uses_fallback_when_api_key_empty_or_none() -> None:
    edge = _make_edge()
    messages = [
        _make_message("m1", "user-a", "user-b", "Hey! Grabbing coffee tomorrow?", 1),
        _make_message("m2", "user-b", "user-a", "Yes! See you at 9am!", 2),
    ]
    expected = analyze_thread_fallback(edge, messages)

    res_none = analyze_thread(edge, messages, api_key=None)
    res_empty = analyze_thread(edge, messages, api_key="")

    assert res_none == expected
    assert res_none.source == "fallback"
    assert res_empty == expected
    assert res_empty.source == "fallback"


def test_analyze_thread_parses_valid_gemini_json() -> None:
    edge = _make_edge(edge_id="edge-gemini")
    messages = [
        _make_message("m1", "user-a", "user-b", "Thanks for rescuing the Q3 board deck!", 1),
        _make_message("m2", "user-b", "user-a", "Anytime, happy to help!", 2),
    ]
    payload = json.dumps(
        {
            "sentiment_polarity": 0.72,
            "formality_a_to_b": 0.25,
            "formality_b_to_a": 0.22,
            "relationship_label": "owes you a favor",
            "summary_clue": "Helped rescue their Q3 board deck",
        }
    )
    fake_client = _FakeGeminiClient(text=payload)

    result = analyze_thread(edge, messages, api_key="test-gemini-key", client=fake_client)

    assert len(fake_client.models.calls) == 1
    call_kwargs = fake_client.models.calls[0]["kwargs"]
    assert isinstance(call_kwargs, dict)
    assert call_kwargs["model"] == GEMINI_MODEL
    assert call_kwargs["config"].response_mime_type == "application/json"
    assert result.edge_id == "edge-gemini"
    assert result.source == "gemini"
    assert result.sentiment_polarity == pytest.approx(0.72)
    assert result.formality_a_to_b == pytest.approx(0.25)
    assert result.formality_b_to_a == pytest.approx(0.22)
    assert result.relationship_label == "owes you a favor"
    assert result.summary_clue == "Helped rescue their Q3 board deck"


@pytest.mark.parametrize(
    "client_kwargs",
    [
        {"error": RuntimeError("429 ResourceExhausted")},
        {"text": "{not valid json"},
        {"text": ""},
        {"text": json.dumps({"sentiment_polarity": 0.5})},
    ],
)
def test_analyze_thread_graceful_fallback_on_client_error_or_malformed_json(
    client_kwargs: dict[str, object],
) -> None:
    edge = _make_edge(edge_id="edge-err")
    messages = [
        _make_message("m1", "user-a", "user-b", "Hey! Proud of you, let's catch up soon!", 1),
        _make_message("m2", "user-b", "user-a", "Thanks! Definitely down for coffee!", 2),
    ]
    expected_fallback = analyze_thread_fallback(edge, messages)
    fake_client = _FakeGeminiClient(**client_kwargs)  # type: ignore[arg-type]

    result = analyze_thread(edge, messages, api_key="test-gemini-key", client=fake_client)

    assert result == expected_fallback
    assert result.source == "fallback"


def test_load_or_compute_thread_analyses_caches_and_reloads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = WorldData(
        seed=1,
        reference_time=BASE_TIME,
        companies=[Company(id="c1", name="Stripe", industry="FinTech")],
        users=[
            User(id="u1", name="Alice", title="PM", company_id="c1", level=2),
            User(id="u2", name="Bob", title="VP", company_id="c1", level=5),
            User(id="u3", name="Carol", title="Eng", company_id="c1", level=2),
        ],
        edges=[
            _make_edge(edge_id="e1", user_a="u1", user_b="u2", relationship_label="colleague"),
            _make_edge(edge_id="e2", user_a="u1", user_b="u3", relationship_label="friend"),
        ],
        messages=[
            _make_message("m1", "u1", "u2", "Acknowledged. Please review the memo.", 1),
            _make_message("m2", "u2", "u1", "Received. Thank you.", 2),
            _make_message("m3", "u1", "u3", "Hey!! Haha lunch today?", 3),
            _make_message("m4", "u3", "u1", "Yes!! Tacos at noon lol", 4),
        ],
        jobs=[],
        posts=[],
    )

    cache_file = tmp_path / "thread_analysis.json"
    first = load_or_compute_thread_analyses(world, cache_path=cache_file, api_key=None)

    assert set(first.keys()) == {"e1", "e2"}
    assert all(isinstance(v, ThreadAnalysis) for v in first.values())
    assert cache_file.exists()

    # Subsequent load from cache must NOT recompute analyses
    def _fail_if_called(*args: object, **kwargs: object) -> ThreadAnalysis:
        raise AssertionError("Should reload from cache without recomputing")

    monkeypatch.setattr(gemini_analyzer, "analyze_thread", _fail_if_called)
    monkeypatch.setattr(gemini_analyzer, "analyze_thread_fallback", _fail_if_called)

    reloaded = load_or_compute_thread_analyses(world, cache_path=str(cache_file), api_key=None)
    assert reloaded == first

    # force_refresh=True bypasses the cache and recomputes
    monkeypatch.undo()
    refreshed = load_or_compute_thread_analyses(
        world, cache_path=cache_file, api_key=None, force_refresh=True
    )
    assert refreshed == first


def test_load_or_compute_thread_analyses_covers_full_seeded_world(tmp_path: Path) -> None:
    world = generate_world(seed=SEED)
    cache_file = tmp_path / "full_thread_analysis.json"

    analyses = load_or_compute_thread_analyses(world, cache_path=cache_file, api_key=None)

    assert set(analyses.keys()) == {edge.id for edge in world.edges}
    assert cache_file.exists()
    for edge in world.edges:
        entry = analyses[edge.id]
        assert entry.edge_id == edge.id
        assert entry.source == "fallback"
        assert -1.0 <= entry.sentiment_polarity <= 1.0
        assert 0.0 <= entry.formality_a_to_b <= 1.0
        assert 0.0 <= entry.formality_b_to_a <= 1.0


def test_analyze_thread_parses_markdown_fenced_gemini_json() -> None:
    edge = _make_edge(edge_id="edge-fenced")
    messages = [_make_message("m1", "user-a", "user-b", "Coffee next week?", 1)]
    fenced_payload = (
        "```json\n"
        + json.dumps(
            {
                "sentiment_polarity": 0.4,
                "formality_a_to_b": 0.3,
                "formality_b_to_a": 0.35,
                "relationship_label": "friendly peer",
                "summary_clue": "Casual check-in about grabbing coffee.",
            }
        )
        + "\n```"
    )
    fake_client = _FakeGeminiClient(text=fenced_payload)

    result = analyze_thread(edge, messages, api_key="test-gemini-key", client=fake_client)

    assert result.source == "gemini"
    assert result.edge_id == "edge-fenced"
    assert result.sentiment_polarity == pytest.approx(0.4)
    assert result.relationship_label == "friendly peer"


@pytest.mark.parametrize(
    "bad_payload",
    [
        "[1, 2, 3]",
        json.dumps(
            {
                "sentiment_polarity": 1.8,
                "formality_a_to_b": 0.2,
                "formality_b_to_a": 0.2,
                "relationship_label": "friend",
                "summary_clue": "Out of bounds polarity",
            }
        ),
        json.dumps(
            {
                "sentiment_polarity": 0.2,
                "formality_a_to_b": -0.5,
                "formality_b_to_a": 0.2,
                "relationship_label": "friend",
                "summary_clue": "Out of bounds formality",
            }
        ),
        json.dumps(
            {
                "sentiment_polarity": 0.2,
                "formality_a_to_b": 0.2,
                "formality_b_to_a": 0.2,
                "relationship_label": "   ",
                "summary_clue": "Blank label",
            }
        ),
    ],
)
def test_analyze_thread_fallback_on_out_of_bounds_or_invalid_gemini_payload(
    bad_payload: str,
) -> None:
    edge = _make_edge(edge_id="edge-bad-payload")
    messages = [_make_message("m1", "user-a", "user-b", "Hey! Sounds good!", 1)]
    expected = analyze_thread_fallback(edge, messages)
    fake_client = _FakeGeminiClient(text=bad_payload)

    result = analyze_thread(edge, messages, api_key="test-gemini-key", client=fake_client)

    assert result == expected
    assert result.source == "fallback"

    whitespace_key_result = analyze_thread(edge, messages, api_key="   ", client=fake_client)
    assert whitespace_key_result == expected


def test_load_or_compute_force_refresh_overwrites_stale_cache_and_handles_corrupt_cache(
    tmp_path: Path,
) -> None:
    world = WorldData(
        seed=1,
        reference_time=BASE_TIME,
        companies=[Company(id="c1", name="Stripe", industry="FinTech")],
        users=[
            User(id="u1", name="Alice", title="PM", company_id="c1", level=2),
            User(id="u2", name="Bob", title="VP", company_id="c1", level=5),
        ],
        edges=[_make_edge(edge_id="e1", user_a="u1", user_b="u2", relationship_label="friend")],
        messages=[_make_message("m1", "u1", "u2", "Hey! Grabbing coffee soon?", 1)],
        jobs=[],
        posts=[],
    )
    cache_file = tmp_path / "cache.json"

    # Seed cache with stale sentinel entry
    stale_entry = ThreadAnalysis(
        edge_id="e1",
        sentiment_polarity=-0.99,
        formality_a_to_b=0.99,
        formality_b_to_a=0.99,
        relationship_label="stale sentinel",
        summary_clue="Stale cached value",
        source="gemini",
    )
    cache_file.write_text(json.dumps({"e1": stale_entry.model_dump()}), encoding="utf-8")

    # Without force_refresh, stale cached value is returned as-is
    cached = load_or_compute_thread_analyses(world, cache_path=cache_file, force_refresh=False)
    assert cached["e1"].relationship_label == "stale sentinel"

    # With force_refresh=True, cache is bypassed, recomputed, and overwritten on disk
    refreshed = load_or_compute_thread_analyses(world, cache_path=cache_file, force_refresh=True)
    assert refreshed["e1"].relationship_label != "stale sentinel"
    assert refreshed["e1"].source == "fallback"
    persisted = json.loads(cache_file.read_text(encoding="utf-8"))
    assert persisted["e1"]["relationship_label"] == refreshed["e1"].relationship_label

    # Corrupt cache file triggers clean recompute
    cache_file.write_text("{corrupt json", encoding="utf-8")
    repaired = load_or_compute_thread_analyses(world, cache_path=cache_file, force_refresh=False)
    assert repaired["e1"] == refreshed["e1"]

    # Missing edge coverage triggers clean recompute
    cache_file.write_text(json.dumps({}), encoding="utf-8")
    repopulated = load_or_compute_thread_analyses(world, cache_path=cache_file, force_refresh=False)
    assert repopulated["e1"] == refreshed["e1"]


def test_gemini_cli_main_populates_cache_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gemini_analyzer, "GEMINI_API_KEY", "")
    cache_file = tmp_path / "cli_cache.json"

    exit_code = gemini_main(["--seed", str(SEED), "--cache-path", str(cache_file)])

    assert exit_code == 0
    assert cache_file.exists()
    raw = json.loads(cache_file.read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    assert len(raw) > 0
