from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final

from neogeomedia import adpcmb

CROM_BYTES: Final = 128 << 20
CROM_TILES: Final = 1 << 20
TILE_BYTES: Final = 128
STREAM_BYTES: Final = 8 << 20
ADPCM_B_BYTES: Final = 16 << 20
ADPCM_B_BYTES_PER_SAMPLE: Final = 0.5
ADPCM_B_PAGE_BYTES: Final = 256
ADPCM_B_MAX_PAGES: Final = ADPCM_B_BYTES // ADPCM_B_PAGE_BYTES

MAX_AUDIO_HZ: Final = 55555.0
DEFAULT_AUDIO_HZ: Final = MAX_AUDIO_HZ
MIN_AUDIO_HZ: Final = 8000.0
SECONDS_PER_MINUTE: Final = 60.0
SAFETY_MARGIN: Final = 0.92
FLAT_SPAN: Final = 1e-12


@dataclass(frozen=True, slots=True)
class Tier:
    name: str
    frame_hold: int
    tolerance: float
    denoise: float
    relative_cost: float
    summary: str
    candidates: int = 12


LADDER: Final = (
    Tier("q01", 1, 0.000250, 0.0, 1.696, "every frame, redrawn past 0.00025", candidates=0),
    Tier("q02", 1, 0.000279, 0.0, 1.644, "every frame, redrawn past 0.00028"),
    Tier("q03", 1, 0.000311, 0.0, 1.594, "every frame, redrawn past 0.00031"),
    Tier("q04", 1, 0.000347, 0.0, 1.545, "every frame, redrawn past 0.00035"),
    Tier("q05", 1, 0.000387, 0.0, 1.498, "every frame, redrawn past 0.00039"),
    Tier("q06", 1, 0.000432, 0.0, 1.452, "every frame, redrawn past 0.00043"),
    Tier("q07", 1, 0.000483, 0.0, 1.404, "every frame, redrawn past 0.00048"),
    Tier("q08", 1, 0.000539, 0.0, 1.359, "every frame, redrawn past 0.00054"),
    Tier("q09", 1, 0.000601, 0.0, 1.315, "every frame, redrawn past 0.00060"),
    Tier("q10", 1, 0.000670, 0.0, 1.272, "every frame, redrawn past 0.00067"),
    Tier("q11", 1, 0.000748, 0.0, 1.231, "every frame, redrawn past 0.00075"),
    Tier("q12", 1, 0.000834, 0.0, 1.189, "every frame, redrawn past 0.00083"),
    Tier("q13", 1, 0.000931, 0.0, 1.149, "every frame, redrawn past 0.00093"),
    Tier("q14", 1, 0.001039, 0.0, 1.109, "every frame, redrawn past 0.00104"),
    Tier("q15", 1, 0.001159, 0.0, 1.072, "every frame, redrawn past 0.00116"),
    Tier("q16", 1, 0.001293, 0.0, 1.035, "every frame, redrawn past 0.00129"),
    Tier("q17", 1, 0.001443, 0.0, 1.000, "every frame, redrawn past 0.00144"),
    Tier("q18", 1, 0.001698, 0.0, 0.948, "every frame, redrawn past 0.00170"),
    Tier("q19", 1, 0.001999, 0.0, 0.899, "every frame, redrawn past 0.00200"),
    Tier("q20", 1, 0.002353, 0.0, 0.853, "every frame, redrawn past 0.00235"),
    Tier("q21", 1, 0.002769, 0.0, 0.809, "every frame, redrawn past 0.00277"),
    Tier("q22", 1, 0.003259, 0.0, 0.759, "every frame, redrawn past 0.00326"),
    Tier("q23", 1, 0.003836, 0.0, 0.713, "every frame, redrawn past 0.00384"),
    Tier("q24", 1, 0.004514, 0.0, 0.669, "every frame, redrawn past 0.00451"),
    Tier("q25", 1, 0.005313, 0.0, 0.628, "every frame, redrawn past 0.00531"),
    Tier("q26", 1, 0.006254, 0.0, 0.587, "every frame, redrawn past 0.00625"),
    Tier("q27", 1, 0.007360, 0.0, 0.542, "every frame, redrawn past 0.00736"),
    Tier("q28", 1, 0.008663, 0.0, 0.501, "every frame, redrawn past 0.00866"),
    Tier("q29", 1, 0.010196, 0.0, 0.463, "every frame, redrawn past 0.01020"),
    Tier("q30", 1, 0.012000, 0.0, 0.428, "every frame, redrawn past 0.01200"),
    Tier("q31", 2, 0.012000, 0.0, 0.418, "30 fps, redrawn past 0.01200"),
    Tier("q32", 3, 0.012000, 0.0, 0.385, "20 fps, redrawn past 0.01200"),
    Tier("q33", 4, 0.012000, 0.0, 0.367, "15 fps, redrawn past 0.01200"),
    Tier("q34", 5, 0.012000, 0.0, 0.343, "12 fps, redrawn past 0.01200"),
    Tier("q35", 6, 0.012000, 0.0, 0.317, "10 fps, redrawn past 0.01200"),
)
REFERENCE_TIER: Final = "q17"


