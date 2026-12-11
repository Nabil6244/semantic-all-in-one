// PT_SCREEN: a phone's screen as a tall rounded panel beside the picture, the tech-help presenters' main layout
// (docs/product_trailer/SPENCER_TECH_HELP_REFERENCE.md, layouts L2 + L3). The screen (lib/uikit.mjs, ui.skin "ios" / "oneui") is drawn larger than
// the panel, so the panel is a window that glides to the row being talked about, and punches in (L3) on every tap so the switch flipping is the
// beat of the shot. The panel slides in from its side and out again; under it the shot goes on (a 3D phone framed on the other side, or a host clip).
//   { "type": "pt_screen", "start": 3, "end": 18, "side": "left", "ui": { "skin": "ios", "pages": [...], "script": [{ "at": 1.2, ... }] },
//     "zoom": 0.16 (punch-in, 0 = none), "zoom_toggle": 0.3 (the deeper punch-in onto a switch or a check being changed),
//     "layout": "stage" (long films, reference L4: the whole phone with its bezel centred at "x" on a gradient backdrop, never cropped or zoomed),
//     "ring": true (a red marker ring drawn round the exact switch / row as it changes), "scale": 1.0 (screen px per panel px beyond fitting the width) }
// Script times are seconds after the layer's start (product_trailer/techhelp.py writes them that way).
import { uiDraw } from '../lib/uikit.mjs';
import { iosFocus, iosTouch, iosTarget, IOS_W, IOS_H } from '../lib/uikit_ios.mjs';
import { wideDraw, wideFocus, isWide, WIDE_W, WIDE_H } from '../lib/uikit_wide.mjs';
import { clamp01, quartOut } from './tm_theme.mjs';

/** The round face bubble of the full-frame TV / web layout (L5), frame px: the presenter shows through it (a video shot framed "bubble"). */
export function faceBubble(W, H) { return { x: W * 0.865, y: H * 0.71, r: H * 0.175 }; }

/** The presenter's rounded square bottom left of the stage (reference L4), frame px: a video shot framed "stage_bubble" shows through it. */
export function stageBubble(W, H) { const side = H * 0.34, m = H * 0.045; return { x: m, y: H - side - m, w: side, h: side, r: side * 0.16 }; }

/** TV / web screens (step 5): the whole frame, punching in toward the row being selected; a hole for the presenter's face when `bubble`. */
function drawWide(d, f, lt, k) {
  const { g, W, H } = f, S = W / 1920, ui = d.ui, s = W / WIDE_W;
  const z = 1 + (d.zoom ?? 0.2) * punch(ui, lt), fo = wideFocus(ui, lt);
  const ax = fo ? Math.max(W * 0.3, Math.min(W * 0.7, fo.px * s)) : W / 2, ay = fo ? Math.max(H * 0.3, Math.min(H * 0.7, fo.py * s)) : H / 2;
  const B = faceBubble(W, H);
  // the bubble opens only while a presenter shot is framed into it (bubble_at: [[from, to]] layer seconds), growing in and out over 0.3 s
  const bk = d.bubble ? 1 : Math.max(0, ...(d.bubble_at || []).map(([a0, b0]) => Math.min(smooth((lt - a0) / 0.3), smooth((b0 - lt) / 0.3))));
  B.r *= bk;
  g.save(); g.globalAlpha = (f.alpha ?? 1) * k;
  g.beginPath(); g.rect(0, 0, W, H);
  if (bk > 0.01) g.arc(B.x, B.y, B.r, 0, Math.PI * 2, true);
  g.clip('evenodd');
  const sc = 0.97 + 0.03 * k;
  g.translate(W / 2, H / 2); g.scale(sc, sc); g.translate(-W / 2, -H / 2);
  g.translate(ax, ay); g.scale(z, z); g.translate(-ax, -ay); g.scale(s, H / WIDE_H);
  wideDraw(g, ui, lt);
  g.restore();
  if (bk > 0.01) {
    g.save(); g.globalAlpha = (f.alpha ?? 1) * k; g.strokeStyle = '#FFFFFF'; g.lineWidth = 6 * S;
    g.shadowColor = 'rgba(0,0,0,0.45)'; g.shadowBlur = 18 * S; g.beginPath(); g.arc(B.x, B.y, B.r, 0, Math.PI * 2); g.stroke(); g.restore();
  }
}

