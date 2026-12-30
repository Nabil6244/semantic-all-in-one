"""Builds foodfiles/scripts/seven_rebuy_staples.csv from seven_rebuy_staples.txt (Skin Care, host: Mia).
Each key below is where a new row starts (in script order), so the keys cut the script and carry the cards; the words
are never changed. 5 host lines (<= 12 words = one 5 s Flow clip each). Picture prompts carry no brand names.

  python3 foodfiles/scripts/make_rebuy_csv.py
"""
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "seven_rebuy_staples"
COLS = ("line", "shot", "item", "title", "name", "year", "place", "visual", "stamp", "note", "rows", "source", "find", "url")
LOOK = ", realistic lifestyle photo, soft natural light, no readable text"


def ph(v, **k):
    return dict(shot="photo", visual=v + LOOK, **k)


def sc(v, **k):
    return dict(shot="scene", visual=v + LOOK, **k)


def c(shot, rows="", **k):
    return dict(shot=shot, rows=rows, **k)


def num(n, title, name, price, visual):
    return dict(item=str(n), title=title, name=name, year=price, find=name.title(), visual=visual + LOOK)


HOST = dict(shot="host")

A = [
    ("Two iconic Japanese bottles", HOST),
    ("One costs about eight dollars", c("compare", "$8 = TOKYO DRUGSTORE; $185 = SEPHORA")),
    ("And here is the part nobody", ph("a bathroom counter crowded with a dozen skincare bottles in a long line")),
    ("Dermatologists and cosmetic chemists", c("flow", "DOCTORS + CHEMISTS; REBUY BOTH; DIFFERENT REASONS")),
    ("Most viral products live", ph("dusty half-used skincare bottles forgotten at the back of a bathroom cabinet", stamp="FORGOTTEN")),
    ("The seven staples on this list", dict(shot="title", title="7 STAPLES | PEOPLE | KEEP REBUYING")),
    ("where people finish them", ph("an empty skincare bottle next to a new full one of the same kind on a bathroom shelf")),
    ("Quick heads-up", HOST),
    ("We are climbing from eight", c("ruler", "PRICE = $0-200; $8 = 8; $185 = 185 !red")),
    ("and whether the luxury icon", ph("a frosted glass luxury essence bottle and a plain white plastic lotion bottle side by side on marble")),
    # 1 Hada Labo
    ("Rohto Pharmaceutical launched", num(1, "THE $8 TOKYO BOTTLE", "HADA LABO GOKUJYUN HYALURONIC ACID LOTION", "$7-8", "a plain white plastic Japanese hydrating lotion bottle on a clean counter")),
    ("and it has held a top spot", c("map", "20+ YEARS ON TOP", place="Japan", year="2004")),
    ("Buy it in Japan or grab", c("tag", "$7-8 = IN JAPAN")),
    ("Shipped into the United States", c("compare", "$7-8 = JAPAN; $13-18 = SHIPPED TO THE US")),
    ("Even imported, it works out", c("big", "PENNIES = PER DAY")),
    ("Its secret is restraint.", ph("a single plain white bottle on an empty minimalist bathroom shelf")),
    ("The original Gokujyun Moist skips", c("xlist", "FRAGRANCE; DRYING ALCOHOL; 4 WEIGHTS OF HYALURONIC ACID !green; GLYCERIN !green", title="ORIGINAL MOIST")),
    ("while the thicker gold Premium", c("compare", "4 = ORIGINAL MOIST; 8 = GOLD PREMIUM")),
    ("Those different molecule sizes", c("explain", "drop = SMALL + LARGE MOLECULES; down = UPPER SKIN LAYERS; +check = SOFT BOUNCE", title="WHY SIZES MATTER")),
    ("giving dry, tight faces", sc("close-up of a woman's hydrated dewy cheek with natural skin texture")),
    ("Don't let the word", HOST),
    ("In a Western routine", c("flow", "CLEANSER; HADA LABO = HYDRATING TONER; MOISTURIZER")),
    ("Press a few drops onto damp", sc("a woman pressing clear liquid into damp facial skin with her fingertips at a bathroom sink")),
    ("because leaving hyaluronic acid", c("explain", "drop = BARE HYALURONIC ACID; sun = DRY AIR; +warning = TIGHTER SKIN", title="THE MISTAKE")),
    ("Very oily skin in humid", c("evidence", "2 THIN DROPS = check; GOLD BOTTLE = x", title="OILY + HUMID")),
    ("Pulling water into your skin", dict(shot="next", title="LOCK IT IN...")),
    ("In winter air or dry indoor", sc("a woman by a frosty window next to a warm radiator in winter, touching her dry cheek")),
    # 2 CeraVe
    ("That is where a ten-dollar", num(2, "THE LID", "CERAVE HEALING OINTMENT", "$10", "a plain white and blue squeeze tube of healing ointment on a bathroom counter")),
    ("priced around ten dollars", c("tag", "$10 = 3 OZ TUBE; $21 = 12 OZ TUB")),
    ("On the shelf, it looks like", ph("a jar of clear petroleum jelly beside a white ointment tube on a pharmacy shelf")),
    ("Plain petroleum jelly is nearly", c("explain", "ointment = NEARLY PURE PETROLATUM; drop = TRAPS MOISTURE; x = STOPS THERE", title="PLAIN JELLY")),
    ("CeraVe drops the petrolatum", c("big", "<50% = PETROLATUM")),
    ("blends it with lighter mineral", c("flow", "MINERAL OIL; DIMETHICONE = SMOOTHER GLIDE; CERAMIDES = + HYALURONIC ACID")),
    ("It even carries the National", c("evidence", "NATIONAL ECZEMA ASSOCIATION = check", title="SEAL OF ACCEPTANCE", stamp="ACCEPTED")),
    ("Warm a pea-sized dab", sc("close-up of a fingertip with a pea-sized dab of clear ointment near dry chapped knuckles")),
    ("Just keep two limits", c("explain", "warning = BREAK OUT EASILY?; check = DRY PATCHES ONLY; x = NOT THE WHOLE FACE", title="LIMIT 1")),
    ("and avoid sealing strong", c("xlist", "OINTMENT OVER STRONG ACTIVES", title="LIMIT 2")),
    ("because trapping them in", ph("close-up of an irritated slightly pink cheek of an adult woman looking in a mirror")),
    ("CeraVe acts like a lid", c("explain", "ointment = THE LID; drop = WATER STAYS IN", title="HOW IT WORKS")),
    ("Sometimes, though, your face", ph("a woman looking in a bathroom mirror at night with a flushed stinging face")),
    ("because you pushed a retinol", c("flow", "RETINOL + ACID; TOO MUCH, TOO FAST; RAW SKIN")),
    ("Trapping heat under heavy", dict(shot="next", title="SOS CREAM...")),
    # 3 Cicaplast
    ("That emergency spot", num(3, "THE EMERGENCY BALM", "LA ROCHE-POSAY CICAPLAST BALM B5", "$19-21", "a white and blue squeeze tube of thick repair balm with a small swirl of white cream beside it")),
    ("One label detail will save", ph("a shopper's hands turning a small white cream tube to read the back in a pharmacy")),
    ("In the United States, it sells", c("browser", "Dimethicone, *Panthenol 5%*, *Madecassoside*, Shea Butter", title="US LABEL · SKIN PROTECTANT", name="CICAPLAST BALM B5")),
    ("In Europe and international", c("compare", "US = BALM B5; EUROPE = B5 PLUS + TRIBIOMA")),
    ("Both versions do one job", ph("a woman with windburned cheeks in a scarf smoothing white balm on her face")),
    ("so your barrier gets", c("explain", "warning = ANGRY SKIN; clock = CALM WINDOW; +check = BARRIER RECOVERS", title="WHAT IT BUYS YOU")),
    ("Where CeraVe seals", c("compare", "CERAVE = SEALS; CICAPLAST = SOOTHES")),
    ("Don't expect it to feel", ph("a woman fanning her shiny face on a hot sunny street")),
    ("since it goes on thick", c("evidence", "THICK TEXTURE = warning; WHITE CAST = clock", title="NOT FOR HOT DAYS")),
    ("Keep it in your drawer", sc("a hand taking a white balm tube out of a bedside drawer at night, warm lamp light")),
    ("Calming balms stabilize", c("explain", "check = CALMS THE BARRIER; x = BLACKHEADS; x = BUMPY TEXTURE", title="WHAT BALMS CAN'T DO")),
    ("Stepping past thirty dollars", dict(shot="next", title="THE MOST COPIED...")),
    # 4 Paula's Choice
    ("Paula's Choice Skin Perfecting", num(4, "THE MOST IMITATED EXFOLIANT", "PAULA'S CHOICE 2% BHA LIQUID EXFOLIANT", "$35-37", "a dark gray plastic bottle of liquid exfoliant on a white bathroom shelf")),
    ("Plenty of cheaper salicylic", ph("a drugstore shelf full of different exfoliating toner bottles")),
    ("It relies on a penetration", c("explain", "flask = SOLVENT; down = ACID ABSORBS; +drop = SLICK SHEEN", title="THE TRADE-OFF")),
    ("which leaves a slightly dewy", sc("close-up of a shiny oily forehead of an adult woman in bright daylight")),
    ("Anyone allergic to aspirin", c("symptoms", "ASPIRIN ALLERGY; SALICYLATES; SKIP IT", name="woman")),
    ("and the label's advice", c("big", "TWICE DAILY = TOO AGGRESSIVE")),
    ("Even with those caveats", ph("a dark gray skincare bottle standing in front of several blurred lookalike bottles")),
    ("Salicylic acid is oil-soluble", c("explain", "drop = OIL-SOLUBLE; down = INTO THE PORE; +check = LOOSENS BUILDUP", title="SALICYLIC ACID")),
    ("Paula's Choice pairs two percent", c("flow", "2% SALICYLIC ACID; GREEN TEA; pH 3.5")),
    ("strong enough to smooth", ph("macro close-up of smooth clear skin on a nose and cheek with natural pores")),
    ("Skip cotton pads", c("xlist", "COTTON PADS; CLEAN FINGERTIPS !green; 2-3 NIGHTS A WEEK !green", title="HOW TO USE IT")),
    ("Used that way, a single", c("big", "6+ MONTHS = ONE BOTTLE")),
    ("Faster cell turnover leaves", c("explain", "up = FASTER TURNOVER; drop = FRESH SKIN; +sun = MORE VULNERABLE", title="THE CATCH")),
    ("which brings us to the sunscreen", dict(shot="next", title="A $46 SUNSCREEN?")),
    # 5 EltaMD
    ("EltaMD UV Clear Broad-Spectrum", num(5, "THE BLINK-TWICE SUNSCREEN", "ELTAMD UV CLEAR SPF 46", "$46", "a white airless pump bottle of face sunscreen in morning sun on a window sill")),
    ("Let's be honest about", HOST),
    ("Wearing the proper two-finger", sc("two fingers held out with two lines of white sunscreen squeezed along them, close-up")),
    ("empties one bottle", c("compare", "5-6 WEEKS = ONCE A DAY; 3 WEEKS = WITH MIDDAY REAPPLY")),
    ("It isn't water-resistant", c("xlist", "THE BEACH; HEAVY WORKOUTS", title="NOT WATER-RESISTANT")),
    ("Layer it over sticky serums", ph("macro close-up of tiny rolled white flakes of cream pilling on a forearm")),
    ("And while the original Tinted", c("evidence", "MEDIUM TONES = check; DEEPER TONES = warning", title="ORIGINAL TINTED")),
    ("which is why EltaMD now", c("big", "DEEP TINTED = SEPARATE VERSION", stamp="NEW SHADE")),
    ("So why do dermatologists still", ph("a female dermatologist in a white coat in a bright clinic putting on sunscreen")),
    ("Daily UV protection does more", c("compare", "DAILY SPF = check; $100 SERUM = x")),
    ("and UV Clear was built", ph("an adult woman with acne-prone slightly red cheeks smiling in daylight")),
    ("Despite its online reputation", c("compare", "PURE MINERAL = x; HYBRID = check")),
    ("combining nine percent", c("flow", "9% ZINC OXIDE; OCTINOXATE = UV FILTER; NIACINAMIDE = CALMS REDNESS")),
    ("If you already wear", ph("a woman putting on light face sunscreen by a sunny window, happy with it")),
    ("But if finicky skin", c("big", "10 IN A ROW = SUNSCREENS QUIT")),
    ("this is the bottle that finally", sc("a woman walking out into morning sunshine with a relaxed glowing face")),
    ("Everything so far has stayed", c("big", "<$50 = EVERYTHING SO FAR")),
    ("Now we step into", dict(shot="next", title="SPLURGE TERRITORY...")),
    # 6 Dr. Dennis Gross
    ("Dr. Dennis Gross Alpha Beta", num(6, "$3 A SWIPE", "DR. DENNIS GROSS ALPHA BETA DAILY PEEL", "$94", "a white box of small foil peel pad packets on a marble counter")),
    ("There is also a five-pack", c("tag", "$20 = 5-PACK TRIAL; $94 = 30 PACKETS")),
    ("What separates these foil", ph("a torn silver foil packet with a damp round peel pad beside a jar of pads")),
    ("Step one sweeps five alpha", c("tally", "flask x 5 = ACIDS IN STEP ONE")),
    ("including glycolic, lactic", c("flow", "GLYCOLIC; LACTIC; MALIC; SALICYLIC")),
    ("Two minutes later, step two", c("explain", "clock = 2 MINUTES; box = SODIUM BICARBONATE; +check = ACID NEUTRALIZED", title="STEP TWO")),
    ("while laying down antioxidants", c("evidence", "RESVERATROL = check; COQ10 = check; RETINOL = warning", title="ALSO IN STEP TWO")),
    ("That retinol is easy to miss", c("xlist", "PREGNANT; NURSING; AVOIDING RETINOIDS", title="RED FLAG IF YOU ARE", stamp="RETINOL INSIDE")),
    ("Also treat these pads", c("compare", "PEEL PADS = PICK THIS; 2% BHA = OR THIS")),
    ("Longtime buyers justify", ph("a woman crossing off one day on a wall calendar in a bathroom, a foil packet in her hand")),
    ("Using one packet once a week", c("timeline", "1X WEEK = ABOUT 7 MONTHS; 2X WEEK = ALMOST 4 MONTHS")),
    ("turning a steep upfront", sc("an open travel toiletry bag with small foil packets inside on a hotel bed")),
    ("If your skin reacts to everything", c("evidence", "REACTIVE SKIN = x; HATE FOIL WASTE = x", title="EASY PASS IF")),
    ("That leaves the frosted glass", dict(shot="next", title="THE $185 ICON...")),
    ("the bottle that starts more", ph("a phone screen full of blurred heated comments beside a frosted glass bottle")),
    # 7 SK-II
    ("SK-II Facial Treatment Essence.", num(7, "THE COMMENT-SECTION FIGHT", "SK-II FACIAL TREATMENT ESSENCE", "$185-190", "a frosted glass luxury essence bottle with a silver cap on marble")),
    ("Known for years as", c("compare", "$185-190 = STANDARD MEDIUM; $99 = STARTER SIZE")),
    ("Its story starts in", sc("an elderly Japanese sake brewer in a 1970s wooden brewery stirring a steaming vat of rice")),
    ("when researchers noticed", ph("close-up of smooth soft hands of an elderly Japanese brewer holding rice")),
    ("They traced it to", c("flow", "SAKE BREWERS; YEAST LIQUID; SOFT HANDS")),
    ("That discovery became Pitera", c("big", "90%+ = PITERA", stamp="TRADEMARKED")),
    ("There is no added fragrance", c("xlist", "ADDED FRAGRANCE; HEAVY SILICONE; ONLY 7 INGREDIENTS !green", title="STRIPPED DOWN")),
    ("just a weightless liquid", sc("a watery clear liquid being poured into a cupped palm, macro")),
    ("Put it side by side", c("compare", "$8 = HADA LABO; $185 = SK-II")),
    ("They are not doing the same", ph("two different skincare bottles on opposite sides of a marble table, seen from above")),
    ("Hada Labo delivers pure", c("explain", "drop = PULLS WATER IN; up = INSTANT BOUNCE; check = FRACTION OF THE PRICE", title="HADA LABO")),
    ("SK-II's fermented filtrate", c("flow", "AMINO ACIDS; VITAMINS; GENTLE ORGANIC ACIDS")),
    ("aimed at smooth surface", ph("close-up of clear refined bare skin on an adult woman's cheek")),
    ("Cheaper Korean galactomyces", c("tag", "$20 = KOREAN ESSENCES; $185 = PITERA")),
    ("Even so, neither bottle", ph("a woman looking skeptically at a skincare bottle in her hand")),
    ("SK-II will never erase", c("xlist", "ERASE DEEP WRINKLES; REPLACE SUNSCREEN; REPLACE A RETINOID", title="IT WON'T")),
    ("And if you struggle", c("evidence", "MALASSEZIA FOLLICULITIS = warning", title="FUNGAL ACNE")),
    ("fermented extracts like", c("explain", "flask = FERMENTED EXTRACT; germ = FUNGAL ACNE; +warning = TINY BUMPS", title="WHY IT BACKFIRES")),
    ("If your goal is dependable", c("compare", "HADA LABO = DAILY HYDRATION; SK-II = x")),
    ("Where SK-II keeps lifelong", ph("a calm middle-aged woman pressing a watery essence into her face with both palms")),
    ("Pressing a few shakes", c("big", "6 MONTHS = ONE BOTTLE; ~$30 = PER MONTH")),
    ("Just be honest about", ph("a woman wrinkling her nose while smelling an open skincare bottle")),
    ("because if that scent", c("big", "~$200 = OF RESENTMENT")),
    # close
    ("Put all seven bottles", sc("seven different skincare bottles and tubes in a row on one light oak shelf")),
    ("A gentle cleanser", c("flow", "CLEANSER; $8 HYDRATOR; DAILY SPF; BARRIER BALM")),
    ("paired with a proven", c("evidence", "ACNE = check; FINE LINES = check", title="ADD A RETINOID FOR")),
    ("Spending past thirty", c("big", "$30-40+ = NEVER BUYS MIRACLES")),
    ("It buys targeted actives", c("flow", "TARGETED ACTIVES; SMOOTHER WEAR; LUXURY TEXTURE")),
    ("Knowing the difference", HOST),
    ("So settle it in the comments", ph("seven skincare bottles in a row on a table, one of them being pushed off by a finger", note="PURE HYPE?")),
]


