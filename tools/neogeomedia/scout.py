from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from fmvcore import arguments, request, scout
from fmvcore.exits import Exit

from neogeomedia import bakeargs, denoise, flags, limits, quality
from neogeomedia.encodeoptions import EncodeOptions


@dataclass(frozen=True, slots=True)
class Sampler:
    source: Path
    tier: quality.Tier
    seconds: float
    strength: float
    options: EncodeOptions

    def probe(self, start: float) -> scout.Probe:
        (score,) = denoise.measure(
            self.source,
            self.tier,
            start=start,
            window=self.seconds,
            candidates=(self.strength,),
            base=self.options,
        )
        return scout.Probe(start, score.error, score.tiles / self.seconds)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="neogeomedia.scout",
        description="Find the windows of a film that cost the least and look the best.",
    )
    parser.add_argument("source", type=Path)
    scout.add_flags(parser)
    parser.add_argument(
        "--quality",
        choices=[tier.name for tier in quality.LADDER],
        default=quality.REFERENCE_TIER,
        help=f"the rung each sample bakes at. Default: {quality.REFERENCE_TIER}",
    )
    parser.add_argument(
        "--dither",
        type=arguments.number(low=0.0, high=limits.MAX_DITHER, name="--dither"),
        default=limits.DEFAULT_DITHER,
        help=bakeargs.DITHER_HELP,
    )
    parser.add_argument(
        "--denoise",
        type=arguments.number(low=0.0, high=limits.MAX_DENOISE, name="--denoise"),
        default=0.0,
        help="the denoise strength each sample bakes with. Default: 0",
    )
    bakeargs.add_size_args(parser, rows=EncodeOptions().rows, cols=EncodeOptions().cols)
    flags.add_max_banks(parser)
    return parser


def _look(args: argparse.Namespace) -> list[str]:
    request.check_files(args.source)
    end = min(args.end or limits.MAX_SOURCE_SECONDS, request.probed(args.source).duration)
    options = EncodeOptions(dither=args.dither, rows=args.rows, cols=args.columns)
    tier = quality.tier_by_name(args.quality)
    sampler = Sampler(args.source, tier, args.probe, args.denoise, options)
    probes = scout.scan(
        sampler.probe, begin=args.begin, end=end, span=args.probe, stride=args.stride
    )
    if not probes:
        msg = "no sample fits inside the film; lower --probe or --stride"
        raise request.BadRequestError(msg)
    room = scout.Room("MiB", flags.TILES_PER_BANK, flags.most_tiles(args) / flags.TILES_PER_BANK)
    ranked = scout.rank(
        probes, room, begin=args.begin, end=end, duration=args.duration, stride=args.stride
    )
    if not ranked:
        msg = "no window of that length fits inside the film; lower --duration"
        raise request.BadRequestError(msg)
    return scout.report(ranked, room, top=args.top)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    try:
        request.say(_look(args))
    except request.BadRequestError as error:
        print(error, file=sys.stderr)
        return Exit.BAD_REQUEST
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"a tool failed: {error}", file=sys.stderr)
        return Exit.TOOL_FAILED
    return Exit.DONE


if __name__ == "__main__":
    raise SystemExit(main())
