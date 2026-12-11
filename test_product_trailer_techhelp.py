"""Tech-help step parser (product_trailer/techhelp.py): spoken settings paths -> iPhone / Samsung settings walks timed to the words."""
from product_trailer import techhelp
from product_trailer import techhelp as TH
from product_trailer.settings_tree import TREES, parents


def words(text, start=0.0, wps=3.2):
    out, t = [], start
    for w in text.split():
        out.append({"text": w, "start": t, "end": t + 0.25})
        t += 1 / wps
    return out


def labels_tapped(ui):
    out = []
    for s in ui["script"]:
        out.append("<back>" if s.get("back") else ui["pages"][s["page"]]["sections"][s["sec"]]["rows"][s["row"]]["label"])
    return out


def check_ui(ui):
    """Script is in time order, every tap points at a real row, every `to` points at a drawn page."""
    ats = [s["at"] for s in ui["script"]]
    assert ats == sorted(ats) and all(b - a >= 0.7 for a, b in zip(ats, ats[1:]))
    for p in ui["pages"]:
        for sec in p["sections"]:
            for row in sec["rows"]:
                assert "alias" not in row
                if "to" in row:
                    assert 0 <= row["to"] < len(ui["pages"])
    for s in ui["script"]:
        if not s.get("back"):
            assert ui["pages"][s["page"]]["sections"][s["sec"]]["rows"][s["row"]]


def test_trees_are_connected():
    for skin, tree in TREES.items():
        par = parents(tree)
        for k in tree:
            assert k == "root" or k in par, f"{skin}:{k} cannot be reached from Settings"


def test_spoken_iphone_path_fills_skipped_page_and_sets_check():
    text = ("Researchers found that modified charging cables can hack your phone. On your iPhone go to Settings, then Wired Accessories, "
            "and I would select Always Ask instead of letting it connect automatically.")
    W = words(text)
    ui = techhelp.plan_steps(text, W, 0, W[-1]["end"] + 1)
    check_ui(ui)
    assert ui["skin"] == "ios"
    assert labels_tapped(ui) == ["Privacy & Security", "Wired Accessories", "Always Ask"]   # Privacy & Security was never said: filled in
    t_always = next(w["start"] for w in W if w["text"] == "Always")
    assert abs(ui["script"][-1]["at"] - (t_always + 0.25 + 0.25 / 1)) < 0.6


def test_turn_off_sets_switch_start_state_on_samsung():
    text = ("On your Samsung Galaxy open Settings and go to Security and privacy. Tap Auto Blocker and turn it on. "
            "Then turn on Block commands by USB cable too.")
    ui = techhelp.plan_steps(text, words(text))
    check_ui(ui)
    assert ui["skin"] == "oneui"
    assert labels_tapped(ui)[:3] == ["Security and privacy", "Auto Blocker", "Auto Blocker"]
    master = ui["pages"][2]["sections"][0]["rows"][0]
    assert master["master"] and master["toggle"] is False, "starts Off so the tap turns it On"


def test_iphone_toggle_off_and_unknown_words_ignored():
    text = ("Everyone using Siri should know this. Go to Settings, scroll down to Privacy and Security, then Analytics and Improvements, "
            "and turn off Improve Siri and Dictation. Apple keeps your recordings otherwise.")
    ui = techhelp.plan_steps(text, words(text))
    check_ui(ui)
    assert labels_tapped(ui) == ["Privacy & Security", "Analytics & Improvements", "Improve Siri & Dictation"]
    p = ui["pages"][2]
    row = next(r for s in p["sections"] for r in s["rows"] if r["label"] == "Improve Siri & Dictation")
    assert row["toggle"] is True, "starts On so the tap turns it Off"


def test_spam_calls_script_both_phones():
    ios_text = "Here's how to stop spam calls. On iPhone go to Settings, then Apps, then Phone, and under Screen Unknown Callers choose Silence."
    ui = techhelp.plan_steps(ios_text, words(ios_text))
    check_ui(ui)
    assert labels_tapped(ui) == ["Apps", "Phone", "Silence"]
    and_text = "On Android open Settings, go to Apps, then Phone, then Caller ID and spam protection, and turn on Block spam and scam calls."
    ui2 = techhelp.plan_steps(and_text, words(and_text))
    check_ui(ui2)
    assert ui2["skin"] == "oneui"
    assert labels_tapped(ui2) == ["Apps", "Phone", "Caller ID and spam protection", "Block spam and scam calls"]


