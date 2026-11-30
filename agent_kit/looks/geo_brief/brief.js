// geo_brief PARTS, not pictures: SVG strings in 1920x1080 frame pixels, each a pure function of its arguments and a
// progress k (0..1). There are no ready scenes here on purpose: every scene builds a NEW picture of what its own sentence
// says out of these parts (a tanker for "the tanker", a fuel pump readout for "20 litres", the bridge losing a span for
// "the span fell", the calendar with the attack days for "four attacks in ten days").
//   import * as B from '/agent_kit/looks/geo_brief/brief.js';      (the short scene form imports it for you)
//   s.innerHTML = B.defs() + B.night({moon: [1500, 180]}) + B.bridge(960, 640, 1500, {broken: K.prog(t, K.when('fell'), .8)}) + ...;
// Grounds: night, hud, glowSpot, water, groundBand, stars          Type: kicker, head, sub, chip, readout, stamp, quote, nameTag, bigNum
// Places:  skyline, building, govBuilding, kremlin, factory, mine, pylons, hangar, defenceLine, tower
// Things:  bridge, road, truck, train, ship, seaDrone, barge, crane, plane, missile, trail, drone, tank, soldier, person, crowd, table, flag, flagPole,
//          fire, smoke, blast, searchlight, moon
// Depth:   layers (parallax for drawn places)
// Info:    icon (40 line icons), iconTile, iconGrid, dotField, calendar, tearDate, timer, gauge, bar, axis, timeline, doc,
//          photoCard, portrait, link, hub, arrow, route, front, zone, pin, pulse, strike, placeTag, map, regionPart, mapCam
import { P } from './palette.js';

const cl = (k) => Math.min(1, Math.max(0, k));
const back = (k) => { k = cl(k); const s = 1.6; return 1 + (s + 1) * (k - 1) ** 3 + s * (k - 1) ** 2; };
const out3 = (k) => 1 - (1 - cl(k)) ** 3;
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const f1 = (v) => (+v).toFixed(1);
let _id = 0;
const uid = (p) => `${p}${++_id}`;
const rnd = (seed) => { let s = (seed * 9301 + 49297) >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };

/** Put first in every <svg>: glows, blur, hatch, stripes, dots. Resets ids so they are the same every frame. */
export function defs() {
  _id = 0;
  return `<defs>
  <filter id="gbGlow" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="7" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  <filter id="gbSoft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="40"/></filter>
  <filter id="gbBlur"><feGaussianBlur stdDeviation="3"/></filter>
  <filter id="gbShadow" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="18" stdDeviation="20" flood-color="#000" flood-opacity=".5"/></filter>
  <pattern id="gbHatch" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0 V14" stroke="${P.red}" stroke-width="5" opacity=".55"/></pattern>
  <pattern id="gbStripe" width="18" height="18" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><path d="M0 0 V18" stroke="#fff" stroke-width="6" opacity=".14"/></pattern>
  <pattern id="gbDots" width="40" height="40" patternUnits="userSpaceOnUse"><circle cx="20" cy="20" r="1.4" fill="${P.grid}"/></pattern>
  </defs>`;
}

// ---- basics ----------------------------------------------------------------------------------------------------
export const text = (x, y, s, { size = 28, color = '#fff', font = 'GB Sans', weight = 600, anchor = 'start', spacing = 0,
  op = 1, upper = false } = {}) =>
  `<text x="${f1(x)}" y="${f1(y)}" font-family="'${font}'" font-size="${size}" font-weight="${weight}" fill="${color}" text-anchor="${anchor}" letter-spacing="${spacing}" opacity="${op}">${esc(upper ? String(s).toUpperCase() : s)}</text>`;
/** Any path drawn on with k (0..1). */
export const draw = (d, k, { w = 5, c = P.amber, fill = 'none', cap = 'round', dash = '', glow = false, op = 1 } = {}) => k <= 0 ? '' :
  `<path d="${d}" pathLength="1" stroke-dasharray="${dash || '1 1'}" stroke-dashoffset="${dash ? 0 : (1 - cl(k)).toFixed(4)}" fill="${fill}" stroke="${c}" stroke-width="${w}" stroke-linecap="${cap}" stroke-linejoin="round" opacity="${op}"${glow ? ' filter="url(#gbGlow)"' : ''}/>`;
export const pop = (svg, k, cx, cy) => k <= 0 ? '' : `<g transform="translate(${f1(cx)} ${f1(cy)}) scale(${back(k).toFixed(4)}) translate(${f1(-cx)} ${f1(-cy)})">${svg}</g>`;
export const rise = (svg, k, dy = 40) => k <= 0 ? '' : `<g transform="translate(0 ${((1 - out3(k)) * dy).toFixed(1)})" opacity="${cl(k * 1.6).toFixed(3)}">${svg}</g>`;
export const fade = (svg, k) => k <= 0 ? '' : `<g opacity="${cl(k).toFixed(3)}">${svg}</g>`;
/** Place a part: move, scale, rotate it. */
export const at = (svg, x, y, s = 1, rot = 0) => `<g transform="translate(${f1(x)} ${f1(y)}) rotate(${f1(rot)}) scale(${s})">${svg}</g>`;

// ---- grounds -----------------------------------------------------------------------------------------------------
/** A night sky ground: sky = 'navy' | 'dusk' (warm glow on the horizon) | 'fog' (grey-blue, daylight haze) | 'dawn'.
 *  horizon = y of the ground line (land below it is dark). moon = [x, y] or null. stars: count. */
