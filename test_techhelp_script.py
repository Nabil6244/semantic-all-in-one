"""Long Tech Help scripts: the stop catalogue walks the real settings trees, the prompt carries the recipe, the checker finds what the film can't show."""
from product_trailer import techhelp_script as TS

LONG = "out/techhelp_long/listening/script.txt"


def test_every_stop_walks_the_settings_tree():
    for topic, plats in TS.THEMES.items():
        for plat, stops in plats.items():
            for st in stops:
                assert not st["path"] or TS.tree_path_ok(plat, st["path"]), (topic, plat, st["path"])
            assert stops[-1]["tier"] in ("payoff", "power", "important")


def test_topic_and_prompt():
    assert TS.topic_of("iPhone Users: Turn This OFF Immediately! (your phone is listening)") == "listening"
    assert TS.topic_of("Your iPhone Battery SUCKS Because Nobody Showed You This!") == "battery"
    p = TS.prompt("Is my phone listening?", minutes=10)
    assert "about 1900 words" in p and "Talk to Siri" in p and "Voice wake-up" in p and "the last thing" in p
    assert "Tip number one" in TS.prompt("Your battery drains overnight", minutes=8)


def test_checker_finds_short_scripts_and_missing_screens():
    text = ("Welcome back, and don't forget to subscribe. Is your phone listening? Yes it is. "
            "First, open Settings. Now turn off Live Listen. That's all, bye.")
    res = TS.check(text, minutes=10)
    assert not res["ok"]
    joined = " ".join(res["issues"])
    assert "length" in joined and "payoff" in joined and "intro" in joined and "stops" in joined


def test_checker_passes_the_sample_long_script():
    import os
    if not os.path.isfile(LONG):
        return
    res = TS.check(open(LONG, encoding="utf-8").read(), minutes=8)
    assert res["ok"], res["issues"]
    assert res["stops"] >= 12 and "Talk to Siri: OFF" in res["changes"] and "Voice wake-up: OFF" in res["changes"]
