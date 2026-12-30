// payback CAST: cartoon adults (and the round-headed hero) drawn in SVG; every frame is a pure function of t.
//   actor(t, { who: 'Preston', look: CAST.preston, pose: 'hips', face: 'smug', x, y, scale, facing: 1 })
// Feet at (0,0), about 400 units tall at scale 1 (S.at() gives the scale for a place in the 3D set). The mouth moves by itself
// while `who` speaks (window.WORDS carry the speaker). closeup: true -> x,y is the head centre.
// Painted art instead of the drawn body: look.art = { hips: '/@scene/cast/preston_hips.png', default: '...' } (transparent, feet at the bottom).
import { P, shade } from './palette.js';

const I = P.ink, W = 4.5;
const st = `stroke="${I}" stroke-width="${W}" stroke-linejoin="round" stroke-linecap="round"`;
export const POSES = ['stand', 'hips', 'crossed', 'phone', 'mug', 'point', 'shrug', 'handsup', 'headgrab', 'hold', 'think', 'wave', 'clipboard', 'smash', 'walk', 'run', 'sit', 'lean', 'show', 'film', 'carry'];
export const FACES = ['calm', 'smirk', 'smug', 'happy', 'laugh', 'angry', 'rage', 'shock', 'panic', 'sad', 'worried', 'suspicious', 'bored'];
// Faces by feeling. A face nobody painted is only ever swapped for one of the same feeling or a neutral one, never for the opposite.
const FEEL = { happy: 'up', laugh: 'up', smirk: 'sly', smug: 'sly', calm: 'flat', bored: 'flat', serious: 'flat', suspicious: 'flat', angry: 'mad', rage: 'mad', shock: 'fear', panic: 'fear', worried: 'fear', guilty: 'fear', sad: 'down' };
const NEXT = { up: ['up', 'sly', 'flat'], sly: ['sly', 'flat'], flat: ['flat'], mad: ['mad', 'flat'], fear: ['fear', 'down', 'flat'], down: ['down', 'flat'] };
const CHEER = new Set(['wave', 'handsup']);                          // these poses read as joy with any soft face
export const feeling = (f) => FEEL[f] || 'flat';
/** Problems seen while drawing (an unpainted face, a leg inside a truck, a smile on a sad line): audit_stills lists them and render_all waits for the fix. */
export function issue(text) { (window.PB_ISSUES ||= new Set()).add(text); }
// starting points; every story designs its own cast. top: shirt | vest | hoodie | plaid | puffer | robe | blazer | uniform | hivis | polo | overalls
const PLAIN = { skin: '#f0c4a0', hair: 'short', hairColor: '#4a3226', top: 'shirt', color: '#5f86b3', pants: '#4a5568', shoes: '#3a2c20' };
export const LOOKS = {
  hero:     { hero: true, skin: '#fff1d6', hat: 'trucker', hatColor: '#1c8f8a', top: 'plaid', color: '#c9412f', under: '#ffffff', pants: '#34507a', shoes: '#6e4527' },
  richguy:  { skin: '#f0b98d', hair: 'swept', hairColor: '#6b3d22', shades: true, top: 'puffer', color: '#22304f', under: '#ffffff', pants: '#c9ad7f', shoes: '#5a3a24' },
  hoa:      { skin: '#f3c9a5', hair: 'ring', hairColor: '#d9d9d9', glasses: true, top: 'hivis', color: '#d8ee2a', under: '#e6e6ea', pants: '#8a7a5c', shoes: '#3a2c20', build: 1.12 },
  inspector:{ skin: '#d99a6c', hat: 'hardhat', hatColor: '#ffffff', hair: 'ring', hairColor: '#eeeeee', mustache: true, top: 'uniform', color: '#5d6b4b', pants: '#4b4a3c', shoes: '#3a2c20', build: 1.14 },
  lawyer:   { skin: '#8d5a3a', hair: 'bob', hairColor: '#241a16', glasses: true, top: 'blazer', color: '#3b4c78', under: '#ffffff', pants: '#2a3350', shoes: '#1c1c20', female: true },
  deputy:   { skin: '#c98a5c', hair: 'bun', hairColor: '#1e1714', top: 'uniform', color: '#3a4c6e', pants: '#26324a', shoes: '#17171a', badge: true, female: true },
  neighbor: { skin: '#f0c4a0', hair: 'bun', hairColor: '#d6d3cf', glasses: true, top: 'polo', color: '#8c5aa8', pants: '#5b6a86', shoes: '#4b3a34', female: true },
};
// hands: [right x, y, left x, y] from the feet; b = body lean in degrees
const H = {
  stand: [66, -146, -66, -146], hips: [46, -168, -46, -168], crossed: [-34, -212, 34, -200], phone: [48, -324, -66, -146], mug: [40, -214, -66, -146],
  point: [172, -268, -48, -168], shrug: [120, -226, -120, -226], handsup: [118, -338, -118, -338], headgrab: [56, -366, -56, -366], hold: [40, -190, -40, -190],
  think: [18, -286, 26, -212], wave: [104, -350, -66, -146], clipboard: [34, -200, -30, -206], smash: [30, -372, 6, -350], lean: [70, -150, -96, -200], show: [96, -262, -46, -168],
  sit: [40, -168, -40, -168], film: [84, -292, 46, -262], carry: [38, -196, -38, -196],
};

function ik(sx, sy, hx, hy, out, l1 = 64, l2 = 62) {               // two-bone arm: the elbow goes outward (or down when crossing)
  let dx = hx - sx, dy = hy - sy, d = Math.hypot(dx, dy); const m = l1 + l2 - 1; if (d > m) { hx = sx + dx * m / d; hy = sy + dy * m / d; dx = hx - sx; dy = hy - sy; d = m; }
  const a = Math.acos(Math.max(-1, Math.min(1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))), b = Math.atan2(dy, dx), e = [b + a, b - a].map((q) => [sx + Math.cos(q) * l1, sy + Math.sin(q) * l1]);
  const best = Math.abs(e[0][0] - e[1][0]) > 14 ? (e[0][0] * out > e[1][0] * out ? e[0] : e[1]) : (e[0][1] > e[1][1] ? e[0] : e[1]); return [best[0], best[1], hx, hy];
}
const seg = (pts, c, w) => { const d = 'M' + pts.map((p) => p.map((v) => v.toFixed(1)).join(' ')).join(' L'); return `<path d="${d}" fill="none" stroke="${I}" stroke-width="${w + 2 * W}" stroke-linecap="round" stroke-linejoin="round"/><path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`; };

function hand(x, y, skin, kind, rot = 0) {
  const s = `fill="${skin}" ${st}`; let g;
  if (kind === 'point') g = `<circle r="13" ${s}/><path d="M6 -4 H32 a5 5 0 0 1 0 10 H6" ${s}/>`;
  else if (kind === 'open') g = `<path d="M-9 8 L-12 -10 q0 -6 5 -5 l3 7 l1 -15 q4 -6 8 0 l1 13 l5 -12 q6 -2 6 4 l-3 15 q-2 11 -12 12 q-9 0 -14 -9z" ${s}/>`;
  else g = `<circle r="13.5" ${s}/><path d="M-5 -4 q6 -4 11 1" fill="none" stroke="${I}" stroke-width="3" stroke-linecap="round"/>`;
  return `<g transform="translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${rot})">${g}</g>`;
}

