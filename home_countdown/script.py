"""The countdown narration, written from the listing facts (no Gemini).

Rows are Prepper Host rows (line, shot, visual, product, title, rows, chapter) plus "hc" = what the countdown draws:
  {"kind": "host",   "house": i}   host line (split / pip show house i)
  {"kind": "rank",   "house": i}   the #N sticker over the house's front photo
  {"kind": "map",    "house": i}   US map, the state lights up, a pin drops on the house
  {"kind": "price",  "house": i}   the price slams in
  {"kind": "facts",  "house": i}   beds / baths / sqft / lot / year counters
  {"kind": "tour",   "house": i}   photo tour (a new photo every ~3 s, feature chips)
  {"kind": "ppsf",   "house": i}   price per square foot against the other houses in the video
  {"kind": "montage"}              fast cuts across all the houses (the hook)
  {"kind": "board"}                the full ranking board
Every fact said is a fact from the listing; a missing fact is simply not said.
"""
import random
import time
import re

from .listings import STATE_NAMES

TYPE_WORDS = {"single family": "house", "singlefamily": "house", "condo": "condo", "townhouse": "townhouse",
              "multi family": "multi-family home", "multifamily": "multi-family home", "manufactured": "manufactured home",
              "mobile": "mobile home", "lot": "lot", "land": "lot", "apartment": "apartment", "cabin": "cabin"}


def house_word(h):
    t = str(h.get("type") or "").lower()
    for k, v in TYPE_WORDS.items():
        if k in t:
            return v
    return "house"


def money(x):
    if x is None:
        return ""
    x = float(x)
    if x >= 1e6:
        m = x / 1e6
        return f"${m:.1f} million".replace(".0 ", " ")
    return f"${int(round(x)):,}"


def money_short(x):
    if x is None:
        return "?"
    x = float(x)
    if x >= 1e6:
        return f"${x / 1e6:.2f}M".replace(".00M", "M").replace("0M", "M")
    if x >= 1e3:
        return f"${x / 1e3:.0f}K"
    return f"${x:.0f}"


def num_words(x):
    if x is None:
        return ""
    x = float(x)
    return f"{x:.1f}".rstrip("0").rstrip(".") if x != int(x) else str(int(x))


def state_name(h):
    return STATE_NAMES.get((h.get("state") or "").upper(), h.get("state") or "")


def place(h):
    c, s = (h.get("city") or "").strip(), state_name(h)
    return f"{c}, {s}" if c and s else (c or s or "an undisclosed town")


def ppsf(h):
    if h.get("price") and h.get("sqft"):
        return h["price"] / h["sqft"]
    return None


def acres(h):
    lot = h.get("lot_sqft")
    return lot / 43560.0 if lot else None


def rank_houses(houses, topic=""):
    """Countdown order: index 0 = number N (shown first) ... last = number 1."""
    low = str(topic or "").lower()
    if re.search(r"cheap|afford|lowest|budget|under \$", low):
        key = lambda h: -(h.get("price") or 9e12)                    # the cheapest is number one
    elif re.search(r"expensive|mansion|luxur|priciest", low):
        key = lambda h: (h.get("price") or 0)                        # the most expensive is number one
    elif re.search(r"big|large|huge|acre", low):
        key = lambda h: (h.get("sqft") or 0) + (h.get("lot_sqft") or 0) / 20
    else:   # best value: more house per dollar, more features
        key = lambda h: (len(h.get("features") or []) * 0.15 - (ppsf(h) or 500) / 500)
    return sorted(houses, key=key)


def topic_phrase(topic, n):
    t = re.sub(r"^\s*(?:top\s*)?\d{1,2}\s*", "", str(topic or "")).strip().rstrip(".?!")
    return t or f"homes for sale in America right now"


# ------------------------------------------------------------------ lines
def _pick(rnd, options):
    return rnd.choice([o for o in options if o])


def _opener(rnd, r, h):
    p = place(h)
    return _pick(rnd, (
        f"Number {r} takes us to {p}.",
        f"Coming in at number {r}, we're heading to {p}.",
        f"Number {r}. This one is in {p}, and it surprised me.",
        f"At number {r}, we've got a {house_word(h)} in {p}.",
        f"Number {r} is sitting in {p}, and you need to see this.",
    ))


