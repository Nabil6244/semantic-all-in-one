// Wide settings screens for tech-help films (docs/product_trailer/SPENCER_TECH_HELP_REFERENCE.md, layout L5 + step 5): a TV menu
// (ui.skin "tv": left rail, the list being browsed on the left, the opened page on the right, a white focus pill the remote moves) and a
// web settings page (ui.skin "web": browser window, sidebar of sections, the opened page as cards, a mouse cursor that glides and clicks).
// Same page model and script as uikit_ios.mjs ({pages:[{title, sections:[{header, rows:[{label, sub, value, toggle, check, action, to}]}]}],
// script:[{at, page, sec, row} | {at, back:true}]}), so techhelp.py plans every skin the same way. Drawn on a 1920x1080 logical screen.
// No brand marks: plain titles only (ui.app, ui.url, ui.tab are optional text).
import { iosNav, iosToggle, iosChecked } from './uikit_ios.mjs';

export const WIDE_W = 1920, WIDE_H = 1080;
const TAU = Math.PI * 2;
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const smooth = (x) => { const k = clamp01(x); return k * k * (3 - 2 * k); };
const ease = (x) => { const k = clamp01(x); return 1 - (1 - k) ** 3; };
const lerp = (a, b, k) => a + (b - a) * k;
const SANS = '"Inter", "Helvetica Neue", "Segoe UI", Arial, sans-serif';
const font = (px, w = 500) => `${w} ${px}px ${SANS}`;
export const isWide = (ui) => ui?.skin === 'tv' || ui?.skin === 'web';

const GEO = {
  tv: { a: { x: 150, w: 560, y: 210, title: 120 }, b: { x: 790, w: 1030, y: 210, title: 120 }, rowH: 84, subH: 30, head: 52, gap: 26, bottom: 1040 },
  web: { a: { x: 16, w: 320, y: 200, title: 0 }, b: { x: 380, w: 1490, y: 300, title: 228 }, rowH: 84, subH: 30, head: 52, gap: 24, bottom: 1060, sideH: 62 },
};
const THEME = {
  tv: { bg: '#0E0F13', bg2: '#17181E', text: '#E8E8EC', dim: '#9A9BA3', focusBg: '#F4F4F6', focusText: '#0E0F13', on: '#3EA6FF', track: '#4A4B52', rail: '#24252C', line: 'rgba(255,255,255,0.08)' },
  web: { bg: '#FFFFFF', bg2: '#F6F8FC', text: '#1F1F1F', dim: '#5E6368', card: '#FFFFFF', border: '#DADCE0', on: '#0B57D0', track: '#C4C7C5', side: '#D3E3FD', chrome: '#DEE1E6', pill: '#F1F3F4', line: '#E3E3E3' },
};
const steps = (ui) => (ui.script || []).filter((s) => Number.isFinite(s.at)).sort((a, b) => a.at - b.at);
const skinOf = (ui) => (ui?.skin === 'tv' ? 'tv' : 'web');

/** Row rects of page p in its column (root -> left list / sidebar, any other page -> the right / main column), before scrolling. */
export function wideLayout(ui, p) {
  const sk = skinOf(ui), G = GEO[sk], page = ui.pages?.[p] || { sections: [] }, col = p === 0 ? G.a : G.b;
  const side = sk === 'web' && p === 0;
  let y = col.y;
  const secs = [];
  for (const sec of page.sections || []) {
    if (!side) y += sec.header ? G.head : (secs.length ? G.gap : 0);
    const rows = [], y0 = y;
    for (const r of sec.rows || []) {
      const h = side ? G.sideH : G.rowH + (r.sub ? G.subH : 0);
      rows.push({ x: col.x, y, w: col.w, h });
      y += h;
    }
    secs.push({ rows, box: { x: col.x, y: y0, w: col.w, h: y - y0 } });
  }
  return { secs, height: y + 40, col };
}