// ---- things held in the right hand (hand at 0,0) or both hands (o.prop) ----
export const PROPS = {
  mug: (c = '#fff') => `<path d="M-14 -34 h30 v34 q0 6 -6 6 h-18 q-6 0 -6 -6z" fill="${c}" ${st}/><path d="M16 -26 q16 0 12 14 q-3 8 -12 6" fill="none" ${st}/><path d="M-6 -44 q6 -8 0 -16 M8 -44 q6 -8 0 -16" fill="none" stroke="#fff" stroke-width="4" opacity=".7" stroke-linecap="round"/>`,
  phone: () => `<rect x="-11" y="-32" width="22" height="42" rx="5" fill="#20222a" ${st}/>`,
  tumbler: () => `<path d="M-13 -48 h26 l-4 54 h-18z" fill="#c9d3dc" ${st}/><rect x="-15" y="-54" width="30" height="9" rx="4" fill="#3b4254" ${st}/>`,
  clipboard: () => `<g transform="rotate(-8)"><rect x="-50" y="-52" width="58" height="76" rx="5" fill="${P.wood}" ${st}/><rect x="-44" y="-42" width="46" height="60" fill="#fff" stroke="${I}" stroke-width="3"/><path d="M-38 -30 h34 M-38 -18 h34 M-38 -6 h24" stroke="#9aa0aa" stroke-width="4"/><rect x="-31" y="-60" width="20" height="13" rx="3" fill="#b9bec8" ${st}/></g>`,
  letter: (c = '#fff') => `<g transform="rotate(8)"><rect x="-10" y="-66" width="58" height="74" fill="${c}" ${st}/><path d="M0 -50 h38 M0 -36 h38 M0 -22 h24" stroke="${P.red}" stroke-width="5"/></g>`,
  box: (c = '#c79a63') => `<g transform="translate(-40 0)"><rect x="-58" y="-54" width="116" height="78" fill="${c}" ${st}/><path d="M-58 -34 h116 M0 -54 v78" stroke="${shade('#c79a63', -0.3)}" stroke-width="5"/></g>`,
  sledge: () => `<g transform="rotate(-26)"><path d="M0 40 V-120" stroke="${I}" stroke-width="19" stroke-linecap="round"/><path d="M0 40 V-120" stroke="${P.wood}" stroke-width="10" stroke-linecap="round"/><rect x="-36" y="-146" width="72" height="34" rx="5" fill="#6d727d" ${st}/></g>`,
  cone: () => `<g transform="translate(-38 6)"><path d="M-34 18 h68 v10 h-68z" fill="#e85a00" ${st}/><path d="M-22 18 L-6 -66 h12 L22 18z" fill="#ff6a00" ${st}/><path d="M-16 -14 L-11 -40 h22 L16 -14z" fill="#fff"/></g>`,
  keys: () => `<circle cx="4" cy="14" r="10" fill="none" stroke="#d9b13b" stroke-width="5"/><path d="M4 24 v20 h8 M-2 24 l-8 18" stroke="${I}" stroke-width="6" stroke-linecap="round" fill="none"/>`,
};

function face(L, f, t, open, seed, look, big) {
  const F = L.female, s = `fill="none" ${st}`, ex = big ? 25 : 17, ey = big ? -2 : -4, r = big ? 19 : 11.5, blink = f !== 'shock' && f !== 'panic' && ((t + seed * 0.7) % 3.4) < 0.11;
  let g = '', px = look * r * 0.4; const wide = ['shock', 'panic', 'rage'].includes(f) ? 1.16 : 1;
  const lid = { smug: 0.5, bored: 0.52, suspicious: 0.45, smirk: 0.4, angry: 0.26, calm: 0.16, sad: 0.3, worried: 0.05, rage: 0.1 }[f] ?? 0;
  if (L.shades && f !== 'shock' && f !== 'panic') g += `<path d="M-37 ${ey - 12} H37" stroke="${I}" stroke-width="7"/>` + [-1, 1].map((q) => `<path d="M${q * 18 - 16} ${ey - 11} h32 l-3 18 q-13 11 -26 0z" fill="#17181d" stroke="${I}" stroke-width="3"/><path d="M${q * 18 - 9} ${ey - 5} l9 0" stroke="#6d7a92" stroke-width="4" stroke-linecap="round"/>`).join('');
  else if (blink || f === 'laugh') g += [-ex, ex].map((x) => `<path d="M${x - r + 2} ${ey + (f === 'laugh' ? 4 : 0)} q${r - 2} ${f === 'laugh' ? -14 : 7} ${2 * r - 4} 0" ${s}/>`).join('');
  else g += [-ex, ex].map((x, i) => { const id = `c${seed}${i}${big ? 'b' : ''}`, R = r * wide; return `<clipPath id="${id}"><ellipse cx="${x}" cy="${ey}" rx="${R}" ry="${R * 1.08}"/></clipPath><ellipse cx="${x}" cy="${ey}" rx="${R}" ry="${R * 1.08}" fill="#fff"/><g clip-path="url(#${id})"><circle cx="${x + px}" cy="${ey + 1}" r="${f === 'shock' || f === 'panic' ? R * 0.26 : R * 0.46}" fill="${I}"/><circle cx="${x + px - R * 0.16}" cy="${ey - R * 0.18}" r="${R * 0.15}" fill="#fff"/><rect x="${x - R - 2}" y="${ey - R * 1.1 - 2}" width="${2 * R + 4}" height="${lid * 2.2 * R + 2}" fill="${shade(L.skinNow, -0.1)}"/>${lid ? `<path d="M${x - R} ${ey - R * 1.1 + lid * 2.2 * R} h${2 * R}" stroke="${I}" stroke-width="${W}"/>` : ''}</g><ellipse cx="${x}" cy="${ey}" rx="${R}" ry="${R * 1.08}" fill="none" stroke="${I}" stroke-width="${big ? W : 3.4}"/>${F ? `<path d="M${x + (i ? R : -R)} ${ey - 4} l${i ? 7 : -7} -6" stroke="${I}" stroke-width="4" stroke-linecap="round"/>` : ''}`; }).join('');
  const by = ey - r - (big ? 11 : 10), bw = big ? 17 : 12, bs = `fill="none" stroke="${big ? I : shade(L.hairColor || '#3a2a20', -0.35)}" stroke-width="${big ? 7.5 : F ? 4.5 : 7}" stroke-linecap="round"`;
  const B = { angry: [-7, 7], rage: [-9, 9], suspicious: [-6, 6], smug: [0, 8], smirk: [-5, -5], shock: [-9, -9, -9], panic: [6, -8], worried: [5, -5], sad: [6, -6], happy: [-4, -4, -4], laugh: [-5, -5, -5] }[f] || [0, 0];
  g += [-1, 1].map((q) => { let [o, n] = [by + (B[0] > 0 && B[1] < 0 ? 4 : 0), by + (B[2] || 0)]; if (f === 'smirk') { o = by + (q > 0 ? -10 : 1); n = by + (q > 0 ? -5 : 5); } else if (B[1] > 0) { o = by - 5 - (f === 'smug' && q > 0 ? 6 : 0); n = by + B[1]; } else if (B[1] < 0 && !B[2]) { o = by + 4; n = by + B[1]; } return `<path d="M${q * (ex + bw)} ${o} Q${q * ex} ${Math.min(o, n) - 3} ${q * (ex - bw)} ${n}" ${bs}/>`; }).join('');
  if (!big) g += `<path d="M-1 ${ey + 8} q9 9 0 13 q-4 1 -6 -1" fill="none" stroke="${shade(L.skinNow, -0.42)}" stroke-width="4" stroke-linecap="round"/>`;
  const my = big ? 36 : 25, mw = big ? 20 : 14, dark = '#5a1717';
  if (open > 0.06 || ['shock', 'panic', 'rage', 'laugh'].includes(f)) {
    const o = Math.max(open, { shock: 0.75, panic: 0.6, rage: 0.8, laugh: 0.75 }[f] || 0), h = (big ? 24 : 17) * o + 3, w = mw * (0.72 + 0.35 * (f === 'rage' || f === 'panic' || f === 'laugh' ? 1 : 1 - o * 0.6)), up = f === 'laugh' || f === 'happy';
    const d = up ? `M${-w} ${my - 6} H${w} Q${w * 0.8} ${my + h} 0 ${my + h} Q${-w * 0.8} ${my + h} ${-w} ${my - 6}Z` : `M${-w} ${my + h * 0.2} Q${-w} ${my - 6} 0 ${my - 6} Q${w} ${my - 6} ${w} ${my + h * 0.2} Q${w * 0.8} ${my + h} 0 ${my + h} Q${-w * 0.8} ${my + h} ${-w} ${my + h * 0.2}Z`;
    g += `<path d="${d}" fill="${dark}" ${st}/><path d="M${-w * 0.7} ${my - 2} H${w * 0.7}" stroke="#fff" stroke-width="${Math.min(6, h * 0.4)}"/>${h > 12 ? `<ellipse cx="0" cy="${my + h - 4}" rx="${w * 0.5}" ry="4" fill="#d9605a"/>` : ''}`;
  } else g += { smirk: `<path d="M${-mw * 0.7} ${my + 3} Q${mw * 0.3} ${my + 7} ${mw} ${my - 6}" ${s}/>`, smug: `<path d="M${-mw} ${my} Q0 ${my + 9} ${mw} ${my - 5}" ${s}/>`, happy: `<path d="M${-mw} ${my - 3} Q0 ${my + 15} ${mw} ${my - 3}" ${s}/>`, angry: `<path d="M${-mw} ${my + 7} Q0 ${my - 5} ${mw} ${my + 7}" ${s}/>`, sad: `<path d="M${-mw} ${my + 8} Q0 ${my - 6} ${mw} ${my + 8}" ${s}/>`, worried: `<path d="M${-mw} ${my + 3} q${mw / 2} -8 ${mw} 0 q${mw / 2} 7 ${mw} -2" ${s}/>`, suspicious: `<path d="M${-mw * 0.8} ${my + 3} L${mw * 0.8} ${my - 1}" ${s}/>` }[f] || `<path d="M${-mw * 0.7} ${my} H${mw * 0.7}" ${s}/>`;
  if (L.lips && open <= 0.06) g += `<path d="M-8 ${my + 7} q8 5 16 0" fill="none" stroke="#c2504a" stroke-width="4" stroke-linecap="round"/>`;
  return g;
}