ALIASES: Final = {
    "reference": "q01",
    "archival": "q03",
    "high": "q11",
    "standard": "q17",
    "extended": "q23",
    "long": "q28",
    "maximum": "q33",
    "extreme": "q35",
}


def tier_by_name(name: str) -> Tier:
    name = ALIASES.get(name, name)
    for tier in LADDER:
        if tier.name == name:
            return tier
    known = ", ".join(tier.name for tier in LADDER)
    msg = f"unknown quality tier {name!r}; choose one of {known}"
    raise ValueError(msg)


def effective_fps(tier: Tier, vblank_fps: float) -> float:
    return vblank_fps / tier.frame_hold


def tile_rate_for(
    tier: Tier, reference_rate: float, anchors: dict[float, float] | None = None
) -> float:
    relative = tier.relative_cost
    if anchors:
        relative = rescale(relative, anchors=anchors)
    return reference_rate * relative


def max_minutes(
    tier: Tier, reference_rate: float, anchors: dict[float, float] | None = None
) -> float:
    rate = tile_rate_for(tier, reference_rate, anchors)
    if rate <= 0.0:
        return float("inf")
    return CROM_TILES / rate


def audio_grade(rate_hz: float) -> int:
    steps = len(LADDER)
    if rate_hz >= MAX_AUDIO_HZ:
        return 1
    span = MAX_AUDIO_HZ / MIN_AUDIO_HZ
    ratio = MAX_AUDIO_HZ / max(rate_hz, MIN_AUDIO_HZ)
    grade = 1 + round((steps - 1) * math.log(ratio) / math.log(span))
    return max(1, min(steps, grade))


def audio_hz_for(minutes: float) -> float:
    if minutes <= 0.0:
        return DEFAULT_AUDIO_HZ
    seconds = minutes * SECONDS_PER_MINUTE
    budget = (ADPCM_B_MAX_PAGES - 1) * ADPCM_B_PAGE_BYTES
    affordable = budget / (seconds * ADPCM_B_BYTES_PER_SAMPLE)
    if affordable >= DEFAULT_AUDIO_HZ:
        return DEFAULT_AUDIO_HZ
    return adpcmb.rate_below(affordable)


@dataclass(frozen=True, slots=True)
class Fit:
    tier: Tier
    minutes: float
    capacity_minutes: float

    @property
    def fits(self) -> bool:
        return self.minutes <= self.capacity_minutes * SAFETY_MARGIN

    @property
    def overshoot(self) -> float:
        if self.capacity_minutes <= 0.0:
            return float("inf")
        return self.minutes / self.capacity_minutes

    @property
    def spare_minutes(self) -> float:
        return self.capacity_minutes * SAFETY_MARGIN - self.minutes

    @property
    def trim_minutes(self) -> float:
        shortfall = -self.spare_minutes
        if shortfall <= 0.0:
            return 0.0
        return math.ceil(shortfall * SECONDS_PER_MINUTE) / SECONDS_PER_MINUTE


def clock(minutes: float) -> str:
    total = round(minutes * SECONDS_PER_MINUTE)
    hours, rest = divmod(total, 3600)
    mins, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def _mib(value: float) -> str:
    return f"{value / (1 << 20):.1f} MiB"