/** Scroll of page p at t: its next tapped row is brought into view 0.6 s before the tap. */
export function wideScroll(ui, p, t) {
  const G = GEO[skinOf(ui)], lay = wideLayout(ui, p);
  let y = 0;
  for (const s of steps(ui)) {
    if (s.back || (s.page ?? 0) !== p) continue;
    const r = lay.secs[s.sec ?? 0]?.rows[s.row ?? 0]; if (!r) continue;
    const want = Math.max(0, Math.min(lay.height - G.bottom, r.y + r.h - (G.bottom - 120)));
    if (Math.abs(want - y) < 1) continue;
    const t1 = s.at - 0.15, t0 = t1 - 0.6;
    if (t <= t0) break;
    y = lerp(y, want, ease((t - t0) / 0.6));
    if (t < t1) break;
  }
  return y;
}

function rowRect(ui, p, si, ri, t) {
  const r = wideLayout(ui, p).secs[si]?.rows[ri]; if (!r) return null;
  return { ...r, y: r.y - wideScroll(ui, p, t) };
}
function tapTarget(ui, s) {
  if (s.back) return null;
  const p = s.page ?? 0, r = rowRect(ui, p, s.sec ?? 0, s.row ?? 0, s.at - 0.001); if (!r) return null;
  const row = ui.pages[p].sections[s.sec ?? 0].rows[s.row ?? 0];
  const sw = row.toggle !== undefined && !(skinOf(ui) === 'web' && p === 0);
  return { rect: r, x: sw ? r.x + r.w - 52 : r.x + Math.min(r.w * 0.3, 180), y: r.y + r.h / 2 };
}

/** The remote's focus (TV) / the mouse (web) between taps: keypoints at each tap and on the first row of every page a tap opens. */
function keypoints(ui) {
  const out = [];
  for (const s of steps(ui)) {
    const k = tapTarget(ui, s); if (!k) continue;
    out.push({ at: s.at, ...k });
    const row = ui.pages[s.page ?? 0].sections[s.sec ?? 0].rows[s.row ?? 0];
    if (Number.isInteger(row.to) && skinOf(ui) === 'tv') { const f = rowRect(ui, row.to, 0, 0, s.at + 0.6); if (f) out.push({ at: s.at + 0.6, rect: f, x: f.x + 120, y: f.y + f.h / 2 }); }
  }
  return out;
}
/** Where the pointer / focus is at t: glides into each keypoint over the `move` s before it. */
export function widePointer(ui, t) {
  const kp = keypoints(ui); if (!kp.length) return null;
  const move = skinOf(ui) === 'tv' ? 0.3 : 0.65;
  if (t <= kp[0].at - move) return { ...kp[0], k: 1, click: null, first: true };
  for (let i = 0; i < kp.length; i++) {
    const nx = kp[i], pv = kp[i - 1] || { ...nx, x: WIDE_W * 0.62, y: WIDE_H * 0.62 };
    if (t < nx.at) {
      const k = ease((t - (nx.at - move)) / move);
      const rect = pv.rect && nx.rect ? { x: lerp(pv.rect.x, nx.rect.x, k), y: lerp(pv.rect.y, nx.rect.y, k), w: lerp(pv.rect.w, nx.rect.w, k), h: lerp(pv.rect.h, nx.rect.h, k) } : nx.rect;
      return { x: lerp(pv.x, nx.x, k), y: lerp(pv.y, nx.y, k), rect, click: null };
    }
    if (!kp[i + 1] || t < kp[i + 1].at - move) return { ...nx, click: t - nx.at < 0.45 ? (t - nx.at) / 0.45 : null };
  }
  return { ...kp[kp.length - 1], click: null };
}
/** The row being tapped now or within 2.5 s (frame px of the 1920x1080 screen), for the film's punch-in; null when nothing is near. */
export function wideFocus(ui, t) {
  for (const s of steps(ui)) {
    if (s.back || s.at < t - 1.2 || s.at > t + 2.5) continue;
    const k = tapTarget(ui, s); if (k) return { ...k.rect, px: k.x, py: k.y, at: s.at };
  }
  return null;
}

