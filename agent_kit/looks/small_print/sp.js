// small_print PARTS, not pictures: SVG strings in 1920x1080 frame pixels, each a pure function of its arguments and a
// progress k (0..1). No ready scenes: every scene builds a NEW picture of what its own sentence says (the 1795 decree for
// "Catherine signed a decree", the Viking on the fjord for "Erik the Red sailed west", the pinned note "Back to Denmark."
// for "the ships went home"). People come from history_toon/person.js: person(t, {outfit, face, pose, skin: P.skin, ...}).
//   import * as S from '/agent_kit/looks/small_print/sp.js';      (the short scene form imports it for you, with H = history_toon props)
// Ground:  defs, paper, enter            Type: act, line, dateTag, note, indexCard, typeWord, stat, quote, label, handText
// Papers:  decree, letter, seal          Info: timeline, cards
// Maps:    vmap, compass, dot, mapLabel, route, regionPart
// Places:  sky, sun, clouds, mountains, fjord, field, ice, nightSky, palace, parliament, study, court, village, blocks,
//          factory, heaps, hut, ruins, forest, trench, sailShip, warship, flagPole, fire, smoke
import { P, shade } from './palette.js';

const cl = (k) => Math.min(1, Math.max(0, k));
const back = (k) => { k = cl(k); const s = 1.6; return 1 + (s + 1) * (k - 1) ** 3 + s * (k - 1) ** 2; };
const out3 = (k) => 1 - (1 - cl(k)) ** 3;
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const f1 = (v) => (+v).toFixed(1);
const INK = P.ink, st = (w = 3.5) => `stroke="${INK}" stroke-width="${w}" stroke-linejoin="round"`;
let _id = 0;
const uid = (p) => `${p}${++_id}`;
const rnd = (seed) => { let s = (seed * 9301 + 49297) >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };

/** Put first in every <svg>: paper texture, soft shadow, the hand-drawn wobble. Resets ids so they stay the same each frame. */
export function defs() {
  _id = 0;
  return `<defs>
  <filter id="spShadow" x="-10%" y="-10%" width="130%" height="140%"><feDropShadow dx="0" dy="10" stdDeviation="9" flood-color="#3a2a14" flood-opacity=".28"/></filter>
  <filter id="spWob"><feTurbulence type="fractalNoise" baseFrequency=".02" numOctaves="2" seed="3"/><feDisplacementMap in="SourceGraphic" scale="3"/></filter>
  <filter id="spSoft"><feGaussianBlur stdDeviation="30"/></filter>
  <filter id="spMottle"><feTurbulence type="fractalNoise" baseFrequency=".004" numOctaves="3" seed="7"/><feColorMatrix values="0 0 0 0 .55  0 0 0 0 .45  0 0 0 0 .3  0 0 0 .35 0"/></filter>
  </defs>`;
}
export const text = (x, y, s, { size = 28, color = INK, font = 'SP Sans', weight = 600, anchor = 'start', spacing = 0, op = 1, upper = false, italic = false } = {}) =>
  `<text x="${f1(x)}" y="${f1(y)}" font-family="'${font}'" font-size="${size}" font-weight="${weight}" fill="${color}" text-anchor="${anchor}" letter-spacing="${spacing}" opacity="${op}"${italic ? ' font-style="italic"' : ''}>${esc(upper ? String(s).toUpperCase() : s)}</text>`;