def _ladder_table(fits: list[Fit], vblank_fps: float) -> list[str]:
    lines = [
        f"  {'tier':<10}{'picture':<38}{'fps':>6}{'holds':>10}{'verdict':>22}",
        f"  {'-' * 84}",
    ]
    for fit in fits:
        fps = effective_fps(fit.tier, vblank_fps)
        if fit.fits:
            verdict = f"fits, {clock(fit.spare_minutes)} spare"
        else:
            verdict = f"over by {clock(fit.trim_minutes)}"
        lines.append(
            f"  {fit.tier.name:<10}{fit.tier.summary:<38}{fps:>6.1f}"
            f"{clock(fit.capacity_minutes):>10}{verdict:>22}"
        )
    return lines


def _estimate_caveat() -> list[str]:
    return [
        "",
        "This choice is an estimate. Measured against real bakes the ladder runs",
        "about 50% conservative on animation and about 13% optimistic on grainy",
        "live action, because how much a colour reduction saves depends on the",
        "content. A bake that overruns now fails rather than shipping a cartridge",
        "that stops tracking the source. To settle it by measurement instead, use",
        "the cartridge tool with --quality search.",
    ]


def _budget_lines(fit: Fit, reference_rate: float, has_audio: bool) -> list[str]:
    tiles = tile_rate_for(fit.tier, reference_rate) * fit.minutes
    crom = tiles * TILE_BYTES
    audio_hz = audio_hz_for(fit.minutes)
    audio_bytes = fit.minutes * SECONDS_PER_MINUTE * audio_hz * ADPCM_B_BYTES_PER_SAMPLE
    lines = [
        "",
        "Cartridge budget at this tier",
        f"  C-ROM   {_mib(crom):>10} of {_mib(CROM_BYTES)}   {crom / CROM_BYTES:5.0%}"
        f"   {int(tiles):,} tiles",
    ]
    if has_audio:
        lines.append(
            f"  audio   {_mib(audio_bytes):>10} of {_mib(ADPCM_B_BYTES)}"
            f"   {audio_bytes / ADPCM_B_BYTES:5.0%}   at {audio_hz / 1000:.1f} kHz"
            f", grade {audio_grade(audio_hz)} of {len(LADDER)}"
        )
        if audio_hz < DEFAULT_AUDIO_HZ:
            lines.append(
                f"          the soundtrack drops below {DEFAULT_AUDIO_HZ / 1000:.1f} kHz"
                " to fit this runtime"
            )
    else:
        lines.append("  audio            none in the source")
    return lines


def _source_lines(
    source: str, minutes: float, size: tuple[int, int], source_fps: float, has_audio: bool
) -> list[str]:
    audio = "audio present" if has_audio else "no audio"
    width, height = size
    return [
        "Source",
        f"  {source}",
        f"  {clock(minutes)} runtime, {width}x{height}, {source_fps:.2f} fps, {audio}",
    ]


def _shortfall_lines(cheapest: Fit) -> list[str]:
    return [
        "",
        "This source does not fit the cartridge at any quality tier.",
        f"  The cheapest tier, '{cheapest.tier.name}', still overruns by"
        f" {clock(cheapest.trim_minutes)}.",
        f"  Cut the source to {clock(cheapest.capacity_minutes * SAFETY_MARGIN)}"
        " or shorter and bake again.",
    ]


def _selected_lines(chosen: Fit) -> list[str]:
    tier = chosen.tier
    return [
        "",
        f"Selected: {tier.name}",
        f"  {tier.summary}",
        f"  frame hold {tier.frame_hold}, tolerance {tier.tolerance}, denoise {tier.denoise}",
        f"  holds {clock(chosen.capacity_minutes)}, uses {clock(chosen.minutes)},"
        f" {clock(chosen.spare_minutes)} spare",
    ]


def _upgrade_lines(fits: list[Fit], chosen: Fit) -> list[str]:
    better = [fit for fit in fits if fit.tier.relative_cost > chosen.tier.relative_cost]
    if not better:
        return []
    nearest = better[-1]
    return [
        "",
        f"To reach '{nearest.tier.name}' instead ({nearest.tier.summary}):",
        f"  Trim {clock(nearest.trim_minutes)}, bringing the source to"
        f" {clock(nearest.capacity_minutes * SAFETY_MARGIN)} or shorter.",
    ]


