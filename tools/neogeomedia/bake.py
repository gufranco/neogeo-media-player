from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, TypedDict

import numpy as np
import numpy.typing as npt
from fmvcore import ffmpeg
from fmvcore import request as asked_for
from fmvcore.exits import Exit
from fmvcore.traits import Traits, traits_of

from neogeomedia import (
    bakeargs,
    blobs,
    bundle,
    codegen,
    crom,
    encode,
    epochs,
    fixtiles,
    frames,
    neocolor,
    preview,
    quality,
    restarts,
    soundtrack,
)
from neogeomedia import stream as stream_mod
from neogeomedia.encodeoptions import EncodeOptions
from neogeomedia.outcome import BakeOutcome, BakeRequest, facts, self_tier_name
from neogeomedia.palettes import DEFAULT_CHROMA_WEIGHT
from neogeomedia.subtitles import Subtitles

OVERRAN: Final = Exit.DOES_NOT_FIT


@dataclass(frozen=True, slots=True)
class Settled:
    status: Exit
    outcome: BakeOutcome | None = None
    wrote: tuple[Path, ...] = ()


@dataclass(frozen=True, slots=True)
class CartData:
    artifacts: dict[str, Path]
    voice: soundtrack.Voice
    spoken: Subtitles


class TierKnobs(TypedDict):
    denoise: float
    chroma_weight: float
    quality: str | None
    tile_budget: int
    tolerance: float
    candidates: int
    frame_hold: int
    audio_rate_hz: float


def write_movie_bundle(target: Path, outcome: BakeOutcome) -> bundle.BundleLayout:
    stats = outcome.result.stats
    return bundle.write_bundle(
        target=target,
        build_dir=outcome.build_dir,
        figures=bundle.MovieFigures(
            stream_banks=outcome.result.stream.bank_count(),
            max_updates=stats.max_updates,
            tick_cycles=stats.max_updates * codegen.CYCLES_PER_UPDATE,
            tile_count=stats.tile_count,
            crom_payload=outcome.result.dictionary.payload_bytes(),
            crom_size=crom.rom_size_for(stats.tile_count),
            palette_base=outcome.result.palette_set.base_bank,
            first_sprite=stream_mod.FIRST_SPRITE,
            frames=stats.frames,
            version=codegen.baker_version(),
            cols=outcome.request.cols,
        ),
    )


def _palette_sample(
    request: BakeRequest, traits: Traits
) -> tuple[list[epochs.EpochSample] | None, npt.NDArray[np.uint16]]:
    width, height = request.size
    sample_clip = frames.sample(
        request.source,
        start=request.start,
        duration=request.duration,
        target_width=width,
        target_height=height,
        stride=max(1, request.sample_stride),
        denoise=request.denoise,
        motion_blur=request.motion_blur,
        traits=traits,
    )
    sample_grids = encode.to_tiles(neocolor.rgb_to_color_index(sample_clip))
    del sample_clip
    epoch_samples = epochs.epoch_samples(
        sample_grids,
        epoch_seconds=request.palette_epoch_seconds,
        sample_stride=request.sample_stride,
        duration=request.duration,
        palette_count=request.palette_count,
        scene_cut_floor=request.scene_cut_floor,
        seed=request.seed,
    )
    tiles = sample_grids.reshape(-1, encode.TILE_PX, encode.TILE_PX)
    return epoch_samples, epochs.thin_sample(tiles, request.seed)


def _encode_options(request: BakeRequest) -> EncodeOptions:
    return EncodeOptions(
        rows=request.rows,
        cols=request.cols,
        dictionary_capacity=request.max_tiles,
        palette_count=request.palette_count,
        base_bank=request.base_bank,
        keyframe_interval=request.keyframe_interval,
        tolerance=request.tolerance,
        scene_cut_ratio=request.scene_cut_ratio,
        candidates=request.candidates,
        allow_flip=request.allow_flip,
        sample_stride=request.sample_stride,
        seed=request.seed,
        frame_hold=request.frame_hold,
        motion_masking=request.motion_masking,
        dither=request.dither,
        chroma_weight=request.chroma_weight,
        scene_cut_floor=request.scene_cut_floor,
        tile_budget=request.tile_budget,
        stop_when_over_budget=request.stop_when_over_budget,
        open_ended=request.open_ended,
        collect_rendered=False,
    )


