"""DID YOU KNOW? batch 5: Instagram creator reels, half tech/space, half places/nature."""
import csv
from pathlib import Path

HERE = Path(__file__).parent

# (file stem, IG handle, start, end or None, caption, title, description)
ROWS = [
    # ---- tech / space
    ("decsteamboy__Dc7VTWDviZF", "decsteamboy", 0, None,
     "*HDMI* first came out in *2002*, and it sends *picture and sound* through the *same cable*.",
     "HDMI Is Older Than You Think 📺", "Before HDMI, TVs needed separate cables for video and audio."),
    ("kairoco____DbGesDSBWv5", "kairoco__", 0, None,
     "*Split-flap* displays like these once showed *train times* at stations, made famous by Italy's *Solari* in the *1950s*.",
     "Train Stations Used Flip Boards Like This 🚉", "The clacking flaps were replaced by digital screens, but flip clocks kept the look alive."),
    ("oopsgo_easygo__DdKz0noBS84", "oopsgo_easygo", 0, None,
     "A *USB-C* plug works *either way up*, and the port is built to last about *10,000* plug-ins.",
     "Your USB-C Port Is Built for 10,000 Plugs 🔌", "The USB-C standard was published in 2014 and is now on almost every new phone and laptop."),
    ("pixelneonlab__Dchn35SNEEn", "pixelneonlab", 0, None,
     "The first *factory robot*, *Unimate*, started work at *General Motors* in *1961*.",
     "The First Robot Got a Job in 1961 🤖", "Unimate was a robotic arm that lifted hot metal parts on a car assembly line."),
    ("arjungodara__Ddbh91FprYC", "arjungodara", 0, 7.5,
     "The word *robot* comes from the Czech *robota*, meaning *forced labour*, first used in a *1920* play.",
     "Where the Word Robot Comes From 🤖", "Karel Čapek's play R.U.R. introduced the word robot to the world."),
    ("gadgetfoxlab__DebJFxeAXIH", "gadgetfoxlab", 0, None,
     "*No two people* have the same *fingerprints*, not even *identical twins*.",
     "Even Twins Have Different Fingerprints 🔒", "Fingerprint ridges form in the womb and are shaped by tiny differences in each baby's surroundings."),
    ("mattrw25__Dd1k1HQhhvu", "mattrw25", 13, None,
     "*Starship* is the *tallest rocket ever flown*, about *121 metres* tall with its booster.",
     "The Tallest Rocket Ever Flown 🚀", "SpaceX's Starship and its Super Heavy booster stand taller than a 40-storey building."),
    ("astronycc__DecZBWByMi8", "astronycc", 0, None,
     "This glow is called a *space jellyfish*: rocket exhaust lit by the *Sun* high up while the ground is still *dark*.",
     "What Is a Space Jellyfish? 🪼", "It happens when a rocket launches just before sunrise or just after sunset."),
    ("wheelesupandaway__DebqrRysAfS", "wheelesupandaway", 48, 56,
     "A *Falcon 9* booster can *land and fly again*. Some boosters have flown more than *25 times*.",
     "This Rocket Booster Has Flown 25+ Times 🚀", "Reusing boosters is one of the main reasons SpaceX launches cost less."),
    # ---- places / nature
    ("alirezanaderyfard__Dg54JJWItAC", "alirezanaderyfard", 0, None,
     "*Persepolis* was built by *Darius the Great* around *518 BC*, and *Alexander the Great* burned it in *330 BC*.",
     "The Persian Capital Alexander Burned 🏛️", "Its stone carvings of gift-bearers from across the empire still survive in Iran."),
    ("themineraldude__DeUa_-WsrBq", "themineraldude", 4.5, 13,
     "This *Buddhist monastery* in *Pakistan's* mountains is about *2,000 years old*, from the days of the *Gandhara* kingdom.",
     "A 2,000-Year-Old Monastery in Pakistan 🏔️", "Gandhara was a centre of Buddhist art and learning in what is now northern Pakistan."),
    ("tamas.trvl__DTsNcsnjQe-", "tamas.trvl", 0, None,
     "At Iceland's *Seljalandsfoss* you can walk *all the way behind* the waterfall, through a *cave* the water carved.",
     "You Can Walk Behind This Waterfall 🇮🇸", "Seljalandsfoss is about 60 metres tall and sits right beside Iceland's Ring Road."),
    ("ilya.somewhere__CpaZT_SqOHq", "ilya.somewhere", 0, None,
     "On sunny days, the spray from *Skógafoss* often makes a *rainbow*, and sometimes a *double* one.",
     "This Waterfall Makes Its Own Rainbows 🌈", "Skógafoss in Iceland is about 25 metres wide and drops about 60 metres."),
    ("wonderfulindonesia__C7ME4BfBLFj", "wonderfulindonesia", 0, None,
     "*Tumpak Sewu* in *Java* is called the *'thousand waterfalls'* because its water pours down a *ring of cliffs*.",
     "The Waterfall of a Thousand Falls 🌿", "It sits near Mount Semeru, Java's highest volcano."),
    ("matt_swack__DAoK_MwphVx", "matt_swack", 0, None,
     "The cliffs around this waterfall are *basalt*: old *lava* that cracked into tall *columns* as it cooled.",
     "These Cliffs Are Made of Old Lava 🌋", "Basalt shrinks as it cools, which splits it into columns with straight sides."),
    ("izak.photography__DT_e8POEz85", "izak.photography", 0, None,
     "Waterfalls *move backwards*: falling water wears away the rock below, so the cliff *retreats upstream* over time.",
     "Waterfalls Slowly Move Backwards 💧", "Niagara Falls has moved about 11 kilometres upstream since the last Ice Age."),
    ("travelling.s0ldier__CuXPTHqs-wg", "travelling.s0ldier", 0, None,
     "*Manthoka Waterfall* near *Skardu* is about *180 feet* tall, fed by *melting snow* from the mountains above.",
     "Pakistan's 180-Foot Mountain Waterfall 🏔️", "Manthoka is in Kharmang District, Baltistan, and is busiest in summer when the snow melts."),
    ("h0rdur__DQfD5zcjfuc", "h0rdur", 0, None,
     "*Iceland* sits on the *Mid-Atlantic Ridge*, where two *tectonic plates* pull apart about *2 cm* a year.",
     "Iceland Is Being Pulled Apart 🌋", "The gap between the North American and Eurasian plates is why Iceland has so many eruptions."),
    ("homeless.digitalnomad__DTqEJhWDbaK", "homeless.digitalnomad", 3, None,
     "*Volcán de Fuego* in *Guatemala* is one of the *most active volcanoes* on Earth, erupting *several times an hour*.",
     "This Volcano Erupts Every Hour 🌋", "Hikers camp on nearby Acatenango to watch Fuego's small explosions through the night."),
    ("andriu_fpv__Cuj_zWhNZdv", "andriu_fpv", 0, None,
     "*Lava fountains* can shoot *hundreds of metres* high. In *1959*, one in *Hawaii* reached about *580 metres*.",
     "Lava Can Shoot Higher Than a Skyscraper 🌋", "The Kīlauea Iki eruption of 1959 made one of the tallest lava fountains ever measured."),
]


def main():
    cols = ["video", "credit", "caption", "title", "description", "look", "start", "end",
            "parts", "split_sec", "crop_y", "fit", "out"]
    with open(HERE / "shorts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for i, (stem, handle, start, end, cap, title, desc) in enumerate(ROWS, 1):
            assert (HERE / "clips" / f"{stem}.mp4").exists(), stem
            w.writerow({"video": f"clips/{stem}.mp4", "credit": f"IG/@{handle}", "caption": cap,
                        "title": title, "description": desc, "look": "fact", "start": start,
                        "end": end or "", "out": f"{i:02d}_{handle.strip('_')}.mp4"})
    print(len(ROWS), "rows")


if __name__ == "__main__":
    main()