// ---------- drawing ----------
function text(g, s, x, y, f, color, align = 'left', maxW = 0) {
  g.font = f; g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle';
  let str = String(s ?? '');
  if (maxW > 0 && g.measureText(str).width > maxW) { while (str.length > 1 && g.measureText(str + '…').width > maxW) str = str.slice(0, -1); str += '…'; }
  g.fillText(str, x, y);
}
function rr(g, x, y, w, h, r) { g.beginPath(); g.roundRect(x, y, w, h, r); }
function toggle(g, sk, T, cx, cy, v) {
  const tw = sk === 'tv' ? 64 : 52, th = sk === 'tv' ? 34 : 30, r = th / 2, x = cx - tw / 2;
  g.fillStyle = v > 0.5 ? T.on : T.track; g.globalAlpha *= 1; rr(g, x, cy - r, tw, th, r); g.fill();
  if (v > 0 && v < 1) { g.save(); g.globalAlpha *= v; g.fillStyle = T.on; rr(g, x, cy - r, tw, th, r); g.fill(); g.restore(); }
  g.fillStyle = '#FFFFFF'; g.beginPath(); g.arc(lerp(x + r, x + tw - r, v), cy, r - 4, 0, TAU); g.fill();
}
function radio(g, T, cx, cy, on) {
  g.strokeStyle = on ? T.on : T.dim; g.lineWidth = 3; g.beginPath(); g.arc(cx, cy, 13, 0, TAU); g.stroke();
  if (on) { g.fillStyle = T.on; g.beginPath(); g.arc(cx, cy, 7, 0, TAU); g.fill(); }
}

function drawRows(g, ui, p, t, opt) {
  const sk = skinOf(ui), T = THEME[sk], G = GEO[sk], page = ui.pages?.[p]; if (!page) return;
  const lay = wideLayout(ui, p), sy = wideScroll(ui, p, t), side = sk === 'web' && p === 0, isA = p === 0;
  const hl = opt.entered;   // [sec, row] of the row that opened the page on the right (kept highlighted)
  const fr = opt.focus;     // the TV focus pill's rect: text on it is drawn dark
  (page.sections || []).forEach((sec, si) => {
    const L = lay.secs[si]; if (!L) return;
    if (sec.header && !side) text(g, sec.header, L.box.x + (sk === 'web' ? 24 : 0), L.box.y - G.head / 2 - sy + 4, font(sk === 'tv' ? 22 : 18, 700), T.dim);
    if (sk === 'web' && !side) { g.fillStyle = T.card; g.strokeStyle = T.border; g.lineWidth = 1.5; rr(g, L.box.x, L.box.y - sy, L.box.w, L.box.h, 14); g.fill(); g.stroke(); }
    const checked = iosChecked(ui, p, si, t);
    sec.rows.forEach((row, ri) => {
      const r = L.rows[ri], y = r.y - sy, cy = y + (row.sub ? (r.h - G.subH) / 2 + 2 : r.h / 2);
      if (y + r.h < 0 || y > WIDE_H) return;
      if (hl && hl[0] === si && hl[1] === ri) { g.fillStyle = side ? T.side : 'rgba(255,255,255,0.12)'; rr(g, r.x - (side ? 0 : 18), y + 4, r.w + (side ? 0 : 36), r.h - 8, side ? r.h / 2 : 12); g.fill(); }
      if (sk === 'web' && !side && ri) { g.fillStyle = T.line; g.fillRect(r.x + 24, y, r.w - 48, 1.5); }
      const lx = r.x + (side ? 28 : sk === 'web' ? 24 : 0), rx = r.x + r.w - (sk === 'web' && !side ? 28 : 0);
      const big = sk === 'tv' ? 30 : side ? 23 : 26;
      const onPill = fr && Math.abs(fr.y + fr.h / 2 - (y + r.h / 2)) < r.h * 0.5 && Math.abs(fr.x - r.x) < 2;
      text(g, row.label, lx, cy, font(big, onPill ? 600 : 500), onPill ? T.focusText : row.action ? T.on : T.text, 'left', r.w * (row.value || row.toggle !== undefined ? 0.62 : 0.9));
      if (row.sub) text(g, row.sub, lx, cy + G.subH - 2, font(sk === 'tv' ? 22 : 20, 400), onPill ? '#4A4B52' : T.dim, 'left', r.w * 0.75);
      if (row.toggle !== undefined && !side) toggle(g, sk, T, rx - 40, y + r.h / 2, iosToggle(ui, p, si, ri, t));
      else if (row.check !== undefined) radio(g, T, rx - 30, y + r.h / 2, checked === ri);
      else if (row.value && !side) text(g, row.value, rx - (Number.isInteger(row.to) || sk === 'tv' ? 40 : 0), y + r.h / 2, font(sk === 'tv' ? 26 : 22, 400), T.dim, 'right');
      if (sk === 'tv' && Number.isInteger(row.to)) { g.strokeStyle = T.dim; g.lineWidth = 3; g.beginPath(); g.moveTo(rx - 14, y + r.h / 2 - 9); g.lineTo(rx - 5, y + r.h / 2); g.lineTo(rx - 14, y + r.h / 2 + 9); g.stroke(); }
    });
  });
}

