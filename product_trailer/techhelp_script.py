"""Long tech-help scripts (8-15 min) the way Call Spencer builds them, for Tech Help films (techhelp.py).

Study: docs/product_trailer/SPENCER_TECH_HELP_REFERENCE.md, "How Spencer writes long scripts". A small topic is made long by touring every
real setting connected to it (the hunt: 12-20 stops) or by a numbered list of fixes (the list), never by padding. Each stop is a ~45 s loop:
spoken path, the setting's name, what it does, why it fits the topic, a small real moment, the choice ("if you don't use it, turn it off").

This module gives three things, none of which call an AI by itself:
  * THEMES   the stops of each topic, in Spencer's order (easy -> hidden -> most important -> power tool -> the payoff saved for the end), every
             path checked against settings_tree.py so the film can walk it;
  * prompt() the writer prompt for Claude (Studio MCP tool `techhelp_script_prompt`, or pasted into a chat) with the recipe, the word budget and
             the exact stops for the topic;
  * check()  a finished script against the recipe and the walk planner: length, hook + saved payoff, stops the film will really show, lines that
             ask for a change the film cannot show, re-hook, outro, tone.
CLI: python -m product_trailer.techhelp_script prompt "is my phone listening" --minutes 10
     python -m product_trailer.techhelp_script check script.txt --minutes 10
"""
from __future__ import annotations

import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .settings_tree import TREES

WPM = 190                    # Spencer's pace is ~195 words a minute; Edge voices run a little slower
PLATFORM_NAME = {"ios": "iPhone", "oneui": "Samsung Galaxy", "tv": "smart TV", "web": "Gmail on a computer"}
TIERS = ("easy", "hidden", "important", "power", "payoff")
TIER_SAY = {"easy": "the one everyone knows", "hidden": "hidden ones most people never find", "important": "probably the most important",
            "power": "a power tool most people don't know about", "payoff": "the payoff promised in the hook, saved for last"}


def _s(tier: str, path: str, do: str, why: str) -> Dict[str, Any]:
    """One stop: `path` is "Page > Page > Row" from the Settings root, `do` off / on / delete / review / look."""
    return {"tier": tier, "path": [p.strip() for p in path.split(">")] if path else [], "do": do, "why": why}