def _map_line(rnd, h, region):
    c, s = h.get("city") or "this town", state_name(h)
    where = f"{region} {s}" if region else s
    return _pick(rnd, (
        f"{c} is out in {where}, and this {house_word(h)} sits right on {h['address']}." if h.get("address") else "",
        f"Here's where it is: {c}, in {where}.",
        f"On the map, that's {where}, right in {c}.",
    ))


def _price_line(rnd, h):
    m = money(h["price"])
    return _pick(rnd, (
        f"The asking price? {m}.",
        f"And they're asking just {m}.",
        f"The price on this one: {m}.",
        f"It's listed at {m}.",
    ))


def _facts_line(rnd, h):
    bits = []
    if h.get("beds"):
        bits.append(f"{num_words(h['beds'])} bedroom{'s' if h['beds'] != 1 else ''}")
    if h.get("baths"):
        bits.append(f"{num_words(h['baths'])} bathroom{'s' if h['baths'] != 1 else ''}")
    if h.get("sqft"):
        bits.append(f"{int(h['sqft']):,} square feet")
    if not bits:
        return ""
    body = ", ".join(bits[:-1]) + (" and " if len(bits) > 1 else "") + bits[-1]
    a = acres(h)
    lot = ""
    if a and a >= 0.4:
        lot = f", on {a:.1f} acres".replace(".0 acres", " acres") if a < 10 else f", on {a:.0f} acres"
    return _pick(rnd, (f"For that, you get {body}{lot}.", f"You're getting {body}{lot}.", f"Inside: {body}{lot}."))


def _tour_lines(rnd, h):
    out = []
    y = h.get("year")
    if y and 1800 < y < 2030:
        age = 2026 - int(y)
        if age <= 3:
            out.append(f"It was built in {int(y)}, so it's practically brand new.")
        elif age >= 80:
            out.append(f"It was built way back in {int(y)}, and it still has that old character.")
        else:
            out.append(_pick(rnd, (f"It was built in {int(y)}.", f"The house dates back to {int(y)}.")))
    feats = list(h.get("features") or [])
    if len(feats) >= 3:
        out.append(f"The listing calls out {feats[0]}, {feats[1]} and {feats[2]}.")
    elif feats:
        out.append(f"The listing calls out {' and '.join(feats)}.")
    out.append(_pick(rnd, (
        "Let's take a look around.", "Take a look at these rooms.", "Here's a quick walk through.",
        "Check out the inside.", "Here's what it looks like inside.")))
    if h.get("days_on_market") and h["days_on_market"] >= 60:
        out.append(f"It's been on the market for {int(h['days_on_market'])} days, so there may be room to negotiate.")
    elif h.get("days_on_market") is not None and h["days_on_market"] <= 7:
        out.append("It only just hit the market, so it might not last.")
    return out


def _ppsf_line(rnd, h, avg):
    p = ppsf(h)
    if not p or not avg:
        return ""
    cmp = "below" if p < avg * 0.95 else ("above" if p > avg * 1.05 else "right around")
    return (f"That works out to about ${p:,.0f} a square foot, {cmp} the ${avg:,.0f} average for every house on this list."
            if cmp != "right around" else f"That's about ${p:,.0f} a square foot, right around the average for this list.")


# Host reactions: fixed sentences, so each one's Flow clip is made once and reused in every later video.
GOOD_VALUE = ("Honestly, at that price per foot, I'd be on the phone today.", "That is a lot of house for the money. I'm impressed.",
              "For that price? That's a steal, and you know it.", "This is the kind of deal people wait years for.")
PRICEY = ("It's pricey per foot, but you're paying for what's around it.", "Not the cheapest, but look at what you're getting.",
          "You pay a little more here, and I think it shows.")
