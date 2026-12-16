"""Builds foodfiles/scripts/viral_flops_2026.csv from viral_flops_2026.txt (Skin Care, host: Mia, female).
Exactly 5 host lines (<= 12 words = one 5 s Flow clip each), the first at 0 s. Every other row carries its own card or
a Flow picture ('photo', which the host rhythm never turns into a host line). Picture prompts never carry brand names
(Flow refuses many of them). Run with --clips 5.

  python3 foodfiles/scripts/make_flops_csv.py
"""
import csv
from pathlib import Path

from make_skincare_csv import COLS, pieces, re

HERE = Path(__file__).resolve().parent
NAME = "viral_flops_2026"
LOOK = "realistic lifestyle photo, soft natural light"
BRANDS = r"\b(CeraVe|Vaseline|The Ordinary(?:'s)?|Volufiline|Food and Drug Administration)\b"
FIRST_CUT = "Pick up one of the sleekest, most viral"

A = {
    # cold open - host 1 at 0 s
    FIRST_CUT: dict(shot="host"),
    '"biometric barrier elixirs"': dict(shot="photo", visual="a heavy frosted-glass dropper bottle of luxury serum with a gold dropper on a marble vanity, product photo"),
    "a heavy frosted-glass dropper bottle": dict(shot="big", rows="$60 = ONE DROPPER BOTTLE", stamp="VIRAL"),
    "Sitting right at the top": dict(shot="browser", title="BACK OF THE CARTON", name="FIRST 3 INGREDIENTS", rows="*Petrolatum*, *Mineral Oil*, *Dimethicone*, Botanical Extracts"),
    # host 2
    "You did not buy a cellular breakthrough.": dict(shot="host"),
    "You paid fifty-six extra dollars": dict(shot="compare", rows="$60 = GLASS DROPPER; $4 = PETROLEUM JELLY", stamp="$56 EXTRA"),
    "And that sixty-dollar bottle": dict(shot="photo", visual="a crowded bathroom counter covered with expensive skincare bottles and jars, morning light"),
    "Over the past year, social media": dict(shot="explain", title="THE ALGORITHM PROMISED", rows="star = OVERNIGHT GLASS SKIN; up = PAINLESS AT-HOME LIFTS; drop = NEEDLE-FREE PLUMPING"),
    "When we ran the top viral launches": dict(shot="big", rows="5 = BESTSELLERS COLLAPSED", stamp="AUDIT"),
    "Together, those five viral bottles": dict(shot="compare", rows="~$350 = 5 VIRAL BOTTLES; <$50 = CLINICAL SWAPS"),
    "Cosmetic chemists rely on two hard rules": dict(shot="explain", title="TWO LABEL CHECKS", rows="list = THE 1% CUTOFF; lock = THE 500-DALTON RULE"),
    'The first is the "one-percent cutoff"': dict(shot="big", rows="TOP 5 LINES = ~80% OF THE FORMULA", stamp="RULE 1"),
    "while anything listed below the preservative": dict(shot="browser", title="INGREDIENT DECK", name="BELOW THE PRESERVATIVE", rows="Water, Glycerin, ..., *Phenoxyethanol*, the 'star' active (<1%)"),
    "The second is the five-hundred-Dalton rule": dict(shot="big", rows="500 DALTONS = THE SKIN'S GATE", stamp="RULE 2"),
    "Keep both of those checks": dict(shot="big", rows="$0 = SAVED SO FAR", stamp="LIVE TAB"),
    # 5 collagen
    "Open almost any beauty feed": dict(item="5", title="THE COLLAGEN JELLY", name="VIRAL TRIPLE-COLLAGEN JELLY CREAM", year="$65", visual="a pastel pink jar of bouncy jelly face cream with a scoop of it on a fingertip, product photo"),
    "Brands charge anywhere from fifty-five": dict(shot="big", rows="$55-$78 = PER PASTEL JAR"),
    "Look at the physical scale those ads leave out.": dict(shot="host"),
    "An intact soluble collagen molecule": dict(shot="compare", rows="300,000 DALTONS = COLLAGEN; 500 DALTONS = SKIN'S GATE"),
    "Trying to push a three-hundred-thousand": dict(shot="photo", visual="a grand piano next to a tiny bathroom door keyhole, surreal scale comparison, realistic photo"),
    'Even when brands break it down': dict(shot="evidence", title="HYDROLYZED COLLAGEN", rows="THOUSANDS OF DALTONS = x; STILL TOO BIG = warning"),
    "On the surface of your skin": dict(shot="explain", title="WHAT IT REALLY DOES", rows="drop = HOLDS SURFACE WATER; clock = A COUPLE OF HOURS; water = WASHES OFF AT NIGHT"),
    "You do not need a sixty-five-dollar jar": dict(shot="compare", rows="$65 = COLLAGEN JAR; $10 = GLYCERIN HYDRATOR"),
    "And if you want your skin to actually build": dict(shot="flow", rows="ENCAPSULATED RETINOL; COPPER PEPTIDES; MATRIXYL PEPTIDES"),
    "Leaving that viral collagen jar": dict(shot="big", rows="$65 = SAVED", stamp="LIVE TAB"),
    # 4 stem cells + exosomes
    "If you scrolled past skincare ads": dict(item="4", title="STEM CELLS + EXOSOMES", name="PLANT STEM CELL & EXOSOME SERUMS", year="$115", visual="a sleek clinical-looking white dropper bottle of serum beside green apples and edelweiss flowers, product photo"),
    "The packaging reads like": dict(shot="photo", visual="a sterile white laboratory shelf with luxury serum boxes styled like medical vials, cool light"),
    "Compare that marketing story": dict(shot="photo", visual="a cosmetic factory filling line with rows of dropper bottles on a conveyor, realistic"),
    "An inactive apple cell cannot instruct": dict(shot="compare", rows="$115 = STEM CELL SERUM; $12 = GREEN-TEA SERUM"),
    'Now look at the twenty twenty-six wave': dict(shot="big", rows="$100+ = EXOSOME SERUM"),
    "Exosomes are microscopic signaling vesicles": dict(shot="evidence", title="FDA APPROVAL", rows="0 = TOPICAL EXOSOME PRODUCTS APPROVED"),
    "Even more importantly, genuine biological": dict(shot="explain", title="TOO FRAGILE", rows="snow = NEEDS FREEZE-DRYING; sun = HEAT + LIGHT + OXYGEN; x = BREAKS DOWN IN THE BOTTLE"),
    "Instead of gambling a hundred and fifteen": dict(shot="compare", rows="$115 = CLINIC BUZZWORDS; $15 = VITAMIN C + E SERUM"),
    "Our running savings just jumped": dict(shot="big", rows="$180 = SAVED", stamp="LIVE TAB"),
    "Before we uncover the three biggest flops": dict(shot="photo", visual="a phone screen full of glowing skincare review videos posted the same morning, close-up"),
    "Instead of buying one traditional": dict(shot="flow", rows="FREE PR BOXES = box; 20-30% AFFILIATE CUT = money; SAME-DAY RAVE REVIEWS = star"),
    "Before we expose the viral": dict(shot="next", title="3 WORSE FLOPS..."),
    "Your honest warnings save": dict(shot="big", rows="COMMENT = YOUR WORST FLOP"),
    # 3 spicules
    "Throughout twenty twenty-six, one of the fastest": dict(item="3", title="NEEDLES IN A BOTTLE", name="'LIQUID MICRONEEDLING' SPICULE SERUM", year="$48", visual="a frosted dropper bottle of milky serum with a magnified view of tiny needle-shaped crystals, product photo"),
    "Here is what is actually sitting inside that dropper.": dict(shot="host"),
    "Spicules are microscopic, needle-shaped": dict(shot="photo", visual="microscope view of tiny needle-shaped silica sponge spicules, scientific macro photo"),
    "When you rub them across your face": dict(shot="big", rows="48-72 HOURS = SPLINTERS IN YOUR SKIN"),
    "What hooks buyers over forty-five": dict(shot="explain", title="THE 48-HOUR ILLUSION", rows="up = DAY 1-2: SWELLING PUFFS LINES; down = DAY 4: SWELLING GONE; fire = REDNESS + DARK SPOTS"),
    "You do not need microscopic silica": dict(shot="compare", rows="$48 = SPICULE SERUM; $10 = PHA TONER"),
    "That brings our running savings": dict(shot="big", rows="$228 = SAVED", stamp="LIVE TAB"),
    # 2 cryo wand
    "Walk through any luxury beauty aisle": dict(item="2", title="THE FROZEN WAND", name="CRYO-SCULPTING WANDS & FROZEN GLOBES", year="$68", visual="two stainless-steel cryo facial wands frosted with ice on a white towel, product photo"),
    "Look at what cold metal actually does": dict(shot="explain", title="COLD METAL", rows="snow = VESSELS NARROW; drop = FLUID PUSHED DOWN; clock = 15-20 MINUTES"),
    "The moment your skin warms back up": dict(shot="evidence", title="AFTER 20 MINUTES", rows="JAWLINE BACK = x"),
    "Cold metal cannot tighten": dict(shot="flow", rows="LIGAMENTS = x; FAT PADS = x; ELASTIN = x"),
    "Even worse, pressing sub-zero metal": dict(shot="evidence", title="FREEZER-COLD METAL", rows="BROKEN CAPILLARIES = warning; SPIDER VEINS = warning"),
    "If you wake up puffy": dict(shot="photo", visual="a plain stainless-steel soup spoon chilling on a refrigerator shelf, close-up"),
    "It delivers the exact same temporary": dict(shot="big", rows="$296 = SAVED", stamp="LIVE TAB"),
    # 1 the $60 bottle
    "Over the past year, \"slugging\"": dict(item="1", title="THE $60 'BARRIER ELIXIR'", name="VIRAL BIOMETRIC LIPID CONCENTRATE", year="$60", visual="a heavy frosted-glass serum bottle with a gold-trimmed dropper glowing under a ring light, product photo"),
    "Read the chemistry without the ring-light glare.": dict(shot="host"),
    "When you flip that sixty-dollar bottle": dict(shot="browser", title="FIRST 3 LINES", name="INGREDIENT DECK", rows="*Petrolatum*, *Mineral Oil*, *Dimethicone*"),
    "Petrolatum itself is genuinely": dict(shot="big", rows="98% = LESS WATER LOSS OVERNIGHT", stamp="PETROLATUM"),
    "The scandal isn't that the chemistry fails": dict(shot="big", rows="PENNIES = PER OUNCE"),
    "Paying sixty dollars for half an ounce": dict(shot="photo", visual="ordinary tap water poured into an ornate crystal decanter, elegant close-up"),
    "Even more importantly, sealing thick": dict(shot="evidence", title="2 MISTAKES", rows="OVER RETINOIDS = warning; AROUND THE EYES = warning"),
    "Instead, follow the clean-moisture protocol": dict(shot="explain", title="CLEAN-MOISTURE PROTOCOL", rows="drop = DAMP SKIN; jar = $12 CERAMIDE CREAM; hand = RICE-GRAIN DOT OF OINTMENT"),
    "Then, on harsh winter nights": dict(shot="compare", rows="$60 = GLASS DROPPER; $4 = PLAIN JAR OF PETROLEUM JELLY"),
    "You get the exact same ninety-eight-percent": dict(shot="tally", rows="$65 COLLAGEN; $115 STEM CELLS; $48 SPICULES; $68 CRYO WAND; $60 BARRIER ELIXIR", stamp="$352 SAVED"),
    # next video
    "Right on cue, one of the most famous": dict(shot="big", rows="92% = 'FILLER IN A BOTTLE'?"),
    "In our next investigation": dict(shot="next", title="THE 92% BOTTLE"),
}