export function night({ sky = 'navy', horizon = 760, moon = null, stars = 60, seed = 3, land = true } = {}) {
  const g = uid('sky'), skies = {
    navy: [P.night, P.sky, '#22355a'], dusk: ['#141a2c', P.dusk, P.horizon], fog: ['#5d6b80', P.fog, '#b9c3cf'],
    dawn: ['#18203a', '#4b3a52', '#e2a56a'] };
  const [a, b, c] = skies[sky] || skies.navy;
  let out = `<defs><linearGradient id="${g}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${a}"/><stop offset=".72" stop-color="${b}"/><stop offset="1" stop-color="${c}"/></linearGradient></defs>`
    + `<rect width="1920" height="${horizon}" fill="url(#${g})"/>`;
  if (stars && sky !== 'fog') out += starsField(stars, horizon - 120, seed);
  if (moon) out += `<circle cx="${moon[0]}" cy="${moon[1]}" r="60" fill="#dfe6f2" opacity=".18" filter="url(#gbSoft)"/><circle cx="${moon[0]}" cy="${moon[1]}" r="14" fill="#e8edf5"/>`;
  if (land) out += `<rect y="${horizon}" width="1920" height="${1080 - horizon}" fill="${sky === 'fog' ? '#47515f' : '#0c121d'}"/>`;
  return out;
}
export function starsField(n = 60, maxY = 600, seed = 3) {
  const r = rnd(seed); let o = '';
  for (let i = 0; i < n; i++) o += `<circle cx="${f1(r() * 1920)}" cy="${f1(r() * maxY)}" r="${f1(0.6 + r() * 1.3)}" fill="#fff" opacity="${(0.15 + r() * 0.5).toFixed(2)}"/>`;
  return o;
}
/** Briefing-card ground: near-black or deep navy with soft out-of-focus glows in the corners (amber/blue/red). */
export function hud({ tone = 'black', glows = [[260, 900, P.amber], [1700, 160, P.blue]], dots = false } = {}) {
  const base = { black: P.black, navy: '#0d1422', brown: '#15100c', red: '#170c10' }[tone] || tone;
  return `<rect width="1920" height="1080" fill="${base}"/>` + (dots ? `<rect width="1920" height="1080" fill="url(#gbDots)"/>` : '')
    + glows.map(([x, y, c]) => glowSpot(x, y, 220, c, 0.16)).join('');
}
export const glowSpot = (x, y, r = 200, c = P.amber, op = 0.2) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}" opacity="${op}" filter="url(#gbSoft)"/>`;
/** Sea from y down, with faint moving shimmer lines (t moves them). */
export function water(y = 760, { t = 0, tone = '#14233b', deep = '#0a1322', lines = 16 } = {}) {
  const g = uid('w');
  let o = `<defs><linearGradient id="${g}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${tone}"/><stop offset="1" stop-color="${deep}"/></linearGradient></defs><rect y="${y}" width="1920" height="${1080 - y}" fill="url(#${g})"/>`;
  const r = rnd(11);
  for (let i = 0; i < lines; i++) {
    const yy = y + 10 + (i / lines) ** 1.6 * (1080 - y), x = ((r() * 1920 + t * (20 + i * 6)) % 2100) - 100, w = 60 + r() * 220;
    o += `<rect x="${f1(x)}" y="${f1(yy)}" width="${f1(w)}" height="2" fill="#9fb6d8" opacity="${(0.05 + r() * 0.1).toFixed(2)}"/>`;
  }
  return o;
}
export const groundBand = (y, h = 1080, c = '#0c121d') => `<rect y="${y}" width="1920" height="${h}" fill="${c}"/>`;
export const moon = (x, y, r = 14) => `<circle cx="${x}" cy="${y}" r="${r * 4}" fill="#dfe6f2" opacity=".16" filter="url(#gbSoft)"/><circle cx="${x}" cy="${y}" r="${r}" fill="#e8edf5"/>`;

// ---- type -------------------------------------------------------------------------------------------------------
/** The top-left section tag on (almost) every scene: a short amber dash, a CAPS title and a small grey sub line. */
export const kicker = (title, sub = '', k = 1, { x = 96, y = 92, color = P.amber } = {}) => k <= 0 ? '' : fade(
  `<rect x="${x}" y="${y - 9}" width="${f1(34 * out3(k))}" height="4" fill="${color}"/>` + text(x + 50, y, title, { size: 22, weight: 800, spacing: 4, upper: true })
  + (sub ? text(x + 50, y + 28, sub, { size: 17, weight: 600, spacing: 3, upper: true, color: P.mute }) : ''), k * 1.5);
/** A condensed CAPS headline; words listed in hl are coloured (amber by default). The WHOLE line is on screen at once
 *  (it rises in during the first fifth of k); the hl words light up when k reaches the end, so pass
 *  k = K.prog(t, start, K.when('keyword') - start) and the colour lands on the spoken key word. */
export function head(x, y, words, { size = 84, hl = [], hlColor = P.amber, color = '#fff', anchor = 'start', k = 1, maxW = 1600 } = {}) {
  if (k <= 0) return '';
  const ws = String(words).toUpperCase().split(/\s+/), want = hl.map((h) => String(h).toUpperCase());
  const lit = cl((k - 0.9) / 0.1), mix = (w) => want.some((h) => h.split(' ').includes(w.replace(/[^\p{L}\p{N}&#-]/gu, '')));
  const tsp = ws.map((w) => `<tspan fill="${mix(w) && lit > 0 ? hlColor : color}" opacity="${mix(w) && lit > 0 ? (0.6 + 0.4 * lit).toFixed(2) : 1}">${esc(w)} </tspan>`).join('');
  const e = out3(cl(k * 5));
  return `<g transform="translate(0 ${f1((1 - e) * 24)})" opacity="${e.toFixed(3)}"><text x="${x}" y="${y}" font-family="'GB Head'" font-size="${size}" text-anchor="${anchor}" letter-spacing="0.5">${tsp}</text></g>`;
}
export const sub = (x, y, s, { color = P.mute, size = 20, anchor = 'start' } = {}) => text(x, y, s, { size, weight: 800, spacing: 4, upper: true, color, anchor });
/** A small rounded pill: kind amber | red | blue | dark | green. */
export function chip(x, y, s, { kind = 'amber', size = 20, anchor = 'start', k = 1 } = {}) {
  if (k <= 0) return '';
  const w = String(s).length * size * 0.66 + 30, h = size + 16, x0 = anchor === 'middle' ? x - w / 2 : anchor === 'end' ? x - w : x;
  const [bg, fg] = { amber: [P.amber, '#16120a'], red: [P.red, '#fff'], blue: [P.blue, '#fff'], dark: ['#1b2331', '#fff'], green: [P.green, '#08140c'] }[kind] || [kind, '#fff'];
  return pop(`<rect x="${f1(x0)}" y="${y - h + 6}" width="${f1(w)}" height="${h}" rx="6" fill="${bg}"${kind === 'dark' ? ` stroke="${P.line}"` : ''}/>`
    + text(x0 + w / 2, y - 3, s, { size, weight: 800, spacing: 2, upper: true, color: fg, anchor: 'middle' }), k, x0 + w / 2, y - h / 2);
}
/** A digital readout in a dark box (fuel pump, counter, price board): mono digits that glow. */
export function readout(x, y, value, { label = '', color = P.amber, size = 110, w = 0, k = 1 } = {}) {
  const ww = w || String(value).length * size * 0.62 + 80, h = size + 50;
  return fade(`<rect x="${x}" y="${y}" width="${f1(ww)}" height="${h}" rx="10" fill="#07090d" stroke="#232b38"/>`
    + (label ? text(x + 18, y + 24, label, { size: 15, weight: 800, spacing: 3, upper: true, color: P.mute }) : '')
    + `<text x="${f1(x + ww / 2)}" y="${f1(y + h / 2 + size * 0.36)}" font-family="'GB Mono'" font-size="${size}" fill="${color}" text-anchor="middle" filter="url(#gbGlow)">${esc(value)}</text>`, k * 2);
}
/** A rotated rubber stamp that slams on at k (0..1): NOT CONFIRMED, SEVERE, NOVEMBER 11, CLEARED TO FIRE. */
export function stamp(x, y, s, { color = P.red, size = 56, rot = -8, k = 1 } = {}) {
  if (k <= 0) return '';
  const w = String(s).length * size * 0.58 + 50, h = size + 30, sc = 1 + (1 - out3(k)) * 1.4;
  return `<g transform="translate(${x} ${y}) rotate(${rot}) scale(${sc.toFixed(3)})" opacity="${cl(k * 2).toFixed(2)}"><rect x="${f1(-w / 2)}" y="${f1(-h / 2)}" width="${f1(w)}" height="${h}" rx="6" fill="${color}" fill-opacity=".12" stroke="${color}" stroke-width="5"/>`
    + `<text x="0" y="${f1(size * 0.36)}" font-family="'GB Head'" font-size="${size}" fill="${color}" text-anchor="middle" letter-spacing="2">${esc(String(s).toUpperCase())}</text></g>`;
}
/** A quote in serif with amber quote marks; hl words in amber. Wraps at w px. */
export function quote(x, y, s, { hl = [], w = 1100, size = 54, color = '#fff', anchor = 'middle', k = 1 } = {}) {
  const lines = wrap(s, w, size * 0.5), want = hl.map((h) => h.toLowerCase());
  let o = text(x, y - size * 1.1, '“', { size: size * 1.2, font: 'GB Serif', color: P.amber, anchor, weight: 700 });
  lines.forEach((ln, i) => {
    o += `<text x="${x}" y="${f1(y + i * size * 1.2)}" font-family="'GB Serif'" font-weight="700" font-size="${size}" text-anchor="${anchor}">`
      + ln.split(' ').map((wd) => `<tspan fill="${want.includes(wd.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')) ? P.amber : color}">${esc(wd)} </tspan>`).join('') + '</text>';
  });
  return fade(o, k * 1.6);
}
export function wrap(s, w, cw) {
  const out = []; let cur = '';
  for (const wd of String(s).split(/\s+/)) { if ((cur + ' ' + wd).trim().length * cw > w && cur) { out.push(cur); cur = wd; } else cur = (cur + ' ' + wd).trim(); }
  if (cur) out.push(cur);
  return out;
}
/** A person's name tag: amber bar, NAME in caps, role underneath, optional flag. */
export function nameTag(x, y, name, role = '', { flagCode = '', k = 1 } = {}) {
  return rise(`<rect x="${x}" y="${y - 34}" width="5" height="${role ? 58 : 38}" fill="${P.amber}"/>`
    + text(x + 20, y, name, { size: 34, font: 'GB Head', upper: true, spacing: 1 })
    + (role ? text(x + 20, y + 22, role, { size: 15, weight: 800, spacing: 2, upper: true, color: P.mute }) : '')
    + (flagCode ? flag(x + 20 + String(name).length * 19.5 + 18, y - 28, 36, flagCode) : ''), k, 16);
}
/** A big number with a unit and a small CAPS label under it. */
export function bigNum(x, y, value, { unit = '', label = '', color = P.amber, size = 180, anchor = 'middle', k = 1 } = {}) {
  return pop(`<text x="${x}" y="${y}" font-family="'GB Head'" font-size="${size}" fill="${color}" text-anchor="${anchor}">${esc(value)}<tspan font-size="${size * 0.42}" fill="#fff" dx="12">${esc(unit)}</tspan></text>`
    + (label ? text(x, y + 50, label, { size: 22, weight: 800, spacing: 4, upper: true, anchor, color: '#cfd6e2' }) : ''), k, x, y - size * 0.4);
}

// ---- places -----------------------------------------------------------------------------------------------------
/** A city skyline of flat blocks with windows; lit (0..1) = how many windows are on ("the lights went out" = lit falling to 0). */
export function skyline(y, { x0 = 0, x1 = 1920, seed = 5, minH = 120, maxH = 420, lit = 0.6, color = P.building, win = P.window } = {}) {
  const r = rnd(seed); let o = '', x = x0;
  while (x < x1) {
    const w = 70 + r() * 150, h = minH + r() * (maxH - minH), c = r() < 0.5 ? color : P.building2;
    o += `<rect x="${f1(x)}" y="${f1(y - h)}" width="${f1(w)}" height="${f1(h)}" fill="${c}"/>`;
    for (let wy = y - h + 22; wy < y - 24; wy += 34) for (let wx = x + 14; wx < x + w - 18; wx += 26) {
      const v = r(); if (v < 0.75) o += `<rect x="${f1(wx)}" y="${f1(wy)}" width="11" height="15" fill="${v < 0.75 * lit ? win : P.windowOff}" opacity="${v < 0.75 * lit ? 0.9 : 0.5}"/>`;
    }
    x += w + 4 + r() * 16;
  }
  return o;
}
/** One building: a block with window rows. lit 0..1; flagCode puts a flag on the roof. */
export function building(x, y, w, h, { lit = 0.7, seed = 2, color = P.building2, flagCode = '', label = '' } = {}) {
  const r = rnd(seed); let o = `<rect x="${x}" y="${y - h}" width="${w}" height="${h}" fill="${color}"/>`;
  for (let wy = y - h + 26; wy < y - 30; wy += 46) for (let wx = x + 22; wx < x + w - 30; wx += 44) {
    const on = r() < lit; o += `<rect x="${wx}" y="${wy}" width="22" height="26" fill="${on ? P.window : P.windowOff}"/>`;
  }
  if (label) o += text(x + w / 2, y - h + 40, label, { size: 22, weight: 800, spacing: 3, upper: true, anchor: 'middle', color: '#e8ecf2' });
  if (flagCode) o += flagPole(x + w - 30, y - h, 90, flagCode);
  return o;
}
/** A government building: columns, steps, a pediment or a dome. */
export function govBuilding(x, y, w = 700, { h = 260, dome = false, flagCode = '', lit = 0.6, seed = 4 } = {}) {
  const r = rnd(seed), n = Math.max(4, Math.round(w / 80));
  let o = `<rect x="${x}" y="${y - h}" width="${w}" height="${h}" fill="${P.building2}"/><rect x="${x - 30}" y="${y - 18}" width="${w + 60}" height="18" fill="#2b3550"/>`;
  for (let i = 0; i < n; i++) { const cx = x + 30 + i * (w - 60) / (n - 1); o += `<rect x="${f1(cx - 9)}" y="${y - h + 50}" width="18" height="${h - 70}" fill="#2d3853"/>`; }
  for (let i = 0; i < n - 1; i++) { const cx = x + 30 + (i + 0.5) * (w - 60) / (n - 1); if (r() < lit) o += `<rect x="${f1(cx - 12)}" y="${y - h + 80}" width="24" height="34" fill="${P.window}" opacity=".9"/>`; }
  o += dome ? `<path d="M${x + w * 0.3} ${y - h} A ${w * 0.2} ${w * 0.16} 0 0 1 ${x + w * 0.7} ${y - h} Z" fill="#26304a"/>`
    : `<path d="M${x - 10} ${y - h} L${x + w / 2} ${y - h - 70} L${x + w + 10} ${y - h} Z" fill="#26304a"/>`;
  if (flagCode) o += flagPole(x + w / 2, y - h - (dome ? w * 0.16 : 70), 100, flagCode);
  return o;
}
/** A Kremlin-style red wall with tall pointed towers and a red star; s = scale. */
export function kremlin(x, y, { s = 1, star = true, w = 1600 } = {}) {
  let o = `<rect x="${x}" y="${y - 90 * s}" width="${w}" height="${90 * s}" fill="#4a1e22"/>`;
  for (let i = 0; i < w; i += 40 * s) o += `<rect x="${f1(x + i)}" y="${f1(y - 110 * s)}" width="${f1(22 * s)}" height="${f1(20 * s)}" fill="#4a1e22"/>`;
  [0.12, 0.38, 0.62, 0.88].forEach((p, i) => {
    const cx = x + w * p, H = (i === 2 ? 420 : 260) * s, tw = (i === 2 ? 90 : 70) * s;
    o += `<rect x="${f1(cx - tw / 2)}" y="${f1(y - H)}" width="${f1(tw)}" height="${f1(H)}" fill="#5a2328"/><path d="M${f1(cx - tw / 2 - 6)} ${f1(y - H)} L${f1(cx)} ${f1(y - H - 150 * s)} L${f1(cx + tw / 2 + 6)} ${f1(y - H)} Z" fill="#4c1d22"/>`;
    if (i === 2) o += `<circle cx="${f1(cx)}" cy="${f1(y - H + 70 * s)}" r="${f1(24 * s)}" fill="#e8d9a8" opacity=".85"/>`;
    if (star) o += starShape(cx, y - H - 160 * s, 16 * s, P.red, true);
  });
  return o;
}
export const starShape = (cx, cy, r, c = P.red, glow = false) => {
  let d = ''; for (let i = 0; i < 10; i++) { const a = -Math.PI / 2 + i * Math.PI / 5, rr = i % 2 ? r * 0.42 : r; d += `${i ? 'L' : 'M'}${f1(cx + Math.cos(a) * rr)} ${f1(cy + Math.sin(a) * rr)}`; }
  return `<path d="${d}Z" fill="${c}"${glow ? ' filter="url(#gbGlow)"' : ''}/>`;
};
/** A factory: sawtooth roof, chimneys (smoke = 0..1 puffs, t moves them), lit windows. */
export function factory(x, y, { w = 520, h = 160, chimneys = 2, smokeK = 0, t = 0, lit = 0.7, seed = 6 } = {}) {
  let o = `<rect x="${x}" y="${y - h}" width="${w}" height="${h}" fill="${P.silhouette}"/>`;
  const teeth = Math.round(w / 90);
  for (let i = 0; i < teeth; i++) o += `<path d="M${f1(x + i * w / teeth)} ${y - h} l${f1(w / teeth)} -50 v50 Z" fill="${P.silhouette}"/>`;
  const r = rnd(seed);
  for (let i = 0; i < Math.round(w / 60); i++) if (r() < lit) o += `<rect x="${f1(x + 24 + i * 56)}" y="${y - h / 2}" width="28" height="18" fill="${P.window}"/>`;
  for (let c = 0; c < chimneys; c++) { const cx = x + w * (0.65 + c * 0.14); o += `<rect x="${f1(cx)}" y="${y - h - 160}" width="34" height="160" fill="${P.silhouette}"/>`; if (smokeK > 0) o += smoke(cx + 17, y - h - 170, { t, k: smokeK, seed: c + 2, s: 0.8 }); }
  return o;
}
/** A coal-mine headframe (lattice tower with a wheel) and a small building. */
export function mine(x, y, { s = 1 } = {}) {
  const H = 300 * s; let o = `<rect x="${x + 60 * s}" y="${y - 90 * s}" width="${180 * s}" height="${90 * s}" fill="${P.silhouette}"/>`;
  o += `<path d="M${x} ${y} L${x + 50 * s} ${y - H} L${x + 100 * s} ${y} M${x + 12 * s} ${y - H * 0.3} L${x + 88 * s} ${y - H * 0.3} M${x + 24 * s} ${y - H * 0.6} L${x + 76 * s} ${y - H * 0.6} M${x + 12 * s} ${y - H * 0.3} L${x + 76 * s} ${y - H * 0.6} M${x + 88 * s} ${y - H * 0.3} L${x + 24 * s} ${y - H * 0.6}" stroke="${P.silhouette}" stroke-width="${8 * s}" fill="none"/>`;
  return o + `<circle cx="${x + 50 * s}" cy="${y - H}" r="${26 * s}" fill="none" stroke="${P.silhouette}" stroke-width="${8 * s}"/>`;
}
/** A row of power pylons with sagging lines; live (0..1) lights the lines amber (power on) or leaves them dead. */
export function pylons(y, { n = 4, x0 = 160, x1 = 1760, h = 300, live = 1, t = 0 } = {}) {
  let o = ''; const xs = Array.from({ length: n }, (_, i) => x0 + i * (x1 - x0) / (n - 1));
  xs.forEach((x) => { o += `<path d="M${x - 40} ${y} L${x} ${y - h} L${x + 40} ${y} M${x - 60} ${y - h * 0.8} H${x + 60} M${x - 46} ${y - h * 0.6} H${x + 46}" stroke="#0b111c" stroke-width="8" fill="none"/>`; });
  for (let i = 0; i < n - 1; i++) for (const dy of [0.8, 0.6]) {
    const a = xs[i], b = xs[i + 1], yy = y - h * dy, d = `M${a + 50} ${yy} Q${(a + b) / 2} ${yy + 60} ${b - 50} ${yy}`;
    o += `<path d="${d}" stroke="${live > 0.01 ? P.glow : '#2a3446'}" stroke-width="3" fill="none" opacity="${(0.3 + 0.7 * live).toFixed(2)}"${live > 0.5 ? ' filter="url(#gbGlow)"' : ''}/>`;
  }
  return o;
}
/** A half-round aircraft shelter / hangar, drawn as a line (k draws it on). */
export const hangar = (x, y, { w = 360, k = 1, c = P.amber } = {}) =>
  draw(`M${x - w / 2} ${y} A ${w / 2} ${w * 0.38} 0 0 1 ${x + w / 2} ${y} Z M${x - w * 0.12} ${y} V${y - w * 0.2} L${x} ${y - w * 0.28} L${x + w * 0.12} ${y - w * 0.2} V${y}`, k, { c, w: 5 });
/** A defence line across the frame: dragon's teeth, a ditch and barbed wire (the "fortress belt"). */
export function defenceLine(y, { x0 = 0, x1 = 1920, k = 1 } = {}) {
  let o = ''; const n = Math.floor((x1 - x0) / 46 * cl(k));
  for (let i = 0; i < n; i++) { const x = x0 + i * 46; o += `<path d="M${x} ${y + 40} l20 -38 l20 38 Z" fill="#3a4152"/>`; }
  o += draw(`M${x0} ${y - 20} H${x1}`, k, { c: '#566075', w: 2 }) + draw(`M${x0} ${y + 70} H${x1}`, k, { c: '#1a1f29', w: 18, cap: 'butt' });
  for (let i = 0; i < n * 1.6; i++) { const x = x0 + i * 29; o += `<path d="M${x} ${y - 28} l8 16 M${x + 8} ${y - 28} l-8 16" stroke="#6a7488" stroke-width="2"/>`; }
  return o;
}
export const tower = (x, y, { h = 260, c = P.silhouette } = {}) => `<path d="M${x - 30} ${y} L${x - 8} ${y - h} H${x + 8} L${x + 30} ${y} Z" fill="${c}"/><circle cx="${x}" cy="${y - h - 8}" r="5" fill="${P.red}" filter="url(#gbGlow)"/>`;

// ---- things -----------------------------------------------------------------------------------------------------
/** A long bridge across water. view 'side' (default: the whole bridge from the side), 'low' (from the water by a pier,
 *  the deck running away to the vanishing point (x, y)), 'top' (from above: road and rail decks across the frame).
 *  kind 'arch' (a big arch span in the middle), 'beam' (piers only), 'rail' (arch + rail deck).
 *  broken (0..1): the middle span tilts and drops into the water. lights: lamp dots along the deck. fireK: fire on the span. */
export function bridge(x, y, w = 1700, { kind = 'arch', broken = 0, lights = true, fireK = 0, t = 0, c = '#d9dee8', view = 'side' } = {}) {
  if (view === 'low') return bridgeLow(x, y, { broken, lights, fireK, t, c });
  if (view === 'top') return bridgeTop(x, y, w, { broken, kind, t, c });
  const x0 = x - w / 2, x1 = x + w / 2, mid = x, span = w * 0.18;
  let o = '';
  for (let px = x0 + 40; px < x1; px += 90) if (Math.abs(px - mid) > span / 2 + 10) o += `<rect x="${f1(px - 6)}" y="${y}" width="12" height="120" fill="${c}" opacity=".75"/>`;
  const deck = (a, b, dy = 0, rot = 0) => `<g transform="rotate(${rot.toFixed(2)} ${a} ${y})"><rect x="${f1(a)}" y="${f1(y - 8 + dy)}" width="${f1(b - a)}" height="12" fill="${c}"/>${kind === 'rail' ? `<rect x="${f1(a)}" y="${f1(y + 10 + dy)}" width="${f1(b - a)}" height="8" fill="${c}" opacity=".7"/>` : ''}</g>`;
  o += deck(x0, mid - span / 2) + deck(mid + span / 2, x1);
  const drop = out3(broken) * 160, tilt = out3(broken) * 14;
  o += `<g transform="translate(0 ${f1(drop)}) rotate(${f1(tilt)} ${mid - span / 2} ${y})" opacity="${(1 - broken * 0.35).toFixed(2)}">${deck(mid - span / 2, mid + span / 2)}`;
  if (kind !== 'beam') o += `<path d="M${f1(mid - span / 2)} ${y - 6} Q${mid} ${f1(y - span * 0.75)} ${f1(mid + span / 2)} ${y - 6}" stroke="${c}" stroke-width="10" fill="none"/>`
    + Array.from({ length: 9 }, (_, i) => { const xx = mid - span / 2 + (i + 1) * span / 10, yy = y - 6 - Math.sin((i + 1) / 10 * Math.PI) * span * 0.37; return `<path d="M${f1(xx)} ${f1(yy)} V${y - 6}" stroke="${c}" stroke-width="3"/>`; }).join('');
  o += '</g>';
  if (lights) for (let px = x0 + 20; px < x1; px += 60) if (Math.abs(px - mid) > span / 2 || broken < 0.05) o += `<circle cx="${f1(px)}" cy="${y - 16}" r="3.5" fill="${P.window}" filter="url(#gbGlow)"/>`;
  if (fireK > 0) o += fire(mid + span * 0.2, y - span * 0.3, { s: 1.3, t, k: fireK }) + smoke(mid + span * 0.2, y - span * 0.4, { t, k: fireK, s: 1.4 });
  return o;
}
/** The bridge seen low from the water beside it: the deck runs from the top-left to the vanishing point (vx, vy), piers
 *  shrink into the distance. broken (0..1): the deck segment over the 3rd pier drops into the water. */
function bridgeLow(vx, vy, { broken = 0, lights = true, fireK = 0, t = 0, c = '#d9dee8' } = {}) {
  const top = (k) => [K0(-160, vx, k), K0(-120, vy - 6, k)], und = (k) => [K0(-160, vx, k), K0(200, vy + 4, k)];
  const wy = (k) => K0(1080, vy + 30, k), ks = [0, 0.18, 0.32, 0.44, 0.54, 0.62, 0.69, 0.75, 0.8, 0.84, 0.88, 0.91, 0.94];
  let o = '';
  const deck = shadeC(c, -0.5), pier = shadeC(c, -0.6), gid = uid('dk');
  o += `<defs><linearGradient id="${gid}" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="${shadeC(c, -0.38)}"/><stop offset="1" stop-color="${shadeC(c, -0.62)}"/></linearGradient></defs>`;
  ks.slice(1).forEach((k) => { const [x, y] = und(k), pw = 90 * (1 - k) + 6; o += `<rect x="${f1(x - pw / 2)}" y="${f1(y)}" width="${f1(pw)}" height="${f1(Math.max(0, wy(k) - y))}" fill="${pier}"/><rect x="${f1(x - pw / 2)}" y="${f1(y)}" width="${f1(pw * 0.25)}" height="${f1(Math.max(0, wy(k) - y))}" fill="#fff" opacity=".08"/>`; });
  const seg = (a, b) => { const [x1, y1] = top(a), [x2, y2] = top(b), [x3, y3] = und(b), [x4, y4] = und(a);
    return `M${f1(x1)} ${f1(y1)} L${f1(x2)} ${f1(y2)} L${f1(x3)} ${f1(y3)} L${f1(x4)} ${f1(y4)} Z`; };
  o += `<path d="${seg(0, 0.32)}" fill="url(#${gid})"/><path d="${seg(0.44, 1)}" fill="url(#${gid})"/>`;
  const drop = out3(broken) * 420;
  o += `<g transform="translate(0 ${f1(drop)}) rotate(${f1(broken * 18)} ${f1(top(0.38)[0])} ${f1(top(0.38)[1])})" opacity="${f1(1 - broken * 0.3)}"><path d="${seg(0.32, 0.44)}" fill="${deck}"/></g>`;
  o += `<path d="${seg(0, 1).split(' L').slice(0, 2).join(' L')}" stroke="${c}" stroke-width="4" opacity=".7"/>`;
  if (lights) for (let k = 0.04; k < 0.97; k += 0.06) if (k < 0.32 || k > 0.44 || broken < 0.05) { const [x, y] = top(k); o += `<circle cx="${f1(x)}" cy="${f1(y - 8 * (1 - k))}" r="${f1(5 * (1 - k) + 1.5)}" fill="${P.window}" filter="url(#gbGlow)"/>`; }
  if (fireK > 0) { const [fx, fy] = top(0.45); o += fire(fx, fy, { s: 1.6, t, k: fireK }) + smoke(fx, fy - 40, { t, k: fireK, s: 1.8 }); }
  return o;
}
/** The bridge from above: a road deck and a rail deck side by side across the frame, the arch over the middle,
 *  cars moving with t. broken (0..1): a gap opens in the middle of the road deck. */
function bridgeTop(x, y, w, { broken = 0, kind = 'rail', t = 0, c = '#d9dee8' } = {}) {
  const a = -14, L = w, gap = broken * 160;
  let o = `<g transform="translate(${x} ${y}) rotate(${a})">`;
  o += `<rect x="${f1(-L / 2)}" y="-40" width="${f1(L / 2 - gap / 2)}" height="44" fill="#3a3f49"/><rect x="${f1(gap / 2)}" y="-40" width="${f1(L / 2 - gap / 2)}" height="44" fill="#3a3f49"/>`;
  o += `<rect x="${f1(-L / 2)}" y="-19" width="${f1(L)}" height="2" fill="#f2f2f2" opacity=".45"/>`;
  if (kind !== 'beam') o += `<rect x="${f1(-L / 2)}" y="24" width="${f1(L)}" height="26" fill="#454c5e"/><rect x="${f1(-L / 2)}" y="31" width="${f1(L)}" height="2" fill="#8a93a6"/><rect x="${f1(-L / 2)}" y="41" width="${f1(L)}" height="2" fill="#8a93a6"/>`;
  o += `<path d="M-180 -52 Q0 -64 180 -52 M-180 62 Q0 74 180 62" stroke="${c}" stroke-width="6" fill="none"/>` + [-120, -60, 0, 60, 120].map((xx) => `<path d="M${xx} -56 V66" stroke="${c}" stroke-width="2" opacity=".6"/>`).join('');
  const r = rnd(5);
  for (let i = 0; i < 18; i++) { const lane = i % 2, sp = lane ? 140 : -140, xx = ((r() * L + t * sp) % L + L) % L - L / 2;
    if (Math.abs(xx) > gap / 2 + 20) o += `<rect x="${f1(xx - 12)}" y="${lane ? -14 : -34}" width="24" height="12" rx="3" fill="${i % 4 ? '#cfd5df' : P.amber}"/>`; }
  return o + '</g>';
}
const K0 = (a, b, k) => a + (b - a) * k;
const shadeC = (hex, amt) => { const n = parseInt(hex.slice(1), 16), f = (v) => Math.max(0, Math.min(255, Math.round(v + 255 * amt))); return '#' + [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(f).map((v) => v.toString(16).padStart(2, '0')).join(''); };
/** A road in perspective to a vanishing point (vx, vy): dashed centre line that moves with t. */
export function road(vx = 960, vy = 560, { bottomW = 1500, t = 0, speed = 1, c = '#3a3f49', line = '#f2f2f2' } = {}) {
  let o = `<path d="M${vx - 6} ${vy} L${vx + 6} ${vy} L${960 + bottomW / 2} 1080 L${960 - bottomW / 2} 1080 Z" fill="${c}"/>`;
  for (let i = 0; i < 12; i++) {
    const k = ((i / 12 + t * 0.12 * speed) % 1) ** 2, k2 = Math.min(1, k + 0.035);
    const yA = vy + (1080 - vy) * k, yB = vy + (1080 - vy) * k2, xA = vx + (960 - vx) * k, xB = vx + (960 - vx) * k2;
    o += `<path d="M${f1(xA)} ${f1(yA)} L${f1(xB)} ${f1(yB)}" stroke="${line}" stroke-width="${f1(2 + 10 * k)}" opacity=".85"/>`;
  }
  return o;
}
/** A lorry from the side: kind 'cargo' (box), 'tanker' (round tank), 'military' (canvas, olive). s = scale, facing -1 = left. */
export function truck(x, y, { kind = 'cargo', s = 1, color = '', facing = 1 } = {}) {
  const c = color || { cargo: '#cfd5df', tanker: '#d8dde6', military: '#4d5a3a' }[kind] || '#cfd5df';
  const body = kind === 'tanker' ? `<rect x="-150" y="-92" width="190" height="64" rx="32" fill="${c}"/>`
    : `<rect x="-160" y="-110" width="200" height="86" rx="${kind === 'military' ? 14 : 3}" fill="${c}"/>`;
  return `<g transform="translate(${x} ${y}) scale(${s * facing} ${s})">${body}<rect x="48" y="-86" width="62" height="62" rx="6" fill="${kind === 'military' ? '#3f4a30' : P.red}"/><rect x="72" y="-78" width="30" height="22" fill="#9fb6d8" opacity=".6"/>`
    + `<rect x="-160" y="-26" width="270" height="10" fill="#222"/>` + [-120, -70, 80].map((wx) => `<circle cx="${wx}" cy="-10" r="17" fill="#111"/><circle cx="${wx}" cy="-10" r="6" fill="#666"/>`).join('') + '</g>';
}
/** A ship from the side: kind 'cargo' (containers), 'tanker', 'warship' (grey, mast, gun), 'ferry' (white decks). */
export function ship(x, y, { kind = 'cargo', s = 1, color = '', facing = 1 } = {}) {
  const hull = color || { cargo: '#2b3346', tanker: '#7a2a2a', warship: '#59616f', ferry: '#e9edf3' }[kind] || '#2b3346';
  let o = `<path d="M-260 -40 H260 L230 0 H-235 Z" fill="${hull}"/>`;
  if (kind === 'cargo') for (let i = 0; i < 6; i++) o += `<rect x="${-200 + i * 62}" y="-82" width="56" height="40" fill="${['#c6503a', '#3c6fb4', '#d9a43a', '#6e7f95'][i % 4]}"/>`;
  if (kind === 'tanker') o += `<rect x="-210" y="-54" width="330" height="14" fill="#9b3a34"/>` + [-150, -60, 30].map((cx) => `<path d="M${cx - 20} -54 h40 v-10 h-40 Z" fill="#c9cfd8"/>`).join('');
  if (kind === 'warship') o += `<path d="M-120 -40 V-80 H60 V-40 Z M-40 -80 V-150 M-60 -128 H-20" fill="${hull}" stroke="${hull}" stroke-width="6"/><rect x="120" y="-56" width="60" height="16" fill="${hull}"/><path d="M150 -54 L230 -66" stroke="${hull}" stroke-width="6"/>`;
  if (kind === 'ferry') o += `<rect x="-200" y="-90" width="360" height="50" fill="#f2f4f8"/><rect x="-170" y="-120" width="260" height="30" fill="#f2f4f8"/>` + Array.from({ length: 11 }, (_, i) => `<rect x="${-190 + i * 32}" y="-76" width="18" height="12" fill="#3a4a64"/>`).join('') + `<rect x="40" y="-150" width="26" height="30" fill="${P.blue}"/>`;
  else if (kind !== 'warship') o += `<rect x="150" y="-120" width="70" height="80" fill="#e9edf3"/><rect x="160" y="-110" width="50" height="14" fill="#3a4a64"/>`;
  return `<g transform="translate(${x} ${y}) scale(${s * facing} ${s})">${o}</g>`;
}
/** A train from the side: a locomotive and n wagons (kind 'tank' = round fuel tank wagons, 'box' = goods wagons), facing right. */
export function train(x, y, { n = 6, s = 1, kind = 'tank', c = '#cfd5df' } = {}) {
  let o = `<rect x="0" y="-70" width="150" height="56" rx="8" fill="${P.red}"/><rect x="104" y="-62" width="34" height="20" fill="#9fb6d8" opacity=".6"/>`;
  for (let i = 0; i < n; i++) {
    const x0 = -(i + 1) * 170;
    o += kind === 'tank' ? `<rect x="${x0}" y="-62" width="160" height="44" rx="22" fill="${c}"/><rect x="${x0 + 70}" y="-70" width="20" height="10" fill="${c}"/>`
      : `<rect x="${x0}" y="-74" width="160" height="58" rx="3" fill="${c}"/>`;
    o += `<rect x="${x0}" y="-18" width="160" height="6" fill="#222"/>` + [x0 + 24, x0 + 136].map((wx) => `<circle cx="${wx}" cy="-8" r="9" fill="#111"/>`).join('');
  }
  o += [30, 120].map((wx) => `<circle cx="${wx}" cy="-8" r="10" fill="#111"/>`).join('');
  return `<g transform="translate(${x} ${y}) scale(${s})">${o}</g>`;
}
/** A construction crane (repairs): mast at x, standing on y, jib to the right, a hook line down to hookY. */
export function crane(x, y, { h = 420, jib = 360, hookY = 0, c = P.amber } = {}) {
  const top = y - h, hy = hookY || y - h * 0.3;
  let o = `<path d="M${x - 14} ${y} V${top} M${x + 14} ${y} V${top}" stroke="${c}" stroke-width="5"/>`;
  for (let yy = y; yy > top + 20; yy -= 36) o += `<path d="M${x - 14} ${yy} L${x + 14} ${yy - 36} M${x + 14} ${yy} L${x - 14} ${yy - 36}" stroke="${c}" stroke-width="2" opacity=".8"/>`;
  o += `<path d="M${x - 90} ${top} H${x + jib} M${x} ${top - 50} L${x + jib} ${top} M${x} ${top - 50} L${x - 90} ${top}" stroke="${c}" stroke-width="4" fill="none"/><rect x="${x - 110}" y="${top}" width="40" height="30" fill="${c}"/>`;
  return o + `<path d="M${x + jib * 0.8} ${top} V${hy}" stroke="#c9d0db" stroke-width="2"/><path d="M${x + jib * 0.8 - 8} ${hy} h16 l-8 14 Z" fill="#c9d0db"/>`;
}
/** A small fast sea drone (an explosive boat) at (x, y) racing along `dir` (1 right, -1 left), with a white wake. */
export function seaDrone(x, y, { s = 1, dir = -1, t = 0 } = {}) {
  let o = `<path d="M-50 -6 H40 L60 0 L40 6 H-50 Z" fill="#2b3346"/><rect x="-10" y="-14" width="22" height="8" fill="#3b4760"/>`;
  for (let i = 0; i < 6; i++) { const p = ((t * 2 + i / 6) % 1); o += `<ellipse cx="${f1(-60 - p * 160)}" cy="${f1(2)}" rx="${f1(10 + p * 26)}" ry="${f1(3 + p * 4)}" fill="#e9f1ff" opacity="${f1((1 - p) * 0.55)}"/>`; }
  return `<g transform="translate(${x} ${y}) scale(${s * -dir} ${s})">${o}</g>`;
}
/** A flat barge on the water (a floating screen in front of a bridge). */
export const barge = (x, y, { w = 220, c = '#2a3142' } = {}) => `<rect x="${x - w / 2}" y="${y - 26}" width="${w}" height="26" fill="${c}"/><rect x="${x - w / 2 + 20}" y="${y - 40}" width="${w - 40}" height="14" fill="${shadeP(c)}"/>`;
const shadeP = (c) => c === '#2a3142' ? '#363e52' : c;
/** A plane: kind 'airliner' (side view) or 'fighter' (top view, points along rot degrees). */
export function plane(x, y, { kind = 'fighter', s = 1, rot = 0, c = '#c9d0db' } = {}) {
  const shape = kind === 'airliner'
    ? `<path d="M-170 -10 Q-180 0 -170 10 H150 Q190 6 200 0 Q190 -6 150 -10 Z" fill="${c}"/><path d="M-20 0 L-80 60 H-50 L40 4 Z M-20 0 L-60 -46 H-36 L30 -4 Z M-150 -8 L-180 -50 H-160 L-120 -8 Z" fill="${c}"/>` + Array.from({ length: 12 }, (_, i) => `<rect x="${-120 + i * 20}" y="-4" width="8" height="5" fill="#3a4a64"/>`).join('')
    : `<path d="M120 0 L40 -14 L-10 -90 L-30 -90 L-10 -16 L-70 -12 L-90 -40 L-104 -40 L-96 -8 L-110 0 L-96 8 L-104 40 L-90 40 L-70 12 L-10 16 L-30 90 L-10 90 L40 14 Z" fill="${c}"/>`;
  return `<g transform="translate(${x} ${y}) rotate(${rot}) scale(${s})">${shape}</g>`;
}
/** A missile pointing along rot degrees, with a glowing exhaust. */
export const missile = (x, y, { rot = 0, s = 1, c = '#e6e9ef' } = {}) =>
  `<g transform="translate(${x} ${y}) rotate(${rot}) scale(${s})"><path d="M-60 -6 H40 L62 0 L40 6 H-60 Z M-60 -6 L-74 -18 H-62 L-48 -6 Z M-60 6 L-74 18 H-62 L-48 6 Z" fill="${c}"/><circle cx="-70" cy="0" r="9" fill="${P.glow}" filter="url(#gbGlow)"/></g>`;
/** A glowing streak from (x1, y1) to (x2, y2), drawn up to k (a missile or drone path at night). */
export function trail(x1, y1, x2, y2, k = 1, { c = P.glow, bend = 0.15 } = {}) {
  const mx = (x1 + x2) / 2 - (y2 - y1) * bend, my = (y1 + y2) / 2 + (x2 - x1) * bend;
  const d = `M${x1} ${y1} Q${f1(mx)} ${f1(my)} ${x2} ${y2}`, kk = cl(k);
  const hx = (1 - kk) ** 2 * x1 + 2 * (1 - kk) * kk * mx + kk * kk * x2, hy = (1 - kk) ** 2 * y1 + 2 * (1 - kk) * kk * my + kk * kk * y2;
  return draw(d, k, { c, w: 3, glow: true, op: 0.85 }) + (k > 0 && k < 1 ? `<circle cx="${f1(hx)}" cy="${f1(hy)}" r="6" fill="#fff" filter="url(#gbGlow)"/>` : '');
}
/** A delta-wing attack drone, top view, pointing along rot. */
export const drone = (x, y, { rot = 0, s = 1, c = '#c9d0db' } = {}) =>
  `<g transform="translate(${x} ${y}) rotate(${rot}) scale(${s})"><path d="M50 0 L-40 -50 L-30 -6 L-50 -4 L-50 4 L-30 6 L-40 50 Z" fill="${c}"/></g>`;
export const tank = (x, y, { s = 1, c = '#4d5a3a', facing = 1 } = {}) =>
  `<g transform="translate(${x} ${y}) scale(${s * facing} ${s})"><rect x="-90" y="-34" width="180" height="34" rx="16" fill="#2a2f25"/><path d="M-70 -34 L-50 -62 H50 L70 -34 Z" fill="${c}"/><rect x="-20" y="-84" width="70" height="26" rx="8" fill="${c}"/><rect x="40" y="-76" width="110" height="9" fill="${c}"/></g>`;
/** A soldier silhouette standing (s = scale). */
export const soldier = (x, y, { s = 1, c = '#0b111c' } = {}) =>
  `<g transform="translate(${x} ${y}) scale(${s})"><circle cx="0" cy="-150" r="16" fill="${c}"/><path d="M-18 -168 Q0 -186 18 -168 Z" fill="${c}"/><path d="M-22 -132 H22 L26 -60 H14 L12 0 H2 L0 -56 L-2 0 H-12 L-14 -60 H-26 Z" fill="${c}"/><path d="M22 -120 L52 -90" stroke="${c}" stroke-width="7"/></g>`;
/** A faceless head-and-shoulders bust (an official, an analyst) with a tie; halo = a soft ring behind. */
export function person(x, y, { s = 1, tie = P.red, suit = '#151c2a', halo = false, line = '#3b4760' } = {}) {
  return `<g transform="translate(${x} ${y}) scale(${s})">` + (halo ? `<circle cx="0" cy="-230" r="175" fill="none" stroke="${line}" stroke-width="2"/><circle cx="0" cy="-230" r="175" fill="${P.blue}" opacity=".06"/>` : '')
    + `<path d="M-200 0 Q-190 -130 -60 -150 L0 -120 L60 -150 Q190 -130 200 0 Z" fill="${suit}" stroke="${line}" stroke-width="2"/><path d="M-40 -150 L0 -110 L40 -150 Z" fill="#e9edf3"/>`
    + `<path d="M0 -112 L-12 -94 L0 -20 L12 -94 Z" fill="${tie}"/><ellipse cx="0" cy="-230" rx="72" ry="90" fill="${suit}" stroke="${line}" stroke-width="2"/><rect x="-30" y="-160" width="60" height="30" fill="${suit}"/></g>`;
}
/** A crowd of small silhouettes along y (n people). */
export function crowd(x0, x1, y, { n = 20, s = 1, seed = 9, c = '#0b111c' } = {}) {
  const r = rnd(seed); let o = '';
  for (let i = 0; i < n; i++) { const x = x0 + (i + r() * 0.6) * (x1 - x0) / n, h = (70 + r() * 30) * s; o += `<circle cx="${f1(x)}" cy="${f1(y - h)}" r="${f1(12 * s)}" fill="${c}"/><path d="M${f1(x - 18 * s)} ${y} Q${f1(x)} ${f1(y - h * 1.1)} ${f1(x + 18 * s)} ${y} Z" fill="${c}"/>`; }
  return o;
}
/** A negotiating table seen a little from above, with a flag card at each seat (codes). A map can lie on it. */
export function table(x, y, { w = 1200, seats = ['ru', 'us', 'ua'], k = 1 } = {}) {
  let o = `<path d="M${x - w / 2} ${y} L${x - w / 2 + 120} ${y - 180} H${x + w / 2 - 120} L${x + w / 2} ${y} Z" fill="#3a2c22"/><rect x="${x - w / 2}" y="${y}" width="${w}" height="24" fill="#2a2019"/>`;
  seats.forEach((code, i) => {
    const sx = x - w / 2 + 180 + i * (w - 360) / Math.max(1, seats.length - 1);
    o += fade(`<circle cx="${f1(sx)}" cy="${y - 250}" r="34" fill="#0b111c"/><path d="M${f1(sx - 70)} ${y - 150} Q${f1(sx)} ${y - 260} ${f1(sx + 70)} ${y - 150} Z" fill="#0b111c"/>`
      + flag(sx - 22, y - 170, 44, code), (k - i * 0.15) * 3);
  });
  return o;
}
const FLAG = {
  ua: ['h', '#0057b7', '#ffd700'], ru: ['h', '#ffffff', '#0039a6', '#d52b1e'], pl: ['h', '#ffffff', '#dc143c'], de: ['h', '#000000', '#dd0000', '#ffce00'],
  fr: ['v', '#0055a4', '#ffffff', '#ef4135'], it: ['v', '#009246', '#ffffff', '#ce2b37'], nl: ['h', '#ae1c28', '#ffffff', '#21468b'],
  ee: ['h', '#0072ce', '#000000', '#ffffff'], lt: ['h', '#fdb913', '#006a44', '#c1272d'], lv: ['h', '#9e3039', '#ffffff', '#9e3039'],
  be: ['v', '#000000', '#fdda24', '#ef3340'], ie: ['v', '#169b62', '#ffffff', '#ff883e'], ro: ['v', '#002b7f', '#fcd116', '#ce1126'],
  hu: ['h', '#ce2939', '#ffffff', '#477050'], at: ['h', '#ed2939', '#ffffff', '#ed2939'], bg: ['h', '#ffffff', '#00966e', '#d62612'],
  ir: ['h', '#239f40', '#ffffff', '#da0000'], in: ['h', '#ff9933', '#ffffff', '#138808'], by: ['h', '#c8313e', '#c8313e', '#4aa657'],
  sk: ['h', '#ffffff', '#0b4ea2', '#ee1c25'], cz: ['h', '#ffffff', '#d7141a'], md: ['v', '#003da5', '#ffd200', '#cc092f'],
  ye: ['h', '#ce1126', '#ffffff', '#000000'], sy: ['h', '#ce1126', '#ffffff', '#000000'], iq: ['h', '#ce1126', '#ffffff', '#000000'],
  eg: ['h', '#ce1126', '#ffffff', '#000000'], am: ['h', '#d90012', '#0033a0', '#f2a800'], az: ['h', '#00b5e2', '#ef3340', '#509e2f'],
};
/** A flag w px wide (2:3). Codes: ua ru us uk pl de fr it nl ee lt lv fi se no dk be ie ro hu at bg cn jp ca eu nato tr ir il in pk
 *  kz ge sa ae kp kr by sk cz md ye sy iq eg am az; anything else draws a grey card with the code. */
export function flag(x, y, w, code, { wave = 0 } = {}) {
  const h = w * 2 / 3, c = String(code).toLowerCase(), id = uid('fl');
  const box = (inner) => `<g transform="translate(${f1(x)} ${f1(y)})${wave ? ` skewY(${f1(wave)})` : ''}"><clipPath id="${id}"><rect width="${f1(w)}" height="${f1(h)}" rx="${f1(w * 0.06)}"/></clipPath><g clip-path="url(#${id})">${inner}</g><rect width="${f1(w)}" height="${f1(h)}" rx="${f1(w * 0.06)}" fill="none" stroke="#000" stroke-opacity=".25"/></g>`;
  const R = (a, b, cw, ch, col) => `<rect x="${f1(a)}" y="${f1(b)}" width="${f1(cw)}" height="${f1(ch)}" fill="${col}"/>`;
  if (FLAG[c]) { const [o, ...cols] = FLAG[c]; return box(cols.map((col, i) => o === 'h' ? R(0, i * h / cols.length, w, h / cols.length + 0.5, col) : R(i * w / cols.length, 0, w / cols.length + 0.5, h, col)).join('')); }
  const cross = (bg, fg, edge) => R(0, 0, w, h, bg) + (edge ? R(w * 0.28, 0, w * 0.2, h, edge) + R(0, h * 0.4, w, h * 0.2, edge) : '') + R(w * 0.32, 0, w * 0.12, h, fg) + R(0, h * 0.44, w, h * 0.12, fg);
  const inner = {
    fi: cross('#ffffff', '#003580'), se: cross('#006aa7', '#fecc00'), dk: cross('#c8102e', '#ffffff'), no: cross('#ba0c2f', '#00205b', '#ffffff'),
    us: Array.from({ length: 7 }, (_, i) => R(0, i * 2 * h / 13, w, h / 13, '#b22234')).join('') + R(0, 0, w * 0.42, h * 7 / 13, '#3c3b6e')
      + Array.from({ length: 12 }, (_, i) => `<circle cx="${f1(w * 0.05 + (i % 4) * w * 0.1)}" cy="${f1(h * 0.08 + Math.floor(i / 4) * h * 0.15)}" r="${f1(w * 0.018)}" fill="#fff"/>`).join(''),
    uk: R(0, 0, w, h, '#012169') + `<path d="M0 0 L${w} ${h} M${w} 0 L0 ${h}" stroke="#fff" stroke-width="${f1(h * 0.2)}"/><path d="M0 0 L${w} ${h} M${w} 0 L0 ${h}" stroke="#c8102e" stroke-width="${f1(h * 0.07)}"/>` + R(w * 0.4, 0, w * 0.2, h, '#fff') + R(0, h * 0.34, w, h * 0.32, '#fff') + R(w * 0.44, 0, w * 0.12, h, '#c8102e') + R(0, h * 0.4, w, h * 0.2, '#c8102e'),
    cn: R(0, 0, w, h, '#de2910') + starShape(w * 0.17, h * 0.27, h * 0.16, '#ffde00') + [[0.33, 0.1], [0.4, 0.2], [0.4, 0.35], [0.33, 0.45]].map(([a, b]) => starShape(w * a, h * b, h * 0.05, '#ffde00')).join(''),
    jp: R(0, 0, w, h, '#fff') + `<circle cx="${f1(w / 2)}" cy="${f1(h / 2)}" r="${f1(h * 0.3)}" fill="#bc002d"/>`,
    kr: R(0, 0, w, h, '#fff') + `<circle cx="${f1(w / 2)}" cy="${f1(h / 2)}" r="${f1(h * 0.25)}" fill="#cd2e3a"/><path d="M${f1(w / 2 - h * 0.25)} ${f1(h / 2)} A ${f1(h * 0.25)} ${f1(h * 0.25)} 0 0 0 ${f1(w / 2 + h * 0.25)} ${f1(h / 2)} Z" fill="#0047a0"/>`,
    kp: R(0, 0, w, h, '#024fa2') + R(0, h * 0.17, w, h * 0.66, '#fff') + R(0, h * 0.21, w, h * 0.58, '#ed1c27') + `<circle cx="${f1(w * 0.36)}" cy="${f1(h / 2)}" r="${f1(h * 0.2)}" fill="#fff"/>` + starShape(w * 0.36, h / 2, h * 0.18, '#ed1c27'),
    ca: R(0, 0, w, h, '#fff') + R(0, 0, w * 0.25, h, '#d52b1e') + R(w * 0.75, 0, w * 0.25, h, '#d52b1e') + starShape(w / 2, h * 0.48, h * 0.26, '#d52b1e'),
    eu: R(0, 0, w, h, '#003399') + Array.from({ length: 12 }, (_, i) => starShape(w / 2 + Math.cos(i * Math.PI / 6) * h * 0.32, h / 2 + Math.sin(i * Math.PI / 6) * h * 0.32, h * 0.05, '#ffcc00')).join(''),
    nato: R(0, 0, w, h, '#004990') + `<circle cx="${f1(w / 2)}" cy="${f1(h / 2)}" r="${f1(h * 0.2)}" fill="none" stroke="#fff" stroke-width="${f1(h * 0.03)}"/>` + starShape(w / 2, h / 2, h * 0.3, '#fff'),
    tr: R(0, 0, w, h, '#e30a17') + `<circle cx="${f1(w * 0.38)}" cy="${f1(h / 2)}" r="${f1(h * 0.25)}" fill="#fff"/><circle cx="${f1(w * 0.43)}" cy="${f1(h / 2)}" r="${f1(h * 0.2)}" fill="#e30a17"/>` + starShape(w * 0.6, h / 2, h * 0.1, '#fff'),
    il: R(0, 0, w, h, '#fff') + R(0, h * 0.1, w, h * 0.12, '#0038b8') + R(0, h * 0.78, w, h * 0.12, '#0038b8') + `<path d="M${f1(w / 2)} ${f1(h * 0.32)} l${f1(h * 0.16)} ${f1(h * 0.28)} h${f1(-h * 0.32)} Z M${f1(w / 2)} ${f1(h * 0.68)} l${f1(h * 0.16)} ${f1(-h * 0.28)} h${f1(-h * 0.32)} Z" fill="none" stroke="#0038b8" stroke-width="${f1(h * 0.03)}"/>`,
    pk: R(0, 0, w, h, '#01411c') + R(0, 0, w * 0.25, h, '#fff') + `<circle cx="${f1(w * 0.6)}" cy="${f1(h / 2)}" r="${f1(h * 0.24)}" fill="#fff"/><circle cx="${f1(w * 0.65)}" cy="${f1(h * 0.45)}" r="${f1(h * 0.21)}" fill="#01411c"/>` + starShape(w * 0.7, h * 0.36, h * 0.07, '#fff'),
    kz: R(0, 0, w, h, '#00afca') + `<circle cx="${f1(w / 2)}" cy="${f1(h * 0.45)}" r="${f1(h * 0.16)}" fill="#fec50c"/>`,
    ge: R(0, 0, w, h, '#fff') + R(w * 0.42, 0, w * 0.16, h, '#ff0000') + R(0, h * 0.38, w, h * 0.24, '#ff0000'),
    sa: R(0, 0, w, h, '#006c35') + R(w * 0.2, h * 0.62, w * 0.6, h * 0.04, '#fff'),
    ae: R(0, 0, w, h / 3, '#00732f') + R(0, h / 3, w, h / 3, '#fff') + R(0, 2 * h / 3, w, h / 3, '#000') + R(0, 0, w * 0.25, h, '#ff0000'),
  }[c === 'gb' ? 'uk' : c];
  return box(inner || R(0, 0, w, h, '#3b4760') + `<text x="${f1(w / 2)}" y="${f1(h * 0.66)}" font-family="'GB Sans'" font-weight="800" font-size="${f1(h * 0.42)}" fill="#fff" text-anchor="middle">${esc(c.toUpperCase())}</text>`);
}
/** A flag on a pole, waving gently with t. (x, yTop) = top of the pole; h = pole height. */
export const flagPole = (x, yTop, h, code, { t = 0, w = 0 } = {}) => {
  const fw = w || h * 0.55;
  return `<rect x="${x - 2}" y="${yTop - h}" width="4" height="${h}" fill="#c9d0db"/>` + flag(x + 2, yTop - h, fw, code, { wave: Math.sin(t * 2) * 3 });
};
/** Flames at (x, y) (their base), flickering with t; k grows them. Layered tongues: orange outside, amber, a pale core. */
export function fire(x, y, { s = 1, t = 0, k = 1, seed = 1 } = {}) {
  if (k <= 0) return '';
  const kk = out3(k);
  let o = `<circle cx="${x}" cy="${f1(y - 40 * s)}" r="${f1(120 * s * kk)}" fill="${P.orange}" opacity=".32" filter="url(#gbSoft)"/>`;
  const tongue = (ox, hh, ww, ph) => {
    const tip = x + ox + Math.sin(ph) * ww * 0.5, top = y - hh;
    return `M${f1(x + ox - ww)} ${y} C${f1(x + ox - ww * 1.1)} ${f1(y - hh * 0.45)} ${f1(tip - ww * 0.2)} ${f1(top + hh * 0.3)} ${f1(tip)} ${f1(top)}`
      + ` C${f1(tip + ww * 0.25)} ${f1(top + hh * 0.35)} ${f1(x + ox + ww * 1.1)} ${f1(y - hh * 0.45)} ${f1(x + ox + ww)} ${y} Z`;
  };
  const layers = [[P.orange, 1.0, 0.95], [P.amber, 0.72, 0.95], ['#ffe9b0', 0.42, 0.9]];
  for (const [c, sc, op] of layers) {
    let d = '';
    for (let i = 0; i < 5; i++) {
      const ph = t * (6 + i * 1.3) + seed * 2.1 + i * 1.7, hh = (95 + 35 * Math.sin(ph) + (i === 2 ? 40 : 0)) * s * kk * sc;
      d += tongue((i - 2) * 22 * s * sc, hh, 26 * s * sc, ph);
    }
    o += `<path d="${d}" fill="${c}" opacity="${op}"/>`;
  }
  return o;
}
/** Rising dark smoke puffs from (x, y), moving with t. */
export function smoke(x, y, { s = 1, t = 0, k = 1, seed = 2, n = 7, c = '#1b1d22' } = {}) {
  if (k <= 0) return ''; let o = '';
  for (let i = 0; i < n; i++) { const p = ((t * 0.22 + i / n + seed * 0.13) % 1), r = (30 + p * 90) * s; o += `<circle cx="${f1(x + Math.sin(i * 1.7 + seed) * 30 * s + p * 60 * s)}" cy="${f1(y - p * 360 * s)}" r="${f1(r)}" fill="${c}" opacity="${f1((1 - p) * 0.75 * k)}"/>`; }
  return o;
}
/** An explosion burst at (x, y): k 0..1 (a flash ring that grows and fades, debris sparks). */
export function blast(x, y, k, { s = 1 } = {}) {
  if (k <= 0 || k >= 1) return '';
  const r = out3(k) * 160 * s; let o = `<circle cx="${x}" cy="${y}" r="${f1(r * 1.4)}" fill="${P.glow}" opacity="${f1((1 - k) * 0.6)}" filter="url(#gbSoft)"/><circle cx="${x}" cy="${y}" r="${f1(r)}" fill="none" stroke="#fff" stroke-width="${f1(10 * (1 - k))}" opacity="${f1(1 - k)}"/>`;
  for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6 + 0.3; o += `<circle cx="${f1(x + Math.cos(a) * r * 1.2)}" cy="${f1(y + Math.sin(a) * r * 1.2)}" r="${f1(5 * s)}" fill="${P.amber}" opacity="${f1(1 - k)}"/>`; }
  return o;
}
/** A searchlight beam from (x, y) at angle deg (0 = straight up), sweeping if you animate deg. */
export const searchlight = (x, y, deg = 0, { len = 900, c = '#cfe0ff' } = {}) =>
  `<g transform="translate(${x} ${y}) rotate(${deg})" opacity=".18"><path d="M-6 0 L-110 ${-len} L110 ${-len} L6 0 Z" fill="${c}" filter="url(#gbBlur)"/></g>`;

// ---- info -------------------------------------------------------------------------------------------------------
const IC = {
  factory: 'M4 42V22l10 6v-6l10 6v-6l10 6V8h6v34Z', fuel: 'M8 42V8h18v34Z M8 20h18 M26 14l8 6v16a3 3 0 0 0 6 0V18l-5-5',
  power: 'M24 6v16 M14 12a14 14 0 1 0 20 0', bolt: 'M27 4L10 27h12l-3 17 17-24H24Z', shield: 'M24 4l16 6v12c0 10-7 17-16 22C15 39 8 32 8 22V10Z',
  check: 'M12 25l8 8 16-17', warning: 'M24 6l20 36H4Z M24 19v11 M24 35v1', ship: 'M4 32h40l-5 9H9Z M10 32V22h22v10 M18 22v-8h8v8',
  truck: 'M4 12h24v22H4Z M28 20h9l7 8v6H28 M12 38a4 4 0 1 0 0-.1 M36 38a4 4 0 1 0 0-.1', plane: 'M44 24L6 10l6 14-6 14Z M18 24h10',
  drone: 'M42 24L8 8l6 16-6 16Z', missile: 'M8 40L32 16 M30 10l8 0 0 8-6 6-8-8Z M8 40l2-8 6 6Z', bridge: 'M2 30h44 M6 30v12 M42 30v12 M8 30Q24 6 40 30 M16 30v-9 M24 30V18 M32 30v-9',
  money: 'M4 14h40v20H4Z M24 18a6 6 0 1 0 0.1 0 M10 24h2 M36 24h2', law: 'M24 6v34 M14 42h20 M8 14h32 M8 14l-5 12h10Z M40 14l-5 12h10Z',
  calendar: 'M6 10h36v32H6Z M6 18h36 M15 5v9 M33 5v9', ban: 'M24 4a20 20 0 1 0 .1 0 M10 10l28 28', mute: 'M6 18h8l10-8v28l-10-8H6Z M32 18l10 12 M42 18L32 30',
  flame: 'M24 44c-9 0-14-6-14-13 0-8 8-12 8-21 6 4 7 9 7 12 2-2 3-5 3-7 6 5 10 10 10 16 0 7-5 13-14 13Z', lock: 'M10 22h28v20H10Z M16 22v-7a8 8 0 0 1 16 0v7',
  chip: 'M14 14h20v20H14Z M18 8v6 M24 8v6 M30 8v6 M18 34v6 M24 34v6 M30 34v6 M8 18h6 M8 24h6 M8 30h6 M34 18h6 M34 24h6 M34 30h6',
  people: 'M16 20a6 6 0 1 0 .1 0 M4 40c0-8 5-12 12-12s12 4 12 12 M32 18a5 5 0 1 0 .1 0 M30 28c6 0 12 3 14 12', rail: 'M12 6h24v26H12Z M12 22h24 M16 38l-6 6 M32 38l6 6 M18 32v6 M30 32v6',
  clock: 'M24 4a20 20 0 1 0 .1 0 M24 12v12l8 5', target: 'M24 4a20 20 0 1 0 .1 0 M24 13a11 11 0 1 0 .1 0 M24 22a2 2 0 1 0 .1 0', oil: 'M24 4C18 14 12 22 12 30a12 12 0 0 0 24 0c0-8-6-16-12-26Z',
  building: 'M8 42V10h20v32 M28 20h12v22 M14 16h4 M14 24h4 M14 32h4', eye: 'M2 24C10 12 38 12 46 24 38 36 10 36 2 24Z M24 18a6 6 0 1 0 .1 0',
  link: 'M20 28l8-8 M18 22l-6 6a6 6 0 0 0 8 8l6-6 M30 26l6-6a6 6 0 0 0-8-8l-6 6', radar: 'M24 24L40 8 M24 4a20 20 0 1 0 20 20 M24 14a10 10 0 1 0 10 10',
  anchor: 'M24 10a4 4 0 1 0 .1 0 M24 14v28 M14 22h20 M8 30c2 8 8 12 16 12s14-4 16-12', globe: 'M24 4a20 20 0 1 0 .1 0 M4 24h40 M24 4c-8 8-8 32 0 40 M24 4c8 8 8 32 0 40',
  document: 'M10 4h20l8 8v32H10Z M30 4v8h8 M16 22h16 M16 30h16 M16 38h10', hourglass: 'M12 4h24 M12 44h24 M14 4c0 12 20 12 20 20S14 32 14 44 M34 4c0 12-20 12-20 20s20 8 20 20',
  tank: 'M4 34h40v8H4Z M10 34l4-10h20l4 10 M20 24v-6h10v6 M30 20h14', soldier: 'M24 6a5 5 0 1 0 .1 0 M16 44l4-20h8l4 20 M14 20h20', satellite: 'M14 14l20 20 M10 18l8-8 10 10-8 8Z M30 38l8-8 M34 30a8 8 0 0 1-4 8',
  handshake: 'M4 20l10-8 10 6 10-6 10 8 M10 26l8 8 4-2 4 4 4-2 4 4 6-8', speech: 'M6 8h36v24H20l-10 8v-8H6Z', heat: 'M24 44c-9 0-14-6-14-13 0-8 8-12 8-21 6 4 7 9 7 12 2-2 3-5 3-7 6 5 10 10 10 16 0 7-5 13-14 13Z',
  snow: 'M24 4v40 M6 14l36 20 M6 34l36-20', water: 'M24 6c-8 12-14 20-14 26a14 14 0 0 0 28 0c0-6-6-14-14-26Z', road: 'M18 4L8 44 M30 4l10 40 M24 8v6 M24 20v8 M24 34v8',
  star: 'M24 4l6 13 14 2-10 10 2 14-12-7-12 7 2-14L4 19l14-2Z', food: 'M6 20h36l-4 22H10Z M12 20l6-12 M36 20l-6-12 M16 28v8 M24 28v8 M32 28v8',
  car: 'M4 30l4-10 8-6h16l8 6 4 10v8H4Z M8 22h32 M13 38a4 4 0 1 0 .1 0 M35 38a4 4 0 1 0 .1 0', train: 'M10 6h28v30H10Z M10 22h28 M16 36l-6 8 M32 36l6 8 M16 28h2 M30 28h2', bank: 'M4 18L24 6l20 12Z M8 22v16 M18 22v16 M30 22v16 M40 22v16 M4 42h40',
};
/** The icon names (B.ICONS lists them): factory fuel power bolt shield check warning ship truck plane drone missile bridge
 *  money law calendar ban mute flame lock chip people rail clock target oil building eye link radar anchor globe document
 *  hourglass tank soldier satellite handshake speech heat snow water road star bank food car train */
export const ICONS = Object.keys(IC);
/** A line icon (48-unit grid) centred on (x, y), drawn on with k. */
export const icon = (name, x, y, { s = 1.4, c = P.amber, w = 3, k = 1 } = {}) => k <= 0 ? '' :
  `<g transform="translate(${f1(x - 24 * s)} ${f1(y - 24 * s)}) scale(${s})">${draw(IC[name] || IC.target, k, { c, w: w / s * 1.4 })}</g>`;
/** A dark tile with an icon, a CAPS label and a small sub line (one of the items a sentence lists). */
export function iconTile(x, y, name, label, { subText = '', w = 300, h = 220, c = P.amber, k = 1, hot = false } = {}) {
  return rise(`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="10" fill="${P.card}" stroke="${hot ? c : P.line}" stroke-width="${hot ? 3 : 1.5}"/>`
    + icon(name, x + w / 2, y + h * 0.36, { s: 1.5, c, k: k * 1.5 }) + text(x + w / 2, y + h * 0.72, label, { size: 30, font: 'GB Head', upper: true, anchor: 'middle', spacing: 1 })
    + (subText ? text(x + w / 2, y + h * 0.86, subText, { size: 14, weight: 800, spacing: 2, upper: true, anchor: 'middle', color: P.mute }) : ''), k, 30);
}
/** A grid of the same icon (how many factories, drones, ships): lit = how many are coloured (the rest dim); k fills in. */
export function iconGrid(x, y, name, { cols = 10, rows = 3, gap = 70, s = 0.9, c = P.amber, dim = '#3a4457', lit = Infinity, k = 1 } = {}) {
  let o = ''; const n = cols * rows, shown = Math.ceil(n * cl(k));
  for (let i = 0; i < shown; i++) o += icon(name, x + (i % cols) * gap, y + Math.floor(i / cols) * gap, { s, c: i < lit ? c : dim, w: 2.6 });
  return o;
}
/** A field of small squares/dots: n of them, the first `hot` in colour (1,118 warheads; 9 in 10 cars). */
export function dotField(x, y, w, h, n, { hot = 0, c = P.blue, hotC = P.amber, size = 6, k = 1 } = {}) {
  const cols = Math.ceil(Math.sqrt(n * w / h)), g = w / cols; let o = '';
  for (let i = 0; i < Math.ceil(n * cl(k)); i++) o += `<rect x="${f1(x + (i % cols) * g)}" y="${f1(y + Math.floor(i / cols) * g)}" width="${size}" height="${size}" fill="${i < hot ? hotC : c}" opacity=".9"/>`;
  return o;
}
/** A month calendar. first = weekday of the 1st (0 = Monday); marks = {day: 'x' | 'fill' | 'ring'}; k shows the marks one by one. */
export function calendar(x, y, { month = 'NOVEMBER', year = '', days = 30, first = 5, marks = {}, cell = 64, k = 1 } = {}) {
  let o = `<rect x="${x}" y="${y}" width="${cell * 7 + 40}" height="${cell * 7 + 70}" rx="12" fill="${P.card}" stroke="${P.line}"/>`
    + icon('calendar', x + 40, y + 42, { s: 0.6, c: P.amber, w: 2.4 }) + text(x + 66, y + 54, `${month} ${year}`, { size: 34, font: 'GB Head', upper: true });
  ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'].forEach((d, i) => { o += text(x + 20 + i * cell + cell / 2, y + 96, d, { size: 13, weight: 800, spacing: 2, anchor: 'middle', color: P.mute }); });
  const keys = Object.keys(marks).map(Number).sort((a, b) => a - b);
  for (let d = 1; d <= days; d++) {
    const i = d - 1 + first, cx = x + 20 + (i % 7) * cell + cell / 2, cy = y + 140 + Math.floor(i / 7) * cell, m = marks[d], on = m && keys.indexOf(d) < keys.length * cl(k);
    if (on && m === 'fill') o += `<rect x="${f1(cx - cell * 0.42)}" y="${f1(cy - cell * 0.5)}" width="${f1(cell * 0.84)}" height="${f1(cell * 0.8)}" rx="6" fill="${P.amber}"/>`;
    if (on && m === 'x') o += `<rect x="${f1(cx - cell * 0.42)}" y="${f1(cy - cell * 0.5)}" width="${f1(cell * 0.84)}" height="${f1(cell * 0.8)}" rx="6" fill="${P.red}" fill-opacity=".18" stroke="${P.red}" stroke-width="2"/>`;
    o += text(cx, cy, d, { size: 24, weight: 800, anchor: 'middle', color: on && m === 'fill' ? '#16120a' : '#dfe4ec' });
    if (on && m === 'x') o += `<path d="M${f1(cx + 8)} ${f1(cy - 30)} l12 12 M${f1(cx + 20)} ${f1(cy - 30)} l-12 12" stroke="${P.red}" stroke-width="3"/>`;
    if (on && m === 'ring') o += `<circle cx="${f1(cx)}" cy="${f1(cy - 9)}" r="${f1(cell * 0.4)}" fill="none" stroke="${P.amber}" stroke-width="3"/>`;
  }
  return o;
}
/** A tear-off desk calendar page: top (red band: month or year) and big (day number or month). k flips it in. */
export function tearDate(x, y, top, big, { w = 300, k = 1 } = {}) {
  const h = w * 1.1;
  return pop(`<g filter="url(#gbShadow)"><rect x="${x - w / 2}" y="${y - h / 2}" width="${w}" height="${h}" rx="14" fill="#f3f1ec"/><path d="M${x - w / 2} ${y - h / 2 + 14} a14 14 0 0 1 14 -14 h${w - 28} a14 14 0 0 1 14 14 v${f1(h * 0.22)} h${-w} Z" fill="${P.red}"/></g>`
    + text(x, y - h / 2 + h * 0.17, top, { size: w * 0.17, font: 'GB Head', upper: true, anchor: 'middle', spacing: 2 })
    + text(x, y + h * 0.3, big, { size: w * 0.5, font: 'GB Head', upper: true, anchor: 'middle', color: '#1d1f24' }), k, x, y);
}
/** A round timer ring: frac 0..1 of the ring lit, the text in the middle (0:34), a small label under it. */
export function timer(x, y, { r = 170, frac = 1, label = '', value = '', c = P.red } = {}) {
  let o = `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="#1f2838" stroke-width="16"/>`;
  for (let i = 0; i < 60; i++) { const a = i * Math.PI / 30; o += `<path d="M${f1(x + Math.cos(a) * (r + 22))} ${f1(y + Math.sin(a) * (r + 22))} L${f1(x + Math.cos(a) * (r + (i % 5 ? 28 : 36)))} ${f1(y + Math.sin(a) * (r + (i % 5 ? 28 : 36)))}" stroke="#3b4760" stroke-width="2"/>`; }
  const L = 2 * Math.PI * r;
  o += `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="${c}" stroke-width="16" stroke-dasharray="${f1(L * cl(frac))} ${f1(L)}" transform="rotate(-90 ${x} ${y})" stroke-linecap="round" filter="url(#gbGlow)"/>`;
  return o + text(x, y + r * 0.22, value, { size: r * 0.62, font: 'GB Head', anchor: 'middle' }) + (label ? text(x, y + r * 0.5, label, { size: 16, weight: 800, spacing: 3, upper: true, anchor: 'middle', color: P.amber }) : '');
}
/** A half-round gauge with a needle at frac (0..1): pressure, fuel, risk. */
export function gauge(x, y, { r = 160, frac = 0.5, c = P.amber, label = '' } = {}) {
  const a = Math.PI * (1 - cl(frac));
  return `<path d="M${x - r} ${y} A ${r} ${r} 0 0 1 ${x + r} ${y}" stroke="#2a3446" stroke-width="22" fill="none"/>`
    + `<path d="M${x - r} ${y} A ${r} ${r} 0 0 1 ${f1(x + Math.cos(a) * r)} ${f1(y - Math.sin(a) * r)}" stroke="${c}" stroke-width="22" fill="none"/>`
    + `<path d="M${x} ${y} L${f1(x + Math.cos(a) * r * 0.85)} ${f1(y - Math.sin(a) * r * 0.85)}" stroke="#fff" stroke-width="5"/><circle cx="${x}" cy="${y}" r="10" fill="#fff"/>` + (label ? sub(x, y + 50, label, { anchor: 'middle' }) : '');
}
/** A horizontal bar (distance, time, money): frac 0..1 of w filled; striped for "not yet / estimated". */
export function bar(x, y, w, { frac = 1, h = 34, c = P.red, label = '', value = '', striped = false, k = 1 } = {}) {
  const ww = w * cl(frac) * out3(k);
  return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="4" fill="#1b2331"/><rect x="${x}" y="${y}" width="${f1(ww)}" height="${h}" rx="4" fill="${c}" fill-opacity=".85"/>`
    + (striped ? `<rect x="${x}" y="${y}" width="${f1(ww)}" height="${h}" fill="url(#gbStripe)"/>` : '')
    + (label ? text(x + 14, y + h * 0.68, label, { size: 16, weight: 800, spacing: 2, upper: true, color: '#fff' }) : '')
    + (value && k > 0.6 ? chip(x + ww + 10, y + h - 4, value, { kind: 'dark', size: 16 }) : '');
}
/** An axis with tick labels under a bar row: ticks = ['0 KM', '50 KM', ...]. */
export const axis = (x, y, w, ticks, { c = P.mute } = {}) => `<path d="M${x} ${y} H${x + w}" stroke="#3b4760" stroke-width="2"/>`
  + ticks.map((tk, i) => { const xx = x + i * w / (ticks.length - 1); return `<path d="M${f1(xx)} ${y} v10" stroke="#3b4760" stroke-width="2"/>` + text(xx, y + 34, tk, { size: 15, weight: 800, spacing: 2, anchor: 'middle', color: c }); }).join('');
/** A timeline: items [{label, sub, hot}] spaced along w; k reveals them in order. */
export function timeline(x, y, w, items, { k = 1, c = P.amber } = {}) {
  let o = draw(`M${x} ${y} H${x + w}`, k * 1.3, { c: '#3b4760', w: 3 }); const n = items.length;
  items.forEach((it, i) => {
    const kk = cl(k * n - i), xx = x + (n === 1 ? w / 2 : i * w / (n - 1));
    o += pop(`<circle cx="${f1(xx)}" cy="${y}" r="10" fill="${it.hot ? P.red : c}"/>`, kk, xx, y)
      + rise(text(xx, y - 30, it.label, { size: 30, font: 'GB Head', upper: true, anchor: 'middle' }) + (it.sub ? text(xx, y + 44, it.sub, { size: 15, weight: 800, spacing: 2, upper: true, anchor: 'middle', color: P.mute }) : ''), kk, 16);
  });
  return o;
}
/** A paper document card (news report, analysis, warrant, official readout): source line, title with highlighted
 *  words (hl in red; mark in yellow highlighter), grey lines for the rest, optional stamp. */
export function doc(x, y, { w = 760, h = 460, source = '', date = '', title = '', hl = [], mark = [], lines = 4, stampText = '', k = 1, rot = -1.5 } = {}) {
  const want = hl.map((s) => s.toLowerCase()), mk = mark.map((s) => s.toLowerCase()), tl = wrap(title, w - 100, 21);
  let o = `<g transform="rotate(${rot} ${x + w / 2} ${y + h / 2})" filter="url(#gbShadow)"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${P.paper}"/>`
    + text(x + 44, y + 58, source, { size: 26, font: 'GB Serif', weight: 700, color: P.paperInk, upper: true, spacing: 1 }) + `<rect x="${x + 44}" y="${y + 76}" width="${w - 88}" height="3" fill="${P.paperInk}"/>`
    + (date ? text(x + 44, y + 104, date, { size: 13, weight: 800, spacing: 2, upper: true, color: '#8a8679' }) : '');
  tl.forEach((ln, i) => {
    o += `<text x="${x + 44}" y="${y + 160 + i * 50}" font-family="'GB Serif'" font-weight="700" font-size="42">` + ln.split(' ').map((wd) => {
      const bare = wd.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
      return `<tspan fill="${want.includes(bare) ? P.red : P.paperInk}"${mk.includes(bare) ? ` style="paint-order:stroke" stroke="${P.yellow}" stroke-width="16" stroke-opacity=".7"` : ''}>${esc(wd)} </tspan>`;
    }).join('') + '</text>';
  });
  for (let i = 0; i < lines; i++) o += `<rect x="${x + 44}" y="${y + 200 + tl.length * 50 + i * 30}" width="${f1((w - 88) * (i === lines - 1 ? 0.55 : 1))}" height="8" rx="4" fill="${P.paperRule}"/>`;
  o += '</g>';
  return rise(o, k, 60) + (stampText ? stamp(x + w * 0.62, y + h * 0.62, stampText, { k: cl((k - 0.6) * 2.5), size: 46 }) : '');
}
/** A photo in a card with a name bar under it (a person, a ship, a place). img = URL ('/@scene/x.jpg' or K.file(...)). */
export function photoCard(x, y, img, { w = 380, h = 440, name = '', role = '', flagCode = '', k = 1, grey = false } = {}) {
  const id = uid('pc');
  return rise(`<g filter="url(#gbShadow)"><rect x="${x}" y="${y}" width="${w}" height="${h + 90}" rx="10" fill="${P.card}" stroke="${P.line}"/></g><clipPath id="${id}"><rect x="${x + 10}" y="${y + 10}" width="${w - 20}" height="${h - 10}" rx="6"/></clipPath>`
    + `<image href="${img}" x="${x + 10}" y="${y + 10}" width="${w - 20}" height="${h - 10}" preserveAspectRatio="xMidYMid slice" clip-path="url(#${id})"${grey ? ' style="filter:saturate(.3) brightness(.8)"' : ''}/>`
    + (flagCode ? flag(x + w - 66, y + 22, 44, flagCode) : '') + `<rect x="${x + 10}" y="${y + h}" width="${w - 20}" height="3" fill="${P.amber}"/>`
    + text(x + 22, y + h + 46, name, { size: 34, font: 'GB Head', upper: true }) + (role ? text(x + 22, y + h + 74, role, { size: 14, weight: 800, spacing: 2, upper: true, color: P.mute }) : ''), k, 40);
}
/** A round portrait with a flag badge (leaders side by side, a hub of countries). */
export function portrait(cx, cy, img, { r = 110, flagCode = '', ring = P.amber, name = '', k = 1 } = {}) {
  const id = uid('pt');
  return pop(`<clipPath id="${id}"><circle cx="${cx}" cy="${cy}" r="${r}"/></clipPath><circle cx="${cx}" cy="${cy}" r="${r + 6}" fill="${ring}"/>`
    + `<image href="${img}" x="${cx - r}" y="${cy - r}" width="${2 * r}" height="${2 * r}" preserveAspectRatio="xMidYMid slice" clip-path="url(#${id})"/>`
    + (flagCode ? flag(cx + r * 0.45, cy + r * 0.5, r * 0.6, flagCode) : '') + (name ? text(cx, cy + r + 50, name, { size: 30, font: 'GB Head', upper: true, anchor: 'middle' }) : ''), k, cx, cy);
}
/** A curved link between two points, drawn on with k (a deal, a supply line, a relationship). */
export const link = (x1, y1, x2, y2, k = 1, { c = P.amber, bend = -0.25, dash = false, w = 4 } = {}) =>
  draw(`M${x1} ${y1} Q${f1((x1 + x2) / 2 - (y2 - y1) * bend)} ${f1((y1 + y2) / 2 + (x2 - x1) * bend)} ${x2} ${y2}`, k, { c, w, dash: dash ? '10 10' : '', glow: true });
/** A hub: spokes from (x, y) to each item [{x, y}] drawn in order with k; put flags/portraits at the ends yourself. */
export const hub = (x, y, ends, k = 1, { c = '#5b6680' } = {}) => ends.map((e, i) => draw(`M${x} ${y} L${e.x} ${e.y}`, cl(k * ends.length - i), { c, w: 2 })).join('');
/** An attack / movement arrow from (x1, y1) to (x2, y2) with a curved body and a head, drawn on with k. */
export function arrow(x1, y1, x2, y2, k = 1, { c = P.red, w = 8, bend = 0.12 } = {}) {
  const mx = (x1 + x2) / 2 - (y2 - y1) * bend, my = (y1 + y2) / 2 + (x2 - x1) * bend, kk = cl(k);
  const hx = (1 - kk) ** 2 * x1 + 2 * (1 - kk) * kk * mx + kk * kk * x2, hy = (1 - kk) ** 2 * y1 + 2 * (1 - kk) * kk * my + kk * kk * y2;
  const tx = 2 * (1 - kk) * (mx - x1) + 2 * kk * (x2 - mx), ty = 2 * (1 - kk) * (my - y1) + 2 * kk * (y2 - my), a = Math.atan2(ty, tx) * 180 / Math.PI;
  return draw(`M${x1} ${y1} Q${f1(mx)} ${f1(my)} ${x2} ${y2}`, k, { c, w, glow: true }) + (k > 0.02 ? `<g transform="translate(${f1(hx)} ${f1(hy)}) rotate(${f1(a)})"><path d="M8 0 L-22 -16 L-14 0 L-22 16 Z" fill="${c}"/></g>` : '');
}
/** A glowing route along a path d (the R-280, a sea lane, a supply road), drawn on with k. */
export const route = (d, k = 1, { c = P.amber, w = 6 } = {}) => draw(d, k, { c, w: w * 2.6, op: 0.18 }) + draw(d, k, { c, w, glow: true });
/** A front line: a red glowing line with small teeth facing `side` (1 or -1). */
export const front = (d, k = 1, { c = P.red, w = 6 } = {}) => draw(d, k, { c, w: w * 3, op: 0.2 }) + draw(d, k, { c, w, glow: true });
/** A filled zone (occupied land, a danger area): fill colour, hatched when hatch. */
export const zone = (d, { fill = P.occupied, op = 0.85, hatch = false, line = P.enemyLine, k = 1 } = {}) => fade(`<path d="${d}" fill="${fill}" opacity="${op}"/>`
  + (hatch ? `<path d="${d}" fill="url(#gbHatch)"/>` : '') + `<path d="${d}" fill="none" stroke="${line}" stroke-width="3" opacity=".8"/>`, k);
/** A place pin with a small CAPS tag (k pops it). */
export function pin(x, y, label = '', { c = P.amber, k = 1, side = 'right', small = '' } = {}) {
  return pop(`<circle cx="${x}" cy="${y}" r="16" fill="${c}" opacity=".25"/><circle cx="${x}" cy="${y}" r="8" fill="${c}" stroke="#0b111c" stroke-width="2"/>`
    + (label ? placeTag(side === 'right' ? x + 22 : x - 22, y + 6, label, { anchor: side === 'right' ? 'start' : 'end', small }) : ''), k, x, y);
}
/** A small dark tag with CAPS text (a place or target name on a map). */
export function placeTag(x, y, s, { anchor = 'start', small = '', c = '#fff' } = {}) {
  const w = Math.max(String(s).length, String(small).length * 0.8) * 12 + 24, x0 = anchor === 'end' ? x - w : anchor === 'middle' ? x - w / 2 : x, hh = small ? 50 : 32;
  return `<rect x="${f1(x0)}" y="${y - 24}" width="${f1(w)}" height="${hh}" rx="4" fill="#0b111c" fill-opacity=".85" stroke="#2a3446"/>`
    + text(x0 + 12, y - 2, s, { size: 17, weight: 800, spacing: 2, upper: true, color: c }) + (small ? text(x0 + 12, y + 18, small, { size: 12, weight: 800, spacing: 2, upper: true, color: P.mute }) : '');
}
/** A pulsing ring at (x, y) (a hit, a target, a live place); t = scene time. */
export const pulse = (x, y, t, { c = P.red, r = 50 } = {}) => [0, 0.5].map((o) => { const p = ((t + o) % 1); return `<circle cx="${x}" cy="${y}" r="${f1(10 + p * r)}" fill="none" stroke="${c}" stroke-width="3" opacity="${f1(1 - p)}"/>`; }).join('');
/** A strike mark: a red X in a circle that pops at k. */
export const strike = (x, y, k = 1, { c = P.red, s = 1 } = {}) => pop(`<circle cx="${x}" cy="${y}" r="${22 * s}" fill="${c}" fill-opacity=".2" stroke="${c}" stroke-width="3"/><path d="M${x - 10 * s} ${y - 10 * s} l${20 * s} ${20 * s} M${x + 10 * s} ${y - 10 * s} l${-20 * s} ${20 * s}" stroke="${c}" stroke-width="4"/>`, k, x, y);

// ---- maps -------------------------------------------------------------------------------------------------------
/** A dark map from the `map` tool's SVG text (fetch('/@scene/<name>.svg')). colors = {regionId: colour} for the
 *  countries/regions the map tool filled (ids like f_russia, f_ukraine, f_crimea: see its result); glow = ids that get a
 *  glowing outline (the place this sentence is about). */
export function map(svgText, { land = P.land, border = P.border, water = P.water, colors = {}, glow = [], glowC = P.amber, k = 1 } = {}) {
  const inner = String(svgText).replace(/^[\s\S]*?<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '');
  let css = `#land{fill:${land}} #borders{stroke:${border};stroke-width:1.5;fill:none} .fill{fill:${land};stroke:${border};stroke-width:1.5}`;
  for (const [id, c] of Object.entries(colors)) css += ` #${id}{fill:${c}}`;
  for (const id of glow) css += ` #${id}{stroke:${glowC};stroke-width:${f1(2 + 4 * cl(k))};filter:url(#gbGlow)}`;
  return `<rect width="1920" height="1080" fill="${water}"/><style>${css}</style>${inner}`;
}
/** Only PART of a filled region: the side of a line where it is occupied / flooded / held. pts = the line in map pixels
 *  ([[x, y], ...] from K.lonlat, west to east); side 'below' fills what lies south/east of it, 'above' north/west.
 *  B.regionPart(M, 'f_kherson', front, {fill: P.occupied}) colours only the occupied half of Kherson oblast. */
export function regionPart(svgText, id, pts, { side = 'below', fill = P.occupied, hatch = false, op = 0.92 } = {}) {
  const m = String(svgText).match(new RegExp(`<path id="${id}"[^>]*\\sd="([^"]+)"`));
  if (!m || pts.length < 2) return '';
  const a = pts[0], z = pts[pts.length - 1], far = side === 'below' ? 1600 : -1600;
  const poly = [[a[0] - 2400, a[1]], ...pts, [z[0] + 2400, z[1]], [z[0] + 2400, z[1] + far], [a[0] - 2400, a[1] + far]];
  const cid = uid('rp');
  return `<clipPath id="${cid}"><path d="M${poly.map((p) => p.map(f1).join(' ')).join(' L')}Z"/></clipPath>`
    + `<path d="${m[1]}" fill="${fill}" opacity="${op}" clip-path="url(#${cid})"/>` + (hatch ? `<path d="${m[1]}" fill="url(#gbHatch)" clip-path="url(#${cid})"/>` : '');
}
/** Depth for a drawn place: layers [[svg, depth], ...] (0 = far sky, 1 = nearest) slide at different speeds during the
 *  scene, so the camera feels like it moves through the place, not over a flat card. dir 1 = to the right. */
export function layers(t, dur, list, { px = 90, dir = -1, zoom = 0.04 } = {}) {
  const k = cl(t / Math.max(0.1, dur)), e = k < 0.5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2;
  return list.map(([svg, d]) => `<g transform="translate(${f1(960 + dir * px * d * e)} 540) scale(${(1 + zoom * d * e).toFixed(4)}) translate(-960 -540)">${svg}</g>`).join('');
}
/** A camera transform (for #cam, which turns about the frame centre) that brings lon/lat to the centre at zoom z.
 *  Ease z and lon/lat yourself: cam.style.transform = B.mapCam(proj, lerp(30, 34, k), lerp(48, 45, k), lerp(1, 2.4, k)). */
export function mapCam(proj, lon, lat, z = 1) {
  const r = Math.PI / 180, yy = Math.log(Math.tan(Math.PI / 4 + Math.max(-85, Math.min(85, lat)) * r / 2));
  const x = (lon * r - proj.x0) * proj.scale + proj.ox, y = (proj.y1 - yy) * proj.scale + proj.oy;
  return `scale(${z}) translate(${f1(960 - x)}px, ${f1(540 - y)}px)`;   // #cam turns about its centre
}
