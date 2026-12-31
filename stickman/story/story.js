// What If Story test: one 15 s story, drawn three ways. window.MODE = 'code' | 'flow' | 'hybrid'.
// renderAt(t) draws any moment on one canvas (a pure function of t). Shots are cut on the narrator's word times.
const W = 1920, H = 1080, MODE = window.MODE, INK = '#1b2338', FLOW = '/out/whatif_story/flow/';
const cv = document.createElement('canvas'); cv.width = W; cv.height = H; cv.style.display = 'block';
document.body.style.margin = 0; document.body.appendChild(cv);
const c = cv.getContext('2d');
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), lerp = (a, b, k) => a + (b - a) * k;
const ease = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
const out = (x) => 1 - Math.pow(1 - clamp(x), 3);
const back = (x) => { x = clamp(x); const s = 1.9; return 1 + (s + 1) * Math.pow(x - 1, 3) + s * Math.pow(x - 1, 2); };
const rnd = (i) => { const s = Math.sin(i * 127.1 + 11.7) * 43758.5453; return s - Math.floor(s); };
const IM = {};
const names = MODE === 'flow' ? [1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => 'shot_' + i)
  : MODE === 'hybrid' ? ['bg_road', 'bg_bus', 'bg_control', 'bg_base', 'obj_bus', 'obj_chips'] : [];
// a picture on plain white -> a cut-out: white reached from the border becomes clear, then the empty edge is trimmed
function cutout(im) {
  const k = document.createElement('canvas'); k.width = im.width; k.height = im.height; const x = k.getContext('2d'); x.drawImage(im, 0, 0);
  const d = x.getImageData(0, 0, k.width, k.height), p = d.data, w = k.width, h = k.height, seen = new Uint8Array(w * h), q = [];
  const near = (i) => p[i * 4] > 225 && p[i * 4 + 1] > 225 && p[i * 4 + 2] > 225;
  const add = (i) => { if (!seen[i] && near(i)) { seen[i] = 1; q.push(i); } };
  for (let i = 0; i < w; i++) { add(i); add((h - 1) * w + i); } for (let j = 0; j < h; j++) { add(j * w); add(j * w + w - 1); }
  while (q.length) { const i = q.pop(), a = i % w; if (a) add(i - 1); if (a < w - 1) add(i + 1); if (i >= w) add(i - w); if (i < w * (h - 1)) add(i + w); }
  let x0 = w, x1 = 0, y0 = h, y1 = 0;
  for (let i = 0; i < w * h; i++) { if (seen[i]) p[i * 4 + 3] = 0; else { const a = i % w, b = (i / w) | 0; if (a < x0) x0 = a; if (a > x1) x1 = a; if (b < y0) y0 = b; if (b > y1) y1 = b; } }
  x.putImageData(d, 0, 0);
  const o = document.createElement('canvas'); o.width = x1 - x0 + 1; o.height = y1 - y0 + 1; o.getContext('2d').drawImage(k, -x0, -y0); return o;
}
window.sceneReady = (async () => {
  const f = new FontFace('Story', 'url(/@fs' + window.FONT + ')'); await f.load(); document.fonts.add(f);
  await Promise.all(names.map((n) => new Promise((ok, bad) => { const im = new Image(); im.onload = () => { IM[n] = n.startsWith('obj_') ? cutout(im) : im; ok(); }; im.onerror = () => bad(new Error('missing ' + n)); im.src = FLOW + n + '.png'; })));
})();

// ---------------------------------------------------------------- drawing helpers
const rr = (x, y, w, h, r) => { c.beginPath(); c.roundRect(x, y, w, h, r); };
const fs = (f, lw = 7, s = INK) => { if (f) { c.fillStyle = f; c.fill(); } if (lw) { c.strokeStyle = s; c.lineWidth = lw; c.lineJoin = 'round'; c.lineCap = 'round'; c.stroke(); } };
const ball = (x, y, r, f, lw = 7) => { c.beginPath(); c.arc(x, y, r, 0, 7); fs(f, lw); };
const poly = (pts, f, lw = 0) => { c.beginPath(); pts.forEach((p, i) => (i ? c.lineTo(...p) : c.moveTo(...p))); c.closePath(); fs(f, lw); };
const at = (x, y, s, fn, rot = 0, sx = 1) => { c.save(); c.translate(x, y); c.rotate(rot); c.scale(s * sx, s); fn(); c.restore(); };
const text = (s, x, y, size, f = INK, al = 'center') => { c.font = `${size}px Story`; c.textAlign = al; c.textBaseline = 'middle'; c.fillStyle = f; c.fillText(s, x, y); };
const cover = (im, z = 1, dx = 0, dy = 0) => { const k = Math.max(W / im.width, H / im.height) * z, w = im.width * k, h = im.height * k; c.drawImage(im, (W - w) / 2 + dx, (H - h) / 2 + dy, w, h); };
// camera: zoom z about the point (x, y), which moves to the middle by k (0 = stays where it is)
function cam(z, x, y, k, fn, shx = 0, shy = 0) { c.save(); c.translate(lerp(x, W / 2, k) + shx, lerp(y, H / 2, k) + shy); c.scale(z, z); c.translate(-x, -y); fn(); c.restore(); }
// draw fn on its own layer with blur (close-ups: only the background is soft)
const lay = document.createElement('canvas'); lay.width = W; lay.height = H;
function blurred(px, fn) { fn(); const l = lay.getContext('2d'); l.clearRect(0, 0, W, H); l.drawImage(cv, 0, 0); c.save(); c.setTransform(1, 0, 0, 1, 0, 0); c.filter = `blur(${px}px)`; c.drawImage(lay, -px * 2, -px * 2, W + px * 4, H + px * 4); c.restore(); }
function vignette(a = 0.28) { const g = c.createRadialGradient(W / 2, H / 2, 520, W / 2, H / 2, 1180); g.addColorStop(0, 'rgba(10,14,30,0)'); g.addColorStop(1, `rgba(10,14,30,${a})`); c.fillStyle = g; c.fillRect(0, 0, W, H); }