LAND = ("And that land alone would cost you this much in most places.", "All that land at this price? Come on.")
OLD = ("They just don't build them like this anymore.", "Old house, sure, but look at that character.")
FIXER = ("It needs some work, but that's where the deal is.", "Bring a toolbox, and this could be a gold mine.")
LONG_LISTED = ("It's been sitting a while, so I'd make an offer.", "That many days on the market? I'd negotiate hard.")
GENERAL = ("Would you live here? Tell me in the comments.", "I'd love to see this one in person.",
           "Not bad at all. Let me know what you think.", "This one is a real contender.",
           "I did not expect this one to look that good.", "Okay, I could see myself living here.",
           "Is it perfect? No. Is it worth a look? Absolutely.", "This might be the sleeper pick on the whole list.",
           "Would you take this one? Be honest in the comments.", "Not going to lie, this one grew on me.",
           "Picture this place with a little love. Not bad, right?", "Solid pick. Let's keep going.",
           "Okay, this one has real potential.", "Honestly? I'd go see this one this weekend.")
NUMBER_ONE = ("And that's why it's number one.", "Easily my number one. What a find.", "Number one, and it earned it.")


def _reaction(rnd, h, avg, is_one, used):
    """A fitting line nobody heard yet in this video (used: the lines already said)."""
    p = ppsf(h)
    pools = []
    if is_one:
        pools.append(NUMBER_ONE)
    if p and avg and p < avg * 0.8:
        pools.append(GOOD_VALUE)
    if p and avg and p > avg * 1.25:
        pools.append(PRICEY)
    if acres(h) and acres(h) >= 2:
        pools.append(LAND)
    if h.get("year") and h["year"] < 1950:
        pools.append(OLD)
    if any("fixer" in f or "as-is" in f for f in h.get("features") or []):
        pools.append(FIXER)
    if h.get("days_on_market") and h["days_on_market"] >= 90:
        pools.append(LONG_LISTED)
    pools.append(GENERAL)
    for pool in pools:
        fresh = [x for x in pool if x not in used]
        if fresh:
            line = rnd.choice(fresh)
            used.add(line)
            return line
    return rnd.choice(GENERAL)


# ------------------------------------------------------------------ the richer house segment (reference study 2026-12-12)
SELL = ("charming", "updated", "renovated", "remodeled", "spacious", "private", "fenced", "porch", "view", "views", "acre",
        "acres", "new", "original", "investor", "potential", "quiet", "shade", "trees", "deck", "garden", "workshop", "creek",
        "pond", "fireplace", "barn", "lake", "hardwood")
NO_QUOTE = re.compile(r"(call|text|email|@|www\.|http|\.com|agent|broker|showing|appointment|disclaimer|buyer to verify|"
                      r"information deemed|not guaranteed|mls|sq ?ft|square f)", re.I)
CAVEATS = (
    (r"\bcash (only|buyers?)\b", "CASH ONLY", "It's cash only, so a regular mortgage is off the table."),
    (r"\bas[- ]is\b", "SOLD AS-IS", "It's sold as-is, so whatever's broken is your problem."),
    (r"\b(tlc|needs? (some )?work|fixer|handyman|investor special|needs repairs?)\b", "NEEDS WORK",
     "It needs work, and the listing says so up front."),
    (r"\b(foundation (issues?|repair|problems?))\b", "FOUNDATION", "The listing mentions the foundation, so get that checked first."),
    (r"\b(fire damage|fire-damaged)\b", "FIRE DAMAGE", "There's fire damage, so budget for a real rebuild."),
    (r"\b(flood|flooded|flood zone)\b", "FLOOD RISK", "It mentions flooding, so check the flood insurance before anything else."),
    (r"\bno (hvac|a/?c|air conditioning|central air)\b", "NO A/C", "No air conditioning, and this is Texas-level heat territory."),
    (r"\b(roof (needs|leaks?)|needs (a )?(new )?roof)\b", "ROOF", "The roof needs attention, and that's never cheap."),
)


def listing_text(h):
    return str(((h.get("extra") or {}).get("text")) or h.get("description") or "")


