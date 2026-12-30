from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from fmvcore import condition, ffmpeg
from fmvcore.request import Facts, Span
from fmvcore.traits import PLAIN, Traits

from neogeomedia import bakeargs, codegen, crom, encode, frames, limits, stream

SECONDS_PER_MINUTE: Final = 60.0
TIER_NAME_CHARS: Final = 8
MIB: Final = 1 << 20


@dataclass(frozen=True, slots=True)
class BakeRequest:
    source: Path
    start: float
    duration: float
    build_dir: Path
    palette_count: int = bakeargs.DEFAULT_PALETTE_COUNT
    base_bank: int = bakeargs.DEFAULT_BASE_BANK
    keyframe_interval: int = bakeargs.DEFAULT_KEYFRAME_INTERVAL
    tolerance: float = bakeargs.DEFAULT_TOLERANCE
    scene_cut_ratio: float = bakeargs.DEFAULT_SCENE_CUT_RATIO
    candidates: int = bakeargs.DEFAULT_CANDIDATES
    allow_flip: bool = False
    sample_stride: int = 8
    seed: int = 0
    preview: Path | None = None
    denoise: float = 0.0
    frame_hold: int = 1
    motion_blur: int = 0
    motion_masking: float = 0.0
    dither: float = limits.DEFAULT_DITHER
    chroma_weight: float = 1.0
    scene_cut_floor: float = 0.01
    palette_epoch_seconds: float = 5.0
    quality: str | None = None
    tile_budget: int = 0
    stop_when_over_budget: bool = False
    open_ended: bool = False
    audio_rate_hz: float | None = None
    subtitles: Path | None = None
    audio: bool = True
    audio_conditioning: condition.Conditioning = field(default_factory=condition.Conditioning)
    seek_every: float = limits.SEEK_EVERY_SECONDS
    rows: int = stream.GRID_ROWS
    cols: int = stream.GRID_COLS
    max_tiles: int = limits.MAX_TILES

    @property
    def size(self) -> tuple[int, int]:
        return self.cols * encode.TILE_PX, self.rows * encode.TILE_PX

    @property
    def fps(self) -> float:
        return float(frames.VBLANK_FPS) / self.frame_hold


@dataclass(frozen=True, slots=True)
class BakeOutcome:
    request: BakeRequest
    result: encode.EncodeResult
    build_dir: Path
    artifacts: dict[str, Path] = field(default_factory=dict)
    traits: Traits = PLAIN
    sidecar: Path | None = None
    split_cues: int = 0

    @property
    def seconds(self) -> float:
        return self.result.stats.frames / float(frames.VBLANK_FPS)

    def report(self) -> dict[str, Any]:
        head = {
            "frames": self.result.stats.frames,
            "seconds": round(self.seconds, 3),
            "fps": round(self.request.fps, 3),
        }
        minutes = self.seconds / SECONDS_PER_MINUTE
        return {**head, **self._settings(), **self._sizes(), **self._projections(minutes)}

    def _settings(self) -> dict[str, Any]:
        request = self.request
        return {
            "denoise": request.denoise,
            "frame_hold": request.frame_hold,
            "motion_blur": request.motion_blur,
            "motion_masking": request.motion_masking,
            "dither": request.dither,
            "chroma_weight": request.chroma_weight,
            "scene_cut_floor": request.scene_cut_floor,
            "palette_epoch_seconds": request.palette_epoch_seconds,
            "palette_epochs": len(self.result.palette_sets),
            "has_audio": "voice" in self.artifacts,
            "audio_conditioning": _conditioning_report(request.audio_conditioning),
            "tile_budget": request.tile_budget,
            "rows": request.rows,
            "columns": request.cols,
            "bars": list(self.traits.bars) if self.traits.bars is not None else None,
            "interlaced": self.traits.interlaced,
            "subtitles_split": self.split_cues,
        }

    def _sizes(self) -> dict[str, Any]:
        stats = self.result.stats
        return {
            "tile_count": stats.tile_count,
            "dictionary_full": stats.dictionary_full,
            "crom_payload_bytes": stats.crom_payload_bytes,
            "crom_rom_bytes": stats.crom_rom_bytes,
            "most_tiles": self.request.max_tiles,
            "bytes": stats.stream_bytes,
            "stream_rom_bytes": stats.stream_rom_bytes,
            "keyframe_bytes": stats.keyframe_bytes,
            "delta_bytes": stats.delta_bytes,
            "index_bytes": stats.index_bytes,
            "keyframe_count": stats.keyframe_count,
            "banks": self.result.stream.bank_count(),
            "max_updates": stats.max_updates,
            "mean_updates": round(stats.mean_updates, 2),
            "mean_error": stats.mean_error,
            "peak_tolerance": stats.peak_tolerance,
            "budget_exceeded": stats.budget_exceeded,
            "truncated": stats.truncated,
            "rate_control_exhausted": stats.rate_control_exhausted,
            "displayed_error": stats.displayed_error,
            "blurred_error": stats.blurred_error,
        }

    def _projections(self, minutes: float) -> dict[str, Any]:
        crom_per_minute = self.result.stats.crom_payload_bytes / minutes
        stream_per_minute = self.result.stats.stream_bytes / minutes
        return {
            "projected_crom_bytes_per_minute": round(crom_per_minute),
            "projected_stream_bytes_per_minute": round(stream_per_minute),
            "projected_minutes_per_crom_bank": round(codegen.CROM_BANK_BYTES / crom_per_minute, 2),
        }


def _conditioning_report(settings: condition.Conditioning) -> dict[str, bool]:
    return {
        "remove_dc": settings.remove_dc,
        "compress": settings.compress,
        "normalize": settings.normalize,
        "soft_clip": settings.soft_clip,
    }


def self_tier_name(request: BakeRequest) -> str:
    return (request.quality or "custom").upper()[:TIER_NAME_CHARS]


def facts(outcome: BakeOutcome, wrote: tuple[Path, ...] = ()) -> Facts:
    request, stats = outcome.request, outcome.result.stats
    used = stats.crom_payload_bytes / MIB
    most = request.max_tiles * crom.TILE_BYTES / MIB
    return Facts(
        film=request.source.name,
        span=Span(request.start, outcome.seconds),
        size=request.size,
        fps=min(request.fps, float(ffmpeg.probe(request.source).fps)),
        settings=f"{self_tier_name(request).lower()}, denoise {request.denoise:g}, "
        f"dither {request.dither:g}",
        sound_hz=request.audio_rate_hz if "voice" in outcome.artifacts else None,
        blurred_error=stats.blurred_error,
        room=f"{stats.tile_count:,} tiles, {used:.1f} of {most:g} MiB of character ROM",
        wrote=wrote,
    )
