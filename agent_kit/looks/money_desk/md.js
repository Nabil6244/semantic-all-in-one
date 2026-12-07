// money_desk PARTS (not templates): cards, objects and charts for white finance explainers. Every part is a pure function
// returning SVG text; `k` (0..1) is how far its entry animation has gone, `t` the scene time for idle motion.
//
//   import * as M from '/agent_kit/looks/money_desk/md.js';
//   s.innerHTML = M.defs() + M.floor() + M.house(980, 820, { chainK, lockK }) + M.pinNote(960, 150, 'Locked Out', { k, underK });
//
// Objects are placed by their bottom centre (x, y) and `s` scale, so they stand on the same floor line as the host.
import { P } from './palette.js';

const INK = P.ink;
const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const f1 = (v) => (+v).toFixed(1);
const out3 = (k) => 1 - (1 - k) ** 3;
const back = (k) => { k = cl(k); const s = 1.9; return 1 + (s + 1) * (k - 1) ** 3 + s * (k - 1) ** 2; };
const st = (w = 7) => `stroke="${INK}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
let _uid = 0;
const uid = (p) => `${p}${++_uid}`;

// ---------- basics ----------
export const FONT = 'Outfit';
// the money sign on notes, coins and bags: '$' here, prep_desk sets '£' (setCurrency) before drawing
export let CUR = '$';
export const setCurrency = (c) => { CUR = c; };
export function defs() {
  _uid = 0;
  return `<defs><filter id="mdSoft" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="8" stdDeviation="8" flood-color="#1a2236" flood-opacity=".14"/></filter>` +
    `<filter id="mdBlur"><feGaussianBlur stdDeviation="6"/></filter></defs>`;
}
export const bg = (c = P.bg) => `<rect width="1920" height="1080" fill="${c}"/>`;
/** soft grey contact shadow under an object standing at (x, y) */
export const shadow = (x, y, w = 240, op = 0.5) => `<ellipse cx="${f1(x)}" cy="${f1(y + 4)}" rx="${f1(w / 2)}" ry="${f1(Math.max(8, w * 0.06))}" fill="${P.shadow}" opacity="${op}"/>`;
export const floor = () => '';   // the look has no floor line: things stand on their own soft shadows

export const text = (x, y, s, { size = 40, color = INK, weight = 800, anchor = 'middle', op = 1, spacing = 0, outline = 0 } = {}) =>
  `<text x="${f1(x)}" y="${f1(y)}" text-anchor="${anchor}" font-family="${FONT}" font-weight="${weight}" font-size="${size}" fill="${color}"` +
  `${spacing ? ` letter-spacing="${spacing}"` : ''}${outline ? ` stroke="#fff" stroke-width="${outline}" paint-order="stroke"` : ''} opacity="${op}">${esc(s)}</text>`;
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');

/** stroke that draws itself on (k 0..1) */
export const draw = (d, k, { w = 8, c = P.red, fill = 'none', len = 2000, cap = 'round' } = {}) => k <= 0 ? '' :
  `<path d="${d}" fill="${fill}" stroke="${c}" stroke-width="${w}" stroke-linecap="${cap}" stroke-linejoin="round" stroke-dasharray="${len}" stroke-dashoffset="${f1(len * (1 - cl(k)))}"/>`;
/** overshoot pop around (cx, cy) */
export const pop = (svg, k, cx, cy) => k <= 0 ? '' : `<g transform="translate(${f1(cx)} ${f1(cy)}) scale(${back(k).toFixed(4)}) translate(${f1(-cx)} ${f1(-cy)})">${svg}</g>`;
export const rise = (svg, k, dy = 50) => k <= 0 ? '' : `<g transform="translate(0 ${f1((1 - out3(cl(k))) * dy)})" opacity="${cl(k * 1.8).toFixed(3)}">${svg}</g>`;
export const fade = (svg, k) => k <= 0 ? '' : `<g opacity="${cl(k).toFixed(3)}">${svg}</g>`;
export const slide = (svg, k, dx = -400) => k <= 0 ? '' : `<g transform="translate(${f1((1 - out3(cl(k))) * dx)} 0)">${svg}</g>`;
export const at = (svg, x, y, s = 1, rot = 0) => `<g transform="translate(${f1(x)} ${f1(y)}) rotate(${f1(rot)}) scale(${s})">${svg}</g>`;
/** a stamp-down: big and faint -> lands with a small bounce */
export const stampIn = (svg, k, cx, cy) => k <= 0 ? '' : (() => {
  const s = k < 0.6 ? 2.2 - 1.25 * out3(k / 0.6) : 0.95 + 0.05 * out3((k - 0.6) / 0.4);
  return `<g opacity="${cl(k * 3).toFixed(3)}" transform="translate(${f1(cx)} ${f1(cy)}) scale(${s.toFixed(4)}) translate(${f1(-cx)} ${f1(-cy)})">${svg}</g>`;
})();
/** gentle idle bob for objects on screen */
export const bob = (svg, t, { amp = 6, speed = 1.6, phase = 0 } = {}) => `<g transform="translate(0 ${f1(Math.sin(t * speed + phase) * amp)})">${svg}</g>`;
/** shake a part right after `at` (scene seconds) */
export const jolt = (svg, t, at0, amp = 10, dur = 0.45) => {
  const k = (t - at0) / dur;
  if (k < 0 || k > 1) return svg;
  const d = amp * (1 - k) * Math.sin(k * 40);
  return `<g transform="translate(${f1(d)} ${f1(d * 0.3)}) rotate(${f1(d * 0.15)})">${svg}</g>`;
};
/** entry progress for something that starts at `a` (scene seconds) */
export const enter = (t, a, dur = 0.4) => cl((t - a) / dur);
/** a number counting from a to b between t0 and t0+dur, formatted ("$1,249", "7.2%") */
export function count(t, t0, dur, a, b, { dec = 0, pre = '', post = '' } = {}) {
  const v = a + (b - a) * out3(cl((t - t0) / dur));
  return pre + v.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec }) + post;
}

// ---------- text cards (the look's signature) ----------
/** pinned note: white card with an ink border, folded corner, red push-pin and a red underline that draws on. */
export function pinNote(x, y, s, { k = 1, underK = 1, size = 76, rot = -1.5, pin = true, ticks = false, t = 0 } = {}) {
  const w = Math.max(220, s.length * size * 0.5 + 100), h = size * 1.55;
  let g = `<g transform="rotate(${rot})"><path d="M${-w / 2} ${-h / 2} H${w / 2 - 26} L${w / 2} ${-h / 2 + 26} V${h / 2} H${-w / 2}Z" fill="#fff" ${st(6)} filter="url(#mdSoft)"/>` +
    `<path d="M${w / 2 - 26} ${-h / 2} V${-h / 2 + 26} H${w / 2}" fill="#e6e9ee" ${st(5)}/>` +
    text(0, size * 0.33, s, { size }) +
    draw(`M${-w / 2 + 56} ${h / 2 - 22} Q0 ${h / 2 - 10} ${w / 2 - 56} ${h / 2 - 26}`, underK, { w: 9, len: w + 40 });
  if (pin) g += `<g transform="translate(0 ${-h / 2 - 6})"><path d="M0 0 L-4 26" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>` +
    `<ellipse cx="0" cy="-10" rx="20" ry="16" fill="${P.red}" ${st(5)}/><ellipse cx="-6" cy="-15" rx="6" ry="4" fill="#fff" opacity=".7"/></g>`;
  if (ticks) g += alert(w / 2 + 30, -h / 2 + 10, t, 1, 0.8) + alert(-w / 2 - 30, -h / 2 + 10, t, -1, 0.8);
  g += '</g>';
  return pop(`<g transform="translate(${f1(x)} ${f1(y)})">${g}</g>`, k, x, y);
}

/** number card: a big red value over a dark label, in a rounded white card ("7.2%" / "Mortgage Rate"). */
export function numCard(x, y, value, label = '', { k = 1, size = 150, color = P.red, w = 0, underK = 0, labelSize = 0 } = {}) {
  const ls = labelSize || Math.round(size * 0.48);
  const lines = String(label).split('\n').filter(Boolean);
  const ww = w || Math.max(String(value).length * size * 0.6, ...lines.map((l) => l.length * ls * 0.56)) + 90;
  const hh = size * 1.05 + lines.length * ls * 1.1 + 60;
  let g = `<rect x="${-ww / 2}" y="${-hh / 2}" width="${ww}" height="${hh}" rx="28" fill="#fff" ${st(7)} filter="url(#mdSoft)"/>` +
    text(0, -hh / 2 + size * 0.98, value, { size, color });
  lines.forEach((l, i) => { g += text(0, -hh / 2 + size * 1.05 + ls * 1.02 * (i + 1) + 6, l, { size: ls }); });
  if (underK > 0) g += draw(`M${-ww / 2 + 40} ${hh / 2 - 26} Q0 ${hh / 2 - 16} ${ww / 2 - 40} ${hh / 2 - 30}`, underK, { w: 10, len: ww });
  return pop(`<g transform="translate(${f1(x)} ${f1(y)})">${g}</g>`, k, x, y);
}

/** giant headline (thumbnail style): black words, one red-underlined word. headline('HOUSING FROZE', 'FROZE') */
export function headline(s, redWord = '', { y = 190, size = 150, k = 1, underK = 1, color = INK } = {}) {
  const words = s.split(' ');
  const cw = size * 0.66, sp = size * 0.28, total = words.reduce((a, wd) => a + wd.length * cw, 0) + sp * (words.length - 1);
  let x0 = 960 - total / 2, g = '';
  words.forEach((wd, i) => {
    const w = wd.length * cw;
    const ki = cl(k * words.length - i);
    g += rise(text(x0 + w / 2, y, wd, { size, color }), ki, 30);
    if (wd === redWord) g += draw(`M${f1(x0 + 6)} ${y + size * 0.26} Q${f1(x0 + w / 2)} ${y + size * 0.32} ${f1(x0 + w - 6)} ${y + size * 0.24}`, underK, { w: size * 0.12, len: w + 40 });
    x0 += w + sp;
  });
  return g;
}

/** red alert ticks (the three strokes beside something important); side 1 = up-right, -1 = up-left */
export function alert(x, y, t = 0, side = 1, s = 1, c = P.red) {
  const w = 1 + 0.08 * Math.sin(t * 9);
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${f1(side * s * w)} ${f1(s * w)})"><path d="M0 -10 L22 -44 M8 12 L46 0 M4 34 L38 50" stroke="${c}" stroke-width="9" stroke-linecap="round"/></g>`;
}

