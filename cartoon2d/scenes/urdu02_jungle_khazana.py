"""Urdu story 2 - "Jungle ka Khazana" (about 3 min). Writes urdu02_jungle_khazana.json next to this file.

Cast (existing rigs, Urdu names): Hoorain (lily, eldest, leads), Noraiz (ollie, quick naughty boy), Junnat (poppy,
good at counting), Hani (rosie, the littlest), Bhalu (bobo, gives the map), Lomri (fizz, fox, woods), Mendak (pip,
frog, pond), Dino (dot, cave). Journey: garden -> woods -> pond -> cave -> rainbow hill (treasure).
Lesson: speak kindly, stay together, friendship is the real treasure. Spoken lines are Urdu script (Edge ur-PK / ur-IN
voices); on-screen cards stay Roman Urdu because the card font has no Urdu shaping.
"""
import json
from pathlib import Path

ASK = 1.6
L = []


def say(who, text, **k):
    L.append({"who": who, "text": text, **k})


def ask(who, text, **k):
    k.setdefault("gap_after", ASK)
    say(who, text, your_turn=True, **k)


H, N, J, HA = "lily", "ollie", "poppy", "rosie"
B, F, P, D = "bobo", "fizz", "pip", "dot"
KIDS = [H, N, J, HA]


def also(act, who):
    return {w: act for w in who}


# 1 ------------------------------------------------------------ hook + hello (garden)
say(B, "دیکھو! مجھے نقشہ ملا!", act="hands_up", cam="cu:bobo", place="garden",
    pic="treasure_chest", sfx="pop", face="surprised", chapter="Bhalu ka naqsha")
say(H, "السلام علیکم! میں ہوں حورین۔ آج ہم سیر پر جا رہے ہیں!", act="wave", cam="host",
    goal=True, title="Jungle ka\nKhazana")
say(J, "میں جنت ہوں! مجھے گنتی آتی ہے!", act="wave", cam="kids", face="happy")
say(N, "اور میں نوریز! میں سب سے تیز بھاگتا ہوں!", act="cheer", cam="kids", face="happy", sfx="boing")
say(HA, "میں ہانی! میں بھی چلوں گی!", act="jump", cam="cu:rosie", face="happy")
say(B, "خزانے کا نقشہ! جنگل، تالاب، غار، اور پھر خزانہ!", act="point", cam="group", map=0)
ask(H, "بچو، کیا آپ بھی ہمارے ساتھ خزانہ ڈھونڈو گے؟", act="point", cam="host")
say(H, "شاباش! چلو!", act="clap", cam="host", sfx="sparkle", face="happy")
say(B, "میں شہد لینے چلا۔ خزانے پر ملیں گے!", act="wave", cam="cu:bobo", face="happy")
say(KIDS, "چلو چلو، جنگل چلو! خزانہ ڈھونڈنے چلو!", chant=True, act="march", also=also("march", KIDS[1:]),
    cam="group", gap_after=0.4)

# 2 ------------------------------------------------------------ the woods: the fox
say(F, "رکو! میں ہوں چالاک لومڑی!", act="hands_up", cam="cu:fizz", place="woods",
    sfx="whoosh", face="surprised", chapter="Jungle mein Lomri")
say(N, "لومڑی، ہٹو! ہمیں راستہ دو، ہمیں خزانہ چاہیے!", act="stomp", cam="kids", sfx="thud")
say(H, "نوریز، پیار سے بات کرو!", act="talk", cam="host", face="think")
say(H, "پیاری لومڑی، راستہ بتائیں، پلیز؟", act="open", cam="host", face="happy")
say(F, "اچھے بچے! بتاؤ، کتنے سیب ہیں؟", act="point", cam="cu:fizz",
    pic="apple", face="happy")
ask(J, "بچو، آپ بھی میرے ساتھ گنو!", act="count", cam="kids", pic="apple", card="Seb", gap_after=0.8)
say(KIDS, "ایک، دو، تین! تین سیب!", chant=True, act="clap", also=also("clap", KIDS[1:]), cam="group",
    card="3", sfx="chime", gap_after=0.4)
say(F, "ٹھیک! تالاب ادھر ہے۔ مل کر چلنا!", act="thumbs_up", cam="cu:fizz",
    fx="stars", sfx="success")
say(H, "شکریہ! پہلا ستارہ! اب تالاب!", act="cheer", cam="host", map=1)

# 3 ------------------------------------------------------------ the pond: the frog, the setback
say(P, "ٹرّاں ٹرّاں! میں ہوں مینڈک!", act="frog", cam="cu:pip", place="pond",
    sfx="boing", face="happy", chapter="Talaab aur Mendak")
ask(P, "بچو، آپ بھی اچھلو! جمپ!", act="bounce", cam="group", also=also("frog", KIDS))
say(KIDS + [P], "اچھلو اچھلو، مینڈک جیسے اچھلو!", chant=True, act="frog", also=also("frog", KIDS[1:] + [P]),
    cam="group", fx="bubbles", gap_after=0.4)