def test_no_setting_named_gives_none():
    text = "This is honestly one of the most important videos I have made this year, so stay with me."
    assert techhelp.plan_steps(text, words(text)) is None


def test_written_steps_cell_wins_and_reads_on_off():
    cell = "iphone: Settings > Privacy & Security > Tracking > Allow Apps to Request to Track = off; android: Settings > Security and privacy > Auto Blocker = on"
    assert set(techhelp.parse_steps(cell)) == {"ios", "oneui"}
    ui = techhelp.plan_steps("Let's fix tracking.", (), 0, 8, platform="ios", steps=cell)
    check_ui(ui)
    assert labels_tapped(ui) == ["Privacy & Security", "Tracking", "Allow Apps to Request to Track"]
    assert ui["pages"][2]["sections"][0]["rows"][0]["toggle"] is True
    ui2 = techhelp.plan_steps("Now Samsung.", (), 0, 8, platform="oneui", steps=cell)
    assert labels_tapped(ui2)[-1] == "Auto Blocker"


def test_runs_join_step_lines_and_bridge_one_explaining_line():
    texts = ["Your phone might be leaking data right now.",
             "On your iPhone go to Settings, then Privacy and Security.",
             "This is where most of the tracking settings live.",
             "Tap Tracking and turn off Allow Apps to Request to Track.",
             "Now on your Samsung open Settings and go to Security and privacy.",
             "Thanks for watching."]
    starts = [0, 4, 9, 12, 17, 22]
    ends = starts[1:] + [25]
    runs = techhelp.walk_runs(texts, starts, ends)
    assert [(r["skin"], r["lines"]) for r in runs] == [("ios", [1, 2, 3]), ("oneui", [4])]


def test_apply_runs_clears_the_stretch_and_lays_the_panel():
    texts = ["Intro line here.", "On your iPhone go to Settings, then Wired Accessories, and select Always Ask.", "Outro line."]
    starts, ends = [0, 3, 12], [3, 12, 15]
    shots = [{"id": "s01", "start": 0, "end": 5, "kind": "plate"}, {"id": "s02", "start": 5, "end": 10, "kind": "plate"}, {"id": "s03", "start": 10, "end": 15, "kind": "plate"}]
    layers = [{"type": "pt_card", "start": 6, "end": 9}, {"type": "pt_subtitle", "start": 0, "end": 15}, {"type": "pt_card", "start": 11, "end": 14}]
    shots2, layers2, notes = techhelp.apply_runs(shots, layers, texts, starts, ends)
    assert [s["id"] for s in shots2 if s["kind"] == "plate"] == ["s01", "s03b"]
    assert next(s for s in shots2 if s["id"] == "s01")["end"] == 3 and next(s for s in shots2 if s["id"] == "s03b")["start"] == 12
    th = [s for s in shots2 if s["id"].startswith("th")]
    assert th and all(s["frame_side"] == "right" and s["phone"] == "iPhone 17 Pro" for s in th)
    assert abs(th[0]["start"] - 3) < 1e-6 and abs(th[-1]["end"] - 12) < 1e-6
    types = [L["type"] for L in layers2]
    assert "pt_subtitle" in types and types.count("pt_card") == 1          # the card inside the stretch is gone, the one after it trimmed and kept
    scr = next(L for L in layers2 if L["type"] == "pt_screen")
    assert scr["ui"]["skin"] == "ios" and len(scr["ui"]["script"]) == 3 and notes
    assert all(0 < s["at"] < scr["end"] - scr["start"] for s in scr["ui"]["script"]), "tap times are relative to the panel's start"


def test_captions_move_beside_the_panel_only_while_it_is_up():
    layers = [{"type": "pt_screen", "start": 5, "end": 10, "ui": {}},
              {"type": "pt_subtitle", "chunks": [{"start": 1, "end": 3, "text": "a"}, {"start": 6, "end": 8, "text": "b"}, {"start": 11, "end": 12, "text": "c"}]}]
    assert techhelp.captions_beside(layers) == 1
    ch = layers[1]["chunks"]
    assert "cx" not in ch[0] and ch[1]["cx"] > 0.6 and "cx" not in ch[2]