function hairBack(L) {
  const c = L.hairColor || '#333';
  if (L.hair === 'bob') return `<path d="M-50 34 Q-62 -62 0 -66 Q62 -62 50 34 Q34 44 26 30 H-26 Q-34 44 -50 34Z" fill="${c}" ${st}/>`;
  if (L.hair === 'long') return `<path d="M-54 78 Q-66 -62 0 -66 Q66 -62 54 78 Q30 90 24 40 H-24 Q-30 90 -54 78Z" fill="${c}" ${st}/>`;
  if (L.hair === 'bun') return `<circle cx="6" cy="-68" r="21" fill="${c}" ${st}/>`;
  if (L.hair === 'curly') return [[-42, -10], [42, -10], [-46, 14], [46, 14]].map(([a, b]) => `<circle cx="${a}" cy="${b}" r="19" fill="${c}" ${st}/>`).join('');
  return '';
}
function hairFront(L) {
  const c = L.hairColor || '#333', h = shade(c, 0.18);
  switch (L.hair) {
    case 'swept': return `<path d="M-45 -6 Q-54 -50 -26 -64 Q8 -84 40 -62 Q54 -46 45 -4 Q40 -28 30 -36 Q0 -26 -28 -40 Q-40 -30 -45 -6Z" fill="${c}" ${st}/><path d="M-20 -58 Q8 -70 30 -56" fill="none" stroke="${h}" stroke-width="6" stroke-linecap="round"/>`;
    case 'short': return `<path d="M-45 -8 Q-48 -62 0 -62 Q48 -62 45 -8 Q38 -36 20 -38 H-22 Q-38 -36 -45 -8Z" fill="${c}" ${st}/>`;
    case 'ring': return `<path d="M-43 -8 q-13 12 -2 27 q7 -12 4 -27z M43 -8 q13 12 2 27 q-7 -12 -4 -27z" fill="${c}" ${st}/>`;
    case 'bob': case 'long': return `<path d="M-45 0 Q-52 -62 4 -62 Q52 -60 45 0 Q40 -26 12 -40 Q-14 -20 -45 0Z" fill="${c}" ${st}/><path d="M-22 -46 Q0 -56 22 -48" fill="none" stroke="${h}" stroke-width="6" stroke-linecap="round"/>`;
    case 'bun': return `<path d="M-45 -4 Q-50 -60 0 -60 Q50 -60 45 -4 Q34 -38 0 -38 Q-34 -38 -45 -4Z" fill="${c}" ${st}/>`;
    case 'curly': return [[-34, -36], [-12, -50], [14, -50], [35, -36]].map(([a, b]) => `<circle cx="${a}" cy="${b}" r="20" fill="${c}" ${st}/>`).join('');
    default: return '';
  }
}
function hat(L, k) {                                                   // k: head size against a normal head
  const c = L.hatColor || '#555', d = shade(c, -0.22); let g = '';
  if (L.hat === 'trucker' || L.hat === 'cap') g = `<path d="M-47 -20 Q-52 -72 0 -74 Q52 -72 47 -20 Q0 -36 -47 -20Z" fill="${L.hat === 'trucker' ? '#f5f1e6' : c}" ${st}/><path d="M-27 -29 Q-32 -70 0 -74 Q32 -70 27 -29 Q0 -35 -27 -29Z" fill="${c}" ${st}/><path d="M-38 -22 Q0 -42 46 -24 Q76 -16 74 -8 Q30 -22 -38 -22Z" fill="${d}" ${st}/><circle cx="0" cy="-74" r="4" fill="${d}" ${st}/>`;
  if (L.hat === 'beanie') g = `<path d="M-47 -22 Q-50 -80 0 -80 Q50 -80 47 -22Z" fill="${c}" ${st}/><path d="M-50 -34 Q0 -48 50 -34 V-16 Q0 -30 -50 -16Z" fill="${d}" ${st}/>`;
  if (L.hat === 'hardhat') g = `<path d="M-46 -20 Q-48 -76 0 -76 Q48 -76 46 -20Z" fill="${c}" ${st}/><path d="M-10 -75 Q-12 -50 -11 -26 H11 Q12 -50 10 -75Z" fill="${shade(c, -0.1)}" stroke="${I}" stroke-width="3"/><path d="M-60 -18 Q0 -36 60 -18 Q0 -10 -60 -18Z" fill="${c}" ${st}/>`;
  if (L.hat === 'ranger') g = `<path d="M-34 -30 Q-36 -84 0 -78 Q36 -84 34 -30Z" fill="${c}" ${st}/><path d="M-78 -24 Q0 -46 78 -24 Q0 -10 -78 -24Z" fill="${c}" ${st}/><path d="M-34 -36 Q0 -46 34 -36" stroke="${I}" stroke-width="8" fill="none"/>`;
  return g ? `<g transform="scale(${k})">${g}</g>` : '';
}

