from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from fmvcore import arguments, request
from fmvcore.exits import Exit

from neogeomedia import (
    bake,
    denoise,
    flags,
    frames,
    probe,
    quality,
    shortfall,
    tiercache,
)
from neogeomedia.encodeoptions import EncodeOptions
from neogeomedia.outcome import facts

BUILD_SCRIPT = Path(__file__).resolve().parents[2] / "toolchain" / "build-in-docker.sh"
CARTRIDGE_NAME = "neogeomedia.neo"
ARCHIVE_NAME = "neogeomedia.zip"
STDERR_FD = 2
NO_TIER_FITS = Exit.DOES_NOT_FIT
CONDITIONING = (
    "--audio-remove-dc",
    "--audio-compress",
    "--audio-normalize",
    "--audio-soft-clip",
)


def _sound_argv(args: argparse.Namespace) -> list[str]:
    silent = ["--silent"] if args.silent else []
    return [*silent, *(CONDITIONING if args.condition == flags.ON else ())]


def _picture_argv(args: argparse.Namespace) -> list[str]:
    chosen = {"--rows": args.rows, "--columns": args.columns, "--frame-hold": args.hold}
    if args.max_banks is not None:
        chosen = {**chosen, "--max-tiles": flags.most_tiles(args)}
    if args.base_bank is not None:
        count = flags.palette_count(args)
        chosen = {**chosen, "--base-bank": args.base_bank, "--palette-count": count}
    given = [[name, str(value)] for name, value in chosen.items() if value is not None]
    return [part for pair in given for part in pair]


def bake_argv(args: argparse.Namespace) -> list[str]:
    argv = [
        "--source",
        str(args.source),
        "--quality",
        str(args.quality),
        "--start",
        str(float(args.start)),
        "--build-dir",
        str(args.build_dir),
        "--dither",
        str(float(args.dither)),
        "--seek-every",
        str(float(args.seek_every)),
    ]
    if args.duration is not None:
        argv += ["--duration", str(float(args.duration))]
    if args.subtitles is not None:
        argv += ["--subtitles", str(args.subtitles)]
    if args.denoise != arguments.AUTO:
        argv += ["--denoise", str(args.denoise)]
    return [*argv, *_picture_argv(args), *_sound_argv(args)]


def _settle_denoise(args: argparse.Namespace) -> None:
    window = min(denoise.WINDOW_SECONDS, args.seconds)
    whole = EncodeOptions()
    scores = denoise.measure(
        args.source,
        quality.tier_by_name(args.quality),
        start=args.start + (args.seconds - window) / 2.0,
        window=window,
        hold=args.hold,
        base=replace(
            whole,
            dither=float(args.dither),
            rows=args.rows or whole.rows,
            cols=args.columns or whole.cols,
        ),
    )
    chosen = denoise.choose(scores)
    measured = ", ".join(f"{score.strength:g}: {score.error:.5f}" for score in scores)
    print(f"denoise {chosen.strength:g}, blurred error by strength {measured}", file=sys.stderr)
    args.denoise = str(chosen.strength)


def _read_reading(tier: quality.Tier, report: Path, status: int) -> probe.Reading:
    if not report.is_file():
        return probe.Reading(tier=tier, tiles=quality.CROM_TILES, capped=True)
    data = json.loads(report.read_text())
    capped = (
        status != 0
        or bool(data["dictionary_full"])
        or bool(data["budget_exceeded"])
        or bool(data.get("truncated"))
    )
    return probe.Reading(
        tier=tier,
        tiles=int(data["tile_count"]),
        capped=capped,
        exhausted=bool(data.get("rate_control_exhausted")),
    )


def _probe_bake(args: argparse.Namespace, scratch: Path, tier: quality.Tier) -> probe.Reading:
    print(f"measuring {tier.name}", file=sys.stderr)
    report = scratch / f"{tier.name}.json"
    argv = [*bake_argv(args), "--report-json", str(report), "--stop-when-over-budget"]
    argv[argv.index("--quality") + 1] = tier.name
    argv[argv.index("--build-dir") + 1] = str(scratch / tier.name)
    return _read_reading(tier, report, bake.run_from(argv).status)


def _say_how_it_settled(outcome: probe.Outcome) -> None:
    if outcome.too_expensive:
        print(f"overran: {', '.join(outcome.too_expensive)}", file=sys.stderr)
    if outcome.baked:
        print(f"baked {len(outcome.baked)} rung(s) to settle it", file=sys.stderr)
    else:
        print("settled entirely from remembered measurements", file=sys.stderr)


def _window(args: argparse.Namespace) -> tiercache.Params:
    return tiercache.Params(
        start=float(args.start),
        duration=args.seconds,
        denoise=0.0,
        frame_hold=1,
        dither=float(args.dither),
        asked_hold=args.hold,
        rows=args.rows,
        columns=args.columns,
        max_banks=args.max_banks,
        base_bank=args.base_bank,
    )