def test_xray_never_in_tech_help():
    shots = [{"id": "s01", "start": 0, "end": 4, "exit": "cut", "kind": "product", "object": "xray", "seed": 100, "explode": [0, 0.6]},
             {"id": "s02", "start": 4, "end": 8, "kind": "product", "object": "phone", "phone": "x", "move": "hero"}]
    assert techhelp.swap_banned(shots, "iPhone 17 Pro") == 1
    assert shots[0]["object"] == "phone" and shots[0]["phone"] == "iPhone 17 Pro" and "explode" not in shots[0] and shots[0]["end"] == 4


def test_news_clipping_and_comment_cards():
    c = techhelp.clipping_for("Researchers found that a modified charging cable can hack your phone in seconds.")
    assert c["kicker"] == "Research" and c["headline"].startswith("Modified charging cable") and c["highlight"] == "hack your phone"
    assert techhelp.clipping_for("According to The Verge, Google is quietly reading your Gmail to train its AI.")["kicker"] == "The Verge"
    assert techhelp.clipping_for("Apple paid 95 million dollars over Siri recording private conversations.")["kicker"] == "Lawsuit"
    assert techhelp.clipping_for("Your iPhone battery drains because of this setting.") is None
    q = techhelp.comment_for("A lot of you asked if your phone is really listening to you.")
    assert q["kind"] == "comment" and q["headline"] == "Is my phone really listening to me?"
    assert techhelp.comment_for("This setting is really important.") is None


def test_path_chip_follows_taps_and_ends_on_state():
    text = "On your Samsung open Settings, go to Security and privacy, tap Auto Blocker and turn it on."
    ui = techhelp.plan_steps(text, words(text))
    chip = techhelp.path_chip(ui)
    assert [x["text"] for x in chip["items"]] == ["Settings", "Security and privacy", "Auto Blocker"]
    assert chip["state"]["text"] == "ON"


def test_apply_runs_puts_clipping_on_source_line():
    texts = ["Researchers found that a modified charging cable can hack your phone in seconds.", "On your iPhone go to Settings, then Wired Accessories, and select Always Ask.", "Bye."]
    shots = [{"id": "s01", "start": 0, "end": 15, "kind": "plate"}]
    shots2, layers2, notes = techhelp.apply_runs(shots, [], texts, [0, 5, 13], [5, 13, 15])
    clip = next(L for L in layers2 if L["type"] == "pt_clipping")
    assert clip["start"] < 1 and clip["end"] <= 5 and any(L["type"] == "pt_path" for L in layers2)
    assert any(s["id"].startswith("tc") and s["frame_side"] == "right" for s in shots2)


# ---------- step: the presenter (AI host beside the screen, the owner's own recording) ----------
def _th_spec():
    shots = [{"id": "s01", "start": 0.0, "end": 8.0, "kind": "product"},
             {"id": "th01", "start": 8.0, "end": 18.0, "kind": "product", "frame_side": "right"},
             {"id": "s03", "start": 18.0, "end": 52.0, "kind": "product"},
             {"id": "s04", "start": 52.0, "end": 56.0, "kind": "black"}]
    layers = [{"type": "pt_clipping", "start": 0.15, "end": 4.0},
              {"type": "pt_screen", "start": 8.1, "end": 17.9}, {"type": "pt_path", "start": 8.1, "end": 17.9},
              {"type": "pt_stat", "start": 30.0, "end": 34.0},
              {"type": "pt_subtitle", "chunks": []}, {"type": "pt_card", "start": 52.2, "end": 56.0}]
    return {"duration": 56.0, "shots": shots, "layers": layers, "product_trailer": {}}


def test_step_lines_are_walk_openers():
    spoken = ("Your phone might be listening to you. Here is how to stop it. Open Settings and tap Privacy and Security. "
              "Then tap Microphone. That list shows every app that can hear you. Now on a Galaxy, go to Settings and tap Security and privacy.")
    lines = TH.step_lines(spoken)
    assert lines[0].startswith("Open Settings")
    assert not any(x.startswith("Then tap Microphone") for x in lines)        # the same walk, not a new one
    assert not any("listening" in x for x in lines)


