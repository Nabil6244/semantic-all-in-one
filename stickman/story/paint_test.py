"""Flow pictures for the 15 s What If Story comparison (pictures only). Finished pictures are kept, so a second run paints only
what is missing.  python3 stickman/story/paint_test.py"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from toontales import runner as tt  # noqa: E402

OUT = ROOT / "out" / "whatif_story" / "flow"
STYLE = ("Flat 2D vector cartoon frame from an animated web series, clean simple shapes, thin dark navy outlines, flat colours with one soft "
         "shadow tone, muted slightly cool palette, widescreen 16:9")
NOTEXT = "No text, no letters, no logos, no watermark"
EMPTY = f"Empty background with no people and no characters. {NOTEXT}"
HERO = ("the hero from the reference picture: a teenager with a perfectly round sky-blue ball head, big white oval eyes with small black pupils, "
        "no nose, one tuft of dark navy hair on top, a red hoodie with white strings, thin dark navy trousers")
KIDS = ("other students with the same simple perfectly round ball heads in coral, mint, lavender and yellow, big white oval eyes, no noses, "
        "plain coloured shirts")
GENERAL = ("the general from the reference picture: a round olive-green ball head, big white oval eyes, bushy grey moustache, dark navy peaked "
           "officer cap, navy uniform with gold buttons and medals")
CAST = (f"{STYLE}. Character reference sheet on a plain light grey background, two characters standing side by side, full body, facing the viewer. "
        "Left: a teenager with a perfectly round sky-blue ball head, big white oval eyes with small black pupils, no nose, a small simple mouth, one tuft "
        "of dark navy hair on top, a red hoodie with white strings, thin dark navy trousers, white shoes. Right: a general with a perfectly round "
        "olive-green ball head, big white oval eyes, bushy grey moustache, dark navy peaked officer cap, navy uniform with gold buttons and medals. "
        f"{NOTEXT}")
STAGE1 = {
    "cast": CAST,
    "bg_road": f"{STYLE}. Side view of an empty straight mountain road running left to right across the bottom fifth of the picture, green hills, pine trees and snowy grey mountains behind, blue sky, a few clouds. {EMPTY}",
    "bg_bus": f"{STYLE}. Inside a school bus seen straight from the side: one long row of teal padded seat backs across the lower part, a row of big square windows with yellow frames above them, green hills and mountains outside the windows, soft daylight. {EMPTY}",
    "bg_control": f"{STYLE}. A dark secret military control room, wide wall of glowing blue screens with maps and graphs, consoles with small lights along the back, empty dark floor in front, moody blue light. {EMPTY}",
    "bg_base": f"{STYLE}. A secret military base in a mountain valley seen from the side: a big closed steel hangar door in the rock on the right, a guard tower, a fence, a radar dish, an empty straight road along the bottom fifth leading to the door. {EMPTY}",
    "obj_bus": f"{STYLE}. One yellow school bus, exact side view, facing right, whole bus visible, empty dark blue windows, black wheels, centered on a plain pure white background, no shadow, no people. {NOTEXT}",
    "obj_chips": f"{STYLE}. One open bag of potato chips, orange and red bag with a plain chip picture on it, a few chips sticking out of the top, front view, centered on a plain pure white background, no shadow. {NOTEXT}",
}
STAGE2 = {
    "shot_1": f"{STYLE}. Wide side view of a yellow school bus driving to the right on a mountain road, students with round coloured ball heads visible in the windows, snowy mountains and pine trees behind. {NOTEXT}",
    "shot_2": f"{STYLE}. Inside a school bus, medium shot: {HERO}, sitting on a teal bus seat, happily eating from an orange bag of potato chips, one chip near the mouth. Behind sit {KIDS}. Windows with mountains outside. {NOTEXT}",
    "shot_3": f"{STYLE}. A giant white and yellow warning sign beside a mountain road, filling most of the picture, with a chain fence and mountains behind. The sign has exactly two words in big black capital letters: RESTRICTED AREA. No other text, no people",
    "shot_4": f"{STYLE}. Extreme close-up of the face of {HERO}, terrified, huge wide eyes with tiny pupils, small wobbly mouth, a drop of sweat, blurred school bus windows behind. {NOTEXT}",
    "shot_5": f"{STYLE}. Inside a school bus, medium close shot: {HERO}, sitting on a teal seat, whispering nervously into a black mobile phone held to the side of the head, looking sideways. Behind sit {KIDS}, not looking. {NOTEXT}",
    "shot_6": f"{STYLE}. {GENERAL}, standing in a dark military control room with glowing blue screens, holding a red telephone to the side of the head, worried. {NOTEXT}",
    "shot_7": f"{STYLE}. A large group of about thirty {KIDS}, standing close together in rows with backpacks, excited and smiling, front view, plain pale background. {NOTEXT}",
    "shot_8": f"{STYLE}. A yellow school bus driving to the right towards the big steel hangar door of a secret military base in a mountain valley, guard tower, fence and radar dish, wide side view. {NOTEXT}",
    "shot_9": f"{STYLE}. Inside a school bus, wide shot: {HERO}, sitting in the middle, holding a black phone, embarrassed frozen smile. All around, {KIDS}, all turned towards the hero and staring with suspicious eyes. {NOTEXT}",
}


def run(items, refs, tag):
    todo = {k: p for k, p in items.items() if not (OUT / f"{k}.png").is_file()}
    if not todo:
        return
    jf = OUT / f"{tag}.json"
    jf.write_text(json.dumps({"id": f"whatif-story-{tag}", "raw": str(OUT / "raw"),
                              "sheets": [{"name": k, "prompt": p, "refs": refs} for k, p in todo.items()]}))
    p = subprocess.Popen(["node", "agent_kit/paint_sheets.mjs", str(jf)], cwd=str(ROOT), text=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, env={**os.environ, "FLOW_ALLOW_REAL_CREDITS": "1"})
    for ln in p.stdout:
        print(ln.strip(), flush=True)
        m = re.match(r"SHEET (\S+) (.+)", ln.strip())
        if m:
            shutil.copyfile(m[2], OUT / f"{m[1]}.png")
    p.wait()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    started = None
    if not tt._flow_up():
        started = subprocess.Popen(["node", "server.js"], cwd=str(tt.FLOW), stdout=open(OUT / "engine.log", "ab"), stderr=subprocess.STDOUT,
                                   start_new_session=True)
        for _ in range(40):
            if tt._flow_up():
                break
            time.sleep(1)
    try:
        run(STAGE1, [], "stage1")
        cast = OUT / "cast.png"
        run(STAGE2, [str(cast)] if cast.is_file() else [], "stage2")
    finally:
        if started is not None:
            tt._stop(started)
    left = [k for k in {**STAGE1, **STAGE2} if not (OUT / f"{k}.png").is_file()]
    print("DONE, missing:", left or "none")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
