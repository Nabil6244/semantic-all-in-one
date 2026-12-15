// motion.js: a "never still" layer for drawn scene pages (2D templates).
// Import it once (before a template sets window.renderAt). It wraps renderAt so that after the template draws a frame:
//   * a light layer (water caustics, swaying light shafts, drifting marine snow) moves over the picture,
//   * every top-level element keeps floating a little (organic simplex-noise drift, never a frozen card),
//   * stroked rings breathe, the camera pushes in slowly and nudges in on key spoken words.
// Everything is a pure function of t (seeded noise, no clocks), so any frame renders the same every time.
// Free libraries from GitHub: simplex-noise (jwagner, MIT) and GSAP easing (greensock, standard no-charge license).
import { gsap } from '/agent_kit/lib/vendor/gsap/index.js';
import { CustomEase } from '/agent_kit/lib/vendor/gsap/CustomEase.js';
import { CustomWiggle } from '/agent_kit/lib/vendor/gsap/CustomWiggle.js';
import { createNoise2D, createNoise3D } from '/agent_kit/lib/vendor/simplex-noise.js';

gsap.registerPlugin(CustomEase, CustomWiggle);

function seeded(seed) {   // mulberry32
  let a = seed >>> 0;
  return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
export const noise2 = createNoise2D(seeded(11));
export const noise3 = createNoise3D(seeded(23));

// GSAP eases as plain functions k -> value (springy entrances; overshoot then settle)
export const E = {
  back: gsap.parseEase('back.out(1.5)'),
  soft: gsap.parseEase('back.out(1.15)'),
  elastic: gsap.parseEase('elastic.out(1, 0.55)'),
  expo: gsap.parseEase('expo.out'),
  inOut: gsap.parseEase('sine.inOut'),
  wiggle: CustomWiggle.create('mWiggle', { wiggles: 5, type: 'easeOut' }),
};

export const MOTION = { on: true, light: true, float: true, cam: true, amount: 1, theme: window.MOTION_THEME || 'sea' };   // theme: 'sea' | 'savanna'
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const STOP = new Set('the a an and or but of to in on at for with from that this these those is are was were be been it its they them their there then than when what which who your you our his her she he we not just into onto over under about very more most some every also only even like'.split(' '));

let userRender = null;
Object.defineProperty(window, 'renderAt', {
  configurable: true,
  get() { return userRender ? wrapped : undefined; },
  set(fn) { userRender = fn; },
});
async function wrapped(t) {
  const r = await userRender(t);
  if (MOTION.on) { try { life(t); } catch (e) { /* motion must never break a frame */ } }
  return r;
}

// ---------- per-page state (found on the first frame) ----------
let S = null;
function setup() {
  if (window.MOTION_THEME) MOTION.theme = window.MOTION_THEME;
  const cam = document.getElementById('cam'), h = document.getElementById('h'), s = document.getElementById('s');
  const over = document.body.classList.contains('over');
  const has3d = !!(cam && cam.querySelector('canvas[data-engine]'));   // three.js marks its WebGL canvas
  S = { cam, h, s, over, has3d, items: [], rings: [], n: -1, keys: keyWords() };
  if (!over && !has3d && MOTION.light) makeLight();
}
function keyWords() {   // up to 3 strong spoken words (numbers, long words), at least 1.2 s apart
  const ws = (window.WORDS || []).filter((w) => {
    const c = String(w.w).toLowerCase().replace(/[^a-z0-9]/g, '');
    return c && !STOP.has(c) && (/\d/.test(c) || c.length >= 7);
  });
  ws.sort((a, b) => (/\d/.test(b.w) - /\d/.test(a.w)) || (String(b.w).length - String(a.w).length));
  const out = [];
  for (const w of ws) { if (out.length >= 3) break; if (w.s > 0.4 && out.every((o) => Math.abs(o - w.s) > 1.2)) out.push(w.s); }
  return out;
}
function collect() {
  const items = [], rings = [];
  const add = (el, svg, i) => {
    if (el.dataset && el.dataset.still != null) return;
    let w = 0, h = 0;
    try { if (svg) { const b = el.getBBox(); w = b.width; h = b.height; } else { w = el.offsetWidth; h = el.offsetHeight; } } catch (e) { return; }
    if (w * h < 40 || w > 1500 || h > 900) return;            // skip empty bits and full-screen backgrounds
    const size = Math.max(w, h), amp = size < 260 ? 7 : size < 700 ? 4.5 : 2.5;
    items.push({ el, svg, amp, ph: i * 1.618, rot: svg ? 0 : (size < 500 ? 0.5 : 0.25) });
  };
  if (S.h) [...S.h.children].forEach((el, i) => { if (el.tagName !== 'CANVAS') add(el, false, i); });
  if (S.s) [...S.s.children].forEach((el, i) => { if (el.tagName === 'g' || el.tagName === 'text' || el.tagName === 'path') add(el, true, i + 40); });
  if (S.s) S.s.querySelectorAll('circle').forEach((c) => {
    const r = +c.getAttribute('r') || 0, f = c.getAttribute('fill');
    if (r >= 40 && (f === 'none' || !f) && !c.hasAttribute('transform') && rings.length < 6) rings.push(c);
  });
  S.items = items; S.rings = rings; S.n = (S.h ? S.h.childElementCount : 0) + (S.s ? S.s.childElementCount : 0);
}

function life(t) {
  if (!S) setup();
  const n = (S.h ? S.h.childElementCount : 0) + (S.s ? S.s.childElementCount : 0);
  if (n !== S.n) collect();
  const A = MOTION.amount;
  if (MOTION.float) for (const it of S.items) {
    const dx = noise2(it.ph, t * 0.22) * it.amp * 0.6 * A, dy = noise2(it.ph + 9.3, t * 0.27) * it.amp * A;
    it.el.style.translate = `${dx.toFixed(2)}px ${dy.toFixed(2)}px`;
    if (it.rot) it.el.style.rotate = `${(noise2(it.ph + 4.1, t * 0.18) * it.rot * A).toFixed(3)}deg`;
  }
  S.rings.forEach((c, i) => {
    c.style.transformBox = 'fill-box'; c.style.transformOrigin = 'center';
    c.style.scale = String(1 + Math.sin(t * 2.4 + i * 1.3) * 0.018 * A);
  });
  if (MOTION.cam && S.cam && !S.over) {
    let sc = 1 + 0.03 * E.inOut(clamp(t / 8)) + noise2(3.3, t * 0.15) * 0.004;
    for (const k of S.keys) { const d = t - k; if (d > 0 && d < 0.9) sc += 0.022 * Math.sin(Math.PI * clamp(d / 0.9)) * (1 - d / 0.9 * 0.3); }
    S.cam.style.scale = sc.toFixed(4);
    S.cam.style.translate = `${(noise2(7.7, t * 0.12) * 7).toFixed(2)}px ${(noise2(8.8, t * 0.1) * 5).toFixed(2)}px`;
  }
  if (S.light) drawLight(t);
}

// ---------- light layer: caustics + shafts + snow (screen-blended over the picture) ----------
const LW = 320, LH = 180;
function makeLight() {
  const c = document.createElement('canvas');
  c.width = LW; c.height = LH;
  Object.assign(c.style, { position: 'absolute', inset: '0', width: '1920px', height: '1080px', mixBlendMode: 'screen', pointerEvents: 'none', opacity: '0.42', filter: 'blur(2px)' });
  const vig = document.querySelector('.vignette');
  if (vig) vig.parentNode.insertBefore(c, vig); else document.body.appendChild(c);
  const rnd = seeded(91);
  const snow = Array.from({ length: 70 }, () => ({ x: rnd() * LW, y: rnd() * LH, r: 0.35 + rnd() * 0.9, v: 2 + rnd() * 5, ph: rnd() * 100 }));
  S.light = { c, g: c.getContext('2d'), img: c.getContext('2d').createImageData(LW, LH), snow };
}
function drawLight(t) {
  if (MOTION.theme === 'savanna') return drawSavanna(t);
  const L = S.light, g = L.g, d = L.img.data;
  // caustic web: bright where |noise| is near zero, strongest near the surface (top), fading with depth
  for (let y = 0; y < LH; y++) {
    const depth = 1 - y / LH, fall = Math.pow(depth, 2.6) * 0.9;
    for (let x = 0; x < LW; x++) {
      const n1 = Math.abs(noise3(x * 0.016, y * 0.026, t * 0.28)), n2 = Math.abs(noise3(x * 0.03 + 40, y * 0.045, t * 0.38));
      const v = (Math.pow(1 - n1, 16) * 0.8 + Math.pow(1 - n2, 22) * 0.4) * fall;
      const i = (y * LW + x) * 4;
      d[i] = 70 * v; d[i + 1] = 190 * v; d[i + 2] = 200 * v; d[i + 3] = 255;
    }
  }
  g.putImageData(L.img, 0, 0);
  // swaying light shafts from the surface
  g.globalCompositeOperation = 'lighter';
  for (let k = 0; k < 4; k++) {
    const x0 = LW * (0.15 + k * 0.24) + noise2(k * 3.1, t * 0.12) * 30, sw = 10 + k % 2 * 8, lean = 40 + noise2(k + 20, t * 0.08) * 20;
    const gr = g.createLinearGradient(0, 0, 0, LH);
    const a = 0.10 + 0.06 * (0.5 + 0.5 * noise2(k + 50, t * 0.3));
    gr.addColorStop(0, `rgba(140,230,235,${a})`); gr.addColorStop(1, 'rgba(140,230,235,0)');
    g.fillStyle = gr; g.beginPath();
    g.moveTo(x0 - sw, 0); g.lineTo(x0 + sw, 0); g.lineTo(x0 + sw * 2.4 + lean, LH); g.lineTo(x0 - sw * 1.4 + lean, LH); g.closePath(); g.fill();
  }
  // marine snow drifting down and sideways
  g.fillStyle = 'rgba(210,245,248,0.55)';
  for (const p of L.snow) {
    const y = (p.y + t * p.v) % LH, x = (p.x + noise2(p.ph, t * 0.2) * 8 + LW) % LW;
    g.beginPath(); g.arc(x, y, p.r, 0, Math.PI * 2); g.fill();
  }
  g.globalCompositeOperation = 'source-over';
}

// ---------- savanna night: moon haze, drifting dust, fireflies, grass swaying along the bottom ----------
function drawSavanna(t) {
  const L = S.light, g = L.g;
  g.clearRect(0, 0, LW, LH);
  // slow moving haze (warm-cool night air), brightest high in the frame
  const d = L.img.data;
  for (let y = 0; y < LH; y += 1) for (let x = 0; x < LW; x += 1) {
    const n = 0.5 + 0.5 * noise3(x * 0.012, y * 0.02, t * 0.07);
    const v = Math.pow(n, 3) * (0.25 + 0.75 * Math.pow(1 - y / LH, 1.5)) * 0.55;
    const i = (y * LW + x) * 4; d[i] = 120 * v; d[i + 1] = 150 * v; d[i + 2] = 160 * v; d[i + 3] = 255;
  }
  g.putImageData(L.img, 0, 0);
  g.globalCompositeOperation = 'lighter';
  // dust motes drifting sideways on the night wind
  for (const p of L.snow) {
    const x = (p.x + t * p.v * 1.6 + noise2(p.ph, t * 0.15) * 10 + LW * 4) % LW, y = (p.y + noise2(p.ph + 7, t * 0.12) * 12 + LH) % LH;
    g.fillStyle = `rgba(230,215,180,${0.25 + 0.2 * (0.5 + 0.5 * Math.sin(t * 1.3 + p.ph))})`;
    g.beginPath(); g.arc(x, y, p.r * 0.8, 0, Math.PI * 2); g.fill();
  }
  // a few fireflies blinking low over the grass
  for (let k = 0; k < 7; k++) {
    const blink = Math.max(0, Math.sin(t * 1.7 + k * 2.3)) ** 6;
    if (blink < 0.02) continue;
    const x = (LW * ((k * 0.137 + 0.08) % 1) + noise2(k, t * 0.2) * 18 + LW) % LW, y = LH * 0.78 + noise2(k + 30, t * 0.25) * 10;
    const gr = g.createRadialGradient(x, y, 0, x, y, 4);
    gr.addColorStop(0, `rgba(255,220,130,${0.9 * blink})`); gr.addColorStop(1, 'rgba(255,220,130,0)');
    g.fillStyle = gr; g.beginPath(); g.arc(x, y, 4, 0, Math.PI * 2); g.fill();
  }
  g.globalCompositeOperation = 'source-over';
}