def test_host_lines_take_walk_openers_as_extra():
    from product_trailer import host as ph
    filler = " ".join(f"Point {i} about why this setting matters is worth a short sentence." for i in range(10))
    spoken = f"Your phone might be listening. {filler} Open Settings and tap Privacy and Security. {filler} Bye for now."
    said = ph.host_lines(spoken, TH.step_lines(spoken))
    assert "Open Settings and tap Privacy and Security." in said


def test_host_beside_screen_keeps_panel():
    from product_trailer import host as ph
    spec = _th_spec()
    info = {"key": "k", "groups": [{"t0": 9.0, "pieces": [["a.mp4", 0.0, 5.0]], "text": "open settings"},
                                   {"t0": 20.0, "pieces": [["b.mp4", 0.0, 4.0]], "text": "talk"}]}
    notes = ph.apply(spec, info, "/tmp/unused", make_clip=lambda *a: None)
    hosts = {s["id"]: s for s in spec["shots"] if s["id"].endswith("_host")}
    assert hosts["h01_host"].get("frame_side") == "right" and "frame_side" not in hosts["h02_host"]
    assert [L["type"] for L in spec["layers"]].count("pt_screen") == 1 and any(L["type"] == "pt_path" for L in spec["layers"])
    assert "beside the screen" in notes[0]


def test_recording_windows_and_apply():
    spec = _th_spec()
    wins = TH.recording_windows(spec)
    assert (8.1, 17.9, True) in wins                                    # beside the walk
    assert wins[0][:1] == (0.0,) and wins[0][2]                         # he opens the film, beside the clipping card
    full = [w for w in wins if not w[2]]
    assert any(abs(b - 52.0) < 0.3 for a, b, _ in full)                 # the sign-off, before the end card
    assert not any(a < 34.0 and b > 30.0 for a, b, _ in full)           # never over a stat card
    notes = TH.apply_recording(spec, "my_recording.mp4")
    rec = [s for s in spec["shots"] if s["id"].startswith("rec")]
    assert rec and all(s["in_s"] == s["start"] and s["file"] == "my_recording.mp4" for s in rec)
    assert any(s.get("frame_side") == "right" for s in rec)
    assert any(L["type"] == "pt_screen" for L in spec["layers"]) and any(L["type"] == "pt_clipping" for L in spec["layers"])
    shots = sorted(spec["shots"], key=lambda s: s["start"])
    assert all(abs(a["end"] - b["start"]) < 1e-6 for a, b in zip(shots, shots[1:]))   # no gaps, no overlaps
    assert notes


# ---------- step 5: TV and web screens ----------
def test_platform_tv_and_web():
    assert TH.platform_of("Grab your TV remote and open Settings") == "tv"
    assert TH.platform_of("Open Gmail on your computer") == "web"
    assert TH.platform_of("On your iPhone open Settings") == "ios"
    assert TH.platform_of("Then tap General", "tv") == "tv"


def test_tv_walk_turns_off_viewing_data():
    ui = TH.plan_steps("On your TV, go to Settings, then Privacy, and turn off Viewing Information Services.", a=0, b=8)
    assert ui and ui["skin"] == "tv"
    labels = [ui["pages"][s["page"]]["sections"][s["sec"]]["rows"][s["row"]]["label"] for s in ui["script"] if not s.get("back")]
    assert labels == ["Privacy", "Viewing Information Services"]
    last = ui["script"][-1]
    assert ui["pages"][last["page"]]["sections"][last["sec"]]["rows"][last["row"]]["toggle"] is True   # on before, the tap turns it off


def test_web_walk_smart_features():
    ui = TH.plan_steps("In Gmail on your computer, open Settings, click General, and turn off Smart features.", a=0, b=8)
    assert ui and ui["skin"] == "web"
    labels = [ui["pages"][s["page"]]["sections"][s["sec"]]["rows"][s["row"]]["label"] for s in ui["script"] if not s.get("back")]
    assert labels[-1] == "Smart features" and "General" in labels