/** The stage (reference layout L4, long films): a full-frame gradient backdrop with the WHOLE phone standing on it, bezel and all, never cropped
 *  or zoomed -- the screen scrolls inside it like a screen recording. The red ring marks each change; `x` is the phone's centre (frame width). */
function drawStage(d, f, lt, k) {
  const { g, W, H } = f, S = W / 1920, ui = d.ui;
  const ph = H * 0.8, pw = ph * IOS_W / IOS_H, bz = pw * 0.035, cx = W * (d.x ?? 0.4), cy = H * 0.445;
  const ox = cx - pw / 2, oy = cy - ph / 2, s = pw / IOS_W;
  // the presenter's square opens only while his clip is framed into it (bubble_at: [[from, to]] layer seconds), growing in and out over 0.3 s
  const bk = Math.max(0, ...(d.bubble_at || []).map(([a0, b0]) => Math.min(smooth((lt - a0) / 0.3), smooth((b0 - lt) / 0.3))));
  const SB = stageBubble(W, H), bw = SB.w * bk, bh = SB.h * bk, bx = SB.x + (SB.w - bw) / 2, by = SB.y + (SB.h - bh) / 2;
  g.save(); g.globalAlpha = (f.alpha ?? 1) * k;
  if (bk > 0.01) { g.beginPath(); g.rect(0, 0, W, H); g.roundRect(bx, by, bw, bh, SB.r * bk); g.clip('evenodd'); }
  // the backdrop: a deep violet-to-blue gradient with two soft glows (our own colours), drifting very slowly so the frame never stands still
  const bg = g.createLinearGradient(0, 0, W, H); bg.addColorStop(0, '#140f3a'); bg.addColorStop(0.5, '#3b1f8f'); bg.addColorStop(1, '#1d3aa8');
  g.fillStyle = bg; g.fillRect(0, 0, W, H);
  const drift = Math.sin(f.t * 0.12) * W * 0.03;
  for (const [x0, y0, r0, col] of [[0.78, 0.25, 0.55, 'rgba(255,92,190,0.22)'], [0.12, 0.85, 0.6, 'rgba(70,140,255,0.25)']]) {
    const gr = g.createRadialGradient(W * x0 + drift, H * y0, 0, W * x0 + drift, H * y0, W * r0); gr.addColorStop(0, col); gr.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = gr; g.fillRect(0, 0, W, H);
  }
  // the phone rises a little as the stage opens
  g.translate(0, (1 - k) * H * 0.04);
  // the camera is never still (owner: "the screen is stuck"): a slow breathing push on the phone, and on every change a punch-in onto the
  // exact switch (reference L3: the setting fills the frame as it flips), the switch drawn toward the frame's centre-left as it grows
  const ch0 = changing(ui, lt), kz = ch0 ? ch0.punch : 0;
  const zb = 1 + (d.stage_breathe ?? 0.035) * (0.5 - 0.5 * Math.cos(lt * 0.23));
  const z = zb * (1 + (d.stage_zoom ?? 0.55) * kz);
  if (z > 1.0005) {
    const tx = ch0 ? ox + (ch0.tg.x + ch0.tg.w / 2) * s : cx, ty = ch0 ? oy + (ch0.tg.y + ch0.tg.h / 2) * s : cy;
    const fx = tx + (W * 0.43 - tx) * kz * 0.7, fy = ty + (H * 0.45 - ty) * kz * 0.7;
    g.translate(fx, fy); g.scale(z, z); g.translate(-tx, -ty);
  }
  g.save(); g.shadowColor = 'rgba(0,0,0,0.55)'; g.shadowBlur = 60 * S; g.shadowOffsetY = 24 * S;
  g.fillStyle = '#0b0b0e'; g.beginPath(); g.roundRect(ox - bz, oy - bz, pw + 2 * bz, ph + 2 * bz, pw * 0.17); g.fill(); g.restore();
  g.strokeStyle = 'rgba(255,255,255,0.18)'; g.lineWidth = 2 * S; g.beginPath(); g.roundRect(ox - bz + 1, oy - bz + 1, pw + 2 * bz - 2, ph + 2 * bz - 2, pw * 0.17); g.stroke();
  g.save(); g.beginPath(); g.roundRect(ox, oy, pw, ph, pw * 0.135); g.clip();
  g.fillStyle = ui.theme === 'dark' ? '#000' : '#F2F2F7'; g.fillRect(ox, oy, pw, ph);
  g.translate(ox, oy); g.scale(s, s);
  uiDraw(g, ui, lt, {});
  const ch = changing(ui, lt);
  if (ch && d.ring !== false) redRing(g, ch.tg, ch.draw, ch.fade, s);
  g.restore();
  g.restore();
  if (bk > 0.01) {   // a thin light edge round the presenter's square
    g.save(); g.globalAlpha = (f.alpha ?? 1) * k; g.strokeStyle = 'rgba(255,255,255,0.85)'; g.lineWidth = 4 * S;
    g.shadowColor = 'rgba(0,0,0,0.45)'; g.shadowBlur = 18 * S; g.beginPath(); g.roundRect(bx, by, bw, bh, SB.r * bk); g.stroke(); g.restore();
  }
}