# topic -> platform -> stops in the order a script visits them. A "look" stop has no path: something on the phone to point at (no walk).
THEMES: Dict[str, Dict[str, List[Dict[str, Any]]]] = {
    "listening": {
        "ios": [
            _s("easy", "Apple Intelligence & Siri > Talk & Type to Siri > Talk to Siri", "off", "to hear its wake word Siri has to listen all the time"),
            _s("easy", "Apple Intelligence & Siri > Talk & Type to Siri > Press Side Button for Siri", "off", "only if you never use Siri at all"),
            _s("easy", "Apple Intelligence & Siri > Siri & Dictation History > Delete Siri & Dictation History", "delete", "the recordings and transcripts already kept"),
            _s("hidden", "General > Keyboard > Enable Dictation", "off", "the little microphone on the keyboard that starts listening when you brush it"),
            _s("hidden", "Accessibility > Voice Control", "off", "controls the phone by voice, so it must listen"),
            _s("hidden", "Accessibility > Sound Recognition > Sound Recognition", "off", "listens all day for sounds like a doorbell or a baby crying"),
            _s("hidden", "Accessibility > Sound Recognition > Name Recognition", "off", "listens for your name"),
            _s("hidden", "Accessibility > Audio & Visual > Live Listen", "off", "turns the phone into a remote microphone for devices on your account"),
            _s("hidden", "Accessibility > Vocal Shortcuts > Vocal Shortcuts", "off", "listens for custom phrases you set up"),
            _s("hidden", "Accessibility > Siri > Always Listen for “Siri”", "off", "a second always-listening switch, even with the cover closed"),
            _s("important", "Privacy & Security > Microphone", "review", "every app that asked for your microphone; turn off any that don't need it"),
            _s("important", "Privacy & Security > Speech Recognition", "review", "apps that send your recorded voice to be turned into text"),
            _s("important", "Privacy & Security > Tracking > Allow Apps to Request to Track", "off", "stops apps asking to follow you across other apps"),
            _s("important", "Privacy & Security > Analytics & Improvements > Improve Siri & Dictation", "off", "sends audio of your requests to Apple to study"),
            _s("important", "Privacy & Security > Apple Advertising > Personalized Ads", "off", "why an ad shows up for something you only talked about"),
            _s("power", "Privacy & Security > App Privacy Report > Turn On App Privacy Report", "on", "a report of every time an app used the microphone"),
            _s("power", "Privacy & Security > Safety Check > Manage Sharing & Access", "review", "every app and person with access, in one place"),
            _s("payoff", "", "look", "the orange dot at the top of the screen: something is using the microphone right now; swipe down to see which app"),
        ],
        "oneui": [
            _s("easy", "Advanced features > Bixby > Voice wake-up", "off", "Bixby listens for 'Hi Bixby' all the time"),
            _s("easy", "Google > All services > Voice Match > Hey Google", "off", "Google Assistant listens for 'Hey Google'"),
            _s("hidden", "General management > Samsung Keyboard settings > Voice input", "off", "the keyboard microphone"),
            _s("important", "Security and privacy > Permission manager > Microphone", "review", "every app that can use the microphone"),
            _s("important", "Security and privacy > Privacy controls > Microphone access", "off", "one switch that blocks the microphone for every app (turn it back on for calls with apps)"),
            _s("important", "Security and privacy > More privacy settings > Customisation Service", "off", "Samsung learns from how you use the phone for ads"),
            _s("power", "Security and privacy > More privacy settings > Ads > Delete advertising ID", "delete", "wipes the profile advertisers built on you"),
            _s("payoff", "", "look", "the green dot in the top corner: the camera or microphone is on right now"),
        ],
    },
    "tracking": {
        "ios": [
            _s("easy", "Privacy & Security > Tracking > Allow Apps to Request to Track", "off", "apps can't even ask to follow you across other apps"),
            _s("hidden", "Privacy & Security > Location Services > System Services > Significant Locations", "review", "a list of every place you go often"),
            _s("hidden", "Privacy & Security > Location Services > System Services > Location-Based Suggestions", "off", "location sent to Apple for suggestions"),
            _s("hidden", "Privacy & Security > Location Services > System Services > iPhone Analytics", "off", "location sent with analytics"),
            _s("hidden", "Privacy & Security > Location Services > System Services > Routing & Traffic", "off", "your trips sent to improve maps"),
            _s("important", "Privacy & Security > Location Services > Weather", "review", "set apps to While Using, never Always"),
            _s("important", "Privacy & Security > Apple Advertising > Personalized Ads", "off", "ads built from what Apple knows about you"),
            _s("important", "Privacy & Security > Analytics & Improvements > Share iPhone Analytics", "off", "usage data sent to Apple"),
            _s("power", "Apps > Safari > Prevent Cross-Site Tracking", "on", "websites can't follow you to other websites"),
            _s("power", "Privacy & Security > Safety Check > Manage Sharing & Access", "review", "who can see your location"),
            _s("payoff", "", "look", "the little arrow at the top of the screen: an app is using your location right now"),
        ],
        "oneui": [
            _s("easy", "Location > App permissions", "review", "which apps can see where you are"),
            _s("hidden", "Location > Location services", "review", "Google Location Accuracy and Location History"),
            _s("important", "Security and privacy > More privacy settings > Customisation Service", "off", "Samsung's profile of you"),
            _s("important", "Security and privacy > More privacy settings > Send diagnostic data", "off", "usage data sent to Samsung"),
            _s("power", "Google > All services > Ads > Delete advertising ID", "delete", "the ID that ties ads to you"),
        ],
    },
    "search": {
        "ios": [
            _s("hidden", "Search > Share My Searches", "off", "sends Apple what you type into Safari, Siri and Spotlight (Apple calls it Help Apple Improve Search)"),
            _s("hidden", "Search > Show Related Content", "off", "your search is sent out to fetch web results and suggestions"),
            _s("easy", "Search > Show Recent Searches", "off", "anyone holding your phone sees what you searched last"),
            _s("important", "Apps > Safari > Search Engine Suggestions", "off", "every letter you type goes to Google before you even press Go"),
            _s("important", "Apps > Safari > Safari Suggestions", "off", "what you type is also sent to Apple for suggestions"),
            _s("important", "Apps > Safari > Search Engine > DuckDuckGo", "on", "a search engine that doesn't keep a profile of your searches (optional)"),
            _s("hidden", "Apps > Safari > Preload Top Hit", "off", "Safari opens the top result in the background before you tap it"),
            _s("important", "Privacy & Security > Analytics & Improvements > Share iPhone Analytics", "off", "usage data sent to Apple"),
            _s("important", "Privacy & Security > Apple Advertising > Personalized Ads", "off", "what you search in the App Store can shape the ads Apple shows you"),
            _s("payoff", "Apps > Safari > Clear History and Website Data", "delete", "wipes the searches already saved on the phone"),
        ],
    },
    "battery": {
        "ios": [
            _s("easy", "Battery > Low Power Mode", "on", "tip one, if you're losing battery right now"),
            _s("hidden", "General > Background App Refresh > Facebook", "off", "apps working while you aren't using them"),
            _s("hidden", "General > Background App Refresh > TikTok", "off", "the same for every app that doesn't need it"),
            _s("hidden", "Privacy & Security > Location Services > System Services > Location-Based Suggestions", "off", "GPS waking up for suggestions"),
            _s("hidden", "Privacy & Security > Location Services > System Services > Routing & Traffic", "off", "GPS waking up for traffic data"),
            _s("important", "Battery > Charging > Optimized Battery Charging", "on", "stops the battery wearing out at 100%"),
            _s("power", "Battery > Battery Health", "look", "how worn your battery really is"),
        ],
        "oneui": [
            _s("easy", "Battery > Power saving", "on", "tip one if you're losing battery right now"),
            _s("hidden", "Battery > Background usage limits", "review", "put apps you rarely use to sleep"),
            _s("important", "Battery > Charging settings > Adaptive", "on", "protects the battery overnight"),
        ],
    },
    "ai": {
        "ios": [
            _s("easy", "Apple Intelligence & Siri > Apple Intelligence", "off", "the AI features and the space they take"),
            _s("hidden", "General > iPhone Storage > Apple Intelligence", "look", "how many gigabytes the AI models use"),
            _s("important", "Privacy & Security > Analytics & Improvements > Improve Siri & Dictation", "off", "your requests sent to Apple"),
            _s("power", "Apple Intelligence & Siri > Siri & Dictation History > Delete Siri & Dictation History", "delete", "what's already stored"),
        ],
        "oneui": [
            _s("easy", "Galaxy AI > Process data only on device", "on", "AI requests stay on the phone instead of Samsung's servers"),
            _s("hidden", "Galaxy AI > Call assist", "review", "AI listening to calls to translate or summarise them"),
            _s("important", "Security and privacy > More privacy settings > Android System Intelligence", "review", "Google's on-phone AI"),
        ],
        "web": [
            _s("easy", "General > Smart features", "off", "Gmail's AI reading your email"),
            _s("hidden", "General > Smart features in other products", "off", "the same in Google Maps, Wallet and more"),
            _s("important", "Data & Privacy > Web & App Activity", "review", "what Google keeps from your searches"),
            _s("payoff", "General > Save Changes", "on", "nothing changes until you save"),
        ],
    },
    "spam": {
        "ios": [
            _s("easy", "Apps > Phone > Silence", "on", "unknown callers go straight to voicemail"),
            _s("hidden", "Apps > Messages > Unknown & Spam > Screen Unknown Senders", "on", "texts from strangers go to their own list"),
            _s("hidden", "Apps > Messages > Unknown & Spam > Filter Spam", "on", "spam texts filtered out"),
            _s("important", "Apps > Messages > Send Read Receipts", "off", "scammers can't see you read their text"),
            _s("power", "Apps > Phone > Call Blocking & Identification", "review", "carrier spam blockers"),
        ],
        "oneui": [
            _s("easy", "Apps > Phone > Caller ID and spam protection > Caller ID and spam protection", "on", "shows who is really calling"),
            _s("hidden", "Apps > Phone > Caller ID and spam protection > Block spam and scam calls", "on", "blocks known scam numbers"),
            _s("power", "Security and privacy > Auto Blocker > Auto Blocker", "on", "blocks risky apps and commands"),
        ],
    },
    "tv": {
        "tv": [
            _s("easy", "Privacy > Viewing Information Services", "off", "the TV screenshots what you watch (ACR) to sell ads"),
            _s("hidden", "Privacy > Interest-Based Advertisement", "off", "ads built from your viewing"),
            _s("hidden", "Privacy > Voice Recognition Services", "off", "the remote's microphone"),
            _s("important", "Privacy > Limit Ad Tracking", "on", "the TV's ad ID stops following you"),
            _s("power", "Privacy > Reset Advertising ID", "delete", "wipes the ad profile"),
        ],
    },
}
TOPIC_WORDS = {
    "listening": ("listen", "listening", "listens", "microphone", "mic", "siri", "bixby", "hey google", "spying", "eavesdrop", "recording"),
    "tracking": ("track", "tracking", "tracks", "location", "follow", "following", "whereabouts", "ads", "advertising"),
    "search": ("search", "searches", "searching", "spotlight", "search engine", "google search", "browsing", "browser history", "safari"),
    "battery": ("battery", "drain", "draining", "charge", "charging"),
    "ai": ("ai", "apple intelligence", "galaxy ai", "gemini", "smart features", "artificial intelligence"),
    "spam": ("spam", "scam", "robocall", "robocalls", "unknown callers", "calls", "texts"),
    "tv": ("tv", "television", "smart tv", "roku", "samsung tv", "lg tv"),
}