def pick_quote(h):
    """The listing's best selling sentence (7-26 words, no contact details), or ''."""
    text = re.sub(r"\s+", " ", listing_text(h))
    best, score = "", 0
    for snt in re.split(r"(?<=[.!?])\s+", text):
        snt = snt.strip(" -*\u2022")
        w = snt.split()
        if not 7 <= len(w) <= 26 or NO_QUOTE.search(snt) or sum(c.isupper() for c in snt) > len(snt) * 0.35:
            continue
        sc = sum(1 for x in w if x.lower().strip(".,!") in SELL) + (0.5 if snt.endswith("!") else 0)
        if sc > score:
            best, score = snt.rstrip(".!") + ".", sc
    return best


def downside(h):
    """(tag, line) for the house's honest catch, or None."""
    text = listing_text(h).lower()
    for pat, tag, line in CAVEATS:
        if re.search(pat, text):
            if tag == "NO A/C" and (h.get("state") or "") not in ("TX", "AZ", "NV", "FL", "LA", "OK", "NM", "MS", "AL", "GA"):
                line = "No air conditioning, so summers could get rough."
            return tag, line
    if h.get("baths") is not None and h["baths"] == 0 and h.get("beds"):
        return "0 BATHROOMS", "The listing shows zero bathrooms, so check that before you fall in love."
    if h.get("sqft") and h["sqft"] < 600:
        return f"ONLY {int(h['sqft']):,} SQ FT", f"It's small, just {int(h['sqft']):,} square feet, so pack light."
    if h.get("days_on_market") and h["days_on_market"] >= 180:
        return f"{int(h['days_on_market'])} DAYS LISTED", "Half a year on the market. I'd want to know why."
    return None


def price_cut(h):
    """(percent, months) of the latest price cut in the last 6 months, or None."""
    hist = (h.get("extra") or {}).get("history") or []
    for e in hist:
        if "price change" in e.get("event", "").lower() and e.get("rate") is not None and e["rate"] < -0.02:
            try:
                age = (time.time() - time.mktime(time.strptime(e["date"], "%Y-%m-%d"))) / 86400
            except ValueError:
                continue
            if age <= 183:
                return round(-e["rate"] * 100), age
        if e.get("event", "").lower().startswith("listed"):
            break
    return None


def _rent_line(rnd2, h):
    ex = h.get("extra") or {}
    rent, price = ex.get("rent"), h.get("price")
    if not rent or not price:
        return ""
    yr = rent * 12
    y = yr / price * 100
    tax = ex.get("tax")
    a = _pick(rnd2, (f"Zillow figures it could rent for about {money(rent)} a month.",
                     f"As a rental, Zillow puts it at about {money(rent)} a month."))
    b = (f" That's {money(round(yr, -2))} a year, roughly a {y:.0f} percent gross return on the price."
         if y < 200 else f" That's {money(round(yr, -2))} a year, more than the asking price.")
    c = f" Taxes run about {money(round(tax, -1))} a year." if tax else ""
    return a + b + c


def town_lines(rnd2, h):
    t, c = h.get("town") or {}, h.get("climate") or {}
    city = h.get("city") or "this town"
    out = []
    if t.get("population"):
        pop = t["population"]
        ptxt = f"{round(pop, -2):,}" if pop >= 1000 else f"{pop:,}"
        cty = f", out in {t['county']}" if t.get("county") else ""
        near = h.get("near")
        trip = ""
        if near:
            mi = int(round(near[1], -1)) if near[1] >= 20 else int(round(near[1]))
            trip = (f" {near[0]} is only about {mi} miles away." if mi <= 45 else
                    f" The nearest big city is {near[0]}, about {mi} miles away.")
        out.append(("town", f"So what's {city} actually like? It's home to about {ptxt} people{cty}.{trip}"))
    if c.get("rain_in"):
        out.append(("climate", f"It gets about {c['rain_in']:.0f} inches of rain a year, summer highs run near {c['hot_high']} "
                               f"degrees, and winter nights drop to around {c['cold_low']}."))
    return out