# the picture shown when a card (or a host clip) ends before its line does; without one Flow is given the raw narration
FILL = {
    "Two iconic Japanese bottles": "a plain white plastic lotion bottle and a frosted glass essence bottle at opposite ends of a long marble counter",
    "Quick heads-up": "a hand taking notes beside skincare bottles and a magnifying glass on a desk",
    "Don't let the word": "a watery clear liquid dripping from a plain white bottle into a palm",
    "Let's be honest about": "a nearly empty white sunscreen pump bottle on a bathroom counter",
    "Knowing the difference": "a woman calmly choosing one simple bottle from a crowded skincare shelf",
    "Buy it in Japan or grab": "a Japanese drugstore aisle with shelves of plain white lotion bottles and refill pouches",
    "Shipped into the United States": "a small opened cardboard parcel with a plain white lotion bottle inside on a doorstep table",
    "Very oily skin in humid": "two clear drops of liquid falling from a white bottle onto a fingertip",
    "Trapping heat under heavy": "a woman holding a cool damp cloth against her flushed cheek",
    "In the United States, it sells": "a swirl of thick white balm on a fingertip with a white and blue tube behind it",
    "In Europe and international": "the front of a European pharmacy with a green cross sign on a sunny street",
    "Stepping past thirty dollars": "a hand pouring a clear liquid from a dark gray bottle into a bare palm",
    "and the label's advice": "a woman looking at her slightly irritated red chin in a bathroom mirror",
    "Used that way, a single": "a dark gray skincare bottle standing on a tidy wooden bathroom shelf",
    "And while the original Tinted": "swatches of tinted sunscreen from light to deep on forearms of different skin tones",
    "Daily UV protection does more": "a woman putting white sunscreen on her cheek beside a sunny window",
    "Now we step into": "a small wet round peel pad held between two fingers near a cheek",
    "Also treat these pads": "a silver foil packet and a dark gray bottle placed apart on a marble counter",
    "Known for years as": "a large and a small frosted glass essence bottle with silver caps side by side on marble",
    "That discovery became Pitera": "a clear fermented liquid with fine bubbles in a glass laboratory beaker",
    "Cheaper Korean galactomyces": "a simple Korean essence bottle with a clear liquid on a pale wooden table",
    "Pressing a few shakes": "a few drops of watery essence shaken from a frosted glass bottle into an open palm",
    "because if that scent": "an open frosted glass bottle pushed away to the far edge of a vanity table",
}
# any other card: a picture of its own product section, a different one each time
SECTION = [
    ["skincare bottles on a bright bathroom shelf"],
    ["clear lotion pooling in a cupped palm", "a plain white lotion bottle beside a folded towel", "water droplets on fresh hydrated skin, macro"],
    ["a dab of clear ointment on dry knuckles, macro", "a white ointment tube beside winter gloves", "a glossy smear of clear ointment on glass, macro"],
    ["a thick white balm swirl on glass, macro", "a woman gently patting white balm on her cheek", "a white and blue balm tube on a bedside table"],
    ["a clear liquid drop on a fingertip, macro", "a woman pressing clear liquid onto her nose with clean fingertips", "a dark gray bottle beside green tea leaves"],
    ["a white sunscreen swipe on skin, macro", "a woman in a sun hat on a bright street", "a white pump sunscreen bottle beside sunglasses"],
    ["round peel pads stacked on a white dish", "a woman wiping her forehead with a small round pad", "silver foil packets in a neat row"],
    ["a frosted glass essence bottle in soft window light", "clear essence rippling in a glass dish, macro", "a woman pressing her palms to her cheeks with closed eyes"],
]


