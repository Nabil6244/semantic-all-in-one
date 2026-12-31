// What If Story people, drawn in code. Origin = the feet on the floor, up is negative, about 600 units tall.
// The face sits on a ball: every feature has a place (lon, lat) on it, so a head can turn (yaw) and nod (pitch) like a 3D one.
// yaw: 0 = to the viewer, 1.57 = right profile, 3.14 = back of the head. light: -1 = from the left, 1 = from the right.
export const INK = '#231a4d';
export const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), lerp = (a, b, k) => a + (b - a) * k;
let c; export const use = (ctx) => { c = ctx; };
const hex = (h) => { const n = parseInt(h.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; };
export const tint = (h, k, to = k < 1 ? [38, 24, 92] : [255, 246, 220]) => { const a = k < 1 ? 1 - k : k - 1, v = hex(h); return `rgb(${v.map((x, i) => Math.round(lerp(x, to[i], a))).join()})`; };
export const line = (w = 8, s = INK) => { c.strokeStyle = s; c.lineWidth = w; c.lineJoin = c.lineCap = 'round'; c.stroke(); };
export const fill = (f, w = 8) => { c.fillStyle = f; c.fill(); if (w) line(w); };
export const at = (x, y, s, fn, rot = 0, sx = 1) => { c.save(); c.translate(x, y); c.rotate(rot); c.scale(s * sx, s); fn(); c.restore(); };
const box = (x, y, w, h, r) => { c.beginPath(); c.roundRect(x, y, w, h, r); };
const SOFT = 'rgba(44,28,110,.20)', LITE = 'rgba(255,250,225,.30)';

export const PEOPLE = {
  you: { skin: '#7cc4f2', hair: 'tuft', hc: '#2b2560', top: '#e2473f', wear: 'hoodie', legs: '#35406f', shoes: '#ffffff', brow: '#231a4d' },
  grandpa: { skin: '#c8b4ec', hair: 'sides', hc: '#e9ecef', cap: '#6b5a48', top: '#d99a2b', wear: 'cardigan', shirt: '#f3efe2', legs: '#5b5470', shoes: '#6a4030', brow: '#dfe3e8', moustache: 1, glasses: 1, big: 1.08 },
};
// lid = how open the eyes are (0..1), brow = [inner height, outer height], m = mouth
export const FACE = {
  calm: { lid: 0.52, brow: [0, 0], m: 'flat' }, smug: { lid: 0.45, brow: [-3, 9], m: 'smirk', one: 1 }, plan: { lid: 0.4, brow: [-9, 6], m: 'smirk' }, happy: { lid: 0.85, brow: [8, 6], m: 'smile' },
  shock: { lid: 1.12, brow: [22, 16], m: 'gasp', pupil: 0.55 }, scared: { lid: 1.08, brow: [22, 2], m: 'wobble', pupil: 0.6, sweat: 1 }, angry: { lid: 0.55, brow: [-14, 10], m: 'grit' }, sad: { lid: 0.6, brow: [12, -8], m: 'frown' },
  laugh: { lid: 0, brow: [10, 8], m: 'laugh' }, tired: { lid: 0.25, brow: [2, -5], m: 'flat' }, wonder: { lid: 0.95, brow: [14, 10], m: 'o' },
};

const R = 118;
export function head(p, o = {}) {
  const y0 = o.yaw || 0, yaw = Math.cos(y0) < -0.2 ? y0 : clamp(y0, -0.78, 0.78), pit = o.pitch || 0, f = { ...FACE[o.feel || 'calm'] }, L = o.light ?? 1, t = o.t || 0, look = o.look || [0, 0];
  const P = (lon, lat, r = R) => { const la = lat + pit; return [r * Math.cos(la) * Math.sin(lon + yaw), -r * Math.sin(la), Math.cos(la) * Math.cos(lon + yaw)]; };
  const side = (lon) => { const q = P(lon, 0); return q[2] > 0.02; };
  const hc = p.hc || INK;
  // things behind the ball
  if (p.hair === 'bun') { const b = P(3.14, 0.9, R * 1.22); c.beginPath(); c.arc(b[0], b[1], 44, 0, 7); fill(hc); }
  const g = c.createRadialGradient(L * 42, -48, 14, -L * 8, 6, R * 1.12); g.addColorStop(0, tint(p.skin, 1.34)); g.addColorStop(0.42, p.skin); g.addColorStop(0.84, tint(p.skin, 0.88)); g.addColorStop(1, tint(p.skin, 0.72));
  c.beginPath(); c.arc(0, 0, R, 0, 7); c.fillStyle = g; c.fill();
  c.save(); c.beginPath(); c.arc(0, 0, R, 0, 7); c.clip();
  if (p.hair === 'sides') for (const s of [-1, 1]) { c.beginPath(); let on = false; for (let i = 0; i <= 18; i++) { const a = i / 18 * 6.283, q = P(s * (1.55 + 0.27 * Math.cos(a)), 0.16 + 0.34 * Math.sin(a)); if (q[2] < -0.05 && Math.abs(yaw) < 1.2 && Math.abs(q[0]) < R * 0.9) continue; on ? c.lineTo(q[0], q[1]) : c.moveTo(q[0], q[1]); on = true; } if (on) { c.closePath(); fill(hc, 7); } }
  if (Math.cos(yaw) < 0.2 && p.hair === 'sides') { c.beginPath(); c.ellipse(0, -30, 116, 52, 0, 0, 7); fill(hc, 7); }
  // cheeks
  for (const s of [-1, 1]) { const q = P(s * 0.68, -0.27); if (q[2] > 0.1) { c.beginPath(); c.ellipse(q[0], q[1], 19 * q[2], 11, 0, 0, 7); c.fillStyle = 'rgba(240,96,120,.30)'; c.fill(); } }
  // eyes: a white ball with a heavy flat lid and a big dark pupil
  const eye = Math.min(o.blink ?? 1, 1);
  for (const s of [-1, 1]) {
    const q = P(s * 0.40, 0.03); if (q[2] < 0.12) continue;
    const w = 32 * Math.pow(q[2], 0.8), h = 40 * (f.lid > 1 ? f.lid : 1), op = f.lid * eye, x = q[0], y = q[1];
    if (op < 0.1) { c.beginPath(); c.moveTo(x - w * 0.85, y + 6); c.quadraticCurveTo(x, y + (f.m === 'laugh' || f.m === 'smile' ? -24 : 20), x + w * 0.85, y + 6); line(9); }
    else {
      const top = y - h + (1 - Math.min(1, op)) * h * 1.7;
      c.save(); c.beginPath(); c.rect(x - 80, top, 160, 200); c.clip(); c.beginPath(); c.ellipse(x, y, w, h, 0, 0, 7); c.fillStyle = '#fff'; c.fill(); c.save(); c.clip();
      const px = x + clamp(look[0] + Math.sin(yaw) * 0.35, -1, 1) * w * 0.38, py = Math.max(y + look[1] * 14, top + 14), pr = f.pupil || 1; c.beginPath(); c.ellipse(px, py, w * 0.56 * pr, h * 0.62 * pr, 0, 0, 7); c.fillStyle = INK; c.fill();
      c.beginPath(); c.arc(px + 6 * L, py - 9 * pr, 6.5 * Math.sqrt(pr), 0, 7); c.fillStyle = '#fff'; c.fill(); c.fillStyle = 'rgba(44,28,110,.22)'; c.fillRect(x - 60, top, 120, 9); c.restore();
      c.beginPath(); c.ellipse(x, y, w, h, 0, 0, 7); line(6.5); c.restore();
      if (op < 0.98) { const k = Math.sqrt(Math.max(0, 1 - ((top - y) / h) ** 2)) * w + 5; c.beginPath(); c.moveTo(x - k, top); c.lineTo(x + k, top); line(10); }
    }
    const b = P(s * 0.42, 0.52), up = f.brow, bw = 31 * Math.pow(q[2], 0.7), lift = (f.one && s > 0 ? 14 : 0) + (f.lid > 1 ? 6 : 0), old = p.brow !== INK;
    c.beginPath(); c.moveTo(b[0] - s * bw, b[1] - up[0] - lift + 6); c.quadraticCurveTo(b[0], b[1] - (up[0] + up[1]) / 2 - lift - 5, b[0] + s * bw, b[1] - up[1] - lift + 6); if (old) line(old ? 21 : 13); line(old ? 11 : 13, p.brow);
  }
  // mouth
  const m = P(0.02, -0.46), mw = Math.pow(Math.max(0, m[2]), 0.7);
  if (m[2] > 0.1) at(m[0], m[1] + (p.moustache ? 13 : 0), 1, () => {
    const tk = o.talk || 0; c.beginPath();
    if (tk > 0.05) { c.moveTo(-19, -3); c.quadraticCurveTo(0, -9, 19, -3); c.quadraticCurveTo(15, 10 + 24 * tk, 0, 10 + 24 * tk); c.quadraticCurveTo(-15, 10 + 24 * tk, -19, -3); fill('#6d1f3a', 6); if (tk > 0.4) { c.save(); c.clip(); c.beginPath(); c.ellipse(0, 8 + 26 * tk, 14, 10, 0, 0, 7); c.fillStyle = '#ee7f8c'; c.fill(); c.restore(); } }
    else if (f.m === 'flat') { c.moveTo(-13, 0); c.lineTo(13, 0); line(8); } else if (f.m === 'smirk') { c.moveTo(-17, 3); c.quadraticCurveTo(8, 13, 25, -9); line(8); }
    else if (f.m === 'smile') { c.moveTo(-26, -5); c.quadraticCurveTo(0, 25, 26, -5); line(8); } else if (f.m === 'frown') { c.moveTo(-20, 9); c.quadraticCurveTo(0, -12, 20, 9); line(8); }
    else if (f.m === 'o') { c.ellipse(0, 3, 9, 12, 0, 0, 7); fill('#6d1f3a', 6); } else if (f.m === 'gasp') { c.ellipse(0, 10, 19, 28, 0, 0, 7); fill('#6d1f3a', 7); c.save(); c.clip(); c.beginPath(); c.ellipse(0, 33, 15, 12, 0, 0, 7); c.fillStyle = '#ee7f8c'; c.fill(); c.restore(); }
    else if (f.m === 'wobble') { c.moveTo(-26, 0); for (let i = 1; i < 14; i++) c.lineTo(-26 + i * 4, Math.sin(i * 1.3 + t * 18) * 6); line(8); }
    else if (f.m === 'laugh') { c.moveTo(-34, -10); c.lineTo(34, -10); c.quadraticCurveTo(28, 36, 0, 36); c.quadraticCurveTo(-28, 36, -34, -10); c.closePath(); fill('#6d1f3a', 7); c.save(); c.clip(); c.fillStyle = '#fff'; c.fillRect(-40, -12, 80, 13); c.restore(); }
    else { box(-27, -10, 54, 23, 10); fill('#fff', 6); c.beginPath(); for (const x of [-9, 9]) { c.moveTo(x, -9); c.lineTo(x, 12); } line(4); }
  }, 0, Math.max(0.35, mw));
  if (p.moustache && m[2] > 0) { const q = P(0, -0.3); at(q[0], q[1], 1, () => { c.beginPath(); c.moveTo(0, -14); c.bezierCurveTo(24, -34, 62, -20, 74, 22); c.bezierCurveTo(50, 20, 24, 34, 0, 12); c.bezierCurveTo(-24, 34, -50, 20, -74, 22); c.bezierCurveTo(-62, -20, -24, -34, 0, -14); fill(p.hc, 7); c.beginPath(); c.moveTo(0, -10); c.lineTo(0, 4); line(4); }, 0, Math.max(0.4, mw)); }
  c.restore();
  if (p.glasses) { const ps = [-1, 1].map((s) => P(s * 0.4, 0.03)); c.beginPath(); for (const q of ps) if (q[2] > 0.12) { c.moveTo(q[0] + 41 * q[2], q[1]); c.ellipse(q[0], q[1], 41 * Math.pow(q[2], 0.8), 45, 0, 0, 7); } const n = P(0, 0.06); if (n[2] > 0.1) { c.moveTo(n[0] - 7, n[1]); c.lineTo(n[0] + 7, n[1]); } line(12); line(5, '#c88a3a'); }
  c.beginPath(); c.arc(0, 0, R, 0, 7); line(9);
  if (p.hair === 'tuft') { const b = P(0, 1.42, R * 0.97); at(b[0] * 0.6, -R + 10, 1, () => { c.beginPath(); c.moveTo(-46, 10); c.bezierCurveTo(-62, -30, -84, -34, -96, -34); c.bezierCurveTo(-66, -62, -34, -56, -20, -38); c.bezierCurveTo(-16, -72, 18, -92, 52, -88); c.bezierCurveTo(30, -66, 34, -52, 38, -42); c.bezierCurveTo(58, -52, 76, -46, 84, -34); c.bezierCurveTo(62, -28, 54, -8, 48, 10); c.quadraticCurveTo(0, -8, -46, 10); fill(hc, 8); c.beginPath(); c.moveTo(-14, -34); c.quadraticCurveTo(0, -58, 24, -72); line(6, tint(hc, 1.3)); }, 0, Math.cos(yaw) < 0 ? -1 : 1); }
  if (p.cap) { const s = Math.sin(yaw), k = Math.cos(yaw); c.beginPath(); c.moveTo(-R + 2, -62); c.bezierCurveTo(-R - 20, -122, -60, -160, 0, -158); c.bezierCurveTo(60, -160, R + 20, -122, R - 2, -62); c.quadraticCurveTo(0, -94, -R + 2, -62); fill(p.cap, 8); c.save(); c.clip(); c.beginPath(); c.ellipse(-L * 74, -90, 74, 90, 0, 0, 7); c.fillStyle = SOFT; c.fill(); c.restore(); if (k > -0.2) { c.beginPath(); const x = s * 66; c.moveTo(x - 84, -74); c.quadraticCurveTo(x, -122, x + 84, -74); c.quadraticCurveTo(x + s * 40, -50, x - 84, -74); fill(tint(p.cap, 0.75), 8); } c.beginPath(); c.arc(0, -158, 9, 0, 7); fill(p.cap, 6); }
  if (f.sweat) at(R * 0.72 * (yaw > 0 ? -1 : 1), -56 + ((t * 0.8) % 1) * 60, 1, () => { c.beginPath(); c.moveTo(0, -24); c.quadraticCurveTo(22, 12, 0, 17); c.quadraticCurveTo(-22, 12, 0, -24); fill('#d8f3ff', 5); });
}

// a hand at 0,0 pointing along +x. kind: open, fist, grip (fingers curl round something at the palm), point, flat
export function hand(skin, kind = 'open', flip = 1) {
  const F = { open: [[-0.62, 50, 22], [-0.2, 60, 8], [0.18, 57, -6], [0.55, 45, -20]], flat: [[-0.14, 50, -16], [-0.04, 56, -5], [0.05, 55, 7], [0.14, 48, 18]], point: [[-0.05, 64, -14]], fist: [], grip: [] }[kind] || [];
  c.save(); c.scale(1, flip);
  const finger = (a, l, y, w, s) => { c.beginPath(); c.moveTo(14, y * -1); c.lineTo(14 + Math.cos(a) * l, -y + Math.sin(a) * l); c.lineCap = 'round'; c.lineWidth = w; c.strokeStyle = s; c.stroke(); };
  const thumb = kind === 'open' ? [6, -14, 20, -48] : kind === 'flat' ? [2, -14, 24, -38] : [10, -16, 34, -28];
  const T = (w, s) => { c.beginPath(); c.moveTo(thumb[0], thumb[1]); c.lineTo(thumb[2], thumb[3]); c.lineWidth = w; c.strokeStyle = s; c.lineCap = 'round'; c.stroke(); };
  for (const [a, l, y] of F) finger(a, l, y, 27, INK); T(29, INK); c.beginPath(); c.ellipse(14, 0, 31, 30, 0, 0, 7); c.fillStyle = INK; c.fill();
  for (const [a, l, y] of F) finger(a, l, y, 15, skin); T(17, skin); c.beginPath(); c.ellipse(14, 0, 25, 24, 0, 0, 7); c.fillStyle = skin; c.fill();
  c.save(); c.beginPath(); c.ellipse(14, 0, 25, 24, 0, 0, 7); c.clip(); c.beginPath(); c.ellipse(8, 20, 32, 16, 0, 0, 7); c.fillStyle = SOFT; c.fill(); c.restore();
  if (kind === 'fist' || kind === 'point' || kind === 'grip') for (const [i, y] of (kind === 'point' ? [4, 16] : [-13, 0, 13]).entries()) { box(20, y - 8, 27, 16, 8); fill(skin, 5.5); }
  else { c.beginPath(); c.moveTo(4, 8); c.quadraticCurveTo(16, 14, 26, 6); line(3.5, 'rgba(44,28,110,.5)'); }
  c.restore();
}

// one arm or leg: two bones as a soft tube with outline, shade and highlight; gives back the end and its angle
export function tube(ax, ay, bx, by, l1, l2, bend, w, col, L = 1) {
  let dx = bx - ax, dy = by - ay, d = Math.hypot(dx, dy) || 1; const m = l1 + l2 - 2; if (d > m) { bx = ax + dx * m / d; by = ay + dy * m / d; dx = bx - ax; dy = by - ay; d = m; }
  const a = Math.acos(clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1)) * bend + Math.atan2(dy, dx), ex = ax + Math.cos(a) * l1, ey = ay + Math.sin(a) * l1;
  const q = (ox = 0, oy = 0) => { c.beginPath(); c.moveTo(ax + ox, ay + oy); c.lineTo(lerp(ax, ex, 0.62) + ox, lerp(ay, ey, 0.62) + oy); c.quadraticCurveTo(ex + ox, ey + oy, lerp(bx, ex, 0.62) + ox, lerp(by, ey, 0.62) + oy); c.lineTo(bx + ox, by + oy); };
  q(); line(w + 16); q(); line(w, col); q(-L * w * 0.27, w * 0.12); line(w * 0.42, tint(col, 0.86)); q(L * w * 0.24, -w * 0.16); line(w * 0.16, tint(col, 1.18));
  return [bx, by, Math.atan2(by - ey, bx - ex)];
}

