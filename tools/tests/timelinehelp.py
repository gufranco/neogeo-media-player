from __future__ import annotations

import ctypes
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "src" / "fmv" / "timeline.c"


def built_timeline(folder: Path) -> ctypes.CDLL:
    compiler = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if compiler is None:
        pytest.skip("no host C compiler")
    library = folder / "libtimeline.so"
    flags = ["-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC"]
    subprocess.run([compiler, *flags, str(SOURCE), "-o", str(library)], check=True)
    loaded = ctypes.CDLL(str(library))
    loaded.timeline_clamp_frame.restype = ctypes.c_uint32
    loaded.timeline_keyframe_at_or_before.restype = ctypes.c_uint32
    loaded.timeline_subtitle_at.restype = ctypes.c_uint16
    loaded.timeline_seconds_to_frames.restype = ctypes.c_uint32
    loaded.timeline_frame_to_seconds.restype = ctypes.c_uint32
    loaded.timeline_audio_page.restype = ctypes.c_uint16
    loaded.timeline_bar_fill.restype = ctypes.c_uint16
    return loaded


def keyframe_table(frames):
    array = (ctypes.c_uint32 * len(frames))(*frames)
    return array, len(frames)
