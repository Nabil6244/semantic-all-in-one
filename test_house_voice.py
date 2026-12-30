"""German and French scripts are always read by the owner's own narrators (voice_clone/house.py)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from voice_clone import house

DE = "Der Muskel wächst nicht, wenn du nur schwer hebst."
FR = "Le muscle ne grandit pas seulement dans la salle."


class HouseVoice(unittest.TestCase):
    def test_language(self):
        self.assertEqual([house.detect(t) for t in (DE, FR)], ["de", "fr"])
        for other in ("The muscle is not growing in the gym.", "El músculo no crece en el gimnasio con más peso.",
                      "Il muscolo non cresce in palestra.", "O músculo não cresce no ginásio.", "De spier groeit niet in het huis.", ""):
            self.assertEqual(house.detect(other), "", other)

    def test_numbers(self):
        self.assertEqual(house.spell("Am 3. Mai 1912 sanken 1.517 bei -2 °C.", "de"),
                         "Am dritten Mai neunzehnhundertzwölf sanken eintausendfünfhundertsiebzehn bei minus zwei Grad Celsius.")
        self.assertEqual(house.spell("8-12 Reps, 45,5 %, 21 Tage, 1 km", "de"),
                         "acht bis zwölf Reps, fünfundvierzig Komma fünf Prozent, einundzwanzig Tage, ein Kilometer")
        self.assertEqual(house.spell("En 1912, 1 517 morts, 91 %, le 1er mai, 80 km/h, 200 000 €", "fr"),
                         "En mille neuf cent douze, mille cinq cent dix-sept morts, quatre-vingt-onze pour cent, le premier mai, "
                         "quatre-vingts kilomètres par heure, deux cent mille euros")

    def test_digits_heard_back_count_as_the_words(self):
        self.assertGreater(house.match("neunzehnhundertzwölf Menschen", "1912 Menschen.", "de"), 0.99)
        self.assertLess(house.match("Vous vous entraînez depuis des mois sans progrès", "Vous vous entraînez de plus des moins sans progrès", "fr"), house.GOOD_MATCH)
        self.assertLess(house.match(DE, "Guten Tag zusammen", "de"), house.GOOD_MATCH)

    def test_only_with_a_sample_and_mlx(self):
        from voice_clone import chatterbox_engine as cb
        with tempfile.TemporaryDirectory() as td, mock.patch.object(house, "sample", lambda lang: Path(td) / f"{lang}.wav"):
            (Path(td) / "de.wav").write_bytes(b"x")
            with mock.patch.object(cb, "use_mlx", lambda: True):
                self.assertEqual(house.pick(DE), ("de", Path(td) / "de.wav"))
                self.assertIsNone(house.pick(FR))
                self.assertIsNone(house.pick("The muscle is not growing in the gym."))
            with mock.patch.object(cb, "use_mlx", lambda: False):
                self.assertIsNone(house.pick(DE))

    def test_unclear_piece_is_read_again_and_best_take_stays(self):
        with tempfile.TemporaryDirectory() as td:
            ps = [{"text": t, "out": str(Path(td) / f"{i}.wav")} for i, t in enumerate((DE, "Heute ist ein guter Tag."))]
            Path(ps[0]["out"]).write_text(DE)
            Path(ps[1]["out"]).write_text("Heute ist")
            takes, asked = iter(["Quatsch", "Heute ist ein guter Tag"]), []

            def speak(bad):
                asked.append([p["text"] for p in bad])
                self.assertEqual({p["take"] for p in bad}, {len(asked)})      # each retake has its own seed
                for p in bad:
                    Path(p["out"]).write_text(next(takes))
            left = house.recheck(ps, "de", speak, log=lambda *_: None, hear=lambda f, lang: Path(f).read_text())
            self.assertEqual(asked, [["Heute ist ein guter Tag."]] * 2)
            self.assertEqual(left, [])
            self.assertEqual(Path(ps[1]["out"]).read_text(), "Heute ist ein guter Tag")
            self.assertEqual(sorted(p.name for p in Path(td).iterdir()), ["0.wav", "1.wav"])

    def test_failed_retake_keeps_the_first(self):
        with tempfile.TemporaryDirectory() as td:
            p = {"text": DE, "out": str(Path(td) / "0.wav")}
            Path(p["out"]).write_text("Der Muskel")

            def speak(bad):
                raise RuntimeError("stopped")
            with self.assertRaises(RuntimeError):
                house.recheck([p], "de", speak, log=lambda *_: None, hear=lambda f, lang: Path(f).read_text())
            self.assertEqual(Path(p["out"]).read_text(), "Der Muskel")


if __name__ == "__main__":
    unittest.main()
