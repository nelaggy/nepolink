"""JSON persistence helpers for NepoLink synthetic worlds."""

from __future__ import annotations

from pathlib import Path

from app.models.domain import WorldData


def save_world(world: WorldData, path: Path | str) -> None:
    """Serialize and save a WorldData snapshot to JSON."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(world.model_dump_json(indent=2), encoding="utf-8")


def load_world(path: Path | str) -> WorldData:
    """Load and validate a WorldData snapshot from JSON."""
    in_path = Path(path)
    return WorldData.model_validate_json(in_path.read_text(encoding="utf-8"))