def tree_path_ok(platform: str, path: Sequence[str]) -> bool:
    """True when the path walks the platform's settings tree: each label a row of the page before, the last one the row to change."""
    tree = TREES.get(platform) or {}
    page = tree.get("root")
    for k, label in enumerate(path):
        if page is None:
            return False
        row = next((r for sec in page["sections"] for r in sec["rows"] if r["label"] == label), None)
        if row is None:
            return False
        if k < len(path) - 1:
            page = tree.get(row.get("to") or "")
    return True


def topic_of(text: str) -> str:
    """The theme of a title or topic ("Is my phone listening?" -> "listening"); listening when nothing matches (the biggest topic)."""
    low = f" {text.lower()} "
    scores = {t: sum(len(re.findall(rf"\b{re.escape(w)}\b", low)) for w in ws) for t, ws in TOPIC_WORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "listening"


def stops_for(topic: str, platforms: Sequence[str]) -> Dict[str, List[Dict[str, Any]]]:
    theme = THEMES.get(topic) or THEMES["listening"]
    out = {p: theme[p] for p in platforms if p in theme}
    return out or {p: theme[p] for p in list(theme)[:1]}


def _say_path(platform: str, st: Dict[str, Any]) -> str:
    return " > ".join(["Settings", *st["path"]]) if st["path"] else "(no menu: point at it on screen)"


def prompt(topic: str, *, minutes: float = 10, platforms: Sequence[str] = ("ios", "oneui"), fmt: str = "") -> str:
    """The writer prompt for one long script. `topic` is the video's title or idea; `fmt` "hunt" (one question, every related setting) or "list"
    (numbered fixes; battery / storage topics); "" picks by topic."""
    theme = topic_of(topic)
    fmt = fmt or ("list" if theme == "battery" else "hunt")
    words = int(round(minutes * WPM, -1))
    plat = stops_for(theme, platforms)
    n_stops = sum(len(v) for v in plat.values())
    lines = [
        f"Write the voice-over script for a {minutes:g}-minute tech-help video in the Call Spencer style.",
        f"Title / topic: {topic}",
        f"Length: about {words} words (spoken at ~{WPM} words a minute). One sentence per line. No headings, no stage directions, no emojis, no brackets.",
        "",
        "HOW THE VIDEO WORKS",
        "The picture is a live phone screen that walks the menus as the narrator names them, with a red ring on each switch as it changes. "
        "So every menu and every setting must be said with its exact name, in order, the moment it is opened or changed.",
        "",
        "STRUCTURE",
        "1. Hook (first ~30 s, 4-6 lines): ask the title's question, answer it honestly at once (\"Yes, it actually is.\"), calm it "
        "(\"not always in the scary way you might think\"), promise control (\"you should know how to control it\"), and give a roadmap that "
        f"SAVES ONE PAYOFF FOR THE END (\"and the last thing we'll look at is ...\"). No channel name, no \"subscribe\", no \"welcome back\".",
        "2. Straight in: the next line is \"First, open Settings.\"",
        ("3. The tour: visit the stops below in this order. Each stop is one ~45-second loop of 5-8 lines:\n"
         "   a) the path, spoken as you go: \"go back, scroll down a little bit, and tap Privacy & Security, then Microphone.\"\n"
         "   b) the setting's exact name: \"You'll see Talk to Siri right here.\"\n"
         "   c) what it does, in plain words, for someone who is not technical.\n"
         "   d) why it belongs in this video (tie it back to the title's worry).\n"
         "   e) one small real-life moment (\"sometimes I brush that little microphone by accident and it starts typing a text\").\n"
         "   f) the choice, never an order: \"If you never use it, turn off Talk to Siri.\" The change line must say turn off / turn on / delete / tap + the exact name.")
        if fmt == "hunt" else
        ("3. The list: number every fix (\"Tip number one ...\", then \"Another one ...\", \"The next one ...\"). Tip one is the instant fix for someone "
         "with the problem right now. Each tip is a ~40-second loop: the path spoken as you go, the exact setting name, what it does, why it helps, "
         "the choice (\"if you don't need it, turn it off\") with turn off / turn on / tap + the exact name on the change line."),
        "4. Around 60% through, re-hook once with the title's worry as a relatable moment (\"You talk about shoes and an hour later there's an ad "
        "for shoes. Isn't that weird? Is my phone listening?\") and then carry on.",
        "5. If the video covers iPhone and Samsung: all iPhone stops first, then one line \"Now, if you have a Samsung Galaxy, ...\" and its stops.",
        "6. The payoff you promised in the hook comes last.",
        "7. Outro (2-3 lines): answer the title's question again in one sentence, ask viewers to tell you in the comments which setting surprised "
        "them, and \"share this with someone who still has it on\". Nothing else.",
        "",
        "TONE",
        "Calm, friendly, first person, like helping a parent at the kitchen table. \"You can\", \"if you want\", \"I would\", \"you might\" -- "
        "never \"you must\" or shouting. Short sentences. Say \"tap\", not \"click\". No fake facts: only claim what the setting's own screen says.",
        "",
        f"THE STOPS ({n_stops}; use the exact names, keep the order, you may skip one or two if the length is short)",
    ]
    for p, stops in plat.items():
        lines.append(f"{PLATFORM_NAME.get(p, p)}:")
        for k, st in enumerate(stops, 1):
            act = {"off": "turn off", "on": "turn on", "delete": "tap (delete)", "review": "open and review", "look": "point at it"}[st["do"]]
            lines.append(f"  {k}. [{st['tier']}: {TIER_SAY[st['tier']]}] {_say_path(p, st)}  ->  {act}. Why: {st['why']}.")
    lines += ["", "Return only the script text."]
    return "\n".join(lines)


# ---- the checker --------------------------------------------------------------------------------------------------

_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“])")
_ROADMAP_END = re.compile(r"\b(?:the last thing|at the end|last (?:one|thing|of all)|stay (?:to|until) the end|save(?:d)? (?:the best )?for last|finally,? we'?ll)\b", re.I)
_INTRO = re.compile(r"\b(?:subscribe|welcome back|my name is|in today'?s video|hey guys|what'?s up)\b", re.I)
_ORDER = re.compile(r"\b(?:you must|you need to|you have to|do it now|right now or)\b", re.I)
_CHOICE = re.compile(r"\b(?:you can|if you|you might|you may|i would|i'?d)\b", re.I)
_NAMED_CHANGE = re.compile(r"\b(?:turn (?:off|on)|tap|delete|open|toggle)\s+(?:off\s+|on\s+)?[\"“]?[A-Z]")   # a change that names its setting ("turn off Live Listen")
_COMMENT = re.compile(r"\b(?:comments?|down below|let me know)\b", re.I)


