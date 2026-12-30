from __future__ import annotations

import subprocess

import pytest

from tests.bakehelp import SYNTHETIC_FILM
from tests.scripthelp import load_script

pytestmark = pytest.mark.ffmpeg

make_demos = load_script("make_demos")
QUICK = ["--quality", "q17", "--dither", "0", "--denoise", "0"]


def stream_of(path):
    fields = "stream=codec_name,width,height,r_frame_rate"
    command = ["ffprobe", "-v", "error", "-show_entries", fields, "-of", "csv=p=0", str(path)]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


class TestTheDemo:
    def test_one_command_writes_the_readme_animation(self, tmp_path, capsys):
        # Arrange
        argv = [str(SYNTHETIC_FILM), "--duration", "0.4", "--out", str(tmp_path / "readme"), *QUICK]

        # Act
        code = make_demos.main(argv)

        # Assert
        demo = tmp_path / "readme" / "demo.gif"
        assert code == 0
        assert stream_of(demo) == "gif,320,224,25/1"
        assert f"{demo}: 0.4 seconds at 25 pictures a second" in capsys.readouterr().out

    def test_a_bake_that_fails_writes_nothing(self, tmp_path):
        # Arrange
        argv = [str(tmp_path / "absent.mp4"), "--duration", "1", "--out", str(tmp_path / "readme")]

        # Act
        with pytest.raises(RuntimeError) as refused:
            make_demos.main(argv)

        # Assert
        assert "failed with status 2" in str(refused.value)
        assert not (tmp_path / "readme").exists()
