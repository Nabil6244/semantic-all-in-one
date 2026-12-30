"""Reaction Compilation page in the real app (stub clips, AI and render; no network)."""
import subprocess
import sys
import unittest
from pathlib import Path

_SCRIPT = r'''
import os, sys, tempfile, json
from pathlib import Path
OUT = sys.stdout
def emit(name, ok, detail=""):
    OUT.write(f"{'PASS' if ok else 'FAIL'}:{name}:{detail}\n"); OUT.flush()
try:
    import app as _app
except ModuleNotFoundError as exc:
    print(f"SKIP:{exc}"); os._exit(0)
from project_workspace import ProjectWorkspace
from ui import style_registry as R
emit("style_card", "Reaction Compilation" in R.STANDALONE and "Reaction Compilation" in dict(R.GROUPS)["Stories"] and "Reaction Compilation" in R.EXTRA_CARDS)
_iso = Path(tempfile.mkdtemp()) / "settings.json"
_app._settings_path = lambda: _iso
try:
    inst = _app.VideoGeneratorApp(); inst.withdraw()
    inst._window_exists = True
except Exception as exc:
    print(f"SKIP:{exc}"); os._exit(0)
errors = []
_app.messagebox.showerror = lambda *a, **k: errors.append(a)
import tkinter.messagebox as _mb
_mb.showerror = lambda *a, **k: errors.append(a)
_mb.showinfo = lambda *a, **k: None
asked = []
_mb.askyesno = lambda *a, **k: (asked.append(a), True)[1]
tmp = Path(tempfile.mkdtemp())
ws = ProjectWorkspace(project_id="p1", title="Reaction Test", seq=1, root=tmp / "proj")
for d in ("csv", "assets", "audio", "logs", "final", "flow", "state"):
    (ws.root / d).mkdir(parents=True, exist_ok=True)
inst._workspace = ws
inst.update_idletasks()
shown = lambda w: bool(w.grid_info())
emit("not_built_at_start", getattr(inst, "_rx_block", None) is None)
inst._on_style_pick("Reaction Compilation"); inst.update_idletasks()
emit("picked", inst._active_style() == "Reaction Compilation" and shown(inst._rx_block), inst._active_style())
emit("cta_generate_first", inst._cta_action == "rx_generate", str(inst._cta_action))
off = lambda b: str(b.cget("state")) == "disabled"
emit("render_review_disabled", off(inst._rx_render_btn) and off(inst._rx_review_btn))
from ui import reaction_section as K
v = inst._rx_vars
emit("finds_clips_itself_by_default", K.SOURCES[v["source"].get()] == "auto" and not shown(inst._rx_links_part), v["source"].get())
v["source"].set("My links only"); inst.update_idletasks()
K.cta(inst, "rx_generate"); inst.update()
emit("no_links_refused", bool(errors), str(errors[-1:]))
v["region"].set("UK"); K._region_changed(inst); inst.update_idletasks()
emit("uk_choices", v["category"].get().startswith("Supermarkets") and "British" in v["voice"].get(), v["voice"].get())
v["source"].set("Newest from saved creators + saved clips"); inst.update_idletasks()
emit("creators_part", shown(inst._rx_creators_row) and not shown(inst._rx_links_part))
v["source"].set("My links only"); inst.update_idletasks()
emit("links_part", shown(inst._rx_links_part) and not shown(inst._rx_creators_row))

from reaction import runner as REAL, ai
clip = tmp / "c.mp4"; clip.write_bytes(b"x")
sents = [{"start": 5.0 * i, "end": 5.0 * i + 4, "text": f"The shop was £{60 + i} this week."} for i in range(4)]
real_gather, real_write, real_render = REAL.gather, REAL.write, REAL.render
got = {}
def gather(params, folder, log=print, progress=None, cancel=None):
    got["params"] = params
    req = {"country": "x", "currency": "£", "spelling": "British", "topic": "shop", "minutes": 3.0, "facts": params["facts"], "notes": "", "counter": False,
           "params": params, "clips": [{"id": f"c{i}", "handle": f"p{i}", "url": "u", "path": str(clip), "caption": "", "duration": 20.0, "sentences": sents} for i in range(3)]}
    REAL._write(Path(folder) / "request.json", req); (Path(folder) / "prompt.txt").write_text(ai.prompt(req), encoding="utf-8"); return req
ANSWER = json.dumps({"title": "The £60 shop", "segments": [{"clip": "c0", "from": 1, "to": 1, "cold": True}, {"host": "It is up 37 percent."}, {"chapter": "At the till"},
                     {"clip": "c1"}, {"clip": "c2"}, {"verdict": "UNFAIR", "question": "FAIR?", "say": "Nobody agreed to this."}]})
def write(folder, engine, settings=None, log=print, progress=None, cancel=None):
    got["engine"] = engine; return REAL.use_answer(folder, ANSWER)
def render(folder, out, log=print, progress=None, cancel=None):
    got["spec"] = REAL.load(folder)["spec"]; got["voice"] = REAL.load(folder)["req"]["params"]["voice"]
    Path(out).write_bytes(b"x" * 2048); return {"video": str(out), "seconds": 200.0, "thumbnail": "", "youtube": ""}
REAL.gather, REAL.write, REAL.render = gather, write, render
import time
def wait(cond, sec=15):
    end = time.time() + sec
    while time.time() < end and not cond():
        inst.update(); time.sleep(0.05)
    return cond()
inst._rx_links_box.insert("1.0", "\n".join(f"https://www.tiktok.com/@p{i}/video/{i}" for i in range(3)))
K._changed(inst)
K.cta(inst, "rx_generate")
emit("generate_plans", wait(lambda: K._ready(inst) and not inst._rx_running), inst._rx_status_var.get())
emit("params", got["params"]["region"] == "UK" and len(got["params"]["links"]) == 3 and got["engine"] == "claude", str(got["params"]["voice"]))
emit("flags_shown", "1 thing(s) to check" in inst._rx_status_var.get(), inst._rx_status_var.get())
emit("cta_render", inst._cta_action == "rx_render", str(inst._cta_action))
K.open_review(inst); inst.update()
ui = inst._rx_review_ui
emit("review_rows", len(ui["rows"]) == 6 and "37" in ui["rows"][1].warn.cget("text"), ui["rows"][1].warn.cget("text"))
ui["rows"][1].box.delete("1.0", "end"); ui["rows"][1].box.insert("1.0", "It started at £60.")
ui["remove"](ui["rows"][4]); ui["move"](ui["rows"][3], -1); inst.update()
emit("review_saves", ui["save"]() and "Nothing to check" in ui["msg"].cget("text"), ui["msg"].cget("text"))
ui["rows"][0].edits["end"].set("abc")
emit("bad_second_refused", ui["save"]() is False, ui["msg"].cget("text")); ui["rows"][0].edits["end"].set("4.3")
v["voice"].set("Sonia (British woman)")
emit("voice_needs_no_generate", K._ready(inst))
K.cta(inst, "rx_render")
emit("render_done", wait(lambda: not inst._rx_running and "Done" in inst._rx_status_var.get()), inst._rx_status_var.get())
emit("edits_rendered", [next(iter(s)) for s in got["spec"]["segments"]] == ["clip", "host", "clip", "chapter", "verdict"] and got["spec"]["segments"][1]["host"] == "It started at £60.", str(got["spec"]["segments"][1:4]))
emit("new_voice_used", got["voice"] == "en-GB-SoniaNeural" and not asked, got["voice"])
v["engine"].set("No AI here: copy the prompt, paste the answer"); inst.update_idletasks()
v["topic"].set("the weekly shop"); inst.update_idletasks()
emit("change_needs_generate", inst._rx_planned is None and inst._cta_action == "rx_generate")
K.cta(inst, "rx_generate")
emit("paste_waits", wait(lambda: not inst._rx_running and bool(inst._rx_planned)) and inst._cta_action == "rx_paste" and not K._ready(inst), str(inst._cta_action))
emit("prompt_copied", "CLIPS (3)" in inst.clipboard_get())
K.cta(inst, "rx_paste"); inst.update()
p = inst._rx_paste_ui
p["box"].insert("1.0", "nothing useful"); p["use"]()
emit("bad_answer_refused", "cannot be used" in p["msg"].cget("text"), p["msg"].cget("text"))
p["box"].delete("1.0", "end"); p["box"].insert("1.0", ANSWER); p["use"](); inst.update()
emit("paste_used", K._ready(inst) and inst._cta_action == "rx_render", inst._rx_status_var.get())
K.cta(inst, "rx_render")
emit("flagged_number_asks", wait(lambda: not inst._rx_running) and len(asked) == 1 and "37" in asked[0][1], str(asked)[:200])
saved = json.loads((Path(ws.state_dir) / "reaction" / "settings.json").read_text(encoding="utf-8"))
emit("remembers", saved["picks"]["region"] == "UK" and saved["planned"]["ready"], str(saved["planned"])[:80])
inst._rx_restored_for = None; inst._rx_planned = None; K._restore(inst)
emit("restores", K._ready(inst), inst._rx_status_var.get())
inst._on_style_pick("Toon Tales"); inst.update_idletasks()
emit("leaving_hides_the_page", not shown(inst._rx_block) and not inst._rx_active)
OUT.write("DONE\n"); OUT.flush()
os._exit(0)
'''


class ReactionAppTest(unittest.TestCase):
    def test_reaction_page_in_the_real_app(self):
        root = Path(__file__).resolve().parent
        r = subprocess.run([sys.executable, "-c", _SCRIPT], cwd=str(root), capture_output=True, text=True, timeout=130)
        out = r.stdout
        if "SKIP:" in out:
            self.skipTest(out.split("SKIP:", 1)[1].splitlines()[0])
        fails = [ln for ln in out.splitlines() if ln.startswith("FAIL:")]
        self.assertIn("DONE", out, f"app script did not finish\nstdout:\n{out[-3000:]}\nstderr:\n{r.stderr[-3000:]}")
        self.assertEqual(fails, [], out)


if __name__ == "__main__":
    unittest.main()
