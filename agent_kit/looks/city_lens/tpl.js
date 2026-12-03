// city_lens scene templates: each scene file is one line, T.go({tpl: 'sat', ...}); words hook with K.when.
// The video gives its own places with T.setData({PL, RINGS, LINES, RES, STACK, CLOSE}). Kinds (mix them, never the same twice in a row):
// sat (satellite map), tilt (satellite tilted in 3D, the orbit view), night (navy line map), foot (labels over footage),
// framed (an archive photo on paper), num (always on a map, photo or icon row), title (always over a map), card (document), bars, chart (line chart), vs,
// compare (two panels), timeline, list, cycle (feedback loop), table, icons, lanes (freeway from above), stack3d (exploded
// cause stack), city3d (3D block city), lot, cross (ground cut-away), sub.
import * as K from '/agent_kit/lib/kit.js';
import * as C from '/agent_kit/looks/city_lens/city.js';
import { P } from '/agent_kit/looks/city_lens/palette.js';
import { makeCity } from '/agent_kit/looks/city_lens/city3d.js';

let SRC = 'Imagery: Esri, Maxar, Earthstar Geographics';
let PL = {}, RINGS = {}, LINES = {}, RES = {}, STACK = [], CLOSE = {}, CITY = '', CITY_LINE = '';
/** The video's own places: PL {name: [lon, lat]}, RINGS/LINES/RES {key: [[lon, lat], ...]}, STACK [{label, color}],
 *  CLOSE {place: satellite name} (a close-up satellite to use when a tilted map focuses on that place). */
export function setData(d) { ({ PL = PL, RINGS = RINGS, LINES = LINES, RES = RES, STACK = STACK, CLOSE = CLOSE } = d); if (d.SRC) SRC = d.SRC; if (d.CITY) CITY = d.CITY; if (d.CITY_LINE) CITY_LINE = d.CITY_LINE; }
let DUR = 5;
const W = (w, f) => Math.min(w ? K.when(w, f) : f, Math.max(0.3, DUR - 0.9));   // a reveal never misses its scene
const big = (v, unit, k, o = {}) => C.bigNumber(v, unit, k, o);
const ICONS = { house: 'M-34 26 H34 V-12 L0 -38 L-34 -12 Z', car: 'M-38 14 H38 V-4 L24 -22 H-24 L-38 -4 Z', city: 'M-34 30 V-10 H-14 V-34 H8 V-20 H34 V30 Z', person: 'M-14 34 V0 H14 V34 M0 -10 a14 14 0 1 0 0.1 0', dollar: 'M-30 -30 H30 V30 H-30 Z M0 -22 V22', tree: 'M0 -36 L28 10 H-28 Z M-5 10 H5 V34 H-5 Z', light: 'M0 -38 a22 22 0 0 1 14 40 V14 H-14 V2 a22 22 0 0 1 14 -40 Z M-10 22 H10 V32 H-10 Z', water: 'M0 -36 C18 -8 28 6 28 16 A28 28 0 0 1 -28 16 C-28 6 -18 -8 0 -36 Z' };
const ROAD = (l) => /^(i\d|road|hwy|fwy|bridge)/.test(l);
const nightOr = (bg) => (bg === 'paper' ? C.paperGround() : bg === 'none' ? '' : C.nightGround());
const ink = (bg) => (bg === 'paper' ? P.ink : '#fff');
const cache = {};
const proj = async (m) => (cache[m] = cache[m] || (await (await fetch(`/@scene/${m}_sat.json`)).json()));

/** Add the video's own scene kinds (drawn for its narration) next to the ready ones: register('gauge', {setup?, draw}). */
export function register(name, def) { TPL[name] = def; }
export const helpers = () => ({ W, big, nightOr, ink, proj, SRC, PL, RINGS, LINES, RES, STACK });

export async function go(a) {
  const D = a.dur || 5;
  DUR = D;
  const tpl = TPL[a.tpl];
  const st = tpl.setup ? await tpl.setup(a) : {};
  window.renderAt = async (t) => {
    const r = tpl.draw(t, a, st, D) || {};
    s.innerHTML = C.defs() + (r.s || '');
    tags.innerHTML = C.defs() + (r.tags || '');
    h.innerHTML !== undefined && r.h !== undefined && (h.innerHTML = r.h);
    cam.style.transformOrigin = r.origin || '50% 50%';
    // every beat word (a spoken word every ~1.5 s) gives the frame a small punch, so the picture moves with the voice
    const bt = (a.beats || []).map((w) => K.when(String(w).toLowerCase(), -1)).filter((x) => x >= 0);
    const pu = bt.reduce((m, b) => m * (t >= b ? K.punch(t, b, 0.018) : 1), 1);
    cam.style.transform = (r.cam && r.cam !== 'none' ? r.cam : r.cam === 'none' ? '' : K.drift(t, D, { zoom: 0.05, x: -12, y: -5 })) + ` scale(${pu})`;
  };
}