def _encode(request: BakeRequest, traits: Traits) -> encode.EncodeResult:
    epoch_samples, sample_tiles = _palette_sample(request, traits)
    total = frames.frame_count(seconds=request.duration)
    size = width, height = request.size
    writer = preview.open_writer(request.preview, total, size) if request.preview else None
    chunks = frames.stream(
        request.source,
        start=request.start,
        duration=request.duration,
        target_width=width,
        target_height=height,
        denoise=request.denoise,
        motion_blur=request.motion_blur,
        traits=traits,
    )
    result = encode.encode_stream(
        writer.watch(chunks) if writer else chunks,
        _encode_options(request),
        sample_tiles=sample_tiles,
        epoch_samples=epoch_samples,
        total_frames=total,
        on_render=writer.write if writer else None,
    )
    if writer:
        writer.close()
    return result


def _audio_rate(request: BakeRequest) -> float:
    if request.audio_rate_hz is not None:
        return request.audio_rate_hz
    return quality.audio_hz_for(request.duration / quality.SECONDS_PER_MINUTE)


def _seek_frames(request: BakeRequest) -> int:
    return round(request.seek_every * float(frames.VBLANK_FPS))


def _landings(request: BakeRequest, result: encode.EncodeResult) -> list[int]:
    return restarts.landings(
        result.stream.keyframes().tolist(),
        every=_seek_frames(request),
        frames=result.stats.frames,
    )


def _bake_voice(
    request: BakeRequest, baked: Path, rate_hz: float, landings: list[int]
) -> soundtrack.Voice:
    if not request.audio:
        return soundtrack.SILENCE
    return soundtrack.bake_voice(
        source=request.source,
        start=request.start,
        duration=request.duration,
        rate_hz=rate_hz,
        baked=baked,
        build_dir=request.build_dir,
        conditioning=request.audio_conditioning,
        landings=landings,
    )


def _write_cart_data(request: BakeRequest, result: encode.EncodeResult) -> CartData:
    baked = request.build_dir / "baked"
    baked.mkdir(parents=True, exist_ok=True)
    spoken = blobs.subtitles_for(
        source=request.source,
        explicit=request.subtitles,
        start=request.start,
        duration=request.duration,
    )
    artifacts = blobs.write_payload(blobs.cart_payload(baked, result, spoken))
    rate_hz = _audio_rate(request)
    voice = _bake_voice(request, baked, rate_hz, _landings(request, result))
    voiced = artifacts if voice.path is None else {**artifacts, "voice": voice.path}
    settings = codegen.SourceSettings(
        tier_name=self_tier_name(request),
        chroma_weight=request.chroma_weight,
        frame_hold=request.frame_hold,
        audio_pages=voice.pages,
        audio_hz=rate_hz,
        seek_frames=_seek_frames(request),
        subtitle_count=spoken.count,
        fix_tiles=len(fixtiles.GLYPH_ORDER) + len(spoken.tiles) // fixtiles.TILE_BYTES,
        rows=request.rows,
        cols=request.cols,
    )
    asm, header = codegen.write_sources(request.build_dir, voiced, result, settings)
    return CartData({**voiced, "asm": asm, "header": header}, voice, spoken)


def run(request: BakeRequest) -> BakeOutcome:
    traits = traits_of(request.source, start=request.start, duration=request.duration)
    result = _encode(request, traits)
    data = _write_cart_data(request, result)
    stubs = codegen.write_stream_banks(
        request.build_dir, data.artifacts["stream"], result.stream.bank_count()
    )
    banks = {f"stream_bank{bank}": stub for bank, stub in enumerate(stubs)}
    previewed = {} if request.preview is None else {"preview": request.preview}
    if request.preview is not None:
        soundtrack.add_to_preview(request.preview, data.voice)
    return BakeOutcome(
        request=request,
        result=result,
        build_dir=request.build_dir,
        artifacts={**data.artifacts, **banks, **previewed},
        traits=traits,
        sidecar=blobs.sidecar_of(request.source, request.subtitles),
        split_cues=data.spoken.split,
    )


def _overran(report: dict[str, object]) -> bool:
    return (
        bool(report.get("dictionary_full"))
        or bool(report.get("budget_exceeded"))
        or bool(report.get("truncated"))
    )


def _announce_silence(source: Path, *, silent: bool) -> None:
    if not silent and source.is_file() and not ffmpeg.has_audio(source):
        print(
            f"{source} carries no audio track, so the cartridge will be silent. "
            "Nothing is wrong with the video; there is simply no soundtrack to encode.",
            file=sys.stderr,
        )


def _audio_rate_for(args: argparse.Namespace) -> float:
    if args.audio_rate is not None:
        return float(args.audio_rate)
    return quality.audio_hz_for(args.duration / quality.SECONDS_PER_MINUTE)


