// prep_desk PARTS (not templates): the UK emergency-prep objects that money_desk's md.js does not have. Same drawing
// rules: pure functions returning SVG text, bottom centre at (x, y), `s` scale, thick navy outlines, flat fills, a soft
// grey shadow, `k` 0..1 entry, `t` scene time for idle motion. Use them with md.js (M) cards, charts and motion.
//
//   import * as M from '/agent_kit/looks/money_desk/md.js';
//   import * as R from '/agent_kit/looks/prep_desk/prep.js';
//   s.innerHTML = M.defs() + M.bg() + R.terrace(960, 900, { dark: 1, t }) + R.pylon(1560, 900, { off: 1, t }) + M.pinNote(960, 150, 'Grid Down', { k });
import { P } from './palette.js';
import { setCurrency, text, shadow, pop } from '../money_desk/md.js';

setCurrency('£');

const INK = P.ink;
const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const f1 = (v) => (+v).toFixed(1);
const out3 = (k) => 1 - (1 - k) ** 3;
const st = (w = 7) => `stroke="${INK}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
const G = (x, y, s, g, rot = 0) => `<g transform="translate(${f1(x)} ${f1(y)})${rot ? ` rotate(${f1(rot)})` : ''} scale(${s})">${g}</g>`;
const hl = (d, w = 6) => `<path d="${d}" fill="none" stroke="#fff" stroke-width="${w}" stroke-linecap="round" opacity=".85"/>`;
const flick = (t, seed = 0) => 0.85 + 0.15 * Math.sin(t * 17 + seed) * Math.sin(t * 7.3 + seed * 2);

// ---------- light and power ----------
/** soft light cone/glow; use under torches, candles, lamps. r radius, op strength */
export const glow = (x, y, r = 220, op = 0.55, c = P.glow) =>
  `<circle cx="${f1(x)}" cy="${f1(y)}" r="${f1(r)}" fill="${c}" opacity="${f1(op * 0.35)}"/><circle cx="${f1(x)}" cy="${f1(y)}" r="${f1(r * 0.6)}" fill="${c}" opacity="${f1(op * 0.45)}"/>`;

/** UK terraced houses (n in a row). dark 0..1: lights go out window by window; lit: a candle-glow window index */
export function terrace(x, y, { n = 3, s = 1, dark = 0, lit = -1, t = 0, snow = 0, flood = 0 } = {}) {
  const w = 300; let g = shadow(0, 0, w * n + 80, 0.4);
  for (let i = 0; i < n; i++) {
    const cx = (i - (n - 1) / 2) * w, off = (j) => dark * (n * 2) > i * 2 + j;
    g += `<rect x="${cx - w / 2}" y="-420" width="${w}" height="420" fill="${P.brick}" ${st(7)}/>`;
    g += [0, 1, 2].map((r) => `<path d="M${cx - w / 2 + 10} ${-380 + r * 120} h${w - 20}" stroke="${P.brickDark}" stroke-width="3" opacity=".5"/>`).join('');
    g += `<path d="M${cx - w / 2 - 14} -420 L${cx} -560 L${cx + w / 2 + 14} -420Z" fill="${P.slate}" ${st(7)}/>`;
    g += `<rect x="${cx + 70}" y="-590" width="40" height="80" fill="${P.brickDark}" ${st(5)}/>`;
    for (const [j, wx, wy] of [[0, -70, -300], [1, 70, -300]]) {
      const isLit = i * 2 + j === lit, o = off(j);
      const fill = isLit ? P.glow : o ? P.night : '#ffe9a8';
      g += `<rect x="${cx + wx - 46}" y="${wy - 56}" width="92" height="112" fill="${fill}" ${st(6)}/><path d="M${cx + wx} ${wy - 56} V${wy + 56} M${cx + wx - 46} ${wy} H${cx + wx + 46}" ${st(4)}/>`;
      if (isLit) g += glow(cx + wx, wy, 110 * flick(t, i), 0.7);
    }
    g += `<rect x="${cx - 40}" y="-170" width="80" height="170" fill="${['#1f4fa8', '#b8322a', '#2b7f37'][i % 3]}" ${st(7)}/><circle cx="${cx + 22}" cy="-86" r="6" fill="${P.gold}"/>`;
    g += `<rect x="${cx + 60}" y="-130" width="90" height="60" fill="${off(1) ? P.night : '#ffe9a8'}" ${st(5)}/>`;
    if (snow > 0) g += `<path d="M${cx - w / 2 - 14} -420 L${cx} -560 L${cx + w / 2 + 14} -420 L${cx + w / 2} ${-420 - 18 * snow} L${cx} ${-540 - 10 * snow} L${cx - w / 2} ${-420 - 18 * snow}Z" fill="#fff" ${st(4)}/>`;
  }
  if (flood > 0) g += water(0, 0, { w: w * n + 160, h: 260 * flood, t });
  return G(x, y, s, g);
}

/** electricity pylon with sagging wires; off 0..1 kills the hum: sparks then the wires go grey; fall tilts it */
export function pylon(x, y, { s = 1, off = 0, t = 0, fall = 0, wires = true } = {}) {
  let g = shadow(0, 0, 260, 0.4);
  const tow = `<path d="M-110 0 L-30 -560 L30 -560 L110 0" fill="none" ${st(8)}/><path d="M-90 -140 L80 -280 M90 -140 L-80 -280 M-70 -280 L55 -420 M70 -280 L-55 -420 M-45 -420 L30 -540 M45 -420 L-30 -540" ${st(5)}/>` +
    `<path d="M-190 -470 H190 M-150 -380 H150 M-30 -560 L0 -640 L30 -560" ${st(8)}/>` +
    [-190, 190, -150, 150].map((ix, i) => `<path d="M${ix} ${i < 2 ? -470 : -380} v34" ${st(5)}/><circle cx="${ix}" cy="${(i < 2 ? -470 : -380) + 38}" r="7" fill="#fff" ${st(3)}/>`).join('');
  if (wires) {
    const live = off < 0.5, c = live ? P.ink : P.mute;
    g += [[-190, -430], [190, -430], [-150, -340], [150, -340]].map(([wx, wy]) =>
      `<path d="M${wx} ${wy} Q${wx + Math.sign(wx) * 300} ${wy + 90} ${wx + Math.sign(wx) * 620} ${wy + 10}" fill="none" stroke="${c}" stroke-width="5"/>`).join('');
    if (off > 0.05 && off < 0.6) g += spark(190, -430, t, 1.1) + spark(-150, -340, t + 0.3, 0.8);
  }
  g += `<g transform="rotate(${f1(fall * 24)} 110 0)">${tow}</g>`;
  return G(x, y, s, g);
}

/** a crackling electric spark at (x, y) */
export function spark(x, y, t = 0, s = 1) {
  const a = Math.floor(t * 18) % 3;
  const d = ['M0 0 L18 -30 L4 -26 L24 -60', 'M0 0 L-20 -24 L-6 -26 L-26 -56', 'M0 0 L26 -10 L16 -2 L46 6'][a];
  return G(x, y, s, `<circle r="26" fill="${P.glow}" opacity=".7"/><path d="${d}" fill="none" stroke="${P.gold}" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>` +
    `<path d="${d}" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/>`);
}

/** wall socket and plug; dead: red X over it */
export function socket(x, y, { s = 1, dead = 0, plug = true } = {}) {
  let g = `<rect x="-130" y="-260" width="260" height="260" rx="22" fill="#fff" ${st(8)} filter="url(#mdSoft)"/>` +
    `<rect x="-26" y="-210" width="52" height="20" rx="4" fill="${INK}"/><rect x="-80" y="-140" width="20" height="56" rx="4" fill="${INK}"/><rect x="60" y="-140" width="20" height="56" rx="4" fill="${INK}"/>` +
    `<rect x="70" y="-240" width="40" height="22" rx="4" fill="${P.red}" ${st(3)}/>`;
  if (plug) g += `<rect x="-90" y="-180" width="180" height="140" rx="20" fill="#e9ecf1" ${st(7)}/><path d="M0 -40 Q0 60 160 80" fill="none" stroke="${INK}" stroke-width="14" stroke-linecap="round"/>`;
  if (dead > 0) g += `<path d="M-110 -240 L110 -20 M110 -240 L-110 -20" stroke="${P.red}" stroke-width="18" stroke-linecap="round" stroke-dasharray="320" stroke-dashoffset="${f1(320 * (1 - cl(dead)))}"/>`;
  return G(x, y, s, g);
}

/** light bulb hanging on a flex; on 0..1 (dims and goes dark at 0); swing with t */
export function bulb(x, y, { s = 1, on = 1, t = 0, len = 200 } = {}) {
  const sw = Math.sin(t * 1.6) * 4;
  const g = `<g transform="rotate(${f1(sw)})"><path d="M0 0 V${len}" stroke="${INK}" stroke-width="6"/><rect x="-24" y="${len}" width="48" height="44" rx="6" fill="#9aa3b2" ${st(6)}/>` +
    (on > 0 ? glow(0, len + 110, 200 * on, on) : '') +
    `<path d="M-24 ${len + 44} Q-70 ${len + 90} -56 ${len + 140} Q-40 ${len + 196} 0 ${len + 200} Q40 ${len + 196} 56 ${len + 140} Q70 ${len + 90} 24 ${len + 44}Z" fill="${on > 0.3 ? P.glowSoft : '#e9ecf1'}" ${st(7)}/>` +
    hl(`M-34 ${len + 110} q2 -30 18 -44`) + `</g>`;
  return G(x, y, s, g);
}

/** torch (flashlight) pointing right; on: beam; rot in degrees */
export function torch(x, y, { s = 1, on = 1, rot = 0, t = 0, c = P.red } = {}) {
  let g = '';
  if (on > 0) g += `<path d="M150 -40 L760 -260 Q820 0 760 260 L150 40Z" fill="${P.glow}" opacity="${f1(0.42 * on * flick(t))}"/>`;
  g += `<rect x="-160" y="-34" width="250" height="68" rx="16" fill="${c}" ${st(7)}/><path d="M90 -40 L150 -62 V62 L90 40Z" fill="#9aa3b2" ${st(7)}/>` +
    `<ellipse cx="150" cy="0" rx="14" ry="62" fill="${on > 0 ? P.glowSoft : '#e9ecf1'}" ${st(5)}/><rect x="-40" y="-46" width="44" height="18" rx="5" fill="${INK}"/>` + hl('M-130 -16 H60');
  return G(x, y, s, g, rot);
}

/** candle (or a few) with a flickering flame; h = wax height, lit 0..1 */
export function candle(x, y, { s = 1, h = 220, lit = 1, t = 0, n = 1 } = {}) {
  let g = shadow(0, 0, 120 + n * 70, 0.4);
  for (let i = 0; i < n; i++) {
    const cx = (i - (n - 1) / 2) * 90, hh = h * (1 - i * 0.18), fl = flick(t, i * 3);
    if (lit > 0) g += glow(cx, -hh - 50, 170 * lit * fl, lit);
    g += `<rect x="${cx - 30}" y="${-hh}" width="60" height="${hh}" rx="8" fill="#fbf6ea" ${st(7)}/><path d="M${cx - 30} ${-hh + 18} q14 18 0 40" fill="none" stroke="#e9e0c9" stroke-width="8"/>` +
      `<path d="M${cx} ${-hh} v-20" ${st(4)}/>`;
    if (lit > 0) g += `<g transform="translate(${cx} ${-hh - 18}) scale(${f1(lit * fl)})"><path d="M0 0 Q-24 -30 0 -80 Q24 -30 0 0Z" fill="${P.flame}" ${st(4)}/><path d="M0 -6 Q-10 -26 0 -50 Q10 -26 0 -6Z" fill="${P.flameCore}"/></g>`;
  }
  return G(x, y, s, g);
}

/** wind-up / battery radio; talk: sound waves pulse; dial: needle position 0..1 */
export function radio(x, y, { s = 1, talk = 1, t = 0, dial = 0.4, crank = false } = {}) {
  let g = shadow(0, 0, 420, 0.4);
  g += `<path d="M-120 -330 L-160 -470" stroke="${INK}" stroke-width="10" stroke-linecap="round"/><circle cx="-160" cy="-470" r="10" fill="${INK}"/>`;
  g += `<rect x="-200" y="-330" width="400" height="320" rx="34" fill="${P.khaki}" ${st(8)}/><rect x="-200" y="-330" width="400" height="60" rx="30" fill="${P.khakiDark}" ${st(8)}/>`;
  g += `<circle cx="-80" cy="-150" r="86" fill="#3d4a63" ${st(7)}/>` + [0, 1, 2, 3].map((i) => `<path d="M-140 ${-190 + i * 26} H-20" stroke="#5b6a87" stroke-width="7" stroke-linecap="round"/>`).join('');
  g += `<rect x="40" y="-230" width="130" height="64" rx="10" fill="#fff3c2" ${st(6)}/><path d="M${f1(52 + dial * 106)} -224 v52" stroke="${P.red}" stroke-width="5"/>`;
  g += `<circle cx="70" cy="-100" r="30" fill="#e9ecf1" ${st(6)}/><circle cx="145" cy="-100" r="30" fill="#e9ecf1" ${st(6)}/>`;
  if (crank) { const a = t * 300; g += `<g transform="translate(200 -170) rotate(${f1(a)})"><path d="M0 0 L60 0" ${st(10)}/><circle cx="60" cy="0" r="14" fill="${P.red}" ${st(5)}/></g>`; }
  if (talk > 0) g += [0, 1, 2].map((i) => { const u = (t * 1.4 + i / 3) % 1; return `<path d="M${-210 - u * 120} ${-220} q-40 70 0 140" fill="none" stroke="${P.ink}" stroke-width="7" stroke-linecap="round" opacity="${f1(talk * (1 - u))}"/>`; }).join('');
  return G(x, y, s, g);
}

/** a power bank or car battery; level 0..1 shown as bars (red under 0.25) */
export function battery(x, y, { s = 1, level = 0.8, kind = 'bank' } = {}) {
  const c = level < 0.25 ? P.red : P.green; let g = shadow(0, 0, 300, 0.4);
  if (kind === 'car') {
    g += `<rect x="-170" y="-260" width="340" height="260" rx="16" fill="#2b2f38" ${st(8)}/><rect x="-130" y="-290" width="50" height="30" fill="${P.red}" ${st(5)}/><rect x="80" y="-290" width="50" height="30" fill="#9aa3b2" ${st(5)}/>` +
      text(-105, -300, '+', { size: 44, color: '#fff' }) + text(105, -300, '−', { size: 44, color: '#fff' });
  } else {
    g += `<rect x="-120" y="-330" width="240" height="330" rx="30" fill="#e9ecf1" ${st(8)}/><rect x="-40" y="-356" width="80" height="30" rx="8" fill="#9aa3b2" ${st(6)}/>`;
    const bars = Math.round(level * 4);
    for (let i = 0; i < 4; i++) g += `<rect x="-80" y="${-80 - i * 60}" width="160" height="46" rx="8" fill="${i < bars ? c : '#fff'}" ${st(5)}/>`;
  }
  return G(x, y, s, g);
}

/** petrol generator (or solar panel with kind:'solar'); run shakes it and puffs exhaust */
export function generator(x, y, { s = 1, run = 1, t = 0, kind = 'petrol' } = {}) {
  let g = shadow(0, 0, 480, 0.45);
  if (kind === 'solar') {
    g += `<path d="M-40 0 L-10 -200 M40 0 L10 -200" ${st(8)}/><g transform="translate(0 -220) skewX(-14)"><rect x="-230" y="-170" width="460" height="200" rx="8" fill="#1f4fa8" ${st(8)}/>` +
      [1, 2, 3].map((i) => `<path d="M${-230 + i * 115} -170 V30" stroke="#5f8fe0" stroke-width="5"/>`).join('') + `<path d="M-230 -70 H230" stroke="#5f8fe0" stroke-width="5"/>${hl('M-200 -150 L-120 -150', 7)}</g>`;
    if (run) g += glow(-160, -470, 90, 0.6) + `<circle cx="-160" cy="-470" r="44" fill="${P.gold}" ${st(6)}/>`;
    return G(x, y, s, g);
  }
  const sh = run ? Math.sin(t * 60) * 2 : 0;
  g += `<g transform="translate(${f1(sh)} 0)"><rect x="-220" y="-300" width="440" height="270" rx="20" fill="${P.red}" ${st(8)}/><path d="M-240 -30 H240 M-220 -30 V0 M220 -30 V0" ${st(10)}/>` +
    `<rect x="-200" y="-360" width="300" height="70" rx="14" fill="${P.redDark}" ${st(7)}/><rect x="-150" y="-380" width="60" height="26" rx="6" fill="#2b2f38" ${st(5)}/>` +
    `<circle cx="-80" cy="-165" r="80" fill="#2b2f38" ${st(7)}/><circle cx="-80" cy="-165" r="34" fill="#9aa3b2" ${st(5)}/>` +
    `<rect x="40" y="-230" width="140" height="120" rx="10" fill="#e9ecf1" ${st(6)}/><circle cx="80" cy="-170" r="14" fill="${INK}"/><circle cx="140" cy="-170" r="14" fill="${INK}"/></g>`;
  if (run) g += [0, 1, 2].map((i) => { const u = (t * 0.9 + i / 3) % 1; return `<circle cx="${f1(240 + u * 90)}" cy="${f1(-120 - u * 160)}" r="${f1(18 + u * 34)}" fill="#c9ced6" opacity="${f1(0.7 * (1 - u))}"/>`; }).join('');
  return G(x, y, s, g);
}

/** smart/electric meter with a big readout (value text) and a spinning dial */
export function meter(x, y, value = '£2.41', { s = 1, t = 0, label = 'kWh', c = P.red } = {}) {
  const g = `<rect x="-200" y="-420" width="400" height="420" rx="24" fill="#f4f6f9" ${st(8)} filter="url(#mdSoft)"/>` +
    `<rect x="-160" y="-380" width="320" height="140" rx="12" fill="#cfe9cf" ${st(6)}/>` + text(0, -282, value, { size: 82, color: c }) + text(0, -200, label, { size: 34, color: P.mute }) +
    `<circle cx="0" cy="-100" r="56" fill="#fff" ${st(6)}/><path d="M0 -100 L0 -146" ${st(7)} transform="rotate(${f1(t * 240)} 0 -100)"/>`;
  return G(x, y, s, g);
}

// ---------- water and food ----------
/** flood/rising water band across w, height h, with a wavy top */
export function water(x, y, { w = 1200, h = 200, t = 0, c = P.water } = {}) {
  if (h <= 0) return '';
  const top = -h; let d = `M${-w / 2} 0 V${top}`;
  for (let i = 0; i <= 12; i++) { const px = -w / 2 + (w / 12) * i; d += ` L${f1(px)} ${f1(top + Math.sin(t * 2.4 + i * 0.9) * 10)}`; }
  d += ` V0Z`;
  return G(x, y, 1, `<path d="${d}" fill="${c}" opacity=".78" ${st(6)}/>` + [0, 1, 2].map((i) => hl(`M${f1(-w / 3 + i * w / 3)} ${f1(top + 30)} h80`, 6)).join(''));
}

/** bottled water: n big 5-litre bottles (or 'jerry' for a jerrycan); level 0..1 */
export function waterBottles(x, y, { s = 1, n = 3, level = 1, kind = 'bottle', label = '' } = {}) {
  let g = shadow(0, 0, 160 + n * 150, 0.4);
  for (let i = 0; i < n; i++) {
    const cx = (i - (n - 1) / 2) * 160;
    if (kind === 'jerry') {
      g += `<path d="M${cx - 80} 0 V-300 L${cx - 40} -340 H${cx + 80} V0Z" fill="${P.waterDark}" ${st(8)}/><rect x="${cx - 60}" y="-380" width="34" height="44" rx="6" fill="#2b2f38" ${st(5)}/>` +
        `<path d="M${cx + 10} -330 h50 v40 h-50z" fill="none" ${st(6)}/><path d="M${cx - 60} -240 L${cx + 60} -80 M${cx + 60} -240 L${cx - 60} -80" stroke="#1f4fa8" stroke-width="8"/>`;
      continue;
    }
    const lv = 300 * cl(level);
    g += `<path d="M${cx - 64} 0 V-260 Q${cx - 64} -310 ${cx - 24} -320 V-350 H${cx + 24} V-320 Q${cx + 64} -310 ${cx + 64} -260 V0Z" fill="${P.waterSoft}" ${st(7)}/>` +
      `<path d="M${cx - 58} -6 V${f1(-lv * 0.86)} H${cx + 58} V-6Z" fill="${P.water}" opacity=".75"/><rect x="${cx - 30}" y="-380" width="60" height="34" rx="6" fill="${P.waterDark}" ${st(5)}/>` +
      `<rect x="${cx - 64}" y="-200" width="128" height="70" fill="#fff" ${st(5)}/>` + text(cx, -150, label || '5L', { size: 34, color: P.waterDark }) + hl(`M${cx - 40} -270 V-220`);
  }
  return G(x, y, s, g);
}

/** a stack of tins (cans) in rows; labels cycle colours; grow 0..1 stacks them up */
export function tins(x, y, { s = 1, rows = 3, grow = 1, label = '' } = {}) {
  const cols = [P.red, P.green, P.gold, P.blue, '#f08a7a'];
  let g = shadow(0, 0, 140 * rows + 120, 0.4);
  const total = rows * (rows + 1) / 2, show = Math.ceil(total * cl(grow)); let c = 0;
  for (let r = 0; r < rows && c < show; r++) for (let i = 0; i < rows - r && c < show; i++, c++) {
    const cx = (i - (rows - r - 1) / 2) * 140, cy = -r * 160;
    g += `<g transform="translate(${cx} ${cy})"><rect x="-62" y="-160" width="124" height="160" rx="10" fill="${P.tin}" ${st(6)}/><rect x="-62" y="-130" width="124" height="96" fill="${cols[c % 5]}" ${st(5)}/>` +
      `<ellipse cx="0" cy="-160" rx="62" ry="12" fill="#e9ecf1" ${st(5)}/>${label && c === show - 1 ? text(0, -70, label, { size: 30, color: '#fff' }) : ''}${hl('M-44 -120 V-46', 5)}</g>`;
  }
  return G(x, y, s, g);
}

/** supermarket shelf unit; stock 0..1 (0 = empty shelves, the panic-buying picture); price: a red sign */
export function shelf(x, y, { s = 1, stock = 1, t = 0, sign: sg = '' } = {}) {
  const cols = [P.red, P.green, P.gold, P.blue, '#f08a7a', P.khaki];
  let g = shadow(0, 0, 900, 0.35) + `<rect x="-440" y="-640" width="880" height="640" fill="#f4f6f9" ${st(8)}/>`;
  for (let r = 0; r < 4; r++) {
    const sy = -500 + r * 150;
    g += `<rect x="-440" y="${sy}" width="880" height="20" fill="#c9ced6" ${st(6)}/>`;
    for (let i = 0; i < 10; i++) {
      if (((i * 7 + r * 3) % 10) / 10 >= stock) continue;
      g += `<rect x="${-410 + i * 84}" y="${sy - 100}" width="66" height="100" rx="6" fill="${cols[(i + r) % 6]}" ${st(5)}/>`;
    }
  }
  if (sg) g += `<g transform="rotate(${f1(-4 + Math.sin(t * 2) * 2)} 0 -660)"><path d="M-120 -660 L0 -720 L120 -660" fill="none" ${st(4)}/>` +
    `<rect x="-230" y="-700" width="460" height="110" rx="10" fill="${P.red}" ${st(7)}/>${text(0, -626, sg, { size: 56, color: '#fff' })}</g>`;
  return G(x, y, s, g);
}

/** storage crate / grab bag / first aid kit. kind: 'crate' | 'bag' | 'aid' | 'box'; label text; open 0..1 lid */
export function kit(x, y, { s = 1, kind = 'crate', label = '', open = 0, t = 0 } = {}) {
  let g = shadow(0, 0, 420, 0.4);
  if (kind === 'bag') {
    g += `<path d="M-150 0 Q-170 -300 -90 -360 H90 Q170 -300 150 0Z" fill="${P.khaki}" ${st(8)}/><path d="M-80 -360 Q0 -460 80 -360" fill="none" stroke="${INK}" stroke-width="16"/>` +
      `<rect x="-100" y="-220" width="200" height="130" rx="16" fill="${P.khakiDark}" ${st(6)}/><path d="M-150 -260 H150" ${st(6)}/>`;
  } else if (kind === 'aid') {
    g += `<rect x="-200" y="-260" width="400" height="260" rx="24" fill="#d8161d" ${st(8)}/><rect x="-60" y="-300" width="120" height="44" rx="14" fill="none" stroke="${INK}" stroke-width="12"/>` +
      `<path d="M-30 -200 h60 v50 h50 v60 h-50 v50 h-60 v-50 h-50 v-60 h50z" fill="#fff" ${st(5)}/>`;
  } else {
    const lid = cl(open) * 70, c = kind === 'box' ? '#d9b27a' : '#3d4a63';
    g += `<rect x="-220" y="-250" width="440" height="250" rx="12" fill="${c}" ${st(8)}/><path d="M-220 -170 H220" ${st(5)}/>` +
      `<g transform="rotate(${f1(-lid)} -230 -250)"><rect x="-236" y="-290" width="472" height="46" rx="10" fill="${kind === 'box' ? '#c49a62' : '#2b3550'}" ${st(8)}/></g>`;
    if (open > 0) g += `<rect x="-160" y="-330" width="80" height="90" rx="8" fill="${P.red}" ${st(5)}/><rect x="-60" y="-350" width="70" height="110" rx="8" fill="${P.water}" ${st(5)}/><rect x="30" y="-320" width="110" height="80" rx="8" fill="${P.gold}" ${st(5)}/>`;
  }
  if (label) g += text(0, kind === 'aid' ? 50 : -80, label, { size: 46, color: kind === 'aid' ? INK : '#fff' });
  return G(x, y, s, g);
}

/** camping stove with a pan; lit: blue flame, steam */
export function stove(x, y, { s = 1, lit = 1, t = 0 } = {}) {
  let g = shadow(0, 0, 360, 0.4);
  g += `<rect x="-150" y="-90" width="300" height="90" rx="14" fill="#9aa3b2" ${st(7)}/><path d="M-110 -90 L-130 -150 M110 -90 L130 -150 M0 -90 V-150" ${st(7)}/>`;
  if (lit) g += [-40, 0, 40].map((fx, i) => `<path d="M${fx} -100 q-14 -${f1(30 * flick(t, i))} 0 -${f1(48 * flick(t, i))} q14 ${f1(18 * flick(t, i + 1))} 0 ${f1(48 * flick(t, i))}z" fill="#4fa3ff" ${st(3)}/>`).join('');
  g += `<path d="M-160 -150 H160 L140 -260 H-140Z" fill="#3d4a63" ${st(8)}/><path d="M160 -220 H300" stroke="${INK}" stroke-width="16" stroke-linecap="round"/>`;
  if (lit) g += [0, 1, 2].map((i) => { const u = (t * 0.7 + i / 3) % 1; return `<path d="M${-60 + i * 60} ${f1(-280 - u * 140)} q-20 -30 0 -60 q20 -30 0 -60" fill="none" stroke="#c9ced6" stroke-width="8" stroke-linecap="round" opacity="${f1(1 - u)}"/>`; }).join('');
  return G(x, y, s, g);
}

/** wood burner / open fire in a grate; lit 0..1 */
export function fire(x, y, { s = 1, lit = 1, t = 0, burner = true } = {}) {
  let g = shadow(0, 0, 460, 0.4);
  if (burner) g += `<rect x="-200" y="-380" width="400" height="360" rx="20" fill="#2b2f38" ${st(8)}/><rect x="-40" y="-560" width="80" height="190" fill="#2b2f38" ${st(7)}/>` +
    `<rect x="-150" y="-320" width="300" height="230" rx="14" fill="${lit ? '#4a2a1a' : '#3d4a63'}" ${st(6)}/><path d="M-170 -20 L-180 0 M170 -20 L180 0" ${st(8)}/>`;
  if (lit > 0) {
    g += glow(0, -200, 300 * lit, 0.6 * lit, P.flame);
    g += [-60, 0, 60].map((fx, i) => { const h = (90 + i % 2 * 40) * flick(t, i) * lit; return `<path d="M${fx - 40} -110 Q${fx - 50} ${f1(-110 - h * 0.6)} ${fx} ${f1(-110 - h)} Q${fx + 50} ${f1(-110 - h * 0.6)} ${fx + 40} -110Z" fill="${P.flame}" ${st(4)}/>` +
      `<path d="M${fx - 18} -112 Q${fx} ${f1(-112 - h * 0.6)} ${fx + 18} -112Z" fill="${P.flameCore}"/>`; }).join('');
  }
  g += `<path d="M-120 -96 L120 -120 M-120 -120 L120 -96" stroke="#7a4a2c" stroke-width="26" stroke-linecap="round"/>`;
  return G(x, y, s, g);
}

/** thermometer; temp text and level 0..1 (cold = blue under 0.3) */
export function thermometer(x, y, { s = 1, level = 0.2, temp = '-5°C', k = 1 } = {}) {
  const c = level < 0.3 ? P.blue : level > 0.7 ? P.red : P.gold, h = 380 * cl(level);
  const g = `<rect x="-40" y="-520" width="80" height="460" rx="40" fill="#fff" ${st(8)}/><circle cx="0" cy="-60" r="70" fill="${c}" ${st(8)}/>` +
    `<rect x="-18" y="${f1(-80 - h)}" width="36" height="${f1(h + 20)}" fill="${c}"/>` + [0, 1, 2, 3, 4].map((i) => `<path d="M40 ${-460 + i * 80} h22" ${st(5)}/>`).join('') +
    text(150, -300, temp, { size: 84, color: c, anchor: 'start' });
  return pop(G(x, y, s, g), k, x, y - 200);
}

/** snow falling over the screen area (w x h from the top-left), and an optional drift on the ground */
export function snowfall(t, { w = 1920, h = 1080, n = 60, drift = 0 } = {}) {
  let g = '';
  for (let i = 0; i < n; i++) {
    const sx = ((i * 137.5) % w + Math.sin(t + i) * 30), sy = ((i * 89.3 + t * (60 + (i % 5) * 18)) % h);
    g += `<circle cx="${f1(sx)}" cy="${f1(sy)}" r="${4 + (i % 4) * 2}" fill="#fff" stroke="#c9ced6" stroke-width="2"/>`;
  }
  if (drift > 0) g += `<path d="M0 ${h} V${f1(h - 60 * drift)} Q${w / 4} ${f1(h - 110 * drift)} ${w / 2} ${f1(h - 70 * drift)} T${w} ${f1(h - 80 * drift)} V${h}Z" fill="#fff" ${st(5)}/>`;
  return g;
}

/** rain over an area; storm adds slant */
export function rain(t, { x = 0, y = 0, w = 1920, h = 1080, n = 70, slant = 0.25 } = {}) {
  let g = '';
  for (let i = 0; i < n; i++) {
    const rx = x + ((i * 97.3) % w), ry = y + ((i * 53.1 + t * 900) % h);
    g += `<path d="M${f1(rx)} ${f1(ry)} l${f1(-30 * slant)} 40" stroke="${P.water}" stroke-width="5" stroke-linecap="round" opacity=".7"/>`;
  }
  return g;
}

/** veg plot: rows of crops growing (grow 0..1). kind: potato | carrot | cabbage | bean | onion | kale */
export function crops(x, y, { s = 1, kind = 'potato', grow = 1, rows = 3, label = '' } = {}) {
  let g = `<path d="M-460 0 Q-470 -40 -420 -60 H420 Q470 -40 460 0Z" fill="${P.soil}" ${st(7)}/>`;
  const k = cl(grow);
  for (let r = 0; r < rows; r++) for (let i = 0; i < 6; i++) {
    const cx = -360 + i * 144 + (r % 2) * 30, cy = -40 - r * 6, h = 40 + 110 * k;
    if (k <= 0.02) continue;
    if (kind === 'cabbage' || kind === 'kale') g += `<circle cx="${cx}" cy="${f1(cy - h * 0.45)}" r="${f1(h * 0.5)}" fill="${kind === 'kale' ? '#2b7f37' : '#8fd18a'}" ${st(6)}/><path d="M${cx} ${f1(cy - h * 0.9)} V${cy}" stroke="#2b7f37" stroke-width="5"/>`;
    else if (kind === 'bean') g += `<path d="M${cx} ${cy} V${f1(cy - h * 1.6)}" stroke="#7a4a2c" stroke-width="6"/>` + [0.4, 0.8, 1.2].map((q) => `<ellipse cx="${cx + 18}" cy="${f1(cy - h * q)}" rx="18" ry="10" fill="${P.green}" ${st(4)}/>`).join('');
    else g += [-1, 0, 1].map((a) => `<path d="M${cx} ${cy} Q${cx + a * 30} ${f1(cy - h * 0.6)} ${cx + a * 46} ${f1(cy - h)}" fill="none" stroke="${P.green}" stroke-width="10" stroke-linecap="round"/>`).join('') +
      (kind === 'carrot' ? `<path d="M${cx - 16} ${cy - 4} L${cx} ${cy + 40} L${cx + 16} ${cy - 4}Z" fill="#ff8a1c" ${st(4)}/>` : kind === 'potato' ? `<ellipse cx="${cx + 30}" cy="${cy + 10}" rx="24" ry="16" fill="#d9b27a" ${st(4)}/>` : '');
  }
  if (label) g += text(0, 70, label, { size: 50 });
  return G(x, y, s, g);
}

// ---------- places and warnings ----------
/** UK road sign (red-ringed circle or red triangle) with a short word or symbol */
export function roadSign(x, y, { s = 1, kind = 'triangle', word = '!', k = 1, t = 0 } = {}) {
  const sw = Math.sin(t * 2) * 1.5;
  let face = kind === 'circle'
    ? `<circle cx="0" cy="-460" r="130" fill="#fff" stroke="${P.red}" stroke-width="30"/><circle cx="0" cy="-460" r="146" fill="none" ${st(6)}/>`
    : `<path d="M0 -620 L160 -340 H-160Z" fill="#fff" stroke="${P.red}" stroke-width="28" stroke-linejoin="round"/><path d="M0 -650 L184 -326 H-184Z" fill="none" ${st(6)}/>`;
  face += text(0, kind === 'circle' ? -432 : -380, word, { size: word.length > 2 ? 54 : 110 });
  const g = shadow(0, 0, 160, 0.4) + `<rect x="-12" y="-340" width="24" height="340" fill="#9aa3b2" ${st(6)}/><g transform="rotate(${f1(sw)} 0 -340)">${face}</g>`;
  return pop(G(x, y, s, g), k, x, y - 300);
}

/** air-raid / emergency siren on a pole; on: sound arcs */
export function siren(x, y, { s = 1, on = 1, t = 0 } = {}) {
  let g = shadow(0, 0, 140, 0.4) + `<rect x="-14" y="-520" width="28" height="520" fill="#9aa3b2" ${st(6)}/>` +
    `<path d="M-30 -560 L-130 -620 V-500 L-30 -560Z M30 -560 L130 -620 V-500 L30 -560Z" fill="#c9ced6" ${st(7)}/><circle cx="0" cy="-560" r="44" fill="${P.red}" ${st(7)}/>`;
  if (on > 0) g += [0, 1, 2].map((i) => { const u = (t * 1.2 + i / 3) % 1, r = 150 + u * 160; return [-1, 1].map((d) => `<path d="M${d * r} -660 Q${d * (r + 40)} -560 ${d * r} -460" fill="none" stroke="${P.red}" stroke-width="9" stroke-linecap="round" opacity="${f1(on * (1 - u))}"/>`).join(''); }).join('');
  return G(x, y, s, g);
}

/** radiation / hazard warning disc */
export function hazard(x, y, { r = 150, k = 1, t = 0, kind = 'radiation' } = {}) {
  let g = `<circle r="${r}" fill="${P.gold}" ${st(9)} filter="url(#mdSoft)"/>`;
  if (kind === 'radiation') {
    g += [0, 120, 240].map((a) => `<path d="M0 0 L${f1(r * 0.78 * Math.cos((a - 30) * Math.PI / 180))} ${f1(r * 0.78 * Math.sin((a - 30) * Math.PI / 180))} A${f1(r * 0.78)} ${f1(r * 0.78)} 0 0 1 ${f1(r * 0.78 * Math.cos((a + 30) * Math.PI / 180))} ${f1(r * 0.78 * Math.sin((a + 30) * Math.PI / 180))}Z" fill="${INK}" transform="rotate(${f1(t * 20)})"/>`).join('') +
      `<circle r="${f1(r * 0.22)}" fill="${P.gold}" stroke="${INK}" stroke-width="${f1(r * 0.06)}"/>`;
  } else g += text(0, r * 0.32, '!', { size: r * 1.1 });
  return pop(`<g transform="translate(${f1(x)} ${f1(y)})">${g}</g>`, k, x, y);
}

/** mushroom cloud far away on the horizon (k 0..1 grows it) */
export function blastCloud(x, y, { s = 1, k = 1, t = 0 } = {}) {
  const u = out3(cl(k)), h = 520 * u;
  const g = glow(0, -40, 260 * u, 0.8, P.flame) +
    `<path d="M-40 0 Q-50 ${f1(-h * 0.5)} -30 ${f1(-h)} H30 Q50 ${f1(-h * 0.5)} 40 0Z" fill="#c9ced6" ${st(7)}/>` +
    `<path d="M${f1(-220 * u)} ${f1(-h + 20)} Q${f1(-260 * u)} ${f1(-h - 160 * u)} 0 ${f1(-h - 200 * u)} Q${f1(260 * u)} ${f1(-h - 160 * u)} ${f1(220 * u)} ${f1(-h + 20)} Q0 ${f1(-h + 70)} ${f1(-220 * u)} ${f1(-h + 20)}Z" fill="#e9ecf1" ${st(7)}/>` +
    `<path d="M${f1(-120 * u)} ${f1(-h - 40)} q60 -60 120 -20 q60 -60 110 10" fill="none" stroke="#c9ced6" stroke-width="8" stroke-linecap="round"/>`;
  return G(x, y, s, g);
}

/** a road out of town with a queue of cars (n) and a jam; the 'leaving the city' picture */
export function jam(x, y, { s = 1, n = 6, t = 0, move = 0 } = {}) {
  const cols = [P.blue, P.red, P.gold, P.green, '#9aa3b2', '#f08a7a'];
  let g = `<path d="M-900 0 H900 V-120 H-900Z" fill="#6b7385" ${st(6)}/><path d="M-880 -60 H880" stroke="#fff" stroke-width="8" stroke-dasharray="60 50"/>`;
  for (let i = 0; i < n; i++) {
    const cx = -760 + i * 280 + ((t * move * 40) % 280), c = cols[i % 6];
    g += `<g transform="translate(${f1(cx)} -60)"><path d="M-110 0 V-60 Q-100 -80 -70 -84 L-40 -130 H50 L90 -84 Q110 -80 112 -60 V0Z" fill="${c}" ${st(6)}/>` +
      `<path d="M-34 -120 H40 L66 -84 H-60Z" fill="#a9d6f5" ${st(4)}/><circle cx="-62" cy="0" r="24" fill="#2b2f38" ${st(5)}/><circle cx="62" cy="0" r="24" fill="#2b2f38" ${st(5)}/>` +
      `<circle cx="104" cy="-50" r="9" fill="${P.red}"/></g>`;
  }
  return G(x, y, s, g);
}

/** simple UK outline (Great Britain + Northern Ireland, stylised) filled; pins: [[u, v, label, hot]] in 0..1 of its box */
export function ukMap(x, y, { s = 1, k = 1, fill = P.blueSoft, pins = [], t = 0 } = {}) {
  const gb = 'M150 0 L196 22 L184 74 L222 92 L206 150 L240 196 L232 250 L268 300 L300 372 L332 420 L310 470 L360 520 L340 570 L250 590 L190 600 L120 640 L60 650 L96 600 L150 560 L120 520 L170 470 L150 430 L110 410 L130 360 L110 300 L130 250 L100 200 L120 150 L90 110 L120 60Z';
  const ni = 'M0 300 L60 280 L90 310 L76 360 L20 370 L-6 340Z';
  let g = `<path d="${gb}" fill="${fill}" ${st(7)} filter="url(#mdSoft)"/><path d="${ni}" fill="${fill}" ${st(7)}/>`;
  for (const [u, v, label, hot] of pins) {
    const px = u * 360, py = v * 650, c = hot ? P.red : P.blue, b = hot ? 1 + 0.08 * Math.sin(t * 6) : 1;
    g += `<g transform="translate(${f1(px)} ${f1(py)}) scale(${f1(b)})"><path d="M0 0 Q-26 -36 -26 -54 A26 26 0 1 1 26 -54 Q26 -36 0 0Z" fill="${c}" ${st(5)}/><circle cy="-54" r="10" fill="#fff"/></g>` +
      (label ? text(px + 36, py - 40, label, { size: 34, anchor: 'start', outline: 8 }) : '');
  }
  return pop(G(x - 180 * s, y - 325 * s, s, g), k, x, y);
}

/** day counter: 'DAY 3' style tile that flips/updates; value can be any text */
export function dayCounter(x, y, value = 'DAY 1', { k = 1, size = 110, c = INK, sub = '' } = {}) {
  const w = value.length * size * 0.62 + 90;
  const g = `<rect x="${-w / 2}" y="${-size * 0.95}" width="${w}" height="${size * 1.3}" rx="18" fill="#fff" ${st(8)} filter="url(#mdSoft)"/><rect x="${-w / 2}" y="${-size * 0.95}" width="${w}" height="26" rx="12" fill="${P.red}" ${st(6)}/>` +
    text(0, size * 0.24, value, { size, color: c }) + (sub ? text(0, size * 0.85, sub, { size: size * 0.32, color: P.mute }) : '');
  return pop(`<g transform="translate(${f1(x)} ${f1(y)})">${g}</g>`, k, x, y);
}

/** blackout: darkens the screen except soft holes of light at [[x, y, r]]; dark 0..1. Put it LAST so it covers the scene. */
export function blackout(dark = 1, holes = [], { id = 'rBo' } = {}) {
  if (dark <= 0) return '';
  const m = holes.map(([hx, hy, hr]) => `<circle cx="${f1(hx)}" cy="${f1(hy)}" r="${f1(hr)}" fill="url(#${id}g)"/>`).join('');
  return `<defs><radialGradient id="${id}g"><stop offset="0" stop-color="#000"/><stop offset=".55" stop-color="#000"/><stop offset="1" stop-color="#fff"/></radialGradient>` +
    `<mask id="${id}"><rect width="1920" height="1080" fill="#fff"/>${m}</mask></defs>` +
    `<rect width="1920" height="1080" fill="${P.night}" opacity="${f1(0.86 * cl(dark))}" mask="url(#${id})"/>`;
}