def sentences(text: str) -> List[str]:
    out: List[str] = []
    for para in re.split(r"\n+", text.strip()):
        out += [s.strip() for s in _SENT.split(para.strip()) if s.strip()]
    return out


def _timed(lines: Sequence[str]) -> Tuple[List[float], List[float], List[List[Any]]]:
    starts, ends, words, t = [], [], [], 0.0
    for ln in lines:
        ws = ln.split()
        d = max(0.6, len(ws) * 60.0 / WPM)
        starts.append(t)
        for k, w in enumerate(ws):
            words.append([w, t + d * k / len(ws), t + d * (k + 1) / len(ws)])
        t += d + 0.15
        ends.append(t)
    return starts, ends, words


def check(text: str, *, minutes: Optional[float] = None) -> Dict[str, Any]:
    """Check a long script against the recipe and against what the film can really show. Returns
    {ok, words, minutes, lines, walks, changes, stops, issues, warnings, notes}: `issues` must be fixed, `warnings` are advice."""
    from . import techhelp as TH

    lines = sentences(text)
    nwords = sum(len(ln.split()) for ln in lines)
    mins = nwords / WPM
    issues: List[str] = []
    warnings: List[str] = []
    if not lines:
        return {"ok": False, "words": 0, "minutes": 0.0, "lines": 0, "walks": 0, "changes": [], "stops": 0, "issues": ["the script is empty"], "warnings": [], "notes": []}
    if minutes and abs(mins - minutes) > max(1.0, 0.15 * minutes):
        issues.append(f"length: {nwords} words is about {mins:.1f} min, not {minutes:g} (aim for ~{int(minutes * WPM)} words)")
    # the hook: the first ~30 s
    cum, hook = 0, []
    for ln in lines:
        if cum >= WPM * 0.5:
            break
        hook.append(ln)
        cum += len(ln.split())
    htxt = " ".join(hook)
    if "?" not in htxt:
        warnings.append("hook: no question in the first 30 s (ask the title's question, then answer it)")
    if not _ROADMAP_END.search(htxt):
        issues.append("hook: no payoff saved for the end (\"and the last thing we'll look at is ...\")")
    if _INTRO.search(htxt):
        issues.append(f"hook: cut the intro ('{_INTRO.search(htxt).group(0)}') -- go straight to the question")
    # what the film will really show
    starts, ends, words = _timed(lines)
    try:
        _, layers, notes = TH.apply_runs([], [], lines, starts, ends, words)
    except Exception as exc:   # noqa: BLE001 -- a planner failure is a finding, not a crash
        layers, notes = [], [f"planner failed: {type(exc).__name__}: {exc}"]
    walks = [L for L in layers if L.get("type") == "pt_screen"]
    changes: List[str] = []
    for L in walks:
        for x in TH.run_results(L["ui"]):
            if x not in changes:
                changes.append(x)
    taps = sum(1 for L in walks for st in L["ui"].get("script", []) if not st.get("back"))
    covered = [(float(L["start"]) - 0.2, float(L["end"]) + 0.2) for L in walks]
    lost = [ln for ln, a in zip(lines, starts) if _NAMED_CHANGE.search(ln) and not any(a0 <= a <= b0 for a0, b0 in covered)]
    want = max(6, round(mins * 1.2))
    if len(changes) < want:
        issues.append(f"stops: the film will show {len(changes)} changed settings; a {mins:.0f}-min video needs about {want} "
                      "(add stops from the prompt's list, each named exactly)")
    for ln in lost[:8]:
        issues.append(f"no screen for: \"{ln[:90]}\" (name the menus on the way, with the exact setting name)")
    if len(lost) > 8:
        issues.append(f"... and {len(lost) - 8} more lines like that")
    # re-hook and outro
    mid = [ln for ln, a in zip(lines, starts) if 0.4 * starts[-1] <= a <= 0.75 * starts[-1]]
    if not any("?" in ln for ln in mid):
        warnings.append("re-hook: no question between 40% and 75% (bring the title's worry back once, as a real moment)")
    tail = " ".join(lines[-3:])
    if not _COMMENT.search(tail):
        warnings.append("outro: ask a question for the comments in the last lines")
    # tone
    orders, choices = len(_ORDER.findall(text)), len(_CHOICE.findall(text))
    if choices < 2 * max(1.0, mins):
        warnings.append(f"tone: only {choices} 'you can / if you' -- offer choices, not orders (Spencer: ~5 a minute)")
    if orders > max(2, mins / 2):
        warnings.append(f"tone: {orders} orders ('you must / you need to') -- soften them")
    return {"ok": not issues, "words": nwords, "minutes": round(mins, 1), "lines": len(lines), "walks": len(walks), "taps": taps,
            "changes": changes, "stops": len(changes), "issues": issues, "warnings": warnings, "notes": notes}