function torso(L, sit) {
  const b = L.build || 1, sw = (L.female ? 44 : 52) * b, hw = (L.female ? 40 : 42) * b, hem = L.top === 'robe' ? -64 : -146, c = L.color, d = shade(c, -0.2), u = L.under || '#fff';
  const hm = L.top === 'robe' ? hw + 12 : hw; let g = '';
  const body = `M${-sw * 0.5} -284 Q${-sw} -280 ${-sw - 4} -262 L${-hm} ${hem} Q0 ${hem + 9} ${hm} ${hem} L${sw + 4} -262 Q${sw} -280 ${sw * 0.5} -284 Z`;
  g += `<path d="${body}" fill="${c}" ${st}/>`; const id = `tb${(c + L.top).replace(/[^a-z0-9]/gi, '')}`;
  const V = (w, y, col) => `<path d="M${-w} -284 L0 ${y} L${w} -284 Z" fill="${col}" ${st}/>`;
  if (L.top === 'plaid') g += `<clipPath id="${id}"><path d="${body}"/></clipPath><g clip-path="url(#${id})" opacity=".5">${[-40, -16, 8, 32].map((x) => `<path d="M${x} -290 V-140" stroke="${d}" stroke-width="9"/>`).join('')}${[-262, -236, -210, -184, -158].map((y) => `<path d="M-70 ${y} H70" stroke="${d}" stroke-width="8"/>`).join('')}</g><path d="${body}" fill="none" ${st}/>${V(20, -240, u)}<path d="M0 -240 V-148" stroke="${I}" stroke-width="3.5"/>`;
  else if (L.top === 'hoodie') g += `<path d="M-30 -286 Q0 -252 30 -286 L24 -292 H-24Z" fill="${d}" ${st}/><path d="M-10 -262 v26 M10 -262 v26" stroke="#fff" stroke-width="4" stroke-linecap="round"/><path d="M-26 -192 H26 L34 -162 H-34Z" fill="${d}" stroke="${I}" stroke-width="3.5"/>`;
  else if (L.top === 'puffer') g += [-252, -226, -200, -174].map((y) => `<path d="M${-sw} ${y} Q0 ${y + 9} ${sw} ${y}" fill="none" stroke="${d}" stroke-width="6"/>`).join('') + V(17, -250, u) + `<path d="M0 -250 V-146" stroke="${I}" stroke-width="4"/>`;
  else if (L.top === 'robe') g += V(24, -210, L.under || L.skinNow) + `<path d="M-24 -284 L4 -204 M24 -284 L-2 -204" stroke="${L.trim || P.yellow}" stroke-width="7"/><rect x="${-hw - 2}" y="-190" width="${2 * hw + 4}" height="17" fill="${d}" ${st}/><path d="M8 -176 l8 46 M0 -176 l-6 40" stroke="${d}" stroke-width="10" stroke-linecap="round"/>`;
  else if (L.top === 'blazer') g += V(24, -206, u) + `<path d="M-24 -284 L-32 -244 L-2 -204 M24 -284 L32 -244 L2 -204" fill="${shade(c, 0.12)}" ${st}/><circle cx="0" cy="-184" r="4.5" fill="${I}"/>${L.tie ? `<path d="M0 -276 l-8 9 l8 50 l8 -50z" fill="${L.tie}" stroke="${I}" stroke-width="3"/>` : ''}`;
  else if (L.top === 'uniform') g += `<path d="M-22 -286 L0 -262 L22 -286" fill="${shade(c, 0.12)}" ${st}/><path d="M0 -262 V-148" stroke="${d}" stroke-width="4"/><path d="M-40 -238 h26 v24 h-26z M14 -238 h26 v24 h-26z" fill="${d}" stroke="${I}" stroke-width="3"/>${L.badge ? `<path d="M27 -262 l12 5 q0 15 -12 21 q-12 -6 -12 -21z" fill="${P.yellow}" ${st}/>` : `<rect x="16" y="-254" width="24" height="10" fill="#e9d48a" stroke="${I}" stroke-width="2.5"/>`}<rect x="${-hw - 1}" y="-158" width="${2 * hw + 2}" height="14" fill="#241d18" ${st}/><rect x="-9" y="-160" width="18" height="17" fill="#d9b13b" stroke="${I}" stroke-width="3"/>`;
  else if (L.top === 'vest') g += V(26, -214, u) + `<path d="M-26 -284 L0 -212 L26 -284" fill="none" stroke="${shade(c, 0.25)}" stroke-width="6"/><path d="M0 -212 V-148" stroke="${I}" stroke-width="4"/>${[-196, -178, -160].map((y) => `<circle cx="8" cy="${y}" r="3.5" fill="${P.yellow}"/>`).join('')}${L.tie ? `<path d="M-14 -278 l14 8 l14 -8 v16 l-14 -8 l-14 8z" fill="${L.tie}" stroke="${I}" stroke-width="3"/>` : ''}`;
  else if (L.top === 'hivis') g += V(20, -236, u) + `<path d="M-32 -282 L-28 -148 M32 -282 L28 -148" stroke="#dfe3e8" stroke-width="10"/><path d="M${-hw - 4} -196 H${hw + 4}" stroke="#dfe3e8" stroke-width="12"/><path d="M0 -236 V-148" stroke="${I}" stroke-width="4"/>`;
  else if (L.top === 'overalls') g += `<path d="M-30 -236 H30 L${hw} -146 H${-hw}Z" fill="${L.pants}" ${st}/><path d="M-28 -236 L-32 -282 M28 -236 L32 -282" stroke="${I}" stroke-width="16"/><path d="M-28 -236 L-32 -282 M28 -236 L32 -282" stroke="${L.pants}" stroke-width="8"/>`;
  else g += `<path d="M-20 -286 L0 -264 L20 -286" fill="${shade(c, 0.15)}" ${st}/>` + (L.top === 'polo' || L.top === 'shirt' ? `<path d="M0 -264 v${L.top === 'polo' ? 24 : 116}" stroke="${d}" stroke-width="4"/>` : '');
  return g;
}

