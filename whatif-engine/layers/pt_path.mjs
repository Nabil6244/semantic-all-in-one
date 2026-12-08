// PT_PATH: the settings path as a chip that builds step by step ("Settings › Privacy & Security › Wired Accessories  ON") above the 3D phone,
// beside the tech-help screen panel (docs/product_trailer/SPENCER_TECH_HELP_REFERENCE.md, step 4). Each item lands on its tap ("at", s after the
// layer's start, written by product_trailer/techhelp.py); the newest item is in the phone's accent, older ones dim; long paths keep the last three.
// A final state ("ON" / "OFF") lands as a coloured tag.
//   { "type": "pt_path", "start": 3, "end": 18, "cx": 0.71, "y": 0.1, "accent": "#0A84FF",
//     "items": [{ "text": "Settings", "at": 0 }, { "text": "Privacy & Security", "at": 1.6 }, ...], "state": { "text": "ON", "at": 6.5 } }
import { clamp01, quartOut, SANS } from './tm_theme.mjs';

const smooth = (x) => { const k = clamp01(x); return k * k * (3 - 2 * k); };

export default {
  type: 'pt_path',
  space: 'screen',
  create: (def) => { if (!Array.isArray(def.items) || !def.items.length) throw new Error('pt_path: "items" is required'); return { def }; },
  draw(inst, f) {
    const d = inst.def, { g, W, H } = f, S = W / 1920, lt = f.t - (d.start ?? 0);
    const k = Math.min(quartOut(lt / 0.4), smooth(((d.end ?? 1e9) - f.t) / 0.3));
    if (k <= 0.002) return;
    const shown = d.items.filter((it) => !Number.isFinite(it.at) || lt >= it.at);
    if (!shown.length) return;
    // fit between d.minx (left limit, default 0.42 W) and the right edge: drop older items into "…", then shrink the text
    const minX = W * (d.minx ?? 0.42), room = W - 20 * S - minX, acc = d.accent || '#0A84FF';
    const st = d.state && (!Number.isFinite(d.state.at) || lt >= d.state.at) ? d.state : null;
    let items, ws, sep, stW, total, px, padX, h, gap;
    g.save(); g.textBaseline = 'middle';
    for (let keep = Math.min(3, shown.length), sc = 1; ; ) {
      items = shown.length > keep ? [{ text: '…', at: -1 }, ...shown.slice(-keep)] : shown;
      px = 30 * S * sc; padX = 26 * S * sc; h = 64 * S * Math.max(sc, 0.8); gap = 18 * S * sc;
      g.font = `600 ${px}px ${SANS}, sans-serif`;
      ws = items.map((it) => g.measureText(it.text).width); sep = g.measureText('›').width;
      stW = st ? g.measureText(st.text).width + 28 * S * sc : 0;
      total = ws.reduce((a, b) => a + b, 0) + (items.length - 1) * (sep + 2 * gap) + 2 * padX + (st ? stW + gap : 0);
      if (total <= room || sc <= 0.6) break;
      if (keep > 1) keep -= 1; else sc = Math.max(0.6, sc * room / total);
    }
    const cx = W * (d.cx ?? 0.71), y = H * (d.y ?? 0.1), x0 = Math.max(minX, Math.min(W - total - 20 * S, cx - total / 2));
    g.globalAlpha = (f.alpha ?? 1) * k;
    g.fillStyle = 'rgba(14,16,20,0.78)'; g.beginPath(); g.roundRect(x0, y - h / 2, total, h, h / 2); g.fill();
    g.strokeStyle = 'rgba(255,255,255,0.12)'; g.lineWidth = 1.5 * S; g.stroke();
    let x = x0 + padX;
    items.forEach((it, i) => {
      const last = i === items.length - 1, age = Number.isFinite(it.at) && it.at >= 0 ? lt - it.at : 9, a = smooth(age / 0.35);
      g.save(); g.globalAlpha *= last ? a : 0.62; g.fillStyle = last ? acc : '#FFFFFF';
      g.fillText(it.text, x + (1 - a) * 14 * S, y); g.restore();
      x += ws[i];
      if (!last) { g.fillStyle = 'rgba(255,255,255,0.45)'; g.fillText('›', x + gap, y); x += sep + 2 * gap; }
    });
    if (st) {
      const a = smooth((Number.isFinite(st.at) ? lt - st.at : 9) / 0.3), on = /^on$/i.test(st.text), tw = stW, th = h * 0.66, tx = x + gap;
      g.save(); g.globalAlpha *= a; g.fillStyle = on ? '#30D158' : '#FF453A'; g.beginPath(); g.roundRect(tx, y - th / 2, tw, th, th / 2); g.fill();
      g.fillStyle = '#FFFFFF'; g.font = `800 ${px * 0.86}px ${SANS}, sans-serif`; g.textAlign = 'center'; g.fillText(st.text, tx + tw / 2, y + 1 * S); g.restore();
    }
    g.restore();
  },
};
