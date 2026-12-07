// money_desk host: the suited finance explainer (brown hair, mustache, navy suit, red tie, round white hands).
// Every frame is a pure function of t.
//
//   import { host, hostAt, FACES, POSES, MARKS } from '/agent_kit/looks/money_desk/host.js';
//   svg.innerHTML = host(t, { pose: 'present', face: 'happy', talking: true, mark: 'alert', x: 420, y: 960, scale: 1 });
//   svg.innerHTML = host(t, { face: 'shocked', closeup: true, x: 960, y: 540, scale: 3 });   // head only
//
// Local frame: feet at (0,0), y up is negative, about 570 units tall at scale 1 (head ~180 wide: a chibi build).
import { P } from './palette.js';

const INK = P.ink, W = 7;
const sin = Math.sin, cos = Math.cos, TAU = Math.PI * 2;
const n = (v) => +v.toFixed(2);

// other people in a story: host(t, { outfit: OUTFITS.buyer, ... }) or your own { suit, tie, hair, skin, pants, stache }
// the money sign on cash, coin, bag and the 'money' mark: '$' here, prep_desk sets '£'
let CUR = '$';
export const setCurrency = (c) => { CUR = c; };
export const OUTFITS = {
  buyer: { suit: '#3aa84a', suitDark: '#2b7f37', tie: '#f2b632', hair: '#2a1d17', hairDark: '#1a110c', stache: '' },
  banker: { suit: '#4a4f5c', suitDark: '#363a44', tie: '#2f6fd6', hair: '#9aa3b2', hairDark: '#7a8394', skin: '#f1c9a5' },
  worker: { suit: '#2f6fd6', suitDark: '#1f4fa8', tie: '#2f6fd6', hair: '#1d1712', hairDark: '#0f0b08', skin: '#c98d5e', skinShade: '#b07a4e', stache: '' },
  woman: { suit: '#b8322a', suitDark: '#8f2520', tie: '#fff', hair: '#3a2416', hairDark: '#24160d', skin: '#f3c6a0', stache: '', long: true },
  seller: { suit: '#7a4a2c', suitDark: '#5e3820', tie: '#e3141b', hair: '#d9b25a', hairDark: '#a9873b', stache: '' },
};

export const FACES = ['smile', 'happy', 'talk', 'surprised', 'shocked', 'worried', 'sad', 'thinking', 'smug', 'angry', 'wink', 'laugh'];
export const MARKS = ['alert', 'alertL', 'question', 'sweat', 'idea', 'sparkle', 'money'];

function blink(t, seed = 3) {
  const period = 3.4 + (seed % 4) * 0.21;
  const k = ((t + seed * 0.41) % period) / period;
  return k > 0.965;
}

let C = P;   // colours of the person being drawn (host() swaps in an outfit)

// ---------- face (head centre 0,0, radius 90) ----------
function eyes(face, t, look) {
  const [lx, ly] = look || (face === 'thinking' ? [8, -8] : face === 'smug' ? [6, 0] : [0, 0]);
  const shut = blink(t) && !['shocked', 'surprised', 'laugh', 'wink'].includes(face);
  const arc = (x) => `<path d="M${x - 11} 8 Q${x} -6 ${x + 11} 8" fill="none" stroke="${INK}" stroke-width="6" stroke-linecap="round"/>`;
  if (face === 'laugh') return arc(-30) + arc(30);
  if (shut) return [-30, 30].map((x) => `<path d="M${x - 10} 6 Q${x} 10 ${x + 10} 6" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`).join('');
  const one = (x, wink) => {
    if (wink) return arc(x);
    if (face === 'shocked') return `<circle cx="${x}" cy="2" r="15" fill="#fff" stroke="${INK}" stroke-width="5"/><circle cx="${x + lx * 0.5}" cy="${2 + ly * 0.5}" r="5" fill="${INK}"/>`;
    const ry = face === 'surprised' ? 13 : face === 'smug' ? 6 : 10, rx = face === 'surprised' ? 9 : 7.5;
    return `<ellipse cx="${x + lx}" cy="${4 + ly}" rx="${rx}" ry="${ry}" fill="${INK}"/><circle cx="${x + lx + 2.5}" cy="${ly - 1}" r="2.6" fill="#fff"/>`;
  };
  return one(-30, false) + one(30, face === 'wink');
}

