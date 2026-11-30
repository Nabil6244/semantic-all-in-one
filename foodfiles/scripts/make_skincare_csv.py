"""Builds foodfiles/scripts/walmart_korean_skincare.csv from walmart_korean_skincare.txt (host: Mia, female).
One row per sentence; long sentences are cut at em dashes / semicolons so the picture changes every few seconds.
Every word of the script is kept. Cards are placed by hand, keyed by the first words of the piece.

  python foodfiles/scripts/make_skincare_csv.py
"""
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "walmart_korean_skincare"
COLS = ("line", "shot", "item", "title", "name", "year", "place", "visual", "stamp", "note", "rows", "source", "find", "url")

A = {
    # cold open
    "Walk up to a luxury skincare counter": dict(shot="scene", visual="a glamorous department store luxury skincare counter with marble top, a saleswoman sliding a heavy frosted glass serum bottle across the marble, warm golden light"),
    "Walk three aisles past the paper towels": dict(shot="compare", rows="$150 = LUXURY COUNTER; $17 = WALMART AISLE"),
    "formulated in the exact same": dict(shot="flow", rows="SEOUL LAB = factory; PARIS + NEW YORK = LUXURY LABEL; WALMART = KOREAN BRAND"),
    "Before the heavy glass": dict(shot="big", rows="<$4 = LIQUID INSIDE THE JAR", stamp="MARKUP"),
    "Yet every single week": dict(shot="host", note="SEPHORA ONLY...?"),
    "In 2026, that assumption": dict(shot="host", title="IT'S DRAINING BANK ACCOUNTS"),
    "Over the past year, authentic": dict(shot="scene", visual="a bright modern American Walmart beauty aisle full of colourful Korean skincare bottles on the shelves, shoppers with carts, realistic store photo"),
    "major Korean powerhouses like Medicube": dict(shot="big", rows="~3,000 = WALMART STORES", stamp="IN STORES"),
    "including one pink nineteen-dollar bottle": dict(shot="compare", rows="$500 = PER CLINIC SESSION; $19 = PINK BOTTLE"),
    "Before we count down all seven": dict(shot="host", note="5-SECOND TEST"),
    "do one five-second test": dict(shot="scene", visual="a woman's hand holding an expensive luxury face cream jar in a marble bathroom, turning it around to read the back label, close-up"),
    "Flip the jar around": dict(shot="browser", title="BACK PANEL · INGREDIENTS", name="INGREDIENTS", rows="Water, Glycerin, Butylene Glycol, *Phenoxyethanol*, Fragrance, Star Ingredient..."),
    "Cosmetic chemists call it the one-percent line.": dict(shot="host", title="THE ONE-PERCENT LINE"),
    "Because regulators cap phenoxyethanol": dict(shot="explain", title="THE 1% LINE", rows="flask = PHENOXYETHANOL MAX 1%; down = EVERYTHING BELOW IT; +drop = LESS THAN 1%"),
    "Flip a hundred-and-fifty-dollar luxury cream": dict(shot="host", note="NEXT TO THE PERFUME", stamp="BURIED"),
    "One quick detective warning": dict(shot="host", title="DETECTIVE WARNING"),
    "where third-party resellers": dict(shot="compare", rows="IN STORE = check; THIRD-PARTY SELLERS = warning", stamp="FAKES"),
    "Whenever you order Korean skincare": dict(shot="browser", title="walmart.com · seller filter", name="SOLD AND SHIPPED BY", rows="Seller: *Walmart.com* or the *official brand store*"),
    "Two seconds of checking": dict(shot="host", note="REAL, NOT FAKE"),
    "Let's start at number seven": dict(shot="next", title="A $260 SECRET..."),
    # 7 COSRX snail
    "Number seven is the COSRX": dict(item="7", title="THE ONE NOBODY TOUCHES", name="COSRX SNAIL 96 MUCIN ESSENCE", year="$18-19", find="COSRX Advanced Snail 96 Mucin Power Essence", visual="a clear glass pump bottle of Korean snail mucin essence on a white bathroom counter, product photo"),
    "Say the word snail": dict(shot="host", note="SNAIL?!"),
    "It sounds like a teenage": dict(shot="host"),
    "Look up the corporate ownership": dict(shot="folder", title="WHO OWNS COSRX", rows="BRAND = COSRX; OWNER = AMOREPACIFIC; ALSO OWNS = SULWHASOO", stamp="SAME PARENT"),
    "COSRX is owned by Amorepacific": dict(shot="flow", rows="AMOREPACIFIC = factory; COSRX = $19; SULWHASOO = $260"),
    "Same corporate parent": dict(shot="host", note="$240 DIFFERENCE"),
    "Ninety-six percent of this": dict(shot="big", rows="96% = SNAIL SECRETION FILTRATE"),
    "And if you are past forty-five": dict(shot="host", note="YOU KNOW THIS ONE"),
    "You put moisturizer on at eight": dict(shot="timeline", rows="8 AM = MOISTURIZER ON; 2 PM = PAPERY CHEEKS; 2 PM = CRACKED FOUNDATION"),
    "That happens because declining estrogen": dict(shot="explain", title="WHY IT DRIES OUT", rows="woman = LESS ESTROGEN; drop = THINNER MOISTURE SHIELD; +sun = WATER EVAPORATES"),
    "Luxury counters charge over a hundred": dict(shot="compare", rows="$100+ = LUXURY ESSENCE; $19 = COSRX"),
    "Skip the cotton pad": dict(shot="host", title="SKIP THE COTTON PAD"),
    "Press two pumps straight": dict(shot="scene", visual="a middle-aged woman pressing a clear serum into her slightly damp face with her fingertips in a bright bathroom, close-up, natural skin texture"),
    "Just keep one biological fact": dict(shot="host", note="ALLERGY CHECK"),
    "If you have a known dust-mite": dict(shot="symptoms", name="woman", rows="DUST-MITE ALLERGY; SHELLFISH ALLERGY; PATCH TEST 2 DAYS"),
    "Locking water into your cheeks": dict(shot="host"),
    "Look closely at the outer corners": dict(shot="scene", visual="extreme close-up of the outer corner of a mature woman's eye with fine crow's feet lines, soft natural light, realistic skin"),
    "That skin is tissue-paper thin": dict(shot="explain", title="EYE SKIN", rows="drop = TISSUE-PAPER THIN; x = ALMOST NO OIL GLANDS; clock = CREASES ALL DAY"),
    "which is why heavy ninety-dollar": dict(shot="next", title="ONE LETTER..."),
    # 6 Beauty of Joseon eye serum
    "That brings us to number six": dict(item="6", title="THE ONE-LETTER SECRET", name="BEAUTY OF JOSEON REVIVE EYE SERUM", year="$16-17", find="Beauty of Joseon Revive Eye Serum", visual="a small Korean eye serum pump tube with ginseng root beside it on a cream background, product photo"),
    "Look closely at the spelling": dict(shot="compare", rows="RETIN-A-L = check; RETIN-O-L = x"),
    "That single letter changes everything": dict(shot="host", note="ONE LETTER"),
    "Every vitamin A cream you buy": dict(shot="flow", rows="VITAMIN A; RETINOIC ACID; FRESH COLLAGEN"),
    "Standard retinol takes two slow": dict(shot="timeline", rows="RETINOL = 2 STEPS; RETINAL = 1 STEP; RETINOIC ACID = WORKS"),
    "Retinal sits just one step away": dict(shot="host", title="FASTER, GENTLER"),
    "Beauty of Joseon wraps its retinal": dict(shot="explain", title="LIPOSOMES", rows="drop = RETINAL; +ball = TINY FAT BUBBLE; check = GENTLE RELEASE"),
    "two percent retinal liposomes": dict(shot="big", rows="2% = LIPOSOMES; 0.02% = PURE RETINAL"),
    "That tiny lipid wrapper": dict(shot="scene", visual="microscopic view of glowing tiny lipid bubbles carrying golden vitamin drops into layers of skin, scientific 3D illustration"),
    "Right beside it sits ten percent": dict(shot="evidence", title="ALSO INSIDE", rows="10% GINSENG = jar; NIACINAMIDE = drop"),
    "all packed into a full thirty-milliliter": dict(shot="compare", rows="30 ML = $17 PUMP; 15 ML = $80 JAR"),
    "Respect how thin that area is": dict(shot="host", note="GO SLOW"),
    "Tap half a pea-sized drop": dict(shot="explain", title="HOW TO USE", rows="drop = HALF A PEA; calendar = 2-3 NIGHTS A WEEK; sun = SUNSCREEN EVERY MORNING"),
    "Once your eyes look rested": dict(shot="host"),
    "It isn't even a specific wrinkle": dict(shot="host", title="IT'S GRAVITY"),
    "The bounce along the lower cheeks": dict(shot="next", title="SIX OF THEM..."),
    # 5 COSRX peptide
    "That structural gap is exactly why": dict(item="5", title="THE BIG BOTTLE", name="COSRX THE 6 PEPTIDE SKIN BOOSTER", year="$15-24", find="COSRX The 6 Peptide Skin Booster Serum", visual="a large clear Korean peptide toner serum bottle on a white marble counter, product photo"),
    "Most prestige peptide serums": dict(shot="compare", rows="1 OZ = $90-180; 5 OZ = $15-24"),
    "COSRX stacked six distinct": dict(shot="tally", rows="drop x 6 = SIGNALING PEPTIDES"),
    "Think of peptides like quiet supervisors": dict(shot="scene", visual="a calm construction site at golden hour with supervisors in hard hats directing workers rebuilding a scaffold, cinematic"),
    "One signals fresh collagen": dict(shot="flow", rows="COLLAGEN + ELASTIN; SOFTER LINES; LESS REDNESS"),
    "Because the texture vanishes": dict(shot="host", note="ZERO STING"),
    "Set your expectations realistically": dict(shot="host", title="REALITY CHECK"),
    "COSRX publicly disclosed": dict(shot="big", rows="5 PPM = EACH KEY PEPTIDE"),
    "It is not an overnight facelift": dict(shot="host", stamp="FAIRY TALES"),
    "What it actually delivers": dict(shot="big", rows="8-12 = WEEKS; ~$3 = PER OUNCE"),
    "Before we cross into the top four": dict(shot="host", title="HOW DO THEY DO IT?"),
    "It isn't charity": dict(shot="host", note="NOT CHEAP STUFF"),
    "South Korea's domestic skincare market": dict(shot="scene", visual="a huge modern South Korean cosmetics contract laboratory with scientists in white coats and rows of serum filling machines, clean bright light"),
    "that spend billions perfecting": dict(shot="flow", rows="COSMAX + KOLMAR KOREA = factory; LUXURY WESTERN LABELS; KOREAN BRANDS"),
    "Add in a Seoul customer base": dict(shot="scene", visual="Korean women in a busy Seoul beauty store in Myeongdong reading the backs of skincare boxes carefully, bright shop lights"),
    "Speaking of overpriced fluff": dict(shot="host", title="TELL ME IN THE COMMENTS"),
    "Shoppers read those comments": dict(shot="host", note="WARNING BOARD"),
    "Because the four bottles left": dict(shot="next", title="THE TOP FOUR..."),
    # 4 Haruharu
    "Even when your skin is hydrated": dict(shot="host"),
    "Dead surface cells linger longer": dict(shot="explain", title="WHY SKIN GOES DULL", rows="clock = SLOWER TURNOVER; sun = SUNLIGHT + POLLUTION; +woman = DULL, TIRED FACE"),
    "Luxury counters love selling fermented": dict(shot="compare", rows="$120 = LUXURY ELIXIR; $17 = NUMBER FOUR"),
    "Number four does it for seventeen": dict(shot="host", note="$17"),
    "Number four is the Haruharu": dict(item="4", title="THE FERMENTED ONE", name="HARUHARU WONDER BLACK RICE SERUM", year="$17", find="Haruharu Wonder Black Rice serum", visual="a dark amber Korean serum bottle with black rice grains scattered beside it on a stone counter, product photo"),
    "Raw plant extracts often look": dict(shot="host", note="TOO BULKY"),
    "Korean chemists solved that": dict(shot="flow", rows="BLACK RICE; FERMENTED BY MICROBES; TINY ANTIOXIDANTS"),
    "Haruharu Wonder pairs that": dict(shot="evidence", title="ALSO INSIDE", rows="HYALURONIC ACID = drop; BAMBOO SHOOT = jar; ADENOSINE = flask"),
    "an ingredient officially recognized": dict(shot="scene", visual="close-up of a dark amber serum drop sinking smoothly into soft skin, macro photo, warm light"),
    "Just glance at the ingredient list": dict(shot="compare", rows="ORIGINAL = LAVENDER OIL; FRAGRANCE-FREE = check"),
    "If your skin flushes": dict(shot="host", stamp="FRAGRANCE-FREE"),
    "Now, if fermented skin science": dict(shot="host", title="THE FAMOUS BROWN BOTTLE"),
    "For decades, Estée Lauder's": dict(shot="big", rows="$125 = 1.7 OZ BROWN BOTTLE"),
    "Millions of loyal buyers assumed": dict(shot="host", note="UNTOUCHABLE?"),
    "South Korea built a direct challenger": dict(shot="next", title="ONE FIFTH THE PRICE..."),
    # 3 Missha
    "Number three is the MISSHA": dict(item="3", title="THE CHALLENGER", name="MISSHA NIGHT REPAIR AMPOULE 5X", year="$22-31", find="Missha Time Revolution Night Repair Ampoule", visual="a purple glass Korean night repair ampoule bottle with dropper on a dark vanity at night, product photo"),
    "Flip the purple bottle over": dict(shot="big", rows="77.2% = FERMENTED EXTREME BIOME"),
    "built around ten probiotic ferments": dict(shot="tally", rows="germ x 10 = PROBIOTIC FERMENTS"),
    "Around that probiotic engine": dict(shot="evidence", title="ALSO INSIDE", rows="NIACINAMIDE = drop; SQUALANE = jar; PEPTIDES = flask"),
    "leaving out mineral oil": dict(shot="host", note="NO SILICONES, NO PARABENS"),
    "While you sleep, your skin temperature": dict(shot="scene", visual="a peaceful middle-aged woman asleep on a soft white pillow in a dim bedroom, gentle moonlight, calm"),
    "Putting a concentrated probiotic": dict(shot="beforeafter", find="tired woman face morning | glowing woman face morning", rows="BEFORE; AFTER", visual="a tired mature woman's face in the morning | the same woman with calm smooth glowing skin in the morning"),
    "Missha skipped synthetic perfume": dict(shot="host", note="PATCH TEST IF ROSACEA"),
    "For everyone else, keeping nearly": dict(shot="big", rows="~$100 = SAVED EVERY REFILL", stamp="EASY CALL"),
    "Look back at numbers seven": dict(shot="host", title="ONE GLARING HOLE"),
    "Every bottle so far": dict(shot="flow", rows="SNAIL; RETINAL; PEPTIDES; BLACK RICE"),
    "If you apply active serums": dict(shot="explain", title="UNSEALED SERUM", rows="drop = SERUM ON; fire = DRY INDOOR HEAT; +x = GONE BY MIDNIGHT"),
    "Department stores exploit this": dict(shot="compare", rows="$72 = PERFUMED CREAM; $350 = PETROLEUM JELLY JAR"),
    # 2 Dynasty Cream
    "Number two replaces both": dict(item="2", title="THE SEAL", name="BEAUTY OF JOSEON DYNASTY CREAM", year="$24-32", find="Beauty of Joseon Dynasty Cream", visual="a white Korean face cream jar with a gold lid, opened to show rich cream, on a marble counter, product photo"),
    "This was the very first flagship": dict(shot="host", note="THE FIRST ONE"),
    "Look at what is missing": dict(shot="evidence", title="LEFT OUT", rows="SILICONES = x; SYNTHETIC PERFUME = x; LIMONENE + LINALOOL = x"),
    "In their place sit four": dict(shot="tally", rows="check x 4 = QUIET WORKHORSES"),
    "amino-acid-rich rice bran water": dict(shot="flow", rows="RICE BRAN WATER; GINSENG ROOT WATER; 2% NIACINAMIDE; SQUALANE"),
    "If your skin leans combination": dict(shot="scene", visual="a woman warming a small dot of white face cream between her fingertips before pressing it onto her cheek, close-up, bright bathroom"),
    "if your skin is dry and post-menopausal": dict(shot="host", note="BARRIER EXHALED"),
    # 1 Medicube
    "That brings us to number one": dict(shot="next", title="THE PINK ONE..."),
    "Just a year ago, if you wanted": dict(shot="compare", rows="SEOUL CLINIC = $100s / VISIT; PRESTIGE = $150+"),
    "In June of 2026, Medicube": dict(shot="states", place="California; Texas; Florida; New York; Illinois", title="~3,000 WALMART STORES", rows="IN STORES; IN STORES; IN STORES; IN STORES; IN STORES"),
    "Number one is the Medicube": dict(item="1", title="THE CLINIC MOLECULE", name="MEDICUBE PDRN PINK PEPTIDE SERUM", year="$13-21", find="Medicube PDRN Pink Peptide Serum", visual="a pink glass Korean serum dropper bottle glowing translucent pink on a white counter, product photo"),
    "The headline active on the front": dict(shot="big", rows="10,000 PPM = 1% SALMON PDRN"),
    "Before that sounds strange": dict(shot="host", note="SALMON DNA?!"),
    "purified salmon DNA fragments": dict(shot="big", rows="~95% = SIMILAR TO HUMAN DNA"),
    "Now keep both feet planted": dict(shot="host", title="KEEP IT REAL"),
    "No topical serum travels": dict(shot="compare", rows="CLINIC NEEDLE = DEEP; $19 SERUM = SURFACE", stamp="NOT FILLER"),
    "What makes this Medicube bottle": dict(shot="host", note="NOT HYPE"),
    "Inside the exact same bottle": dict(shot="evidence", title="STACKED UNDERNEATH", rows="5 PEPTIDES = flask; COENZYME Q10 = drop; VITAMIN B12 = pill"),
    "Even if you ignored": dict(shot="big", rows="10x = PRESTIGE PRICE"),
    "One quick label check": dict(shot="host", note="LIGHT FRAGRANCE"),
    "For dry, dull, or aging skin": dict(shot="host", stamp="NUMBER ONE"),
    # outro
    "You never need all seven": dict(shot="host", title="DON'T USE ALL SEVEN"),
    "Pick the single bottle": dict(shot="flow", rows="CROW'S FEET = EYE SERUM; SLACKNESS = MISSHA / MEDICUBE; DRY BY LUNCH = DYNASTY CREAM"),
    "Just don't make the silent mistake": dict(shot="host", note="THE JAWLINE"),
    "Because the skin on your neck": dict(shot="scene", visual="close-up of a mature woman's neck and hands with thin crepey skin, soft natural window light, realistic"),
    "In our next investigation": dict(shot="compare", rows="$14 = DRUGSTORE BOTTLE; $84 = LUXURY CREAM"),
    "Click the video on your screen": dict(shot="host"),
}