export const draw = (d, k, { w = 5, c = P.red, fill = 'none', dash = '' } = {}) => k <= 0 ? '' :
  `<path d="${d}" pathLength="1" stroke-dasharray="${dash || '1 1'}" stroke-dashoffset="${dash ? 0 : (1 - cl(k)).toFixed(4)}" fill="${fill}" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
export const pop = (svg, k, cx, cy) => k <= 0 ? '' : `<g transform="translate(${f1(cx)} ${f1(cy)}) scale(${back(k).toFixed(4)}) translate(${f1(-cx)} ${f1(-cy)})">${svg}</g>`;
export const rise = (svg, k, dy = 40) => k <= 0 ? '' : `<g transform="translate(0 ${((1 - out3(k)) * dy).toFixed(1)})" opacity="${cl(k * 1.6).toFixed(3)}">${svg}</g>`;
export const fade = (svg, k) => k <= 0 ? '' : `<g opacity="${cl(k).toFixed(3)}">${svg}</g>`;
export const at = (svg, x, y, s = 1, rot = 0) => `<g transform="translate(${f1(x)} ${f1(y)}) rotate(${f1(rot)}) scale(${s})">${svg}</g>`;
/** The soft dissolve this look uses between pictures: multiply the camera's opacity by it (0 -> 1 over the first 0.35 s). */
export const enter = (t, dur = 0.35) => cl(t / dur);

// ---- ground and type ----------------------------------------------------------------------------------------------
/** Old paper: the ground of every card, title, document and map frame (the CSS adds grain and the brown vignette). */
export const paper = (c = P.paper) => `<rect width="1920" height="1080" fill="${c}"/><rect width="1920" height="1080" filter="url(#spMottle)" opacity=".55"/>`;
/** An ACT title card: red spaced "ACT n", the act's title in tall caps, a rule, a small grey sub line (the period, the theme). */
export const act = (n, title, subLine = '', k = 1) => paper() + fade(
  text(960, 430, `ACT ${n}`, { size: 26, color: P.red, spacing: 8, anchor: 'middle', weight: 600 })
  + text(960, 540, title, { size: 104, font: 'SP Head', anchor: 'middle', upper: true, spacing: 3 })
  + `<rect x="${f1(960 - 280 * out3(k))}" y="582" width="${f1(560 * out3(k))}" height="3" fill="${INK}"/>`
  + (subLine ? text(960, 640, subLine, { size: 26, anchor: 'middle', color: P.mute, weight: 400 }) : ''), k * 2);
/** One short sentence alone on paper ("It did not seem to matter."): rare, for the turn of the story. */
export const line = (s, k = 1, { size = 76, y = 560 } = {}) => rise(text(960, y, s, { size, font: 'SP Head', anchor: 'middle', color: '#3b352e', spacing: 1 }), k, 20);
/** The black date / place tag top-left ("SAINT PETERSBURG · 1795", "COLD WAR"). */
export function dateTag(label, k = 1, { x = 40, y = 30, big = false } = {}) {
  const size = big ? 30 : 17, w = String(label).length * size * (big ? 0.62 : 0.86) + 40;
  return fade(`<rect x="${x}" y="${y}" width="${f1(w)}" height="${size + 20}" fill="#1f1b17" opacity=".92"/><rect x="${x + 8}" y="${y + 8}" width="6" height="${size + 4}" fill="${P.red}"/>`
    + text(x + 22, y + size + 6, label, { size, color: '#f3ecdc', spacing: big ? 2 : 2.5, upper: true, weight: 600, font: big ? 'SP Head' : 'SP Sans' }), k * 2);
}
/** A pinned paper note in handwriting ("Back to Denmark.", "VOID.", "Safe?"), tilted, with a red push pin. */
export function note(x, y, s, { rot = -2, size = 30, k = 1, w = 0 } = {}) {
  const ww = w || String(s).length * size * 0.5 + 54, h = size + 40;
  return pop(`<g transform="rotate(${rot} ${x} ${y})"><rect x="${f1(x - ww / 2)}" y="${f1(y - h / 2)}" width="${f1(ww)}" height="${h}" fill="#f4efe2" filter="url(#spShadow)" stroke="#a99d84" stroke-width="1.5"/>`
    + text(x, y + size * 0.36, s, { size, font: 'SP Hand', anchor: 'middle', weight: 700 }) + `<circle cx="${x}" cy="${f1(y - h / 2 + 6)}" r="6" fill="${P.red}"/></g>`, k, x, y);
}
/** An index card with a coloured top band: a big word and a small caps line under it ("Greeks / CAME"). */
export function indexCard(x, y, title, { subLine = '', w = 300, h = 220, band = P.blue, color = P.blue, k = 1, dim = false } = {}) {
  return rise(`<g opacity="${dim ? 0.55 : 1}"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${P.card}" stroke="#a99d84" stroke-width="2" filter="url(#spShadow)"/><rect x="${x}" y="${y}" width="${w}" height="12" fill="${band}"/>`
    + text(x + w / 2, y + h * 0.52, title, { size: Math.min(68, (w - 30) / Math.max(4, String(title).length) * 1.9), font: 'SP Head', anchor: 'middle', color })
    + (subLine ? text(x + w / 2, y + h * 0.8, subLine, { size: 18, spacing: 3, upper: true, anchor: 'middle', weight: 600 }) : '') + '</g>', k, 30);
}
/** A row of index cards that arrive one by one: items [{title, sub, color}], k 0..1 across the row. */
export const cards = (y, items, k = 1, { w = 300, gap = 50 } = {}) => {
  const x0 = 960 - (items.length * w + (items.length - 1) * gap) / 2;
  return items.map((it, i) => indexCard(x0 + i * (w + gap), y, it.title, { subLine: it.sub || '', w, band: it.band || P.blue, color: it.color || P.blue, k: cl(k * items.length - i) })).join('');
};
/** A typewriter word that types itself (k), dark or red ink; on a dark panel when panel is true ("Ukraine" | "Loyal"). */
export function typeWord(x, y, word, { size = 120, color = INK, k = 1, anchor = 'middle' } = {}) {
  const n = Math.round(cl(k) * String(word).length);
  return `<text x="${x}" y="${y}" font-family="'SP Type'" font-size="${size}" fill="${color}" text-anchor="${anchor}" filter="url(#spWob)">${esc(String(word).slice(0, n))}</text>`;
}
/** A dark half panel (the other side of a contrast). */
export const panel = (x, w, c = '#25211d') => `<rect x="${x}" y="0" width="${w}" height="1080" fill="${c}"/>`;
/** A statistic: small spaced caps above, a big number, a small line under ("ETHNIC RUSSIANS IN THE DONBAS, 1926 / 626,500"). */
export const stat = (x, y, value, { kicker = '', under = '', k = 1, color = INK, size = 150 } = {}) => rise(
  (kicker ? text(x, y - size * 0.95, kicker, { size: 22, spacing: 5, upper: true, anchor: 'middle', color: P.mute }) : '')
  + text(x, y, value, { size, font: 'SP Head', anchor: 'middle', color })
  + (under ? text(x, y + 54, under, { size: 26, anchor: 'middle', weight: 400 }) : ''), k, 24);