function brows(face) {
  const b = (x, y1, y2) => `<path d="M${x - 12} ${y1} Q${x} ${Math.min(y1, y2) - 5} ${x + 12} ${y2}" fill="none" stroke="${C.hairDark}" stroke-width="6" stroke-linecap="round"/>`;
  switch (face) {
    case 'surprised': case 'shocked': return b(-30, -30, -30) + b(30, -30, -30);
    case 'worried': case 'sad': return b(-30, -16, -24) + b(30, -24, -16);
    case 'angry': return b(-30, -26, -14) + b(30, -14, -26);
    case 'thinking': return b(-30, -18, -18) + b(30, -28, -24);
    case 'smug': return b(-30, -18, -20) + b(30, -24, -20);
    default: return b(-30, -18, -19) + b(30, -19, -18);
  }
}

function talkOpen(t) {   // 0..1 mouth opening, syllable-like rhythm
  const v = 0.5 + 0.5 * sin(t * 15.3) * sin(t * 4.1 + 1) + 0.2 * sin(t * 23.7);
  return Math.max(0, Math.min(1, v));
}

function mouth(face, t, talking) {
  const y = 56;
  const open = (h, w = 22) => `<path d="M${-w} ${y - 4} Q0 ${y - 2} ${w} ${y - 4} Q${w * 0.8} ${y + h} 0 ${y + h + 2} Q${-w * 0.8} ${y + h} ${-w} ${y - 4}Z" fill="#7d1d22" stroke="${INK}" stroke-width="4.5" stroke-linejoin="round"/>` +
    (h > 10 ? `<ellipse cx="0" cy="${y + h - 4}" rx="${w * 0.45}" ry="${Math.min(7, h * 0.3)}" fill="#e85a60"/>` : '');
  if (talking && !['shocked', 'surprised'].includes(face)) {
    const o = talkOpen(t);
    return o < 0.15 ? `<path d="M-18 ${y} Q0 ${y + 12} 18 ${y}" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>` : open(6 + 20 * o, 20);
  }
  switch (face) {
    case 'happy': case 'laugh': return open(face === 'laugh' ? 26 : 20, 24);
    case 'surprised': return `<ellipse cx="0" cy="${y + 6}" rx="10" ry="13" fill="#7d1d22" stroke="${INK}" stroke-width="4.5"/>`;
    case 'shocked': return `<ellipse cx="0" cy="${y + 8}" rx="15" ry="${19 + 1.5 * sin(t * 20)}" fill="#7d1d22" stroke="${INK}" stroke-width="4.5"/>`;
    case 'worried': return `<path d="M-18 ${y + 6} q6 -6 12 0 t12 0 t12 0" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`;
    case 'sad': return `<path d="M-16 ${y + 10} Q0 ${y - 2} 16 ${y + 10}" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`;
    case 'angry': return `<path d="M-16 ${y + 6} L16 ${y + 6}" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`;
    case 'thinking': return `<path d="M-6 ${y + 6} Q8 ${y + 2} 18 ${y + 6}" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`;
    case 'smug': return `<path d="M-14 ${y + 4} Q6 ${y + 12} 20 ${y - 2}" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`;
    default: return `<path d="M-20 ${y} Q0 ${y + 16} 20 ${y}" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>`;
  }
}

