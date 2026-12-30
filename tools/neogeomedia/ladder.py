from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import ffmpeg

from neogeomedia import calibrate, encode, frames, neocolor, palettes, quality
from neogeomedia.encodeoptions import EncodeOptions

SECONDS_PER_MINUTE: Final = 60.0

FINEST_TOLERANCE: Final = 0.00003
COARSEST_TOLERANCE: Final = 0.012
TOLERANCE_STEPS: Final = 30

HOLD_SWEEP: Final = (1, 2, 3, 4, 5, 6)

_DEFAULT_CANDIDATES: Final[int] = quality.Tier(
    "probe", 1, FINEST_TOLERANCE, 0.0, 1.0, "probe"
).candidates


@dataclass(frozen=True, slots=True)
class Point:
    tolerance: float
    frame_hold: int
    cost: float
    error: float


def measure_point(
    clip: npt.NDArray[np.uint8],
    *,
    tolerance: float,
    frame_hold: int,
    seed: int,
    dither: float = palettes.MAX_DITHER,
) -> Point:
    sample_tiles = encode.to_tiles(neocolor.rgb_to_color_index(clip[::4])).reshape(-1, 16, 16)
    result = encode.encode_stream(
        [clip],
        EncodeOptions(
            collect_rendered=False,
            frame_hold=frame_hold,
            tolerance=tolerance,
            seed=seed,
            dither=dither,
        ),
        sample_tiles=sample_tiles,
        total_frames=clip.shape[0],
    )
    minutes = clip.shape[0] / float(frames.VBLANK_FPS) / SECONDS_PER_MINUTE
    return Point(
        tolerance=tolerance,
        frame_hold=frame_hold,
        cost=result.stats.tile_count / minutes,
        error=result.stats.displayed_error,
    )


def frontier(points: Sequence[Point]) -> list[Point]:
    ranked = sorted(points, key=lambda entry: (entry.cost, entry.error))
    kept: list[Point] = []
    best_error = math.inf
    for entry in ranked:
        if entry.error < best_error:
            kept.append(entry)
            best_error = entry.error
    kept.reverse()
    return kept


def choose(measured: Sequence[Point], *, count: int) -> list[Point]:
    if len(measured) <= count:
        return list(measured)
    top, bottom = measured[0].cost, measured[-1].cost
    step = (math.log(top) - math.log(bottom)) / (count - 1)
    taken: set[int] = set()
    for index in range(count):
        wanted = math.log(top) - step * index
        order = sorted(
            range(len(measured)),
            key=lambda position: abs(math.log(measured[position].cost) - wanted),
        )
        taken.add(next(position for position in order if position not in taken))
    return [measured[position] for position in sorted(taken)]


def _summary(entry: Point) -> str:
    redrawn = f"redrawn past {entry.tolerance:.5f}"
    if entry.frame_hold == 1:
        return f"every frame, {redrawn}"
    fps = float(frames.VBLANK_FPS) / entry.frame_hold
    return f"{fps:.0f} fps, {redrawn}"


def to_tiers(measured: Sequence[Point], *, reference_cost: float) -> list[quality.Tier]:
    return [
        quality.Tier(
            name=f"q{index + 1:02d}",
            candidates=0 if index == 0 else _DEFAULT_CANDIDATES,
            frame_hold=entry.frame_hold,
            tolerance=entry.tolerance,
            denoise=0.0,
            relative_cost=entry.cost / reference_cost,
            summary=_summary(entry),
        )
        for index, entry in enumerate(measured)
    ]


def sweep(
    source: Path,
    *,
    count: int = calibrate.DEFAULT_SAMPLE_COUNT,
    seconds: float = calibrate.DEFAULT_SAMPLE_SECONDS,
    seed: int = 0,
    dither: float = palettes.MAX_DITHER,
) -> list[Point]:
    info = ffmpeg.probe(source)
    windows = calibrate.sample_windows(info.duration, count=count, seconds=seconds)
    clip = calibrate.windowed_clip(source, windows)
    full_rate = [
        measure_point(
            clip,
            tolerance=tolerance,
            frame_hold=1,
            seed=seed,
            dither=dither,
        )
        for tolerance in _tolerances()
    ]
    hold_points = [
        measure_point(
            clip,
            tolerance=COARSEST_TOLERANCE,
            frame_hold=hold,
            seed=seed,
            dither=dither,
        )
        for hold in HOLD_SWEEP[1:]
    ]
    return [*full_rate, *hold_points]


def _tolerances() -> list[float]:
    ratio, last = COARSEST_TOLERANCE / FINEST_TOLERANCE, TOLERANCE_STEPS - 1
    return [FINEST_TOLERANCE * ratio ** (step / last) for step in range(TOLERANCE_STEPS)]