def main():
    text = re.sub(r"\s+", " ", (HERE / f"{NAME}.txt").read_text(encoding="utf-8").split("\n", 2)[2]).strip()
    at, pos = [], 0
    for key, _ in A:
        i = text.find(key, pos)
        if i < 0:
            raise SystemExit(f"not found in order: {key}")
        at.append(i)
        pos = i + 1
    assert at[0] == 0
    missing = set(FILL) - {k for k, _ in A}
    assert not missing, missing
    out, sec, used = [], 0, {}
    for (key, cells), i, j in zip(A, at, at[1:] + [len(text)]):
        sec = int(cells.get("item") or sec)
        cells = dict(cells)
        if not cells.get("visual") and cells["shot"] != "title":
            v = FILL.get(key)
            if not v:
                v = SECTION[sec][used.get(sec, 0) % len(SECTION[sec])]
                used[sec] = used.get(sec, 0) + 1
            cells["visual"] = v + LOOK
        out.append(dict({k: "" for k in COLS}, **dict(cells, line=text[i:j].strip())))
    assert " ".join(r["line"] for r in out) == text, "words changed"
    for r in out:
        n = len(r["line"].split())
        if n > 26 or n < 4 or (r["shot"] == "host" and n > 12):
            print(n, r["shot"], r["line"])
    out.append(dict({k: "" for k in COLS}, shot="thumbnail", title="$8 VS $185 | WHO WINS?",
                    visual="{host} looking amazed at the camera, holding a plain white plastic bottle in one hand and a frosted glass luxury bottle in the other, her beauty shelves behind her"))
    with open(HERE / f"{NAME}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        w.writerows(out)
    print(len(out) - 1, "rows")


if __name__ == "__main__":
    main()
