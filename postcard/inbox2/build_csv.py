"""Write shorts.csv for batch 2 (50 gadget Shorts). index -> (start, caption, title)."""
import csv, json
from pathlib import Path

HERE = Path(__file__).parent
meta = [r for r in json.load(open(HERE / "meta.json")) if r["ok"]]

S = {
 0: (0, "This drill attachment shows a *floating green bubble* on a screen, so you know the bit is going in *perfectly straight* or at the exact angle you set.", "This Drill Tells You When You're Perfectly Straight 🎯"),
 1: (2, "This clip-on display sits on the back of a *cordless drill* and turns it into a *smart drill* with a live level and angle readout.", "This Gadget Turns Any Drill Into a Smart Drill 🔩"),
 3: (0, "This aluminium seat rides on *twin push-rod shock absorbers*, so it soaks up every bump like a *car suspension*.", "This Chair Has Car Suspension Built In 🪑"),
 4: (5, "This *auto-darkening welding mask* is built like a *grinning demon*, and the visor turns dark the moment the arc lights up.", "This Welding Mask Looks Like a Demon 😈🔥"),
 5: (2, "A rubber *graining rocker* is dragged and rolled through wet paint, and it leaves behind a *perfect fake wood grain* in seconds.", "This Tool Paints Fake Wood Grain in Seconds 🪵"),
 7: (0, "This *solid walnut table* is so minimal that the top and legs flow into one piece, with *no visible joints* at all.", "The Most Minimalist Walnut Table Ever 🤎"),
 8: (5, "A *3D-printed spray cap* clips onto a regular can and turns one press into *crisp bubble letters* on the wall.", "This Spray Cap Writes Graffiti Letters 🎨"),
 9: (0, "Swap the nozzle for this *custom spray cap* and one quick pass paints a *perfect ring* instead of a messy blob.", "This Spray Cap Paints a Perfect Circle ⭕"),
 10: (0, "This *star-shaped spray cap* sprays a clean *star outline* every time you press it, no stencil needed.", "This Spray Cap Paints Stars Without a Stencil ⭐"),
 11: (20, "The *RoboCap* has a flow control dial, so the same can sprays *checkerboards, hearts and patterns* straight from the nozzle.", "This Spray Cap Paints Patterns On Its Own 🤯"),
 12: (2, "A sneaker cleaner works *cleaning foam* into neon trainers with a brush, and the dirt *lifts right off* the mesh.", "Watch These Neon Sneakers Come Back to Life 👟"),
 13: (2, "A dry cleaner spot-cleans a cap with a *steam and air gun*, blasting the stain out *without washing the whole hat*.", "How Dry Cleaners Clean a Cap Without Washing It 🧢"),
 14: (4, "An *oil stain* on a tech-fleece hoodie gets hit with a *spotting gun*, and the dark mark disappears from the fabric.", "This Gun Blasts Oil Stains Out of a Hoodie 💨"),
 15: (10, "A cleaner blasts dirty running shoes with a *jet of air and cleaning spray*, and the mesh comes out *almost brand new*.", "Watch Running Shoes Get Blasted Clean 💨👟"),
 18: (8, "The *Hopcopter* hops along the ground like a robot, then *takes off and flies* over obstacles it can't climb.", "This Robot Hops, Then Flies Over Obstacles 🤖"),
 19: (0, "Xiaomi shows its *humanoid robot* working a real production line, *picking and placing parts* inside a smart factory.", "A Humanoid Robot Working in a Real Factory 🤖🏭"),
 20: (2, "Turn the crank on this *LEGO machine* and hidden gears inside the building make the *creatures on top move*.", "This LEGO Machine Comes Alive When You Crank It ⚙️"),
 21: (2, "This chubby *3D-printed cat* sits right over the light switch, so every time you flip the lights you *press its tail*.", "This Light Switch Is a Chubby Cat 🐱💡"),
 22: (28, "An old *wooden buffet* gets painted, fitted with shelves and cut-outs, and becomes a *two-floor house for cats*.", "She Turned an Old Cabinet Into a Cat House 🐈"),
 24: (22, "Built *layer by layer by hand*, this giant *eyeball helmet* turns the wearer into a one-eyed creature.", "Someone Hand-Made a Giant Eyeball Helmet 👁️"),
 26: (0, "This *tilt-to-strain teacup* has a hidden pocket for loose leaves, so you just *tilt the cup* and the tea pours out clean.", "This Cup Strains Tea When You Tilt It 🍵"),
 30: (4, "Fruit is dipped in *hot candy syrup* and covered in shiny shell, turning it into glittering *dragon eggs*.", "These Candied Fruits Look Like Dragon Eggs 🐉"),
 31: (0, "This *jet-flame lighter* has a *rotating dice head*, and every flick spins the dice before the flame shoots out.", "This Lighter Rolls a Dice Every Time 🎲🔥"),
 32: (0, "This *vintage-style lighter* splits into two brass halves, and the *click as they meet* lights the flame.", "This Lighter Lights With One Satisfying Click 🔥"),
 33: (10, "Most cable winders need winding by hand, but this one *pulls the cable in by itself* and *coils it neatly* inside.", "This Cable Winder Winds Itself 🔌"),
 34: (0, "This *heavy-duty bolt cutter* bites through a *thick steel bolt* like it's nothing.", "This Bolt Cutter Snaps Steel Like Butter 🔩"),
 39: (0, "*Cutting oil* floods over the part while the machine cuts, keeping the steel cool and *washing the chips away*.", "Why Machines Pour Golden Oil While Cutting ⚙️"),
 40: (4, "A heavy lathe peels a *thick steel ring* off a scrap bar, and it comes out looking like a *designer ring*.", "This Lathe Made a Ring Out of Scrap Steel 💍"),
 41: (3, "A *gear-shaped cutter* spins against the metal blank and *carves the teeth* of a new gear.", "This Gear Is Cutting Another Gear ⚙️"),
 42: (0, "A climber wedges into a wide crack and uses a *spring-loaded tube* as protection, because no normal gear *fits a gap this wide*.", "How Climbers Protect Cracks Too Wide for Gear 🧗"),
 43: (2, "The *Big Bro* is a spring-loaded tube that *expands inside wide cracks* and locks in place to catch a falling climber.", "This Tube Catches Climbers in Wide Cracks 🧗"),
 44: (2, "Lay a *strap under the load* before filling the trailer, tie it off, then *drive away* and the whole pile slides out in seconds.", "The Fastest Way to Empty a Trailer 🌿"),
 45: (5, "Masons set heavy stone steps on *blocks of ice*, level them, then let the ice melt so the stone *settles exactly in place*.", "Why Builders Put Stone Steps on Ice 🧊"),
 46: (3, "This *vintage coffee table* flips open and rises up into a full *game table* for card night.", "This Coffee Table Turns Into a Game Table 🎲"),
 47: (6, "This mid-century *Flip-Flap dining table* opens its hidden leaves in one move and *seats more people* instantly.", "This Table Grows in Seconds for Dinner Guests 🍽️"),
 48: (0, "A *flair bartending class* moves in sync, flipping and catching bottles *behind their backs* without dropping one.", "A Whole Class of Bartenders Juggling Bottles 🍸"),
 49: (0, "Students in a *bar show academy* practise flips and catches with *full bottles* until every move is clean.", "Inside a Bartending Trick School 🍸"),
 50: (0, "Two flair bartenders pass bottles between them in *perfect timing*, never letting a single one *hit the floor*.", "Two Bartenders, Zero Dropped Bottles 🍾"),
 51: (4, "This *desk calendar* hides a sculpture: every day you tear off a page, and by the end of the year a *tiny 3D library* is revealed.", "This Calendar Reveals a Tiny Library Day by Day 📖"),
 55: (3, "This steel *fire pit is shaped like a guitar*, and flames glow through the cut-out soundhole and strings.", "This Guitar Is Actually a Fire Pit 🎸🔥"),
 56: (3, "Lay this *green viewing film* over a magnet and it reveals the *invisible magnetic field* as dark lines.", "This Film Shows Invisible Magnetic Fields 🧲"),
 57: (5, "The *Addimax* is a pocket *mechanical calculator*: slide a stylus down the slots and the numbers add themselves.", "This Pocket Calculator Has No Batteries 🧮"),
 62: (5, "This handheld toy works like a *real car dashboard*, with throttle, brake, *turn signals and gear shifting*.", "This Handheld Gadget Is a Car Dashboard 🚗"),
 63: (5, "A tiny *1:64 GR Supra* with a full *carbon-fibre widebody* kit sits in its own display case.", "A Tiny Toyota Supra With a Carbon Widebody 🏎️"),
 64: (8, "This *1:64 rescue truck* has a *motorised lifting ramp* and a moving upper deck to load tiny cars.", "This Tiny Tow Truck Has a Working Ramp 🚛"),
 65: (0, "This *motorised parking garage* for 1:64 cars lifts and stores each car on its own floor.", "A Working Parking Garage for Tiny Cars 🚗✨"),
 67: (2, "Workers in Guizhou, China fit *highway guardrails* on a winding mountain road, *section by section*.", "How Highway Guardrails Get Installed 🛣️"),
 68: (3, "Molten glass is left to *sink through four holes*, and what drips through hardens into the *table's own legs*.", "This Table's Legs Were Made by Gravity 🫗"),
 69: (3, "This glass vase was never shaped by hand: heated glass *sags under its own weight* until it *falls into a vase*.", "This Vase Was Made by Letting Glass Fall 🌸"),
 72: (10, "A *wasp-shaped wooden spout* finished in *urushi lacquer* pours coffee through a pour-over dripper.", "This Coffee Spout Is Shaped Like a Wasp ☕🐝"),
}

with open(HERE / "shorts.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["video", "credit", "caption", "title", "description", "look", "start", "out"])
    for i, (start, cap, title) in sorted(S.items()):
        r = meta[i]
        video = f"{r['handle']}__{r['sc']}.mp4"
        desc = cap.replace("*", "")
        w.writerow([video, f"IG/@{r['handle']}", cap, title, desc, "gadget", start, f"b2_{i:02d}.mp4"])
print(len(S), "rows")
