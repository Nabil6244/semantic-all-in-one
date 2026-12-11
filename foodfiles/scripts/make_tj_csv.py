"""Builds foodfiles/scripts/trader_joes_swaps.csv from trader_joes_swaps.txt (Skin Care, host: Mia, female).
Exactly 5 host lines (<= 12 words = one 5 s Flow clip each), the first at 0 s; every opening row and every row right
after a #N card carries its own card; any other row without a card becomes a Flow scene of what the line says.
Run with --clips 5.

  python3 foodfiles/scripts/make_tj_csv.py
"""
import csv
from pathlib import Path

from make_skincare_csv import COLS, pieces, re

HERE = Path(__file__).resolve().parent
NAME = "trader_joes_swaps"
SCENE_LOOK = "realistic lifestyle photo, soft natural light"

A = {
    # cold open - host 1 at 0 s
    "Picture two shopping bags": dict(shot="photo", visual="two shopping bags side by side on a bright kitchen counter, a glossy black department-store bag and a brown paper grocery bag, realistic photo"),
    "Inside the glossy department-store bag": dict(shot="photo", visual="a glossy black department-store shopping bag on a white kitchen counter with luxury skincare boxes peeking out, soft light"),
    "an eye cream, a daily sunscreen": dict(shot="flow", rows="EYE CREAM; SUNSCREEN; RETINOL; GEL MOISTURIZER; CLEANSING OIL; HAND BALM; FACIAL OIL; $185 SERUM"),
    "Total at the register: five hundred": dict(shot="big", rows="$569 = LUXURY BAG", stamp="RECEIPT"),
    "Inside the brown paper Trader Joe's bag": dict(shot="photo", visual="a brown paper grocery bag on a kitchen counter with eight small skincare bottles and tubes standing beside it, bright kitchen"),
    # host 2
    "Total at the register: sixty-two": dict(shot="big", rows="$62.92 = GROCERY BAG", stamp="RECEIPT"),
    "That is five hundred and six dollars": dict(shot="compare", rows="$569 = LUXURY COUNTER; $62.92 = GROCERY BAG", stamp="$506 SAVED"),
    "including one six-dollar-and-ninety-nine-cent": dict(shot="compare", rows="$72 = SEPHORA OIL; $6.99 = SAME INGREDIENT"),
    "Before we pull the first bottle": dict(shot="photo", visual="a hand reaching into a brown paper grocery bag on a kitchen counter, close-up"),
    "Trader Joe's does not own Parisian": dict(shot="compare", rows="PARIS LABS = x; MYSTERY SLUDGE = x"),
    "Over eighty percent of what sits": dict(shot="big", rows="80%+ = PRIVATE LABEL"),
    "formulated by major, high-volume": dict(shot="flow", rows="BIG CONTRACT MAKER = factory; NDA = lock; GROCERY LABEL = bag"),
    "Because Trader Joe's pays zero": dict(shot="explain", title="WHERE THE PRICE GOES", rows="star = CELEBRITY ADS; tv = TV COMMERCIALS; shop = MARBLE COUNTERS; x = NEVER TOUCHES YOUR SKIN"),
    "Still, not every cheap grocery-store dupe": dict(shot="evidence", title="FAKE DUPES", rows="SAME BOTTLE COLOUR = warning; GUTTED FORMULA = x"),
    "So here is the three-second mirror test": dict(shot="big", rows="3 SECONDS = THE MIRROR TEST"),
    "Flip both bottles around": dict(shot="explain", title="THE MIRROR TEST", rows="hand = FLIP BOTH BOTTLES; list = FIRST 5 INGREDIENTS; sun = SUNSCREEN: DRUG FACTS BOX"),
    "If the core functional base matches": dict(shot="evidence", title="SAME BASE, SAME ORDER", rows="REAL RIVAL = check"),
    "If the luxury active was swapped": dict(shot="evidence", title="WATER + FRAGRANCE", rows="PUT IT BACK = x"),
    "We ran that exact audit": dict(shot="big", rows="$0 = SAVED SO FAR", stamp="LIVE TAB"),
    "starting at zero dollars saved": dict(shot="next", title="A $30 PUNCHLINE..."),
    "Every winter, millions of shoppers": dict(shot="scene", visual="a silver metal tube of French shea butter hand cream on a white marble shelf, product photo"),
    "What actually makes that French tube": dict(shot="scene", visual="cracked dry aging knuckles in winter light, close-up, realistic"),
    "it is one specific benchmark": dict(shot="big", rows="20% = PURE SHEA BUTTER", stamp="BENCHMARK"),
    # 8 hand cream
    "Two aisles away from the bananas": dict(item="8", title="THE $30 TWIN", name="TRADER JOE'S ULTRA MOISTURIZING HAND CREAM", year="$4.99", visual="a small metal tube of shea butter hand cream on a wooden grocery shelf, product photo"),
    "Flip the metal tube over.": dict(shot="browser", title="BACK OF THE TUBE", name="INGREDIENTS", rows="*20% Shea Butter*, Vitamin E, Coconut Oil, Hemp Seed Oil"),
    "Same twenty percent pure shea butter": dict(shot="compare", rows="20% SHEA = L'OCCITANE $30; 20% SHEA = TRADER JOE'S $4.99"),
    "L'Occitane wraps its balm": dict(shot="compare", rows="HEAVY PERFUME = L'OCCITANE; LIGHT HERBAL = TRADER JOE'S"),
    "if you battle strict fragrance allergies": dict(shot="scene", visual="a woman dabbing a tiny dot of hand cream on the inside of her wrist, close-up"),
    # host 3
    "Otherwise, one five-dollar swap": dict(shot="host", stamp="+$25"),
    "Our live tab: twenty-five dollars": dict(shot="big", rows="$25 = SAVED", stamp="LIVE TAB"),
    "Washing your hands dries out": dict(shot="scene", visual="a woman in her fifties washing her face with foaming cleanser at a bathroom sink"),
    "Foaming gel washes rip out": dict(shot="explain", title="FOAMING WASH", rows="drop = STRIPS SURFACE LIPIDS; fire = RED, TIGHT, PAPERY; clock = 10 MINUTES"),
    "That is why prestige brands like Tatcha": dict(shot="big", rows="$50 = LUXURY CLEANSING OIL"),
    # 7 cleansing oil
    "At Trader Joe's, number seven": dict(item="7", title="THE OIL-TO-MILK MELT", name="TRADER JOE'S SPA FACIAL CLEANSING OIL", year="$6.99", visual="a clear pump bottle of golden facial cleansing oil on a bathroom counter, product photo"),
    "Zero harsh sulfates.": dict(shot="evidence", title="SULFATES", rows="0 = HARSH SULFATES"),
    "Just a cushiony botanical oil blend": dict(shot="flow", rows="ARGAN OIL; MEADOWFOAM SEED OIL; GENTLE EMULSIFIER"),
    "Massage two pumps directly": dict(shot="explain", title="HOW TO USE", rows="drop = 2 PUMPS ON DRY SKIN; hand = MASSAGE OFF MAKEUP; water = TURNS TO MILK"),
    "One smart caution if you still get": dict(shot="evidence", title="CLOGGED PORES?", rows="COCONUT OILS = warning; RINSE WITH WATER CLEANSER = check"),
    "For dry, mature faces that sting": dict(shot="big", rows="$68 = SAVED", stamp="LIVE TAB"),
    "Once your skin is clean": dict(shot="scene", visual="extreme close-up of the thin skin under a mature woman's eye, soft natural light, realistic"),
    "That skin is tissue-paper thin": dict(shot="explain", title="UNDER-EYE SKIN", rows="drop = TISSUE-PAPER THIN; x = ALMOST ZERO OIL GLANDS; down = CONCEALER CRACKS"),
    "Department stores exploit that": dict(shot="compare", rows="$58 = BOBBI BROWN EYE BASE; $60 = KIEHL'S EYE CREAM"),
    # 6 eye cream
    "Number six stops midday concealer": dict(item="6", title="NO MORE CREASING", name="TRADER JOE'S SUPREME HYDRATING EYE CREAM", year="$5.99", visual="a tiny white tube of hydrating eye cream on a vanity, product photo"),
    "Here is why sensitive eyes": dict(shot="evidence", title="FRAGRANCE", rows="0 = ADDED FRAGRANCE"),
    "Trader Joe's left fragrance out": dict(shot="flow", rows="MARULA OIL; JOJOBA; ALOE; VITAMIN E"),
    "Tap a grain-of-rice dot": dict(shot="explain", title="HOW TO USE", rows="drop = GRAIN OF RICE; hand = TAP ON ORBITAL BONE; clock = WAIT 60 SECONDS"),
    "Our running savings just crossed": dict(shot="big", rows="$120 = SAVED", stamp="TRIPLE DIGITS"),
    "Thick creams feel heavy": dict(shot="compare", rows="THICK CREAM = TOO HEAVY; WATERY LOTION = GONE BY LUNCH"),
    "Clinique built a forty-six-dollar": dict(shot="big", rows="$46 = LUXURY GEL-CREAM"),
    # 5 gel moisturizer
    "Number five mirrors that cloud-like": dict(item="5", title="THE GEL-CREAM BOUNCE", name="TRADER JOE'S ULTRA HYDRATING GEL MOISTURIZER", year="$8.99", visual="an open jar of translucent gel moisturizer on a white bathroom shelf, product photo"),
    "Unscrew the lid and the translucent": dict(shot="photo", visual="fingertips touching a translucent bouncy gel moisturizer in an open jar, macro close-up"),
    "Inside sits a completely fragrance-free": dict(shot="flow", rows="ALOE JUICE; SQUALANE; GREEN TEA"),
    "zero heavy waxes, zero perfume": dict(shot="tally", rows="x x 3 = WAXES, PERFUME, PILLING"),
    "If your skin is severely parched": dict(shot="explain", title="DRY WINTER SKIN", rows="water = DAMP SKIN; drop = GEL FIRST; jar = NIGHT CREAM ON TOP"),
    "That brings our live checkout": dict(shot="big", rows="$157 = SAVED", stamp="LIVE TAB"),
    "Pause right before we step": dict(shot="next", title="THE AISLE TRAP..."),
    "because if you want to shop": dict(shot="scene", visual="a grocery store wooden shelf of colourful body butters and holiday gift sets, realistic store photo"),
    # host 4
    "Not everything on that wooden shelf": dict(shot="host", note="AISLE TRAP"),
    "Trader Joe's famous seasonal scented": dict(shot="evidence", title="SCENTED BODY BUTTERS", rows="HIGH FRAGRANCE = warning; REDNESS + ITCH = x"),
    "Even trickier, Trader Joe's rotates": dict(shot="evidence", title="LIMITED DROPS", rows="COSTS UP = PULLED, NOT MARKED UP"),
    "Every single bottle in our final four": dict(shot="big", rows="~$350 = FROM THE FINAL FOUR"),
    "Before we crack open the disclosed": dict(shot="flow", rows="$10 RETINOL; $72 SHOCK; CLEAR SPF CLONE; $185 SHOWDOWN"),
    # host 5
    "Now look at the gap numbers": dict(shot="host", title="THE GAP"),
    "Every bottle so far cleanses": dict(shot="tally", rows="check x 3 = CLEANSE, SOFTEN, HYDRATE"),
    "not one of them actually speeds up": dict(shot="evidence", title="CELL TURNOVER", rows="NEW COLLAGEN = x"),
    "Prestige brands charge seventy-four": dict(shot="compare", rows="$74 = DRUNK ELEPHANT RETINOL; $88 = RETINOL REFORM"),
    # 4 retinol
    "Number four brings transparent": dict(item="4", title="THE DISCLOSED RETINOL", name="TRADER JOE'S RETINOL NIGHT SERUM", year="$9.99", visual="a small amber pump bottle of retinol night serum on a nightstand, product photo"),
    "Look right on the front of the box": dict(shot="big", rows="0.3% = ENCAPSULATED RETINOL", stamp="ON THE BOX"),
    "Most eighty-dollar luxury retinol": dict(shot="compare", rows="\"RETINOL COMPLEX\" = HIDDEN %; 0.3% = PRINTED"),
    "Dermatologists routinely call": dict(shot="big", rows="0.3% = THE SWEET SPOT"),
    "strong enough to visibly smooth": dict(shot="explain", title="0.3% RETINOL", rows="calendar = 12 WEEKS; check = SMOOTHER TEXTURE; +ball = SLOW-RELEASE CAPSULES"),
    "If you already tolerate prescription": dict(shot="evidence", title="ON TRETINOIN?", rows="A STEP DOWN = x"),
    "For everyone else who quit harsh": dict(shot="explain", title="HOW TO USE", rows="drop = 1 PEA ON DRY SKIN; calendar = 2-3 NIGHTS A WEEK; sun = SUNSCREEN EVERY MORNING"),
    "Swapping an eighty-eight-dollar": dict(shot="big", rows="$235 = SAVED", stamp="LIVE TAB"),
    "And if that already makes": dict(shot="next", title="THE $72 SECRET..."),
    "Walk into Sephora and pick up": dict(shot="big", rows="$72 = ONE OUNCE OF MARULA OIL"),
    "Flip the box around to read": dict(shot="browser", title="BACK OF THE $72 BOX", name="INGREDIENTS", rows="*100% Unrefined Marula Seed Oil*"),
    # 3 marula oil
    "Now pick up number three": dict(item="3", title="THE ONE-INGREDIENT SHOCK", name="TRADER JOE'S 100% PURE MARULA FACIAL OIL", year="$6.99", visual="a small glass dropper bottle of golden marula facial oil on a vanity, product photo"),
    "Flip the bottle around.": dict(shot="browser", title="BACK OF THE $6.99 BOTTLE", name="INGREDIENTS", rows="*100% Pure Cold-Pressed Marula Seed Oil*"),
    "One single ingredient": dict(shot="compare", rows="100% MARULA = $72; 100% MARULA = $6.99", stamp="SAME"),
    "Marula oil works wonders": dict(shot="flow", rows="OMEGA-9 OLEIC ACID; VITAMIN E; SEALS THE BARRIER"),
    "For dry mature skin, though": dict(shot="big", rows="$65 = PACKAGING THEATER"),
    "One seven-dollar bottle shoots": dict(shot="big", rows="$300 = SAVED", stamp="LIVE TAB"),
    "Only two bottles remain": dict(shot="next", title="SOLD OUT BY MORNING..."),
    "For years, Supergoop's Unseen": dict(shot="flow", rows="NO WHITE CAST; NO GREASE; CLEAR VELVET GEL"),
    # 2 sunscreen
    "Number two is Trader Joe's Daily": dict(item="2", title="THE CLEAR SPF CLONE", name="TRADER JOE'S DAILY FACIAL SUNSCREEN SPF 40", year="$8.99", visual="a slim white tube of clear facial sunscreen gel SPF 40 on a sunny windowsill, product photo"),
    "Run our three-second mirror test": dict(shot="browser", title="DRUG FACTS · BOTH TUBES", name="ACTIVE INGREDIENTS", rows="*Avobenzone*, *Homosalate*, *Octisalate*, *Octocrylene*"),
    "Same SPF 40.": dict(shot="compare", rows="SPF 40 = SUPERGOOP $40; SPF 40 = TRADER JOE'S $8.99"),
    "Same forty-minute water resistance.": dict(shot="big", rows="40 MIN = WATER RESISTANT"),
    "And the exact same four FDA-regulated": dict(shot="tally", rows="sun x 4 = SAME UV FILTERS"),
    "Just give that velvety gel": dict(shot="explain", title="HOW TO USE", rows="clock = WAIT 2 MINUTES; drop = THEN FOUNDATION; eye = MINERAL STICK AROUND EYES"),
    "Because sunscreen is the single": dict(shot="big", rows="$31 x 12 = EVERY YEAR"),
    "bringing our single-basket savings": dict(shot="big", rows="$331 = SAVED", stamp="LIVE TAB"),
    "Now we reach number one": dict(shot="next", title="THE $185 SHOWDOWN..."),
    # 1 antioxidant serum
    "Number one is Trader Joe's Nourish": dict(item="1", title="THE $185 SHOWDOWN", name="TRADER JOE'S NOURISH ANTIOXIDANT FACIAL SERUM", year="$9.99", visual="a white pump bottle of antioxidant facial serum on a bright bathroom counter, product photo"),
    "Look at why this comparison matters": dict(shot="photo", visual="a woman in her fifties looking closely at her skin in a bright bathroom mirror"),
    "SkinCeuticals earned its fame": dict(shot="flow", rows="15% L-ASCORBIC ACID; VITAMIN E; FERULIC ACID; LOW pH"),
    "That patent expired in March": dict(shot="big", rows="MARCH 2025 = PATENT EXPIRED"),
    "First, that low acidic pH": dict(shot="evidence", title="FLAW 1", rows="STINGS THIN SKIN = x"),
    "Second, raw vitamin C oxidizes": dict(shot="evidence", title="FLAW 2", rows="TURNS ORANGE, LOSES STRENGTH = x"),
    "Instead of an unstable dropper": dict(shot="flow", rows="STABILIZED VITAMIN C; VITAMIN E; RESVERATROL; GREEN TEA"),
    "Look at our final checkout receipt": dict(shot="compare", rows="$569 = LUXURY COUNTER; $62.92 = TRADER JOE'S", stamp="$506 SAVED"),
    "five hundred and six dollars saved": dict(shot="big", rows="$506 = SAVED IN ONE TRIP"),
    "Independent laboratory testing": dict(shot="compare", rows="SPF 50 = ON THE LABEL; <SPF 25 = IN THE LAB", stamp="FAILED"),
}