def test_wide_run_uses_plate_no_chip_and_bubble_presenter():
    texts = ["Your TV may be watching what you watch.", "Grab your TV remote, go to Settings, then Privacy.",
             "Now turn off Viewing Information Services.", "That's it, see you next time."]
    starts, ends = [0.0, 3.0, 7.0, 11.0], [2.8, 6.8, 10.8, 13.0]
    shots = [{"id": "s1", "start": 0.0, "end": 13.0, "kind": "product"}]
    shots, layers, notes = TH.apply_runs(shots, [], texts, starts, ends)
    scr = [L for L in layers if L["type"] == "pt_screen"]
    assert scr and scr[0]["ui"]["skin"] == "tv" and not any(L["type"] == "pt_path" for L in layers)
    assert any(s["kind"] == "plate" for s in shots) and any("TV steps" in n for n in notes)
    spec = {"duration": 13.0, "shots": shots, "layers": layers, "product_trailer": {}}
    TH.apply_recording(spec, "me.mp4")
    rec = [s for s in spec["shots"] if s["id"].startswith("rec") and s.get("frame_side") == "bubble"]
    assert rec and scr[0].get("bubble_at")


# ---------- step 6: hook roadmap, outro recap, hook rotation, balance ----------
def _step6():
    texts = ["Your phone can be hacked through a charging cable.", "We'll look at the iPhone and the Samsung Galaxy, it takes a minute.",
             "On your iPhone, go to Settings, then Privacy and Security, then Wired Accessories, and select Always Ask.",
             "Now on your Samsung Galaxy, open Settings, go to Security and privacy, tap Auto Blocker and turn it on.",
             "So that's it, your cable can't talk to your phone anymore.", "Share this with someone who charges at the airport."]
    starts = [0.0, 3.0, 7.0, 17.0, 27.0, 31.0]
    ends = [2.8, 6.8, 16.8, 26.8, 30.8, 34.0]
    shots = [{"id": "s01", "start": 0.0, "end": 7.0, "kind": "product", "object": "phone", "move": "hero"},
             {"id": "s02", "start": 7.0, "end": 27.0, "kind": "plate"},
             {"id": "s03", "start": 27.0, "end": 34.0, "kind": "product", "object": "phone", "move": "hero"}]
    return texts, starts, ends, shots


def test_run_result_words():
    ui = TH.plan_steps("Go to Settings, tap Auto Blocker and turn it on.", a=0, b=8, platform="oneui")
    assert TH.run_result(ui) == "Auto Blocker: ON"
    ui = TH.plan_steps("Go to Settings, then Wired Accessories, and select Always Ask.", a=0, b=8, platform="ios")
    assert TH.run_result(ui) == "Wired Accessories: Always Ask"


def test_roadmap_recap_and_hook_rotation():
    texts, starts, ends, shots = _step6()
    shots2, layers, notes = TH.apply_runs(shots, [{"type": "pt_subtitle", "chunks": []}], texts, starts, ends)
    road = [L for L in layers if L["type"] == "pt_list" and L["mode"] == "chips"]
    assert road and [x["text"] for x in road[0]["items"]] == ["iPhone", "Samsung Galaxy"] and road[0]["side"] == "left"
    assert 3.0 <= road[0]["start"] < 4.0
    rec = [L for L in layers if L["type"] == "pt_list" and L["mode"] == "check"]
    assert rec and [x["text"] for x in rec[0]["items"]] == ["Wired Accessories: Always Ask", "Auto Blocker: ON"]
    assert 27.0 <= rec[0]["start"] < 29.0                              # on the "So that's it" line (after the walk's last tap), not the share line
    under = [s for s in shots2 if s["start"] < rec[0]["end"] and s["end"] > rec[0]["start"]]
    assert all(s.get("frame_side") == "right" for s in under)
    hook = [s for s in shots2 if s["kind"] == "product" and s["end"] <= 3.0 + 1e-6]
    assert all(s["end"] - s["start"] <= 4.2 for s in hook)
    seq = sorted(shots2, key=lambda s: s["start"])
    assert not any(a.get("kind") == b.get("kind") == "product" and a.get("move") == b.get("move") for a, b in zip(seq, seq[1:]))
    assert any(n.startswith("tech help mix") for n in notes)


def test_roadmap_and_recap_never_replace_review_cards():
    texts, starts, ends, shots = _step6()
    layers = [{"type": "pt_glass", "start": 3.1, "end": 6.5}, {"type": "pt_fact", "start": 27.5, "end": 30.0}]
    _, layers2, _ = TH.apply_runs(shots, layers, texts, starts, ends)
    assert not any(L["type"] == "pt_list" for L in layers2)
    assert any(L["type"] == "pt_glass" for L in layers2) and any(L["type"] == "pt_fact" for L in layers2)