def main():
    text = (HERE / f"{NAME}.txt").read_text(encoding="utf-8").split("\n", 2)[2]
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text)) if s.strip()]
    out, used, auto = [], set(), 0
    for s in sents:
        ps = pieces(s)
        if ps[0].startswith(FIRST_CUT) and ps[0] != FIRST_CUT:      # host 1: the first 8 words, at 0 s
            ps = [FIRST_CUT, ps[0][len(FIRST_CUT):].strip()] + ps[1:]
        for piece in ps:
            row = {c: "" for c in COLS}
            row["line"] = piece
            for k, cells in A.items():
                if piece.startswith(k) and k not in used:
                    row.update(cells)
                    used.add(k)
                    break
            if not row["shot"] and not row["item"]:      # never a bare row: bare rows default to the host
                say = re.sub(BRANDS, "", piece).rstrip('.—;: ').replace('"', "")
                row.update(shot="photo", visual=f"{say}, {LOOK}")
                auto += 1
            out.append(row)
    out.append(dict({c: "" for c in COLS}, shot="thumbnail", title="5 VIRAL FLOPS | $352 WASTED",
                    visual="{host} holding up a frosted-glass serum bottle with a skeptical look, her beauty shelves behind her"))
    missing = [k for k in A if k not in used]
    hosts = [r["line"] for r in out if r["shot"] == "host"]
    with open(HERE / f"{NAME}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(out)
    print(f"{len(out) - 1} rows, {len(used)} hand cards, {auto} auto pictures, {len(hosts)} host; not matched: {missing}; "
          f"hosts: {hosts}; long host: {[h for h in hosts if len(h.split()) > 12]}")


if __name__ == "__main__":
    main()
