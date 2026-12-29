from __future__ import annotations

import subprocess

import numpy as np
import pytest
from fmvcore import stages
from fmvcore.traits import Traits

from neogeomedia import frames

DENOISER = "hqdn3d=4:3:6:4.5"
RATE = "fps=15625/264"


def position(chain: list[str], prefix: str) -> int:
    return next(index for index, stage in enumerate(chain) if stage.startswith(prefix))


def traits(**known) -> Traits:
    plain = {"bars": None, "interlaced": False, "pixel_aspect": 1.0, "matrix": ()}
    return Traits(**{**plain, **known})


class TestFilterChain:
    def test_the_chain_fills_the_screen_then_resamples_then_asks_for_rgb(self):
        # Arrange
        filled = stages.filled(320, 224, scaler="lanczos", shape=frames.PIXEL_ASPECT)

        # Act
        chain = frames.build_stages()

        # Assert
        assert chain == [*filled, RATE, *stages.to_rgb()]

    def test_a_source_with_tall_pixels_is_cropped_by_what_a_viewer_sees(self):
        # Arrange
        shape = frames.PIXEL_ASPECT / 1.5

        # Act
        chain = frames.build_stages(traits=traits(pixel_aspect=1.5))

        # Assert
        assert chain[:2] == stages.filled(320, 224, scaler="lanczos", shape=shape)[:2]

    def test_an_interlaced_source_is_deinterlaced_before_it_is_scaled(self):
        # Arrange
        source = traits(interlaced=True)

        # Act
        chain = frames.build_stages(traits=source)

        # Assert
        assert chain[0] == stages.DEINTERLACE
        assert position(chain, "bwdif") < position(chain, "scale")


class TestDenoise:
    def test_the_chain_has_no_denoiser_by_default(self):
        # Arrange
        strength = 0.0

        # Act
        chain = frames.build_stages(denoise=strength)

        # Assert
        assert not any(stage.startswith("hqdn3d") for stage in chain)

    def test_the_denoiser_runs_after_the_downscale_and_before_the_resample(self):
        # Arrange
        strength = 1.0

        # Act
        chain = frames.build_stages(denoise=strength)

        # Assert
        assert position(chain, "scale") < chain.index(DENOISER) < chain.index(RATE)

    def test_a_denoised_picture_has_its_black_settled_last(self):
        # Arrange
        strength = 1.0

        # Act
        chain = frames.build_stages(denoise=strength)

        # Assert
        assert chain[-1] == stages.settled_black()

    @pytest.mark.parametrize(
        ("strength", "expected"),
        [(1.0, DENOISER), (2.0, "hqdn3d=8:6:12:9")],
        ids=["unit strength", "double strength"],
    )
    def test_strength_scales_every_term(self, strength, expected):
        # Arrange
        denoise = frames.Denoise()

        # Act
        rendered = denoise.scaled(strength).to_filter()

        # Assert
        assert rendered == expected


class TestMotionBlur:
    @pytest.mark.parametrize("motion_blur", [0, 1], ids=["by default", "a single frame"])
    def test_no_blur_is_added_without_a_window(self, motion_blur):
        # Arrange
        plain = frames.build_stages()

        # Act
        chain = frames.build_stages(motion_blur=motion_blur)

        # Assert
        assert chain == plain

    def test_blur_averages_the_requested_frames_before_the_resample(self):
        # Arrange
        window = 3

        # Act
        chain = frames.build_stages(motion_blur=window)

        # Assert
        assert chain.index("tmix=frames=3") < chain.index(RATE)


@pytest.mark.ffmpeg
class TestTheColoursReadBack:
    def test_a_flat_colour_in_the_television_matrix_comes_back_as_itself(self, tmp_path):
        # Arrange
        film = tmp_path / "flat.mkv"
        source = "color=c=0xC04020:s=640x480:r=25:d=0.4"
        matrix = "scale=out_color_matrix=smpte170m:out_range=tv,format=yuv444p"
        tagged = ["-colorspace", "smpte170m", "-color_range", "tv", "-c:v", "ffv1"]
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, "-vf", matrix, *tagged, film],
            check=True,
        )

        # Act
        decoded = frames.decode(film, start=0.0, duration=0.2)

        # Assert
        assert np.abs(decoded.astype(int) - (0xC0, 0x40, 0x20)).max() <= 2