/** A quote on a paper slip: serif, the key words on a yellow highlight, who said it underneath. */
export function quote(x, y, s, { who = '', hl = [], w = 820, k = 1, rot = -1.5 } = {}) {
  const want = hl.map((h) => h.toLowerCase()), lines = wrap(s, w - 90, 15);
  let body = '';
  lines.forEach((ln, i) => {
    body += `<text x="${x}" y="${f1(y - (lines.length - 1) * 26 + i * 52)}" font-family="'SP Type'" font-size="30" text-anchor="middle">` + ln.split(' ').map((wd) => {
      const on = want.includes(wd.toLowerCase().replace(/[^\p{L}\p{N}]/gu, ''));
      return `<tspan fill="${INK}"${on ? ` style="paint-order:stroke" stroke="${P.hl}" stroke-width="22"` : ''}>${esc(wd)} </tspan>`;
    }).join('') + '</text>';
  });
  const h = lines.length * 52 + 110;
  return rise(`<g transform="rotate(${rot} ${x} ${y})"><rect x="${f1(x - w / 2)}" y="${f1(y - h / 2 - 14)}" width="${w}" height="${h}" fill="${P.card}" stroke="#a99d84" stroke-width="2" filter="url(#spShadow)"/>${body}`
    + (who ? text(x + w / 2 - 30, y + h / 2 - 30, who, { size: 20, anchor: 'end', weight: 400, color: P.mute }) : '') + '</g>', k, 30);
}
export function wrap(s, w, cw) {
  const out = []; let cur = '';
  for (const wd of String(s).split(/\s+/)) { if ((cur + ' ' + wd).trim().length * cw > w && cur) { out.push(cur); cur = wd; } else cur = (cur + ' ' + wd).trim(); }
  if (cur) out.push(cur);
  return out;
}
export const label = (x, y, s, { size = 20, color = INK, anchor = 'middle' } = {}) => text(x, y, s, { size, color, spacing: 3, upper: true, anchor, weight: 600 });
export const handText = (x, y, s, { size = 30, color = INK, anchor = 'start' } = {}) => text(x, y, s, { size, font: 'SP Hand', color, anchor, weight: 700 });

// ---- papers -------------------------------------------------------------------------------------------------------
/** A red wax seal (pops in with k). */
export const seal = (x, y, k = 1, r = 34) => pop(`<path d="M${x - r} ${y} q${-6} ${r * 0.6} ${r * 0.3} ${r * 0.9} M${x + r * 0.5} ${y + r * 0.8} q${r * 0.4} ${r * 0.5} ${r * 0.7} ${r * 0.2}" stroke="${shade(P.red, -0.1)}" stroke-width="9" stroke-linecap="round" fill="none"/>`
  + `<circle cx="${x}" cy="${y}" r="${r}" fill="${P.red}" stroke="${shade(P.red, -0.2)}" stroke-width="3"/><circle cx="${x}" cy="${y}" r="${r * 0.62}" fill="none" stroke="${shade(P.red, 0.15)}" stroke-width="3"/>`, k, x, y);
/** An old document (decree, treaty, lease, letter): double border, serif title, year, ONE line typed on a yellow
 *  highlight (the small print), ruled lines, a signature and a wax seal that lands at the end of k. */
export function decree(x, y, { title = 'DECREE', year = '', line = '', w = 760, h = 500, k = 1, sealK = null, rot = 0 } = {}) {
  const hlK = cl(k * 2 - 0.6), sk = sealK === null ? cl(k * 2.2 - 1.2) : sealK;
  let o = `<g transform="rotate(${rot} ${x + w / 2} ${y + h / 2})" filter="url(#spWob)"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${P.card}" stroke="${INK}" stroke-width="4" filter="url(#spShadow)"/>`
    + `<rect x="${x + 12}" y="${y + 12}" width="${w - 24}" height="${h - 24}" fill="none" stroke="${INK}" stroke-width="1.5"/>`
    + text(x + w / 2, y + 74, title, { size: 40, font: 'SP Serif', anchor: 'middle', upper: true, spacing: 2, weight: 700 })
    + (year ? text(x + w / 2, y + 112, year, { size: 26, font: 'SP Serif', anchor: 'middle', color: P.mute }) : '');
  if (line) {
    const lw = Math.min(w - 120, String(line).length * 13.5 + 40);
    o += `<rect x="${f1(x + w / 2 - lw / 2)}" y="${y + 138}" width="${f1(lw * out3(hlK))}" height="34" fill="${P.hl}" opacity=".85"/>`
      + text(x + w / 2, y + 162, line, { size: 22, font: 'SP Type', anchor: 'middle' });
  }
  for (let i = 0; i < 5; i++) o += `<rect x="${x + 80}" y="${y + 206 + i * 40}" width="${f1((w - 160) * (i === 4 ? 0.6 : 1))}" height="3" fill="${P.rule}"/>`;
  o += `<path d="M${x + 80} ${y + h - 70} c30 -30 50 20 80 -5 s40 -25 70 0 s30 15 60 -5" stroke="${INK}" stroke-width="3" fill="none"/>`
    + `<path d="M${x + w - 280} ${y + h - 70} c30 -30 50 20 80 -5 s40 -25 70 0 s30 15 60 -5" stroke="${INK}" stroke-width="3" fill="none"/></g>`;
  return rise(o, k * 3, 50) + seal(x + w / 2, y + h - 68, sk);
}
/** A plain letter or telegram on paper: a header line, the typed body (2-3 short lines), a signature name. */
export function letter(x, y, { head = '', body = [], sign = '', w = 680, h = 440, k = 1, rot = -2, hl = '' } = {}) {
  let o = `<g transform="rotate(${rot} ${x + w / 2} ${y + h / 2})"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#f4efe2" filter="url(#spShadow)" stroke="#a99d84" stroke-width="1.5"/>`
    + text(x + 50, y + 70, head, { size: 30, font: 'SP Serif', weight: 700, upper: true, spacing: 1 }) + `<rect x="${x + 50}" y="${y + 88}" width="${w - 100}" height="2" fill="${INK}"/>`;
  body.forEach((ln, i) => {
    const on = hl && ln.includes(hl);
    o += (on ? `<rect x="${x + 46}" y="${y + 120 + i * 48}" width="${f1(Math.min(w - 90, ln.length * 15.5))}" height="36" fill="${P.hl}" opacity="${cl(k * 2 - 0.8).toFixed(2)}"/>` : '')
      + text(x + 52, y + 146 + i * 48, ln, { size: 24, font: 'SP Type' });
  });
  return rise(o + (sign ? text(x + w - 60, y + h - 50, sign, { size: 32, font: 'SP Hand', anchor: 'end' }) : '') + '</g>', k * 2, 40);
}

