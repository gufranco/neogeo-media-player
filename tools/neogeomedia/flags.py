from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import Final

from fmvcore import arguments

from neogeomedia import bakeargs, frames, limits, palettes, quality, tiercache

ON: Final = "on"
OFF: Final = "off"
MOST_BANKS: Final = 128
TILES_PER_BANK: Final = quality.CROM_TILES // MOST_BANKS
LOWEST_BASE_BANK: Final = 2
BANKS_OF_TWO_EPOCHS: Final = 2
HIGHEST_BASE_BANK: Final = palettes.CRAM_BANKS - bakeargs.BACKDROP_BANKS - BANKS_OF_TWO_EPOCHS
REPORT_NAME: Final = "report.json"
PREVIEW_HELP: Final = (
    "a .mp4 or .mkv of every frame the console draws, with its sound, or a .png for four frames"
)
FPS_HELP: Final = (
    "pictures a second, or auto to let the quality rung decide. A film slower than this keeps "
    "every picture it has. Default: auto"
)
CONDITION_HELP: Final = (
    "on removes a DC offset, compresses, normalizes and soft-clips the soundtrack before it is "
    "encoded. Default: off"
)


def _seconds(name: str, *, low: float) -> Callable[[str], float]:
    return arguments.number(low=low, high=limits.MAX_SOURCE_SECONDS, name=name)


def _add_film_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("source", type=Path, help="the video file to put on the cartridge")
    parser.add_argument(
        "--start",
        type=_seconds("--start", low=0.0),
        default=0.0,
        help="seconds to skip at the front. Default: 0",
    )
    parser.add_argument(
        "--duration",
        type=_seconds("--duration", low=limits.MIN_SECONDS),
        default=None,
        help="seconds to take. Default: to the film's end",
    )
    parser.add_argument(
        "--subtitles",
        type=Path,
        default=None,
        help="a SubRip .srt file. Default: one with the film's name beside it",
    )
    parser.add_argument(
        "--seek-every",
        type=_seconds("--seek-every", low=limits.MIN_SECONDS),
        default=limits.SEEK_EVERY_SECONDS,
        help=bakeargs.SEEK_EVERY_HELP,
    )


def _add_picture_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--quality",
        default="search",
        help="a rung such as q17, or search to settle it by baking. Default: search",
    )
    parser.add_argument(
        "--fps",
        type=arguments.number_or_auto(
            low=limits.MIN_TARGET_FPS, high=float(frames.VBLANK_FPS), name="--fps"
        ),
        default=arguments.AUTO,
        help=FPS_HELP,
    )
    bakeargs.add_size_args(parser, rows=None, cols=None)
    parser.add_argument(
        "--dither",
        type=arguments.number(low=0.0, high=limits.MAX_DITHER, name="--dither"),
        default=limits.DEFAULT_DITHER,
        help=bakeargs.DITHER_HELP,
    )
    parser.add_argument(
        "--denoise",
        type=arguments.number_or_auto(low=0.0, high=limits.MAX_DENOISE, name="--denoise"),
        default=arguments.AUTO,
        help="a strength, or auto to measure it on the film. Default: auto",
    )


def _add_sound_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--silent", action="store_true", help=bakeargs.SILENT_HELP)
    parser.add_argument("--condition", choices=(ON, OFF), default=OFF, help=CONDITION_HELP)


def add_max_banks(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--max-banks",
        type=arguments.count(low=1, high=MOST_BANKS, name="--max-banks"),
        default=None,
        help=f"MiB of character ROM the film may take. Default: {MOST_BANKS}, all of it",
    )


def _add_room_flags(parser: argparse.ArgumentParser) -> None:
    add_max_banks(parser)
    parser.add_argument(
        "--base-bank",
        type=arguments.count(low=LOWEST_BASE_BANK, high=HIGHEST_BASE_BANK, name="--base-bank"),
        default=None,
        help=f"the first palette bank the film uses. Default: {bakeargs.DEFAULT_BASE_BANK}",
    )


def _add_output_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--build-dir", type=Path, default=Path("build"))
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="the cartridge to write. Default: the film's name, .neo, in --build-dir",
    )
    parser.add_argument(
        "--cache",
        "--tier-cache",
        type=Path,
        default=None,
        help=f"where measured costs are kept. Default: {tiercache.STORE_NAME}",
    )
    parser.add_argument(
        "--bake-only", action="store_true", help="stop after the bake, before the ROM build"
    )
    parser.add_argument("--bundle", type=Path, default=None, help=bakeargs.BUNDLE_HELP)
    parser.add_argument("--preview", type=Path, default=None, help=PREVIEW_HELP)
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help=f"where the figures go as JSON. Default: {REPORT_NAME} in --build-dir",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="neogeomedia",
        description="Bake a movie and build the cartridge that plays it.",
    )
    _add_film_flags(parser)
    _add_picture_flags(parser)
    _add_sound_flags(parser)
    _add_room_flags(parser)
    _add_output_flags(parser)
    return parser


def hold_for(args: argparse.Namespace, source_fps: float) -> int | None:
    if args.fps == arguments.AUTO:
        return None
    hold = frames.hold_for_target_fps(float(args.fps))
    return hold if frames.source_frames_kept(hold, source_fps) < 1.0 else 1


def most_tiles(args: argparse.Namespace) -> int:
    return quality.CROM_TILES if args.max_banks is None else args.max_banks * TILES_PER_BANK


def palette_count(args: argparse.Namespace) -> int:
    base = bakeargs.DEFAULT_BASE_BANK if args.base_bank is None else args.base_bank
    return min(bakeargs.DEFAULT_PALETTE_COUNT, palettes.CRAM_BANKS - base)
