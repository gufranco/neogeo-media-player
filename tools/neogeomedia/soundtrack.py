from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import condition, ffmpeg, sound, video

from neogeomedia import adpcmb, frames, restarts

V_ROM_MIN_BYTES: Final = 1 << 19
BYTE_MASK: Final = 0xFF
BYTE_BITS: Final = 8
VOICE_FILE: Final = "v2.bin"
NO_CONDITIONING: Final = condition.Conditioning()


@dataclass(frozen=True, slots=True)
class Voice:
    path: Path | None
    pages: Fraction
    encoded: adpcmb.EncodedAudio | None = None


SILENCE: Final = Voice(path=None, pages=Fraction(0))


def decode_audio(
    source: Path, start: float, duration: float, rate_hz: float
) -> npt.NDArray[np.int16]:
    if not ffmpeg.has_audio(source):
        return np.zeros(0, dtype=np.int16)
    exact = adpcmb.exact_rate(adpcmb.delta_n_for(rate_hz))
    heard = sound.decode(source, start=start, duration=duration, rate=exact)
    whole = np.rint(heard.astype(np.float64) * -adpcmb.SAMPLE_MIN)
    return np.clip(whole, adpcmb.SAMPLE_MIN, adpcmb.SAMPLE_MAX).astype(np.int16)


def audio_pages_per_frame(delta_n: int) -> Fraction:
    if delta_n <= 0:
        return Fraction(0)
    return adpcmb.exact_rate(delta_n) / (restarts.SAMPLES_PER_PAGE * frames.VBLANK_FPS)


def _register_pair(name: str, value: int) -> list[str]:
    return [
        f"    {name}_LO = 0x{value & BYTE_MASK:02x}",
        f"    {name}_HI = 0x{(value >> BYTE_BITS) & BYTE_MASK:02x}",
    ]


def write_audio_params(build_dir: Path, encoded: adpcmb.EncodedAudio) -> Path:
    generated = build_dir / "generated"
    generated.mkdir(parents=True, exist_ok=True)
    path = generated / "audio_params.s"
    lines = [
        *_register_pair("ADPCM_B_START", encoded.start_address),
        *_register_pair("ADPCM_B_END", encoded.end_address),
        *_register_pair("ADPCM_B_DELTA", encoded.delta_n),
        "",
    ]
    path.write_text("\n".join(lines))
    return path


def add_to_preview(preview: Path, voice: Voice) -> None:
    if voice.encoded is None or video.is_still(preview):
        return
    heard = adpcmb.decode(voice.encoded.payload, sample_count=voice.encoded.sample_count)
    video.add_sound(preview, heard, rate=round(adpcmb.rate_for(voice.encoded.delta_n)))


def bake_voice(
    *,
    source: Path,
    start: float,
    duration: float,
    rate_hz: float,
    baked: Path,
    build_dir: Path,
    conditioning: condition.Conditioning = NO_CONDITIONING,
    landings: Sequence[int] = (),
) -> Voice:
    samples = decode_audio(source, start, duration, rate_hz)
    if not samples.size:
        return SILENCE
    samples = condition.condition_int16(samples, rate_hz=rate_hz, settings=conditioning)
    pages = audio_pages_per_frame(adpcmb.delta_n_for(rate_hz))
    fresh = restarts.restart_samples(
        samples,
        required=[restarts.page_at(frame, pages) for frame in landings],
        rate_hz=rate_hz,
    )
    encoded = adpcmb.encode(samples, rate_hz=rate_hz, restarts=fresh)
    voice = adpcmb.build_rom(encoded, pad_to=max(V_ROM_MIN_BYTES, len(encoded.payload)))
    path = baked / VOICE_FILE
    path.write_bytes(voice)
    write_audio_params(build_dir, encoded)
    return Voice(path=path, pages=pages, encoded=encoded)