def _tier_knobs(args: argparse.Namespace, tier: quality.Tier | None, frame_hold: int) -> TierKnobs:
    return {
        "frame_hold": frame_hold,
        "audio_rate_hz": _audio_rate_for(args),
        "denoise": bakeargs.pick(args.denoise, tier.denoise if tier else None, 0.0),
        "chroma_weight": bakeargs.pick(args.chroma_weight, None, DEFAULT_CHROMA_WEIGHT),
        "quality": tier.name if tier is not None else args.quality,
        "tile_budget": bakeargs.pick(args.tile_budget, None, 0),
        "tolerance": bakeargs.pick(
            args.tolerance, tier.tolerance if tier else None, bakeargs.DEFAULT_TOLERANCE
        ),
        "candidates": bakeargs.pick(
            args.candidates, tier.candidates if tier else None, bakeargs.DEFAULT_CANDIDATES
        ),
    }


def _film_from(args: argparse.Namespace) -> BakeRequest:
    return BakeRequest(
        source=args.source,
        start=args.start,
        duration=args.duration,
        build_dir=args.build_dir,
        subtitles=args.subtitles,
        audio=not args.silent,
        audio_conditioning=bakeargs.audio_conditioning_from(args),
        seek_every=args.seek_every,
        motion_blur=args.motion_blur,
        motion_masking=args.motion_masking,
        dither=args.dither,
        stop_when_over_budget=args.stop_when_over_budget,
        open_ended=True,
        rows=args.rows,
        cols=args.columns,
        preview=args.preview,
        seed=args.seed,
    )


def _request_from(
    args: argparse.Namespace, measured: bakeargs.Measured, knobs: TierKnobs
) -> BakeRequest:
    return replace(
        _film_from(args),
        scene_cut_floor=measured.scene_cut_floor,
        palette_epoch_seconds=measured.palette_epoch_seconds,
        max_tiles=args.max_tiles,
        palette_count=bakeargs.palettes_for(args),
        base_bank=args.base_bank,
        keyframe_interval=args.keyframe_interval,
        scene_cut_ratio=args.scene_cut_ratio,
        allow_flip=args.flip,
        sample_stride=measured.sample_stride,
        **knobs,
    )


def _refusal(args: argparse.Namespace, report: dict[str, object]) -> str:
    return (
        f"the dictionary ran out at tier '{args.quality}': "
        f"{report['tile_count']} tiles with the film unfinished. "
        "Everything past that point stops tracking the source. "
        "Choose a cheaper tier, or run the cartridge tool with "
        "--quality search to measure one."
    )


def _announce(outcome: BakeOutcome) -> None:
    asked = frames.frame_count(seconds=outcome.request.duration)
    if asked - outcome.result.stats.frames > frames.MAX_SHORTFALL:
        reached = outcome.request.start + outcome.seconds
        print(
            f"the picture ends at {reached:.1f} s, so this bakes {outcome.seconds:.1f} seconds",
            file=sys.stderr,
        )
    said = asked_for.announcements(
        outcome.traits, sidecar=outcome.sidecar, split_cues=outcome.split_cues
    )
    for line in said:
        print(line, file=sys.stderr)


def _finish(args: argparse.Namespace, outcome: BakeOutcome) -> Settled:
    report = outcome.report()
    wrote = [] if args.preview is None else [args.preview]
    if args.report_json is not None:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(report, indent=2))
        wrote.append(args.report_json)
    if _overran(report):
        print(_refusal(args, report), file=sys.stderr)
        return Settled(OVERRAN, outcome)
    _announce(outcome)
    if args.bundle is not None:
        wrote.append(write_movie_bundle(args.bundle, outcome).root)
    return Settled(Exit.DONE, outcome, tuple(wrote))


def run_from(argv: list[str]) -> Settled:
    args = bakeargs.parse_args(argv)
    asked_for.check_files(args.source, args.subtitles)
    span = bakeargs.resolve_span(args)
    if span.note is not None:
        print(span.note, file=sys.stderr)
    args.duration = span.seconds
    _announce_silence(args.source, silent=args.silent)
    tier = bakeargs.resolve_quality(args)
    frame_hold = bakeargs.resolve_frame_hold(args, tier)
    measured = bakeargs.measured_settings(args)
    try:
        outcome = run(_request_from(args, measured, _tier_knobs(args, tier, frame_hold)))
    except stream_mod.StreamTooLongError as error:
        print(error, file=sys.stderr)
        return Settled(OVERRAN)
    return _finish(args, outcome)


def main(argv: list[str] | None = None) -> int:
    try:
        settled = run_from(sys.argv[1:] if argv is None else argv)
    except asked_for.BadRequestError as error:
        print(error, file=sys.stderr)
        return Exit.BAD_REQUEST
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"a tool failed: {error}", file=sys.stderr)
        return Exit.TOOL_FAILED
    if settled.outcome is not None and settled.status == Exit.DONE:
        asked_for.say(asked_for.summary(facts(settled.outcome, settled.wrote)))
    return settled.status


if __name__ == "__main__":
    raise SystemExit(main())
