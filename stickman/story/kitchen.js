// Kitchen look test: one place painted from 5 angles, two code people, 8 stills (t = 1..8). Pictures: stickman/story/paint_kitchen.py
import * as C from '/stickman/story/cast.js';
const { at, person, fromAbove, head, hand, tube, fill, line, tint, PEOPLE, INK, lerp } = C, W = 1920, H = 1080;
const cv = document.createElement('canvas'); cv.width = W; cv.height = H; cv.style.display = 'block'; document.body.appendChild(cv); const c = cv.getContext('2d'); C.use(c);
const IM = {}, DIR = '/out/whatif_story/kitchen/';
function cutout(im) {                                            // white reached from the border becomes clear, soft edge, trimmed
  const k = document.createElement('canvas'); k.width = im.width; k.height = im.height; const x = k.getContext('2d'); x.drawImage(im, 0, 0); const d = x.getImageData(0, 0, k.width, k.height), p = d.data, w = k.width, h = k.height, seen = new Uint8Array(w * h), q = [];
  const add = (i) => { if (!seen[i] && Math.min(p[i * 4], p[i * 4 + 1], p[i * 4 + 2]) > 232) { seen[i] = 1; q.push(i); } };
  for (let i = 0; i < w; i++) { add(i); add((h - 1) * w + i); } for (let j = 0; j < h; j++) { add(j * w); add(j * w + w - 1); }
  while (q.length) { const i = q.pop(), a = i % w; if (a) add(i - 1); if (a < w - 1) add(i + 1); if (i >= w) add(i - w); if (i < w * (h - 1)) add(i + w); }
  const done = new Uint8Array(w * h);
  for (let i0 = 0; i0 < w * h; i0++) { if (seen[i0] || done[i0] || Math.min(p[i0 * 4], p[i0 * 4 + 1], p[i0 * 4 + 2]) < 251) continue; const g = [i0]; done[i0] = 1; for (let n = 0; n < g.length; n++) { const i = g[n], a = i % w; for (const j of [a ? i - 1 : i, a < w - 1 ? i + 1 : i, i - w, i + w]) if (j >= 0 && j < w * h && !done[j] && !seen[j] && Math.min(p[j * 4], p[j * 4 + 1], p[j * 4 + 2]) > 236) { done[j] = 1; g.push(j); } } if (g.length > 700) for (const i of g) seen[i] = 1; }
  let x0 = w, x1 = 0, y0 = h, y1 = 0;
  for (let i = 0; i < w * h; i++) { if (seen[i]) { p[i * 4 + 3] = 0; continue; } const a = i % w, b = (i / w) | 0; if ((a && seen[i - 1]) || (a < w - 1 && seen[i + 1]) || (b && seen[i - w]) || (b < h - 1 && seen[i + w])) { const m = Math.min(p[i * 4], p[i * 4 + 1], p[i * 4 + 2]); if (m > 120) p[i * 4 + 3] = Math.max(0, 255 - (m - 120) * 2); } if (a < x0) x0 = a; if (a > x1) x1 = a; if (b < y0) y0 = b; if (b > y1) y1 = b; }
  x.putImageData(d, 0, 0); const o = document.createElement('canvas'); o.width = x1 - x0 + 1; o.height = y1 - y0 + 1; o.getContext('2d').drawImage(k, -x0, -y0); return o;
}
window.sceneReady = Promise.all(['k_wide', 'k_stove', 'k_window', 'k_low', 'k_top', 'o_table', 'o_teapot', 'o_chair'].map((n) => new Promise((ok) => { const im = new Image(); im.onload = () => { IM[n] = n[0] === 'o' ? cutout(im) : im; ok(); }; im.onerror = ok; im.src = DIR + n + '.png'; })));
// background: z = zoom, fx/fy = the point of the picture kept in the middle (0..1), blur in px
function bg(n, z = 1, fx = 0.5, fy = 0.5, blur = 0, rot = 0) { const im = IM[n] || IM.k_wide, k = Math.max(W / im.width, H / im.height) * z, w = im.width * k, h = im.height * k, x = C.clamp(W / 2 - fx * w, W - w, 0), y = C.clamp(H / 2 - fy * h, H - h, 0); c.save(); if (rot) { c.translate(W / 2, H / 2); c.rotate(rot); c.translate(-W / 2, -H / 2); } if (blur) { c.filter = `blur(${blur}px)`; c.drawImage(im, x - blur, y - blur, w + blur * 2, h + blur * 2); } else c.drawImage(im, x, y, w, h); c.restore(); }
// a cut-out picture: x = middle, y = bottom, w = width
const obj = (n, x, y, w, rot = 0, sx = 1) => { const im = IM[n]; if (!im) return; const h = w * im.height / im.width; at(x, y, 1, () => c.drawImage(im, -w / 2, -h, w, h), rot, sx); };
const pot = (w, rot = 0, sx = 1) => () => { const im = IM.o_teapot; if (!im) return; const h = w * im.height / im.width; at(0, 0, 1, () => c.drawImage(im, -w / 2, -h / 2, w, h), rot, sx); };
const soft = (x, y, rx, ry, a = 0.35, b = 14) => { c.save(); c.filter = `blur(${b}px)`; c.beginPath(); c.ellipse(x, y, rx, ry, 0, 0, 7); c.fillStyle = `rgba(40,20,60,${a})`; c.fill(); c.restore(); };
// one finish over everything: warm window light from one side, cool edge on the other, soft dark corners
function finish(side = 1, a = 0.22) { c.save(); c.globalCompositeOperation = 'soft-light'; let g = c.createLinearGradient(side > 0 ? W : 0, 0, side > 0 ? 0 : W, H * 0.7); g.addColorStop(0, `rgba(255,214,120,${a * 2.2})`); g.addColorStop(0.55, 'rgba(255,214,120,0)'); g.addColorStop(1, `rgba(60,40,140,${a * 1.5})`); c.fillStyle = g; c.fillRect(0, 0, W, H); c.restore(); g = c.createRadialGradient(W / 2, H / 2, 620, W / 2, H / 2, 1200); g.addColorStop(0, 'rgba(30,14,60,0)'); g.addColorStop(1, 'rgba(30,14,60,.26)'); c.fillStyle = g; c.fillRect(0, 0, W, H); }
const speed = (x, y, r0, r1, n, a = 0.75) => { for (let i = 0; i < n; i++) { const q = i / n * 6.283 + 0.2, k = 1 + 0.35 * Math.sin(i * 5.3); c.beginPath(); c.moveTo(x + Math.cos(q) * r0 * k, y + Math.sin(q) * r0 * k); c.lineTo(x + Math.cos(q + 0.018) * r1, y + Math.sin(q + 0.018) * r1); c.lineTo(x + Math.cos(q - 0.018) * r1, y + Math.sin(q - 0.018) * r1); c.closePath(); c.fillStyle = `rgba(255,250,232,${a})`; c.fill(); } };
const table = (x, y, w) => { soft(x - w * 0.06, y - 6, w * 0.5, w * 0.05); obj('o_table', x, y, w); };