def test_presenter_sits_beside_left_lists():
    from product_trailer import host as ph
    assert ph.left_card({"type": "pt_list", "side": "left"}) and not ph.left_card({"type": "pt_list"})
    texts, starts, ends, shots = _step6()
    shots2, layers, _ = TH.apply_runs(shots, [], texts, starts, ends)
    spec = {"duration": 34.0, "shots": shots2, "layers": layers, "product_trailer": {}}
    wins = TH.recording_windows(spec)
    rec = next(L for L in layers if L["type"] == "pt_list" and L["mode"] == "check")
    assert any(a <= rec["start"] + 0.2 and side for a, b, side in wins if b > rec["start"])


# ---------- narration match: the 3D shows what the line says ----------
def test_subject_move_and_phone():
    assert TH.subject_move("a modified charging cable can hack your phone") == "port"
    assert TH.subject_move("apps can use your camera") == "lens_push"
    assert TH.subject_move("your phone might be listening") is None
    runs = [{"skin": "ios"}, {"skin": "oneui"}]
    assert TH.phone_for("can hack your phone in seconds", runs) == "iPhone 17 Pro"     # the first walk's phone, not the other
    assert TH.phone_for("on your Samsung Galaxy", runs) == "Galaxy S25 Ultra"


def test_hook_card_and_roadmap_show_what_is_said():
    texts, starts, ends, shots = _step6()
    texts[0] = "Researchers found that a modified charging cable can hack your phone in seconds."
    shots2, layers, _ = TH.apply_runs(shots, [], texts, starts, ends)
    card = next(s for s in shots2 if s["id"].startswith("tc"))
    assert card["move"] == "port" and card["phone"] == "iPhone 17 Pro"
    road = sorted((s for s in shots2 if s["id"].startswith("tr")), key=lambda s: s["start"])
    assert [s["phone"] for s in road] == ["iPhone 17 Pro", "Galaxy S25 Ultra"]


def test_master_switch_flips_soon_after_its_page_opens():
    ui = TH.plan_steps("Go to Settings, then Security and privacy, tap Auto Blocker and turn it on.", a=0, platform="oneui")
    taps = [s["at"] for s in ui["script"] if not s.get("back")]
    assert taps[-1] - taps[-2] <= 0.8


# ---------- step 7: rules found on unseen scripts ----------
def _labels(ui):
    return [ui["pages"][s["page"]]["sections"][s["sec"]]["rows"][s["row"]]["label"] for s in ui["script"] if not s.get("back")]


def test_same_name_on_several_pages_is_read_where_the_walk_is():
    ui = TH.plan_steps("Go to Settings, then Apps, and tap Messages. Scroll down to Unknown and Spam.", a=0, platform="ios")
    assert _labels(ui) == ["Apps", "Messages", "Unknown & Spam"]          # not the Messages row of Location Services


def test_explaining_line_names_a_setting_but_taps_nothing():
    texts = ["Google is reading your emails for its AI.", "Open Gmail on your computer and click See all settings.",
             "On the General tab, scroll down to Smart features.", "Uncheck it, then turn off Smart features in other products too.",
             "Your email will reload and the AI features will be gone.", "Share this with anyone who uses Gmail."]
    starts, ends = [0.0, 4.0, 8.0, 12.0, 16.0, 20.0], [3.8, 7.8, 11.8, 15.8, 19.8, 23.0]
    shots = [{"id": "s1", "start": 0.0, "end": 23.0, "kind": "product"}]
    _, layers, _ = TH.apply_runs(shots, [], texts, starts, ends)
    scr = next(L for L in layers if L["type"] == "pt_screen")
    assert TH.run_results(scr["ui"]) == ["Smart features: OFF", "Smart features in other products: OFF"]
    assert 4.0 <= scr["start"] < 5.0                                    # the screen comes up on "Open Gmail…", after the hook


def test_open_the_app_starts_in_the_app():
    assert TH.app_start("On a Samsung phone, open the Phone app, tap the three dots", "oneui") == "phone"
    assert TH.app_start("On your iPhone, open the Settings app", "ios") == "root"
    ui = TH.plan_steps("Open the Phone app, choose Settings, then tap Caller ID and spam protection and turn it on.", a=0, platform="oneui")
    assert ui["pages"][0]["title"] == "Call settings" and _labels(ui)[0] == "Caller ID and spam protection"