function stache(face, t, talking) {
  const lift = talking ? 2 * talkOpen(t) : face === 'happy' || face === 'laugh' ? 3 : 0;
  const y = 36 - lift;
  return `<path d="M0 ${y - 4} C-10 ${y - 12} -30 ${y - 12} -38 ${y - 2} C-44 ${y + 6} -40 ${y + 12} -32 ${y + 8} C-28 ${y + 4} -24 ${y + 4} -20 ${y + 6} ` +
    `C-12 ${y + 8} -6 ${y + 4} 0 ${y + 2} C6 ${y + 4} 12 ${y + 8} 20 ${y + 6} C24 ${y + 4} 28 ${y + 4} 32 ${y + 8} C40 ${y + 12} 44 ${y + 6} 38 ${y - 2} ` +
    `C30 ${y - 12} 10 ${y - 12} 0 ${y - 4}Z" fill="${C.stache}" stroke="${INK}" stroke-width="3.5" stroke-linejoin="round"/>`;
}

function hair() {
  return `<path d="M-90 14 C-98 -52 -58 -100 2 -100 C62 -100 100 -56 90 14 L80 12 C78 -16 70 -30 58 -38 C40 -30 12 -30 -6 -42 C-20 -32 -44 -30 -62 -36 C-72 -24 -78 -8 -80 12 Z" ` +
    `fill="${C.hair}" stroke="${INK}" stroke-width="${W}" stroke-linejoin="round"/>` +
    `<path d="M-6 -42 C10 -60 34 -66 52 -62" fill="none" stroke="${C.hairDark}" stroke-width="5" stroke-linecap="round" opacity=".7"/>`;
}

function head(face, t, talking, look) {
  let s = (C.long ? `<path d="M-96 -10 C-112 70 -100 130 -74 160 L74 160 C100 130 112 70 96 -10Z" fill="${C.hair}" stroke="${INK}" stroke-width="${W}" stroke-linejoin="round"/>` : '') + [-1, 1].map((sd) => `<circle cx="${sd * 88}" cy="16" r="17" fill="${C.skin}" stroke="${INK}" stroke-width="${W - 1}"/>` +
    `<path d="M${sd * 86} 8 q${sd * 6} 8 0 16" fill="none" stroke="${C.skinShade}" stroke-width="4" stroke-linecap="round"/>`).join('');
  s += `<circle cx="0" cy="0" r="90" fill="${C.skin}" stroke="${INK}" stroke-width="${W}"/>`;
  s += hair();
  s += [-1, 1].map((sd) => `<ellipse cx="${sd * 52}" cy="32" rx="13" ry="9" fill="${C.cheek}" opacity="${face === 'happy' || face === 'laugh' || face === 'smile' ? 0.5 : 0.28}"/>`).join('');
  s += eyes(face, t, look) + brows(face);
  s += `<path d="M-3 16 Q5 22 -1 28" fill="none" stroke="${C.skinShade}" stroke-width="4.5" stroke-linecap="round"/>`;
  s += mouth(face, t, talking) + (C.stache ? stache(face, t, talking) : '');
  return s;
}