def _calibration_lines(reference_rate: float) -> list[str]:
    return [
        "",
        "Calibration",
        f"  measured {reference_rate:,.0f} tiles per minute at '{REFERENCE_TIER}'",
        "",
        "Quality ladder for this source",
    ]


def _verdict_lines(
    fits: list[Fit], chosen: Fit | None, reference_rate: float, has_audio: bool
) -> list[str]:
    if chosen is None:
        return _shortfall_lines(fits[-1])
    return [
        *_selected_lines(chosen),
        *_upgrade_lines(fits, chosen),
        *_budget_lines(chosen, reference_rate, has_audio),
        *_estimate_caveat(),
    ]


def format_plan(
    *,
    source: str,
    minutes: float,
    width: int,
    height: int,
    source_fps: float,
    has_audio: bool,
    reference_rate: float,
    vblank_fps: float,
    anchors: dict[float, float] | None = None,
) -> str:
    scope = {"source_fps": float(source_fps), "vblank_fps": float(vblank_fps)}
    fits = survey(minutes, reference_rate, anchors, **scope)
    chosen = select(minutes, reference_rate, anchors, **scope)
    header = _source_lines(source, minutes, (width, height), source_fps, has_audio)
    lines = [
        *header,
        *_calibration_lines(reference_rate),
        *_ladder_table(fits, vblank_fps),
        *_verdict_lines(fits, chosen, reference_rate, has_audio),
    ]
    return "\n".join(lines)


def reachable(tier: Tier, *, source_fps: float, vblank_fps: float) -> bool:
    if tier.frame_hold <= 1:
        return True
    return vblank_fps / tier.frame_hold < source_fps


def survey(
    minutes: float,
    reference_rate: float,
    anchors: dict[float, float] | None = None,
    *,
    source_fps: float | None = None,
    vblank_fps: float | None = None,
) -> list[Fit]:
    ladder: tuple[Tier, ...] = LADDER
    if source_fps is not None and vblank_fps is not None:
        ladder = tuple(
            tier for tier in LADDER if reachable(tier, source_fps=source_fps, vblank_fps=vblank_fps)
        )
    return [Fit(tier, minutes, max_minutes(tier, reference_rate, anchors)) for tier in ladder]


def shortfall_message(
    minutes: float,
    reference_rate: float,
    anchors: dict[float, float] | None = None,
    *,
    source_fps: float | None = None,
    vblank_fps: float | None = None,
) -> str | None:
    scope = {"source_fps": source_fps, "vblank_fps": vblank_fps}
    if select(minutes, reference_rate, anchors, **scope) is not None:
        return None
    cheapest = survey(minutes, reference_rate, anchors, **scope)[-1]
    return (
        f"this source does not fit at any quality tier; trim "
        f"{clock(cheapest.trim_minutes)} and bake again"
    )


def select(
    minutes: float,
    reference_rate: float,
    anchors: dict[float, float] | None = None,
    *,
    source_fps: float | None = None,
    vblank_fps: float | None = None,
) -> Fit | None:
    for fit in survey(
        minutes, reference_rate, anchors, source_fps=source_fps, vblank_fps=vblank_fps
    ):
        if fit.fits:
            return fit
    return None


ANCHOR_TIERS: Final = ("q01", "q17", "q30", "q32")


def anchor_tiers(source_fps: float, vblank_fps: float) -> tuple[Tier, ...]:
    return tuple(
        tier
        for tier in (tier_by_name(name) for name in ANCHOR_TIERS)
        if reachable(tier, source_fps=source_fps, vblank_fps=vblank_fps)
    )


def rescale(relative_cost: float, *, anchors: dict[float, float]) -> float:
    known = sorted(anchors.items())
    if relative_cost <= known[0][0]:
        low, high = known[0], known[1]
    elif relative_cost >= known[-1][0]:
        low, high = known[-2], known[-1]
    else:
        index = next(i for i, (rung, _) in enumerate(known) if rung > relative_cost)
        low, high = known[index - 1], known[index]

    span = math.log(high[0]) - math.log(low[0])
    if abs(span) < FLAT_SPAN:
        return low[1]
    ratio = (math.log(relative_cost) - math.log(low[0])) / span
    return math.exp(math.log(low[1]) + ratio * (math.log(high[1]) - math.log(low[1])))
