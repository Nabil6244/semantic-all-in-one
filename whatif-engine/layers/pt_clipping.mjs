// PT_CLIPPING: the proof behind a tech-help fear hook (docs/product_trailer/SPENCER_TECH_HELP_REFERENCE.md, step 4): a white paper clipping
// at the lower left, a small red kicker, a bold serif headline, grey byline rules, and a yellow highlighter that sweeps over the key words when
// the narrator says them ("hl_at", s after the layer's start). Or a viewer's comment card ("kind": "comment"): a white card with an avatar,
// a name line and the question, its key words highlighted the same way.
//   { "type": "pt_clipping", "start": 0.2, "end": 4.3, "kicker": "RESEARCH", "headline": "Modified charging cables can hack your phone in seconds",
//     "highlight": "hack your phone", "hl_at": 1.6, "x": 0.05, "y": 0.6, "w": 0.42 }
//   "highlights": [{ "text": "$95 million", "at": 1.2 }, { "text": "recording private conversations", "at": 2.6 }] -- several runs, each swept on its own word
//     (the money first in a "paid $95 million" hook); "highlight" + "hl_at" is the one-run form.
//   { "type": "pt_clipping", "kind": "comment", "name": "Viewer question", "headline": "Is my phone really listening to me?", "highlight": "listening" }
import { clamp01, quartOut, SANS } from './tm_theme.mjs';

const SERIF = 'Georgia, "Times New Roman", serif';
const smooth = (x) => { const k = clamp01(x); return k * k * (3 - 2 * k); };

function wrap(g, words, maxW) {
  const lines = []; let cur = [];
  for (const w of words) {
    const tryL = [...cur, w];
    if (cur.length && g.measureText(tryL.map((x) => x.t).join(' ')).width > maxW) { lines.push(cur); cur = [w]; } else cur = tryL;
  }
  if (cur.length) lines.push(cur);
  return lines;
}