def test_recap_lists_changes_not_looks():
    ui = TH.plan_steps("Go to Settings, tap Apps, then Phone. Scroll down to Silence Unknown Callers and turn it on. "
                       "Then tap Call Blocking and Identification.", a=0, platform="ios")
    assert TH.run_results(ui) == ["Screen Unknown Callers: Silence"]


def test_path_chip_starts_at_app_page():
    ui = {"pages": [{"title": "Call settings", "back": "Phone", "sections": [{"rows": [{"label": "Caller ID and spam protection", "toggle": False}]}]}],
          "script": [{"at": 1.0, "page": 0, "sec": 0, "row": 0}]}
    chip = TH.path_chip(ui)
    assert [i["text"] for i in chip["items"]] == ["Phone", "Call settings", "Caller ID and spam protection"]
    assert chip["state"]["text"] == "ON"


def test_problem_screens_have_hero_cards():
    for line, kind, hero in [("Is your phone listening to you right now?", "listening", "indicator"),
                             ("Your iPhone is tracking every place you go.", "tracking", "map"),
                             ("Apple is filling your iPhone storage with AI.", "storage", "storage"),
                             ("Your battery is draining overnight.", "battery", "storage")]:
        assert TH.problem_of(line) == kind
        ui = TH.problem_ui(kind, line)
        assert ui["solid"] and ui["components"][0]["type"] == hero
    calls = TH.problem_ui("calls", "Are you getting five spam calls a day?")
    assert [c["type"] for c in calls["components"]] == ["notif"] * 5


def test_news_card_highlights_money_first():
    c = TH.clipping_for("Apple paid ninety-five million dollars because Siri was recording private conversations.")
    assert c["headline"].startswith("Apple paid $95 million")
    assert [h["text"] for h in c["highlights"]] == ["$95 million", "recording private conversations"]


def test_long_film_is_one_stage_take_per_phone_and_drops_off_topic_cards():
    lines = ["Is your phone listening to you right now?", "Yes, it actually is."] + \
            ["First, open Settings, tap Apple Intelligence & Siri, then Talk & Type to Siri.", "Turn off Talk to Siri.",
             "This keeps the microphone from waiting for its name all day long, which is a lot of listening for one little feature."] * 1 + \
            ["Now go back to the main Settings page and tap Privacy & Security, then Tracking.", "Turn off Allow Apps to Request to Track.",
             "If you turned off Talk to Siri earlier, you can leave it, and that is honestly most of what matters here for most people."] + \
            ["That is a long explanation line that keeps the film going for a while so it counts as a long video overall."] * 20
    starts, ends, t = [], [], 0.0
    for ln in lines:
        d = max(1.0, len(ln.split()) / 3.2)
        starts.append(t); t += d; ends.append(t)
    words = [[w, s0 + (s1 - s0) * k / len(ln.split()), s0 + (s1 - s0) * (k + 1) / len(ln.split())] for ln, s0, s1 in zip(lines, starts, ends) for k, w in enumerate(ln.split())]
    shots = [{"id": "x", "start": 0.0, "end": t, "kind": "product", "object": "lineup"}]
    layers = [{"type": "pt_words", "text": "Make It Yours", "start": 1.0, "end": 3.0}]
    shots, layers, notes = TH.apply_runs(shots, layers, lines, starts, ends, words)
    stages = [L for L in layers if L.get("type") == "pt_screen" and L.get("layout") == "stage"]
    assert len(stages) == 1
    assert TH.run_results(stages[0]["ui"]) == ["Talk to Siri: OFF", "Allow Apps to Request to Track: OFF"]   # the recap line did not flip it back
    assert not any(s.get("object") == "lineup" for s in shots)
    assert not any(L.get("text") == "Make It Yours" for L in layers)