/** 0..1 mouth opening while `who` speaks at t (window.WORDS = [{w, s, e, who}]). */
export function mouth(who, t) {
  if (!who) return 0; const k = String(who).toLowerCase(), w = (window.WORDS || []).find((q) => String(q.who || '').toLowerCase() === k && t >= q.s - 0.03 && t <= q.e + 0.05);
  return w ? 0.25 + 0.75 * Math.abs(Math.sin((t - w.s) * 13 + w.w.length)) : 0;
}
export const speaking = (t) => { const w = (window.WORDS || []).filter((q) => q.s <= t + 0.05).pop(); return w ? w.who || '' : ''; };

// The painted picture for this moment. Names: <pose>_<face>, <pose>; "_talk" = the mouth-open twin, shown on that person's own words;
// walk_a, walk_b, walk_c = a walk cycle. Never the drawn body, and never a face of the opposite feeling: a sad line does not get a grin
// because no sad picture was painted (it gets a calm one, and the audit names the picture to paint).
export function painted(art, pose, face, open, t, who = '') {
  if (pose === 'walk' || pose === 'run') { const c = ['walk_a', 'walk_b', 'walk_c', 'walk_b'].map((k) => art[k]); if (c.every(Boolean)) return c[Math.floor(t * (pose === 'run' ? 11 : 7)) % 4]; }
  const keys = Object.keys(art), split = (k) => { const q = k.replace(/_talk$/, ''), i = q.lastIndexOf('_'), f = q.slice(i + 1); return i > 0 && FEEL[f] ? [q.slice(0, i), f] : [q, '']; };
  const want = FEEL[face] || 'flat', order = NEXT[want]; let best = '', score = -1;
  keys.filter((k) => !/^walk_[abc]$/.test(k)).forEach((k) => {
    const [p, f] = split(k), feel = f ? FEEL[f] : p === pose ? want : 'flat', j = order.indexOf(feel); if (j < 0) return;
    const v = (f === face ? 40 : 0) + (p === pose ? 24 : p === 'stand' ? 4 : 0) + (order.length - j) * 10 + (k.endsWith('_talk') ? 0 : 1) + (CHEER.has(p) && p !== pose ? -30 : 0); if (v > score) { score = v; best = k; }
  });
  if (!best) { best = keys.find((k) => /^stand/.test(k)) || keys[0]; issue(`${who || 'someone'}: no painted picture fits ${pose}_${face}; paint one`); }
  else { const [p, f] = split(best); if (f && FEEL[f] !== want) issue(`${who || 'someone'}: ${pose}_${face} is not painted, ${best} was used; paint ${pose}_${face} (and its _talk twin if they speak)`); else if (p !== pose && !['stand', 'walk', 'run'].includes(pose)) issue(`${who || 'someone'}: pose ${pose} is not painted (${pose}_${face}), ${best} was used; paint it or plan a painted pose`); }
  const base = best.replace(/_talk$/, ''); return open > 0.5 && art[base + '_talk'] ? art[base + '_talk'] : art[base] || art[best];
}

// ---- people in the background: who they are (clothes) and what they feel, never one clapping loop for every scene ----
const SKINS = ['#f0c4a0', '#8d5a3a', '#e3a877', '#c98a5c', '#f6d3b8', '#6e4329'], HAIRS = [['short', '#4a3226'], ['bob', '#241a16'], ['curly', '#1e1714'], ['swept', '#b57a3a'], ['long', '#7a4a28'], ['bun', '#d6d3cf'], ['ring', '#8f8a84'], ['short', '#d9b46a']], WOMAN = new Set(['bob', 'long', 'bun']);
const OUTFIT = {
  guest: (i) => ({ top: ['shirt', 'blazer', 'polo', 'hoodie'][i % 4], color: ['#e0699a', '#e88a3a', '#2f9a95', '#5f6fc0', '#c9483a'][i % 5], pants: ['#34406a', '#c9b48a', '#4a5568'][i % 3] }),
  linen: (i) => ({ top: ['shirt', 'blazer', 'polo'][i % 3], color: ['#fbf7ee', '#f3ecdc', '#ffffff'][i % 3], under: '#ffffff', pants: ['#efe6d2', '#f7f2e6'][i % 2], shoes: '#c9a87a', shades: i % 3 === 1 }),
  valet: () => ({ top: 'vest', color: '#2f3340', under: '#ffffff', pants: '#2b2d36', shoes: '#17171a', tie: '#c0182a' }),
  worker: (i) => ({ top: 'hivis', color: ['#d8ee2a', '#ff8a1f'][i % 2], under: '#8d929c', pants: '#3a4358', hat: 'hardhat', hatColor: ['#ffd21f', '#ffffff'][i % 2] }),
  police: () => ({ top: 'uniform', color: '#3a4c6e', pants: '#26324a', badge: true, shoes: '#17171a' }),
  neighbor: (i) => ({ top: ['plaid', 'polo', 'hoodie', 'shirt'][i % 4], color: ['#8c5aa8', '#4f8a5a', '#b5553a', '#5f86b3'][i % 4], pants: ['#4a5568', '#8a7a5c'][i % 2] }),
};
const MOODS = {                                                       // [pose, face, prop]
  party: [['mug', 'happy'], ['stand', 'laugh'], ['wave', 'happy'], ['hips', 'happy']], cheer: [['handsup', 'laugh'], ['wave', 'happy'], ['handsup', 'happy']],
  calm: [['stand', 'calm'], ['hips', 'calm'], ['crossed', 'bored'], ['mug', 'calm']], annoyed: [['crossed', 'angry'], ['hips', 'bored'], ['shrug', 'angry'], ['think', 'suspicious']],
  shocked: [['hold', 'shock'], ['headgrab', 'shock'], ['stand', 'shock'], ['point', 'shock']], panic: [['headgrab', 'panic'], ['hold', 'panic'], ['shrug', 'worried']],
  filming: [['film', 'shock'], ['film', 'suspicious'], ['film', 'calm']], disaster: [['film', 'shock'], ['headgrab', 'shock'], ['crossed', 'angry'], ['hold', 'panic'], ['film', 'suspicious'], ['shrug', 'worried']],
  sneaky: [['carry', 'suspicious'], ['walk', 'suspicious'], ['stand', 'suspicious']], working: [['clipboard', 'calm'], ['stand', 'calm'], ['hips', 'calm']], sad: [['stand', 'sad'], ['hold', 'sad']],
};
export const EXTRA_MOODS = Object.keys(MOODS);
/** n background people for cast(): crowd(5, { role: 'linen', mood: 'disaster', at: [3, 2], gap: 1.1, seed: 2 }). role: guest | linen (white party) | valet |
 *  worker | police | neighbor. Every person has their own face, hair, clothes and pose. art: painted groups of that role ({ a_happy, b_happy, a_shock... }):
 *  only people painted in this mood are used, the rest are drawn. dir: -1 faces left. */