export default {
  type: 'pt_clipping',
  space: 'screen',
  create: (def) => { if (!String(def.headline || '').trim()) throw new Error('pt_clipping: "headline" is required'); return { def }; },
  draw(inst, f) {
    const d = inst.def, { g, W, H } = f, S = W / 1920, lt = f.t - (d.start ?? 0), comment = d.kind === 'comment';
    const kin = quartOut(lt / 0.5), k = Math.min(kin, smooth(((d.end ?? 1e9) - f.t) / 0.3));
    if (k <= 0.002) return;
    const cw = W * (d.w ?? 0.42), x = W * (d.x ?? 0.05), pad = 34 * S;
    const runs = Array.isArray(d.highlights) && d.highlights.length ? d.highlights.map((h) => ({ text: h.text, at: h.at }))
      : d.highlight ? [{ text: d.highlight, at: d.hl_at }] : [];
    const words = String(d.headline).split(/\s+/).filter(Boolean).map((t) => ({ t }));
    const norm = (w) => w.toLowerCase().replace(/[^a-z0-9'$.]/g, '').replace(/\.$/, '');
    runs.forEach((run, ri) => {   // mark each highlighted run of words with its run number
      const hl = String(run.text || '').toLowerCase().split(/\s+/).filter(Boolean);
      for (let i = 0; i + hl.length <= words.length && hl.length; i++) {
        if (hl.every((h, j) => words[i + j].hl == null && norm(words[i + j].t) === norm(h))) { for (let j = 0; j < hl.length; j++) words[i + j].hl = ri; break; }
      }
    });
    const px = (comment ? 40 : 52) * S;
    g.save(); g.font = `${comment ? 500 : 700} ${px}px ${comment ? SANS : SERIF}`;
    const lines = wrap(g, words, cw - 2 * pad).slice(0, 4), lh = px * 1.22;
    const top = comment ? 96 * S : 74 * S, ch = top + lines.length * lh + (comment ? 40 : 86) * S;
    const y = Math.min(H * (d.y ?? 0.6), H - ch - 40 * S);
    g.globalAlpha = (f.alpha ?? 1) * k; g.translate(0, (1 - kin) * 40 * S);
    g.save(); g.translate(x + cw / 2, y + ch / 2); g.rotate((comment ? 0 : -0.012) * (1 - 0.3 * kin)); g.translate(-(x + cw / 2), -(y + ch / 2));
    g.shadowColor = 'rgba(0,0,0,0.42)'; g.shadowBlur = 34 * S; g.shadowOffsetY = 12 * S; g.fillStyle = comment ? '#FFFFFF' : '#FBFAF6';
    g.beginPath(); g.roundRect(x, y, cw, ch, (comment ? 22 : 6) * S); g.fill(); g.shadowColor = 'transparent';
    if (comment) {   // avatar + name line
      g.fillStyle = '#7C8CF8'; g.beginPath(); g.arc(x + pad + 24 * S, y + 50 * S, 24 * S, 0, Math.PI * 2); g.fill();
      g.fillStyle = '#FFFFFF'; g.font = `700 ${26 * S}px ${SANS}`; g.textAlign = 'center'; g.textBaseline = 'middle';
      g.fillText(String(d.name || 'Viewer').charAt(0).toUpperCase(), x + pad + 24 * S, y + 51 * S);
      g.textAlign = 'left'; g.fillStyle = '#0F0F0F'; g.font = `600 ${26 * S}px ${SANS}`; g.fillText(String(d.name || 'Viewer question'), x + pad + 62 * S, y + 50 * S);
    } else {         // kicker
      g.fillStyle = '#C4161C'; g.font = `800 ${20 * S}px ${SANS}`; g.textBaseline = 'middle'; g.fillText(String(d.kicker || 'NEWS').toUpperCase(), x + pad, y + 38 * S);
      g.fillStyle = 'rgba(0,0,0,0.12)'; g.fillRect(x + pad, y + 56 * S, cw - 2 * pad, 1.5 * S);
    }
    // highlighter sweep behind the marked words, on their word
    g.font = `${comment ? 500 : 700} ${px}px ${comment ? SANS : SERIF}`; g.textBaseline = 'middle';
    const marks = runs.map(() => []);
    lines.forEach((ln, li) => {
      let lx = x + pad; const ly = y + top + li * lh + lh / 2;
      ln.forEach((w, wi) => {
        const ww = g.measureText(w.t).width, nextHl = wi < ln.length - 1 && ln[wi + 1].hl === w.hl, sp = wi < ln.length - 1 ? g.measureText(' ').width : 0;
        if (w.hl != null) marks[w.hl].push({ x: lx - 4 * S, y: ly, w: ww + (nextHl ? sp : 0) + 8 * S });
        lx += ww + sp;
      });
    });
    g.fillStyle = 'rgba(255,221,0,0.78)';
    runs.forEach((run, ri) => {   // each run sweeps on its own word (one after another when no times are given)
      const sweep = smooth((lt - (Number.isFinite(run.at) ? run.at : 0.9 + 0.8 * ri)) / 0.45), ms = marks[ri];
      if (sweep <= 0 || !ms.length) return;
      const total = ms.reduce((a, m) => a + m.w, 0); let left = total * sweep;
      for (const m of ms) { const ww = Math.min(m.w, left); if (ww <= 0) break; g.fillRect(m.x, m.y - lh * 0.42, ww, lh * 0.84); left -= ww; }
    });
    g.fillStyle = '#111111';
    lines.forEach((ln, li) => g.fillText(ln.map((w) => w.t).join(' '), x + pad, y + top + li * lh + lh / 2));
    if (!comment) {  // byline rules
      g.fillStyle = 'rgba(0,0,0,0.13)'; const by = y + top + lines.length * lh + 30 * S;
      g.fillRect(x + pad, by, cw * 0.34, 9 * S); g.fillRect(x + pad + cw * 0.38, by, cw * 0.18, 9 * S);
    }
    g.restore(); g.restore();
  },
};
