from __future__ import annotations

from collections.abc import Iterable, Iterator
from fractions import Fraction
from itertools import pairwise
from typing import Final

import numpy as np
import numpy.typing as npt

from neogeomedia import voicesearch

SAMPLES_PER_PAGE: Final = 512


def page_at(frame: int, pages_per_frame: Fraction) -> int:
    top, bottom = pages_per_frame.numerator, pages_per_frame.denominator
    return (frame * top + bottom // 2) // bottom


def landings(keyframes: Iterable[int], *, every: int, frames: int) -> list[int]:
    starts = np.array(sorted(keyframes), dtype=np.int64)
    points = np.arange(0, frames, every)
    return [int(starts[at]) for at in np.searchsorted(starts, points, side="right") - 1]


def restart_samples(
    samples: npt.NDArray[np.integer], *, required: Iterable[int], rate_hz: float
) -> list[int]:
    pages = (samples.size - 1) // SAMPLES_PER_PAGE + 1
    fixed = [0, *sorted({page for page in required if 0 < page < pages}), pages]
    furthest = max(1, int(rate_hz // SAMPLES_PER_PAGE))
    energy = np.concatenate([[0], np.cumsum(samples.astype(np.int64) ** 2)])
    chosen = [
        page
        for before, after in pairwise(fixed)
        for page in (before, *_between(energy, before, after, furthest))
    ]
    return [page * SAMPLES_PER_PAGE for page in chosen if page]


def _between(
    energy: npt.NDArray[np.int64], before: int, after: int, furthest: int
) -> Iterator[int]:
    page = before
    while after - page > furthest:
        reach = np.arange(page + (furthest + 1) // 2, page + furthest + 1)
        ends = reach * SAMPLES_PER_PAGE
        disturbed = energy[ends] - energy[ends - voicesearch.SETTLE_SAMPLES]
        page = int(reach[np.argmin(disturbed)])
        yield page
