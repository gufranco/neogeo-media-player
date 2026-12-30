from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from fmvcore.memory import Memory

from neogeomedia import quality

CACHE_VERSION = 5
STORE_NAME = "neogeomedia-tiers.json"


@dataclass(frozen=True, slots=True)
class Params:
    start: float
    duration: float
    denoise: float
    frame_hold: int
    dither: float
    asked_hold: int | None = None
    rows: int | None = None
    columns: int | None = None
    max_banks: int | None = None
    base_bank: int | None = None

    def window(self) -> dict[str, object]:
        return {name: value for name, value in asdict(self).items() if value is not None}


def default_store() -> Path:
    return Path(__file__).resolve().parents[2] / STORE_NAME


def key_for(source: Path, params: Params) -> str:
    return Memory(Path(STORE_NAME), CACHE_VERSION).key_for(Path(source), params.window())


def recall(store: Path, key: str) -> dict[str, float | None]:
    tiers = Memory(Path(store), CACHE_VERSION).recall(key).get("tiers")
    return dict(tiers) if isinstance(tiers, dict) else {}


def remember(store: Path, key: str, tier: str, tiles_per_minute: float | None) -> None:
    rate = None if tiles_per_minute is None else float(tiles_per_minute)
    known = {**recall(store, key), tier: rate}
    Memory(Path(store), CACHE_VERSION).remember(key, {"tiers": known})


def describe(
    store: Path, key: str, *, source: Path, params: Params, chosen: str | None = None
) -> None:
    memory = Memory(Path(store), CACHE_VERSION)
    memory.describe(key, source=Path(source), params=params.window())
    if chosen is not None:
        memory.remember(key, {"quality": chosen})


def settled(rates: Mapping[str, float | None], tier: quality.Tier) -> bool:
    return tier.name in rates


def fits(rates: Mapping[str, float | None], tier: quality.Tier) -> bool:
    return rates.get(tier.name) is not None


def best_known_fit(
    rates: Mapping[str, float | None],
    *,
    source_fps: float | None = None,
    vblank_fps: float | None = None,
) -> quality.Tier | None:
    for tier in quality.LADDER:
        if source_fps is not None and vblank_fps is not None:  # noqa: SIM102
            if not quality.reachable(tier, source_fps=source_fps, vblank_fps=vblank_fps):
                continue
        if not settled(rates, tier):
            return None
        if fits(rates, tier):
            return tier
    return None
