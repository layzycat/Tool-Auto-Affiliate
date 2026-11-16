import subprocess

from affvid.media import FFMPEG, probe_duration, probe_size


def test_probe_size_and_duration(tmp_path):
    out = tmp_path / "v.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=red:s=320x240:d=2",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    assert probe_size(out) == (320, 240)
    assert abs(probe_duration(out) - 2.0) < 0.1