/** rubber stamp ("PAID", "DENIED", "LATE") */
export const stamp = (x, y, s, { k = 1, rot = -12, c = P.red, size = 70 } = {}) => {
  const w = s.length * size * 0.66 + 60, h = size * 1.4;
  return stampIn(`<g transform="translate(${f1(x)} ${f1(y)}) rotate(${rot})"><rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="14" fill="none" stroke="${c}" stroke-width="10"/>` +
    text(0, size * 0.36, s, { size, color: c, spacing: 3 }) + '</g>', k, x, y);
};

/** chip / label tag */
export const chip = (x, y, s, { k = 1, size = 40, fill = P.red, color = '#fff' } = {}) => {
  const w = s.length * size * 0.58 + 50, h = size * 1.5;
  return pop(`<g transform="translate(${f1(x)} ${f1(y)})"><rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="${h / 2}" fill="${fill}" ${st(5)}/>${text(0, size * 0.35, s, { size, color })}</g>`, k, x, y);
};

/** curved hand-drawn arrow from (x1,y1) to (x2,y2) that draws on */
export function arrow(x1, y1, x2, y2, k = 1, { c = P.red, w = 10, bend = 0.25 } = {}) {
  const mx = (x1 + x2) / 2 - (y2 - y1) * bend, my = (y1 + y2) / 2 + (x2 - x1) * bend;
  const len = Math.hypot(x2 - x1, y2 - y1) * 1.25;
  const a = Math.atan2(y2 - my, x2 - mx), hl = 30 + w;
  const head = `M${f1(x2 - hl * Math.cos(a - 0.5))} ${f1(y2 - hl * Math.sin(a - 0.5))} L${f1(x2)} ${f1(y2)} L${f1(x2 - hl * Math.cos(a + 0.5))} ${f1(y2 - hl * Math.sin(a + 0.5))}`;
  return draw(`M${f1(x1)} ${f1(y1)} Q${f1(mx)} ${f1(my)} ${f1(x2)} ${f1(y2)}`, k, { c, w, len }) + (k > 0.92 ? `<path d="${head}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>` : '');
}

/** big round badge with an icon: pause (frozen), up/down arrows, x, check, warning, percent */
export function badge(x, y, kind = 'pause', { r = 110, k = 1, fill = P.red, t = 0 } = {}) {
  const ic = {
    pause: `<rect x="-38" y="-52" width="28" height="104" rx="9" fill="#fff"/><rect x="10" y="-52" width="28" height="104" rx="9" fill="#fff"/>`,
    up: `<path d="M0 -58 L50 0 H20 V56 H-20 V0 H-50Z" fill="#fff"/>`,
    down: `<path d="M0 58 L50 0 H20 V-56 H-20 V0 H-50Z" fill="#fff"/>`,
    x: `<path d="M-40 -40 L40 40 M40 -40 L-40 40" stroke="#fff" stroke-width="26" stroke-linecap="round"/>`,
    check: `<path d="M-46 0 L-12 34 L48 -32" fill="none" stroke="#fff" stroke-width="26" stroke-linecap="round" stroke-linejoin="round"/>`,
    warn: `<path d="M0 -50 V18" stroke="#fff" stroke-width="26" stroke-linecap="round"/><circle cy="50" r="15" fill="#fff"/>`,
    percent: text(0, 34, '%', { size: 110, color: '#fff' }),
    dollar: text(0, 38, '$', { size: 120, color: '#fff' }),
  }[kind] || '';
  const sc = r / 110;
  return pop(`<g transform="translate(${f1(x)} ${f1(y)}) scale(${f1(sc * (1 + 0.02 * Math.sin(t * 3)))})"><circle r="${110 + 14}" fill="#fff" ${st(7)} filter="url(#mdSoft)"/>` +
    `<circle r="98" fill="${fill}"/>${ic}</g>`, k, x, y);
}

