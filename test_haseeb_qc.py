"""Automatic video check: planted faults are found at the right times; a clean video passes."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import haseeb_qc as qc


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


class QC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp())
        d = cls.d
        ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=8", "-f", "lavfi", "-i", "color=black:s=1920x1080:r=30:d=3",
           "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=19", "-filter_complex",
           "[2]trim=0:7,setpts=PTS-STARTPTS[m];[2]trim=7:7.04,setpts=PTS-STARTPTS,loop=360:1:0,setpts=N/30/TB[s];"
           "[0][1][s][m]concat=n=4:v=1:a=0,format=yuv420p[v]", "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", str(d / "v.mp4"))
        ff("-f", "lavfi", "-i", "sine=f=300:d=15", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-f", "lavfi", "-i", "sine=f=300:d=10",
           "-filter_complex", "[1]atrim=0:5[z];[0][z][2]concat=n=3:v=0:a=1,volume=4[a]", "-map", "[a]", str(d / "a.wav"))
        ff("-i", str(d / "v.mp4"), "-i", str(d / "a.wav"), "-c:v", "copy", "-c:a", "aac", "-shortest", str(d / "bad.mp4"))
        ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=30:d=30", "-f", "lavfi", "-i", "sine=f=300:d=30", "-af", "volume=4",
           "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-pix_fmt", "yuv420p", str(d / "good.mp4"))
        ff("-f", "lavfi", "-i", "sine=f=300:d=40", str(d / "long_voice.wav"))

    def test_planted_faults_found_with_times(self):
        bad = qc.check(str(self.d / "bad.mp4"), fps=30)
        text = "\n".join(bad)
        self.assertIn("black screen 0:08.0-0:11.0", text)
        self.assertIn("picture frozen/still 0:11.0-0:23.0", text)
        self.assertIn("silence 0:15.0-0:20.0", text)
        self.assertEqual(len(bad), 3, text)

    def test_clean_video_passes(self):
        self.assertEqual(qc.check(str(self.d / "good.mp4"), fps=30), [])

    def test_wrong_size_rate_and_cut_end(self):
        bad = "\n".join(qc.check(str(self.d / "good.mp4"), voice=str(self.d / "long_voice.wav"), size="3840x2160", fps=25))
        self.assertIn("size is 1920x1080", bad)
        self.assertIn("frame rate is 30.00", bad)
        self.assertIn("shorter than the voice", bad)


if __name__ == "__main__":
    unittest.main()
