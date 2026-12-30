"""Niches, topics and the words that mark them. Keyword scoring only: no Gemini, runs offline.

A topic matches a clip when its phrases appear in the clip's words / caption / hashtags. Multi-word phrases count
more than single words. Add phrases here when a topic misses clips; nothing else needs to change.
"""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

NICHES: Dict[str, List[str]] = {
    "housing": ["section8", "eviction", "rent_hike", "landlord", "mortgage", "hoa", "home_buying", "homeless",
                "downsizing", "tiny_home", "contractor"],
    "work_money": ["layoff", "job_search", "wages", "multiple_jobs", "ai_replace", "burnout", "quit_job",
                   "paycheck", "delivery_gig", "career_tiktok"],
    "retirement": ["social_security", "retirement_savings", "over_50_work", "pension", "medicare", "401k"],
    "cost_of_living": ["groceries", "holidays", "utilities", "debt", "food_stamps", "car_costs", "childcare",
                       "snacks_prices", "insurance"],
    "uk_cost": ["uk_supermarket", "uk_loyalty_price", "uk_shrinkflation", "uk_payslip", "uk_energy", "uk_rent_tax",
                "uk_boycott"],
    # The Audacity Report style: badly behaved customers, neighbours, guests; workers fed up with them
    "entitled": ["karens", "hoa_karens", "rude_customers", "hotel_guests", "restaurant_guests", "bad_tippers", "plane_passengers",
                 "parking_fights", "bad_neighbours", "delivery_customers", "gym_people", "entitled_parents", "entitled_influencers",
                 "ungrateful_gifts", "store_returns", "scalpers", "bad_dog_owners", "disney_adults", "marketplace_people"],
}

# Niches whose good clips are often a person filming shelf prices ("this was £2, now it's £3.60"), so they say
# "I / my" less than a personal story does.
PRICE_CHECK_NICHES = {"uk_cost", "entitled"}

