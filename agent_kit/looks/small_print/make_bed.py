"""Make small_print's music bed once: a warm, unhurried storytelling underscore (soft pads and piano in F major / D minor,
a light pluck pulse later on), reusing city_lens's synth voices with its own chords and tempo. No download, no licence.

    python3 agent_kit/looks/small_print/make_bed.py            -> agent_kit/looks/small_print/sound/bed.opus
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("cl_bed", Path(__file__).resolve().parent.parent / "city_lens" / "make_bed.py")
cl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl)
cl.BPM = 76
cl.BEAT = 60 / cl.BPM
cl.BAR = 4 * cl.BEAT
# Fmaj9 - Dm7 - Bbmaj7 - C6sus: warm, a little wistful
cl.CHORDS = [[53, 57, 60, 64, 67], [50, 53, 57, 60, 64], [46, 53, 57, 62, 65], [48, 55, 57, 62, 65]]
cl.ROOTS = [41, 38, 46, 36]
cl.SECTIONS = ["pad+keys", "pad+keys", "pad+keys+pulse", "pad+keys+pulse", "pad+keys", "pad+keys+pulse", "pad+keys", "pad"]

if __name__ == "__main__":
    print(cl.main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "sound" / "bed.opus"))
