"""DID YOU KNOW? batch 6: Instagram creator reels, tech, machines, vehicles and buildings (no nature)."""
import csv
from pathlib import Path

HERE = Path(__file__).parent

# (file stem, IG handle, start, end or None, caption, title, description)
ROWS = [
    ("vitaskhr__DICEOjpxTVy", "vitaskhr", 20, None,
     "The first *Macintosh* in *1984* had just *128 KB* of memory. This *'Fat Mac'* had *512 KB*, four times more.",
     "The 1984 Mac Had Less Memory Than a Photo 🖥️", "One photo on your phone today is bigger than the whole memory of the first Macintosh."),
    ("retro_mobilephone__DZpqPtjIGV3", "retro_mobilephone", 0, None,
     "The first *mobile phone call* was made in *1973* by Motorola engineer *Martin Cooper*.",
     "The First Mobile Call Was Made in 1973 📱", "He called a rival at Bell Labs from a street in New York, using a phone that weighed about a kilogram."),
    ("elemer.aviation__DejCF9WI4km", "elemer.aviation", 0, None,
     "The *Airbus A380* is the *largest passenger plane* ever built, certified to carry up to *853 people*.",
     "The Biggest Passenger Plane Ever Built ✈️", "It has two full decks running the whole length of the plane."),
    ("jamesstewartpv__CuMNn2CMup_", "jamesstewartpv", 0, None,
     "Every *Nissan GT-R* engine is *built by hand* by a single master craftsman called a *Takumi*.",
     "One Person Builds Each GT-R Engine 🏎️", "Each Takumi signs a plate on the engine they assembled."),
    ("glenxda__C0uGkIILWHh", "glenxda", 3.5, None,
     "*Ultrasonic humidifiers* shake a tiny plate over *a million times a second* to turn water into *cool mist*.",
     "How This Lamp Makes Mist 💨", "The vibration is too fast to hear, but it breaks water into droplets small enough to float."),
    ("hi_deqing__DdoOeYIB95g", "hi_deqing", 0, None,
     "The *ridges on rebar* help it *grip the concrete*, so the steel and concrete work together as *one material*.",
     "Why Rebar Has Ridges 🏗️", "Concrete is strong when squeezed but weak when pulled, and steel bars take the pulling."),
    ("jonasdesignandfab__DYkZahIqaVd", "jonasdesignandfab", 0, None,
     "*CNC* stands for *Computer Numerical Control*. The first numerically controlled machine was built at *MIT* in *1952*.",
     "What CNC Actually Means ⚙️", "The machine follows a program of coordinates instead of a person turning the handles."),
    ("cityscape_discovery__CtRVX0Bs3uA", "cityscape_discovery", 0, None,
     "*Shanghai Tower* is *632 metres* tall, and its *twisting shape* cuts the wind force on it by about *24%*.",
     "Why China's Tallest Tower Twists 🏙️", "The tower turns about 120 degrees from bottom to top, which lets wind slide around it."),
    ("f1rstmotors__DWEXesjDFDm", "f1rstmotors", 0, None,
     "This *Ferrari* revs to *9,500 rpm*. That means each *piston* moves up and down about *160 times a second*.",
     "160 Piston Strokes Every Second 🏎️", "The Ferrari 812 Competizione has a 6.5-litre V12 engine."),
    ("madari_gadgets__CxzngdrLy5Z", "madari_gadgets", 0, None,
     "The first practical *solar cell* was made at *Bell Labs* in *1954*. It turned about *6%* of sunlight into power.",
     "Solar Panels Were Invented in 1954 ☀️", "Today's best home panels turn over 20 percent of sunlight into electricity."),
    ("chr1s.c4rs__DdL9EqOOtd2", "chr1s.c4rs", 0, None,
     "In *2019*, a *Bugatti Chiron* became the first car to pass *300 mph*, hitting *490 km/h*.",
     "The First Car to Hit 300 mph 🚗", "The record car became the Chiron Super Sport 300+, limited to 30 cars."),
    ("nestworks.orks__DhLBAJLiUf1", "nestworks.orks", 0, None,
     "*Brass* is a mix of *copper and zinc*, and it is one of the *easiest metals to machine*.",
     "Why Machinists Love Brass ⚙️", "It cuts cleanly, makes small chips and does not rust, which is why it is used for keys and fittings."),
    ("retrolog____DhJTBuNBJnc", "retrolog__", 5, None,
     "Apple *removed the Mac startup chime* in *2016*, then *brought it back* in *2020*.",
     "The Mac Startup Sound Came Back 🍎", "The chime returned with macOS Big Sur after fans missed it."),
    ("trains_to_destiny__DWt73Ymgk0o", "trains_to_destiny", 10, None,
     "*Indian Railways* runs about *13,000 passenger trains* every single day.",
     "13,000 Trains Every Day 🚆", "It is one of the largest railway networks in the world, with around 68,000 km of route."),
    ("mfa_china__DSrO46tkqan", "mfa_china", 0, None,
     "*Air-jet looms* shoot each thread across the cloth with a *puff of air*, more than *1,000 times a minute*.",
     "These Looms Weave With Air 🧵", "No shuttle is needed: compressed air carries the thread from one side to the other."),
    ("gadgets.raja04__DAqjasatNiM", "gadgets.raja04", 6, None,
     "The first working *laser* was built in *1960* by *Theodore Maiman*, using a *ruby* crystal.",
     "The First Laser Used a Ruby 🔴", "Lasers now read barcodes, cut metal and light up projectors like this one."),
    ("machined_parts_manufacturer__DRJLv5ZEcdY", "machined_parts_manufacturer", 0, None,
     "A *5-axis* CNC machine *tilts and spins* the part, so it can cut *five sides* without moving it by hand.",
     "How a 5-Axis Machine Cuts an Engine Block ⚙️", "Fewer setups means tighter accuracy between every hole and face."),
    ("techwithglidz__DY18AVAvHtF", "techwithglidz", 0, None,
     "*Mechanical keyboards* have a separate *switch* under every key, and many are rated for *50 million* presses.",
     "Every Key Has Its Own Switch ⌨️", "That is why they feel and sound different from flat laptop keyboards."),
    ("sunhuan77__DgXVZtOvcXv", "sunhuan77", 3, None,
     "Shanghai's *Lujiazui* skyline was mostly *farmland and warehouses* until the *1990s*.",
     "This Skyline Was Farmland 35 Years Ago 🌃", "Pudong's development began in 1990 and turned it into one of the world's biggest financial districts."),
    ("rushforeal__DHG7n9wTLmi", "rushforeal", 0, None,
     "The *Bugatti Chiron* has *16 cylinders* and *4 turbochargers*, making about *1,500 horsepower*.",
     "16 Cylinders and 4 Turbos 🔥", "Its 8.0-litre W16 engine needs ten radiators to stay cool."),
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