// ---------- objects (bottom centre at x, y) ----------
/** suburban house. chainK: chains wrap the front (0..1); lockK: padlock drops and snaps; lit: windows glow */
export function house(x, y, { s = 1, roof = '#3d4a63', wall = '#f3ece0', door = '#b8322a', chainK = 0, lockK = 0, t = 0, chimney = true, bushes = true } = {}) {
  let g = shadow(0, 0, 640, 0.45);
  if (chimney) g += `<rect x="150" y="-470" width="56" height="110" fill="#c9ced6" ${st()}/><rect x="140" y="-484" width="76" height="22" fill="#c9ced6" ${st(6)}/>`;
  g += `<path d="M-300 -300 L0 -520 L300 -300 Z" fill="${roof}" ${st(8)}/><path d="M-252 -300 V-30 H252 V-300 Z" fill="${wall}" ${st(8)}/>` +
       `<path d="M-330 -284 L0 -536 L330 -284" fill="none" stroke="${roof}" stroke-width="34" stroke-linecap="round" stroke-linejoin="round"/>` +
       `<path d="M-330 -284 L0 -536 L330 -284" fill="none" ${st(8)} stroke-dasharray="0"/>`;
  g += [-1, 1].map((sd) => `<g transform="translate(${sd * 150} -200)"><rect x="-60" y="-56" width="120" height="112" fill="#a9d6f5" ${st(7)}/><path d="M0 -56 V56 M-60 0 H60" ${st(6)}/>` +
       `<path d="M-38 -38 L-14 -14 M14 -40 L34 -20" stroke="#fff" stroke-width="7" stroke-linecap="round"/></g>`).join('');
  g += `<g transform="translate(0 -40)"><rect x="-58" y="-180" width="116" height="180" fill="${door}" ${st(8)}/><circle cx="34" cy="-86" r="8" fill="${P.gold}" ${st(3)}/></g>`;
  g += `<rect x="-120" y="-40" width="240" height="22" fill="#d9dee6" ${st(6)}/><rect x="-150" y="-20" width="300" height="22" fill="#d9dee6" ${st(6)}/>`;
  g += `<g transform="translate(0 -436)"><rect x="-44" y="-44" width="88" height="88" fill="#a9d6f5" ${st(6)}/><path d="M0 -44 V44 M-44 0 H44" ${st(5)}/></g>`;
  if (bushes) g += [-1, 1].map((sd) => `<g transform="translate(${sd * 250} 0)"><path d="M-80 0 Q-96 -64 -40 -70 Q-20 -112 26 -86 Q80 -96 84 -40 Q100 -10 80 0Z" fill="${P.green}" ${st(7)}/></g>`).join('');
  if (chainK > 0) g += chainWrap(-270, -150, 270, -150, chainK, { sag: 70 }) + chainWrap(-270, -230, 270, -70, cl(chainK * 1.3 - 0.3), { sag: 30 });
  if (lockK > 0) g += padlock(0, -100 - 260 * (1 - out3(cl(lockK / 0.6))), { s: 1.1, shutK: cl((lockK - 0.6) / 0.25) });
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`;
}

/** chain of oval links from (x1,y1) to (x2,y2), sagging; k grows it from the start */
export function chainWrap(x1, y1, x2, y2, k = 1, { sag = 40, link = 46, c = '#c3c9d2' } = {}) {
  if (k <= 0) return '';
  const L = Math.hypot(x2 - x1, y2 - y1), n = Math.max(2, Math.round(L / link));
  let g = '';
  for (let i = 0; i < n * cl(k); i++) {
    const u = (i + 0.5) / n, px = x1 + (x2 - x1) * u, py = y1 + (y2 - y1) * u + sag * 4 * u * (1 - u);
    const a = Math.atan2(y2 - y1 + sag * 4 * (1 - 2 * u), x2 - x1) * 180 / Math.PI;
    g += `<g transform="translate(${f1(px)} ${f1(py)}) rotate(${f1(a)})">` + (i % 2
      ? `<rect x="-${link * 0.62}" y="-6" width="${link * 1.24}" height="12" rx="6" fill="${c}" ${st(4)}/>`
      : `<rect x="-${link * 0.62}" y="-17" width="${link * 1.24}" height="34" rx="17" fill="none" stroke="${INK}" stroke-width="16"/><rect x="-${link * 0.62}" y="-17" width="${link * 1.24}" height="34" rx="17" fill="none" stroke="${c}" stroke-width="8"/>`) + '</g>';
  }
  return g;
}

/** padlock; shutK 0 = shackle open, 1 = snapped shut */
export function padlock(x, y, { s = 1, shutK = 1 } = {}) {
  const lift = 26 * (1 - out3(shutK));
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})"><path d="M-42 ${-40 - lift} V${-82 - lift} A42 42 0 0 1 42 ${-82 - lift} V${-40 - lift * (shutK < 1 ? 2 : 1)}" fill="none" stroke="${INK}" stroke-width="30"/>` +
    `<path d="M-42 ${-40 - lift} V${-82 - lift} A42 42 0 0 1 42 ${-82 - lift} V${-40 - lift * (shutK < 1 ? 2 : 1)}" fill="none" stroke="#c3c9d2" stroke-width="16"/>` +
    `<rect x="-70" y="-50" width="140" height="110" rx="18" fill="#d5dae2" ${st(7)}/><path d="M-50 -30 H50" stroke="#fff" stroke-width="8" stroke-linecap="round" opacity=".7"/>` +
    `<circle cy="0" r="14" fill="${INK}"/><path d="M-7 4 L7 4 L4 34 L-4 34Z" fill="${INK}"/></g>`;
}

