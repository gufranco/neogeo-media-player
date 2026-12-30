from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from fmvcore import ffmpeg

from neogeomedia import cartridge

NAME: Final = "demo.gif"
GIF_FPS: Final = 25
EXACT_PIXELS: Final = (
    f"fps={GIF_FPS},split[shown][counted];[counted]palettegen=stats_mode=full[palette];"
    "[shown][palette]paletteuse=dither=none"
)


def bake(args: argparse.Namespace, flags: Sequence[str], scratch: Path) -> Path:
    shown = scratch / "demo.mkv"
    window = ["--start", str(args.start), "--duration", str(args.duration)]
    kept = ["--cache", str(scratch / "tiers.json"), "--build-dir", str(scratch / "build")]
    status = cartridge.main(
        [str(args.source), *window, *kept, *flags, "--bake-only", "--preview", str(shown)]
    )
    if status != 0:
        msg = f"the bake of {args.source} failed with status {status}"
        raise RuntimeError(msg)
    return shown


def write_gif(shown: Path, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [ffmpeg.require_tool("ffmpeg"), "-v", "error", "-y", "-i", str(shown)]
    subprocess.run([*command, "-an", "-lavfi", EXACT_PIXELS, "-loop", "0", str(path)], check=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="make_demos", epilog="Any other flag is passed to the bake unchanged."
    )
    parser.add_argument("source", type=Path)
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--duration", type=float, required=True)
    parser.add_argument("--out", type=Path, default=Path("readme"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args, flags = build_parser().parse_known_args(argv)
    path = args.out / NAME
    with tempfile.TemporaryDirectory() as scratch:
        write_gif(bake(args, flags, Path(scratch)), path)
    print(f"{path}: {args.duration:g} seconds at {GIF_FPS} pictures a second")
    return 0


if __name__ == "__main__":
    sys.exit(main())
