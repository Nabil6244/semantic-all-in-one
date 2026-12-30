from reaction.render import bleeps, tidy_words

W = [["£1", 0.0, 0.3], [".55", 0.3, 0.8], ["fucking", 1.0, 1.4], ["ATP.", 2.0, 2.5], ["44", 3.0, 3.2], ["%", 3.2, 3.4]]


def test_numbers_joined_fixed_and_starred():
    assert [w[0] for w in tidy_words(W, {"atp": "80p"})] == ["£1.55", "f***", "80p.", "44%"]


def test_bleep_covers_the_swear_word_only():
    assert bleeps(W, 0.5, 4.0) == [(0.44, 1.02)]
    assert bleeps([["shop", 0, 1], ["Scunthorpe", 1, 2]], 0, 4) == []


def test_swear_in_the_last_seconds_is_muted(tmp_path):
    """The mute reached every swear except those in a clip's last 3 s (loudnorm's final block, 2026-12-26)."""
    import re
    import subprocess
    from reaction import render as R
    src = tmp_path / "c.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=270x480:r=30:d=6", "-f", "lavfi",
                    "-i", "sine=f=300:r=48000:d=6", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    seg = {"kind": "clip", "path": str(src), "start": 0, "end": 6, "_dur": 6, "_t": 0, "_words": [["fucking", 5.0, 5.4]]}
    out = R.render_segment(seg, 0, tmp_path, {"total": 6, "counter_on": False, "counter_label": ""})

    def level(t):
        e = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(t), "-t", "0.3", "-i", str(out), "-af",
                            "lowpass=f=400,lowpass=f=400,lowpass=f=400,volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
        return float(re.search(r"mean_volume: (-?[\d.]+)", e).group(1))
    assert level(4.5) - level(5.05) > 12
