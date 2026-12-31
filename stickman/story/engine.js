// What If Story engine: draws a story plan (window.STORY, made by stickman/story/plan.py) on one canvas.
// renderAt(t) is a pure function of t (t is seconds from window.T0). Characters, signs, phones, notes, counters and maps are
// drawn here in code; places and unusual things are pictures (Flow, STORY.pictures) with drawn stand-ins when one is missing.
const W = 1920, H = 1080, INK = '#1b2338', S = window.STORY, T0 = window.T0 || 0;
const cv = document.createElement('canvas'); cv.width = W; cv.height = H; cv.style.display = 'block';
if (window.OUT) { cv.style.width = window.OUT[0] + 'px'; cv.style.height = window.OUT[1] + 'px'; }
document.body.style.margin = 0; document.body.appendChild(cv);
const c = cv.getContext('2d');
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), lerp = (a, b, k) => a + (b - a) * k;
const ease = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
const out = (x) => 1 - Math.pow(1 - clamp(x), 3);
const back = (x) => { x = clamp(x); const s = 1.9; return 1 + (s + 1) * Math.pow(x - 1, 3) + s * Math.pow(x - 1, 2); };
const rnd = (i) => { const s = Math.sin(i * 127.1 + 11.7) * 43758.5453; return s - Math.floor(s); };
const hash = (s) => { let h = 7; for (const ch of String(s)) h = (h * 31 + ch.charCodeAt(0)) % 99991; return h; };
const IM = {};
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
  for (const [n, f] of Object.entries(window.FONTS)) { const ff = new FontFace(n, 'url(/@fs' + encodeURI(f) + ')'); await ff.load(); document.fonts.add(ff); }
  await Promise.all(Object.entries(S.pictures || {}).map(([k, p]) => new Promise((ok) => { const im = new Image(); im.onload = () => { IM[k] = k.startsWith('thing:') ? cutout(im) : im; ok(); }; im.onerror = ok; im.src = '/@fs' + encodeURI(p); })));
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
@@CHAR@@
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
@@REST@@
