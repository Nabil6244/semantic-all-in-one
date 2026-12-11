// PT_BIGTYPE: a huge italic, wide display word across the frame ("120Hz") that settles from a slight scale-up, concept-trailer style.
//   { "type": "pt_bigtype", "text": "120Hz", "y": 0.22, "start": 6, "end": 9 }     (y: baseline-centre as a fraction of H)
//   kinetic lines beside a phone (tech-help stage): { "lines": ["Isn't that", "weird?"], "x": 0.77, "maxw": 0.36, "y": 0.42, "hl": 1 }
//     each line slams in on its own beat ("at": [0, 0.35] seconds, else 0.18 s apart), the "hl" line in the accent colour
import { C, tm, quartOut } from './tm_theme.mjs';
import { ptMotion, ptFont, ptFit, ptWith } from './pt_feature.mjs';

export default {
  type: 'pt_bigtype',
  space: 'screen',
  create: (def) => { if (!def.text && !(Array.isArray(def.lines) && def.lines.length)) throw new Error('pt_bigtype: "text" or "lines" is required'); return { def }; },
  draw(inst, f) {
    if (Array.isArray(inst.def.lines)) { drawLines(inst.def, f); return; }
    const d = inst.def, { g, W, H } = f, T = tm(g, W), S = T.S, m = ptMotion(d, f.t, S, { inDur: 0.8, rise: 0 });
    const text = String(d.text), px = ptFit(T, text, 300, W * 0.86, 900, 'display', 2);
    const cy = H * (Number.isFinite(d.y) ? d.y : 0.22), sc = 1.08 - 0.08 * quartOut(m.age / 1.4) - 0.015 * Math.max(0, m.age - 1.4) / 6;
    ptWith(g, f, m, () => {
      g.translate(W / 2, cy); g.scale(sc * 1.06, sc); g.transform(1, 0, -0.16, 1, 0, 0);   // wide + italic (sheared Montserrat Black)
      T.text(text, 0, px * S * 0.36, { font: ptFont(S, px, 900), track: px * 0.02, color: d.ink === 'dark' ? '#161A21' : C.white, align: 'center', shadow: d.ink === 'dark' ? 0 : 0.3 });
    });
  },
};

/** Stacked kinetic lines centred at x: one size for all (the longest fits maxw), each slamming in from a slight scale-up on its beat. */
function drawLines(d, f) {
  const { g, W, H } = f, T = tm(g, W), S = T.S, m = ptMotion(d, f.t, S, { inDur: 0.5, rise: 0 });
  const lines = d.lines.map(String).filter(Boolean);
  if (!lines.length) return;
  const maxW = W * (d.maxw ?? 0.5), cx = W * (d.x ?? 0.5);
  const px = Math.min(d.px ?? 150, ...lines.map((ln) => ptFit(T, ln, d.px ?? 150, maxW, 900, 'display', 1)));
  const lh = px * S * 1.02, cy = H * (d.y ?? 0.42), y0 = cy - (lines.length - 1) * lh / 2;
  ptWith(g, f, m, () => {
    lines.forEach((ln, i) => {
      const at = Array.isArray(d.at) && Number.isFinite(d.at[i]) ? d.at[i] : i * 0.18;
      const age = m.age - at; if (age < 0) return;
      const k = Math.min(1, age / 0.22), sc = 1.18 - 0.18 * quartOut(Math.min(1, age / 0.35));
      g.save(); g.globalAlpha *= k; g.translate(cx, y0 + i * lh); g.scale(sc * 1.04, sc); g.transform(1, 0, -0.12, 1, 0, 0);
      T.text(ln, 0, px * S * 0.36, { font: ptFont(S, px, 900), track: px * 0.01, color: i === d.hl ? (d.accent || '#FFD60A') : C.white, align: 'center', shadow: 0.45 });
      g.restore();
    });
  });
}