def main():
    text = (HERE / f"{NAME}.txt").read_text(encoding="utf-8").split("\n", 2)[2]
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text)) if s.strip()]
    out, used, auto = [], set(), 0
    for s in sents:
        for piece in pieces(s):
            row = {c: "" for c in COLS}
            row["line"] = piece
            for k, cells in A.items():
                if piece.startswith(k) and k not in used:
                    row.update(cells)
                    used.add(k)
                    break
            if not row["shot"] and not row["item"]:      # never a bare row: bare rows default to the host
                row.update(shot="scene", visual=f"{piece.rstrip('.—;')}, {SCENE_LOOK}")
                auto += 1
            out.append(row)
    out.append(dict({c: "" for c in COLS}, shot="thumbnail", title="$569 VS $62 | TRADER JOE'S",
                    visual="{host} holding up a brown paper grocery bag of skincare bottles, smiling at the camera, her beauty shelves behind her"))
    missing = [k for k in A if k not in used]
    hosts = [r["line"] for r in out if r["shot"] == "host"]
    with open(HERE / f"{NAME}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(out)
    print(f"{len(out) - 1} rows, {len(used)} hand cards, {auto} auto scenes, {len(hosts)} host; not matched: {missing}; "
          f"long host: {[h for h in hosts if len(h.split()) > 12]}")


if __name__ == "__main__":
    main()
