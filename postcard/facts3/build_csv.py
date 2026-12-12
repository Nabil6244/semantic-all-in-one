"""DID YOU KNOW? batch 3: Instagram creator reels (credit IG/@creator), one fact per reel."""
import csv
from pathlib import Path

HERE = Path(__file__).parent

# (file stem, start, caption, title, description)
ROWS = [
    ("animals.science__Dd24EXoig0X", 1,
     "A *pelican's pouch* can hold about *11 litres* of water, around *three times* more than its stomach.",
     "A Pelican's Pouch Holds 11 Litres 🐟", "Pelicans scoop up water and fish together, then tip their heads to drain the water out before swallowing."),
    ("cetashean__DfrJhrVTIcv", 0,
     "The *blue whale* is the *biggest animal* that has ever lived. Its *heart* alone weighs about *180 kg*.",
     "The Biggest Animal That Ever Lived 🐋", "A blue whale can grow to about 30 metres long, bigger than any dinosaur."),
    ("earthunseen254__Dci0pK2s3KO", 0,
     "*Jacana dads* raise the chicks alone. When danger comes, he tucks them *under his wings* and walks away.",
     "This Bird Dad Hides His Chicks Under His Wings 🐦", "In African jacanas the male incubates the eggs and cares for the chicks, which is why he looks like he has extra legs."),
    ("jeanambutler__DbGT7QjRyRO", 1,
     "*Sea turtles* return to the *same beach* where they *hatched* to lay their own eggs, sometimes *decades* later.",
     "Sea Turtles Never Forget Where They Were Born 🐢", "Scientists think sea turtles use Earth's magnetic field to find their way back to their home beach."),
    ("jerseyborn64__DbTuQNivm4l", 1,
     "During the *salmon run*, a *brown bear* can catch and eat around *30 salmon* in a single day.",
     "A Bear Can Eat 30 Salmon a Day 🐻", "Bears fatten up on salmon in late summer and autumn to survive the long winter."),
    ("kamal_kishore_photography__DgZm1a8qc69", 1,
     "Not every *black bear* is black. They can be *brown*, *cinnamon*, *blue-grey* or even *white*.",
     "Not All Black Bears Are Black 🐻", "White 'spirit bears' and blue-grey 'glacier bears' are both American black bears."),
    ("oceangirllex__Dgh-zapRGCU", 1,
     "A *porcupinefish* gulps water to *blow itself up* to several times its size, and its *spines* stand straight out.",
     "This Fish Inflates Into a Spiky Ball 🐡", "Puffing up makes a porcupinefish too big and too spiky for most predators to swallow."),
    ("undiscoveredocean__DYPxR8oFEaV", 0,
     "*Humpback whales* have *no teeth*. They gulp huge mouthfuls of fish and *filter* the water out through *baleen*.",
     "Humpback Whales Have No Teeth 🐋", "Baleen plates are made of keratin, the same material as your fingernails."),
    ("zaaynnne__DfPyuBISb66", 0,
     "The *whale shark* is the *biggest fish* in the world, up to *18 metres* long, but it eats *tiny plankton*.",
     "The World's Biggest Fish Eats Tiny Plankton 🦈", "Whale sharks are filter feeders and are harmless to divers."),
    ("jonathan_tanzania_safaris__C8UHuyDKaCj", 0,
     "A *lion's roar* can be heard up to *8 km* away. It tells other lions *whose land* this is.",
     "A Lion's Roar Travels 8 km 🦁", "Lions usually roar at dusk and at night, when sound carries furthest."),
    ("freediver_kin__Dey2R62zr5k", 1,
     "*Fish* in a school feel each other's moves through *sensors along their sides*, so thousands can *turn at once*.",
     "How Thousands of Fish Turn at Once 🐟", "This sense is called the lateral line; it picks up tiny changes in water pressure."),
    ("gourmetbiologist__DA1-MKds1MI", 1,
     "*Kinglets* are among the *smallest songbirds* in North America. One weighs only about *6 grams*, less than *two coins*.",
     "This Tiny Bird Weighs Just 6 Grams 🐦", "Ruby-crowned and golden-crowned kinglets hide a bright crest that they flare when excited."),
    ("kennyslowbird__DOoiuNXgaJ2", 1,
     "Some *parrots* can live for *50 years or more*, so many of them *outlive their owners*.",
     "Parrots Can Outlive Their Owners 🦜", "Large parrots like Amazons, macaws and cockatoos often live for decades."),
    ("lawrencechatton__Cnr4yNtqYuW", 2,
     "*Robins* can *see Earth's magnetic field*. Special proteins in their *eyes* help them find their way.",
     "Robins Can See Earth's Magnetic Field 🐦", "Migrating robins use this magnetic sense like a built-in compass."),
    ("malbafont_macrophotography__DNX-n1xKOOa", 0,
     "A *dragonfly's eyes* are made of up to *30,000 lenses*, giving it almost *360° vision*.",
     "A Dragonfly Has 30,000 Lenses in Its Eyes 👀", "That near all-round vision makes dragonflies some of the best hunters in the insect world."),
    ("markrusli___DfZQ7mXiIEh", 1,
     "The *capuchinbird* is named after *Capuchin monks* because of its *bald head*, and its call sounds like a *mooing cow*.",
     "This Bird Moos Like a Cow 🐄", "Capuchinbirds live in the rainforests of northern South America."),
    ("sriram.udhayab__C0Xx7a4RN_r", 0,
     "*Blue jays* aren't really blue. Their feathers are *brown* and only *look blue* because of how they *scatter light*.",
     "Blue Jays Aren't Actually Blue 🐦", "If a blue jay feather is crushed or backlit, the blue disappears."),
    ("tomkro85__CqEVdQ7qeru", 2,
     "*Blue tits* can see *ultraviolet light*, and their crowns *glow in UV*, which helps them *choose a partner*.",
     "Blue Tits See Colours We Can't 🐦", "Birds have four kinds of colour cones; humans have only three."),
    ("watchsquint__DgYUK_fxxcL", 2,
     "A female *damselfly* can walk *underwater* to lay her eggs and stay down for up to *90 minutes*.",
     "This Insect Walks Underwater for 90 Minutes 🪰", "The common blue damselfly breathes from a thin layer of air trapped on her body."),
    ("moodhumeehaa__CqA9RC1J7ni", 1,
     "*Surgeonfish* are named for the *razor-sharp spines* near their tail, as sharp as a *surgeon's scalpel*.",
     "Why This Fish Is Called a Surgeonfish 🐠", "The powder blue tang flicks its tail spines at rivals to defend its patch of reef."),
]


def main():
    cols = ["video", "credit", "caption", "title", "description", "look", "start", "end",
            "parts", "split_sec", "crop_y", "fit", "out"]
    with open(HERE / "shorts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for i, (stem, start, cap, title, desc) in enumerate(ROWS, 1):
            handle = stem.split("__")[0]
            assert (HERE / "clips" / f"{stem}.mp4").exists(), stem
            w.writerow({"video": f"clips/{stem}.mp4", "credit": f"IG/@{handle}", "caption": cap,
                        "title": title, "description": desc, "look": "fact", "start": start,
                        "out": f"{i:02d}_{handle}.mp4"})
    print(len(ROWS), "rows")


if __name__ == "__main__":
    main()