export function crowd(n, { role = 'guest', mood = 'calm', at = [0, 0], gap = 1.05, rows = 0, seed = 1, art = null, prop = '', dir = 1, size = 1 } = {}) {
  const set = MOODS[mood] || (issue(`crowd: no mood '${mood}' (${EXTRA_MOODS.join(', ')})`), MOODS.calm), dress = OUTFIT[role] || (issue(`crowd: no role '${role}' (${Object.keys(OUTFIT).join(', ')})`), OUTFIT.guest), per = rows ? Math.ceil(n / rows) : n > 5 ? Math.ceil(n / 2) : n;
  const fits = art ? Object.keys(art).filter((k) => set.some(([, f]) => k.endsWith('_' + f))) : [];
  return Array.from({ length: n }, (_, i) => {
    const q = i + seed * 3, [hair, hairColor] = HAIRS[(q * 3 + seed) % HAIRS.length], [pose, face] = set[(i + seed) % set.length], row = Math.floor(i / per), j = Math.sin(q * 91.7) * 0.18;
    const base = { who: `extra${seed}_${i}`, extra: role, mood, at: [at[0] + ((i % per) + (row % 2) * 0.5) * gap * dir + j, at[1] - row * 0.95 + Math.cos(q * 57.3) * 0.16], facing: (q % 2 ? 1 : -1), size: size * (0.88 + ((q * 7) % 5) * 0.022), seed: q % 17 };
    if (fits[i]) { const c = fits[i].lastIndexOf('_'); return { ...base, look: { art }, pose: fits[i].slice(0, c), face: fits[i].slice(c + 1), size }; }
    return { ...base, pose, face, prop: prop || undefined, look: { skin: SKINS[(q * 5 + seed) % SKINS.length], hair, hairColor, female: WOMAN.has(hair), glasses: q % 5 === 2, mustache: !WOMAN.has(hair) && q % 7 === 3, build: 0.94 + (q % 4) * 0.05, shoes: '#3a2c20', ...dress(q) } };
  });
}