def write(houses, topic="", host_name="", seed=7, region_of=None):
    """-> (title, rows). houses must already be in countdown order (index 0 = number N)."""
    rnd = random.Random(seed)
    rnd2 = random.Random(seed * 31 + 5)    # the new segment lines: their own dice, so every older line stays word-for-word
    n = len(houses)
    region_of = region_of or (lambda h: "")
    ps = [ppsf(h) for h in houses if ppsf(h)]
    avg = sum(ps) / len(ps) if ps else None
    phrase = topic_phrase(topic, n)
    title = f"{n} {phrase[0].upper() + phrase[1:]}" if not re.match(r"\s*\d", str(topic)) else str(topic).strip()
    rows = []
    used = set()

    def add(line, kind, house=None, shot="broll", **extra):
        line = re.sub(r"\s+", " ", str(line or "")).strip()
        if line:
            rows.append({"line": line, "shot": shot, "visual": "", "product": "", "title": "", "rows": "", "chapter": "",
                         "n": len(rows) + 1, "hc": {"kind": kind, "house": house, **extra}})

    # hook
    lo = min((h for h in houses if h.get("price")), key=lambda h: h["price"], default=None)
    hi = max((h for h in houses if h.get("price")), key=lambda h: h["price"], default=None)
    # the hook: a real house that is NOT number one, so the first seconds show the deal and still hold back the cheapest
    big = max((h for h in houses[:-1] if h.get("price") and h.get("beds")),
              key=lambda h: (h.get("beds") or 0) * 1000 + (h.get("sqft") or 0), default=None)
    if big is not None:
        bi = houses.index(big)
        add(f"This {int(big['beds'])}-bedroom {house_word(big)} in {big.get('city') or 'a small town'} is listed for "
            f"{money(big['price'])}, and it isn't even the cheapest home in this video.", "montage", bi, only=bi)
    add(f"These are the {n} {phrase}.", "host", n - 1, shot="host")
    if lo and hi and lo is not hi:
        add(f"From a {house_word(lo)} in {lo.get('city') or 'a small town'} for {money(lo['price'])}, to one in "
            f"{hi.get('city') or 'the city'} for {money(hi['price'])}.", "montage")
    add("I checked every listing: the photos, the taxes, what it could rent for, and the catch in the fine print. "
        "Let's get into it.", "host", 0, shot="host" if not host_name else "split")

    for i, h in enumerate(houses):
        r = n - i
        if r == 1:
            add("Before number one, if you like house hunting from your couch, hit subscribe. Okay, number one.", "host", i, shot="split")
        add(_opener(rnd, r, h), "rank", i)
        add(_map_line(rnd, h, region_of(h)), "map", i)
        add(_price_line(rnd, h), "price", i)
        cut = price_cut(h)
        if cut:
            add(_pick(rnd2, (f"And the price was just cut by {cut[0]} percent.", f"Good news: they already dropped the price "
                                                                                     f"{cut[0]} percent.")), "history", i)
        add(_facts_line(rnd, h), "facts", i)
        q = pick_quote(h)
        if q:
            add(_pick(rnd2, ("The listing says it best: ", "Here's how the listing puts it: ", "In the listing's own words: ")) + q,
                "quote", i, quote=q)
        for line in _tour_lines(rnd, h):
            add(line, "tour", i)
        con = downside(h)
        if con:
            add(con[1], "con", i, tag=con[0])
        add(_rent_line(rnd2, h), "rent", i)
        if i % 2 == 0 or r <= 3:
            add(_ppsf_line(rnd, h, avg), "ppsf", i)
        if True:
            for kind, line in town_lines(rnd2, h):
                add(line, kind, i)
        add(_reaction(rnd, h, avg, r == 1, used), "host", i, shot="split" if i % 2 else "pip")
        if i == n // 2 - 1 and n >= 6:    # halfway: an honest tease of what is still coming (number two)
            two = houses[n - 2]
            bits = " ".join(x for x in (f"{int(two['beds'])}-bedroom" if two.get("beds") else "", house_word(two)) if x)
            add(f"Still to come: a {bits} in {two.get('city') or 'a small town'} for {money(two['price'])}, "
                f"and that's only number two.", "montage", n - 2, only=n - 2)

    add(f"So here's the full list, from number {n} all the way to number one. Prices are from the listings when I made "
        f"this video, so check the listing before you make a move.", "board")
    add("Which one would you buy? Tell me in the comments, and I'll see you in the next one.", "host", n - 1, shot="host")
    return title, rows