// the teapot hanging from a hand at 0,0 (its handle top is there)
const hang = (w, sx = 1, rot = 0) => () => { const im = IM.o_teapot; if (!im) return; const h = w * im.height / im.width; at(0, 0, 1, () => c.drawImage(im, -w * 0.385, -h * 0.03, w, h), rot, sx); };
function potTop(s, rot) {                                                        // the same teapot from above, in code
  at(0, 0, s, () => { const T = '#1f6266'; c.beginPath(); c.moveTo(70, -26); c.quadraticCurveTo(120, -20, 158, -15); c.lineTo(158, 15); c.quadraticCurveTo(120, 20, 70, 26); fill(T, 8); c.beginPath(); c.ellipse(156, 0, 7, 14, 0, 0, 7); fill('#123b45', 6);
    const g = c.createRadialGradient(34, -36, 8, 0, 0, 104); g.addColorStop(0, '#b9a660'); g.addColorStop(0.4, '#2d7a78'); g.addColorStop(1, '#154a55'); c.beginPath(); c.arc(0, 0, 100, 0, 7); c.fillStyle = g; c.fill(); line(8); c.beginPath(); c.arc(0, 0, 58, 0, 7); fill('#27706f', 7); c.beginPath(); c.arc(0, 0, 44, 0, 7); line(4, '#174f58');
    c.beginPath(); c.moveTo(-96, 0); c.lineTo(84, 0); line(30); line(16, '#1f6266'); c.beginPath(); c.moveTo(-88, -4); c.lineTo(76, -4); line(4, '#7fae86'); }, rot); }
const plate = (x, y, r) => { soft(x - 8, y + 10, r, r, 0.3, 7); c.beginPath(); c.arc(x, y, r, 0, 7); fill('#ffffff', 7); c.beginPath(); c.arc(x, y, r * 0.66, 0, 7); line(4, '#9db1d6'); };

