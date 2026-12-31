"""Flow pictures for the kitchen look test: one place from 5 angles (the wide view is the reference for the others) and 3 cut-outs.
Finished pictures are kept.  python3 stickman/story/paint_kitchen.py [wide|rest]"""
import subprocess
import sys
import time

import paint_test as P

P.OUT = P.ROOT / "out" / "whatif_story" / "kitchen"
STYLE = ("Background art for a high quality 3D-looking animated cartoon series: solid chunky rounded shapes with real depth and correct perspective, clean thin "
         "dark indigo ink outlines around every object, soft cel shading, warm golden morning sunlight with clear soft shadows on the floor, rich saturated "
         "colours, crisp and detailed, widescreen 16:9")
ROOM = ("a cosy country kitchen: navy blue cabinets with brass knobs and a pale wooden worktop, cream walls with small square white tiles above the worktop, a "
        "cream stove under a copper hood with three copper pans hanging, a big window with mustard yellow curtains and a garden outside, "
        "honey-coloured wooden floor boards, a shelf of coloured jars")
SAME = "The exact same kitchen as in the reference picture, same furniture, same colours, same tiles, same curtains, same light, same drawing style"
OBJ = "One single object centred on a plain pure white background, whole object visible, no shadow, no hands, no people"
WIDE = {"k_wide": f"{STYLE}. Wide view of {ROOM}. Eye-level camera from across the room. The stove and copper hood stand on the left wall side, the window is on "
                  f"the right. A big empty open wooden floor fills the lower third. No table, no chairs. {P.EMPTY}"}
REST = {
    "k_stove": f"{STYLE}. {SAME}. Now the camera stands close and looks straight at the stove and copper hood with the copper pans, tiles and jars around it. "
               f"The worktop runs across the lower part of the picture. {P.EMPTY}",
    "k_window": f"{STYLE}. {SAME}. Now the camera has turned to the right and looks straight at the big window with the mustard curtains and the sunny garden, "
                f"navy cabinets below and beside it. {P.EMPTY}",
    "k_low": f"{STYLE}. {SAME}. Now a dramatic very low camera almost on the floor, looking up across the wooden floor boards in strong perspective, with the navy "
             f"cabinets, stove and window rising high above. {P.EMPTY}",
    "k_top": f"{STYLE}. {SAME}. Now a top-down bird's-eye view straight down from the ceiling: the wooden floor boards seen from exactly above, the cabinets, worktop and "
             f"stove tops along the upper edge, a patch of window sunlight on the floor, the middle of the floor empty. {P.EMPTY}",
    "o_table": f"{STYLE}. {OBJ}: a wide wooden kitchen table seen from the front at eye level, with a white tablecloth with blue stripes hanging over the front edge, nothing on "
               f"the table. {P.NOTEXT}",
    "o_teapot": f"{STYLE}. {OBJ}: a big round heavy cast iron teapot, dark teal, side view with the spout pointing right. {P.NOTEXT}",
    "o_chair": f"{STYLE}. {OBJ}: a wooden kitchen chair with a mustard yellow cushion, seen from the front. {P.NOTEXT}",
}


def main():
    P.OUT.mkdir(parents=True, exist_ok=True)
    started = None
    if not P.tt._flow_up():
        started = subprocess.Popen(["node", "server.js"], cwd=str(P.tt.FLOW), stdout=open(P.OUT / "engine.log", "ab"), stderr=subprocess.STDOUT, start_new_session=True)
        for _ in range(40):
            if P.tt._flow_up():
                break
            time.sleep(1)
    try:
        P.run(WIDE, [], "wide")
        wide = P.OUT / "k_wide.png"
        if wide.is_file() and sys.argv[1:] != ["wide"]:
            P.run(REST, [str(wide)], "rest")
    finally:
        if started is not None:
            P.tt._stop(started)
    left = [k for k in {**WIDE, **REST} if not (P.OUT / f"{k}.png").is_file()]
    print("DONE, missing:", left or "none")


if __name__ == "__main__":
    main()