// ---------- marks beside the head (drawn in head space, pop in with `markT` seconds since they appeared) ----------
function mark(kind, t, mt) {
  const pop = mt === undefined ? 1 : Math.min(1, mt / 0.22) * (1 + 0.25 * sin(Math.min(1, mt / 0.35) * Math.PI));
  const wig = 4 * sin(t * 9);
  const R = C.red;
  const ticks = (sx) => `<g transform="translate(${sx * 120} -70) scale(${n(pop * sx)} ${n(pop)}) rotate(${n(wig * 0.4)})">` +
    `<path d="M0 -10 L22 -44 M8 12 L46 0 M4 34 L38 50" stroke="${R}" stroke-width="9" stroke-linecap="round"/></g>`;
  switch (kind) {
    case 'alert': return ticks(1);
    case 'alertL': return ticks(-1);
    case 'question': return `<g transform="translate(130 -96) scale(${n(pop)}) rotate(${n(wig)})"><text x="0" y="0" text-anchor="middle" font-family="Outfit" font-weight="800" font-size="96" fill="${R}" stroke="#fff" stroke-width="6" paint-order="stroke">?</text></g>`;
    case 'sweat': {
      const dy = (t * 40) % 50;
      return `<g transform="translate(96 ${-50 + dy}) scale(${n(pop)})"><path d="M0 -22 C10 -6 16 4 16 12 A16 16 0 0 1 -16 12 C-16 4 -10 -6 0 -22Z" fill="#7cc4f2" stroke="${INK}" stroke-width="4"/></g>`;
    }
    case 'idea': return `<g transform="translate(0 -168) scale(${n(pop)})"><circle r="${30 + 2 * sin(t * 6)}" fill="#ffe27a" stroke="${INK}" stroke-width="5"/>` +
      `<rect x="-13" y="26" width="26" height="18" rx="4" fill="#c9ced6" stroke="${INK}" stroke-width="4"/>` +
      [0, 1, 2, 3, 4].map((i) => { const a = -150 + i * 30; return `<path d="M${n(44 * cos(a * Math.PI / 180))} ${n(44 * sin(a * Math.PI / 180))} L${n(62 * cos(a * Math.PI / 180))} ${n(62 * sin(a * Math.PI / 180))}" stroke="${C.gold}" stroke-width="6" stroke-linecap="round"/>`; }).join('') + '</g>';
    case 'sparkle': return [[120, -80, 1], [-118, -40, 0.7], [100, 20, 0.6]].map(([x, y, s], i) => {
      const k = n(pop * s * (0.8 + 0.25 * sin(t * 5 + i * 2)));
      return `<path transform="translate(${x} ${y}) scale(${k})" d="M0 -28 Q4 -4 28 0 Q4 4 0 28 Q-4 4 -28 0 Q-4 -4 0 -28Z" fill="${C.gold}" stroke="${INK}" stroke-width="4"/>`;
    }).join('');
    case 'money': return [0, 1, 2].map((i) => {
      const k = ((t * 0.7 + i / 3) % 1);
      return `<text x="${-60 + i * 60}" y="${-110 - 70 * k}" text-anchor="middle" font-family="Outfit" font-weight="800" font-size="54" fill="${C.green}" stroke="#fff" stroke-width="5" paint-order="stroke" opacity="${n(pop * (1 - k))}">${CUR}</text>`;
    }).join('');
    default: return '';
  }
}

// ---------- jointed rig ----------
// Angles in degrees. A limb hangs straight down at 0; positive swings its end toward +x (screen right).
// Lower segments are relative to the upper one. Arms are drawn in front of the jacket.
const THIGH = 70, SHIN = 64, UPPER = 80, LOWER = 70, HIP = -146, SH_Y = -348, SH_X = 84, HEAD_Y = -462;
const STAND = { lean: 0, drop: 0, tilt: 0, lT: -2, lS: 0, rT: 2, rS: 0, lU: -10, lL: 4, rU: 10, rL: -4, bob: 0 };