def _measured_tier(args: argparse.Namespace) -> quality.Tier | None:
    store = args.cache or tiercache.default_store()
    params = _window(args)
    key = tiercache.key_for(args.source, params)
    tiercache.describe(store, key, source=args.source, params=params)
    known = tiercache.recall(store, key)
    if known:
        print(f"{len(known)} tier cost(s) already measured for this source", file=sys.stderr)
    scratch = _scratch(args, "probe")
    outcome = probe.search(
        measure=lambda tier: _probe_bake(args, scratch, tier),
        minutes=args.seconds / quality.SECONDS_PER_MINUTE,
        budget=flags.most_tiles(args),
        known=known,
        source_fps=args.source_fps,
        vblank_fps=float(frames.VBLANK_FPS),
    )
    for name, rate in outcome.rates.items():
        tiercache.remember(store, key, name, rate)
    if outcome.tier is not None:
        tiercache.describe(store, key, source=args.source, params=params, chosen=outcome.tier.name)
    _say_how_it_settled(outcome)
    return outcome.tier


def _scratch(args: argparse.Namespace, kind: str) -> Path:
    return Path(args.build_dir.parent / f"{args.build_dir.name}-{kind}")


def _report_path(args: argparse.Namespace) -> Path:
    return Path(args.report or args.build_dir / flags.REPORT_NAME)


def _outputs(args: argparse.Namespace) -> list[str]:
    bundled = [] if args.bundle is None else ["--bundle", str(args.bundle)]
    shown = [] if args.preview is None else ["--preview", str(args.preview)]
    return ["--report-json", str(_report_path(args)), *bundled, *shown]


def _reach(args: argparse.Namespace, tier: quality.Tier) -> Path:
    scratch = _scratch(args, "reach")
    report = scratch / f"{tier.name}.json"
    report.unlink(missing_ok=True)
    _probe_bake(args, scratch, tier)
    return report


def _seconds_held(report: Path) -> float:
    return float(json.loads(report.read_text())["frames"]) / float(frames.VBLANK_FPS)


def _cheapest(rungs: list[quality.Tier]) -> quality.Tier:
    return min(rungs or quality.LADDER, key=lambda tier: tier.relative_cost)


def _suggest_duration(args: argparse.Namespace, tier: quality.Tier) -> None:
    seconds = _seconds_held(_reach(args, tier))
    cheapest = tier == _cheapest(list(quality.LADDER))
    advice = shortfall.shortfall(seconds=seconds, rung=tier.name, cheapest=cheapest)
    print(advice, file=sys.stderr)


def _refuse_search(args: argparse.Namespace) -> int:
    tier = _cheapest(probe.candidates(args.source_fps, float(frames.VBLANK_FPS)))
    measured = _reach(args, tier)
    if not measured.is_file():
        print("this source fits no tier", file=sys.stderr)
        return NO_TIER_FITS
    _report_path(args).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(measured, _report_path(args))
    advice = shortfall.shortfall(seconds=_seconds_held(measured), rung=tier.name, cheapest=True)
    print(f"this source fits no tier; {advice}", file=sys.stderr)
    return NO_TIER_FITS


def _settle_quality(args: argparse.Namespace) -> int | None:
    if args.quality == "search":
        tier = _measured_tier(args)
        if tier is None:
            return _refuse_search(args)
        print(f"measured choice: {tier.name}", file=sys.stderr)
        args.quality = tier.name
    if args.denoise == arguments.AUTO:
        _settle_denoise(args)
    return None


def _build_cartridge(args: argparse.Namespace) -> tuple[Path, ...]:
    print("building the cartridge", file=sys.stderr)
    environment = dict(os.environ, BUILD=str(args.build_dir))
    subprocess.run(["bash", str(BUILD_SCRIPT)], env=environment, stdout=STDERR_FD, check=True)
    cartridge = request.output_path(
        args.output, build_dir=args.build_dir, source=args.source, suffix=".neo"
    )
    cartridge.parent.mkdir(parents=True, exist_ok=True)
    built = {CARTRIDGE_NAME: cartridge, ARCHIVE_NAME: cartridge.with_suffix(".zip")}
    for name, target in built.items():
        shutil.move(args.build_dir / name, target)
    return tuple(built.values())


def _settle_request(args: argparse.Namespace) -> None:
    request.check_files(args.source, args.subtitles)
    info = request.probed(args.source)
    span = request.span_of(info.duration, start=args.start, duration=args.duration)
    if span.note is not None:
        print(span.note, file=sys.stderr)
        args.duration = None
    args.seconds, args.source_fps = span.seconds, float(info.fps)
    args.hold = flags.hold_for(args, args.source_fps)
    if args.quality != "search":
        _check_rung(args.quality)


def _check_rung(name: str) -> None:
    try:
        quality.tier_by_name(name)
    except ValueError as error:
        raise request.BadRequestError(str(error)) from error


def _run(args: argparse.Namespace) -> int:
    _settle_request(args)
    unsettled = _settle_quality(args)
    if unsettled is not None:
        return unsettled
    print(f"baking {args.source}", file=sys.stderr)
    settled = bake.run_from([*bake_argv(args), *_outputs(args)])
    if settled.outcome is None:
        return settled.status
    if settled.status != Exit.DONE:
        _suggest_duration(args, quality.tier_by_name(args.quality))
        return settled.status
    built = () if args.bake_only else _build_cartridge(args)
    request.say(request.summary(facts(settled.outcome, (*settled.wrote, *built))))
    return Exit.DONE


def main(argv: list[str] | None = None) -> int:
    args = flags.build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    try:
        return _run(args)
    except request.BadRequestError as error:
        print(error, file=sys.stderr)
        return Exit.BAD_REQUEST
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"a tool failed: {error}", file=sys.stderr)
        return Exit.TOOL_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