function enteredRow(ui, from, to) {
  const page = ui.pages?.[from]; if (!page) return null;
  for (let si = 0; si < page.sections.length; si++) for (let ri = 0; ri < page.sections[si].rows.length; ri++) if (page.sections[si].rows[ri].to === to) return [si, ri];
  return null;
}

function drawTV(g, ui, t) {
  const T = THEME.tv, G = GEO.tv, nav = iosNav(ui, t), cur = nav.page;
  const grd = g.createLinearGradient(0, 0, WIDE_W, WIDE_H); grd.addColorStop(0, T.bg2); grd.addColorStop(1, T.bg); g.fillStyle = grd; g.fillRect(0, 0, WIDE_W, WIDE_H);
  g.fillStyle = T.rail; g.fillRect(0, 0, 110, WIDE_H);
  for (let i = 0; i < 6; i++) { g.fillStyle = i === 5 ? '#FFFFFF' : '#6B6C74'; g.beginPath(); g.arc(55, 220 + i * 92, i === 5 ? 15 : 12, 0, TAU); g.fill(); }
  // the remote's focus pill goes under the rows: the row it sits on is drawn dark on it
  const ptr = widePointer(ui, t), fr = ptr && ptr.rect;
  if (fr) {
    const press = ptr.click != null ? 1 - 0.04 * Math.sin(Math.PI * clamp01(ptr.click * 2)) : 1;
    g.save(); g.translate(fr.x + fr.w / 2, fr.y + fr.h / 2); g.scale(press, press); g.translate(-(fr.x + fr.w / 2), -(fr.y + fr.h / 2));
    g.shadowColor = 'rgba(0,0,0,0.5)'; g.shadowBlur = 24; g.fillStyle = T.focusBg; rr(g, fr.x - 18, fr.y + 2, fr.w + 36, fr.h - 4, 12); g.fill(); g.restore();
  }
  // left column: the list the viewer came from (the root at first), right: the opened page
  const left = cur === 0 ? 0 : nav.stack[nav.stack.length - 2];
  text(g, ui.pages?.[left]?.title || 'Settings', G.a.x, G.a.title, font(40, 700), T.text);
  const ent = cur === 0 ? null : enteredRow(ui, left, cur);
  if (left === 0) drawRows(g, ui, 0, t, { entered: ent, focus: fr });
  else { g.save(); g.translate(G.a.x - G.b.x, 0); drawRows(g, ui, left, t, { entered: ent }); g.restore(); }
  g.fillStyle = T.line; g.fillRect(G.b.x - 40, 100, 2, WIDE_H - 200);
  if (cur !== 0) {
    const k = nav.anim && nav.anim.dir > 0 ? nav.anim.k : 1;
    g.save(); g.globalAlpha *= k; g.translate(60 * (1 - k), 0);
    text(g, ui.pages[cur].title, G.b.x, G.b.title, font(40, 700), T.text);
    drawRows(g, ui, cur, t, { focus: fr }); g.restore();
  } else if (ptr) {
    text(g, 'Press OK to open', G.b.x, G.b.title, font(28, 500), T.dim);
  }
}
function cursor(g, x, y, click) {
  if (click != null) { g.save(); g.globalAlpha *= 1 - click; g.strokeStyle = 'rgba(11,87,208,0.9)'; g.lineWidth = 4; g.beginPath(); g.arc(x, y, 14 + click * 34, 0, TAU); g.stroke(); g.restore(); }
  const s = click != null && click < 0.3 ? 0.9 : 1;
  g.save(); g.translate(x, y); g.scale(1.5 * s, 1.5 * s);
  g.beginPath(); g.moveTo(0, 0); g.lineTo(0, 22); g.lineTo(5.5, 17); g.lineTo(9.5, 26); g.lineTo(13, 24.5); g.lineTo(9, 16); g.lineTo(16, 16); g.closePath();
  g.shadowColor = 'rgba(0,0,0,0.35)'; g.shadowBlur = 6; g.fillStyle = '#FFFFFF'; g.fill(); g.shadowBlur = 0; g.strokeStyle = '#000'; g.lineWidth = 1.4; g.stroke();
  g.restore();
}