/** For Sale sign on a post (any 1-2 short lines) */
export function sign(x, y, s1 = 'FOR', s2 = 'SALE', { s = 1, k = 1, t = 0, c = P.red } = {}) {
  const sw = 2 * Math.sin(t * 2.4);
  const g = shadow(40, 0, 220, 0.4) + `<rect x="80" y="-420" width="26" height="420" fill="#fff" ${st(7)}/><rect x="-130" y="-410" width="236" height="26" fill="#fff" ${st(7)}/>` +
    `<g transform="rotate(${f1(sw)} -60 -384)"><path d="M-100 -384 V-364 M-20 -384 V-364" ${st(6)}/>` +
    `<rect x="-160" y="-364" width="200" height="170" rx="6" fill="${c}" ${st(8)}/><rect x="-146" y="-350" width="172" height="142" rx="4" fill="none" stroke="#fff" stroke-width="5"/>` +
    text(-60, -298, s1, { size: 56, color: '#fff' }) + text(-60, -236, s2, { size: 56, color: '#fff' }) + '</g>';
  return pop(`<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`, k, x, y);
}

/** side-view car. ghost: faded grey (the old car you still pay for); drive: wheel spin speed */
export function car(x, y, { s = 1, c = P.blue, ghost = false, t = 0, drive = 0, facing = 1 } = {}) {
  const body = ghost ? '#d7dbe1' : c, dark = ghost ? '#c3c8cf' : P.blueDark, op = ghost ? 0.75 : 1, ink = ghost ? '#9aa3b2' : INK;
  const sk = (w) => `stroke="${ink}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
  const wheel = (wx) => `<g transform="translate(${wx} -56) rotate(${f1((t * drive * 360) % 360)})"><circle r="56" fill="#2b2f38" ${sk(7)}/><circle r="28" fill="#c9ced6" ${sk(5)}/>` +
    [0, 72, 144, 216, 288].map((a) => `<path d="M0 0 L${f1(24 * Math.cos(a * Math.PI / 180))} ${f1(24 * Math.sin(a * Math.PI / 180))}" stroke="#8d95a3" stroke-width="5"/>`).join('') + '</g>';
  const g = (ghost ? '' : shadow(0, 0, 560, 0.4)) +
    `<path d="M-270 -70 Q-284 -150 -220 -168 L-140 -178 Q-80 -262 30 -262 Q130 -262 190 -180 L250 -168 Q290 -150 286 -90 L280 -70 Z" fill="${body}" ${sk(8)}/>` +
    `<path d="M-118 -184 Q-66 -244 20 -244 L20 -184 Z M44 -184 V-244 Q118 -240 164 -184Z" fill="${ghost ? '#eef0f3' : '#bfe3fb'}" ${sk(6)}/>` +
    `<path d="M-60 -150 h40 M90 -150 h40" ${sk(6)}/><path d="M-270 -110 H286" stroke="${dark}" stroke-width="10" opacity=".55"/>` +
    `<path d="M250 -150 h30 v22 h-34z" fill="${ghost ? '#eef0f3' : '#ffe9a6'}" ${sk(5)}/>` + wheel(-160) + wheel(170);
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${f1(s * facing)} ${s})" opacity="${op}">${g}</g>`;
}

/** a bill / statement / loan paper. rows: [['Monthly Payment','$1,249/mo', true], ...]; k prints it top-down. */
export function bill(x, y, { title = 'BILL', icon = '', rows = [], due = '', dueVal = '', w = 560, k = 1, rot = -4, t = 0 } = {}) {
  const rh = 64, h = 150 + Math.max(3, rows.length) * rh + (due ? 120 : 30);
  const reveal = cl(k);
  let g = `<path d="M${-w / 2} ${-h / 2} H${w / 2 - 50} L${w / 2} ${-h / 2 + 50} V${h / 2} H${-w / 2}Z" fill="#fff" ${st(7)} filter="url(#mdSoft)"/>` +
    `<path d="M${w / 2 - 50} ${-h / 2} V${-h / 2 + 50} H${w / 2}" fill="#e6e9ee" ${st(6)}/>`;
  const ix = icon ? -w / 2 + 80 : 0;
  if (icon === 'cross') g += `<g transform="translate(${ix} ${-h / 2 + 76})"><circle r="40" fill="${P.red}" ${st(5)}/><path d="M-12 -26 h24 v14 h14 v24 h-14 v14 h-24 v-14 h-14 v-24 h14z" fill="#fff"/></g>`;
  if (icon === 'car') g += `<g transform="translate(${ix} ${-h / 2 + 84}) scale(.22)">${car(0, 60, { c: P.blueDark })}</g>`;
  if (icon === 'house') g += `<g transform="translate(${ix} ${-h / 2 + 112}) scale(.14)">${house(0, 0, { bushes: false, chimney: false })}</g>`;
  g += text(icon ? -w / 2 + (icon === 'car' ? 160 : 140) : 0, -h / 2 + 96, title, { size: 50, anchor: icon ? 'start' : 'middle' });
  rows.forEach((r, i) => {
    const ry = -h / 2 + 170 + i * rh, ki = cl(reveal * (rows.length + 2) - i - 1);
    if (ki <= 0) return;
    const [lab, val, hot] = Array.isArray(r) ? r : ['', '', false];
    if (!lab) { g += fade(`<path d="M${-w / 2 + 50} ${ry} h${w * 0.45}" stroke="${P.line}" stroke-width="14" stroke-linecap="round"/><path d="M${w / 2 - 150} ${ry} h100" stroke="${P.line}" stroke-width="14" stroke-linecap="round"/>`, ki); return; }
    g += fade((hot ? `<rect x="${-w / 2 + 30}" y="${ry - 40}" width="${w - 60}" height="58" rx="10" fill="#eef1f5"/>` : '') +
      text(-w / 2 + 50, ry + 2, lab, { size: 34, anchor: 'start', weight: 700 }) +
      (hot ? `<rect x="${w / 2 - 50 - (val.length * 25 + 30)}" y="${ry - 46}" width="${val.length * 25 + 30}" height="68" rx="12" fill="#fff" stroke="${P.red}" stroke-width="5"/>` : '') +
      text(w / 2 - 65, ry + 6, val, { size: hot ? 44 : 34, anchor: 'end', color: hot ? P.red : INK }), ki);
  });
  if (due) {
    const dk = cl(reveal * (rows.length + 2) - rows.length - 1);
    const dy = h / 2 - 90;
    g += stampIn(`<rect x="${-w / 2 + 30}" y="${dy - 10}" width="${w - 60}" height="76" rx="14" fill="${P.red}" ${st(5)}/>` + text(-w / 2 + 60, dy + 42, due, { size: 38, anchor: 'start', color: '#fff' }) +
      `<rect x="${w / 2 - 230}" y="${dy + 2}" width="180" height="52" rx="10" fill="#fff"/>` + text(w / 2 - 140, dy + 42, dueVal, { size: 40, color: P.red }), dk, 0, dy + 28);
  }
  return rise(`<g transform="translate(${f1(x)} ${f1(y)}) rotate(${rot})">${g}</g>`, cl(k * 4), 60);
}