export function actor(t, o = {}) {
  const L = { ...PLAIN, ...(typeof o.look === 'string' ? LOOKS[o.look] : o.look || {}) };
  const pose = o.pose || 'stand', f = o.face || 'calm', seed = o.seed ?? ([...String(o.who || 'x')].reduce((a, c) => a + c.charCodeAt(0), 0) % 17), s = o.scale ?? 1, fc = o.facing ?? 1, X = o.x ?? 960, Y = o.y ?? 960;
  const open = o.talk === undefined ? mouth(o.who, t) : o.talk === true ? 0.3 + 0.7 * Math.abs(Math.sin(t * 12)) : +o.talk || 0;
  const nod = open ? Math.sin(t * 9) * 2.2 : 0, breath = Math.sin(t * 2.1 + seed) * 1.6, big = !!L.hero, hy = big ? -350 : -336;
  const drop = pose === 'sit' && !o.closeup ? (o.seat ?? 62) * s : 0;   // sitting: feet on the ground, hips on the seat
  const wrap = (g) => `<g transform="translate(${X.toFixed(1)} ${(Y + drop).toFixed(1)}) scale(${(s * fc).toFixed(4)} ${s.toFixed(4)})${o.closeup ? ` translate(0 ${-hy})` : ''}">${g}</g>`;
  const shadow = o.shadow === false || o.closeup || pose === 'sit' ? '' : `<radialGradient id="pbsh"><stop offset=".25" stop-color="#000" stop-opacity=".5"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient><ellipse cx="4" cy="1" rx="96" ry="17" fill="url(#pbsh)"/>`;
  if (L.art) {
    const pic = painted(L.art, pose, f, open, t, o.extra ? `${o.extra} extras` : o.who);
    if (pic) {
      const sq = 1 + Math.sin(t * 2.1 + seed) * 0.003, P = typeof pic === 'string' ? { src: pic, w: 500, h: 410, cx: 250 } : pic;
      const lift = o.closeup ? 400 + hy - 6 : 0;          // a painted head sits a little higher than the drawn one
      // the body only breathes and leans slowly; talking moves the mouth, never the whole person
      return wrap(shadow + `<g transform="translate(0 ${lift}) scale(${(2 - sq).toFixed(4)} ${sq.toFixed(4)}) rotate(${(Math.sin(t * 1.3 + seed) * 0.35).toFixed(3)})"><image href="${P.src}" x="${-P.cx}" y="${-P.h}" width="${P.w}" height="${P.h}" preserveAspectRatio="xMidYMax meet"/></g>`);
    }
  }
  L.skinNow = f === 'rage' ? '#e2523d' : L.skin; const skin = L.skinNow, sk = big ? '#ffffff' : skin;
  // legs
  let g = shadow, step = pose === 'walk' ? 7.5 : pose === 'run' ? 12 : 0, amp = pose === 'run' ? 36 : 24, legs = [];
  const leg = (hx, a, k) => { const r = Math.PI / 180, kx = hx + Math.sin(a * r) * 74, ky = -146 + Math.cos(a * r) * 74, fx = kx + Math.sin((a - k) * r) * 56, fy = ky + Math.cos((a - k) * r) * 56; return seg([[hx, -146], [kx, ky], [fx, fy]], o.legs === 'bare' || L.top === 'robe' ? skin : L.pants, 27) + `<path d="M${(fx - 15).toFixed(1)} ${(fy + 16).toFixed(1)} q-6 -30 15 -31 q11 9 21 13 q14 5 12 18z" fill="${L.shoes}" ${st}/>`; };
  if (step) { const p = t * step; legs = [leg(-9, -Math.sin(p) * amp, Math.max(0, -Math.cos(p)) * 48), leg(9, Math.sin(p) * amp, Math.max(0, Math.cos(p)) * 48)]; }
  else if (pose === 'sit') legs = [leg(-16, 78, 78), leg(16, 74, 74)]; else legs = [leg(-20, -4, 0), leg(20, 4, 0)];
  if (!o.noLegs) g += legs.join('');
  // arms
  const sw = (L.female ? 42 : 50) * (L.build || 1); let h = [...(o.hands || H[pose] || H.stand)];
  if (step) { const p = t * step; h = [58 + Math.sin(p) * -40, -146 - Math.abs(Math.sin(p)) * 16, -54 + Math.sin(p) * 40, -146 - Math.abs(Math.sin(p)) * 16]; }
  if (pose === 'wave') h[0] += Math.sin(t * 9) * 16; if (pose === 'shrug') { h[1] += Math.sin(t * 3) * 5; h[3] += Math.sin(t * 3) * 5; }
  if (f === 'rage' || f === 'panic') { h[0] += Math.sin(t * 26) * 2.5; h[2] -= Math.sin(t * 26) * 2.5; } if (open && ['point', 'shrug', 'show'].includes(pose)) h[1] += Math.sin(t * 7) * 6;
  if (pose === 'smash') { const p = (t * 1.6) % 1, q = p < 0.55 ? 0 : p < 0.7 ? (p - 0.55) / 0.15 : 1 - (p - 0.7) / 0.3; h = [30 + 84 * q, -372 + 190 * q, 6 + 92 * q, -350 + 160 * q]; }
  const sleeve = ['hivis', 'overalls', 'puffer', 'vest'].includes(L.top) ? (L.top === 'puffer' && !L.vest ? L.color : L.under || '#fff') : L.color, short = L.top === 'polo';
  const armR = ik(sw, -262, h[0], h[1], 1), armL = ik(-sw, -262, h[2], h[3], -1);
  const arm = (a, x0) => (short ? seg([[x0, -262], [a[0], a[1]], [a[2], a[3]]], skin, 19) + seg([[x0, -262], [x0 + (a[0] - x0) * 0.8, -262 + (a[1] + 262) * 0.8]], L.color, 25) : seg([[x0, -262], [a[0], a[1]], [a[2], a[3]]], sleeve, 24));
  const hk = { point: 'point', shrug: 'open', handsup: 'open', wave: 'open', show: 'open' }[pose] || 'fist', prop = o.prop ? (typeof o.prop === 'string' && PROPS[o.prop] ? PROPS[o.prop]() : typeof o.prop === 'function' ? o.prop() : o.prop) : pose === 'mug' ? PROPS.mug() : pose === 'phone' || pose === 'film' ? PROPS.phone() : pose === 'carry' ? PROPS.box() : pose === 'clipboard' ? PROPS.clipboard() : pose === 'smash' ? PROPS.sledge() : '';
  const front = ['crossed', 'hold', 'think', 'mug', 'clipboard', 'headgrab', 'phone', 'smash', 'show', 'film', 'carry'].includes(pose);
  const drawR = arm(armR, sw) + (prop ? `<g transform="translate(${armR[2].toFixed(1)} ${armR[3].toFixed(1)})">${prop}</g>` : '') + hand(armR[2], armR[3], sk, hk, hk === 'open' ? 24 : 0), drawL = arm(armL, -sw) + `<g transform="translate(${armL[2].toFixed(1)} ${armL[3].toFixed(1)}) scale(-1 1)">${hand(0, 0, sk, hk === 'point' ? 'fist' : hk, hk === 'open' ? 24 : 0)}</g>`;
  g += `<g transform="translate(0 ${(breath * 0.6 - (step ? Math.abs(Math.sin(t * step)) * 7 : 0)).toFixed(2)}) rotate(${pose === 'run' ? 8 : pose === 'lean' ? -5 : 0} 0 -146)">`;
  if (!front) g += drawR + drawL;
  g += big ? '' : `<path d="M-15 -300 V-276 Q0 -266 15 -276 V-300Z" fill="${shade(skin, -0.14)}" ${st}/>`;
  const headAt = `<g transform="translate(0 ${(hy + nod + breath * 0.5).toFixed(2)}) rotate(${(o.tilt || 0) + (open ? Math.sin(t * 5) * 1.6 : 0)})">`, back = big ? '' : `${headAt}${hairBack(L)}</g>`;
  g += back + (big ? '' : `<path d="M-15 -300 V-276 Q0 -266 15 -276 V-300Z" fill="${shade(skin, -0.14)}" ${st}/>`) + torso(L);
  if (pose === 'headgrab' || !front) ; else if (!['phone', 'think', 'film'].includes(pose)) g += pose === 'crossed' ? drawL + drawR : drawL + drawR;
  g += headAt;
  if (big) g += `<path d="M0 -66 C44 -66 62 -34 60 4 C58 44 34 66 0 66 C-34 66 -58 44 -60 4 C-62 -34 -44 -66 0 -66Z" fill="${skin}" ${st}/><path d="M-44 34 Q-24 62 12 61 Q-20 72 -44 34Z" fill="${shade(skin, -0.12)}"/>`;
  else g += [-1, 1].map((q) => `<ellipse cx="${q * 44}" cy="2" rx="9" ry="12" fill="${skin}" ${st}/>`).join('') + `<path d="M-43 -20 Q-44 -56 0 -56 Q44 -56 43 -20 L41 12 Q38 34 ${L.female ? 16 : 24} 47 Q0 56 ${L.female ? -16 : -24} 47 Q-38 34 -41 12Z" fill="${skin}" ${st}/><path d="M26 30 Q36 14 38 -14 Q42 28 20 46Z" fill="${shade(skin, -0.12)}"/>`;
  if (L.beard) g += `<path d="M-41 8 Q-36 60 0 62 Q36 60 41 8 Q26 18 0 15 Q-26 18 -41 8Z" fill="${L.hairColor}" ${st}/>`;
  g += face(L, f, t, open, seed, o.eyes ?? 0.25, big);
  if (L.glasses) g += [-17, 17].map((x) => `<circle cx="${x}" cy="-4" r="16" fill="#fff" fill-opacity=".12" stroke="${I}" stroke-width="4"/>`).join('') + `<path d="M-2 -5 h4 M-33 -6 h-9 M33 -6 h9" stroke="${I}" stroke-width="4"/>`;
  if (L.mustache) g += `<path d="M0 14 q-9 -6 -17 0 q-9 6 -15 3 q4 14 18 11 q9 -2 14 -6 q5 4 14 6 q14 3 18 -11 q-6 3 -15 -3 q-8 -6 -17 0z" fill="${L.hairColor}" ${st}/>`;
  if (!big) g += hairFront(L); g += hat(L, big ? 1.28 : 1);
  if (['panic', 'worried'].includes(f) || o.sweat) for (let i = 0; i < 3; i++) { const p = (t * 0.9 + i * 0.33) % 1, q = i % 2 ? 1 : -1; g += `<path d="M${q * (54 + p * 26 + (big ? 14 : 0))} ${-34 - i * 8 - Math.sin(p * 3.1) * 20 + p * 26} q-7 11 0 15 q7 -4 0 -15z" fill="#8fdcff" stroke="${I}" stroke-width="3" opacity="${(1 - p).toFixed(2)}"/>`; }
  if (f === 'rage') for (let i = 0; i < 2; i++) { const p = (t * 1.4 + i * 0.5) % 1, q = i ? 1 : -1; g += `<circle cx="${q * (54 + p * 34)}" cy="${-30 - p * 26}" r="${8 + p * 13}" fill="#fff" stroke="${I}" stroke-width="3" opacity="${(1 - p).toFixed(2)}"/>`; }
  g += `</g>`;
  if (front && ['headgrab', 'phone', 'think', 'film'].includes(pose)) g += drawL + drawR;
  return wrap(g + `</g>`);
}