TOPICS: Dict[str, List[str]] = {
    "section8": ["section 8", "section eight", "housing voucher", "voucher", "housing authority", "hud",
                 "public housing", "emergency housing", "hcv", "ehv"],
    "eviction": ["evicted", "eviction", "notice to vacate", "kicked out", "30 day notice", "60 day notice",
                 "lockout", "sheriff"],
    "rent_hike": ["rent went up", "rent increase", "raised my rent", "renewal", "lease renewal", "rent is",
                  "can't afford rent", "rent", "lease"],
    "landlord": ["landlord", "property manager", "management company", "tenant", "apartment complex"],
    "mortgage": ["mortgage", "foreclosure", "foreclose", "interest rate", "escrow", "refinance", "property tax"],
    "hoa": ["hoa", "homeowners association", "special assessment", "condo fee", "association dues"],
    "home_buying": ["first home", "buy a house", "down payment", "closing costs", "realtor", "house hunting",
                    "homeowner"],
    "homeless": ["homeless", "living in my car", "shelter", "sleeping in my car", "living in a van", "unhoused"],
    "downsizing": ["downsize", "downsizing", "sold my house", "sold the house", "55 plus", "retirement community",
                   "mobile home park"],
    "tiny_home": ["tiny home", "tiny house"],
    "contractor": ["contractor", "roofer", "plumber", "renovation", "didn't pay", "lien"],
    "layoff": ["laid off", "layoff", "let go", "fired", "terminated", "severance", "position eliminated",
               "restructuring", "last day"],
    "job_search": ["applications", "applied to", "job search", "unemployed", "interview", "no one is hiring",
                   "can't find a job", "rejection", "hiring"],
    "wages": ["minimum wage", "an hour", "per hour", "salary", "raise", "underpaid", "pay is", "wage"],
    "multiple_jobs": ["two jobs", "three jobs", "second job", "side hustle", "overtime", "double shift"],
    "ai_replace": ["ai", "artificial intelligence", "replaced by", "automation", "chatgpt", "robot"],
    "burnout": ["burnout", "burned out", "exhausted", "mental health", "corporate", "toxic"],
    "quit_job": ["quit", "two weeks notice", "resigned", "walked out", "leaving my job"],
    "paycheck": ["paycheck", "take home", "after taxes", "direct deposit", "pay stub", "my check"],
    "delivery_gig": ["doordash", "uber", "instacart", "lyft", "delivery driver", "dasher", "gig"],
    "career_tiktok": ["tiktok got me fired", "posted on tiktok", "hr saw", "social media policy"],
    "social_security": ["social security", "ssi", "ssdi", "benefit check", "cola", "full retirement age"],
    "retirement_savings": ["retirement", "retire", "nest egg", "savings", "nothing saved", "retired"],
    "over_50_work": ["over 50", "at my age", "age discrimination", "60 years old", "55 years old", "older worker"],
    "pension": ["pension"],
    "medicare": ["medicare", "medicaid", "prescription", "medical bill", "insurance premium"],
    "401k": ["401k", "401 k", "ira", "withdraw", "early withdrawal", "cash out my retirement"],
    "groceries": ["groceries", "grocery", "walmart", "aldi", "kroger", "costco", "eggs", "receipt", "food prices"],
    "holidays": ["thanksgiving", "christmas", "black friday", "gifts", "presents", "holiday", "santa"],
    "utilities": ["electric bill", "light bill", "gas bill", "heating", "utility", "power bill", "water bill"],
    "debt": ["debt", "credit card", "collections", "loan", "buy now pay later", "klarna", "afterpay", "bankrupt"],
    "food_stamps": ["food stamps", "snap", "ebt", "wic"],
    "car_costs": ["car note", "car payment", "repossessed", "repo", "car insurance", "gas prices"],
    "childcare": ["daycare", "childcare", "babysitter"],
    "snacks_prices": ["chips", "soda", "snacks", "candy", "fast food", "mcdonald's", "combo"],
    "insurance": ["insurance", "premium", "deductible", "copay"],
    "uk_supermarket": ["tesco", "asda", "sainsbury's", "sainsburys", "morrisons", "lidl", "waitrose", "iceland",
                       "farmfoods", "farm foods", "co-op", "big shop", "weekly shop", "quid", "supermarket"],
    "uk_loyalty_price": ["clubcard", "club card", "nectar card", "nectar price", "loyalty price", "meal deal"],
    "uk_shrinkflation": ["shrinkflation", "smaller", "shrinking", "used to be a pound", "less in the bag"],
    "uk_payslip": ["payslip", "pay slip", "universal credit", "national insurance", "after tax", "living wage",
                   "grand a year", "a month after tax"],
    "uk_energy": ["energy bill", "british gas", "octopus energy", "smart meter", "standing charge", "ofgem",
                  "put the heating on"],
    "uk_rent_tax": ["council tax", "letting agent", "estate agent", "stamp duty", "council house"],
    "uk_boycott": ["boycott", "price gouging", "greedy", "ripping us off", "rip off", "robbery"],
    "karens": ["karen", "karens", "entitled", "entitlement", "the audacity", "audacity", "call the manager", "speak to a manager", "speak to the manager"],
    "hoa_karens": ["hoa", "homeowners association", "hoa president", "hoa fine", "hoa letter"],
    "rude_customers": ["rude customer", "rude customers", "customer service", "retail worker", "retail workers", "retail life", "worst customer",
                       "customers be like", "cashier", "angry customer", "retail", "crazy customer"],
    "hotel_guests": ["hotel guest", "hotel guests", "front desk", "hotel worker", "housekeeping", "hotel life", "night audit", "hotel"],
    "restaurant_guests": ["server life", "serverlife", "waitress", "waiter", "restaurant customers", "my table", "bartender", "drive thru", "server"],
    "bad_tippers": ["no tip", "didn't tip", "tipping", "tipped me", "bad tippers", "tip culture"],
    "plane_passengers": ["flight attendant", "airplane", "seat swap", "switch seats", "my seat", "window seat", "passenger", "passengers", "airline"],
    "parking_fights": ["parking spot", "parking lot", "blocked my driveway", "parked in my", "handicap spot", "parking"],
    "bad_neighbours": ["neighbor", "neighbors", "neighbour", "neighbours", "property line", "my yard", "my fence"],
    "delivery_customers": ["delivery driver", "doordash customer", "doordasher", "dasher", "instacart shopper", "amazon driver", "doordash"],
    "gym_people": ["gym etiquette", "gym karen", "gym creep", "at the gym", "gym members", "planet fitness"],
    "entitled_parents": ["entitled parent", "entitled parents", "bad parents", "kids running around", "mother in law", "teacher life", "parent email"],
    "entitled_influencers": ["influencer", "influencers", "free meal", "for exposure", "collab"],
    "ungrateful_gifts": ["ungrateful", "white elephant", "secret santa", "gift exchange", "angel tree", "worst gift", "gift"],
    "store_returns": ["returns", "return line", "return policy", "refund", "without a receipt"],
    "scalpers": ["scalper", "scalpers", "resellers", "sold out", "pokemon cards", "resale"],
    "bad_dog_owners": ["off leash", "dog owners", "service dog", "fake service dog", "leash"],
    "disney_adults": ["disney adult", "disney adults", "disney world", "disneyland"],
    "marketplace_people": ["facebook marketplace", "is this available", "marketplace", "lowball"],
}

_WORD = re.compile(r"[a-z0-9$']+")


def _norm(text: str) -> str:
    return " " + " ".join(_WORD.findall((text or "").lower().replace("#", " "))) + " "


def score_topics(text: str) -> Dict[str, float]:
    """{topic: score}; a phrase of n words found k times scores k * n (capped so one repeated word can't win)."""
    t = _norm(text)
    out: Dict[str, float] = {}
    for topic, phrases in TOPICS.items():
        s = 0.0
        for p in phrases:
            k = t.count(" " + " ".join(_WORD.findall(p.lower())) + " ")
            if k:
                s += min(k, 4) * len(p.split())
        if s:
            out[topic] = s
    return out


def niche_of(topics: Dict[str, float]) -> Tuple[str, float]:
    best, best_s = "", 0.0
    for niche, names in NICHES.items():
        s = sum(topics.get(n, 0.0) for n in names)
        if s > best_s:
            best, best_s = niche, s
    return best, best_s


def query_topics(query: str) -> Dict[str, float]:
    """Topics a free-text search asks for: the matching topic names themselves plus phrase hits."""
    q = query.lower()
    hits = score_topics(query)
    for name in TOPICS:
        if name.replace("_", " ") in q or name in q:
            hits[name] = hits.get(name, 0) + 3
    for niche, names in NICHES.items():
        if niche.replace("_", " ") in q:
            for n in names:
                hits[n] = hits.get(n, 0) + 1
    return hits
