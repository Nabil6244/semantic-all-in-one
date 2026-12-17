"""Final colour grade for Toy Vehicles Colours, applied by ffmpeg when frames are joined (and to check stills).
The reference look is very saturated with crisp contrast; Blender's Standard view stays a little flat."""
# warm balance + more colour + a touch darker: measured ours sat 0.55 val 0.82 R-B +0.06 vs the reference 0.66 / 0.75 / +0.28
# graded check stills after this: sat 0.68 R-B +0.25, 66% vivid pixels (reference 0.66 / +0.28 / 66%)
GRADE = ("colorbalance=rs=0.10:bs=-0.12:rm=0.12:bm=-0.14:rh=0.06:bh=-0.08,"
         "eq=saturation=1.85:contrast=1.10:gamma=0.88,unsharp=5:5:0.3")
# stories (owner 2026-12-17 "colours are not vibrant"): greens lighter and truly green, cyans/blues deeper and lighter,
# yellows cleaner, a touch less gamma darkening. Measured on graded frames: sat 0.70-0.73, val 0.88-0.91.
STORY_GRADE = ("colorbalance=rs=0.10:bs=-0.12:rm=0.12:bm=-0.14:rh=0.06:bh=-0.08,"
               "selectivecolor=greens='-0.1 -0.3 -0.05 -0.45':cyans='0.2 0.05 -0.6 -0.4':blues='0.15 0.05 -0.4 -0.35'"
               ":yellows='0 0 0.05 -0.2',"
               "eq=saturation=1.75:contrast=1.08:gamma=0.95,unsharp=5:5:0.3")