const smooth = (x) => { const k = clamp01(x); return k * k * (3 - 2 * k); };
const PAN_LAG = [0, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8];   // the window follows a little behind its target (an average of past targets: pure in t)
const LOOK_AHEAD = 0.35;

/** Panel rect in frame px for side "left" | "right". */
export function screenPanel(W, H, side = 'left') {
  const pw = W * 0.36, ph = H * 0.93, py = (H - ph) / 2, px = side === 'right' ? W - W * 0.045 - pw : W * 0.045;
  return { x: px, y: py, w: pw, h: ph };
}

/** The window's top (screen px) at layer time t: the row in focus a little above the middle, clamped to the screen. */
function panTarget(ui, t, s, ph) {
  const f = iosFocus(ui, t + LOOK_AHEAD);
  const want = f ? (f.y + f.h / 2) * s - ph * 0.45 : 0;
  return Math.max(0, Math.min(IOS_H * s - ph, want));
}

/** Punch-in amount 0..1 around each tap: in over 0.6 s before it, held, out over 0.8 s after the flip. */
export function punch(ui, t) {
  let k = 0;
  for (const st of ui.script || []) {
    if (!Number.isFinite(st.at) || st.back) continue;
    const dt = t - st.at;
    k = Math.max(k, dt < 0 ? smooth((dt + 0.9) / 0.6) : 1 - smooth((dt - 0.55) / 0.8));
  }
  return k;
}

/** The step changing a setting near t (ring window: 0.5 s before the tap to 1.7 s after), with its target rect and envelope. */
function changing(ui, t) {
  for (const st of ui.script || []) {
    if (!Number.isFinite(st.at) || st.back) continue;
    const dt = t - st.at;
    if (dt < -0.6 || dt > 1.9) continue;
    const tg = iosTarget(ui, st, Math.max(t, st.at - 0.01));
    if (!tg) continue;
    return { tg, draw: clamp01((dt + 0.5) / 0.4), fade: 1 - smooth((dt - 1.4) / 0.4), punch: dt < 0 ? smooth((dt + 0.9) / 0.6) : 1 - smooth((dt - 0.9) / 0.8) };
  }
  return null;
}

/** A hand-drawn red ring round the setting: it draws itself on (a marker stroke going round), holds, fades. Screen px. */
function redRing(g, tg, draw, fade, s) {
  if (draw <= 0 || fade <= 0) return;
  const cx = tg.x + tg.w / 2, cy = tg.y + tg.h / 2, rx = tg.w / 2 + (tg.kind === 'switch' ? 18 : 10), ry = tg.h / 2 + (tg.kind === 'switch' ? 16 : 6);
  g.save(); g.globalAlpha *= fade; g.strokeStyle = '#FF3B30'; g.lineWidth = 5; g.lineCap = 'round';
  g.shadowColor = 'rgba(255,59,48,0.55)'; g.shadowBlur = 10;
  const a0 = -Math.PI * 0.62, sweep = Math.PI * 2.12 * draw;   // a little overshoot past the start, like a marker
  g.beginPath();
  for (let i = 0; i <= 64; i++) {
    const a = a0 + sweep * (i / 64), wob = 1 + 0.035 * Math.sin(a * 3 + 1.3);
    const x = cx + Math.cos(a) * rx * wob, y = cy + Math.sin(a) * ry * wob * (1 + 0.06 * (i / 64));
    i ? g.lineTo(x, y) : g.moveTo(x, y);
  }
  g.stroke(); g.restore();
}