/** bank / credit / insurance card. label: 'HEALTH\nINSURANCE'; icon: 'shield' | '' */
export function card(x, y, { label = '', icon = '', c = P.blue, w = 520, k = 1, rot = -4, t = 0 } = {}) {
  const h = w * 0.63;
  let g = `<rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" rx="30" fill="${c}" ${st(8)} filter="url(#mdSoft)"/>` +
    (label ? `<path d="M${-w / 2 + 4} ${-h / 2 + 30} Q${-w / 2 + 4} ${-h / 2 + 4} ${-w / 2 + 30} ${-h / 2 + 4} H${w / 2 - 30} Q${w / 2 - 4} ${-h / 2 + 4} ${w / 2 - 4} ${-h / 2 + 30} V${-h / 2 + 150} H${-w / 2 + 4}Z" fill="${P.blueDark}" opacity=".55"/>` : `<rect x="${-w / 2 + 4}" y="${-h / 2 + 60}" width="${w - 8}" height="52" fill="${P.blueDark}"/>`) +
    `<rect x="${-w / 2 + 50}" y="${h / 2 - 160}" width="84" height="66" rx="10" fill="${P.gold}" ${st(5)}/><path d="M${-w / 2 + 50} ${h / 2 - 127} h84 M${-w / 2 + 92} ${h / 2 - 160} v66" stroke="${P.goldDark}" stroke-width="4"/>` +
    `<path d="M${w / 2 - 110} ${h / 2 - 150} q14 22 0 44 M${w / 2 - 86} ${h / 2 - 160} q22 32 0 64 M${w / 2 - 62} ${h / 2 - 170} q30 42 0 84" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"/>` +
    `<path d="M${-w / 2 + 50} ${h / 2 - 54} h${w * 0.55} M${-w / 2 + 50} ${h / 2 - 24} h${w * 0.3}" stroke="#fff" stroke-width="12" stroke-linecap="round" opacity=".9"/>`;
  if (icon === 'shield') g += `<g transform="translate(${-w / 2 + 90} ${-h / 2 + 78})"><path d="M0 -48 L40 -34 V0 Q40 34 0 52 Q-40 34 -40 0 V-34Z" fill="#fff" ${st(5)}/><path d="M-9 -22 h18 v13 h13 v18 h-13 v13 h-18 v-13 h-13 v-18 h13z" fill="${P.blue}"/></g>`;
  label.split('\n').forEach((l, i) => { g += text(icon ? -w / 2 + 160 : -w / 2 + 50, -h / 2 + 66 + i * 54, l, { size: 50, color: '#fff', anchor: 'start' }); });
  return pop(`<g transform="translate(${f1(x)} ${f1(y)}) rotate(${rot})">${g}</g>`, k, x, y);
}

/** stack of bills (n bundles); grow 0..1 builds the stack bundle by bundle */
export function cash(x, y, { n = 3, s = 1, grow = 1, t = 0 } = {}) {
  let g = shadow(0, 0, 300, 0.4);
  const m = Math.ceil(n * cl(grow));
  for (let i = 0; i < m; i++) {
    const dy = -i * 38, dx = (i % 2 ? 8 : -6);
    g += `<g transform="translate(${dx} ${dy})"><path d="M-140 -40 L120 -40 L150 -14 L-110 -14Z" fill="${P.cash}" ${st(6)}/><rect x="-110" y="-14" width="260" height="14" fill="${P.cashDark}" ${st(5)} opacity=".9"/>` +
      `<ellipse cx="5" cy="-27" rx="24" ry="9" fill="none" stroke="${P.cashDark}" stroke-width="4"/><rect x="-12" y="-42" width="30" height="32" fill="#f2f0e6" ${st(3)} opacity=".9"/></g>`;
  }
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`;
}

/** single banknote (money sign in a circle), flying/floating: rot in degrees */
export const note = (x, y, { s = 1, rot = 0 } = {}) => `<g transform="translate(${f1(x)} ${f1(y)}) rotate(${f1(rot)}) scale(${s})"><rect x="-90" y="-46" width="180" height="92" rx="10" fill="${P.cash}" ${st(6)}/>` +
  `<rect x="-74" y="-32" width="148" height="64" rx="6" fill="none" stroke="${P.cashDark}" stroke-width="4"/><circle r="26" fill="#d6ead0" stroke="${P.cashDark}" stroke-width="4"/>${text(0, 13, CUR, { size: 38, color: P.cashDark })}</g>`;

/** banknotes flying from (x1,y1) to (x2,y2): k 0..1 along the path, n notes in a stream */
export function flyingCash(x1, y1, x2, y2, k, { n = 6, s = 0.7, arc = -220 } = {}) {
  let g = '';
  for (let i = 0; i < n; i++) {
    const u = cl(k * 1.6 - i * 0.12);
    if (u <= 0 || u >= 1) continue;
    const px = x1 + (x2 - x1) * u, py = y1 + (y2 - y1) * u + arc * 4 * u * (1 - u);
    g += note(px, py, { s: s * (0.9 + 0.1 * Math.sin(i)), rot: (u * 540 + i * 40) % 360 * 0.3 - 40 });
  }
  return g;
}

/** stack of gold coins; grow 0..1 */
export function coins(x, y, { n = 6, s = 1, grow = 1 } = {}) {
  let g = shadow(0, 0, 170, 0.4);
  const m = Math.ceil(n * cl(grow));
  for (let i = 0; i < m; i++) g += `<g transform="translate(${(i % 3) * 3 - 3} ${-i * 22})"><rect x="-70" y="-24" width="140" height="24" fill="${P.goldDark}" ${st(5)}/><ellipse cx="0" cy="-24" rx="70" ry="18" fill="${P.gold}" ${st(5)}/></g>`;
  if (m) g += text(0, -m * 22 - 12, CUR, { size: 30, color: P.goldDark });
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`;
}

