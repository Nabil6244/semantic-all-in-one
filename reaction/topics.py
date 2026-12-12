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
}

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