// pose name -> function(t) returning joint angles; `prop` asks for a two-hand prop in front of the body
export const POSES = {
  stand: () => ({ ...STAND }),
  present: (t) => ({ ...STAND, rU: 128 + 3 * sin(t * 2.2), rL: -6, lU: -8, tilt: 5 }),               // the reference pose: arm up toward the object
  presentL: (t) => ({ ...STAND, lU: -128 - 3 * sin(t * 2.2), lL: 6, rU: 8, tilt: -5 }),
  point: () => ({ ...STAND, rU: 92, rL: 0, tilt: 3 }),
  pointL: () => ({ ...STAND, lU: -92, lL: 0, tilt: -3 }),
  both: (t) => ({ ...STAND, rU: 118 + 3 * sin(t * 2), rL: -4, lU: -118 - 3 * sin(t * 2), lL: 4 }),   // "look at all this"
  explain: (t) => ({ ...STAND, rU: 34 + 10 * sin(t * 3.1), rL: -88 - 14 * sin(t * 3.1 + 0.6), lU: -26 - 6 * sin(t * 2.3 + 1), lL: 70 + 10 * sin(t * 2.6), tilt: 2 * sin(t * 1.7) }),
  notepad: (t) => ({ ...STAND, rU: 40, rL: -103, lU: -40, lL: 103, tilt: -3 + 2 * sin(t * 1.4), prop: 'notepad' }),
  think: (t) => ({ ...STAND, rU: -64, rL: -128, lU: 32, lL: 62, tilt: 7 + 2 * sin(t * 1.3), front: 1 }),
  shrug: (t) => ({ ...STAND, rU: 52, rL: 62, lU: -52, lL: -62, tilt: 7, bob: -4 * Math.max(0, sin(t * 2.5)) }),
  shocked: (t) => ({ ...STAND, rU: 132, rL: 90, lU: -132, lL: -90, bob: 1.5 * sin(t * 30) }),
  celebrate: (t) => ({ ...STAND, rU: 158 + 6 * sin(t * 6), rL: 12, lU: -158 - 6 * sin(t * 6), lL: -12, bob: -22 * Math.abs(sin(t * 4.4)) }),
  wave: (t) => ({ ...STAND, rU: 148, rL: 18 + 22 * sin(t * 9), tilt: 4 }),
  hold: () => ({ ...STAND, rU: 34, rL: 58, tilt: 2 }),                                               // item in the right hand, held out
  crossed: () => ({ ...STAND, rU: -42, rL: -104, lU: 42, lL: 104, front: 1 }),
  stop: () => ({ ...STAND, rU: 72, rL: 92, tilt: -2 }),                                                // palm out: "wait"
  walk: (t) => {
    const p = t * TAU * 1.6, s1 = sin(p);
    return { ...STAND, lT: 20 * s1, rT: -20 * s1, lS: -24 * Math.max(0, -s1), rS: -24 * Math.max(0, s1),
             lU: -12 - 16 * s1, rU: 12 - 16 * s1, lL: 6, rL: -6, bob: -6 * Math.abs(sin(p)) };
  },
};

function limb(c, w, l1, a1, l2, a2, end, endOnly = false) {
  if (endOnly) return `<g transform="rotate(${n(-a1)})"><g transform="translate(0 ${l1}) rotate(${n(-a2)})">${end}</g></g>`;
  const seg = (stroke, sw) => `<g transform="rotate(${n(-a1)})"><path d="M0 0 L0 ${l1}" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round"/>` +
    `<g transform="translate(0 ${l1}) rotate(${n(-a2)})"><path d="M0 0 L0 ${l2}" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round"/>`;
  return seg(INK, w + W * 2) + '</g></g>' + seg(c, w) + end + '</g></g>';
}

function arm(up, low, side, item, t, handOnly = false) {
  const tot = up + low;
  const hand = `<circle cx="0" cy="${LOWER + 6}" r="25" fill="#fff" stroke="${INK}" stroke-width="${W}"/>` +
    `<path d="M0 ${LOWER - 12} l0 6" stroke="${C.suitDark}" stroke-width="0"/>` +
    (item && side > 0 && ITEMS[item] ? `<g transform="translate(0 ${LOWER + 6}) rotate(${n(tot)})">${ITEMS[item](t)}</g>` : '');
  // white shirt cuff
  const cuff = `<path d="M-19 ${LOWER - 12} L19 ${LOWER - 12}" stroke="#fff" stroke-width="7"/>`;
  return `<g transform="translate(${SH_X * side} ${SH_Y})">` + limb(C.suit, 44, UPPER, up, LOWER, low, handOnly ? hand : cuff + hand, handOnly) + '</g>';
}

function leg(th, sh, side) {
  const foot = `<g transform="translate(0 ${SHIN}) rotate(${n(th + sh)})"><path d="M${-28 + side * 4} -6 Q${-30 + side * 4} -24 ${side * 4} -24 Q${30 + side * 10} -24 ${36 + side * 10} 2 Q${36 + side * 10} 14 ${20 + side * 6} 14 L${-24 + side * 4} 14 Q${-32 + side * 4} 12 ${-28 + side * 4} -6Z" fill="${C.shoes}" stroke="${INK}" stroke-width="${W - 2}" stroke-linejoin="round"/></g>`;
  return `<g transform="translate(${34 * side} 0)">` + limb(C.pants, 46, THIGH, th, SHIN, sh, foot) + '</g>';
}