/** piggy bank; crackK breaks it (cracks draw on), coinK drops a coin into the slot */
export function piggy(x, y, { s = 1, crackK = 0, coinK = 0, t = 0 } = {}) {
  let g = shadow(0, 0, 320, 0.4) +
    `<path d="M-120 -40 V0 h40 v-30 M80 -40 V0 h-40 v-30" fill="#f4a9b8" ${st(7)}/>` +
    `<ellipse cx="0" cy="-130" rx="170" ry="120" fill="#f7b6c4" ${st(8)}/><path d="M-60 -234 L-90 -290 L-20 -248Z" fill="#f4a9b8" ${st(7)}/>` +
    `<ellipse cx="170" cy="-130" rx="40" ry="46" fill="#f4a9b8" ${st(7)}/><circle cx="160" cy="-140" r="7" fill="${INK}"/><circle cx="182" cy="-120" r="7" fill="${INK}"/>` +
    `<circle cx="100" cy="-170" r="10" fill="${INK}"/><path d="M-40 -246 h70" stroke="${INK}" stroke-width="12" stroke-linecap="round"/><path d="M-170 -150 q-40 -10 -36 -40 q4 -24 26 -10" fill="none" ${st(6)}/>`;
  if (crackK > 0) g += draw('M-20 -248 L-4 -200 L-34 -160 L-6 -110 L-40 -60', crackK, { c: INK, w: 6, len: 260 }) + draw('M-6 -110 L40 -96 L60 -50', cl(crackK * 1.5 - 0.5), { c: INK, w: 6, len: 140 });
  if (coinK > 0 && coinK < 1) g += `<g transform="translate(-5 ${f1(-420 + 180 * out3(coinK))})"><ellipse rx="34" ry="34" fill="${P.gold}" ${st(5)}/>${text(0, 13, '$', { size: 36, color: P.goldDark })}</g>`;
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`;
}

/** bank building with columns; name on the pediment */
export function bank(x, y, { s = 1, name = 'BANK', k = 1 } = {}) {
  let g = shadow(0, 0, 640, 0.4) + `<path d="M-300 -430 L0 -560 L300 -430Z" fill="#e9ecf1" ${st(8)}/>` + text(0, -456, name, { size: 46 }) +
    `<rect x="-280" y="-430" width="560" height="40" fill="#d5dae2" ${st(7)}/>` +
    [-210, -105, 0, 105, 210].map((cx) => `<rect x="${cx - 30}" y="-390" width="60" height="320" fill="#fff" ${st(7)}/><path d="M${cx - 10} -370 V-90 M${cx + 10} -370 V-90" stroke="${P.line}" stroke-width="5"/>`).join('') +
    `<rect x="-310" y="-70" width="620" height="34" fill="#d5dae2" ${st(7)}/><rect x="-340" y="-36" width="680" height="36" fill="#c9ced6" ${st(7)}/>`;
  return pop(`<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`, k, x, y);
}

/** wallet, open: k slides a card/bills out; empty shows moths-free emptiness (just the open pocket) */
export function wallet(x, y, { s = 1, k = 0, empty = false } = {}) {
  const lift = 90 * out3(cl(k));
  let g = shadow(0, 0, 320, 0.4);
  if (!empty) g += `<g transform="translate(0 ${f1(-lift)})">${note(-30, -170, { s: 0.9, rot: -8 })}${note(20, -160, { s: 0.9, rot: 6 })}</g>`;
  g += `<rect x="-160" y="-210" width="320" height="200" rx="26" fill="#7a4a2c" ${st(8)}/><path d="M-160 -150 H160" stroke="#5e3820" stroke-width="8"/>` +
    `<rect x="60" y="-140" width="120" height="70" rx="20" fill="#8e5a37" ${st(7)}/><circle cx="100" cy="-105" r="12" fill="${P.gold}" ${st(4)}/>`;
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`;
}

/** wall calendar; flip 0..n flips n pages (shows the month/day text of each step), top text small */
export function calendar(x, y, { pages = ['JAN'], big = [''], flip = 0, s = 1, k = 1, ring = true } = {}) {
  const i = Math.min(pages.length - 1, Math.floor(flip)), u = flip - Math.floor(flip);
  const face = (j) => `<rect x="-170" y="-170" width="340" height="300" rx="18" fill="#fff" ${st(7)}/><rect x="-170" y="-170" width="340" height="90" rx="18" fill="${P.red}" ${st(7)}/>` +
    `<rect x="-166" y="-110" width="332" height="30" fill="${P.red}"/>` + text(0, -106, pages[j] || '', { size: 54, color: '#fff' }) + text(0, 70, big[j] || big[0] || '', { size: 120 });
  let g = face(i);
  if (u > 0.02 && i + 1 < pages.length) g = face(i + 1) + `<g transform="translate(0 -170) scale(1 ${f1(Math.cos(u * Math.PI / 2 * 2) * (u < 0.5 ? 1 : 0))}) translate(0 170)">${face(i)}</g>`;
  if (ring) g += [-90, 0, 90].map((cx) => `<rect x="${cx - 10}" y="-196" width="20" height="50" rx="10" fill="#c9ced6" ${st(5)}/>`).join('');
  return pop(`<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`, k, x, y);
}

/** shopping cart with item blocks (n) */
export function cart(x, y, { s = 1, n = 3, t = 0 } = {}) {
  let g = shadow(0, 0, 360, 0.4);
  const cols = [P.red, P.gold, P.green, P.blue, '#f08a7a'];
  for (let i = 0; i < n; i++) g += `<rect x="${-120 + i * 62}" y="${-250 - (i % 2) * 30}" width="70" height="${90 + (i % 2) * 30}" rx="8" fill="${cols[i % 5]}" ${st(6)}/>`;
  g += `<path d="M-230 -320 L-180 -320 L-140 -110 H150 L190 -250 H-160" fill="none" ${st(10)}/><path d="M-160 -250 H190 L150 -110 H-140Z" fill="#e9ecf1" opacity=".55"/>` +
    `<path d="M-120 -230 L-100 -130 M-40 -240 L-30 -120 M40 -240 L40 -120 M120 -240 L110 -120" stroke="${INK}" stroke-width="5"/>` +
    `<circle cx="-110" cy="-40" r="32" fill="#2b2f38" ${st(6)}/><circle cx="120" cy="-40" r="32" fill="#2b2f38" ${st(6)}/>`;
  return `<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`;
}

/** price tag hanging on a string: value text, swings a little */
export function tag(x, y, value, { k = 1, t = 0, c = '#fff', color = P.red, size = 64 } = {}) {
  const w = value.length * size * 0.6 + 120, sw = 4 * Math.sin(t * 2.2);
  const g = `<g transform="rotate(${f1(sw)})"><path d="M${-w / 2} 60 L${w / 2 - 50} 60 L${w / 2} 100 L${w / 2 - 50} 140 L${-w / 2} 140Z" fill="${c}" ${st(7)} filter="url(#mdSoft)"/>` +
    `<circle cx="${w / 2 - 44}" cy="100" r="10" fill="#fff" ${st(4)}/>${text(-24, 124, value, { size, color })}<path d="M0 0 Q${w / 4} 20 ${w / 2 - 44} 100" fill="none" ${st(5)}/></g>`;
  return pop(`<g transform="translate(${f1(x)} ${f1(y)})">${g}</g>`, k, x, y + 100);
}

