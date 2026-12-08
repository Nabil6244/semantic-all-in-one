"""Builds foodfiles/scripts/crepey_skin_lotions.csv from crepey_skin_lotions.txt (Skin Care, host: Mia, female).
Exactly 5 host lines (each <= 12 words = one 5 s Flow clip); every other opening row and every row right after a
#N card carries its own card, so host_rhythm adds no extra host lines. Run with --clips 5.

  python3 foodfiles/scripts/make_crepey_csv.py
"""
import csv
from pathlib import Path

from make_skincare_csv import COLS, pieces, re

HERE = Path(__file__).resolve().parent
NAME = "crepey_skin_lotions"

A = {
    # cold open (host 1 = first line)
    "You catch a glimpse of your forearm": dict(shot="photo", visual="a woman's bare forearm in harsh afternoon sunlight through a window, the thin skin looking finely crinkled like tissue paper, realistic close-up"),
    "or glance down at your upper chest": dict(shot="scene", visual="a woman in her fifties glancing down at her upper chest in a dressing-room mirror under bright fitting-room lights, realistic photo"),
    "and suddenly the skin looks like finely": dict(shot="scene", visual="extreme macro close-up of thin crepey forearm skin with fine crinkled texture like tissue paper, harsh afternoon sunlight, realistic"),
    "So you do what millions of women": dict(shot="scene", visual="a hand scooping thick white body butter from a round jar, bathroom counter, soft light, product photo"),
    "When that fails, you step up": dict(shot="compare", rows="$12 = BODY BUTTER; $84 = PRESTIGE FIRMING TUBE"),
    "Yet three months later": dict(shot="compare", rows="$84 = LUXURY TUBE; $14 = DRUGSTORE BOTTLE", stamp="BIOPSY PROOF"),
    "Here is the biological reason": dict(shot="big", rows="50+ = WHERE BODY LOTIONS FAIL", stamp="WHY"),
    "Compared to your face, the skin": dict(shot="flow", rows="FOREARMS; NECK; UPPER CHEST; SHINS = ALMOST ZERO OIL GLANDS"),
    "and it has absorbed decades": dict(shot="explain", title="SUN DAMAGE", rows="sun = DECADES OF SUNLIGHT; down = DEEP ELASTIN; +x = SHREDDED FIBERS"),
    "When estrogen drops after menopause": dict(shot="explain", title="AFTER MENOPAUSE", rows="drop = ESTROGEN FALLS; down = COLLAGEN LOST FASTER"),
    "Smearing thick, perfumed body butter": dict(shot="explain", title="WET PAPER TOWEL", rows="drop = THICK BODY BUTTER; down = SAGGING SKIN UNDERNEATH; x = NO REAL SUPPORT"),
    "It smooths the surface for twenty": dict(shot="big", rows="20 MIN = THEN IT COLLAPSES", stamp="SURFACE ONLY"),
    "Before we count down all seven": dict(shot="flow", rows="7 FORMULAS; $10 SLEEPER BY THE FOOT CREAMS; 4 BARRIER BUILDERS"),
    # host 2
    "do a three-second check": dict(shot="host", note="3-SECOND CHECK"),
    "Rest your forearm flat on a table": dict(shot="explain", title="THE PINCH TEST", rows="hand = FOREARM FLAT; +drop = PINCH 2 SECONDS; check = LET GO"),
    "If it snaps flat instantly": dict(shot="evidence", title="SNAPS FLAT", rows="COLLAGEN HOLDING = check"),
    "If that tiny ridge lingers": dict(shot="evidence", title="RIDGE LINGERS", rows="NEEDS MORE THAN GREASE = warning"),
    "It needs specific molecules": dict(shot="big", rows="CLINICAL MOLECULES = PHYSICAL RENEWAL"),
    "We put seven of the most heavily": dict(shot="scene", visual="seven body lotion bottles and tubes lined up on a white lab bench under a microscope lamp, clean studio photo"),
    "judging every bottle on active": dict(shot="flow", rows="ACTIVE CONCENTRATION; BIOPSY DATA; IRRITATION RISK; COST PER OUNCE"),
    "We are starting at number seven": dict(shot="next", title="THE PRICIEST TUBE..."),
    "a prestige tube owned by L'Oréal": dict(shot="big", rows="~$17 = PER OUNCE", stamp="SENSORY TRICK"),
    # 7 SkinCeuticals
    "That tube is SkinCeuticals": dict(item="7", title="THE EXPENSIVE CHILL", name="SKINCEUTICALS BODY TIGHTENING CONCENTRATE", year="$84-90", find="SkinCeuticals Body Tightening Concentrate", visual="a sleek white and grey luxury body firming cream tube on a marble counter, product photo"),
    "Because SkinCeuticals holds legendary": dict(shot="compare", rows="FACE CREAMS = LEGENDARY; BODY TUBE = SAME FIREPOWER?"),
    "Flip that eighty-four-dollar tube": dict(shot="browser", title="BACK PANEL · INGREDIENTS", name="INGREDIENTS", rows="Water, *Alcohol Denat.*, *Menthyl Lactate*, Glycerin..."),
    "a cooling compound that creates": dict(shot="explain", title="MENTHYL LACTATE", rows="snow = INSTANT CHILL; +check = FEELS TIGHT; x = NOT LIFTING"),
    "That physical tingle tricks": dict(shot="explain", title="THE ALCOHOL", rows="drop = SURFACE MOISTURE; fire = EVAPORATES; down = DRIER SKIN"),
    "It does include tripeptide-33": dict(shot="evidence", title="BIOPSY STUDIES", rows="0 = INDEPENDENT"),
    "and covering your arms and neck": dict(shot="big", rows="<3 WEEKS = ONE 5-OZ TUBE"),
    # host 3
    "You are paying prestige facial prices": dict(shot="host", stamp="EXPENSIVE CHILL"),
    "If spending eighty-four dollars": dict(shot="next", title="AS SEEN ON TV..."),
    # 6 Crepe Erase
    "Number six is Crepe Erase": dict(item="6", title="THE TV COMMERCIAL JAR", name="CREPE ERASE ADVANCED BODY REPAIR TREATMENT", year="$60-80", find="Crepe Erase Advanced Body Repair Treatment", visual="a white and gold jar of body repair cream on a bathroom shelf, product photo"),
    "Here is how those glossy television": dict(shot="flow", rows="PETROLATUM; DIMETHICONE; OLIVE OIL; SHEA BUTTER = FILL THE GROOVES"),
    "petrolatum, dimethicone, olive oil": dict(shot="scene", visual="studio light bouncing off smooth shiny moisturised arm skin, glossy beauty commercial look, close-up"),
    "The supposed anti-aging breakthrough": dict(shot="flow", rows="TRUFIRM COMPLEX = DILL + APPLE + SAGE"),
    # host 4
    "Cosmetic chemists call this": dict(shot="big", rows="BLACK BOX = THE CLAIM", stamp="UNPROVEN"),
    "Because the blend is proprietary": dict(shot="evidence", title="PEER-REVIEWED HUMAN TRIALS", rows="0 = INDEPENDENT"),
    "The moment you step into the shower": dict(shot="scene", visual="water from a shower running over a woman's forearm, droplets on skin, realistic bathroom photo"),
    # host 5
    "At least Crepe Erase keeps": dict(shot="host", note="NO PERFUME"),
    "Number five charges nearly fifty": dict(shot="next", title="THE VIRAL YELLOW TUB..."),
    # 5 Sol de Janeiro
    "Number five is the Sol de Janeiro": dict(item="5", title="THE TROPICAL RESORT SMELL", name="SOL DE JANEIRO BRAZILIAN BUM BUM CREAM", year="$48", find="Sol de Janeiro Brazilian Bum Bum Cream", visual="a bright yellow tub of body cream on a sunny vanity, product photo"),
    "Mature shoppers frequently pick": dict(shot="explain", title="GUARANA CAFFEINE", rows="leaf = GUARANA; drop = NATURAL CAFFEINE"),
    "Caffeine does temporarily constrict": dict(shot="big", rows="BEFORE LUNCH = FIRMING FADES"),
    "The real issue is what rides": dict(shot="browser", title="BACK PANEL · INGREDIENTS", name="INGREDIENTS", rows="*Parfum*, *Benzyl Salicylate*, *Coumarin*, *Limonene*, *Linalool*"),
    "four individual fragrance compounds": dict(shot="tally", rows="warning x 4 = FLAGGED ALLERGENS"),
    "After menopause, skin grows": dict(shot="explain", title="MICRO-INFLAMMATION", rows="drop = THINNER SKIN; fire = FRAGRANCE ALLERGENS; down = COLLAGEN BREAKDOWN"),
    "That brings us to the final bottle": dict(shot="next", title="ON THE FRONT LABEL..."),
    # 4 Palmer's
    "Number four is Palmer's": dict(item="4", title="THE PROTEINS THAT CAN'T GET IN", name="PALMER'S COCOA BUTTER FIRMING BUTTER", year="$10-12", find="Palmer's Cocoa Butter Formula", visual="a jar of cocoa butter firming body cream in a pharmacy aisle, product photo"),
    "Look at the front label": dict(shot="flow", rows="COLLAGEN; ELASTIN; COCOA BUTTER; COENZYME Q10"),
    "In skin biology, though": dict(shot="big", rows="500 DALTONS = THE SIZE LIMIT", stamp="RULE"),
    "molecules larger than five hundred": dict(shot="explain", title="THE 500-DALTON RULE", rows="ball = BIG MOLECULE; x = BARRIER BLOCKS IT"),
    "Topical collagen and elastin": dict(shot="compare", rows="500 = SKIN LIMIT; 100,000+ = COLLAGEN"),
    "Palmer's does a decent job": dict(shot="evidence", title="GOOD FOR", rows="ELBOWS + HEELS = check; CREPEY SKIN = x"),
    "Stop and look closely": dict(shot="flow", rows="#7 COATS; #6 FILLS; #5 SWELLS; #4 SITS ON TOP"),
    "Whether you spend eighty-four": dict(shot="compare", rows="$84 = LUXURY; $10 = DRUGSTORE", stamp="SURFACE SMOOTHERS"),
    "Now consider a landmark": dict(shot="headline", title="J AM ACAD DERMATOL", rows="*12% lactic acid* thickened the *epidermis and dermis*"),
    "Researchers tested two concentrations": dict(shot="explain", title="THE STUDY", rows="calendar = TWICE DAILY, 3 MONTHS; flask = 5% VS 12%; check = TISSUE BIOPSIES"),
    "The five-percent strength": dict(shot="compare", rows="5% = SURFACE ONLY; 12% = THICKER SKIN"),
    "The twelve-percent strength": dict(shot="big", rows="12% = THE CLINICAL LINE", stamp="THICKER"),
    "Let's step into the three formulas": dict(shot="next", title="THE REBUILDERS..."),
    # 3 Gold Bond
    "Number three is Gold Bond": dict(item="3", title="THE GENTLE ONE", name="GOLD BOND AGE RENEW CREPE CORRECTOR", year="$12-17", find="Gold Bond Age Renew Crepe Corrector Body Lotion", visual="a white and gold pump bottle of body lotion on a bathroom counter, product photo"),
    "Gold Bond stripped out synthetic": dict(shot="flow", rows="UREA + HYDROXYETHYL UREA; GLYCERIN; NIACINAMIDE; FATTY ACIDS"),
    "Here is why urea is one": dict(shot="big", rows="UREA = DERMATOLOGY'S WORKHORSE"),
    "At moderate levels, urea acts": dict(shot="explain", title="HOW UREA WORKS", rows="drop = PULLS WATER IN; +check = SOFTENS DEAD SKIN; x = NO STING"),
    "Meanwhile, niacinamide signals": dict(shot="explain", title="NIACINAMIDE", rows="drop = SIGNALS CELLS; check = NEW CERAMIDES"),
    "If Gold Bond is the gentle": dict(shot="next", title="BY THE FOOT CREAMS..."),
    # 2 Eucerin
    "Number two is Eucerin": dict(item="2", title="THE FOOT-AISLE SLEEPER", name="EUCERIN ADVANCED REPAIR LOTION", year="$13-15", find="Eucerin Advanced Repair Lotion", visual="a plain white pump bottle of body lotion on a pharmacy shelf, product photo"),
    "less than ninety cents an ounce": dict(shot="big", rows="<90¢ = PER OUNCE"),
    "Flip that plain white bottle": dict(shot="tally", rows="drop x 4 = RENEWAL + BARRIER INGREDIENTS"),
    "That combination solves": dict(shot="explain", title="THE CATCH", rows="drop = LACTIC ACID EXFOLIATES; +check = CERAMIDE-3 + UREA REBUILD"),
    "Dermatologists recommend it": dict(shot="compare", rows="EUCERIN = % HIDDEN; NUMBER ONE = % ON THE FRONT"),
    "That brings us to number one": dict(shot="next", title="THE $14 WINNER..."),
    # 1 AmLactin
    "Number one is AmLactin": dict(item="1", title="THE CLINICAL 12%", name="AMLACTIN DAILY NOURISH 12% LACTIC ACID", year="$14-16", find="AmLactin Daily Moisturizing Body Lotion", visual="a white pump bottle of 12% lactic acid body lotion on a bathroom counter, product photo"),
    "around a dollar and ten cents": dict(shot="compare", rows="$1.10/OZ = AMLACTIN; $17/OZ = SKINCEUTICALS"),
    "This is the exact twelve-percent": dict(shot="big", rows="12% = MATCHES THE BIOPSY STUDY", stamp="CLINICAL"),
    "Instead of hiding behind": dict(shot="explain", title="12% LACTIC ACID", rows="drop = FASTER CELL TURNOVER; up = DENSER, BOUNCIER SKIN"),
    "Before you add this bottle": dict(shot="flow", rows="RULE 1 = THE SMELL; RULE 2 = NOT AFTER SHAVING; RULE 3 = GO EASY ON THE NECK"),
    "First, because AmLactin": dict(shot="evidence", title="RULE 1", rows="TANGY SMELL = GONE IN 2 MIN"),
    "Second, never apply": dict(shot="evidence", title="RULE 2", rows="AFTER SHAVING = x; CRACKED OR SUNBURNED = x"),
    "Third, while arms, legs": dict(shot="explain", title="RULE 3", rows="hand = ARMS, LEGS, CHEST 4-5 NIGHTS; drop = NECK: CERAMIDE FIRST; calendar = 2 NIGHTS A WEEK"),
    "if you use it on your neck": dict(shot="big", rows="8-12 WEEKS = FULL DERMAL RENEWAL"),
    "And there is one non-negotiable": dict(shot="explain", title="SUNSCREEN", rows="sun = UV RAYS; drop = FRESH SKIN; warning = MORE VULNERABLE"),
    "Yet recent independent laboratory": dict(shot="next", title="SUNSCREEN TESTS..."),
    "including a famous SPF fifty": dict(shot="compare", rows="SPF 50 = ON THE LABEL; <SPF 25 = IN THE LAB", stamp="EXPOSED"),
    "Right up front sits denatured alcohol": dict(shot="scene", visual="close-up of a clear alcohol-based lotion evaporating off skin with a faint cool mist, macro photo"),
    "spending millions on late-night television": dict(shot="scene", visual="a living room TV at night showing a glossy beauty infomercial, dim room, realistic photo"),
    "Synthetic perfume sits high": dict(shot="scene", visual="a hand turning a yellow body cream tub to read the tiny ingredient list on the back, close-up"),
    "the exact silent inflammation": dict(shot="scene", visual="macro close-up of slightly reddened irritated mature skin on an upper arm, soft light, realistic"),
    "a classic drugstore staple": dict(shot="scene", visual="a crowded pharmacy shelf of classic cocoa butter body lotions, realistic store photo"),
    "On paper, rubbing collagen and elastin": dict(shot="scene", visual="a woman rubbing body cream onto her forearm at a bathroom sink, soft morning light"),
    "Instead of sinking downward": dict(shot="scene", visual="macro photo of a glossy film of cream sitting on top of dry skin, not absorbing, close-up"),
    "and its strong fragrance makes it": dict(shot="scene", visual="a woman wrinkling her nose at a strongly scented lotion jar, bright bathroom, realistic"),
    "They coat, chill, or temporarily swell": dict(shot="scene", visual="four different body lotion jars and tubes in a row on a white counter, soft studio light"),
    "and not one of them delivers": dict(shot="scene", visual="cross-section illustration of skin layers with lotion sitting only on the top layer, clean medical style"),
    "Before we reveal the three structural": dict(shot="scene", visual="three body lotion bottles under a spotlight on a dark studio table, dramatic reveal"),
    "including the foot-aisle sleeper": dict(shot="scene", visual="a pharmacy aisle of foot creams with one plain white pump bottle of body lotion among them"),
    "drop a comment telling me": dict(shot="scene", visual="a woman's bathroom counter with a body lotion bottle beside a phone showing a comment box"),
    "Your real experience helps": dict(shot="scene", visual="several women of different ages chatting while comparing skincare bottles at a kitchen table"),
    "starting with a twelve-dollar Walmart bottle": dict(shot="scene", visual="a Walmart beauty aisle shelf of body lotions, realistic store photo"),
    "alongside glycerin, dimethicone": dict(shot="scene", visual="a white body lotion swatch spread on glass beside small lab vials, clean product photo"),
    "pulling moisture into parched": dict(shot="scene", visual="macro photo of water droplets soaking into dry flaky skin, close-up"),
    "It will not rebuild deep dermal": dict(shot="scene", visual="a gentle white lotion being smoothed onto an older woman's lower leg, soft light"),
    "yet if your skin is ultra-sensitive": dict(shot="scene", visual="an older woman with fair sensitive skin calmly applying unscented lotion to her arm"),
    "even though it packs four clinical": dict(shot="scene", visual="a plain white pump bottle of body lotion pressed once, a dollop in a palm, close-up"),
    "While lactic acid gently dissolves": dict(shot="scene", visual="macro illustration of dead skin flakes lifting away from smooth healthy skin, clean medical style"),
    "preventing the dryness and flaking": dict(shot="scene", visual="smooth hydrated forearm skin with no flakes in soft daylight, close-up"),
    "whereas our number one winner": dict(shot="scene", visual="a white lotion bottle with a big bold 12% on the front label, product photo"),
    "it vanishes completely within two minutes": dict(shot="scene", visual="a woman rubbing white lotion into her forearm and smiling, bright bathroom"),
    "the exact rays that caused crepey": dict(shot="scene", visual="bright midday sun shining on a woman's bare forearm outdoors, realistic photo"),
    "In our next investigation": dict(shot="scene", visual="a row of sunscreen bottles under a lab lamp beside a UV meter, clean studio photo"),
    "Click the video on your screen next": dict(shot="scene", visual="a sunscreen bottle and a body lotion bottle side by side on a bathroom shelf, soft light"),
}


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
    out.append(dict({c: "" for c in COLS}, shot="thumbnail", title="$14 VS $84 | CREPEY SKIN",
                    visual="{host} looking amazed at the camera, holding up a plain white pump bottle of body lotion, her beauty shelves behind her"))
    missing = [k for k in A if k not in used]
    hosts = [r["line"] for r in out if r["shot"] == "host"]
    long_hosts = [h for h in hosts if len(h.split()) > 12]
    with open(HERE / f"{NAME}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(out)
    print(f"{len(out) - 1} rows, {len(used)} with cards, {len(hosts)} host; not matched: {missing}; long host: {long_hosts}")


if __name__ == "__main__":
    main()
