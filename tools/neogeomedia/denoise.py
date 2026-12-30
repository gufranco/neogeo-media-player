from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import colour
from fmvcore.traits import Traits, traits_of

from neogeomedia import encode, frames, neocolor, quality
from neogeomedia.encodeoptions import EncodeOptions

CANDIDATES: Final = (0.0, 1.0, 2.0, 4.0)
WINDOW_SECONDS: Final = 2.0
NEAR_TIE: Final = 0.01
DEFAULT_OPTIONS: Final = EncodeOptions()


@dataclass(frozen=True, slots=True)
class Score:
    strength: float
    error: float
    tiles: int


def choose(scores: Sequence[Score]) -> Score:
    if not scores:
        msg = "no denoise strength was measured"
        raise ValueError(msg)
    best = min(scores, key=lambda score: score.error)
    close = [score for score in scores if score.error <= best.error * (1.0 + NEAR_TIE)]
    return min(close, key=lambda score: (score.tiles, score.error))


@dataclass(frozen=True, slots=True)
class _Trial:
    source: Path
    start: float
    window: float
    traits: Traits
    options: EncodeOptions


def measure(
    source: Path,
    tier: quality.Tier,
    *,
    start: float,
    window: float = WINDOW_SECONDS,
    candidates: Sequence[float] = CANDIDATES,
    hold: int | None = None,
    base: EncodeOptions = DEFAULT_OPTIONS,
) -> list[Score]:
    options = replace(
        base,
        tolerance=tier.tolerance,
        candidates=tier.candidates,
        frame_hold=tier.frame_hold if hold is None else hold,
    )
    traits = traits_of(source, start=start, duration=window)
    trial = _Trial(source, start, window, traits, options)
    reference = _decoded(trial, 0.0)
    return [_score(trial, strength, reference) for strength in candidates]


def _decoded(trial: _Trial, strength: float) -> npt.NDArray[np.uint8]:
    return frames.decode(
        trial.source,
        start=trial.start,
        duration=trial.window,
        target_width=trial.options.cols * encode.TILE_PX,
        target_height=trial.options.rows * encode.TILE_PX,
        denoise=strength,
        traits=trial.traits,
    )


def _score(trial: _Trial, strength: float, reference: npt.NDArray[np.uint8]) -> Score:
    result = encode.encode(_decoded(trial, strength), trial.options)
    shown = neocolor.color_index_to_rgb(result.rendered)
    error = colour.blurred_error(shown, reference[: shown.shape[0]])
    return Score(strength=strength, error=error, tiles=result.stats.tile_count)