// ---- info -----------------------------------------------------------------------------------------------------------
/** A thin timeline with dots: items [{at: 0..1 along it, top: '1944', label: 'Deported', hot}], k reveals left to right. */
export function timeline(x, y, w, items, k = 1) {
  let o = `<path d="M${x} ${y} H${f1(x + w * out3(k))}" stroke="${INK}" stroke-width="3"/>`;
  items.forEach((it) => {
    const xx = x + it.at * w, on = cl((k - it.at * 0.85) * 5);
    if (on <= 0) return;
    o += fade(`<circle cx="${f1(xx)}" cy="${y}" r="${it.hot ? 11 : 8}" fill="${it.hot ? P.red : P.card}" stroke="${INK}" stroke-width="3"/>`
      + (it.label ? text(xx, it.below ? y + 64 : y - 50, it.label, { size: 16, anchor: 'middle', weight: 400, color: P.mute }) : '')
      + text(xx, it.below ? y + 44 : y - 20, it.top, { size: 34, font: 'SP Head', anchor: 'middle' }), on);
  });
  return o;
}

// ---- maps -----------------------------------------------------------------------------------------------------------
/** A vintage political map from the `map` tool's SVG (fill=... gives the countries/regions as #f_<name>): pastel fills
 *  (fills = {f_russia: P.mapTan, f_ukraine: P.mapYellow}), cream land, pale blue sea, thin brown borders, and the compass. */
export function vmap(svgText, { fills = {}, land = P.land, sea = P.sea, border = P.border, glow = [], k = 1 } = {}) {
  const inner = String(svgText).replace(/^[\s\S]*?<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '');
  let css = `#land{fill:${land};stroke:${border};stroke-width:1.6} #borders{stroke:${border};stroke-width:1.4;fill:none;opacity:.9} .fill{fill:none;stroke:${border};stroke-width:1.6}`;
  for (const [id, c] of Object.entries(fills)) css += ` #${id}{fill:${c}}`;
  for (const id of glow) css += ` #${id}{stroke:${P.red};stroke-width:${f1(2 + 3 * cl(k))}}`;
  return `<rect width="1920" height="1080" fill="${sea}"/><style>${css}</style>${inner}`;
}
/** The compass rose in the corner of every map. */
export const compass = (x = 1830, y = 990, r = 30) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${P.card}" stroke="${INK}" stroke-width="2.5" opacity=".9"/>`
  + `<path d="M${x} ${y - r + 4} L${x + 7} ${y} L${x} ${y + r - 4} L${x - 7} ${y} Z" fill="${INK}"/><path d="M${x} ${y - r + 4} L${x + 7} ${y} L${x - 7} ${y} Z" fill="${P.red}"/>`;
/** A red place dot with a handwritten label. */
export const dot = (x, y, s = '', k = 1, { side = 1 } = {}) => pop(`<circle cx="${x}" cy="${y}" r="8" fill="${P.red}" stroke="${P.card}" stroke-width="2.5"/>`
  + (s ? text(x + side * 16, y + 8, s, { size: 24, font: 'SP Hand', anchor: side > 0 ? 'start' : 'end' }) : ''), k, x, y);
/** A spaced caps name on a map (RUSSIAN EMPIRE, OTTOMAN EMPIRE, Sea of Azov in italic). */
export const mapLabel = (x, y, s, { size = 22, italic = false, color = '#5a5246' } = {}) => italic
  ? text(x, y, s, { size, anchor: 'middle', color, weight: 400, italic: true, font: 'SP Serif' })
  : text(x, y, s, { size, anchor: 'middle', color, spacing: 4, upper: true, weight: 600 });
/** A thin red line (a route, a border claim, an invasion), drawn on with k. */
export const route = (d, k = 1, { c = P.red, w = 4, dash = false } = {}) => draw(d, k, { c, w, dash: dash ? '10 8' : '' });
/** Only part of a filled region (the side of a line): like geo_brief's regionPart. */
export function regionPart(svgText, id, pts, { side = 'below', fill = P.mapPink, op = 0.95 } = {}) {
  const m = String(svgText).match(new RegExp(`<path id="${id}"[^>]*\\sd="([^"]+)"`));
  if (!m || pts.length < 2) return '';
  const a = pts[0], z = pts[pts.length - 1], far = side === 'below' ? 1600 : -1600, cid = uid('rp');
  const poly = [[a[0] - 2400, a[1]], ...pts, [z[0] + 2400, z[1]], [z[0] + 2400, z[1] + far], [a[0] - 2400, a[1] + far]];
  return `<clipPath id="${cid}"><path d="M${poly.map((p) => p.map(f1).join(' ')).join(' L')}Z"/></clipPath><path d="${m[1]}" fill="${fill}" opacity="${op}" clip-path="url(#${cid})"/>`;
}