def pieces(sent):
    """A long sentence cut after em dashes / semicolons (pieces of 9+ words), the words unchanged."""
    if len(sent.split()) <= 22:
        return [sent]
    parts = re.split(r"(?<=[—;])\s*", sent)
    out = []
    for p in parts:
        if out and (len(out[-1].split()) < 9 or len(p.split()) < 6):
            out[-1] += ("" if out[-1].endswith("—") else " ") + p
        else:
            out.append(p)
    return [p for p in out if p.strip()]


def main():
    text = (HERE / f"{NAME}.txt").read_text(encoding="utf-8").split("\n", 2)[2]
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text)) if s.strip()]
    out, used = [], set()
    for s in sents:
        for piece in pieces(s):
            row = {c: "" for c in COLS}
            row["line"] = piece
            for k, cells in A.items():
                if piece.startswith(k) and k not in used:
                    row.update(cells)
                    used.add(k)
                    break
            out.append(row)
    out.append(dict({c: "" for c in COLS}, shot="thumbnail", title="$17 VS $150 | KOREAN SERUMS",
                    visual="{host} looking amazed at the camera, holding up a small pink serum dropper bottle, her beauty shelves behind her"))
    missing = [k for k in A if k not in used]
    with open(HERE / f"{NAME}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(out)
    print(f"{len(out) - 1} rows, {len(used)} with cards; not matched: {missing}")


if __name__ == "__main__":
    main()