export function floorShadow(w = 150, L = 1, a = 0.34) { c.save(); c.filter = 'blur(9px)'; c.beginPath(); c.ellipse(-L * w * 0.42, 6, w, w * 0.17, 0, 0, 7); c.fillStyle = `rgba(30,18,80,${a})`; c.fill(); c.restore(); }

// o: yaw, pitch, feel, look, talk, tilt, lean, l:[x,y,kind], r:[x,y,kind] hands from the chest middle, near ('l'|'r'|'both' drawn over the body),
// held(fn) drawn in the right hand, both(fn) between the hands, legs: stand|walk|sit|none, t
export function person(id, o = {}) {
  const p = PEOPLE[id], L = o.light ?? 1, yaw = o.yaw || 0, s = Math.sin(yaw), k = Math.cos(yaw), bk = k < -0.2, t = o.t || 0, br = Math.sin(t * 2.6) * 1.5, wd = lerp(0.74, 1, Math.abs(k)), legs = o.legs || 'stand';
  c.save(); if (p.big) c.scale(p.big, p.big);
  if (legs === 'stand' || legs === 'walk') floorShadow(150, L);
  const hipY = -168, foot = (x, y, d) => at(x, y, 1, () => { c.beginPath(); c.moveTo(-24, -26); c.lineTo(20, -26); c.bezierCurveTo(44, -24, 58, -14, 58, 2); c.lineTo(-28, 2); c.quadraticCurveTo(-34, -14, -24, -26); fill(p.shoes, 7); c.beginPath(); c.moveTo(-26, -5); c.lineTo(56, -5); line(4); }, 0, d);
  const dir = Math.abs(s) > 0.3 ? Math.sign(s) : 0;
  if (legs === 'stand') for (const q of [-1, 1]) { const x = q * 38 * wd; tube(x * 0.9, hipY, x + q * 6, -32, 72, 68, q * 0.3, 46, p.legs, L); foot(x + q * 4, 0, dir || q); }
  if (legs === 'walk') for (const q of [-1, 1]) { const a = t * 8 + (q > 0 ? Math.PI : 0), x = Math.sin(a) * 74 * (dir || 1), y = -Math.max(0, Math.cos(a)) * 34; tube(q * 12, hipY, x, -32 + y, 76, 72, -(dir || 1), 46, p.legs, L); foot(x, y, dir || 1); }
  c.translate(0, hipY); if (o.lean) c.rotate(o.lean);
  const sh = -168, S = { l: [-78 * wd - s * 6, sh + 6], r: [78 * wd - s * 6, sh + 6] }, D = { l: [-112, 70, 'fist'], r: [112, 70, 'fist'] };
  const near = o.near || (Math.abs(s) > 0.5 ? (s > 0 ? 'l' : 'r') : 'none'), over = (a) => near === 'both' || near === a, ends = {};
  const arm = (a) => { const h = o[a] || D[a], q = a === 'l' ? -1 : 1, e = tube(S[a][0], S[a][1], h[0], h[1] + sh + 60, 82, 80, h[4] ?? (h[1] < -40 ? q : -q), 44, p.top, L); ends[a] = e;
    at(e[0], e[1], 1, () => { box(-6, -25, 20, 50, 9); fill(tint(p.top, 0.82), 7); }, e[2]); const drawHand = () => at(e[0] + Math.cos(e[2]) * 16, e[1] + Math.sin(e[2]) * 16, 1.06, () => hand(p.skin, h[2] || 'fist', h[3] ?? (q > 0 ? 1 : -1)), e[2]);
    if (o.hold && o.hold[a]) { if (h[2] === 'grip') { at(e[0] + Math.cos(e[2]) * 34, e[1] + Math.sin(e[2]) * 34, 1, o.hold[a]); drawHand(); } else { drawHand(); at(e[0] + Math.cos(e[2]) * 40, e[1] + Math.sin(e[2]) * 40, 1, o.hold[a]); } } else drawHand(); };
  for (const a of ['l', 'r']) if (!over(a)) arm(a);
  // torso
  const w0 = 80 * wd, w1 = 92 * wd, body = () => { c.beginPath(); c.moveTo(-w1, 22); c.bezierCurveTo(-w1 - 8, -60, -w0 - 6, -120, -w0 + 6, sh - 12); c.quadraticCurveTo(0, sh - 50, w0 - 6, sh - 12); c.bezierCurveTo(w0 + 6, -120, w1 + 8, -60, w1, 22); c.quadraticCurveTo(0, 38, -w1, 22); c.closePath(); };
  body(); fill(p.top, 0); c.save(); c.clip(); const cx = s * 46;
  if (p.wear === 'cardigan' && !bk) { c.beginPath(); c.moveTo(cx - 34 * wd, sh - 60); c.lineTo(cx + 34 * wd, sh - 60); c.lineTo(cx + 9, -34); c.lineTo(cx - 9, -34); c.closePath(); fill(p.shirt, 6); c.save(); c.clip(); c.beginPath(); for (let i = -4; i < 5; i++) { c.moveTo(cx + i * 13, sh - 60); c.lineTo(cx + i * 13, 0); } line(3, 'rgba(80,120,190,.55)'); c.beginPath(); for (let i = 0; i < 12; i++) { c.moveTo(-90, sh - 50 + i * 14); c.lineTo(90, sh - 50 + i * 14); } line(3, 'rgba(80,120,190,.4)'); c.restore(); c.beginPath(); c.moveTo(cx, -34); c.lineTo(cx, 40); line(6); for (const y of [-14, 12]) { c.beginPath(); c.arc(cx + 13, y, 6.5, 0, 7); fill('#7a4a1c', 4.5); } }
  c.beginPath(); c.ellipse(-L * w1 * 0.95, -60, w1 * 0.72, 180, 0, 0, 7); c.fillStyle = SOFT; c.fill(); c.beginPath(); c.ellipse(L * w1 * 0.62, -96, 13, 62, -L * 0.1, 0, 7); c.fillStyle = LITE; c.fill();
  c.beginPath(); c.ellipse(0, sh - 6, 92, 34, 0, 0, 7); c.fillStyle = 'rgba(44,28,110,.26)'; c.fill();
  if (p.wear === 'hoodie' && !bk) { box(cx * 0.8 - 52 * wd, -66, 104 * wd, 62, 22); fill(tint(p.top, 0.9), 6); }
  c.fillStyle = tint(p.top, 0.8); c.fillRect(-120, 8, 240, 40); c.beginPath(); c.moveTo(-120, 8); c.lineTo(120, 8); line(5); c.restore(); body(); line(9);
  if (p.wear === 'hoodie') { c.beginPath(); c.ellipse(-s * 14, sh - 10, 74 * wd, bk ? 46 : 32, 0, 0, 7); fill(tint(p.top, 0.86), 8); if (!bk) for (const q of [-1, 1]) { const x = cx * 0.9 + q * 21 * wd; c.beginPath(); c.moveTo(x, sh + 14); c.quadraticCurveTo(x + q * 6, sh + 40, x + q * 2, sh + 66 + br); line(13); line(6, '#ffffff'); } }
  at((o.lean || 0) * 30 + s * 6, sh - 112 + br, 1, () => head(p, { ...o, light: L }), o.tilt || 0);
  if (o.mid) { c.save(); c.setTransform(1, 0, 0, 1, 0, 0); o.mid(); c.restore(); }          // e.g. the table: over the body, under the hands
  if (o.both) { const e = [o.l, o.r]; at((e[0][0] + e[1][0]) / 2, (e[0][1] + e[1][1]) / 2 + sh + 60, 1, o.both); }
  for (const a of ['l', 'r']) if (over(a)) arm(a);
  c.restore();
}
// seen from straight above: hair or cap, shoulders, two arms. dir = where the person faces
export function fromAbove(id, o = {}) {
  const p = PEOPLE[id], L = o.light ?? 1; c.save(); c.rotate(o.dir || 0);
  c.save(); c.filter = 'blur(10px)'; c.beginPath(); c.ellipse(-26, 26, 118, 92, 0, 0, 7); c.fillStyle = 'rgba(30,18,80,.35)'; c.fill(); c.restore();
  for (const [a, q] of [['l', -1], ['r', 1]]) { const h = o[a] || [q * 74, -120, 'flat'], e = tube(q * 88, 6, h[0], h[1], 84, 80, q * -1 * (h[3] || 1), 46, p.top, L); at(e[0], e[1], 1, () => { box(-6, -25, 20, 50, 9); fill(tint(p.top, 0.82), 7); }, e[2]); at(e[0] + Math.cos(e[2]) * 16, e[1] + Math.sin(e[2]) * 16, 1.1, () => hand(p.skin, h[2] || 'flat', q), e[2]); }
  c.beginPath(); c.ellipse(0, 14, 116, 66, 0, 0, 7); fill(p.top, 9); c.beginPath(); c.ellipse(0, 34, 70, 44, 0, 0, 7); fill(tint(p.top, 0.84), 8);
  const g = c.createRadialGradient(L * 34, -40, 10, 0, 0, 125); g.addColorStop(0, tint(p.skin, 1.3)); g.addColorStop(0.5, p.skin); g.addColorStop(1, tint(p.skin, 0.8)); c.beginPath(); c.arc(0, 0, 108, 0, 7); c.fillStyle = g; c.fill(); line(9);
  if (p.cap) { c.beginPath(); c.ellipse(0, -64, 74, 60, 0, 3.14, 0); fill(tint(p.cap, 0.75), 8); c.beginPath(); c.arc(0, 8, 104, 0, 7); fill(p.cap, 8); for (let i = 0; i < 6; i++) { c.beginPath(); c.moveTo(0, 8); c.lineTo(Math.cos(i * 1.047 + 0.5) * 102, 8 + Math.sin(i * 1.047 + 0.5) * 102); line(4, tint(p.cap, 0.7)); } c.beginPath(); c.arc(0, 8, 11, 0, 7); fill(p.cap, 6); }
  else { c.beginPath(); c.moveTo(-44, 10); c.bezierCurveTo(-80, -10, -70, -44, -52, -58); c.bezierCurveTo(-40, -36, -26, -40, -20, -66); c.bezierCurveTo(4, -48, 20, -52, 40, -74); c.bezierCurveTo(44, -40, 66, -30, 70, 0); c.bezierCurveTo(50, 40, -20, 46, -44, 10); fill(p.hc, 8); }
  c.restore();
}