/** clock face; hands spin with t*speed */
export function clock(x, y, { r = 120, t = 0, speed = 1, k = 1 } = {}) {
  const a = t * speed * 360, b = a / 12;
  const g = `<circle r="${r}" fill="#fff" ${st(8)} filter="url(#mdSoft)"/>` + Array.from({ length: 12 }, (_, i) => {
    const q = i * 30 * Math.PI / 180;
    return `<path d="M${f1(Math.sin(q) * r * 0.78)} ${f1(-Math.cos(q) * r * 0.78)} L${f1(Math.sin(q) * r * 0.88)} ${f1(-Math.cos(q) * r * 0.88)}" ${st(5)}/>`;
  }).join('') + `<path d="M0 0 L0 ${-r * 0.7}" ${st(8)} transform="rotate(${f1(a)})"/><path d="M0 0 L0 ${-r * 0.45}" ${st(10)} transform="rotate(${f1(b)})"/><circle r="10" fill="${P.red}" ${st(4)}/>`;
  return pop(`<g transform="translate(${f1(x)} ${f1(y)})">${g}</g>`, k, x, y);
}

/** generic paper document with lines; title on top; stampText adds a stamp at stampK */
export function doc(x, y, { title = '', lines = 5, w = 380, k = 1, rot = 3, stampText = '', stampK = 0, hl = -1 } = {}) {
  const h = w * 1.3;
  let g = `<path d="M${-w / 2} ${-h / 2} H${w / 2 - 50} L${w / 2} ${-h / 2 + 50} V${h / 2} H${-w / 2}Z" fill="#fff" ${st(7)} filter="url(#mdSoft)"/>` +
    `<path d="M${w / 2 - 50} ${-h / 2} V${-h / 2 + 50} H${w / 2}" fill="#e6e9ee" ${st(6)}/>` + (title ? text(0, -h / 2 + 80, title, { size: 42 }) : '');
  for (let i = 0; i < lines; i++) {
    const ly = -h / 2 + 140 + i * 50;
    if (i === hl) g += `<rect x="${-w / 2 + 30}" y="${ly - 20}" width="${w - 60}" height="40" rx="6" fill="#ffe27a" opacity=".8"/>`;
    g += `<path d="M${-w / 2 + 44} ${ly} h${(w - 88) * (i % 3 === 2 ? 0.6 : 1)}" stroke="${P.line}" stroke-width="13" stroke-linecap="round"/>`;
  }
  if (stampText) g += stamp(0, h / 2 - 110, stampText, { k: stampK, size: 56 });
  return rise(`<g transform="translate(${f1(x)} ${f1(y)}) rotate(${rot})">${g}</g>`, k, 60);
}

/** simple person icon (customers, buyers, a crowd) in flat colours: colour c, k pops it in */
export function person(x, y, { s = 1, c = P.blue, skin = P.skin, hair = P.hair, k = 1, face = 'smile' } = {}) {
  const mouth = face === 'sad' ? 'M-14 -238 Q0 -248 14 -238' : face === 'shock' ? '' : 'M-14 -244 Q0 -232 14 -244';
  const g = shadow(0, 0, 170, 0.4) + `<path d="M-70 0 V-120 Q-70 -180 0 -180 Q70 -180 70 -120 V0Z" fill="${c}" ${st(7)}/>` +
    `<circle cx="0" cy="-260" r="62" fill="${skin}" ${st(7)}/><path d="M-62 -262 Q-64 -330 0 -330 Q64 -330 62 -262 Q40 -300 0 -296 Q-40 -300 -62 -262Z" fill="${hair}" ${st(6)}/>` +
    `<circle cx="-22" cy="-262" r="7" fill="${INK}"/><circle cx="22" cy="-262" r="7" fill="${INK}"/>` +
    (face === 'shock' ? `<ellipse cx="0" cy="-232" rx="10" ry="13" fill="#7d1d22" ${st(4)}/>` : `<path d="${mouth}" fill="none" ${st(5)}/>`);
  return pop(`<g transform="translate(${f1(x)} ${f1(y)}) scale(${s})">${g}</g>`, k, x, y);
}

// ---------- charts (white cards, thick ink, red highlight) ----------
/** chart board: frame + axes; returns the inner box mapper */
function board(x, y, w, h, { title = '', k = 1 } = {}) {
  return `<rect x="${x - w / 2}" y="${y - h / 2}" width="${w}" height="${h}" rx="26" fill="#fff" ${st(7)} filter="url(#mdSoft)"/>` +
    (title ? text(x, y - h / 2 + 64, title, { size: 46 }) : '') +
    `<path d="M${x - w / 2 + 70} ${y - h / 2 + (title ? 100 : 50)} V${y + h / 2 - 60} H${x + w / 2 - 50}" fill="none" ${st(6)}/>`;
}

/** bar chart: values [{v, label, hot}], bars grow with k one after another; the hot bar is red, others blue */
export function bars(x, y, items, { w = 900, h = 560, k = 1, title = '', fmt = (v) => String(v), max = 0 } = {}) {
  const top = y - h / 2 + (title ? 120 : 70), base = y + h / 2 - 60, left = x - w / 2 + 100, right = x + w / 2 - 70;
  const m = max || Math.max(...items.map((i) => i.v)), bw = (right - left) / items.length;
  let g = board(x, y, w, h, { title, k });
  items.forEach((it, i) => {
    const ki = out3(cl(k * (items.length + 1) - i));
    const bh = (base - top - 50) * (it.v / m) * ki, bx = left + i * bw + bw * 0.18;
    g += `<rect x="${f1(bx)}" y="${f1(base - bh)}" width="${f1(bw * 0.64)}" height="${f1(bh)}" fill="${it.hot ? P.red : P.blue}" ${st(6)}/>`;
    if (ki > 0.9) g += text(bx + bw * 0.32, base - bh - 18, fmt(it.v), { size: 38, color: it.hot ? P.red : INK });
    if (it.label) g += text(bx + bw * 0.32, base + 44, it.label, { size: 30, weight: 700 });
  });
  return pop(`<g>${g}</g>`, cl(k * 5), x, y);
}

/** line chart: pts [[x0..1, y0..1], ...] in the board; draws on with k and ends in a red arrow + optional end label */
export function lineChart(x, y, pts, { w = 900, h = 560, k = 1, title = '', end = '', c = P.red, marks = [] } = {}) {
  const top = y - h / 2 + (title ? 130 : 80), base = y + h / 2 - 80, left = x - w / 2 + 100, right = x + w / 2 - 90;
  const X = (u) => left + (right - left) * u, Y = (v) => base - (base - top) * v;
  const d = 'M' + pts.map(([u, v]) => `${f1(X(u))} ${f1(Y(v))}`).join(' L');
  let len = 0;
  for (let i = 1; i < pts.length; i++) len += Math.hypot(X(pts[i][0]) - X(pts[i - 1][0]), Y(pts[i][1]) - Y(pts[i - 1][1]));
  let g = board(x, y, w, h, { title, k });
  g += draw(d, k, { c, w: 12, len: len + 10 });
  marks.forEach(([u, lab], i) => {
    if (k < u) return;
    const p = pts.reduce((a, b) => (Math.abs(b[0] - u) < Math.abs(a[0] - u) ? b : a));
    g += pop(`<circle cx="${f1(X(p[0]))}" cy="${f1(Y(p[1]))}" r="13" fill="#fff" ${st(6)}/>` + text(X(p[0]), Y(p[1]) - 30, lab, { size: 30, outline: 6 }), cl((k - u) * 8), X(p[0]), Y(p[1]));
  });
  if (k >= 0.98) {
    const [a, b] = [pts[pts.length - 2], pts[pts.length - 1]];
    g += arrow(X(a[0]), Y(a[1]), X(b[0]) + 30 * Math.sign(X(b[0]) - X(a[0]) || 1), Y(b[1]) - 30 * Math.sign(Y(a[1]) - Y(b[1]) || 1), 1, { c, w: 12, bend: 0 });
    if (end) g += text(X(b[0]) - 10, Y(b[1]) - 46, end, { size: 48, color: c, anchor: 'end', outline: 8 });
  }
  return pop(`<g>${g}</g>`, cl(k * 5), x, y);
}