// ---------------------------------------------------------------- characters
function limb(ax, ay, bx, by, l1, l2, bend, w, col) {           // two bones from a to b
  let dx = bx - ax, dy = by - ay, d = Math.hypot(dx, dy) || 1; const m = l1 + l2 - 1; if (d > m) { bx = ax + dx * m / d; by = ay + dy * m / d; dx = bx - ax; dy = by - ay; d = m; }
  const a = Math.acos(clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1)) * bend + Math.atan2(dy, dx), ex = ax + Math.cos(a) * l1, ey = ay + Math.sin(a) * l1;
  const p = () => { c.beginPath(); c.moveTo(ax, ay); c.quadraticCurveTo(ex, ey, bx, by); };
  p(); fs(null, w + 13); p(); fs(null, w, col); return [bx, by];
}
const shade = (hex, k) => { const n = parseInt(hex.slice(1), 16), f = (v) => Math.round(clamp(v * k, 0, 255)); return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`; };
// head centred on 0,0 with radius 120. o: skin, hair, look [x,y] -1..1, eye (open 0..1), wide, pupil, mouth, talk, brow, sweat
function head(o) {
  const R = 120, L = o.look || [0, 0], tx = L[0] * 15, ty = L[1] * 9;
  if (o.hair === 'pony') { c.beginPath(); c.ellipse(-104 - tx, -20, 42, 78, 0.35, 0, 7); fs(o.hc); }
  if (o.hair === 'long') { rr(-134, -70, 268, 215, 70); fs(o.hc); }
  ball(0, 0, R, o.skin);
  c.save(); c.beginPath(); c.arc(0, 0, R - 3, 0, 7); c.clip();
  c.beginPath(); c.rect(-200, -200, 400, 400); c.arc(-20, -22, R + 4, 0, 7, true); c.fillStyle = 'rgba(20,28,70,.17)'; c.fill();
  c.beginPath(); c.ellipse(-52, -72, 30, 15, -0.6, 0, 7); c.fillStyle = 'rgba(255,255,255,.32)'; c.fill(); c.restore();
  const open = o.eye ?? 1, wd = o.wide || 1;
  for (const s of [-1, 1]) {
    const ex = s * 43 + tx, ey = -8 + ty;
    c.save(); c.beginPath(); c.ellipse(ex, ey, 31 * wd, Math.max(3, 39 * wd * open), 0, 0, 7);
    if (open < 0.12) { c.beginPath(); c.moveTo(ex - 26, ey); c.quadraticCurveTo(ex, ey + 12, ex + 26, ey); fs(null, 7); c.restore(); continue; }
    fs('#fff', 6); c.clip(); c.beginPath(); c.arc(ex + L[0] * 15, ey + L[1] * 17, 13 * (o.pupil || 1), 0, 7); c.fillStyle = INK; c.fill(); c.restore();
    if (o.brow != null) { c.beginPath(); c.moveTo(ex - 27, ey - 58 * wd + s * o.brow); c.lineTo(ex + 27, ey - 58 * wd - s * o.brow); fs(null, 9, o.hair === 'cap' ? '#cfd3d6' : INK); }
  }
  const mx = tx * 1.2, my = 62 + ty, m = o.mouth || 'flat'; c.beginPath();
  if (m === 'flat') { c.moveTo(mx - 20, my); c.lineTo(mx + 20, my); fs(null, 7); }
  if (m === 'smile') { c.moveTo(mx - 30, my - 5); c.quadraticCurveTo(mx, my + 25, mx + 30, my - 5); fs(null, 7); }
  if (m === 'chew') { c.ellipse(mx, my, 22 + 7 * (o.talk || 0), 9 + 11 * (o.talk || 0), 0, 0, 7); fs('#7a2433', 6); }
  if (m === 'wobble') { c.moveTo(mx - 34, my); for (let i = 1; i <= 16; i++) c.lineTo(mx - 34 + i * 4.25, my + Math.sin(i * 1.25 + (o.ph || 0)) * 7); fs(null, 7); }
  if (m === 'talk') { c.ellipse(mx, my + 6, 24, 4 + 20 * (o.talk || 0), 0, 0, 7); fs('#7a2433', 6); }
  if (m === 'grin') { rr(mx - 42, my - 15, 84, 30, 15); fs('#fff', 6); c.beginPath(); for (let i = -1; i < 2; i++) { c.moveTo(mx + i * 21, my - 14); c.lineTo(mx + i * 21, my + 14); } c.moveTo(mx - 41, my); c.lineTo(mx + 41, my); fs(null, 3.5); }
  const hc = o.hc || INK;
  if (o.hair === 'tuft') { c.beginPath(); c.moveTo(-34, -110); c.quadraticCurveTo(-50, -170, -78, -176); c.quadraticCurveTo(-28, -186, -8, -152); c.quadraticCurveTo(6, -196, 44, -196); c.quadraticCurveTo(20, -160, 34, -112); c.quadraticCurveTo(0, -126, -34, -110); fs(hc); }
  if (o.hair === 'pony' || o.hair === 'long' || o.hair === 'fringe') { c.beginPath(); c.arc(0, 0, R + 2, Math.PI * 1.06, Math.PI * 1.94); c.quadraticCurveTo(70, -76, 10, -72); c.quadraticCurveTo(-70, -66, -113, -26); c.closePath(); fs(hc); }
  if (o.hair === 'curls') for (let i = 0; i < 7; i++) { const a = Math.PI * (1.12 + i * 0.127); ball(Math.cos(a) * 112, Math.sin(a) * 112, 36, hc, 6); }
  if (o.hair === 'beanie') { c.beginPath(); c.arc(0, -8, R + 4, Math.PI * 1.08, Math.PI * 1.92); c.closePath(); fs(hc); rr(-124, -66, 248, 38, 19); fs(shade(hc, 1.25)); }
  if (o.hair === 'cap') {                                               // the general: peaked cap, moustache
    c.beginPath(); c.moveTo(-112, -62); c.quadraticCurveTo(-176, -140, -120, -168); c.quadraticCurveTo(0, -206, 120, -168); c.quadraticCurveTo(176, -140, 112, -62); c.closePath(); fs('#25335c');
    rr(-114, -92, 228, 34, 8); fs('#161f3c'); c.beginPath(); c.moveTo(-104, -60); c.quadraticCurveTo(0, -20, 104, -60); c.quadraticCurveTo(0, -78, -104, -60); fs('#0f1530'); ball(0, -124, 21, '#f0c04a', 6);
    c.beginPath(); c.moveTo(mx, my - 24); c.quadraticCurveTo(mx + 34, my - 40, mx + 72, my - 2); c.quadraticCurveTo(mx + 34, my + 2, mx, my - 8); c.quadraticCurveTo(mx - 34, my + 2, mx - 72, my - 2); c.quadraticCurveTo(mx - 34, my - 40, mx, my - 24); fs('#cfd3d6', 6);
  }
  if (o.glasses) for (const s of [-1, 1]) { c.beginPath(); c.arc(s * 43 + tx, -8 + ty, 45, 0, 7); fs(null, 7); }
  if (o.sweat) { const k = o.sweat % 1; at(92, -52 + k * 90, 1, () => { c.globalAlpha = 1 - k * 0.6; c.beginPath(); c.moveTo(0, -26); c.quadraticCurveTo(24, 12, 0, 18); c.quadraticCurveTo(-24, 12, 0, -26); fs('#bfe9ff', 5); }); }
}
// upper body from the waist (0,0). hands: l, r = [x,y] targets. hold: fn drawn at the right hand, before it
function body(o) {
  const sh = o.shirt, br = Math.sin((o.t || 0) * 3 + (o.seed || 0)) * 2;
  const arm = (s, h) => h && limb(s * 74, -186 + br, h[0], h[1], 112, 108, s * (o.bend || 1), 46, sh);
  const hand = (p) => p && ball(p[0], p[1], 29, o.skin, 7);
  let L, R2; if (!o.lFront) L = arm(-1, o.l);
  c.beginPath(); c.moveTo(-88, 30); c.quadraticCurveTo(-104, -120, -82, -196); c.quadraticCurveTo(0, -250, 82, -196); c.quadraticCurveTo(104, -120, 88, 30); c.closePath(); fs(sh);
  c.save(); c.clip(); c.fillStyle = 'rgba(20,28,70,.14)'; c.fillRect(34, -260, 100, 320); c.restore();
  if (o.hoodie) { c.beginPath(); c.ellipse(0, -204, 78, 34, 0, 0, 7); fs(shade(sh, 0.82)); for (const s of [-1, 1]) { c.beginPath(); c.moveTo(s * 24, -176); c.lineTo(s * 27, -112 + br); fs(null, 7, '#fff'); } rr(-52, -62, 104, 60, 22); fs(shade(sh, 0.9), 6); }
  if (o.uniform) { poly([[-34, -214], [34, -214], [0, -120]], '#e9edf2', 6); poly([[-9, -206], [9, -206], [13, -140], [0, -122], [-13, -140]], '#8d2331', 4); for (let i = 0; i < 3; i++) ball(0, -92 + i * 40, 8, '#f0c04a', 4); for (let i = 0; i < 6; i++) { rr(36 + (i % 3) * 17 - 4, -158 + ((i / 3) | 0) * 20, 14, 14, 2); fs(['#d9483b', '#f0c04a', '#58a6d8'][i % 3], 3); } for (const s of [-1, 1]) { rr(s * 82 - 34, -214, 68, 20, 9); fs('#f0c04a', 5); } }
  at(o.lean || 0, -300 + br * 1.6, 1, () => head(o), o.tilt || 0);
  if (o.lFront) L = arm(-1, o.l); R2 = arm(1, o.r);
  if (o.hold && R2) at(R2[0], R2[1], 1, o.hold); if (o.holdL && L) at(L[0], L[1], 1, o.holdL);
  hand(L); hand(R2);
}
const HERO = { skin: '#6fb6ea', shirt: '#d8433f', hair: 'tuft', hc: '#232c4a', hoodie: true };
const KID = [{ skin: '#f28f7c', shirt: '#4d7fb8', hair: 'pony', hc: '#5a2f35' }, { skin: '#8fd6b4', shirt: '#e6a23c', hair: 'curls', hc: '#2b2a3f' }, { skin: '#b9a2e6', shirt: '#4e9c86', hair: 'beanie', hc: '#c0564f' },
  { skin: '#f3cf6b', shirt: '#7c66b5', hair: 'fringe', hc: '#6b4229' }, { skin: '#f28f7c', shirt: '#4e9c86', hair: 'fringe', hc: '#272c45', glasses: true }, { skin: '#8fd6b4', shirt: '#b8577d', hair: 'long', hc: '#7b3b2e' }, { skin: '#f3cf6b', shirt: '#4d7fb8', hair: 'beanie', hc: '#33507e' }, { skin: '#b9a2e6', shirt: '#c96a43', hair: 'pony', hc: '#30294d' }];
const GEN = { skin: '#93a868', shirt: '#25335c', hair: 'cap', uniform: true };
const blink = (t, s = 0) => { const p = (t + s * 1.37) % 3.1; return p < 0.13 ? 0.05 : 1; };

// ---------------------------------------------------------------- places and things
function mountains(o, y, amp, col, snow, step) { for (let i = -1; i < W / step + 2; i++) { const n = i + Math.floor(o / step), x = i * step - (o % step), h = amp * (0.65 + 0.5 * rnd(n)); const px = x + step * 0.5, w = step * 0.95; poly([[px - w, y], [px, y - h], [px + w, y]], col); poly([[px, y - h], [px + w, y], [px + w * 0.25, y]], 'rgba(20,28,60,.13)');
  if (snow) poly([[px, y - h], [px + w * 0.27, y - h * 0.73], [px + w * 0.13, y - h * 0.77], [px + w * 0.02, y - h * 0.68], [px - w * 0.12, y - h * 0.77], [px - w * 0.27, y - h * 0.73]], '#f3f7fb'); } }
function scenery(o, gy, ground = '#7fae74') {                          // o = distance travelled (px)
  const g = c.createLinearGradient(0, 0, 0, gy); g.addColorStop(0, '#7db9de'); g.addColorStop(1, '#d6ecf3'); c.fillStyle = g; c.fillRect(-300, -300, W + 600, gy + 300);
  for (let i = 0; i < 6; i++) { const x = ((i * 420 + rnd(i) * 200 - o * 0.04) % 2500 + 2500) % 2500 - 280, y = gy * (0.12 + 0.28 * rnd(i + 9)), s = 0.7 + rnd(i + 4) * 0.6; c.fillStyle = 'rgba(255,255,255,.9)'; for (const [a, b, r] of [[-60, 8, 34], [-15, -10, 48], [40, 0, 40], [82, 12, 26]]) { c.beginPath(); c.arc(x + a * s, y + b * s, r * s, 0, 7); c.fill(); } }
  mountains(o * 0.1 + 5000, gy, gy * 0.62, '#8c9fb8', true, 470); mountains(o * 0.22 + 9000, gy, gy * 0.32, '#6f927f', false, 380);
  for (let i = -1; i < 19; i++) { const st = 118, d = o * 0.55 + 4000, n = i + Math.floor(d / st), x = i * st - (d % st), h = gy * (0.17 + 0.13 * rnd(n)); for (let k = 0; k < 3; k++) poly([[x, gy - h + k * h * 0.2], [x - h * (0.2 + 0.07 * k), gy - h * 0.42 + k * h * 0.2], [x + h * (0.2 + 0.07 * k), gy - h * 0.42 + k * h * 0.2]], rnd(n) > 0.5 ? '#3f6d5b' : '#4b7c62'); }
  c.fillStyle = ground; c.fillRect(-300, gy - 6, W + 600, H - gy + 400);
}
function road(o, y) { c.fillStyle = '#566074'; c.fillRect(-300, y, W + 600, H - y + 300); c.fillStyle = '#e9e4d2'; c.fillRect(-300, y + 12, W + 600, 8); const st = 230; for (let i = -2; i < 11; i++) { rr(i * st - (o % st), y + 108, 130, 15, 5); fs('#f0c85a', 0); } }
function wheel(x, y, r, a) { ball(x, y, r, '#2a3042', 8); ball(x, y, r * 0.52, '#c9d0d8', 6); for (let i = 0; i < 5; i++) ball(x + Math.cos(a + i * 1.257) * r * 0.3, y + Math.sin(a + i * 1.257) * r * 0.3, r * 0.075, INK, 0); }
function bus(x, y, s, o, t) {                                           // y = ground under the wheels; faces right
  const bob = Math.sin(t * 17) * 2.2 + Math.sin(t * 7.3) * 2;
  at(x, y, s, () => {
    c.fillStyle = 'rgba(15,20,40,.25)'; c.beginPath(); c.ellipse(0, 4, 560, 20, 0, 0, 7); c.fill();
    if (MODE === 'hybrid') { const im = IM.obj_bus, w = 1100, h = w * im.height / im.width; const y0 = -h + bob + 6, q = w / 1376; c.drawImage(im, -w / 2, y0, w, h);
      for (let i = 0; i < 9; i++) for (const [a, b] of [[93, 40], [143, 43]]) { c.save(); c.beginPath(); c.rect(-w / 2 + (57 + i * 104.4) * q, y0 + a * q, 85 * q, b * q); c.clip(); const k = i === 1 ? HERO : KID[(i * 3) % 8]; at(-w / 2 + (100 + i * 104.4) * q, y0 + 152 * q + Math.sin(t * 8 + i) * 2, 0.3, () => head({ ...k, look: [0.7, 0], eye: blink(t, i), mouth: i === 1 ? 'smile' : 'flat' })); c.restore(); }
      for (const u of [398, 1251]) { const cx = -w / 2 + u * q, cy = y0 + 378 * q, sc = im.width / 1376, r = 57; c.save(); c.translate(cx, cy); c.rotate(o / 60); c.beginPath(); c.arc(0, 0, r * q, 0, 7); c.clip(); c.drawImage(im, (u - r) * sc, (378 - r) * sc, 2 * r * sc, 2 * r * sc, -r * q, -r * q, 2 * r * q, 2 * r * q); c.restore(); }
      return; }
    c.save(); c.translate(0, bob);
    c.beginPath(); c.moveTo(-530, -80); c.lineTo(-530, -370); c.quadraticCurveTo(-530, -410, -490, -410); c.lineTo(330, -410); c.quadraticCurveTo(372, -410, 384, -360); c.lineTo(404, -236); c.lineTo(500, -222); c.quadraticCurveTo(536, -216, 538, -170); c.lineTo(540, -80); c.closePath(); fs('#f2bd3a', 8);
    c.save(); c.clip(); c.fillStyle = 'rgba(120,60,0,.14)'; c.fillRect(-540, -140, 1090, 80); c.fillStyle = 'rgba(255,255,255,.28)'; c.fillRect(-540, -404, 900, 14); c.restore();
    for (const yy of [-196, -168]) { c.beginPath(); c.moveTo(-526, yy); c.lineTo(408, yy); fs(null, 9); }
    for (let i = 0; i < 7; i++) { const wx = -500 + i * 108; rr(wx, -346, 92, 112, 12); fs('#bfe3ef', 7); c.save(); c.clip(); const k = i === 1 ? HERO : KID[(i * 3) % 8]; at(wx + 46, -262 + Math.sin(t * 8 + i) * 3, 0.36, () => head({ ...k, look: [0.7, 0], eye: blink(t, i), mouth: i === 1 ? 'smile' : 'flat' })); c.fillStyle = 'rgba(255,255,255,.22)'; poly([[wx + 8, -234], [wx + 40, -346], [wx + 58, -346], [wx + 26, -234]], 'rgba(255,255,255,.22)'); c.restore(); }
    rr(262, -346, 106, 126, 12); fs('#bfe3ef', 7); c.save(); c.clip(); at(312, -256, 0.36, () => head({ skin: '#e0a878', hair: 'beanie', hc: '#3a5a4a', look: [0.9, 0], eye: blink(t, 9), mouth: 'flat' })); c.restore(); rr(-300, -396, 400, 38, 8); fs(null, 0); text('SCHOOL BUS', -120, -378, 32);
    rr(516, -170, 30, 40, 10); fs('#fff3c2', 6); rr(500, -108, 58, 26, 10); fs('#3b4358', 6); rr(-556, -108, 50, 26, 10); fs('#3b4358', 6);
    c.restore(); wheel(-330, -58, 60, o / 60); wheel(370, -58, 60, o / 60);
  });
}
function chips() {
  if (MODE === 'hybrid') { const im = IM.obj_chips, h = 250, w = h * im.width / im.height; c.drawImage(im, -w / 2, -h * 0.62, w, h); return; }
  for (const [x, y, r] of [[-34, -132, 0.3], [6, -146, -0.4], [38, -128, 0.7]]) at(x, y, 1, () => { c.beginPath(); c.ellipse(0, 0, 30, 21, 0, 0, 7); fs('#f3c65a', 5); }, r);
  c.beginPath(); c.moveTo(-72, -122); for (let i = 0; i < 8; i++) c.lineTo(-72 + (i + 0.5) * 18, -122 + (i % 2 ? 0 : 12)); c.lineTo(72, -122); c.quadraticCurveTo(58, -20, 74, 84); c.lineTo(-74, 84); c.quadraticCurveTo(-58, -20, -72, -122); fs('#e8742c');
  rr(-60, -72, 120, 52, 10); fs('#fff1cf', 5); text('CHIPS', 0, -44, 40, '#b23a24'); ball(4, 32, 27, '#f3c65a', 5);
}
const phone = () => { rr(-25, -64, 50, 108, 12); fs('#262d40', 7); rr(-16, -52, 32, 76, 5); fs('#8fd0ea', 0); };
const handset = () => at(0, -8, 1, () => { c.beginPath(); c.moveTo(-12, -72); c.quadraticCurveTo(34, 0, -12, 72); fs(null, 40); c.beginPath(); c.moveTo(-12, -72); c.quadraticCurveTo(34, 0, -12, 72); fs(null, 26, '#c93a35'); });
// the bus inside. kids(list) sit behind the row of seats; o = travelled distance outside
function inside(t, o, kids) {
  const j = Math.sin(t * 15) * 1.6 + Math.sin(t * 6.1) * 2;
  if (MODE === 'hybrid') {
    cover(IM.bg_bus, 1.03, 0, j); const q = W / 1376 * 1.03, ox = (W - 1376 * q) / 2, oy = (H - 768 * q) / 2 + j, im = IM.bg_road;
    c.save(); c.beginPath(); for (const [a, b] of [[0, 43], [116, 306], [369, 555], [627, 849], [918, 1156], [1252, 1376]]) for (const [y, e] of [[180, 218], [233, 462]]) { const y1 = y === 180 ? 318 : e; c.rect(ox + a * q, oy + y * q, (b - a) * q, (y1 - y) * q); } c.clip();
    const tw = 1180, th = 440, d = (o * 0.5) % (tw * 2); for (let n = 0; n < 5; n++) { c.save(); const x = n * tw - d; if (n % 2) { c.translate(x + tw, 230); c.scale(-1, 1); } else c.translate(x, 230); c.drawImage(im, 0, 0, im.width, im.height * 0.8, 0, 0, tw + 1, th); c.restore(); }
    c.fillStyle = 'rgba(225,245,245,.22)'; c.fillRect(-300, 0, W + 600, H); c.restore();
  }
  else {
    c.save(); c.beginPath(); c.rect(-300, 150, W + 600, 480); c.clip(); c.translate(0, 0); scenery(o, 600); c.restore();
    c.fillStyle = '#e9e1cb'; c.fillRect(-300, -300, W + 600, 420 + j); c.fillStyle = '#d3c7a8'; c.fillRect(-300, 84 + j, W + 600, 30);
    c.fillStyle = '#efb93a'; c.fillRect(-300, 112 + j, W + 600, 44); c.fillRect(-300, 560 + j, W + 600, 1000); for (let i = -1; i < 6; i++) { c.fillStyle = '#efb93a'; c.fillRect(i * 400 + 60, 130 + j, 58, 460); c.fillStyle = 'rgba(120,60,0,.18)'; c.fillRect(i * 400 + 104, 156 + j, 14, 406); }
    for (let i = -1; i < 6; i++) { rr(i * 400 + 118, 154 + j, 342, 408, 26); fs(null, 8); poly([[i * 400 + 170, 562 + j], [i * 400 + 270, 154 + j], [i * 400 + 330, 154 + j], [i * 400 + 230, 562 + j]], 'rgba(255,255,255,.16)'); }
  }
  kids.forEach((k) => at(k.x, k.y + 40 + Math.sin(t * 5 + k.i) * 2 + j, k.s || 0.8, () => body({ ...KID[k.i % 8], t, seed: k.i, look: k.look, eye: k.eye ?? blink(t, k.i), mouth: k.mouth || 'flat', brow: k.brow, tilt: k.tilt || 0 })));
  seats((MODE === 'hybrid' ? 680 : 640) + j, 330, MODE === 'hybrid' ? '#357c7a' : '#3f8388', 0);
}
function seats(y, w, col, off) { for (let i = -1; i < 7; i++) { const x = i * (w + 22) + off; rr(x, y, w, 700, 46); fs(col, 8); c.save(); c.clip(); c.fillStyle = 'rgba(255,255,255,.13)'; c.fillRect(x, y, w, 26); c.fillStyle = 'rgba(10,30,50,.13)'; c.fillRect(x + w - 40, y, 40, 700); c.restore(); rr(x + 26, y + 40, w - 52, 640, 28); c.setLineDash([14, 12]); fs(null, 3.5, 'rgba(255,255,255,.35)'); c.setLineDash([]); } }
const crowd = (look, f = () => ({})) => [110, 420, 740, 1190, 1500, 1810].map((x, i) => ({ x, y: 720, s: 0.82, i, look, ...f(i) }));
function heroSeat(t, o, zoomBob = 0) {                                  // the hero in front of the row, cut by the seat ahead
  at(960, 960 + zoomBob, 1.42, () => { rr(-190, -250, 380, 420, 60); fs('#2f6c73', 8); body({ ...HERO, t, ...o }); }); const j = Math.sin(t * 15 + 1) * 2.5; c.save(); c.translate(0, j); seats(985, 520, '#2b6269', -170); c.restore();
}
function control(t) {
  if (MODE === 'hybrid') return cover(IM.bg_control, 1.05);
  c.fillStyle = '#111a30'; c.fillRect(-300, -300, W + 600, H + 600); c.fillStyle = '#1a2643'; c.fillRect(-300, 760, W + 600, 700);
  for (let i = 0; i < 4; i++) for (let k = 0; k < 2; k++) { const x = 40 + i * 470, y = 70 + k * 300; rr(x, y, 430, 260, 14); fs('#173a5c', 8, '#0a1020'); c.save(); c.clip(); c.strokeStyle = 'rgba(110,200,235,.25)'; c.lineWidth = 2; for (let g = 0; g < 9; g++) { c.beginPath(); c.moveTo(x + g * 54, y); c.lineTo(x + g * 54, y + 260); c.moveTo(x, y + g * 40); c.lineTo(x + 430, y + g * 40); c.stroke(); }
    if ((i + k) % 3 === 0) { c.beginPath(); for (let g = 0; g <= 20; g++) c.lineTo(x + g * 21.5, y + 150 + Math.sin(g * 0.8 + t * 3 + i) * 34 * rnd(g + i * 9)); fs(null, 6, '#7fe0f2'); } else if ((i + k) % 3 === 1) for (let g = 0; g < 9; g++) { const h = 50 + 130 * Math.abs(Math.sin(g * 1.7 + i + t * 0.7)); c.fillStyle = g % 4 ? '#58b7d8' : '#f0a04a'; c.fillRect(x + 28 + g * 43, y + 236 - h, 26, h); }
    else { for (let r = 1; r < 4; r++) { c.beginPath(); c.arc(x + 215, y + 130, r * 36, 0, 7); fs(null, 3, '#58b7d8'); } c.beginPath(); c.moveTo(x + 215, y + 130); c.lineTo(x + 215 + Math.cos(t * 2.4) * 108, y + 130 + Math.sin(t * 2.4) * 108); fs(null, 6, '#8df0c0'); } c.restore(); }
  for (let i = 0; i < 4; i++) { poly([[i * 500 - 40, 800], [i * 500 + 400, 800], [i * 500 + 430, 960], [i * 500 - 70, 960]], '#2b3a5e', 8); for (let g = 0; g < 9; g++) ball(i * 500 + 10 + g * 42, 850 + (g % 2) * 46, 9, rnd(g + i * 5 + Math.floor(t * 4)) > 0.5 ? ['#f0a04a', '#7fe0f2', '#e5584f'][g % 3] : '#3a4a70', 0); }
}
function base(t, alarm) {
  if (MODE === 'hybrid') cover(IM.bg_base, 1.05);
  else {
    scenery(300, 760, '#8f9d7c'); poly([[1080, 780], [1180, 420], [1330, 300], [1480, 150], [1640, 210], [1800, 120], [2300, 300], [2300, 780]], '#74809a', 8); poly([[1480, 150], [1560, 330], [1500, 780], [1230, 780], [1330, 300]], 'rgba(255,255,255,.09)');
    rr(1370, 410, 480, 400, 30); fs('#4d586f', 9); rr(1404, 446, 412, 364, 12); fs('#8996ab', 8); for (let i = 0; i < 5; i++) { c.beginPath(); c.moveTo(1404, 510 + i * 62); c.lineTo(1816, 510 + i * 62); fs(null, 5); } c.save(); rr(1404, 752, 412, 40, 0); c.clip(); for (let i = 0; i < 12; i++) poly([[1390 + i * 40, 792], [1412 + i * 40, 752], [1432 + i * 40, 752], [1410 + i * 40, 792]], i % 1 ? 0 : '#f0c04a'); c.restore();
    poly([[1130, 780], [1160, 500], [1250, 500], [1280, 780]], null, 9); c.beginPath(); c.moveTo(1140, 700); c.lineTo(1262, 580); c.moveTo(1150, 580); c.lineTo(1272, 700); fs(null, 6); rr(1130, 390, 150, 112, 8); fs('#5b6880', 8); rr(1146, 412, 118, 46, 4); fs('#f6e4a2', 6); poly([[1112, 392], [1205, 336], [1298, 392]], '#3c475f', 8);
    for (let i = 0; i < 9; i++) { c.beginPath(); c.moveTo(60 + i * 120, 660); c.lineTo(60 + i * 120, 790); fs(null, 8, '#4b566d'); } c.beginPath(); for (const y of [676, 712, 748]) { c.moveTo(-200, y); c.lineTo(1100, y); } fs(null, 4, '#66728a');
  }
  if (MODE !== 'hybrid') { c.fillStyle = '#566074'; c.fillRect(-300, 800, W + 600, 700); c.fillStyle = '#e9e4d2'; c.fillRect(-300, 812, W + 600, 8); }
  if (alarm > 0) { c.fillStyle = `rgba(214,40,40,${alarm * 0.2})`; c.fillRect(-300, -300, W + 600, H + 600); }
}
function pill(s, x, y, k, col = '#d8433f', size = 62) { if (k <= 0) return; at(x, y, back(k), () => { c.font = `${size}px Story`; const w = c.measureText(s).width + 70; rr(-w / 2, -size * 0.75, w, size * 1.5, 24); fs(col, 8); text(s, 0, 5, size, '#fff'); }); }
function sign(x, y, t) {
  at(x, y, 1, () => {
    for (const s of [-1, 1]) { rr(s * 400 - 24, 180, 48, 760, 6); fs('#7b8598', 8); }
    rr(-610, -310, 1220, 590, 30); fs('#fbfaf4', 12); c.save(); rr(-604, -304, 1208, 578, 26); c.clip(); c.fillStyle = '#f2c230'; c.fillRect(-620, -320, 1240, 150); for (let i = 0; i < 18; i++) poly([[-640 + i * 80, 280], [-606 + i * 80, 226], [-566 + i * 80, 226], [-600 + i * 80, 280]], INK); c.restore();
    c.beginPath(); c.moveTo(-604, -170); c.lineTo(604, -170); fs(null, 9); at(-470, -240, 0.62, () => { poly([[0, -80], [84, 66], [-84, 66]], '#fff', 12); text('!', 0, 14, 110); }); at(470, -240, 0.62, () => { poly([[0, -80], [84, 66], [-84, 66]], '#fff', 12); text('!', 0, 14, 110); }); text('WARNING', 0, -236, 96);
    const hit = (w, yy, tt) => { const k = clamp((t - tt) / 0.16); if (k > 0) at(0, yy, lerp(1.7, 1, out(k)), () => { c.globalAlpha = k; text(w, 0, 0, 186, '#c8322d'); }); }; hit('RESTRICTED', -58, 4.86); hit('AREA', 124, 5.33);
  });
}

// ---------------------------------------------------------------- the shots: [start, code/hybrid drawing]
const SH = [
  [0, (t) => cam(1 + t * 0.05, 960, 700, 0, () => { const o = t * 1100; if (MODE === 'hybrid') { cover(IM.bg_road, 1.34, 315 - t * 360, -120); } else { scenery(o, 720); road(o, 790); } bus(lerp(700, 1010, ease(t / 1.8)), MODE === 'hybrid' ? 1000 : 935, 1.12, o, t); })],
  [1.62, (t, u) => cam(1.02 + u * 0.05, 960, 560, 0.2, () => { const b = (t - 1.62) * 2.1, up = Math.pow(Math.max(0, Math.sin(b * Math.PI)), 0.7);
    inside(t, t * 1100, crowd([0.6, 0.1], (i) => (i % 3 === 1 ? { mouth: 'talk', talk: 1, look: [-0.7, 0] } : {})));
    heroSeat(t, { l: [-52, -78], lFront: true, holdL: chips, r: [lerp(96, 44, up), lerp(-96, -226, up)], hold: () => { if (up > 0.15 && up < 0.97) at(-16, -26, 0.8, () => { c.beginPath(); c.ellipse(0, 0, 30, 21, 0, 0, 7); fs('#f3c65a', 5); }); }, look: [0.25, 0.3], eye: up > 0.8 ? 0.05 : blink(t), mouth: 'chew', talk: Math.abs(Math.sin(t * 13)) }); })],
  [3.12, (t, u) => { const k = out((t - 3.12) / 0.95), o = 3400 + k * 1700; cam(1 + 0.05 * ease((t - 4.3) / 1.7), 960, 470, 0, () => { if (MODE === 'hybrid') cover(IM.bg_road, 1.34, 280 - k * 420, -60); else { scenery(o, 760); road(o, 850); } sign(lerp(2700, 960, k), 440, t); }, t > 4.86 && t < 5.02 ? Math.sin(t * 160) * 9 : 0, t > 5.33 && t < 5.5 ? Math.sin(t * 160) * 9 : 0); }],
  [5.98, (t) => { const z = 1 + 0.16 * out((t - 6.05) / 0.16) + 0.2 * out((t - 6.33) / 0.18); cam(1.5, 960, 420, 0.4, () => blurred(13, () => cam(1.5, 960, 420, 0.4, () => inside(t, t * 1100, crowd([0.6, 0]))))); const s = t > 6.33 ? 3.5 : 0;
    at(960 + Math.sin(t * 90) * s, 1330, 2.35 * z * 0.92, () => body({ ...HERO, t, look: [Math.sin(t * 50) * 0.05, -0.1], wide: 1.18, pupil: 0.5, brow: -11, mouth: 'wobble', ph: t * 22, sweat: (t - 5.98) * 1.1 + 0.05 })); }],
  [6.92, (t, u) => cam(1.12 + u * 0.05, 960, 560, 0.3, () => { const k = back((t - 6.98) / 0.34); inside(t, t * 1100, crowd([0.6, 0.1], (i) => (i === 2 ? { mouth: 'smile' } : {})));
    heroSeat(t, { l: [-70, -40], r: [lerp(110, 122, k), lerp(-40, -286, k)], hold: () => { c.rotate(lerp(0.4, 0.1, k)); c.translate(0, -8); phone(); }, look: [-0.75 + 0.2 * Math.sin(t * 5), 0.05], brow: -9, mouth: 'talk', talk: 0.35 + 0.35 * Math.sin(t * 21), tilt: 0.05, sweat: (t - 6.92) * 0.6 });
    pill('CALLING: GENERAL', 1400, 330, (t - 7.5) / 0.25, '#2f7d5b', 54); })],
  [8.22, (t, u) => cam(1.04 + u * 0.05, 960, 520, 0, () => { control(t); at(960, 1090, 1.75, () => body({ ...GEN, t, l: [-128, 20], r: [128, -290], hold: handset, look: [0.25, 0], brow: -9, mouth: 'talk', talk: t > 8.34 && t < 8.8 ? 0.5 + 0.5 * Math.sin((t - 8.34) * 13) : 0.05, sweat: (t - 8.22) * 0.7 })); })],
  [9.1, (t) => { const g = c.createLinearGradient(0, 0, 0, H); g.addColorStop(0, '#f4d58a'); g.addColorStop(1, '#eeb65e'); c.fillStyle = g; c.fillRect(0, 0, W, H); const n = Math.min(30, Math.floor(clamp((t - 9.12) / 0.5) * 30 + 0.999));
    cam(1.02 + (t - 9.1) * 0.03, 960, 700, 0, () => { for (let r = 0; r < 3; r++) for (let i = 0; i < 10; i++) { const id = r * 10 + i; if (id >= n) continue; const k = back((t - 9.12 - id / 60) / 0.2); at(98 + i * 192 + (r % 2 ? -46 : 0), 700 + r * 215 + (1 - k) * 120, 0.74 * Math.max(0.01, k), () => body({ ...KID[(i * 3 + r * 5) % 8], t, seed: id, look: [Math.sin(id) * 0.4, 0], eye: blink(t, id), mouth: id % 3 ? 'smile' : 'talk', talk: 0.8 })); } });
    at(960, 190, 1 + 0.05 * Math.sin(clamp((t - 9.62) / 0.2) * Math.PI), () => { rr(-530, -105, 1060, 205, 40); fs(INK, 0); text(`${n} STUDENTS`, 0, 6, 138, '#fff'); }); }],
  [9.9, (t, u) => { const al = t > 11.2 ? 0.5 + 0.5 * Math.sin((t - 11.2) * 15) : 0; cam(1.02 + 0.07 * ease(u), 1250, 600, 0, () => { base(t, al); const k = (t - 9.9) / 2.2; bus(lerp(-120, 830, k * (1.25 - 0.25 * k)), 950, 0.98, t * 560, t); pill('SECRET BASE', 1560, 300, (t - 11.16) / 0.22, '#d8433f', 74); }); }],
  [12.0, (t, u) => cam(1.0 + 0.16 * ease((t - 13.2) / 1.7), 960, 560, 0.2, () => { const turn = (i) => ease((t - 13.3 - i * 0.045) / 0.2); inside(t, t * 1100, crowd([0, 0], (i) => { const k = turn(i), d = i < 3 ? 1 : -1; return { look: [lerp(0.7 * (i % 2 ? 1 : -1), 0.95 * d, k), lerp(-0.1, 0.5, k)], brow: k > 0.5 ? 7 * -1 : null, tilt: 0.1 * d * k, eye: k > 0.5 ? 0.62 : blink(t, i) }; }));
    const dart = t < 13.9 ? Math.sign(Math.sin((t - 12) * 5.5)) * 0.8 : 0; heroSeat(t, { l: [-70, -40], r: [122, -286], hold: () => { c.rotate(0.1); c.translate(0, -8); phone(); }, look: [dart, 0], wide: 1.06, pupil: 0.75, brow: -8, mouth: t < 13.55 ? 'flat' : 'grin', sweat: (t - 12) * 0.55 }); })],
];
const END = 15;
// the all-Flow version: whole painted pictures, moved by the camera only [zoom from, to, dx from, to, dy from, to]
const MOVE = { 1: [1.12, 1.12, 90, -90, 0, 0], 2: [1.02, 1.12, 0, 0, 0, 0], 3: [1.03, 1.14, 10, -125, 0, 0], 4: [1.02, 1.3, 0, 0, 0, 0], 5: [1.12, 1.05, -30, 20, 0, 0], 6: [1.02, 1.1, 0, 0, 0, 0], 7: [1.22, 1.04, 0, 0, 0, 0], 8: [1.1, 1.18, 70, -80, 0, 0], 9: [1.02, 1.2, 0, 0, 0, 0] };
window.renderAt = async (t) => {
  let i = SH.length - 1; while (i > 0 && t < SH[i][0]) i--;
  const a = SH[i][0], b = i + 1 < SH.length ? SH[i + 1][0] : END, u = clamp((t - a) / (b - a));
  c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.filter = 'none'; c.fillStyle = '#000'; c.fillRect(0, 0, W, H);
  if (MODE === 'flow') { const m = MOVE[i + 1], k = i === 3 ? out(u * 2.2) : ease(u) * 0.5 + u * 0.5, s = i === 3 && t > 6.3 ? 5 : 0; cover(IM['shot_' + (i + 1)], lerp(m[0], m[1], k), lerp(m[2], m[3], k) + Math.sin(t * 90) * s, lerp(m[4], m[5], k)); }
  else { c.save(); SH[i][1](t, u); c.restore(); }
  vignette();
};
