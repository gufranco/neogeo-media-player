from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import islice
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import ffmpeg, stages
from fmvcore.traits import PLAIN, Traits, traits_of

VBLANK_FPS: Final = Fraction(6_000_000, 384 * 264)
DISPLAY_ASPECT: Final = 4 / 3
PIXEL_ASPECT: Final = DISPLAY_ASPECT * 224 / 320

TARGET_WIDTH: Final = 320
TARGET_HEIGHT: Final = 224
TILE_PX: Final = 16
RGB_CHANNELS: Final = 3
SCALER: Final = "lanczos"


@dataclass(frozen=True, slots=True)
class Denoise:
    luma_spatial: float = 4.0
    chroma_spatial: float = 3.0
    luma_temporal: float = 6.0
    chroma_temporal: float = 4.5

    def scaled(self, strength: float) -> Denoise:
        return Denoise(
            luma_spatial=self.luma_spatial * strength,
            chroma_spatial=self.chroma_spatial * strength,
            luma_temporal=self.luma_temporal * strength,
            chroma_temporal=self.chroma_temporal * strength,
        )

    def to_filter(self) -> str:
        return (
            f"hqdn3d={self.luma_spatial:g}:{self.chroma_spatial:g}"
            f":{self.luma_temporal:g}:{self.chroma_temporal:g}"
        )


def frame_count(*, seconds: float) -> int:
    return int(seconds * VBLANK_FPS)


def hold_for_target_fps(target: float) -> int:
    if target <= 0.0:
        msg = f"target fps must be positive, got {target}"
        raise ValueError(msg)
    return max(1, round(float(VBLANK_FPS) / target))


def source_frames_kept(hold: int, source_fps: float) -> float:
    effective = float(VBLANK_FPS) / max(1, hold)
    return min(1.0, effective / float(source_fps))


def _picture_stages(denoise: float, motion_blur: int) -> list[str]:
    cleaned = [Denoise().scaled(denoise).to_filter()] if denoise > 0.0 else []
    blurred = [f"tmix=frames={motion_blur}"] if motion_blur > 1 else []
    return [*cleaned, *blurred]


def build_stages(
    *,
    size: tuple[int, int] = (TARGET_WIDTH, TARGET_HEIGHT),
    fps: Fraction = VBLANK_FPS,
    denoise: float = 0.0,
    motion_blur: int = 0,
    traits: Traits = PLAIN,
) -> list[str]:
    width, height = size
    return [
        *traits.opening(),
        *stages.filled(width, height, scaler=SCALER, shape=PIXEL_ASPECT / traits.pixel_aspect),
        *_picture_stages(denoise, motion_blur),
        f"fps={fps.numerator}/{fps.denominator}",
        *stages.to_rgb(),
        *([stages.settled_black()] if denoise > 0.0 else []),
    ]


def decode(
    path: Path,
    *,
    start: float,
    duration: float,
    target_width: int = TARGET_WIDTH,
    target_height: int = TARGET_HEIGHT,
    denoise: float = 0.0,
    motion_blur: int = 0,
    traits: Traits | None = None,
) -> npt.NDArray[np.uint8]:
    wanted = frame_count(seconds=duration)
    window = Window(start, duration, (target_width, target_height), denoise, motion_blur, traits)
    produced = list(_frames(Path(path), window, wanted))
    if not produced:
        msg = f"ffmpeg produced no frames for {path} at {start}s for {duration}s"
        raise RuntimeError(msg)
    if wanted - len(produced) > MAX_SHORTFALL:
        msg = f"ffmpeg produced {len(produced)} frames, expected {wanted}"
        raise RuntimeError(msg)
    tail = [produced[-1]] * (wanted - len(produced))
    return np.stack([*produced, *tail])


DEFAULT_CHUNK_FRAMES: Final = 64
MAX_SHORTFALL: Final = 2


@dataclass(frozen=True, slots=True)
class Window:
    start: float
    duration: float
    size: tuple[int, int]
    denoise: float
    motion_blur: int
    traits: Traits | None


def stream(
    path: Path,
    *,
    start: float,
    duration: float,
    target_width: int = TARGET_WIDTH,
    target_height: int = TARGET_HEIGHT,
    denoise: float = 0.0,
    motion_blur: int = 0,
    chunk_frames: int = DEFAULT_CHUNK_FRAMES,
    traits: Traits | None = None,
) -> Iterator[npt.NDArray[np.uint8]]:
    wanted = frame_count(seconds=duration)
    window = Window(start, duration, (target_width, target_height), denoise, motion_blur, traits)
    pending = iter(_frames(Path(path), window, wanted))
    for _ in range(wanted):
        batch = list(islice(pending, chunk_frames))
        if not batch:
            return
        yield np.stack(batch)


def _frames(path: Path, window: Window, wanted: int) -> Iterator[npt.NDArray[np.uint8]]:
    width, height = window.size
    chain = build_stages(
        size=window.size,
        denoise=window.denoise,
        motion_blur=window.motion_blur,
        traits=window.traits or traits_of(path, start=window.start, duration=window.duration),
    )
    command = ffmpeg.frame_command(path, start=window.start, duration=window.duration, stages=chain)
    shape = (height, width, RGB_CHANNELS)
    yield from islice(
        ffmpeg.stream_frames(command, path=path, shape=shape, max_frames=wanted), wanted
    )


def sample(
    path: Path,
    *,
    start: float,
    duration: float,
    stride: int,
    target_width: int = TARGET_WIDTH,
    target_height: int = TARGET_HEIGHT,
    denoise: float = 0.0,
    motion_blur: int = 0,
    traits: Traits | None = None,
) -> npt.NDArray[np.uint8]:
    kept = [np.zeros((0, target_height, target_width, 3), dtype=np.uint8)]
    index = 0
    for chunk in stream(
        path,
        start=start,
        duration=duration,
        target_width=target_width,
        target_height=target_height,
        denoise=denoise,
        motion_blur=motion_blur,
        traits=traits,
    ):
        offsets = [i for i in range(len(chunk)) if (index + i) % stride == 0]
        if offsets:
            kept.append(chunk[offsets])
        index += len(chunk)
    return np.concatenate(kept)
