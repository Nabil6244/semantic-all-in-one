#!/bin/bash
# stills.sh MODE t1,t2,...  -> out/whatif_story/frames/sheet_MODE.jpg
cd "$(dirname "$0")/../.."; D=out/whatif_story/frames; rm -f $D/$1_t*.png
node agent_kit/scene.mjs --html stickman/story/$1.html --stills $2 --outdir $D | grep -o '"errors.*\|"error.*'
python3 -c "
import sys;from PIL import Image
ts=[float(x) for x in '$2'.split(',')];n=len(ts);r=(n+2)//3;s=Image.new('RGB',(3*660,r*374))
for i,t in enumerate(ts): s.paste(Image.open(f'$D/$1_t{t:.2f}.png').convert('RGB').resize((654,368)),((i%3)*660,i//3*374))
s.save('$D/sheet_$1.jpg',quality=88)"