const TPL = {
  // satellite map: pins, rings, lines, zones, a number, the stack
  sat: {
    async setup(a) {
      const pj = await proj(a.map || 'metro');
      const pt = (n) => (Array.isArray(n) ? C.lonlat(pj, n[0], n[1]) : C.lonlat(pj, ...PL[n]));
      return { pj, pt };
    },
    draw(t, a, { pj, pt }, D) {
      let g = C.sat(a.map || 'metro', { lit: a.lit });
      (a.zones || []).forEach((z, i) => { g += C.zone(C.geoSmooth(pj, RES[z] || z, true), K.prog(t, W(a.zw, 0.4) + i * 0.4, 0.6), { c: a.zc || P.blue, op: 0.55 }); });
      (a.lines || []).forEach((l, i) => { const c = ROAD(l) ? P.red : P.blue;
        g += ROAD(l) ? C.glowLine(C.geoSmooth(pj, LINES[l]), K.prog(t, W(a.lw, 0.3) + i * 0.3, 1.2), { c, w: 9 }) : C.river(C.geoSmooth(pj, LINES[l]), K.prog(t, W(a.lw, 0.3) + i * 0.3, 1.4, K.linear), { w: 10, c }); });
      (a.rings || []).forEach((r, i) => { g += C.glowLoop(C.geoSmooth(pj, RINGS[r], true), K.prog(t, W(a.rw && a.rw[i], 0.3 + i * 0.9), 1.1), { c: r === 'bw8' ? P.yellow : P.orange, w: r === 'gp' ? 9 : 6 }); });
      (a.dots ? [a.dots] : []).forEach(([n, r, cnt, col]) => { const [x, y] = pt(n); g += C.dots(C.scatter(x, y, r, r * 0.7, cnt, 3), K.prog(t, W(a.dw, 0.6), 1.6, K.linear), { c: col === 'g' ? P.green : col === 'o' ? P.orange : P.red, size: 14 }); });
      (a.pins || []).forEach((n, i) => { const [x, y] = pt(n); const at = W(String(Array.isArray(n) ? '' : n).split(' ')[0].toLowerCase(), 0.5 + i * 0.6);
        g += C.hotspot(x, y, 26, K.prog(t, at, 0.4), { c: a.pc || P.orange }) + C.pin(x, y, Array.isArray(n) ? a.pinNames[i] : n, K.prog(t, at, 0.4), { side: x > 1500 ? 'left' : 'right' }); });
      if (a.ring) { const [x, y] = pt(a.ring); g += C.ring(x, y, 120, K.prog(t, W(a.ringw, 1), 0.6)); }
      let tg = C.sourceLine(SRC);
      if (a.title) tg += C.text(96, 150, a.title, { size: 60, font: 'CL Serif', italic: true, color: '#fff', op: K.prog(t, 0.1, 0.5) });
      if (a.chip) tg += C.chip(96, a.title ? 180 : 110, a.chip, { bg: P.orange, fg: P.chip, size: 30, k: K.prog(t, W(a.cw, 0.8), 0.4) });
      if (a.num) tg += big(a.num[0], a.num[1], K.prog(t, W(a.nw, 1), 0.5), { chipText: a.num[2] || '', y: a.ny || 200 });
      if (a.stack) tg += C.layerStack(STACK, a.stack - 1 + K.prog(t, W(a.sw, 0.5), 0.5), { y: a.num ? 400 : 120 });
      const f = a.focus ? pt(a.focus) : [960, 540];
      const z0 = a.z0 || 1.0, z1 = a.z1 || 1.1;
      return { s: g, tags: tg, origin: `${f[0]}px ${f[1]}px`, cam: `scale(${z0 + (z1 - z0) * K.easeInOutSine(K.clamp(t / D))})` };
    },
  },
  // labels over footage (an overlay page)
  foot: {
    draw(t, a) {
      let tg = '';
      if (a.dim) tg += `<rect width="1920" height="1080" fill="#000" opacity="${0.35 * K.prog(t, 0, 0.8)}"/>`;
      if (a.year) tg += C.yearTag(a.year, a.label || '', a.line || CITY_LINE || CITY, K.prog(t, W(a.lw, 0.3), 0.5), { x: 96, y: 800 });
      else if (a.label) tg += C.text(96, 900, a.label, { size: 74, font: 'CL Serif', italic: true, color: '#fff', op: K.prog(t, W(a.lw, 0.3), 0.5) });
      if (a.chip) tg += C.chip(100, a.year ? 930 : 930, a.chip, { bg: a.cbg === 'red' ? P.red : a.cbg === 'green' ? P.green : P.orange, fg: a.cbg === 'red' ? '#fff' : P.chip, size: 30, k: K.prog(t, W(a.cw, 1.0), 0.3) });
      (a.chips || []).forEach((c, i) => { tg += C.chip(96, 110 + i * 62, c, { size: 30, k: K.prog(t, W(a.cws && a.cws[i], 0.6 + i * 0.7), 0.3) }); });
      if (a.num) tg += big(a.num[0], a.num[1], K.prog(t, W(a.nw, 0.6), 0.4), { chipText: a.num[2] || '', size: 130 });
      if (a.center) tg += C.text(960, 560, a.center, { size: 84, font: 'CL Serif', italic: true, color: '#fff', anchor: 'middle', op: K.prog(t, W(a.lw, 0.4), 0.5) });
      return { tags: tg };
    },
  },
  // a big number (counts up) with its chip and an optional comparison line
  num: {
    draw(t, a, _s, D) {
      const at = W(a.w, 0.4), t0 = Math.min(0.15, at - 0.2), n = a.to !== undefined ? K.countUp(t, t0, Math.max(0.6, at - t0), a.from || 0, a.to, a.dec || 0) : a.v;   // on screen at once, counting up to land on its word
      const txt = (a.pre || '') + (typeof n === 'number' ? n.toLocaleString('en-US', { maximumFractionDigits: a.dec || 0, minimumFractionDigits: a.dec || 0 }) : n);
      // the number always sits on a PICTURE of what it counts: a map of the place (map), a photo or still of the thing
      // (img), or a row of icons (icon + n); a bare number on empty ground says nothing and check_plan rejects it
      const pic = !!(a.map || a.img);
      let g = a.map ? C.sat(a.map).replace('style="filter:', 'style="filter:blur(3px) ') + `<rect width="1920" height="1080" fill="#0d0f14" opacity=".55"/>`
        : a.img ? `<rect width="1920" height="1080" fill="#0d0f14"/>` : nightOr(a.bg);
      const hb = a.img ? `<div class="abs" style="left:0;top:0;width:1920px;height:1080px;overflow:hidden"><img src="${a.img}" style="width:1920px;height:1080px;object-fit:cover;transform:scale(${1.04 + 0.08 * K.clamp(t / D)});filter:brightness(.5) saturate(.9)"></div>` : '';
      if (a.title) g += C.title(a.title, K.prog(t, 0, 0.5), { color: pic ? '#fff' : ink(a.bg) });
      if (a.icon && a.n) { const per = Math.min(a.n, a.per || 10), gap = 110; g += C.iconRow(960 - ((per - 1) * gap) / 2, 760, a.n, K.prog(t, t0, Math.max(0.6, at - t0), K.linear), { per, gap, hi: a.hi || [], icon: ICONS[a.icon] || ICONS.house, c: pic ? '#fff' : ink(a.bg) }); }
      // long values ("Tens of thousands") shrink to one line inside the frame instead of running off it
      const len = String(txt).length + String(a.unit || '').length * 0.7, fs = Math.min(230, Math.floor(1700 / (len * 0.58)));
      const h = hb + `<div class="abs big" style="left:0;width:1920px;text-align:center;top:${330 + (230 - fs) * 0.6}px;font-size:${fs}px;white-space:nowrap;opacity:${K.prog(t, t0, 0.3)};transform:${t < at - 0.2 ? 'scale(1)' : K.slam(t, at - 0.2, 1.6)};transform-origin:center">${txt}<span class="unit">${a.unit || ''}</span></div>` +
        `<div class="abs" style="left:0;width:1920px;text-align:center;top:640px;opacity:${K.prog(t, at + 0.5, 0.4)}"><span class="chip" style="font-size:34px">${a.chip || ''}</span></div>` +
        (a.sub ? `<div class="abs place" style="left:0;width:1920px;text-align:center;top:${a.icon ? 900 : 760}px;font-size:56px;color:${pic ? '#fff' : ink(a.bg)};opacity:${K.prog(t, W(a.sw, at + 1.2), 0.5)}">${a.sub}</div>` : '');
      return { s: g, h, cam: `${K.drift(t, D, { zoom: 0.04, x: 0, y: -6 })} scale(${K.punch(t, at)})` };
    },
  },
  // a line of big serif text (a question or a key phrase), one word highlighted
  title: {
    draw(t, a, _s, D) {
      const hw = a.hl ? W(a.hl.split(' ')[0].toLowerCase(), 1.2) : 99;
      const txt = a.hl ? a.text.replace(a.hl, `<span class="hl" style="--hl:${K.highlight(t, hw)}%;color:${t > hw ? P.chip : 'inherit'}">${a.hl}</span>`) : a.text;
      const h = `<div class="abs title" style="left:140px;width:1640px;top:${a.top || 340}px;font-size:${a.size || 96}px;color:${a.red ? P.red : a.map ? '#fff' : ink(a.bg)};opacity:${K.prog(t, 0.1, 0.5)};transform:translateY(${(1 - K.prog(t, 0.1, 0.5)) * 30}px)">${txt}</div>` +
        (a.kicker ? `<div class="abs kicker" style="left:144px;top:${(a.top || 340) - 60}px;opacity:${K.prog(t, 0, 0.4)}">${a.kicker}</div>` : '') +
        (a.chip ? `<div class="abs" style="left:144px;top:${(a.top || 340) + (a.size || 96) * 2.6}px;opacity:${K.prog(t, W(a.cw, 1.6), 0.4)}"><span class="chip orange">${a.chip}</span></div>` : '');
      const g = a.map ? C.sat(a.map).replace('style="filter:', 'style="filter:blur(6px) ') + `<rect width="1920" height="1080" fill="#0d0f14" opacity=".62"/>` : nightOr(a.bg);
      const tg = a.map ? C.sourceLine(SRC) + (a.stack ? C.layerStack(STACK, a.stack, {}) : '') : '';
      return { s: g, h, tags: tg, cam: `${K.drift(t, D, { zoom: 0.06, x: -14, y: -6 })} scale(${K.punch(t, hw)})` };
    },
  },
  // a document card (deed, ordinance, newspaper, law) with a highlighted line
  card: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + C.title(a.title || '', K.prog(t, 0, 0.5));
      g += C.docCard(a.x || 520, 230, 880, 700, { head: a.head, date: a.date, heading: a.heading, quote: a.quote, hl: K.prog(t, W(a.hw, 1.6), 0.7), lines: 14 }, K.prog(t, 0.2, 0.7));
      if (a.stamp) { const k = K.prog(t, W(a.sw, D * 0.6), 0.3); g += k > 0 ? `<g transform="translate(1250 760) rotate(-10) scale(${t < W(a.sw, D * 0.6) + 0.3 ? 1.6 - 0.6 * k : 1})" opacity="${k}"><rect x="-190" y="-60" width="380" height="120" fill="none" stroke="${P.red}" stroke-width="10"/>${C.text(0, 30, a.stamp, { size: 72, color: P.red, anchor: 'middle', weight: 800 })}</g>` : ''; }
      return { s: g };
    },
  },
  // horizontal bars (prices, permits, lanes)
  bars: {
    draw(t, a) {
      let g = C.paperGround() + C.title(a.title, K.prog(t, 0, 0.5));
      g += C.bars(560, 330, 1080, a.items.map(([label, value, c]) => ({ label, value, color: c === 'g' ? P.green : c === 'r' ? P.red : c === 'o' ? P.orange : P.mute })), K.prog(t, W(a.w, 0.4), 2.0, K.linear), { barH: 66, gap: 52 });
      if (a.chip) g += C.chip(560, 880, a.chip, { bg: P.green, fg: P.chip, size: 30, k: K.prog(t, W(a.cw, 2.4), 0.4) });
      if (a.note) g += C.sourceLine(a.note, { color: P.ink });
      return { s: g };
    },
  },
  // rows of cities with a check or a cross (zoning or not, mountains, ocean...)
  vs: {
    draw(t, a) {
      let g = C.nightGround() + C.text(160, 170, a.title, { size: 56, font: 'CL Serif', italic: true, color: '#fff', op: K.prog(t, 0, 0.4) });
      a.rows.forEach(([name, ok, note], i) => {
        const y = 280 + i * 90, at = W(name.split(' ')[0].toLowerCase(), 0.3 + i * 0.35), k = K.prog(t, at, 0.4), hou = name === (a.hiName || CITY);
        if (hou) g += `<rect x="140" y="${y - 52}" width="${1640 * k}" height="74" fill="${P.orange}" opacity=".2"/>`;
        g += C.text(180, y, name, { size: 44, color: hou ? P.orange : '#fff', op: k, weight: hou ? 800 : 600 });
        g += ok ? `<path d="M1300 ${y - 16} l16 18 l32 -36" fill="none" stroke="${P.green}" stroke-width="7" stroke-linecap="round" opacity="${k}"/>`
          : C.pop(`<path d="M1294 ${y - 30} l40 40 M1334 ${y - 30} l-40 40" stroke="${P.red}" stroke-width="8" stroke-linecap="round"/>`, k, 1314, y - 10);
        if (note) g += C.text(1380, y, note, { size: 28, color: '#fff', op: 0.7 * k });
      });
      return { s: g };
    },
  },
  // a timeline of years; each pops on its spoken year
  timeline: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + C.title(a.title, K.prog(t, 0, 0.5));
      const n = a.marks.length, x0 = 200, x1 = 1720;
      g += `<rect x="${x0}" y="600" width="${(x1 - x0) * K.prog(t, 0.2, D * 0.8, K.linear)}" height="4" fill="${P.ink}"/>`;
      a.marks.forEach(([yr, label, bad], i) => {
        const x = x0 + (n === 1 ? (x1 - x0) / 2 : (i * (x1 - x0)) / (n - 1)), k = K.prog(t, W(String(yr), 0.5 + i * 0.8), 0.4);
        g += C.pop(`<circle cx="${x}" cy="602" r="18" fill="${bad ? P.red : P.orange}"/>`, k, x, 602);
        g += C.fade(C.text(x, 540, yr, { size: 64, font: 'CL Serif', weight: 700, color: P.ink, anchor: 'middle' }) + C.text(x, 680, label, { size: 28, color: bad ? P.red : P.ink, anchor: 'middle', weight: 800 }), k);
      });
      return { s: g };
    },
  },
  // a list of short chips arriving on their words (on paper, night, or over a satellite map)
  list: {
    async setup(a) { return a.map ? { pj: await proj(a.map) } : {}; },
    draw(t, a, _s, D) {
      let g = a.map ? C.sat(a.map) : nightOr(a.bg);
      if (a.title) g += C.text(140, 220, a.title, { size: 70, font: 'CL Serif', italic: true, color: a.map ? '#fff' : ink(a.bg), op: K.prog(t, 0, 0.5) });
      a.items.forEach((it, i) => {
        const [label, word] = Array.isArray(it) ? it : [it, it.split(' ')[0].toLowerCase()];
        const k = K.prog(t, W(word, 0.6 + i * 0.8), 0.35);
        g += C.chip(140, 320 + i * 112, label, { size: 52, bg: i === (a.hi ?? -1) ? P.orange : a.bg === 'paper' ? P.chip : P.chip, fg: i === (a.hi ?? -1) ? P.chip : '#fff', k });
      });
      return { s: g, tags: a.map ? C.sourceLine(SRC) : '' };
    },
  },
  // the 3D block city: rise, a red corridor (freeway), a green lid, rings, buildings gone
  city3d: {
    async setup(a) {
      h.innerHTML = '<canvas id="c3" width="1920" height="1080"></canvas>';
      return { C3: await makeCity(document.getElementById('c3'), { seed: a.seed || 4, blocks: a.blocks || 14, towers: a.towers || [[0, 0, 8], [-6, 2, 6], [5, -4, 6.5], [7, 5, 5]] }) };
    },
    draw(t, a, { C3 }, D) {
      const kk = K.prog(t, Math.min(W(a.w, 0.5), 0.3), 1.6);   // the city rises at once; never a black frame waiting for a word
      const ring = (r) => Array.from({ length: 24 }, (_, i) => [Math.cos(i / 24 * Math.PI * 2) * r, Math.sin(i / 24 * Math.PI * 2) * r * 0.9]);
      const cor = [];
      if (a.v === 'freeway' || a.v === 'wide') cor.push({ pts: [[-16, 3], [-4, 2], [4, 1.4], [16, -1]], width: a.v === 'wide' ? 3.4 : 1.6, color: 0xd9352e, height: 0.3, k: kk });
      if (a.v === 'rings') [3, 7, 12].forEach((r, i) => cor.push({ pts: [...ring(r), ring(r)[0]], width: 0.3, color: i === 1 ? 0xf3d34a : 0xf2a33a, height: 0.1, k: K.prog(t, 0.3 + i * 0.8, 1), clear: false }));
      C3.render({ cam: { yaw: -30 + 5 * t, pitch: 52 - 1.5 * t, dist: (a.dist || 26) - 0.6 * t }, rise: a.v === 'rise' ? kk : 1, corridor: cor,
        gone: a.v === 'gone' ? (x, z) => (Math.hypot(x - 2, z + 1) < 5 ? kk : 0) : null });
      let tg = '';
      if (a.label) tg += C.text(96, 150, a.label, { size: 60, font: 'CL Serif', italic: true, color: '#fff', op: K.prog(t, 0.1, 0.5) });
      if (a.chip) tg += C.chip(96, 190, a.chip, { bg: P.orange, fg: P.chip, size: 30, k: K.prog(t, W(a.cw, 1.2), 0.4) });
      return { tags: tg, cam: 'none' };
    },
  },
  // a lot: one house on 5,000 sq ft, then split into three townhomes on 1,400
  lot: {
    draw(t, a, _s, D) {
      const k = a.v === 'split' ? K.prog(t, W(a.w, 1.2), 1.0, K.easeInOutCubic) : 0;
      let g = C.paperGround() + C.title(a.title || 'One lot, inside the Loop', K.prog(t, 0, 0.5));
      g += C.zone('M560 260 H1360 V960 H560 Z', 1, { c: P.green, op: 0.18 }) + C.draw('M560 260 H1360 V960 H560 Z', K.prog(t, 0.1, 0.6), { c: P.ink, w: 5 });
      const house = (x, y, w, hh, op = 1) => `<g opacity="${op}"><rect x="${x}" y="${y}" width="${w}" height="${hh}" fill="${P.card}" stroke="${P.ink}" stroke-width="4"/><path d="M${x - 14} ${y + 4} L${x + w / 2} ${y - w * 0.42} L${x + w + 14} ${y + 4} Z" fill="${P.card}" stroke="${P.ink}" stroke-width="4" stroke-linejoin="round"/></g>`;
      if (k < 1) g += C.pop(house(840, 560, 240, 170), K.prog(t, 0.3, 0.5) * (1 - k), 960, 640);
      if (k > 0) { for (let i = 0; i < 3; i++) g += C.pop(house(620 + i * 250, 420, 190, 420), K.prog(t, W(a.w, 1.2) + 0.5 + i * 0.25, 0.5), 715 + i * 250, 840); g += C.draw('M823 260 V960 M1096 260 V960', k, { c: P.red, w: 4, dash: '14 10' }); }
      const sq = Math.round(5000 - 3600 * k);
      const hh = `<div class="abs big" style="right:96px;top:110px;font-size:120px;color:${k > 0.5 ? P.green : P.orange}">${sq.toLocaleString('en-US')}<span class="unit">sq ft</span></div>
        <div class="abs" style="right:96px;top:260px"><span class="chip">${k > 0.5 ? 'minimum lot after 1998' : 'minimum lot before 1998'}</span></div>`;
      return { s: g, h: hh };
    },
  },
  // ground cut-away: clay, bayou, prairie that soaks or pavement that sheds; water rising
  cross: {
    draw(t, a, _s, D) {
      const kw = K.prog(t, W(a.w, 1), D * 0.6);
      let g = `<rect width="1920" height="1080" fill="${P.night}"/>`;
      g += `<rect x="0" y="620" width="1920" height="460" fill="#6b5a44"/><rect x="0" y="620" width="1920" height="40" fill="${a.v === 'paved' ? '#55595c' : '#5c7a3a'}"/>`;
      g += `<path d="M760 620 Q960 780 1160 620 Z" fill="${P.blue}" opacity=".9"/>`;
      if (a.v === 'paved') for (let i = 0; i < 14; i++) g += `<rect x="${60 + i * 130}" y="${560 + (i % 3) * 6}" width="${90}" height="${60 - (i % 3) * 6}" fill="#9aa0a6"/>`;
      else for (let i = 0; i < 60; i++) g += `<path d="M${20 + i * 32} 620 l6 -${30 + (i * 7) % 26}" stroke="#7da04a" stroke-width="5"/>`;
      const rain = a.rain ? K.prog(t, 0.2, 0.6) : 0;
      for (let i = 0; i < 90 * rain; i++) { const x = (i * 211) % 1920, y = ((i * 97 + t * 900) % 560); g += `<path d="M${x} ${y} l-6 26" stroke="#9cc3ff" stroke-width="3" opacity=".6"/>`; }
      if (a.v === 'paved') g += `<rect x="0" y="${620 - 140 * kw}" width="1920" height="${140 * kw}" fill="${P.blue}" opacity=".55"/>`;
      else for (let i = 0; i < 30; i++) g += `<circle cx="${(i * 137) % 1900}" cy="${660 + ((i * 53 + t * 80) % 380)}" r="6" fill="${P.blue}" opacity="${0.6 * kw}"/>`;
      g += C.placeLabel(1200, 760, a.label || 'Bayou', K.prog(t, 0.4, 0.5), { size: 44 });
      g += C.chip(96, 110, a.chip || '', { bg: a.v === 'paved' ? P.red : P.green, fg: a.v === 'paved' ? '#fff' : P.chip, size: 32, k: a.chip ? K.prog(t, W(a.cw, 0.8), 0.4) : 0 });
      return { s: g };
    },
  },
  // the subscribe ask: a channel card with a button and a bell
  sub: {
    draw(t, a, _s, D) {
      const kb = K.prog(t, W('subscribe', 1.5), 0.4), kl = K.prog(t, W('bell', 2.5), 0.4);
      let g = C.nightGround();
      const h = `<div class="abs card" style="left:560px;top:330px;width:720px;height:300px;transform:translateY(${(1 - K.prog(t, 0.1, 0.5)) * 40}px);opacity:${K.prog(t, 0.1, 0.5)}">
        <div class="title" style="font-size:64px">American cities, explained</div><div class="small" style="margin-top:12px">maps · planning · infrastructure</div>
        <div style="margin-top:40px;display:flex;gap:24px;align-items:center"><span style="background:${kb > 0.5 ? P.mute : P.red};color:#fff;font-weight:800;font-size:34px;padding:16px 36px;transform:scale(${K.punch(t, W('subscribe', 1.5), 0.12)});display:inline-block">${kb > 0.5 ? 'SUBSCRIBED' : 'SUBSCRIBE'}</span>
        <span style="font-size:60px;transform:rotate(${Math.sin(t * 20) * 18 * (kl > 0 && kl < 1 ? 1 : 0)}deg);display:inline-block;opacity:${0.4 + 0.6 * kl}">\u{1F514}</span></div></div>`;
      return { s: g, h };
    },
  },

  // the satellite tilted in 3D (the orbit view): the plane leans back, the loop glows on it, hotspots and pins pop,
  // labels stay flat on screen, the cause stack top right
  tilt: {
    async setup(a) {
      const m = a.map || (a.focus && CLOSE[a.focus]) || 'metro';
      const pj = await proj(m);
      const pt = (n) => (Array.isArray(n) ? C.lonlat(pj, n[0], n[1]) : PL[n] ? C.lonlat(pj, ...PL[n]) : [960, 540]);
      return { m, pj, pt };
    },
    draw(t, a, { m, pj, pt }, D) {
      const e = K.easeInOutSine(K.clamp(t / D));
      let th = (a.th0 ?? 38) + ((a.th1 ?? 54) - (a.th0 ?? 38)) * e; const yaw = (a.yaw0 ?? -8) + ((a.yaw1 ?? 6) - (a.yaw0 ?? -8)) * e;
      let sc = (a.s0 ?? 1.55) + ((a.s1 ?? 1.75) - (a.s0 ?? 1.55)) * e; const PERS = 1500;
      const f0 = a.focus ? pt(a.focus) : [960, 540];   // kept near the middle so the tilted plane never shows its edge
      const f = [K.clamp((f0[0] - 640) / 640) * 640 + 640, K.clamp((f0[1] - 400) / 280) * 280 + 400];
      let g = C.defs() + C.sat(m, { lit: a.lit });
      (a.zones || []).forEach((z, i) => { g += C.zone(C.geoSmooth(pj, RES[z] || z, true), K.prog(t, W(a.zw, 0.4) + i * 0.4, 0.6), { c: a.zc || P.blue, op: 0.55 }); });
      (a.rings || []).forEach((r, i) => { g += C.glowLoop(C.geoSmooth(pj, RINGS[r], true), K.prog(t, W(a.rw && a.rw[i], 0.2 + i * 0.7), 1.0), { c: r === 'bw8' ? P.yellow : P.orange, w: 7 }); });
      (a.lines || []).forEach((l, i) => { g += C.glowLine(C.geoSmooth(pj, LINES[l]), K.prog(t, W(a.lw, 0.3) + i * 0.3, 1.2), { c: ROAD(l) ? P.red : P.blue, w: 9 }); });
      if (a.loop) { const [x, y] = pt(a.loop); g += C.glowLoop(C.blob(x, y, a.lr || 150, (a.lr || 150) * 0.75, 3), K.prog(t, W(a.loopw, 0.3), 1.0), { c: P.orange, w: 7 }); }
      if (a.dots) { const [n, r, cnt, col] = a.dots; const [x, y] = pt(n); g += C.dots(C.scatter(x, y, r, r * 0.7, cnt, 5), K.prog(t, W(a.dw, 0.8), 1.4, K.linear), { c: col === 'g' ? P.green : col === 'o' ? P.orange : P.red, size: 16 }); }
      (a.pins || []).forEach((n, i) => { const [x, y] = pt(n); g += C.hotspot(x, y, 30, K.prog(t, W(String(n).split(' ')[0].toLowerCase(), 0.5 + i * 0.6), 0.4), { c: P.orange }); });
      const T = (x, y) => {   // plane px -> screen px (same math as the CSS transform below)
        const ox = 960, oy = 540; let dx = (x - f[0]) * sc, dy = (y - f[1]) * sc;
        const c = Math.cos(yaw * Math.PI / 180), s_ = Math.sin(yaw * Math.PI / 180); [dx, dy] = [dx * c - dy * s_, dx * s_ + dy * c];
        const r = th * Math.PI / 180, z = dy * Math.sin(r), k = PERS / (PERS - z);
        return [ox + dx * k, oy + 80 + dy * Math.cos(r) * k];
      };
      // the tilted plane must cover the whole frame: a leaning-back map whose far edge drops below the top of the
      // screen leaves an empty dark band. Lean back less first (down to 14 deg), then zoom in a little (at most 1.5x,
      // more blurs the picture and loses the pins)
      const covers = () => { const [a0, b0, c0, d0] = [T(0, 0), T(1920, 0), T(0, 1080), T(1920, 1080)];
        return a0[1] <= -10 && b0[1] <= -10 && c0[1] >= 1090 && d0[1] >= 1090 && a0[0] <= -10 && c0[0] <= -10 && b0[0] >= 1930 && d0[0] >= 1930; };
      const sc0 = sc;
      if (!covers()) {   // continuous search (bisection), so the camera never steps from frame to frame
        const thMax = th; th = 14;
        if (covers()) { let lo = 14, hi = thMax; for (let n = 0; n < 18; n++) { th = (lo + hi) / 2; if (covers()) lo = th; else hi = th; } th = lo; }
        else { let lo = sc0, hi = sc0 * 1.5; sc = hi; if (covers()) { for (let n = 0; n < 18; n++) { sc = (lo + hi) / 2; if (covers()) hi = sc; else lo = sc; } sc = hi; } }
      }
      const hh = `<div class="abs" style="left:0;top:0;width:1920px;height:1080px;overflow:hidden;background:${P.sat};perspective:${PERS}px;perspective-origin:960px 620px">
        <svg width="1920" height="1080" viewBox="0 0 1920 1080" style="position:absolute;left:0;top:0;transform-origin:${f[0]}px ${f[1]}px;transform:translate(${960 - f[0]}px, ${620 - f[1]}px) rotateX(${th}deg) rotateZ(${yaw}deg) scale(${sc})">${g}</svg>
        <div class="abs" style="left:0;top:0;width:1920px;height:300px;background:linear-gradient(#0d0f14,rgba(13,15,20,0))"></div></div>`;
      let tg = C.sourceLine(SRC);
      (a.pins || []).forEach((n, i) => { const [x, y] = T(...pt(n)); if (x < 60 || x > 1860 || y < 200 || y > 1040) return; tg += C.pin(x, y, n, K.prog(t, W(String(n).split(' ')[0].toLowerCase(), 0.5 + i * 0.6), 0.4), { side: x > 1450 ? 'left' : 'right' }); });
      if (a.title) tg += C.text(96, 130, a.title, { size: 58, font: 'CL Serif', italic: true, color: '#fff', op: K.prog(t, 0.1, 0.5) });
      if (a.chip) tg += C.chip(96, a.title ? 165 : 110, a.chip, { bg: P.orange, fg: P.chip, size: 30, k: K.prog(t, W(a.cw, 0.9), 0.4) });
      if (a.num) tg += big(a.num[0], a.num[1], K.prog(t, W(a.nw, 1), 0.5), { chipText: a.num[2] || '', y: 420 });
      if (a.stack) tg += C.layerStack(STACK, a.stack - 1 + K.prog(t, W(a.sw, 0.6), 0.5), { y: 120 });
      return { s: '', h: hh, tags: tg, cam: 'none' };
    },
  },
  // the navy line map: freeways in yellow drawing on, bayous blue, place dots with italic names, one big number
  night: {
    async setup(a) { return { pj: await proj(a.ground || a.map || 'metro') }; },
    draw(t, a, { pj }, D) {
      const pt = (n) => C.lonlat(pj, ...PL[n]);
      // the dark street map (satellite tool, style=dark) under the lines when the video has one: every street faintly drawn
      let g = a.ground ? `<rect width="1920" height="1080" fill="${P.night}"/><image href="/@scene/${a.ground}_sat.jpg" width="1920" height="1080" preserveAspectRatio="xMidYMid slice" style="filter:sepia(.35) hue-rotate(185deg) saturate(1.6) brightness(1.05)"/>` : C.nightGround();
      Object.keys(LINES).forEach((l, i) => { if (a.lines && !a.lines.includes(l)) return; const isRoad = ROAD(l); g += C.route(C.geoSmooth(pj, LINES[l]), K.prog(t, W(a.lw, 0.2) + i * 0.15, 1.2, K.linear), { c: isRoad ? P.yellow : P.blue, w: isRoad ? 4 : 5 }); });
      (a.rings || Object.keys(RINGS)).forEach((r, i) => { g += C.route(C.geoSmooth(pj, RINGS[r], true), K.prog(t, W(a.rw && a.rw[i], 0.4 + i * 0.5), 1.3, K.linear), { c: i === (a.hiRing ?? 0) ? P.orange : P.yellow, w: i === (a.hiRing ?? 0) ? 6 : 3 }); });
      (a.places || []).forEach((n, i) => { const [x, y] = pt(n); const k = K.prog(t, W(String(n).split(' ')[0].toLowerCase(), 0.6 + i * 0.4), 0.4);
        g += C.pop(`<circle cx="${x}" cy="${y}" r="7" fill="#fff"/>`, k, x, y) + C.placeLabel(x + 16, y + 10, n, k, { size: 32 }); });
      let tg = '';
      if (a.title) tg += C.text(96, 140, a.title, { size: 60, font: 'CL Serif', italic: true, color: '#fff', op: K.prog(t, 0.1, 0.5) });
      if (a.chip) tg += C.chip(96, a.title ? 175 : 110, a.chip, { bg: P.orange, fg: P.chip, size: 30, k: K.prog(t, W(a.cw, 1), 0.4) });
      if (a.num) tg += big(a.num[0], a.num[1], K.prog(t, W(a.nw, 1.2), 0.5), { chipText: a.num[2] || '' });
      return { s: g, tags: tg, cam: K.drift(t, D, { zoom: 0.07, x: -16, y: -8 }) };
    },
  },
  // an archive / real photo on paper: white border, shadow, slow push inside, a year tag and the source line
  framed: {
    draw(t, a, _s, D) {
      const k = K.prog(t, 0, 0.6), z = 1.04 + 0.08 * K.clamp(t / D), rot = a.rot ?? -1.2;
      const hh = `<div class="abs" style="left:${a.x ?? 330}px;top:${150 + (1 - k) * 50}px;width:1100px;height:720px;background:#fbfaf6;padding:22px;box-shadow:0 30px 60px rgba(0,0,0,.35);transform:rotate(${rot}deg);opacity:${k}">
        <div style="width:1100px;height:720px;overflow:hidden"><img src="${a.src}" style="width:1100px;height:720px;object-fit:cover;transform:scale(${z});filter:${a.bw ? 'grayscale(1) contrast(1.1)' : 'saturate(.85)'}"></div></div>`;
      let g = C.paperGround();
      if (a.title) g += C.title(a.title, K.prog(t, 0.1, 0.5));
      let tg = '';
      if (a.year) tg += C.chip(1500, 300, a.year, { bg: P.chip, size: 64, k: K.prog(t, W(a.yw, 0.5), 0.4) });
      if (a.chip) tg += C.chip(1500, 400, a.chip, { bg: P.orange, fg: P.chip, size: 28, k: K.prog(t, W(a.cw, 1.0), 0.4) });
      if (a.chip2) tg += C.chip(1500, 460, a.chip2, { size: 26, k: K.prog(t, W(a.cw2, 1.8), 0.4) });
      tg += C.sourceLine(a.source || 'Wikimedia Commons', { color: P.ink });
      return { s: g, h: hh, tags: tg, cam: K.drift(t, D, { zoom: 0.03, x: -6, y: -3 }) };
    },
  },
  // a line chart on paper: the line draws on, points pop, the last value gets its chip
  chart: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + C.title(a.title, K.prog(t, 0, 0.5));
      const pts = a.points, x0 = 260, x1 = 1660, y0 = 880, y1 = 330, mx = Math.max(...pts.map((p) => p[1])) * 1.1, mn = a.min ?? 0;
      const X = (i) => x0 + (i * (x1 - x0)) / (pts.length - 1), Y = (v) => y0 - ((v - mn) / (mx - mn)) * (y0 - y1);
      g += `<rect x="${x0}" y="${y0}" width="${x1 - x0}" height="2" fill="${P.ink}"/><rect x="${x0}" y="${y1 - 20}" width="2" height="${y0 - y1 + 20}" fill="${P.ink}"/>`;
      const k = K.prog(t, W(a.w, 0.4), Math.min(2.4, D * 0.6), K.linear), n = (pts.length - 1) * k;
      let d = `M${X(0)} ${Y(pts[0][1])}`;
      for (let i = 1; i <= Math.floor(n); i++) d += ` L${X(i)} ${Y(pts[i][1])}`;
      const fi = Math.floor(n), fr = n - fi;
      if (fi < pts.length - 1) d += ` L${X(fi) + (X(fi + 1) - X(fi)) * fr} ${Y(pts[fi][1]) + (Y(pts[fi + 1][1]) - Y(pts[fi][1])) * fr}`;
      g += `<path d="${d}" fill="none" stroke="${a.c === 'r' ? P.red : a.c === 'g' ? P.green : P.orange}" stroke-width="7" stroke-linejoin="round"/>`;
      pts.forEach(([lab, v], i) => { const kk = K.clamp((n - i) * 2 + 1); g += C.pop(`<circle cx="${X(i)}" cy="${Y(v)}" r="9" fill="${P.ink}"/>`, kk, X(i), Y(v)) + C.fade(C.text(X(i), y0 + 44, lab, { size: 24, color: P.ink, anchor: 'middle' }), kk); });
      if (a.chip) { const l = pts.length - 1; g += C.chip(Math.min(X(l) - 40, 1500), Y(pts[l][1]) - 60, a.chip, { bg: P.orange, fg: P.chip, size: 28, k: K.prog(t, W(a.cw, D * 0.7), 0.4) }); }
      if (a.note) g += C.sourceLine(a.note, { color: P.ink });
      return { s: g, cam: K.drift(t, D, { zoom: 0.04, x: -6, y: -4 }) };
    },
  },
  // two panels side by side: left vs right, each a big value, a bar and a note (one place vs another, before vs after)
  compare: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + C.title(a.title || '', K.prog(t, 0, 0.5));
      const mx = Math.max(...a.panels.map((p) => p.bar ?? 1));
      a.panels.forEach((p, i) => {
        const x = 160 + i * 840, at = W(p.w, 0.4 + i * 1.0), k = K.prog(t, at, 0.5), col = p.c === 'r' ? P.red : p.c === 'g' ? P.green : P.orange;
        g += C.rise(`<rect x="${x}" y="250" width="760" height="660" fill="${P.card}" filter="url(#shadow)"/>` +
          C.chip(x + 40, 300, p.name, { bg: i ? P.chip : col, fg: i ? '#fff' : P.chip, size: 30 }) +
          C.text(x + 40, 560, p.value, { size: 150, weight: 800, color: col }) +
          `<rect x="${x + 40}" y="640" width="${680 * (p.bar ?? 1) / mx * K.prog(t, at + 0.3, 0.8)}" height="44" fill="${col}"/>` +
          C.text(x + 40, 760, p.note || '', { size: 30, color: P.ink }), k, 50);
      });
      g += C.fade(C.text(960, 600, 'vs', { size: 60, font: 'CL Serif', italic: true, color: P.mute, anchor: 'middle' }), K.prog(t, 0.6, 0.4));
      return { s: g, cam: K.drift(t, D, { zoom: 0.035, x: -6, y: -3 }) };
    },
  },
  // the feedback loop: cause, effect, effect... back to the cause
  cycle: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + C.title(a.title, K.prog(t, 0, 0.5));
      const k = K.prog(t, W(a.w, 0.3), Math.max(1.5, D - 1.2), K.linear);
      g += C.cycle(960, 600, 300, a.nodes.map((n) => (Array.isArray(n) ? { label: n[0], icon: n[1] } : { label: n })), k);
      return { s: g, cam: K.drift(t, D, { zoom: 0.05, x: 0, y: -6 }) };
    },
  },
  // a comparison table card, rows arriving on their words
  table: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + C.title(a.title, K.prog(t, 0, 0.5));
      const colW = Math.min(420, 1500 / a.cols.length);
      g += C.table(960 - (colW * a.cols.length) / 2, 300, a.cols, a.rows, K.prog(t, W(a.w, 0.3), Math.max(1.2, D - 1.4), K.linear), { colW, rowH: 84, hi: a.hi ?? -1 });
      return { s: g, cam: K.drift(t, D, { zoom: 0.035, x: -6, y: -3 }) };
    },
  },
  // a grid of icons, some highlighted: "4 of the 10 largest", "1 in 3 homes"
  icons: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + C.title(a.title, K.prog(t, 0, 0.5));
      const per = a.per || 10, gap = 120, x = 960 - ((per - 1) * gap) / 2;
      const ICON = ICONS;
      g += C.iconRow(x, 420, a.n, K.prog(t, W(a.w, 0.3), Math.min(2, D * 0.5), K.linear), { per, gap, hi: a.hi || [], icon: ICON[a.icon || 'house'], c: P.ink });
      if (a.chip) g += C.chip(x - 40, 420 + Math.ceil(a.n / per) * gap + 40, a.chip, { bg: P.orange, fg: P.chip, size: 34, k: K.prog(t, W(a.cw, D * 0.6), 0.4) });
      return { s: g, cam: K.drift(t, D, { zoom: 0.04, x: -4, y: -4 }) };
    },
  },
  // a freeway from above: lanes added on the words, cars flowing (or jammed), the lane count big on the right
  lanes: {
    draw(t, a, _s, D) {
      const n0 = a.from || 4, n1 = a.to || n0, kl = K.prog(t, W(a.w, 0.8), 1.2), n = Math.round(n0 + (n1 - n0) * kl), LH = Math.min(70, 760 / n);
      const top = 540 - (n * LH) / 2, jam = a.jam ? K.prog(t, W(a.jw, 1.5), 1.5) : 0;
      let g = `<rect width="1920" height="1080" fill="${P.night}"/><rect x="0" y="${top - 30}" width="1920" height="${n * LH + 60}" fill="#2c2f36"/>`;
      for (let i = 1; i < n; i++) g += `<path d="M0 ${top + i * LH} H1920" stroke="#d8d8d8" stroke-width="3" stroke-dasharray="${i === Math.floor(n / 2) ? '0' : '40 34'}" opacity="${i === Math.floor(n / 2) ? 0.9 : 0.5}"/>`;
      for (let i = 0; i < n; i++) {
        const dir = i < n / 2 ? 1 : -1, speed = (220 + ((i * 53) % 90)) * (1 - 0.85 * jam), gapc = 230 - 120 * jam;
        for (let c = 0; c < 2200 / gapc; c++) {
          const x = ((c * gapc + ((i * 97) % gapc) + dir * t * speed) % 2200 + 2200) % 2200 - 140, col = (c + i) % 7 === 0 ? P.red : (c + i) % 5 === 0 ? P.orange : '#e9e9e9';
          g += `<rect x="${x}" y="${top + i * LH + LH * 0.22}" width="${LH * 1.25}" height="${LH * 0.56}" rx="${LH * 0.12}" fill="${col}"/>`;
        }
      }
      let tg = '';
      if (a.title) tg += C.text(96, 140, a.title, { size: 60, font: 'CL Serif', italic: true, color: '#fff', op: K.prog(t, 0.1, 0.5) });
      if (!a.nonum) tg += big(String(n), 'lanes', K.prog(t, 0.3, 0.4), { chipText: a.chip || '', y: 200 });
      return { s: g, tags: tg, cam: K.drift(t, D, { zoom: 0.05, x: -20, y: 0 }) };
    },
  },
  // the exploded cause stack: every cause so far as a floating isometric layer, the pile builds on the words
  stack3d: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + C.title(a.title || 'Not one cause: a system', K.prog(t, 0, 0.5));
      const items = STACK.slice(0, a.n || STACK.length);
      items.forEach((it, i) => {
        const k = K.prog(t, W(a.ws && a.ws[i], 0.4 + i * 0.45), 0.5), cy = 820 - i * 95 - (1 - k) * 60, s = 230;
        g += `<g opacity="${k}"><path d="M960 ${cy - s * 0.36} L${960 + s} ${cy} L960 ${cy + s * 0.36} L${960 - s} ${cy} Z" fill="${it.color}" stroke="${P.chip}" stroke-width="2"/>` +
          `<path d="M${960 - s} ${cy} L960 ${cy + s * 0.36} L960 ${cy + s * 0.36 + 18} L${960 - s} ${cy + 18} Z" fill="${it.color}" opacity=".65"/>` +
          `<path d="M${960 + s} ${cy} L960 ${cy + s * 0.36} L960 ${cy + s * 0.36 + 18} L${960 + s} ${cy + 18} Z" fill="${it.color}" opacity=".45"/></g>`;
        g += C.fade(C.text(1260, cy + 10, `${String(i + 1).padStart(2, '0')}  ${it.label}`, { size: 34, color: P.ink, weight: 800, upper: true }), k);
      });
      if (a.chip) g += C.chip(96, 960, a.chip, { bg: P.orange, fg: P.chip, size: 30, k: K.prog(t, W(a.cw, D * 0.7), 0.4) });
      return { s: g, cam: K.drift(t, D, { zoom: 0.05, x: 0, y: -8 }) };
    },
  },

  // a street drawn in outline, side view: each building pops up on its word (house, mansion, tower, factory, mall,
  // school, townhomes, church); a red cut (a freeway trench) can open through it
  street: {
    draw(t, a, _s, D) {
      let g = C.paperGround() + (a.title ? C.title(a.title, K.prog(t, 0, 0.5)) : '');
      const G = 820;
      g += `<rect x="0" y="${G}" width="1920" height="260" fill="#5d6166"/><rect x="0" y="${G}" width="${1920 * K.prog(t, 0, 0.6)}" height="4" fill="${P.ink}"/>`;
      const out = (d) => `<path d="${d}" fill="${P.card}" stroke="${P.ink}" stroke-width="3" stroke-linejoin="round"/>`;
      const win = (x, y, w, h, rows, cols) => { let o = ''; for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) o += `<rect x="${x + 10 + c * ((w - 20) / cols)}" y="${y + 12 + r * ((h - 24) / rows)}" width="${(w - 20) / cols - 8}" height="${(h - 24) / rows - 10}" fill="none" stroke="${P.ink}" stroke-width="1.5"/>`; return o; };
      const B = {
        house: (x) => out(`M${x} ${G} V${G - 110} L${x + 80} ${G - 170} L${x + 160} ${G - 110} V${G} Z`) + win(x + 20, G - 100, 120, 80, 1, 2),
        mansion: (x) => out(`M${x} ${G} V${G - 160} L${x + 150} ${G - 250} L${x + 300} ${G - 160} V${G} Z`) + win(x + 20, G - 150, 260, 140, 2, 4),
        tower: (x) => out(`M${x} ${G} V${G - 620} H${x + 170} V${G} Z`) + win(x, G - 610, 170, 600, 14, 3),
        factory: (x) => out(`M${x} ${G} V${G - 150} L${x + 70} ${G - 200} V${G - 150} L${x + 140} ${G - 200} V${G - 150} L${x + 210} ${G - 200} V${G} Z M${x + 160} ${G - 200} V${G - 300} H${x + 190} V${G - 190}`),
        mall: (x) => out(`M${x} ${G} V${G - 120} H${x + 340} V${G} Z`) + `<rect x="${x}" y="${G - 140}" width="340" height="24" fill="${P.orange}"/>` + win(x + 10, G - 110, 320, 90, 1, 5),
        school: (x) => out(`M${x} ${G} V${G - 160} H${x + 260} V${G} Z M${x + 100} ${G - 160} V${G - 220} H${x + 160} V${G - 160}`) + win(x + 10, G - 150, 240, 140, 2, 4),
        townhomes: (x) => [0, 1, 2].map((i) => out(`M${x + i * 90} ${G} V${G - 260} L${x + i * 90 + 45} ${G - 300} L${x + i * 90 + 90} ${G - 260} V${G} Z`) + win(x + i * 90, G - 250, 90, 240, 3, 1)).join(''),
        church: (x) => out(`M${x} ${G} V${G - 180} L${x + 90} ${G - 260} L${x + 180} ${G - 180} V${G} Z M${x + 70} ${G - 240} V${G - 360} L${x + 90} ${G - 400} L${x + 110} ${G - 360} V${G - 240}`),
      };
      const W_ = { house: 160, mansion: 300, tower: 170, factory: 210, mall: 340, school: 260, townhomes: 270, church: 180 };
      const tot = a.items.reduce((m, it) => m + W_[it.kind] + 70, -70);
      let x = 960 - tot / 2;
      a.items.forEach((it, i) => {
        const k = K.prog(t, W(it.w, 0.3 + i * 0.6), 0.5), w = W_[it.kind];
        // every building is on the street from the first second as a faint outline; it rises solid on its spoken word
        const ghost = K.prog(t, 0.05 + i * 0.12, 0.3) * 0.3;
        if (k <= 0 && ghost > 0) g += `<g opacity="${ghost}">${B[it.kind](x)}</g>`;
        if (k > 0) g += `<g transform="translate(0 ${(1 - K.easeOutBack(K.clamp(k))) * 80})" opacity="${Math.max(0.3, K.clamp(k * 2))}">${B[it.kind](x)}</g>` + (it.label ? C.chip(x + w / 2, G + 50, it.label, { anchor: 'middle', size: 26, bg: it.hi ? P.orange : P.chip, fg: it.hi ? P.chip : '#fff', k }) : '');
        x += w + 70;
      });
      if (a.chip) g += C.chip(96, a.title ? 190 : 120, a.chip, { bg: P.red, size: 30, k: K.prog(t, W(a.cw, D * 0.6), 0.4) });
      return { s: g, cam: K.drift(t, D, { zoom: 0.05, x: -14, y: -4 }) };
    },
  },
  // city blocks from above: a grid of lots; a red band (a freeway) cuts through and the blocks under it go;
  // or lots split (one house -> three townhomes) one by one; a green park; a counter top right
  grid: {
    draw(t, a, _s, D) {
      const night = a.bg !== 'paper';
      let g = night ? C.nightGround() : C.paperGround();
      if (a.title) g += C.text(96, 140, a.title, { size: 58, font: 'CL Serif', italic: true, color: night ? '#fff' : P.ink, op: K.prog(t, 0, 0.4) });
      const cols = 12, rows = 6, cw = 130, ch = 110, x0 = 960 - (cols * cw) / 2, y0 = 300;
      const kb = a.band ? K.prog(t, W(a.bw, 0.8), 1.4, K.linear) : 0, ks = a.split ? K.prog(t, W(a.sw, 0.5), Math.max(1.5, D - 1.2), K.linear) : 0;
      for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
        const x = x0 + c * cw, y = y0 + r * ch, inBand = a.band && (r === 2 || r === 3), gone = inBand && kb > c / cols;
        const park = a.park && r >= 4 && c >= 7 && c <= 10;
        if (gone) continue;
        g += `<rect x="${x + 8}" y="${y + 8}" width="${cw - 16}" height="${ch - 16}" fill="${park ? P.green : night ? '#2b3344' : P.card}" opacity="${park ? 0.55 : 1}" stroke="${night ? '#4a5366' : P.rule}" stroke-width="2"/>`;
        if (park) continue;
        const sp = ks > ((r * cols + c) * 0.37 % 1);   // lots split in a scattered order
        if (sp) for (let i = 0; i < 3; i++) g += `<rect x="${x + 18 + i * 32}" y="${y + 22}" width="26" height="${ch - 44}" fill="${P.orange}"/>`;
        else g += `<rect x="${x + 40}" y="${y + 32}" width="${cw - 80}" height="${ch - 64}" fill="${night ? '#8b93a3' : P.mute}"/>`;
      }
      if (a.band) g += `<rect x="${x0}" y="${y0 + 2 * ch + 10}" width="${cols * cw * kb}" height="${2 * ch - 20}" fill="${P.red}" opacity=".85"/>`;
      if (a.park) g += C.placeLabel(x0 + 7 * cw + 20, y0 + 5 * ch + 70, a.park, K.prog(t, 0.6, 0.5), { size: 34, color: night ? '#fff' : P.ink });
      let tg = '';
      if (a.count) { const n = Math.round(a.count * (a.band ? kb : ks)); tg += big('~' + n.toLocaleString('en-US'), '', K.prog(t, 0.3, 0.3), { chipText: a.chip || '' }); }
      else if (a.chip) tg += C.chip(96, 190, a.chip, { bg: P.orange, fg: P.chip, size: 30, k: K.prog(t, W(a.cw, D * 0.5), 0.4) });
      return { s: g, tags: tg, cam: K.drift(t, D, { zoom: 0.05, x: -10, y: -6 }) };
    },
  },
};
