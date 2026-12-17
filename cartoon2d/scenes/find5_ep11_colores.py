"""Toddler title 11 (Spanish) - "¡Aprende los Colores Jugando! Ordena los Colores y Objetos para Niños Pequeños" (~10 min).

The mechanic (render.py sort stage): coloured baskets along the bottom, an object big in the middle; the friends name it and
its colour, then it hops and flies into the basket of its colour, which bounces with a chime. Rounds:
  playroom  - rojo + amarillo (2 baskets): manzana, plátano, camión de bomberos, pato, fresa, sol
  garden    - azul + verde (2 baskets): globo, rana, pelota, brócoli, dinosaurio, tortuga
  art room  - the colours song, "busca algo rojo en tu casa", a colour dance
  picnic    - el revoltijo: all four baskets; recap and goodbye song
Voices: Edge es-MX / es-US / es-ES / es-CO. Songs: toddler_find5/video11_colores/SONGS.md (ACE-Step on acemusic.ai); until
the MP3s are in, the lyrics run as beat-locked chants. Writes find5_ep11_colores.json + _render.json next to this file.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from ch3 import Episode, MOLLY, NIA, TOBI, ROSIE, FIZZ  # noqa: E402

ROOT = HERE.parent.parent
BG = "cartoon2d/art/bg/{}.png"
SONGS = "toddler_find5/video11_colores/songs/"
ep = Episode("find5_ep11_colores", goal=("goldstar", 16), music="sunny", host=MOLLY, kids=(TOBI, ROSIE),
             learn=["rojo", "amarillo", "azul", "verde"],
             promise={"song": True, "within": 90} if (ROOT / SONGS / "song_a_colores.mp3").is_file() else None)
ep.place("cuarto", BG.format("find5e3_playroom"), [MOLLY, TOBI, ROSIE, NIA])
ep.place("jardin", BG.format("find5e1_garden"), [MOLLY, TOBI, ROSIE, NIA, FIZZ])
ep.place("arte", BG.format("find5e8_studio"), [MOLLY, TOBI, ROSIE, NIA, FIZZ], music="playroom")
ep.place("picnic", BG.format("find5e9_picnic"), [MOLLY, TOBI, ROSIE, NIA, FIZZ])
say, ask = ep.say, ep.ask
KIDS = {"cuarto": [TOBI, ROSIE, NIA], "jardin": [TOBI, ROSIE, NIA, FIZZ], "arte": [TOBI, ROSIE, NIA, FIZZ],
        "picnic": [TOBI, ROSIE, NIA, FIZZ]}
WHERE = {"p": "cuarto"}
BINS = {"rojo": ("ROJO", [232, 58, 58]), "amarillo": ("AMARILLO", [248, 196, 24]), "azul": ("AZUL", [38, 124, 232]),
        "verde": ("VERDE", [52, 176, 78])}
FEM = {"rojo": "roja", "amarillo": "amarilla", "azul": "azul", "verde": "verde"}


def everyone(act):
    return {w: act for w in KIDS[WHERE["p"]]}


def song(file, lyrics, bpm, act="dance", **k):
    who = [MOLLY] + KIDS[WHERE["p"]]
    f = ROOT / SONGS / file
    extra = {"song": SONGS + file, "song_bpm": bpm} if f.is_file() else {}
    say(who, lyrics, chant=True, act=act, also=everyone(act), cam="group", your_turn=True, gap_after=0.8, **extra, **k)


def sort(pic, art, noun, color, fem, kid, bins, look="¡Mira! ¿Qué es esto?"):
    """One object: what is it, what colour, into its basket."""
    s = {"pic": pic, "color": color, "bins": bins}
    col = FEM[color] if fem else color
    say(MOLLY, look, cam="host", sort={**s, "phase": "show"}, gap_after=0.5)
    say(kid, f"¡{art.capitalize()} {noun}!", cam="kids", sort={**s, "phase": "show"}, gap_after=0.4)
    say(MOLLY, f"¿De qué color es {'la' if fem else 'el'} {noun}?", cam="host", sort={**s, "phase": "show"},
        your_turn=True, gap_after=2.3)
    say([MOLLY] + KIDS[WHERE["p"]], f"¡{col.capitalize()}!", cam="group", sort={**s, "phase": "show"}, gap_after=0.3)
    say(MOLLY, f"¡Sí! ¡A la canasta {color if color in ('azul', 'verde') else FEM[color]}!", cam="host",
        sort={**s, "phase": "drop"}, found="goldstar", gap_after=1.4)


def meet(color, kid, line, act="point"):
    """A colour on its own first: its name slow, the child says it, a colour card."""
    say(kid, line, act=act, cam="kids", card=BINS[color][0])
    ask(MOLLY, f"{color.capitalize()}... {color}. ¿Puedes decir {color}?", act="point", cam="host", card=BINS[color][0])
    say(KIDS[WHERE["p"]], f"¡{color.capitalize()}!", act="cheer", also=everyone("cheer"), cam="kids")


# 1 ---------------------------------------------------------------- the hook: the first sort straight away (playroom)
say(MOLLY, "¡Hola, amigos! ¡Hoy jugamos a ordenar los colores!", act="wave", place="cuarto", cam="host", goal=True,
    title="¡Aprende los\nColores!", sfx="success", chapter="¡Aprende los colores!", gap_after=0.5)
sort("apple", "una", "manzana", "rojo", True, ROSIE, ["rojo", "amarillo"], look="¡Mira! ¿Qué es esto? ¡Rápido!")

# 2 ---------------------------------------------------------------- hello + the colours song (inside 90 s)
say(MOLLY, "¡Muy bien! Dieciséis cositas van a sus canastas. ¡Rojo, amarillo, azul y verde!", act="open", cam="host",
    card="16", chapter="Canción de hola")
say(TOBI, "¡Hola! ¡Soy Tobi! ¡Me gusta el rojo!", act="jump", cam="kids")
say(ROSIE, "¡Soy Rosie! ¡Me gusta el amarillo!", act="giggle", cam="kids")
say(NIA, "¡Y yo soy Nia! ¡Me gustan todos los colores!", act="hands_up", cam="kids")
song("song_a_colores.mp3", "Rojo, amarillo, azul y verde, ¡los colores bailan y se divierten! "
     "Uno, dos y tres, ¡a ordenar otra vez! ¡Cada color a su lugar, vamos a jugar!", 104)

# 3 ---------------------------------------------------------------- rojo + amarillo (playroom)
meet("rojo", TOBI, "¡El rojo es como una manzana!")
meet("amarillo", ROSIE, "¡El amarillo es como el sol!", act="hands_up")
RA = ["rojo", "amarillo"]
sort("banana", "un", "plátano", "amarillo", False, TOBI, RA)
sort("firetruck", "un", "camión de bomberos", "rojo", False, NIA, RA)
say(TOBI, "¡Nii-noo, nii-noo! ¡Rojo, rojo!", act="run", cam="kids", funny=True)
sort("duck", "un", "pato", "amarillo", False, ROSIE, RA)
sort("strawberry", "una", "fresa", "rojo", True, TOBI, RA)
sort("sun", "el", "sol", "amarillo", False, NIA, RA)
say(MOLLY, "¡Todo el rojo y todo el amarillo en su lugar! ¡Bravo!", act="clap", also=everyone("cheer"), cam="group",
    fx="confetti", sfx="success")

# 4 ---------------------------------------------------------------- azul + verde (garden)
WHERE["p"] = "jardin"
ep.arrive("jardin", "¡Vamos al jardín! ¡Aquí hay azul y verde!", "¡El Jardín!")
meet("azul", FIZZ, "¡El azul es como el cielo!", act="hands_up")
meet("verde", NIA, "¡El verde es como la hierba!")
AV = ["azul", "verde"]
sort("balloon_blue", "un", "globo", "azul", False, ROSIE, AV)
sort("frog", "una", "rana", "verde", True, FIZZ, AV)
say(FIZZ, "¡Croac, croac! ¡Salta, rana verde!", act="frog", cam="kids", funny=True)
sort("ball", "una", "pelota", "azul", True, TOBI, AV)
sort("rainbowfood_green", "un", "brócoli", "verde", False, NIA, AV)
sort("babydino_blue", "un", "dinosaurio", "azul", False, ROSIE, AV)
sort("turtle", "una", "tortuga", "verde", True, TOBI, AV)
say(MOLLY, "¡Azul con azul, y verde con verde! ¡Qué bien ordenas!", act="clap", also=everyone("cheer"), cam="group",
    fx="confetti", sfx="success")

# 5 ---------------------------------------------------------------- art room: song, find a colour at home, dance
WHERE["p"] = "arte"
ep.arrive("arte", "¡Al cuarto de arte! ¡A bailar con los colores!", "¡Baile de\nColores!")
song("song_b_baile.mp3", "Si ves el rojo, salta, salta, salta. Si ves el azul, aplaude, plas, plas, plas. "
     "Si ves el amarillo, gira, gira, gira. Si ves el verde, ¡congélate ya!", 116, act="dance")
say(MOLLY, "¡Congélate! ¡Como una estatua!", act="freeze", also=everyone("freeze"), cam="group", sfx="boing",
    gap_after=1.2)
ask(MOLLY, "Ahora tú: busca algo rojo en tu casa. ¡Rápido! ¿Lo encontraste?", act="point", cam="host",
    card="ROJO", gap_after=3.5, chapter="Busca un color")
say(KIDS["arte"], "¡Lo encontré!", act="yay", also=everyone("yay"), cam="kids", sfx="sparkle")
ask(MOLLY, "¿Y algo azul? ¡Busca, busca!", act="point", cam="host", card="AZUL", gap_after=3.5)
say(KIDS["arte"], "¡Azul! ¡Sí!", act="cheer", also=everyone("cheer"), cam="kids", sfx="sparkle")

# 6 ---------------------------------------------------------------- el revoltijo: all four baskets (picnic)
WHERE["p"] = "picnic"
ep.arrive("picnic", "¡Al picnic! ¡Oh no, todo está revuelto!", "¡El Revoltijo!")
ALL = ["rojo", "amarillo", "azul", "verde"]
say(MOLLY, "¡Cuatro canastas! ¡Ayúdanos a ordenar!", act="open", cam="host", chapter="El revoltijo")
sort("happyheart_red", "un", "corazón", "rojo", False, NIA, ALL)
sort("lemon", "un", "limón", "amarillo", False, FIZZ, ALL)
sort("piglet_blue", "un", "cerdito", "azul", False, ROSIE, ALL)
sort("present", "un", "regalo", "verde", False, TOBI, ALL)
say(MOLLY, "¡Dieciséis cositas, dieciséis estrellas! ¡Lo lograste!", act="yay", also=everyone("yay"), cam="group",
    fx="confetti", sfx="success", beat="payoff")

# 7 ---------------------------------------------------------------- recap + goodbye
say(MOLLY, "Vamos a repasar. ¿Qué es rojo?", act="point", cam="host", card="ROJO", your_turn=True, gap_after=2.0,
    chapter="Repaso y adiós", calm=True)
say(KIDS["picnic"], "¡La manzana, la fresa y el camión!", act="cheer", cam="kids", calm=True)
say(MOLLY, "¿Y qué es amarillo?", act="point", cam="host", card="AMARILLO", your_turn=True, gap_after=2.0, calm=True)
say(KIDS["picnic"], "¡El plátano, el pato y el sol!", act="cheer", cam="kids", calm=True)
say(MOLLY, "¿Qué es azul?", act="point", cam="host", card="AZUL", your_turn=True, gap_after=2.0, calm=True)
say(KIDS["picnic"], "¡El globo, la pelota y el dinosaurio!", act="cheer", cam="kids", calm=True)
say(MOLLY, "¿Y qué es verde?", act="point", cam="host", card="VERDE", your_turn=True, gap_after=2.0, calm=True)
say(KIDS["picnic"], "¡La rana, el brócoli y la tortuga!", act="cheer", cam="kids", calm=True)
song("song_c_adios.mp3", "Adiós rojo, adiós azul, adiós amarillo, ¡y verde también! "
     "Los colores son de todos, ¡hasta pronto, que te vaya bien!", 92, act="wave", calm=True)
say(MOLLY, "¡Adiós, amigos! ¡Hasta la próxima!", act="wave", also=everyone("wave"), cam="group", endcard="¡Adiós!\n¡Hasta la próxima!",
    calm=True)

sp, rp = ep.write()
sc = json.loads(sp.read_text())
sc["voices"] = {MOLLY: {"voice": "es-MX-DaliaNeural", "rate": "-6%", "pitch": "+4Hz"},
                TOBI: {"voice": "es-MX-DaliaNeural", "rate": "+6%", "pitch": "+28Hz"},
                ROSIE: {"voice": "es-US-PalomaNeural", "rate": "+4%", "pitch": "+34Hz"},
                NIA: {"voice": "es-CO-SalomeNeural", "rate": "+0%", "pitch": "+14Hz"},
                FIZZ: {"voice": "es-MX-JorgeNeural", "rate": "+4%", "pitch": "+22Hz"}}
sc["lang"] = "es"
sp.write_text(json.dumps(sc, indent=1, ensure_ascii=False))
r = json.loads(rp.read_text())
r["rules"] = {**r.get("rules", {}), "unique_backgrounds": False}     # Flow downloads 401: approved backgrounds reused
r.update({"storycheck": False, "adventure": False, "turn_text": "¡Tu turno!", "end_text": "¡Mira otro video!", "sort_ask": "¿De qué color es?",
          "sort_bins": [{"color": c, "label": lb, "rgb": rgb} for c, (lb, rgb) in BINS.items()]})
rp.write_text(json.dumps(r, indent=1, ensure_ascii=False))