say(N, "میں سب سے آگے!", act="run", cam="kids", sfx="whoosh")
say(N, "اوہ نہیں! نقشہ تالاب میں گر گیا!", act="talk", cam="cu:ollie", face="sad", sfx="thud", setback=True)
say(HA, "اب ہم خزانہ کیسے ڈھونڈیں گے؟", act="talk", cam="cu:rosie", face="sad", gap_after=0.8)
say(P, "فکر نہ کرو! میں لاتا ہوں!", act="jump", cam="cu:pip", sfx="boing", face="happy")
say(P, "یہ لو نقشہ!", act="yay", cam="cu:pip", sfx="success", fx="stars")
say(N, "سوری دوستو! اب سب کے ساتھ چلوں گا۔", act="talk", cam="kids",
    face="think", calm=True)
say(H, "شاباش! دوسرا ستارہ! اب غار!", act="clap", cam="host", map=2)

# 4 ------------------------------------------------------------ the cave: the dino, Hani finds the ball
say(D, "دھم دھم! کون آیا؟", act="stomp", cam="cu:dot", place="cave", sfx="thud",
    face="surprised", chapter="Ghaar mein Dino")
say(HA, "ڈائنوسار! ڈر لگ رہا ہے!", act="talk", cam="cu:rosie", face="surprised")
say(D, "ڈرو نہیں! میں دوست ہوں۔ میری گیند گم ہو گئی!", act="talk",
    cam="cu:dot", face="sad", pic="ball")
ask(H, "بچو، گیند ڈھونڈو!", act="point", cam="group",
    find={"pic": "ball", "x": 0.88, "y": 0.83, "size": 0.07}, gap_after=2.6)
say(HA, "وہ رہی! میں نے ڈھونڈ لی!", act="point", cam="group", found="ball", sfx="chime", face="happy")
say(D, "واہ ہانی! خزانہ رنگین پہاڑی پر ہے!", act="yay",
    cam="cu:dot", fx="stars", sfx="success")
say(H, "تیسرا ستارہ! اب خزانہ!", act="cheer", cam="host", map=3)

# 5 ------------------------------------------------------------ the rainbow hill: the treasure
say(KIDS, "خزانہ! خزانہ!", act="run", also=also("run", KIDS[1:]), cam="group", place="hill", sfx="whoosh",
    chapter="Khazana!", gap_after=0.4)
ask(J, "صندوق! مل کر کھولیں! تین، دو، ایک!", act="count", cam="kids", pic="treasure_chest",
    card="3 2 1", sfx="drumroll", gap_after=0.6)
say(B, "سرپرائز! شہد کی دعوت!", act="hands_up", cam="cu:bobo", pic="honey",
    fx="confetti", sfx="success", face="happy")
say(HA, "اور دیکھو، سارے دوست بھی آ گئے!", act="cheer", cam="group", face="happy")
say([F, P, D], "ہم بھی دعوت میں آئے ہیں!", act="wave", also=also("wave", [P, D]), cam="group", sfx="pop")
say(H, "پیار سے بولو، مل کر چلو!", act="open", cam="host",
    calm=True, card="Dosti")
say([B, F, P, D], "اصل خزانہ تو دوستی ہے!", act="yay", also=also("yay", [F, P, D]), cam="group", fx="hearts",
    sfx="sparkle")
say(KIDS + [B, F, P, D], "دوستی دوستی، سب سے پیاری دوستی!",
    chant=True, act="dance", also=also("dance", KIDS[1:] + [B, F, P, D]), cam="group", fx="confetti",
    chapter="Gaana", gap_after=0.5)
ask(H, "بچو، آپ کا دوست کون ہے؟", act="point", cam="host", gap_after=1.4)
say(KIDS + [B, F, P, D], "اللہ حافظ دوستو! پھر ملیں گے!", act="wave",
    also=also("wave", KIDS[1:] + [B, F, P, D]), cam="group", endcard="Allah Hafiz!\nPhir milenge!", sfx="success")

script = {
    "voices": {
        H: {"voice": "ur-PK-UzmaNeural", "rate": "+19%", "pitch": "+38Hz"},
        N: {"voice": "ur-PK-AsadNeural", "rate": "+23%", "pitch": "+48Hz"},
        J: {"voice": "ur-IN-GulNeural", "rate": "+19%", "pitch": "+30Hz"},
        HA: {"voice": "ur-PK-UzmaNeural", "rate": "+21%", "pitch": "+70Hz"},
        B: {"voice": "ur-PK-AsadNeural", "rate": "+9%", "pitch": "+10Hz"},
        F: {"voice": "ur-IN-GulNeural", "rate": "+15%", "pitch": "-8Hz"},
        P: {"voice": "ur-IN-SalmanNeural", "rate": "+25%", "pitch": "+60Hz"},
        D: {"voice": "ur-IN-SalmanNeural", "rate": "+5%", "pitch": "-10Hz"},
    },
    "bpm": 104, "lead_in": 0.6, "gap": 0.45, "tail": 4.0, "lines": L,
}
out = Path(__file__).with_suffix(".json")
out.write_text(json.dumps(script, indent=1, ensure_ascii=False))
print(len(L), "lines ->", out)