const SHOT = [
  () => { bg('k_wide');                                                                                    // 1 wide: both, the whole room
    obj('o_chair', 1390, 905, 250); at(1390, 905, 0.9, () => person('you', { yaw: -0.4, feel: 'calm', look: [-0.6, 0], legs: 'none', l: [-60, 56, 'fist'], r: [64, 60, 'flat'], near: 'both', mid: () => table(1390, 1064, 820) }));
    at(610, 985, 0.93, () => person('grandpa', { yaw: 0.55, feel: 'plan', look: [0.6, 0], near: 'both', l: [-108, 66, 'fist'], r: [138, 14, 'grip'], mid: null, both: () => { c.save(); c.translate(123 + 8, -26); hang(190)(); c.restore(); } })); finish(1); },
  () => { bg('k_stove', 1.05, 0.5, 0.45);                                                                  // 2 grandpa, medium: he has a plan
    at(960, 1255, 1.55, () => person('grandpa', { yaw: 0.35, feel: 'plan', look: [0.5, 0.1], tilt: 0.05, legs: 'none', l: [-112, 58, 'flat', -1], r: [112, 58, 'flat', 1], near: 'both', both: () => { c.translate(0, 14); pot(235)(); } })); finish(1); },
  () => { bg('k_window', 1.12, 0.5, 0.4);                                                                  // 3 you at the table, not worried
    obj('o_chair', 960, 1130, 430); at(960, 1060, 1.5, () => person('you', { yaw: -0.2, feel: 'smug', look: [-0.4, 0], legs: 'none', l: [-104, 74, 'flat', -1], r: [104, 78, 'fist'], near: 'both', mid: () => { table(960, 1530, 1760); soft(960, 850, 250, 40, 0.28, 18); } })); finish(1, 0.16); },
  () => { bg('k_low'); speed(1330, 520, 380, 1500, 44, 0.42);                                               // 4 low camera: the throw
    at(500, 1075, 1.2, () => person('grandpa', { yaw: 0.7, feel: 'angry', lean: 0.13, tilt: 0.05, l: [-140, 30, 'fist'], r: [178, -34, 'open'], light: 1 })); soft(1290, 960, 260, 34, 0.32, 20); at(1370, 500, 1, pot(680, -0.32)); finish(1); },
  () => { bg('k_top', 1.08, 0.7, 0.6); const X = 1010, Y = 640;                                             // 5 from above
    soft(X - 40, Y + 50, 440, 260, 0.42, 24); c.beginPath(); c.roundRect(X - 400, Y - 230, 800, 460, 30); fill('#b0672f', 9); c.beginPath(); c.roundRect(X - 330, Y - 206, 660, 412, 16); fill('#f8f1e0', 7); for (const m of [22, 38]) { c.beginPath(); c.roundRect(X - 330 + m, Y - 206 + m, 660 - m * 2, 412 - m * 2, 8); line(6, '#5f86c4'); }
    at(X - 500, Y, 0.98, () => fromAbove('grandpa', { dir: Math.PI / 2, l: [-78, -166, 'open'], r: [78, -166, 'open'] })); at(X + 500, Y, 0.98, () => fromAbove('you', { dir: -Math.PI / 2, l: [-78, -160, 'flat'], r: [80, -168, 'open'] }));
    plate(X + 190, Y - 120, 58); plate(X + 90, Y + 130, 58); for (const [y, l] of [[-46, 90], [0, 130], [46, 90]]) { c.beginPath(); c.moveTo(X - 300 + (130 - l), Y + y); c.lineTo(X - 170, Y + y); line(11, 'rgba(255,255,255,.95)'); } soft(X - 40, Y + 22, 104, 92, 0.4, 12); at(X - 20, Y, 0.92, () => potTop(1, 0.05)); finish(1); },
  () => { bg('k_window', 1.5, 0.4, 0.5, 16); speed(900, 600, 560, 1500, 34, 0.5);                            // 6 close: the catch
    at(980, 300, 1, hang(800, -1, 0.05)); at(0, 0, 1, () => { const e = tube(2060, 640, 1130, 330, 520, 470, 0.25, 190, PEOPLE.you.top, 1); at(e[0], e[1], 4.1, () => { c.beginPath(); c.roundRect(-10, -27, 24, 54, 9); fill(tint(PEOPLE.you.top, 0.82), 3.4); at(17, 0, 1.06, () => hand(PEOPLE.you.skin, 'grip', -1)); }, e[2]); }); finish(1, 0.16); },
  () => { bg('k_stove', 1.12, 0.42, 0.5, 3); at(700, 1360, 1.55, () => person('grandpa', { yaw: 0.4, feel: 'shock', look: [0.6, 0.2], l: [-158, -58, 'open'], r: [158, -58, 'open'], near: 'both', legs: 'none' }));     // 7 over your shoulder
    c.save(); c.filter = 'blur(5px)'; at(1590, 1880, 2.45, () => person('you', { yaw: 3.0, legs: 'none', l: [-120, 60, 'fist'], r: [120, 60, 'fist'] })); c.restore(); finish(1); },
  () => { bg('k_window', 1.7, 0.62, 0.42, 14); at(800, 1640, 2.4, () => person('you', { yaw: -0.2, feel: 'smug', look: [0.5, 0], tilt: -0.05, legs: 'none', near: 'both', l: [-108, 70, 'fist'], r: [196, -84, 'grip'], both: () => { c.translate(152 + 14, -92); hang(190)(); } })); finish(1, 0.14); },        // 8 your face after it
];
window.renderAt = (t) => { c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.clearRect(0, 0, W, H); SHOT[Math.max(0, Math.round(t) - 1)](); };
export { c, IM, bg, obj, pot, hang, potTop, plate, soft, finish, speed, table, W, H };
