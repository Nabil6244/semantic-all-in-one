"""DID YOU KNOW? batch 4: Instagram creator reels, half gadgets/tech, half mixed topics."""
import csv
from pathlib import Path

HERE = Path(__file__).parent

# (file stem, start, end or None, caption, title, description)
ROWS = [
    # ---- gadgets / tech
    ("maxtech_2026__DXatiQSDPkN", 1, None,
     "Most phones stop charging at *100%*, but keeping the battery *full all night* still wears it out *faster*.",
     "Why Charging Overnight Wears Out Your Battery 🔋", "Lithium-ion batteries age fastest when they sit at full charge, which is why some chargers unplug themselves."),
    ("heyjimtech__DfhZGnlz0d9", 1, None,
     "The *lithium-ion battery* inside your phone won the *2019 Nobel Prize* in Chemistry.",
     "Your Phone Battery Won a Nobel Prize 🏆", "John Goodenough, Stanley Whittingham and Akira Yoshino shared the prize for developing lithium-ion batteries."),
    ("ray.techsetup__De8xwI2g5m5", 2, None,
     "The *QWERTY* layout was designed for *typewriters* in the *1870s*, and almost every keyboard still uses it today.",
     "Your Keyboard Layout Is 150 Years Old ⌨️", "Christopher Latham Sholes arranged the keys for his typewriter, and the layout stuck."),
    ("retrotechlab__DgOO8C7tse0", 2, None,
     "Laptops *slow themselves down* when they get too hot. It's called *thermal throttling*, and it protects the *chip*.",
     "Why Hot Laptops Get Slow 💻", "Better cooling lets the processor keep running at full speed for longer."),
    ("spacex__DBHw3t6A6a4", 3, None,
     "In *2024*, SpaceX caught a *70-metre rocket booster* out of the air with giant *'chopstick' arms*.",
     "SpaceX Caught a Rocket With Chopsticks 🚀", "The Super Heavy booster was caught by the launch tower's mechanical arms on 13 October 2024."),
    ("yingzhanghhh__Dd2kvdFN0RE", 4, None,
     "At a rocket launch you *see* lift-off *before you hear it*. Light travels almost *a million times faster* than sound.",
     "Why You See a Rocket Launch Before You Hear It 🚀", "Watching from a few kilometres away, the roar can arrive many seconds after the rocket leaves the pad."),
    ("_trendy3d__DaFxLvLxJ_j", 10, None,
     "In a *backflow incense* holder the smoke *flows down* instead of up, because it is *cooler and heavier* than the air around it.",
     "Why This Smoke Flows Down Instead of Up 🌫️", "The cone's hollow base pulls smoke through a narrow channel, where it cools and sinks like a waterfall."),
    ("lesinskidesigns__DfyMu9xh4lQ", 1, None,
     "The first *3D printer* was invented in *1983* by *Chuck Hull*, and the first thing he printed was a small *cup*.",
     "The First 3D Printer Was Made in 1983 🖨️", "Hull's process, stereolithography, hardened liquid resin layer by layer with UV light."),
    ("khanflicks__DceU1NIRzrV", 2, None,
     "In *2025*, Beijing hosted the first *World Humanoid Robot Games*, with robots racing on a real *running track*.",
     "Robots Now Have Their Own Olympics 🤖", "Humanoid robots competed in running, football, boxing and more."),
    ("padiizfpv__DBZTq7itemr", 1, None,
     "*FPV racing drones* can fly faster than *150 km/h*, and pilots steer them through *goggles* showing the drone's camera.",
     "These Drones Fly Faster Than 150 km/h 🚁", "FPV stands for first-person view: the pilot sees exactly what the drone sees."),
    # ---- mixed topics
    ("architectzvideos__Dd0RWHjMrTp", 2, None,
     "To build a *bridge pillar* in a river, workers seal off the water with a *steel box* called a *cofferdam* and *pump it dry*.",
     "How Bridge Pillars Are Built in Rivers 🌉", "Once the cofferdam is dry, concrete is poured around a steel cage to form the pillar."),
    ("rociodeliguazu__De93ME_z7vh", 1, None,
     "*Iguazú Falls* is made of about *275 separate waterfalls* along the border of *Argentina* and *Brazil*.",
     "Iguazú Falls Is 275 Waterfalls in One 🌊", "Its biggest section, the Devil's Throat, is a U-shaped cliff about 80 metres high."),
    ("snohetta__CqLclRkjXXz", 0, None,
     "*Auroras* glow when particles from the *Sun* crash into gases high in our *atmosphere*. The green light comes from *oxygen*.",
     "What Makes the Northern Lights Green 🌌", "Red auroras also come from oxygen, higher up, while nitrogen adds blue and purple."),
    ("jacob_feldman___DYdHjjZpJNH", 2, None,
     "Water can *follow a string* instead of falling straight, because water molecules *stick to each other* and to the *string*.",
     "Why Water Follows This String 💧", "This is cohesion and adhesion, the same forces that let trees pull water up to their leaves."),
    ("sebastian_schieren__DaCxd9VMpZM", 1, None,
     "Fresh *lava* can be about *1,100 °C*, hotter than the temperature needed to *melt copper*.",
     "Lava Is Hot Enough to Melt Copper 🌋", "Copper melts at about 1,085 °C; basalt lava often erupts at 1,100 to 1,200 °C."),
    ("anitekmedia__Daf2JNmBoNd", 2, None,
     "In *2021*, a volcano near *Reykjavík* erupted for the first time in about *800 years*, and thousands hiked out to watch it.",
     "This Volcano Woke Up After 800 Years 🌋", "The Fagradalsfjall eruptions on Iceland's Reykjanes peninsula became one of the most watched volcanoes in the world."),
    ("dronecopters_974__DA-Ph5iNpRe", 2, None,
     "*Piton de la Fournaise* on *Réunion Island* is one of the *most active volcanoes* on Earth, erupting about *once a year*.",
     "One of the Most Active Volcanoes on Earth 🌋", "Its eruptions are usually gentle lava fountains and flows, which is why people can watch from nearby."),
    ("piet_flosse__Dfl4FBNM4cr", 0, None,
     "*Petra's Monastery* was *carved straight out of the cliff* over *2,000 years* ago, and it stands about *47 metres* tall.",
     "This Building Was Carved Out of a Mountain 🏜️", "The Nabataeans carved Ad-Deir from the top down, so they never needed scaffolding."),
    ("snaggletoothventures__Df25aD4IO_a", 10, None,
     "*Philae Temple* in Egypt was taken apart and moved *block by block* to a new island in the *1970s* to save it from *flooding*.",
     "They Moved an Entire Temple to Save It 🏛️", "Rising water from the Aswan dams had been flooding the original island for decades."),
    ("yakuptastravel__Db-FY9JoaNe", 4.5, 9,
     "*Sagalassos* sits about *1,500 metres* up in Turkey's mountains, and its *Roman fountain* runs with water again today.",
     "This 2,000-Year-Old Fountain Still Works ⛲", "Archaeologists rebuilt the Antonine Nymphaeum from its original stones and reconnected its water supply."),
]


def main():
    cols = ["video", "credit", "caption", "title", "description", "look", "start", "end",
            "parts", "split_sec", "crop_y", "fit", "out"]
    with open(HERE / "shorts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for i, (stem, start, end, cap, title, desc) in enumerate(ROWS, 1):
            handle = stem.split("__")[0]
            assert (HERE / "clips" / f"{stem}.mp4").exists(), stem
            w.writerow({"video": f"clips/{stem}.mp4", "credit": f"IG/@{handle}", "caption": cap,
                        "title": title, "description": desc, "look": "fact", "start": start,
                        "end": end or "", "out": f"{i:02d}_{handle}.mp4"})
    print(len(ROWS), "rows")


if __name__ == "__main__":
    main()