function drawWeb(g, ui, t) {
  const T = THEME.web, G = GEO.web, nav = iosNav(ui, t), cur = nav.page;
  g.fillStyle = T.bg2; g.fillRect(0, 0, WIDE_W, WIDE_H);
  // browser window: tab strip, address bar (plain text, no marks)
  g.fillStyle = T.chrome; g.fillRect(0, 0, WIDE_W, 96);
  [['#FF5F57', 30], ['#FEBC2E', 56], ['#28C840', 82]].forEach(([c, x]) => { g.fillStyle = c; g.beginPath(); g.arc(x, 22, 8, 0, TAU); g.fill(); });
  g.fillStyle = '#FFFFFF'; rr(g, 120, 8, 300, 36, 10); g.fill(); g.fillRect(120, 30, 300, 14);
  text(g, ui.tab || (ui.app ? `${ui.app} settings` : 'Settings'), 140, 26, font(17, 500), T.text, 'left', 260);
  g.fillStyle = '#FFFFFF'; g.fillRect(0, 44, WIDE_W, 52);
  g.fillStyle = T.pill; rr(g, 170, 52, WIDE_W - 340, 36, 18); g.fill();
  text(g, ui.url || 'settings', 200, 70, font(17, 400), T.dim, 'left', WIDE_W - 400);
  ['‹', '›', '↻'].forEach((c, i) => text(g, c, 30 + i * 44, 70, font(26, 400), T.dim, 'center'));
  // app header
  g.fillStyle = T.bg2; g.fillRect(0, 96, WIDE_W, 84);
  for (let i = 0; i < 3; i++) { g.fillStyle = T.dim; g.fillRect(36, 124 + i * 10, 26, 3); }
  text(g, ui.app || 'Settings', 90, 138, font(26, 500), T.text);
  g.fillStyle = '#E9EEF6'; rr(g, 350, 112, 820, 52, 26); g.fill(); text(g, 'Search settings', 400, 138, font(19, 400), T.dim);
  // sidebar = the root page, the open section highlighted
  const sec1 = nav.stack.length > 1 ? nav.stack[1] : null;
  drawRows(g, ui, 0, t, { entered: sec1 != null ? enteredRow(ui, 0, sec1) : null });
  // main = the open page (cards), with its path as a breadcrumb
  g.save(); g.beginPath(); g.rect(G.b.x - 10, 180, WIDE_W - G.b.x, WIDE_H - 180); g.clip();
  if (cur !== 0) {
    const k = nav.anim && nav.anim.dir > 0 ? nav.anim.k : 1;
    g.globalAlpha *= smooth(k / 0.8);
    const crumbs = nav.stack.slice(1).map((p) => ui.pages[p]?.title).filter(Boolean);
    text(g, crumbs.join('  ›  '), G.b.x, G.b.title - wideScroll(ui, cur, t), font(30, 500), T.text, 'left', G.b.w);
    drawRows(g, ui, cur, t, {});
  } else {
    text(g, ui.pages?.[0]?.title || 'Settings', G.b.x, G.b.title, font(30, 500), T.text);
    text(g, 'Choose a section on the left', G.b.x, G.b.title + 70, font(24, 400), T.dim);
  }
  g.restore();
  const ptr = widePointer(ui, t);
  if (ptr && !ptr.first) cursor(g, ptr.x, ptr.y, ptr.click);
  else if (ptr) cursor(g, lerp(WIDE_W * 0.62, ptr.x, 0), WIDE_H * 0.62, null);
}

/** Draw a wide screen (1920x1080 logical) at layer time t. */
export function wideDraw(g, ui, t) {
  g.save(); g.beginPath(); g.rect(0, 0, WIDE_W, WIDE_H); g.clip();
  if (skinOf(ui) === 'tv') drawTV(g, ui, t); else drawWeb(g, ui, t);
  g.restore();
}