function torso(br) {
  const y0 = -378 + br;
  let s = `<path d="M-74 ${y0} Q-98 ${y0 + 4} -98 ${y0 + 40} L-94 -138 Q0 -126 94 -138 L98 ${y0 + 40} Q98 ${y0 + 4} 74 ${y0} Q0 ${y0 - 10} -74 ${y0}Z" fill="${C.suit}" stroke="${INK}" stroke-width="${W}" stroke-linejoin="round"/>`;
  // shirt V, collar, tie
  s += `<path d="M-34 ${y0 - 2} L0 ${y0 + 92} L34 ${y0 - 2}Z" fill="${C.shirt}" stroke="${INK}" stroke-width="5" stroke-linejoin="round"/>`;
  s += `<path d="M-26 ${y0} L-4 ${y0 + 22} L-14 ${y0 + 30}Z M26 ${y0} L4 ${y0 + 22} L14 ${y0 + 30}Z" fill="#fff" stroke="${INK}" stroke-width="3.5" stroke-linejoin="round"/>`;
  s += `<path d="M-9 ${y0 + 18} L9 ${y0 + 18} L7 ${y0 + 34} L-7 ${y0 + 34}Z" fill="${C.tie}" stroke="${INK}" stroke-width="3.5" stroke-linejoin="round"/>` +
       `<path d="M-7 ${y0 + 34} L7 ${y0 + 34} L13 ${y0 + 82} L0 ${y0 + 96} L-13 ${y0 + 82}Z" fill="${C.tie}" stroke="${INK}" stroke-width="3.5" stroke-linejoin="round"/>`;
  // lapels
  s += `<path d="M-36 ${y0 - 2} L-54 ${y0 + 44} L-36 ${y0 + 50} L-2 ${y0 + 96} M36 ${y0 - 2} L54 ${y0 + 44} L36 ${y0 + 50} L2 ${y0 + 96}" fill="none" stroke="${INK}" stroke-width="4.5" stroke-linejoin="round"/>`;
  // front opening, pockets, button
  s += `<path d="M0 ${y0 + 96} L0 -130" stroke="${INK}" stroke-width="4"/><circle cx="-10" cy="${y0 + 150}" r="5" fill="${C.suitDark}" stroke="${INK}" stroke-width="3"/>`;
  s += `<path d="M-76 -200 h44 v12 h-44z M32 -200 h44 v12 h-44z" fill="${C.suit}" stroke="${INK}" stroke-width="4" stroke-linejoin="round"/>`;
  s += `<path d="M50 ${y0 + 62} h26" stroke="${INK}" stroke-width="4" stroke-linecap="round"/>`;
  return s;
}