export default {
  type: 'pt_screen',
  space: 'screen',
  create: (def) => { if (!def.ui || !Array.isArray(def.ui.pages) || !def.ui.pages.length) throw new Error('pt_screen: "ui.pages" is required'); return { def }; },
  draw(inst, f) {
    const d = inst.def, { g, W, H } = f, S = W / 1920, ui = d.ui;
    const a = d.start ?? 0, b = d.end ?? a + 8, lt = f.t - a;
    const kin = quartOut(lt / 0.45), kout = smooth((b - f.t) / 0.35), k = Math.min(kin, kout);
    if (k <= 0.002) return;
    if (isWide(ui)) { drawWide(d, f, lt, k); return; }
    if (d.layout === 'stage') { drawStage(d, f, lt, 1); return; }   // the stage cuts like the reference's edit: never a fade over the plate
    const side = d.side === 'right' ? 'right' : 'left', P = screenPanel(W, H, side);
    const s = (P.w / IOS_W) * (d.scale ?? 1);
    const slide = (1 - k) * (P.w + W * 0.06) * (side === 'left' ? -1 : 1);
    let top = 0;
    for (const lag of PAN_LAG) top += panTarget(ui, Math.max(0, lt - lag), s, P.h);
    top /= PAN_LAG.length;
    // punch-in toward the tap point of the step in focus (falls back to the panel centre)
    // a change (switch / check) punches in deeper, about the exact switch, so it fills the panel as it flips
    const ch = changing(ui, lt), kz = ch ? ch.punch : 0;
    let z = 1 + Math.max((d.zoom ?? 0.16) * punch(ui, lt), (d.zoom_toggle ?? 0.3) * kz);
    const tp = iosTouch(ui, lt) || (() => { const fo = iosFocus(ui, lt); return fo ? { x: fo.x + fo.w * 0.75, y: fo.y + fo.h / 2 } : null; })();
    const tx = ch ? ch.tg.x + ch.tg.w / 2 : tp?.x, ty = ch ? ch.tg.y + ch.tg.h / 2 : tp?.y;
    let ax = tx != null ? Math.max(P.w * 0.42, Math.min(P.w * 0.58, tx * s)) : P.w / 2;
    const ay = ty != null ? Math.max(P.h * 0.2, Math.min(P.h * 0.8, ty * s - top)) : P.h / 2;
    if (ch && z > 1.001) {   // the whole changing row fits: its name from the left edge, the switch and its ring at the right (x' = ax + (x - ax) z)
      const m = 10 * S, xl = (ch.tg.rowX ?? ch.tg.x) * s, xr = (ch.tg.x + ch.tg.w + (ch.tg.kind === 'switch' ? 26 : 14)) * s;
      z = Math.min(z, Math.max(1, (P.w - 2 * m) / Math.max(1, xr - xl)));
      if (z > 1.001) {
        const lo = (xr * z - P.w + m) / (z - 1), hi = (xl * z - m) / (z - 1);
        ax = lo <= hi ? Math.max(lo, Math.min(hi, xr)) : (lo + hi) / 2;
      }
    }
    const r = 30 * S;
    g.save(); g.globalAlpha = (f.alpha ?? 1) * Math.min(1, k * 1.4); g.translate(slide, 0);
    g.save(); g.shadowColor = 'rgba(0,0,0,0.45)'; g.shadowBlur = 40 * S; g.shadowOffsetY = 12 * S; g.fillStyle = ui.theme === 'dark' ? '#000' : '#F2F2F7';
    g.beginPath(); g.roundRect(P.x, P.y, P.w, P.h, r); g.fill(); g.restore();
    g.save(); g.beginPath(); g.roundRect(P.x, P.y, P.w, P.h, r); g.clip();
    g.translate(P.x + ax, P.y + ay); g.scale(z, z); g.translate(-ax, -ay);   // the punch-in, about the tap point
    g.translate(0, -top); g.scale(s, s);
    uiDraw(g, ui, lt, {});
    if (ch && d.ring !== false) redRing(g, ch.tg, ch.draw, ch.fade, s);
    g.restore();
    g.strokeStyle = 'rgba(255,255,255,0.10)'; g.lineWidth = 1.5 * S; g.beginPath(); g.roundRect(P.x, P.y, P.w, P.h, r); g.stroke();
    g.restore();
  },
};
