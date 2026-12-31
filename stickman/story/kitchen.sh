#!/bin/bash
# kitchen.sh -> the 8 kitchen stills + sheet.jpg in out/whatif_story/kitchen/stills
cd "$(dirname "$0")/../.."; D=out/whatif_story/kitchen/stills
node agent_kit/scene.mjs --html stickman/story/kitchen.html --stills 1,2,3,4,5,6,7,8 --outdir $D | tail -1
python3 -c "
from PIL import Image
s=Image.new('RGB',(1920,2176),'white')
for i in range(8): s.paste(Image.open(f'$D/kitchen_t{i+1}.00.png').convert('RGB').resize((956,538),Image.LANCZOS),((i%2)*964,i//2*546))
s.save('$D/sheet.jpg',quality=92)"