// ---------- things the right hand can hold (upright, centred on the hand) ----------
const ink = (w = 5) => `stroke="${INK}" stroke-width="${w}" stroke-linejoin="round"`;
export const ITEMS = {
  cash: (t) => [-16, 0, 16].map((a, i) => `<g transform="rotate(${a + 2 * sin(t * 3 + i)}) translate(0 -60)"><rect x="-34" y="-20" width="68" height="40" rx="5" fill="${C.cash}" ${ink(4)}/>` +
    `<circle r="11" fill="none" stroke="${C.cashDark}" stroke-width="4"/><text y="7" text-anchor="middle" font-family="Outfit" font-weight="800" font-size="18" fill="${C.cashDark}">${CUR}</text></g>`).join(''),
  card: () => `<g transform="translate(0 -46) rotate(-8)"><rect x="-56" y="-35" width="112" height="70" rx="9" fill="${C.blue}" ${ink()}/><rect x="-56" y="-18" width="112" height="13" fill="${C.blueDark}"/>` +
    `<rect x="-42" y="2" width="22" height="17" rx="3" fill="${C.gold}" ${ink(3)}/></g>`,
  phone: (t) => `<g transform="translate(0 -52)"><rect x="-26" y="-48" width="52" height="96" rx="10" fill="${C.ink}" ${ink(4)}/><rect x="-20" y="-38" width="40" height="74" rx="4" fill="${C.blueSoft}"/>` +
    `<path d="M-14 22 L-4 8 L4 14 L14 -6" fill="none" stroke="${C.green}" stroke-width="5" stroke-linecap="round" stroke-dasharray="60" stroke-dashoffset="${n(60 - 60 * ((t * 0.6) % 1))}"/></g>`,
  coin: (t) => `<g transform="translate(0 -50) scale(${n(Math.abs(cos(t * 3)) * 0.8 + 0.2)} 1)"><circle r="30" fill="${C.gold}" ${ink()}/><text y="12" text-anchor="middle" font-family="Outfit" font-weight="800" font-size="34" fill="${C.goldDark}">${CUR}</text></g>`,
  bag: () => `<g transform="translate(0 -40)"><path d="M-16 -44 L16 -44 L8 -30 Q48 -14 46 22 Q44 48 0 48 Q-44 48 -46 22 Q-48 -14 -8 -30Z" fill="${C.cash}" ${ink()}/><path d="M-12 -32 h24" stroke="${C.cashDark}" stroke-width="5"/>` +
    `<text y="26" text-anchor="middle" font-family="Outfit" font-weight="800" font-size="40" fill="${C.cashDark}">${CUR}</text></g>`,
  magnifier: () => `<g transform="translate(0 -40) rotate(-30)"><rect x="-7" y="0" width="14" height="44" rx="5" fill="${C.ink}" ${ink(3)}/><circle cy="-30" r="30" fill="#e8f2fc" ${ink(7)}/><path d="M-14 -40 q8 -10 20 -8" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round"/></g>`,
  key: () => `<g transform="translate(0 -36) rotate(-20)"><circle cy="-30" r="20" fill="${C.gold}" ${ink()}/><circle cy="-30" r="7" fill="#fff" ${ink(3)}/><path d="M-5 -10 h10 v54 h-10z M5 24 h12 v8 h-12z M5 36 h9 v7 h-9z" fill="${C.gold}" ${ink(4)}/></g>`,
  pointer: () => `<g transform="rotate(180)"><path d="M-4 -10 L-3 150 L3 150 L4 -10Z" fill="#8a5a33" ${ink(3)}/><circle cy="152" r="7" fill="${C.red}" ${ink(3)}/></g>`,
  calculator: () => `<g transform="translate(0 -50)"><rect x="-34" y="-48" width="68" height="96" rx="9" fill="#e9ecf1" ${ink()}/><rect x="-24" y="-38" width="48" height="22" rx="3" fill="#cfe9cf" ${ink(3)}/>` +
    [0, 1, 2].map((r) => [0, 1, 2].map((c) => `<rect x="${-24 + c * 17}" y="${-8 + r * 17}" width="13" height="12" rx="2" fill="${c === 2 && r === 2 ? C.red : '#fff'}" ${ink(2.5)}/>`).join('')).join('') + '</g>',
  receipt: () => `<g transform="translate(0 -58)"><path d="M-32 -48 H32 V44 l-8 6 l-8 -6 l-8 6 l-8 -6 l-8 6 l-8 -6 l-8 6 l-8 -6Z" fill="#fff" ${ink(4)}/>` +
    [0, 1, 2, 3].map((i) => `<path d="M-22 ${-32 + i * 16} h${i === 3 ? 20 : 34}" stroke="${C.mute}" stroke-width="5" stroke-linecap="round"/><path d="M14 ${-32 + i * 16} h8" stroke="${C.red}" stroke-width="5" stroke-linecap="round"/>`).join('') + '</g>',
};

// two-hand props in front of the body (body space)
const PROPS = {
  notepad: () => `<g transform="translate(0 -250) rotate(-4)"><rect x="-58" y="-74" width="116" height="140" rx="8" fill="#fff" ${ink()}/>` +
    [0, 1, 2, 3, 4, 5, 6].map((i) => `<circle cx="${-42 + i * 14}" cy="-74" r="5" fill="#fff" ${ink(3)}/>`).join('') +
    [0, 1, 2, 3].map((i) => `<path d="M-38 ${-40 + i * 24} h${i === 3 ? 44 : 76}" stroke="${C.mute}" stroke-width="5" stroke-linecap="round"/>`).join('') + '</g>',
};