// ---- places (flat, outlined, a little wobbly) --------------------------------------------------------------------
export function sky({ top = P.sky, low = P.skyLow, h = 1080 } = {}) { const id = uid('sk'); return `<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${top}"/><stop offset="1" stop-color="${low}"/></linearGradient></defs><rect width="1920" height="${h}" fill="url(#${id})"/>`; }
export const sun = (x, y, r = 46) => `<circle cx="${x}" cy="${y}" r="${r * 1.8}" fill="#f3e2a0" opacity=".35" filter="url(#spSoft)"/><circle cx="${x}" cy="${y}" r="${r}" fill="#f0e0a0"/>`;
export function clouds(t, { n = 4, y = 140, seed = 2 } = {}) {
  const r = rnd(seed); let o = '';
  for (let i = 0; i < n; i++) { const x = ((r() * 1920 + t * (8 + r() * 6)) % 2100) - 90, yy = y + r() * 120, s = 0.6 + r() * 0.6;
    o += `<g transform="translate(${f1(x)} ${f1(yy)}) scale(${s.toFixed(2)})"><path d="M-70 0 q-6 -34 30 -36 q12 -30 50 -18 q30 -14 50 12 q34 2 26 42 Z" fill="#eef0ec" ${st(3)}/></g>`; }
  return o;
}
/** A row of mountains (snow caps optional) with its base at y. */
export function mountains(y, { seed = 3, color = P.mountain, snow = true, h = 360, n = 4 } = {}) {
  const r = rnd(seed); let o = '';
  for (let i = 0; i < n; i++) {
    const cx = (i + 0.3 + r() * 0.5) * 1920 / n, hh = h * (0.6 + r() * 0.45), w = 520 + r() * 300, c = i % 2 ? color : shade(color, -0.07);
    o += `<path d="M${f1(cx - w / 2)} ${y} L${f1(cx)} ${f1(y - hh)} L${f1(cx + w / 2)} ${y} Z" fill="${c}" ${st(3)}/>`;
    if (snow) o += `<path d="M${f1(cx - w * 0.09)} ${f1(y - hh * 0.82)} L${f1(cx)} ${f1(y - hh)} L${f1(cx + w * 0.09)} ${f1(y - hh * 0.82)} l-22 14 l-20 -12 l-20 12 Z" fill="${P.snow}" ${st(2.5)}/>`;
  }
  return o;
}
/** Water from y down: flat with a few drawn wave lines that drift with t. */
export function water(t, y, { c = '#8fb3c4', lines = 6 } = {}) {
  let o = `<rect y="${y}" width="1920" height="${1080 - y}" fill="${c}"/><path d="M0 ${y} H1920" ${st(3)}/>`;
  for (let i = 0; i < lines; i++) { const yy = y + 40 + i * (1080 - y) / lines, off = (t * 20 + i * 70) % 160;
    o += `<path d="M${f1(-160 + off)} ${f1(yy)} ${Array.from({ length: 14 }, (_, j) => `q40 -14 80 0 q40 14 80 0`).join(' ')}" stroke="${shade(c, -0.18)}" stroke-width="2.5" fill="none"/>`; }
  return o;
}
/** A fjord: water between two hills and mountains behind (Greenland, Norway). */
export const fjord = (t, { y = 640, seed = 4 } = {}) => mountains(y, { seed }) + water(t, y) + `<path d="M0 ${y + 120} Q300 ${y + 60} 620 ${y + 150} L620 1080 L0 1080 Z" fill="${P.grass}" ${st(3)}/>`;
/** A grass field from y down with tufts. */
export function field(y, { c = P.grass, seed = 5, tufts = 26 } = {}) {
  const r = rnd(seed); let o = `<rect y="${y}" width="1920" height="${1080 - y}" fill="${c}"/><path d="M0 ${y} Q480 ${y - 14} 960 ${y} T1920 ${y}" ${st(3)} fill="none"/>`;
  for (let i = 0; i < tufts; i++) { const x = r() * 1920, yy = y + 30 + r() * (1040 - y); o += `<path d="M${f1(x)} ${f1(yy)} l-6 -18 M${f1(x)} ${f1(yy)} l0 -22 M${f1(x)} ${f1(yy)} l7 -17" stroke="${P.grassDark}" stroke-width="2.5"/>`; }
  return o;
}
/** Snow / ice ground from y down. */
export const ice = (y) => `<rect y="${y}" width="1920" height="${1080 - y}" fill="${P.ice}"/><path d="M0 ${y} Q600 ${y - 18} 1200 ${y + 6} T1920 ${y}" ${st(3)} fill="none"/><path d="M200 ${y + 120} H520 M900 ${y + 200} H1300 M1500 ${y + 90} H1760" stroke="#cfd6da" stroke-width="3"/>`;
/** A night sky with stars (a deep navy fill to h). */
export function nightSky(h = 1080, { seed = 6, n = 70 } = {}) {
  const r = rnd(seed); let o = `<rect width="1920" height="${h}" fill="${P.night}"/>`;
  for (let i = 0; i < n; i++) o += `<circle cx="${f1(r() * 1920)}" cy="${f1(r() * h * 0.8)}" r="${f1(1 + r() * 1.6)}" fill="#f2efe4" opacity="${(0.4 + r() * 0.5).toFixed(2)}"/>`;
  return o;
}
/** A palace hall: cream wall, columns, framed landscape paintings, a chandelier, a red carpet (kings, tsars, envoys). */
export function palace(t, { floor = 860, paintings = 4 } = {}) {
  let o = `<rect width="1920" height="${floor}" fill="${P.wall}"/><rect y="${floor}" width="1920" height="${1080 - floor}" fill="${P.wood}"/><path d="M0 ${floor} H1920" ${st(3)}/>`;
  for (let i = 0; i <= paintings; i++) { const x = 60 + i * (1800 / paintings); o += `<rect x="${f1(x - 28)}" y="0" width="56" height="${floor}" fill="${P.column}" ${st(3)}/><rect x="${f1(x - 40)}" y="${floor - 30}" width="80" height="30" fill="${P.column}" ${st(3)}/>`; }
  for (let i = 0; i < paintings; i++) { const x = 60 + (i + 0.5) * (1800 / paintings);
    o += `<rect x="${f1(x - 120)}" y="130" width="240" height="300" fill="${P.gold}" ${st(3)}/><rect x="${f1(x - 100)}" y="150" width="200" height="260" fill="${P.sky}" ${st(2)}/><path d="M${f1(x - 100)} 410 L${f1(x - 40)} 300 L${f1(x + 10)} 360 L${f1(x + 50)} 290 L${f1(x + 100)} 410 Z" fill="${P.green}" ${st(2)}/>`
      + `<rect x="${f1(x - 60)}" y="560" width="120" height="30" fill="${P.gold}" ${st(2)}/>`; }
  o += `<path d="M960 0 V60" ${st(3)}/><path d="M900 60 H1020 L1000 90 H920 Z" fill="${P.gold}" ${st(3)}/>`;
  return o + `<rect x="300" y="${floor + 40}" width="1320" height="${1080 - floor - 30}" fill="${P.carpet}" ${st(3)}/><rect x="330" y="${floor + 60}" width="1260" height="${1080 - floor - 70}" fill="none" stroke="${P.gold}" stroke-width="3"/>`;
}
/** A parliament / UN hall: tall blue panels and a gold globe emblem (votes, speeches, assemblies). */
export function parliament({ floor = 1080 } = {}) {
  let o = `<rect width="1920" height="${floor}" fill="${P.panel}"/>`;
  for (let i = 0; i < 9; i++) o += `<rect x="${40 + i * 212}" y="60" width="170" height="${floor - 60}" fill="${P.panelDark}" stroke="#2a3a57" stroke-width="3"/>`;
  return o + `<circle cx="960" cy="230" r="120" fill="none" stroke="${P.gold}" stroke-width="16"/><circle cx="960" cy="230" r="80" fill="#7fa0c0" ${st(3)}/><path d="M880 230 H1040 M960 150 V310 M905 175 Q960 230 905 285 M1015 175 Q960 230 1015 285" stroke="${P.gold}" stroke-width="5" fill="none"/>`;
}
/** A study / law school: bookshelves, a window with mountains, wood panels. */
export function study({ floor = 860 } = {}) {
  let o = `<rect width="1920" height="${floor}" fill="${P.woodDark}"/><rect y="${floor}" width="1920" height="${1080 - floor}" fill="${P.carpet}"/><path d="M0 ${floor} H1920" ${st(3)}/>`;
  const cols = ['#b8372d', '#2f5e93', '#c99a2e', '#4f7f3f', '#7a5a3e'];
  for (let sh = 0; sh < 5; sh++) for (let b = 0; b < 14; b++) o += `<rect x="${30 + b * 30}" y="${100 + sh * 150}" width="22" height="${110 + (b * 7) % 30}" fill="${cols[(b + sh) % 5]}" ${st(2)}/>`;
  return o + `<rect x="1200" y="140" width="560" height="400" fill="${P.sky}" ${st(4)}/><path d="M1200 540 L1380 380 L1500 470 L1620 360 L1760 540 Z" fill="${P.mountain}" ${st(2)}/><path d="M1480 140 V540 M1200 340 H1760" ${st(6)}/>`;
}
/** A courtroom: dark wood bench and tall stained-glass windows (The Hague, a tribunal). */
export function court({ floor = 860 } = {}) {
  let o = `<rect width="1920" height="${floor}" fill="#6a4a32"/><rect y="${floor}" width="1920" height="${1080 - floor}" fill="#4a3424"/>`;
  [380, 960, 1540].forEach((x) => { o += `<path d="M${x - 90} 480 V200 Q${x} 90 ${x + 90} 200 V480 Z" fill="${P.blue}" ${st(4)}/>` + [[-40, 260], [30, 240], [-20, 330], [40, 380], [-50, 420]].map(([dx, y], i) => `<rect x="${x + dx}" y="${y}" width="26" height="26" fill="${['#c99a2e', '#b8372d', '#4f7f3f'][i % 3]}"/>`).join(''); });
  return o + `<rect x="560" y="${floor - 120}" width="800" height="120" fill="${P.woodDark}" ${st(3)}/><rect x="600" y="${floor - 100}" width="720" height="16" fill="${shade(P.woodDark, 0.12)}"/>`;
}
/** A row of small colourful houses (a village, a town), base at y. */
export function village(y, { n = 12, seed = 7, x0 = 0, x1 = 1920, s = 1 } = {}) {
  const r = rnd(seed), cols = ['#b8372d', '#2f5e93', '#d9b23a', '#4f7f3f', '#e9e1cd', '#7a5a3e']; let o = '';
  for (let i = 0; i < n; i++) { const x = x0 + (i + 0.5) * (x1 - x0) / n + (r() - 0.5) * 30, w = 90 * s, h = (70 + r() * 30) * s, c = cols[Math.floor(r() * cols.length)];
    o += `<rect x="${f1(x - w / 2)}" y="${f1(y - h)}" width="${f1(w)}" height="${f1(h)}" fill="${c}" ${st(2.5)}/><path d="M${f1(x - w / 2 - 8)} ${f1(y - h)} L${f1(x)} ${f1(y - h - 40 * s)} L${f1(x + w / 2 + 8)} ${f1(y - h)} Z" fill="#3b352e" ${st(2.5)}/>`
      + `<rect x="${f1(x - 18 * s)}" y="${f1(y - h + 20 * s)}" width="${f1(36 * s)}" height="${f1(26 * s)}" fill="#f4efe2" ${st(2)}/>`; }
  return o;
}
/** Soviet-style apartment blocks with window grids, base at y. */
export function blocks(y, { n = 4, seed = 8 } = {}) {
  const r = rnd(seed); let o = '';
  for (let i = 0; i < n; i++) { const x = 20 + i * (1900 / n), w = 1900 / n - 60, h = 260 + r() * 120;
    o += `<rect x="${f1(x)}" y="${f1(y - h)}" width="${f1(w)}" height="${f1(h)}" fill="#d9d2c2" ${st(3)}/>`;
    for (let yy = y - h + 30; yy < y - 40; yy += 56) for (let xx = x + 22; xx < x + w - 40; xx += 56) o += `<rect x="${f1(xx)}" y="${f1(yy)}" width="34" height="34" fill="${r() < 0.5 ? '#e7d79a' : '#8fa6b8'}" ${st(2)}/>`; }
  return o;
}
/** A brick factory with chimneys (smoke via S.smoke), base at y. */
export function factory(x, y, { w = 700, h = 260, chimneys = 4, lit = 3 } = {}) {
  let o = '';
  for (let c = 0; c < chimneys; c++) o += `<rect x="${f1(x + 40 + c * (w - 80) / Math.max(1, chimneys - 1) - 22)}" y="${y - h - 200}" width="44" height="200" fill="${P.brick}" ${st(3)}/>`;
  o += `<path d="M${x} ${y} V${y - h} L${x + w / 4} ${y - h - 60} L${x + w / 2} ${y - h} L${x + w * 0.75} ${y - h - 60} L${x + w} ${y - h} V${y} Z" fill="${P.brick}" ${st(3)}/>`;
  for (let i = 0; i < 5; i++) o += `<rect x="${f1(x + 50 + i * (w - 100) / 5)}" y="${f1(y - h * 0.55)}" width="70" height="60" fill="${i < lit ? '#e8c64a' : '#5a4a3a'}" ${st(2.5)}/>`;
  return o;
}
/** Coal spoil heaps (the Donbas): dark cones, base at y. */
export const heaps = (y, xs = [300, 1620], s = 1) => xs.map((x) => `<path d="M${x - 200 * s} ${y} Q${x} ${y - 300 * s} ${x + 200 * s} ${y} Z" fill="#2f2a26" ${st(3)}/>`).join('');
/** A small house or sod hut (a homestead, a Norse farm). */
export const hut = (x, y, { s = 1, roof = '#8fae6a', sod = true } = {}) => sod
  ? `<path d="M${x - 140 * s} ${y} Q${x} ${y - 170 * s} ${x + 140 * s} ${y} Z" fill="${roof}" ${st(3)}/><rect x="${x - 18 * s}" y="${y - 64 * s}" width="${36 * s}" height="${64 * s}" fill="${P.woodDark}" ${st(2.5)}/>`
  : `<rect x="${x - 90 * s}" y="${y - 90 * s}" width="${180 * s}" height="${90 * s}" fill="#f4efe2" ${st(3)}/><path d="M${x - 110 * s} ${y - 90 * s} L${x} ${y - 160 * s} L${x + 110 * s} ${y - 90 * s} Z" fill="#d9b23a" ${st(3)}/><rect x="${x - 20 * s}" y="${y - 54 * s}" width="${40 * s}" height="${54 * s}" fill="${P.woodDark}" ${st(2)}/>`;