def report(res: Dict[str, Any]) -> str:
    out = [f"{'OK' if res['ok'] else 'FIX'}: {res['words']} words, ~{res['minutes']} min, {res['lines']} lines; "
           f"the film shows {res.get('walks', 0)} walk(s), {res.get('taps', 0)} taps, {res['stops']} changed settings"]
    out += [f"  - {c}" for c in res["changes"]]
    out += [f"ISSUE: {x}" for x in res["issues"]] + [f"advice: {x}" for x in res["warnings"]]
    return "\n".join(out)


def main(argv: Sequence[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m product_trailer.techhelp_script")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("prompt")
    p1.add_argument("topic")
    p1.add_argument("--minutes", type=float, default=10)
    p1.add_argument("--platforms", default="ios,oneui")
    p1.add_argument("--format", default="", choices=["", "hunt", "list"])
    p2 = sub.add_parser("check")
    p2.add_argument("file")
    p2.add_argument("--minutes", type=float, default=None)
    a = ap.parse_args(list(argv))
    if a.cmd == "prompt":
        print(prompt(a.topic, minutes=a.minutes, platforms=[p.strip() for p in a.platforms.split(",") if p.strip()], fmt=a.format))
        return 0
    res = check(open(a.file, encoding="utf-8").read(), minutes=a.minutes)
    print(report(res))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