export function host(t, { face = 'smile', pose = 'stand', item = '', x = 960, y = 960, scale = 1, facing = 1, talking = false,
                          closeup = false, joints = null, pose2 = '', mix = 0, dip = 0, shadow = true, mark: mk = '', markT,
                          look = null, outfit = null } = {}) {
  C = outfit ? { ...P, ...outfit } : P;
  if (closeup) {
    return `<g transform="translate(${x} ${y}) scale(${scale * facing} ${scale})">${head(face, t, talking, look)}${mk ? mark(mk, t, markT) : ''}</g>`;
  }
  let j = { ...STAND, ...(POSES[pose] || POSES.stand)(t) };
  if (pose2 && mix > 0) {
    const b = { ...STAND, ...(POSES[pose2] || POSES.stand)(t) }, k = Math.min(1, mix);
    for (const key of Object.keys(b)) if (typeof b[key] === 'number') j[key] = (j[key] || 0) + (b[key] - (j[key] || 0)) * k;
    if (k > 0.5) { j.prop = b.prop; j.front = b.front; }
  }
  j = { ...j, ...(joints || {}) };
  if (dip) j.drop = (j.drop || 0) + 10 * dip;
  const br = sin(t * 2.2) * 2.2;                 // breathing
  const lift = (j.bob || 0) + (j.drop || 0);
  const sh = shadow ? `<ellipse cx="${x}" cy="${y + 6 * scale}" rx="${n((118 + Math.min(0, j.bob || 0) * 0.8) * scale)}" ry="${n(16 * scale)}" fill="${C.shadow}" opacity=".55"/>` : '';
  const legs = leg(j.lT, j.lS, -1) + leg(j.rT, j.rS, 1);
  const armsBack = j.front ? arm(j.lU, j.lL, -1, item, t) : '';
  const arms = j.front ? arm(j.rU, j.rL, 1, item, t) : arm(j.lU, j.lL, -1, item, t) + arm(j.rU, j.rL, 1, item, t);
  return sh + `<g transform="translate(${x} ${y}) scale(${scale * facing} ${scale})">` +
    `<g transform="translate(0 ${n(lift)})">` +
      `<g transform="translate(0 ${HIP})">${legs}</g>` +
      `<g transform="rotate(${n(j.lean)} 0 ${HIP})">` +
        torso(br) +
        `<g transform="translate(0 ${n(HEAD_Y + br)}) rotate(${n(j.tilt)} 0 80)">${head(face, t, talking, look)}${mk ? mark(mk, t, markT) : ''}</g>` +
        armsBack + arms +
        (j.prop && PROPS[j.prop] ? PROPS[j.prop](t) + arm(j.lU, j.lL, -1, '', t, true) + arm(j.rU, j.rL, 1, '', t, true) : '') +
      `</g>` +
    `</g></g>`;
}

// Key-framed host: keys = [{ at, pose, face, item, x, mark }...] in scene seconds. Poses blend over `blend` s with a small
// anticipation dip; x glides between keys that set it; a key's mark pops in at its own time.
export function hostAt(t, keys, base = {}, blend = 0.3) {
  let i = 0;
  while (i + 1 < keys.length && t >= keys[i + 1].at) i++;
  const cur = keys[i], prev = keys[i - 1];
  const o = { ...base, ...cur };
  if (cur.mark) o.markT = t - cur.at;
  if (prev && t - cur.at < blend) {
    const k = (t - cur.at) / blend, e = k * k * (3 - 2 * k);
    o.pose = prev.pose || base.pose || 'stand'; o.pose2 = cur.pose || base.pose || 'stand'; o.mix = e;
    o.dip = sin(Math.PI * k) * 0.8;
    if (prev.x !== undefined && cur.x !== undefined) o.x = prev.x + (cur.x - prev.x) * e;
  }
  delete o.at;
  return host(t, o);
}