/** donut: pct 0..100 filled in red with k; centre text */
export function donut(x, y, pct, { r = 200, k = 1, label = '', c = P.red, rest = '#e3e7ed' } = {}) {
  const C = 2 * Math.PI * r, p = pct / 100 * out3(cl(k));
  const g = `<circle r="${r + 44}" fill="#fff" ${st(7)} filter="url(#mdSoft)"/><circle r="${r}" fill="none" stroke="${rest}" stroke-width="70"/>` +
    `<circle r="${r}" fill="none" stroke="${c}" stroke-width="70" stroke-dasharray="${f1(C * p)} ${f1(C)}" transform="rotate(-90)"/>` +
    `<circle r="${r - 36}" fill="none" ${st(6)}/><circle r="${r + 36}" fill="none" ${st(6)}/>` +
    text(0, 30, `${Math.round(pct * out3(cl(k)))}%`, { size: r * 0.55, color: c }) + (label ? text(0, 30 + r * 0.38, label, { size: r * 0.18 }) : '');
  return pop(`<g transform="translate(${f1(x)} ${f1(y)})">${g}</g>`, cl(k * 4), x, y);
}

/** versus split: two panels with titles; kL/kR reveal them. Put objects on top yourself at x=480 / x=1440. */
export function versus(leftTitle, rightTitle, { kL = 1, kR = 1, cL = P.blueSoft, cR = P.redSoft, vsK = 1 } = {}) {
  return slide(`<rect x="0" y="0" width="960" height="1080" fill="${cL}"/>` + text(480, 150, leftTitle, { size: 76 }), kL, -500) +
    slide(`<rect x="960" y="0" width="960" height="1080" fill="${cR}"/>` + text(1440, 150, rightTitle, { size: 76, color: P.red }), kR, 500) +
    pop(`<circle cx="960" cy="540" r="74" fill="#fff" ${st(8)}/>` + text(960, 566, 'VS', { size: 70 }), vsK, 960, 540);
}

/** check / cross list: items [[text, ok]], revealed one by one with k */
export function checklist(x, y, items, { k = 1, size = 52, gap = 100, title = '' } = {}) {
  let g = title ? text(x, y - 40, title, { size: size * 1.15, anchor: 'start' }) : '';
  items.forEach(([s, ok], i) => {
    const ki = cl(k * (items.length + 0.5) - i);
    g += rise(`<g transform="translate(${x} ${y + 50 + i * gap})"><rect x="0" y="-${size * 0.9}" width="${size * 1.2}" height="${size * 1.2}" rx="12" fill="#fff" ${st(6)}/>` +
      (ki > 0.5 ? (ok ? `<path d="M${size * 0.2} -${size * 0.3} l${size * 0.25} ${size * 0.3} l${size * 0.5} -${size * 0.6}" fill="none" stroke="${P.green}" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>`
        : `<path d="M${size * 0.25} -${size * 0.6} l${size * 0.7} ${size * 0.7} M${size * 0.95} -${size * 0.6} l-${size * 0.7} ${size * 0.7}" stroke="${P.red}" stroke-width="12" stroke-linecap="round"/>`) : '') +
      text(size * 1.6, 0, s, { size, anchor: 'start' }) + '</g>', ki, 30);
  });
  return g;
}

/** step chain (the trap): boxes with arrows between, revealed in turn: steps ['Low rate', 'Rates jump', 'Nobody sells'] */
export function steps(y, items, { k = 1, w = 420, gap = 140, size = 44, hot = -1 } = {}) {
  const total = items.length * w + (items.length - 1) * gap;
  let g = '', x0 = 960 - total / 2;
  items.forEach((s, i) => {
    const ki = cl(k * (items.length * 2) - i * 2), cx = x0 + w / 2;
    g += pop(`<rect x="${f1(x0)}" y="${y - 90}" width="${w}" height="180" rx="24" fill="${i === hot ? P.redSoft : '#fff'}" ${st(7)} filter="url(#mdSoft)"/>` +
      `<circle cx="${f1(x0 + 40)}" cy="${y - 90}" r="30" fill="${i === hot ? P.red : INK}"/>` + text(x0 + 40, y - 78, String(i + 1), { size: 34, color: '#fff' }) +
      String(s).split('\n').map((l, j, a) => text(cx, y + 16 + (j - (a.length - 1) / 2) * size * 1.1, l, { size, color: i === hot ? P.red : INK })).join(''), ki, cx, y);
    if (i < items.length - 1) g += arrow(x0 + w + 16, y, x0 + w + gap - 16, y, cl(k * (items.length * 2) - i * 2 - 1), { bend: 0, w: 10, c: INK });
    x0 += w + gap;
  });
  return g;
}

/** money flow: where each $1 goes. parts [{label, v, c}], k splits the dollar bar into labelled pieces */
export function split(y, parts, { k = 1, w = 1500, h = 140, title = '' } = {}) {
  const sum = parts.reduce((a, p) => a + p.v, 0), x0 = 960 - w / 2, gapMax = 24;
  let g = title ? text(960, y - h / 2 - 60, title, { size: 56 }) : '', x = x0;
  const ks = out3(cl(k));
  parts.forEach((p, i) => {
    const pw = w * p.v / sum, px = x + i * gapMax * ks;
    g += `<rect x="${f1(px)}" y="${y - h / 2}" width="${f1(pw)}" height="${h}" rx="14" fill="${p.c || [P.red, P.blue, P.gold, P.green, '#8a94a6'][i % 5]}" ${st(6)}/>`;
    if (ks > 0.6) g += fade(text(px + pw / 2, y + 18, `${Math.round(p.v / sum * 100)}%`, { size: Math.min(56, pw * 0.4), color: '#fff' }) +
      text(px + pw / 2, y + h / 2 + 60, p.label, { size: Math.min(40, Math.max(24, pw * 0.16)) }), (ks - 0.6) * 2.5);
    x += pw;
  });
  return g;
}