/** Ancient columns, some broken (Chersonesus, a Greek colony). */
export const ruins = (x, y, s = 1) => `<rect x="${x - 220 * s}" y="${y - 30 * s}" width="${440 * s}" height="${30 * s}" fill="${P.card}" ${st(3)}/>`
  + [-170, -80, 10, 100, 180].map((dx, i) => `<rect x="${x + dx * s - 22 * s}" y="${y - [260, 230, 150, 260, 110][i] * s}" width="${44 * s}" height="${[230, 200, 120, 230, 80][i] * s}" fill="${P.card}" ${st(3)}/>`).join('')
  + `<rect x="${x - 200 * s}" y="${y - 290 * s}" width="${220 * s}" height="${30 * s}" fill="${P.card}" ${st(3)}/>`;
/** A pine forest along y (triangle trees). */
export function forest(y, { n = 18, seed = 9, x0 = 0, x1 = 1920, h = 140 } = {}) {
  const r = rnd(seed); let o = '';
  for (let i = 0; i < n; i++) { const x = x0 + r() * (x1 - x0), hh = h * (0.7 + r() * 0.6); o += `<path d="M${f1(x - hh * 0.3)} ${y} L${f1(x)} ${f1(y - hh)} L${f1(x + hh * 0.3)} ${y} Z" fill="${r() < 0.5 ? '#3f6b3f' : '#4f7f3f'}" ${st(2.5)}/>`; }
  return o;
}
/** A trench or front line seen from the side: sandbags along y. */
export function trench(y, { x0 = 520, x1 = 1400 } = {}) {
  let o = `<rect x="${x0}" y="${y}" width="${x1 - x0}" height="40" fill="${P.soil}" ${st(3)}/>`;
  for (let x = x0 + 10; x < x1 - 30; x += 62) o += `<rect x="${x}" y="${y - 30}" width="56" height="32" rx="10" fill="#d9ccb0" ${st(2.5)}/>`;
  return o;
}
/** A sailing ship (age of sail) with a flag code from geo_brief-style colours: flagCols = ['#c8102e', '#fff']. */
export function sailShip(x, y, { s = 1, flagCols = ['#c8102e', '#ffffff'], t = 0 } = {}) {
  const sway = Math.sin(t * 1.6) * 2;
  return `<g transform="translate(${x} ${y}) rotate(${f1(sway)}) scale(${s})"><path d="M-180 -10 H180 L140 40 H-150 Z" fill="${P.woodDark}" ${st(3)}/>`
    + [-90, 0, 90].map((dx) => `<path d="M${dx} -10 V-260" ${st(4)}/>` + [0, 1, 2].map((r) => `<path d="M${dx - 60 + r * 6} ${-70 - r * 62} Q${dx} ${-90 - r * 62} ${dx + 60 - r * 6} ${-70 - r * 62} V${-20 - r * 62} Q${dx} ${-34 - r * 62} ${dx - 60 + r * 6} ${-20 - r * 62} Z" fill="#f4efe2" ${st(2.5)}/>`).join('')).join('')
    + `<rect x="-160" y="-62" width="40" height="26" fill="${flagCols[0]}" ${st(2)}/><path d="M-160 -49 H-120 M-148 -62 V-36" stroke="${flagCols[1]}" stroke-width="5"/></g>`;
}
/** A grey warship from the side. */
export const warship = (x, y, { s = 1 } = {}) => `<g transform="translate(${x} ${y}) scale(${s})"><path d="M-220 -20 H230 L200 20 H-190 Z" fill="#8a929c" ${st(3)}/><rect x="-80" y="-70" width="160" height="50" fill="#8a929c" ${st(3)}/><rect x="-30" y="-110" width="60" height="40" fill="#8a929c" ${st(3)}/><path d="M0 -110 V-170 M-20 -150 H20" ${st(4)}/><path d="M90 -40 L170 -52" ${st(6)}/></g>`;
/** A flag on a pole: stripes cols top to bottom (['#fff', '#0039a6', '#d52b1e'] = Russia), waving with t. */
export const flagPole = (x, yBase, { h = 260, cols = ['#ffffff', '#0039a6', '#d52b1e'], t = 0, vertical = false } = {}) => {
  const w = 120, fh = 80, sk = Math.sin(t * 2) * 3;
  return `<path d="M${x} ${yBase} V${yBase - h}" ${st(5)}/><g transform="translate(${x + 2} ${yBase - h}) skewY(${f1(sk)})">`
    + cols.map((c, i) => vertical ? `<rect x="${f1(i * w / cols.length)}" y="0" width="${f1(w / cols.length + 0.5)}" height="${fh}" fill="${c}"/>` : `<rect x="0" y="${f1(i * fh / cols.length)}" width="${w}" height="${f1(fh / cols.length + 0.5)}" fill="${c}"/>`).join('')
    + `<rect width="${w}" height="${fh}" fill="none" ${st(2.5)}/></g>`;
};
/** Cartoon flames (red / orange / yellow tongues) at (x, y), flickering with t. */
export function fire(x, y, { s = 1, t = 0, k = 1 } = {}) {
  if (k <= 0) return '';
  let o = '';
  [[P.red, 1], ['#e8862e', 0.72], ['#f0cf4a', 0.44]].forEach(([c, sc]) => { for (let i = -1; i <= 1; i++) {
    const hh = (90 + 18 * Math.sin(t * 8 + i * 2)) * s * sc * k, ww = 22 * s * sc;
    o += `<path d="M${f1(x + i * 30 * s - ww)} ${y} L${f1(x + i * 30 * s)} ${f1(y - hh)} L${f1(x + i * 30 * s + ww)} ${y} Z" fill="${c}" ${st(2)}/>`; } });
  return o;
}
/** Grey smoke puffs rising from (x, y) with t. */
export function smoke(x, y, { t = 0, k = 1, n = 5, s = 1, c = '#6a645c' } = {}) {
  if (k <= 0) return ''; let o = '';
  for (let i = 0; i < n; i++) { const p = (t * 0.25 + i / n) % 1; o += `<circle cx="${f1(x + p * 50 * s)}" cy="${f1(y - p * 260 * s)}" r="${f1((20 + p * 40) * s)}" fill="${c}" opacity="${f1((1 - p) * 0.7 * k)}"/>`; }
  return o;
}