def test_match_lines_every_hook_phrase_gets_its_own_picture():
    from product_trailer import techhelp as TH
    texts = ["Is your phone listening to you right now?", "Not always in the scary way, but you should know when it's listening, what it does with that, and how to control it.",
             "So let's take a look.", "Open Settings and tap Apple Intelligence & Siri, then Talk & Type to Siri, and turn off Talk to Siri.",
             "That turns off the always-on listening and it stays off.", "Next tap Back and then tap Siri & Dictation History."]
    starts, ends, words, t = [], [], [], 0.0
    for tx in texts:
        starts.append(t)
        for w in tx.split():
            words.append([w, t, t + 0.3])
            t += 0.32
        ends.append(t)
        t += 0.3
    shots = [{"id": f"s{k}", "start": k * 3.0, "end": (k + 1) * 3.0, "kind": "product", "object": "phone", "move": "hero"} for k in range(int(t // 3) + 1)]
    shots, layers, notes = TH.apply_runs(shots, [], texts, starts, ends, words)
    note = next(n for n in notes if "unmatched left" in n)
    assert note.endswith("none"), notes
    pics = [s.get("match") for s in sorted(shots, key=lambda s: s["start"]) if s.get("match")]
    assert "history" in pics and "control" in pics, notes
    assert not any(s.get("kind") == "product" and not (s.get("screen") or {}).get("ui") and not s.get("match")
                   and s["start"] < starts[3] - 0.5 and not any(L["start"] < s["end"] and L["end"] > s["start"] for L in layers if L["type"] in ("pt_screen", "pt_list")) for s in shots)


def test_match_lines_lead_in_opens_the_take_early():
    from product_trailer import techhelp as TH
    assert TH._LEADIN.search("So let's take a look.")
    assert TH._CALM.search("Not always in the scary way you might think")
    assert [p for _, p in TH.CUES if p] == ["dot", "history", "control"]


def test_stage_cards_explain_lines_and_tag_sections():
    from product_trailer import techhelp as TH
    ui = {"skin": "ios", "pages": [{"title": "Settings", "sections": [{"rows": [{"label": "Privacy & Security"}, {"label": "General"}]}]}],
          "script": [{"at": 1.0, "page": 0, "sec": 0, "row": 0}, {"at": 20.0, "page": 0, "sec": 0, "row": 1}, {"at": 30.0, "page": 0, "sec": 0, "row": 0}]}
    layers = [{"type": "pt_screen", "layout": "stage", "start": 0.0, "end": 40.0, "ui": ui}]
    texts = ["Tap Privacy and Security.", "It's not recording everything, but the microphone is always on.", "These apps send your recorded voice to a server.", "Nice weather today."]
    starts, ends = [0.5, 4.0, 11.0, 15.0], [3.5, 8.5, 14.5, 18.0]
    words = []
    for tx, a, b in zip(texts, starts, ends):
        ws = tx.split()
        words += [[w, a + (b - a) * k / len(ws), a + (b - a) * (k + 1) / len(ws)] for k, w in enumerate(ws)]
    out, notes = TH.stage_cards(layers, texts, starts, ends, words)
    cards = [L for L in out if L["type"] == "pt_evidence"]
    assert [c["beats"][0]["hl"] for c in cards] == ["always on"], cards
    big = [L for L in out if L["type"] == "pt_bigtype"]          # a short line about your data slams in as big type, a line per beat
    assert [L["lines"] for L in big] == [["These apps send", "your recorded voice", "to a server"]] and big[0]["x"] >= 0.5
    assert all(c["x"] >= 0.5 for c in cards)                      # beside the phone, never over it
    tags = [(L["text"], L["index"], L["total"]) for L in out if L["type"] == "pt_tag"]
    assert tags == [("Privacy & Security", 1, 2), ("General", 2, 2), ("Privacy & Security", 1, 2)]


def test_name_cut_by_the_line_split_still_taps():
    """'…you can choose Duck Duck | Go.' -- the line split fell inside the name and its last word sits in the muted explaining line:
    the tail runs on with no pause, so it still belongs to the acting line and DuckDuckGo is ticked."""
    from product_trailer import techhelp as TH
    words = [["you", 241.9, 242.1], ["can", 242.1, 242.3], ["choose", 242.3, 242.9], ["Duck", 243.2, 243.46], ["Duck", 243.48, 243.66],
             ["Go.", 243.68, 243.92], ["Duck", 245.58, 245.9], ["Go", 246.0, 246.2], ["doesn't", 246.24, 246.5], ["build", 246.58, 246.7]]
    ui = TH.plan_steps("You can choose DuckDuckGo. DuckDuckGo doesn't build", words, 241.8, 247.0, platform="ios", mute=[(243.5, 248.0)])
    assert ui and "Search Engine: DuckDuckGo" in TH.run_results(ui)