// ---- does the face fit the line? ----
const SAD = /\b(passed away|before (he|she|they|clara|mom|dad|my \w+) (died|passed)|(he|she|they) (died|passed)|funeral|grave|buried|widow(er)?|my late (wife|husband|mother|father|mom|dad|son|daughter|brother|sister)|cancer|hospice|last (words|thing (he|she) (said|gave))|miss (him|her) every|in memory|in loving memory)\b/i;
/** The sentence being said at t. */
export function sentence(t) {
  const W = window.WORDS || []; let i = -1; W.forEach((w, n) => { if (w.s <= t + 0.05) i = n; }); if (i < 0) i = 0; if (!W.length) return '';
  let a = i, b = i; while (a > 0 && !/[.!?]["'’”]?$/.test(W[a - 1].w)) a--; while (b < W.length - 1 && !/[.!?]["'’”]?$/.test(W[b].w)) b++; return W.slice(a, b + 1).map((w) => w.w).join(' ');
}
export const sadLine = (s) => SAD.test(s);
const plan = () => window.PB_PLAN || {};
function feelCheck(t, list) {
  const mood = plan().mood || '', line = sentence(t), sad = mood === 'sad' || sadLine(line);
  list.forEach((o) => {
    const f = o.face || 'calm', up = feeling(f) === 'up' || (CHEER.has(o.pose) && !['mad', 'fear'].includes(feeling(f))), name = o.extra ? `${o.extra} extras` : o.who;
    if (sad && (up || feeling(f) === 'sly')) issue(`${name} looks ${f} (${o.pose || 'stand'}) on a sad line: "${line.slice(0, 70)}"; use calm, sad or worried`);
    else if (o.extra && ['disaster', 'tense', 'angry'].includes(mood) && up) issue(`${name} are ${o.pose || 'stand'}/${f} in a ${mood} scene; use crowd mood disaster, shocked, annoyed, filming or panic`);
  });
}

/** Stand people in a 3D set: list = [{ at: [x, z, y?], ...actor options }]. The place really covers them: a post, a truck or a table nearer to the camera
 *  is drawn over them. cut: metres above the ground below which the person is hidden (standing in water). in: a car from S.car / S.bigTruck = this
 *  person drives it, seen through the driver's window (elbow: true rests an arm on the sill). Returns svg. */
export function cast(S, t, list) {
  feelCheck(t, list);
  const ps = list.map((o) => {
    if (!o.in) return { o, p: S.at(o.at[0], o.at[1], o.at[2] || 0), d: S.depth ? S.depth(o.at[0], o.at[2] || 0, o.at[1]) : 0 };
    const w = S.window(o.in); if (!w || !w.side) { issue(`${o.who}: the camera cannot see the driver's window; film the truck from the side`); return null; }
    return { o, w, p: S.at(w.at[0], w.at[1], w.sill), d: w.d - 0.06 };
  }).filter((q) => q && !q.p.behind).sort((a, b) => b.d - a.d);
  ps.forEach(({ o, p, w }) => {
    if (w || o.cut || !S.inside || p.x < -100 || p.x > 2020) return;
    const hit = S.inside(o.at[0], o.at[1], o.at[2] || 0); if (hit) issue(`${o.extra ? o.extra + ' extra' : o.who} at [${o.at.map((v) => +v.toFixed(1))}] stands inside ${hit}; move them (a driver goes in the cab with in: truck)`);
  });
  const boxes = ps.map(({ p, d, w }) => ({ d, box: w ? [Math.min(...w.pts.map((q) => q[0])), Math.min(...w.pts.map((q) => q[1])), Math.max(...w.pts.map((q) => q[0])), Math.max(...w.pts.map((q) => q[1]))] : [p.x - 170 * p.scale, p.y - 440 * p.scale, p.x + 170 * p.scale, p.y + 14 * p.scale] }));
  const fr = S.fronts ? S.fronts(boxes) : [];
  if (window.PB_CHECK) ps.forEach(({ o, p }, i) => {                    // a face behind a truck is a wasted shot
    if (!fr[i] || o.extra) return; const r = Math.round(38 * p.scale * (o.size || 1)), x = Math.round(p.x - r), y = Math.round(p.y - 340 * p.scale * (o.size || 1) - r); if (r < 3 || x < 0 || y < 0 || x + 2 * r > 1920 || y + 2 * r > 1080) return;
    const q = fr[i].getContext('2d', { willReadFrequently: true }).getImageData(x, y, 2 * r, 2 * r).data; let n = 0; for (let k = 3; k < q.length; k += 4) if (q[k] > 200) n++; if (n > 0.6 * q.length / 4) issue(`${o.who} is hidden behind something in front of the camera; move them nearer to the camera or move the camera`);
  });
  const html = ps.map(({ o, p, w }, i) => {
    let g;
    if (w) {                                                            // head and shoulders behind the glass line, clipped to the window
      const k = p.scale * (o.size || 1), up = w.h / 1.78 * 400 * p.scale, L = typeof o.look === 'string' ? LOOKS[o.look] : o.look || {};
      const fit = Math.min(1, up / (165 * k)), sk = k * Math.max(0.8, fit), y = p.y + (400 * sk - up * 0.96);
      const pts = w.pts.map((q) => q.map((v) => v.toFixed(1)).join(',')).join(' '), id = `cab${i}`;
      g = `<clipPath id="${id}"><polygon points="${pts}"/></clipPath><g clip-path="url(#${id})"><polygon points="${pts}" fill="#2c3440" opacity=".55"/>${actor(t, { ...o, x: p.x, y, scale: sk, shadow: false })}<path d="M${w.pts[0][0] + (w.pts[1][0] - w.pts[0][0]) * 0.12} ${w.pts[0][1]} L${w.pts[0][0] + (w.pts[1][0] - w.pts[0][0]) * 0.34} ${w.pts[2][1]}" stroke="#fff" stroke-width="${(12 * p.scale).toFixed(1)}" opacity=".22"/></g><polygon points="${pts}" fill="none" stroke="${I}" stroke-width="${(7 * p.scale).toFixed(1)}" stroke-linejoin="round"/>`;
      if (o.elbow) { const sl = o.sleeve || (['vest', 'hivis', 'overalls'].includes(L.top) ? L.under : L.color) || '#8d929c', skn = o.skin || L.skin || '#e3a877', q = p.scale; g += `<g transform="translate(${p.x.toFixed(1)} ${(p.y + 2 * q).toFixed(1)}) scale(${q.toFixed(3)})">${seg([[-46, 2], [6, 6]], sl, 26)}${seg([[6, 6], [40, 3]], skn, 18)}<circle cx="48" cy="2" r="12" fill="${skn}" ${st}/></g>`; }
    } else {
      g = actor(t, { ...o, x: p.x, y: p.y, scale: p.scale * (o.size || 1), ...(o.cut ? { shadow: false } : {}) });
      if (o.cut) { const y = S.at(o.at[0], o.at[1], o.cut).y; g = `<clipPath id="cut${i}"><rect x="-500" y="-900" width="2920" height="${(y + 900).toFixed(1)}"/></clipPath><g clip-path="url(#cut${i})">${g}</g>`; }   // in water
    }
    return g + (fr[i] ? `<foreignObject x="0" y="0" width="1920" height="1080"><div xmlns="http://www.w3.org/1999/xhtml" data-front="${i}" style="position:relative;width:1920px;height:1080px"></div></foreignObject>` : '');
  }).join('');
  if (fr.some(Boolean)) queueMicrotask(() => document.querySelectorAll('[data-front]').forEach((el) => { const c = fr[+el.dataset.front]; if (c) el.replaceChildren(c); }));
  window.PB_ON = ps.map(({ o, w }) => ({ who: o.who, extra: o.extra || '', pose: o.pose, face: o.face, cab: !!w })); garageCheck(S, t); return html;
}
/** "I locked the truck in the garage" with the door still open. */
function garageCheck(S, t) {
  const l = sentence(t).toLowerCase(); if (!(S.garages || []).length || !/garage/.test(l)) return;
  if (/\b(locked|closed|shut|sealed|safe inside|inside (the|my|his|her|a) (locked |closed )?garage)\b/.test(l) && t > (window.WORDS || []).reduce((m, w) => (/garage|locked|closed|shut/i.test(w.w) ? Math.max(m, w.e) : m), 0) + 0.8 && S.garages.every((g) => g.openK > 0.05)) issue(`the line says the garage is shut ("${l.slice(0, 70)}") but its door is open; S.garageDoor(g, 0)`);
}
