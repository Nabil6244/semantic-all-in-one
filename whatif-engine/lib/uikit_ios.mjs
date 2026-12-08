// UIKIT phone-settings skins for tech-help films (docs/product_trailer/SPENCER_TECH_HELP_REFERENCE.md, step 1):
//   ui.skin = "ios"    a faithful iOS Settings screen: status bar + Dynamic Island, back button, large title, inset grouped sections with headers and
//                      footers, 29 pt icon tiles, green switches, blue checkmarks, chevrons, red / blue action rows.
//   ui.skin = "oneui"  a faithful Samsung One UI Settings screen: punch-hole status bar, big centred title over a back-arrow toolbar that collapses
//                      into a top bar on scroll, tall rounded cards, values in blue under the label, blue switches, radio rows, the On/Off master pill.
// Both share one page model, so the same script shows the same steps on an iPhone and on a Galaxy: pages push and pop on taps, each page
// auto-scrolls the next tapped row into view (with a swipe dot), and taps show as show-touches dots. Everything is a pure function of t;
// units are logical px on the 540 x 1170 screen.
//
//   ui = { skin: "ios" | "oneui", theme: "light" | "dark", time: "9:41",
//          pages: [{ title: "Privacy & Security", back: "Settings", large: true, search: false,
//                    sections: [{ header: "Security", footer: "Explanation under the group…",
//                                 rows: [{ label: "Wired Accessories", icon: "lock", color: "#8e8e93", value: "Always Ask", to: 1 },
//                                        { label: "Lockdown Mode", toggle: false },   { label: "Always Ask", check: true },
//                                        { label: "Auto Blocker", toggle: false, master: true },   (One UI On/Off pill; plain switch row on iOS)
//                                        { label: "Clear History", action: "red" },     { label: "Learn more…", action: "blue", noicon: true }] }] }],
//          script: [{ at: 2.0, page: 0, sec: 0, row: 0 },   a tap; a row with `to` pushes that page
//                   { at: 6.0, back: true }] }                a tap on the back button pops a page
const TAU = Math.PI * 2;
const K = 540 / 390;   // pt / dp -> px on the 540-wide logical screen
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const smooth = (x) => { const k = clamp01(x); return k * k * (3 - 2 * k); };
const ease = (x) => { const k = clamp01(x); return 1 - (1 - k) ** 3; };
const lerp = (a, b, k) => a + (b - a) * k;
const R = Math.round;
export const IOS_W = 540, IOS_H = 1170;

const SKINS = {
  ios: {
    font: (w, px) => `${w} ${px}px -apple-system, "SF Pro Text", TMSans, Inter, Helvetica, Arial, sans-serif`,
    status: R(54 * K), nav: R(44 * K), title: R(52 * K), search: R(52 * K), mx: R(16 * K), row: R(46 * K), rowSub: R(60 * K), rad: R(18 * K), icon: R(29 * K),
    head: R(34 * K), gap: R(20 * K), text: R(17 * K), small: R(13 * K), titlePx: R(34 * K), togW: R(51 * K), togH: R(31 * K), inset: R(16 * K),
    themes: {
      light: { bg: '#F2F2F7', cell: '#FFFFFF', ink: '#000000', sub: 'rgba(60,60,67,0.60)', sep: 'rgba(60,60,67,0.22)', chev: 'rgba(60,60,67,0.30)', off: '#E9E9EA',
        press: '#D1D1D6', acc: '#007AFF', red: '#FF3B30', on: '#34C759', field: 'rgba(118,118,128,0.12)', touch: 'rgba(120,120,128,0.38)', ring: 'rgba(60,60,67,0.55)', bar: '#000000', value: 'rgba(60,60,67,0.60)' },
      dark: { bg: '#000000', cell: '#1C1C1E', ink: '#FFFFFF', sub: 'rgba(235,235,245,0.60)', sep: 'rgba(84,84,88,0.60)', chev: 'rgba(235,235,245,0.30)', off: '#39393D',
        press: '#3A3A3C', acc: '#0A84FF', red: '#FF453A', on: '#30D158', field: 'rgba(118,118,128,0.24)', touch: 'rgba(200,200,210,0.40)', ring: 'rgba(235,235,245,0.65)', bar: '#FFFFFF', value: 'rgba(235,235,245,0.60)' },
    },
  },
  oneui: {
    font: (w, px) => `${w} ${px}px "SamsungOne", "Samsung Sans", Roboto, TMSans, Inter, Helvetica, Arial, sans-serif`,
    status: R(36 * K), nav: R(56 * K), title: R(210 * K), search: 0, mx: R(12 * K), row: R(60 * K), rowSub: R(74 * K), rad: R(26 * K), icon: R(32 * K),
    head: R(36 * K), gap: R(14 * K), text: R(18 * K), small: R(14 * K), titlePx: R(36 * K), togW: R(46 * K), togH: R(26 * K), inset: R(22 * K),
    themes: {
      light: { bg: '#F3F3F3', cell: '#FCFCFC', ink: '#111111', sub: '#7A7A7A', sep: 'rgba(0,0,0,0.08)', chev: '#9A9A9A', off: '#DADADA',
        press: '#E6E6E6', acc: '#3E91FF', red: '#E64A3B', on: '#3E91FF', field: '#E9E9E9', touch: 'rgba(120,120,128,0.38)', ring: 'rgba(60,60,67,0.55)', bar: '#5A5A5A', value: '#3E91FF',
        pillOff: '#E4E4E4', pillOn: '#D5E6FF' },
      dark: { bg: '#010101', cell: '#171717', ink: '#FAFAFA', sub: '#9A9A9A', sep: 'rgba(255,255,255,0.10)', chev: '#777777', off: '#4A4A4A',
        press: '#2A2A2A', acc: '#4F9BFF', red: '#FF6B5B', on: '#4F9BFF', field: '#262626', touch: 'rgba(200,200,210,0.40)', ring: 'rgba(235,235,245,0.65)', bar: '#BBBBBB', value: '#4F9BFF',
        pillOff: '#2B2B2B', pillOn: '#16325C' },
    },
  },
};
const SK = (ui) => SKINS[ui?.skin === 'oneui' ? 'oneui' : 'ios'];
const TH = (ui) => SK(ui).themes[ui?.theme === 'dark' ? 'dark' : 'light'];
// the real Settings tile colours for well-known rows, so a script can leave `color` out and still look right (first match wins)
const ICON_COLORS = [
  ['airplane', '#FF9500', '#3E91FF'], ['wi-fi', '#007AFF', '#3E91FF'], ['wifi', '#007AFF', '#3E91FF'], ['bluetooth', '#007AFF', '#3E91FF'], ['cellular', '#34C759', '#3E91FF'],
  ['mobile', '#34C759', '#3E91FF'], ['hotspot', '#34C759', '#3E91FF'], ['connection', '#34C759', '#3E91FF'], ['notification', '#FF3B30', '#F25C54'], ['sound', '#FF2D55', '#A56BE8'],
  ['focus', '#5856D6', '#A56BE8'], ['screen time', '#5856D6', '#4CAF50'], ['general', '#8E8E93', '#8E8E93'], ['accessibility', '#007AFF', '#4CAF50'], ['camera', '#8E8E93', '#F25C54'],
  ['control center', '#8E8E93', '#8E8E93'], ['display', '#007AFF', '#F2B33D'], ['home screen', '#5856D6', '#F2B33D'], ['wallpaper', '#32ADE6', '#F25C54'], ['search', '#8E8E93', '#8E8E93'],
  ['siri', '#000000', '#8E8E93'], ['face id', '#34C759', '#4CAF50'], ['passcode', '#FF3B30', '#4CAF50'], ['emergency', '#FF3B30', '#F25C54'], ['battery', '#34C759', '#4CAF50'],
  ['privacy', '#007AFF', '#4CAF50'], ['security', '#007AFF', '#4CAF50'], ['app store', '#007AFF', '#3E91FF'], ['wallet', '#000000', '#3E91FF'], ['password', '#8E8E93', '#4CAF50'],
  ['mail', '#007AFF', '#3E91FF'], ['messages', '#34C759', '#F2B33D'], ['phone', '#34C759', '#4CAF50'], ['safari', '#007AFF', '#3E91FF'], ['photos', '#FF9500', '#F25C54'],
  ['location', '#007AFF', '#4CAF50'], ['tracking', '#FF9500', '#4CAF50'], ['google', '#4285F4', '#4285F4'], ['account', '#8E8E93', '#3E91FF'], ['update', '#8E8E93', '#A56BE8'],
];
export function iconColor(label, skin = 'ios') {
  const t = String(label || '').toLowerCase(), i = skin === 'oneui' ? 2 : 1;
  for (const row of ICON_COLORS) if (t.includes(row[0])) return row[i];
  return null;
}
const PUSH_S = 0.45, TAP_SHOW = 0.16, TAP_HOLD = 0.38, SCROLL_S = 0.8;

// ---------- text wrapping for footers: a fixed per-character width, so the layout never depends on a drawing context ----------
function wrapLines(s, px, maxW) {
  const cw = px * 0.52, out = []; let line = '';
  for (const w of String(s || '').split(/\s+/).filter(Boolean)) {
    const tryL = line ? `${line} ${w}` : w;
    if (line && tryL.length * cw > maxW) { out.push(line); line = w; } else line = tryL;
  }
  if (line) out.push(line);
  return out.slice(0, 6);
}

// ---------- layout: every section and row of a page in content coordinates (y = 0 at the top of the scrolling content) ----------
const large = (page) => page.large !== false;
function contentTop(S, page) { return S === SKINS.oneui ? S.status + (large(page) ? S.title : S.nav) : S.status + S.nav + (large(page) ? S.title : 0) + (page.search ? S.search : 0); }
export function iosPageLayout(page, ui = null) {
  const S = SK(ui); let y = contentTop(S, page) + R(6 * K);
  const secs = (page.sections || []).map((sec) => {
    const top = y + (sec.header ? S.head : R(8 * K));
    let ry = top; const rows = (sec.rows || []).map((r) => { const h = r.sub || (S === SKINS.oneui && r.value) ? S.rowSub : S.row; const o = { y: ry, h }; ry += h; return o; });
    const foot = sec.footer ? wrapLines(sec.footer, S.small, IOS_W - 4 * S.mx) : [];
    const box = { x: S.mx, y: top, w: IOS_W - 2 * S.mx, h: ry - top };
    y = top + box.h + (foot.length ? R(8 * K) + foot.length * R(18 * K) : 0) + S.gap;
    return { box, rows, foot, headY: top - R(10 * K) };
  });
  return { secs, height: y + R(90 * K) };   // room above the home indicator / gesture bar
}

// ---------- navigation: which page is on screen at t, and the push / pop in flight ----------
const steps = (ui) => (ui.script || []).filter((s) => Number.isFinite(s.at)).sort((a, b) => a.at - b.at);
export function iosNav(ui, t) {
  const stack = [0]; let anim = null;
  for (const s of steps(ui)) {
    const t0 = s.at + 0.12;
    if (s.back) {
      if (stack.length < 2) continue;
      if (t < t0) break;
      const from = stack.pop(); if (t < t0 + PUSH_S) { anim = { dir: -1, from, to: stack[stack.length - 1], k: ease((t - t0) / PUSH_S) }; break; }
      continue;
    }
    const page = (ui.pages || [])[s.page ?? stack[stack.length - 1]], row = page?.sections?.[s.sec ?? 0]?.rows?.[s.row ?? 0];
    if (!row || !Number.isInteger(row.to) || !(ui.pages || [])[row.to]) continue;
    if (t < t0) break;
    const from = stack[stack.length - 1]; stack.push(row.to);
    if (t < t0 + PUSH_S) { anim = { dir: 1, from, to: row.to, k: ease((t - t0) / PUSH_S) }; break; }
  }
  return { page: stack[stack.length - 1], stack: [...stack], anim };
}

// ---------- scroll: each page scrolls so its next tapped row sits a little above the middle; a swipe dot drags while it moves ----------
function targetScroll(lay, sec, row) {
  const r = lay.secs[sec]?.rows[row]; if (!r) return 0;
  const max = Math.max(0, lay.height - IOS_H), want = r.y + r.h / 2 - IOS_H * 0.55;
  return Math.max(0, Math.min(max, want > 0 && r.y + r.h > IOS_H - R(60 * K) ? want : 0));
}
export function iosScroll(ui, pageIndex, t) {
  const page = (ui.pages || [])[pageIndex]; if (!page) return { y: 0, swipe: null };
  const lay = iosPageLayout(page, ui);
  let y = 0, swipe = null;
  for (const s of steps(ui)) {
    if (s.back || (s.page ?? 0) !== pageIndex) continue;
    const want = targetScroll(lay, s.sec ?? 0, s.row ?? 0);
    if (Math.abs(want - y) < 1) continue;
    const t1 = s.at - TAP_SHOW - 0.25, t0 = t1 - SCROLL_S;
    if (t <= t0) break;
    const k = ease((t - t0) / SCROLL_S);
    if (t < t1) { const d = want - y; swipe = { x: IOS_W * 0.62, y: IOS_H * 0.72 - d * 0.6 * smooth((t - t0) / SCROLL_S), k: (t - t0) / SCROLL_S }; }
    y = lerp(y, want, k);
    if (t < t1) break;
  }
  return { y, swipe };
}

// ---------- state of a toggle / check row at t (flips 0.05 s after its tap, over 0.25 s) ----------
function tapsOn(ui, p, si, ri) { return steps(ui).filter((s) => !s.back && (s.page ?? 0) === p && (s.sec ?? 0) === si && (s.row ?? 0) === ri); }
export function iosToggle(ui, p, si, ri, t) {
  const row = ui.pages?.[p]?.sections?.[si]?.rows?.[ri]; let v = row?.toggle ? 1 : 0;
  for (const s of tapsOn(ui, p, si, ri)) { const k = smooth((t - s.at - 0.05) / 0.25); v = k >= 1 ? 1 - v : lerp(v, 1 - v, k); }
  return v;
}
/** In a section of check rows, the checked row at t: a tap moves the check (radio list, like "Always Ask / Ask for New Accessories"). */
export function iosChecked(ui, p, si, t) {
  const rows = ui.pages?.[p]?.sections?.[si]?.rows || [];
  let on = rows.findIndex((r) => r.check === true);
  for (const s of steps(ui)) if (!s.back && (s.page ?? 0) === p && (s.sec ?? 0) === si && rows[s.row ?? 0]?.check !== undefined && t >= s.at + 0.06) on = s.row ?? 0;
  return on;
}

// ---------- the tap dot ("show touches"): appears just before the press, tightens, fades; no gliding cursor ----------
export function iosTouch(ui, t) {
  for (const s of steps(ui)) {
    const dt = t - s.at;
    if (dt < -TAP_SHOW || dt > TAP_HOLD) continue;
    const pt = iosTapPoint(ui, s, s.at);
    if (!pt) continue;
    const a = dt < 0 ? smooth((dt + TAP_SHOW) / TAP_SHOW) : 1 - smooth((dt - 0.18) / (TAP_HOLD - 0.18));
    return { x: pt.x, y: pt.y, alpha: a, press: dt >= 0 ? 1 - smooth(dt / 0.25) : 0, ripple: dt >= 0 ? clamp01(dt / TAP_HOLD) : null };
  }
  return null;
}
function backPoint(ui, page, sy) {
  const S = SK(ui);
  if (S === SKINS.oneui) return { x: R(26 * K), y: large(page) ? Math.max(S.status + S.nav / 2, S.status + S.title - S.nav / 2 - sy) : S.status + S.nav / 2 };
  return { x: R(24 * K), y: S.status + S.nav / 2 };
}
function switchX(ui, box) { const S = SK(ui); return box.x + box.w - S.inset - S.togW / 2; }
/** Screen point a scripted step taps (the switch for a toggle row, the row middle otherwise, the back button for `back`). */
export function iosTapPoint(ui, s, t) {
  if (s.back) { const p = iosNav(ui, s.at - 0.01).page; return backPoint(ui, ui.pages?.[p] || {}, iosScroll(ui, p, t - 0.001).y); }
  const p = s.page ?? 0, page = ui.pages?.[p]; if (!page) return null;
  const lay = iosPageLayout(page, ui), sec = lay.secs[s.sec ?? 0], r = sec?.rows[s.row ?? 0]; if (!r) return null;
  const row = page.sections[s.sec ?? 0].rows[s.row ?? 0], sy = iosScroll(ui, p, t - 0.001).y;
  const onSwitch = row.toggle !== undefined && !(row.master && SK(ui) === SKINS.oneui);
  return { x: onSwitch ? switchX(ui, sec.box) : sec.box.x + sec.box.w * 0.5, y: r.y + r.h / 2 - sy };
}
/** The setting a step changes, in screen px at t: the switch's rect for a toggle row, else the whole row; null for back / plain links.
 *  For the red ring and the zoom onto the exact toggle (layers/pt_screen.mjs). */
export function iosTarget(ui, s, t) {
  if (s.back) return null;
  const p = s.page ?? 0, page = ui.pages?.[p]; if (!page || iosNav(ui, t).page !== p) return null;
  const row = page.sections?.[s.sec ?? 0]?.rows?.[s.row ?? 0]; if (!row || (row.toggle === undefined && row.check === undefined)) return null;
  const S = SK(ui), lay = iosPageLayout(page, ui), sec = lay.secs[s.sec ?? 0], r = sec?.rows[s.row ?? 0]; if (!r) return null;
  const sy = iosScroll(ui, p, t).y;
  if (row.toggle !== undefined && !(row.master && S === SKINS.oneui)) {
    const cx = switchX(ui, sec.box), cy = r.y + r.h / 2 - sy;
    return { x: cx - S.togW / 2, y: cy - S.togH / 2, w: S.togW, h: S.togH, kind: 'switch', rowX: sec.box.x, rowW: sec.box.w };
  }
  return { x: sec.box.x, y: r.y - sy, w: sec.box.w, h: r.h, kind: 'row', rowX: sec.box.x, rowW: sec.box.w };
}
/** Where the film should look at t: the rect (screen px) of the row being tapped now or next within 2.5 s, else null. For the zoom-to-toggle shot. */
export function iosFocus(ui, t) {
  const nav = iosNav(ui, t);
  for (const s of steps(ui)) {
    if (s.back || s.at < t - 1.2 || s.at > t + 2.5 || (s.page ?? 0) !== nav.page) continue;
    const page = ui.pages[nav.page], lay = iosPageLayout(page, ui), sec = lay.secs[s.sec ?? 0], r = sec?.rows[s.row ?? 0]; if (!r) continue;
    const sy = iosScroll(ui, nav.page, t).y;
    return { x: sec.box.x, y: r.y - sy, w: sec.box.w, h: r.h, at: s.at };
  }
  return null;
}

// ---------- drawing helpers ----------
function mk(S) {
  const text = (g, s, x, y, px, w, color, align = 'left') => { g.font = S.font(w, px); g.textAlign = align; g.textBaseline = 'middle'; g.fillStyle = color; g.fillText(String(s), x, y); };
  // a label shrinks at most to ~80 % (phones never show a tiny row); past that, text() cuts it with an ellipsis to the width fit() was given
  const fit = (g, s, px, w, maxW) => { g.font = S.font(w, px); let p = px; const lo = Math.max(12, Math.round(px * 0.8)); while (p > lo && g.measureText(String(s)).width > maxW) { p -= 1; g.font = S.font(w, p); } fitW = maxW; return p; };
  let fitW = Infinity;
  const text0 = text;
  const textCut = (g, s, x, y, px, w, color, align = 'left') => {
    g.font = S.font(w, px); let str = String(s);
    if (fitW < Infinity && g.measureText(str).width > fitW) { while (str.length > 1 && g.measureText(`${str}…`).width > fitW) str = str.slice(0, -1); str = `${str.trimEnd()}…`; }
    fitW = Infinity; text0(g, str, x, y, px, w, color, align);
  };
  return { text: textCut, fit };
}
function chevron(g, x, y, color, s = 1, left = false) {
  g.save(); g.strokeStyle = color; g.lineWidth = 2.8 * s; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath();
  const d = left ? -1 : 1; g.moveTo(x - 4.5 * s * d, y - 9 * s); g.lineTo(x + 4.5 * s * d, y); g.lineTo(x - 4.5 * s * d, y + 9 * s); g.stroke(); g.restore();
}
function mixHex(a, b, k) {
  const p = (c) => { const h = c.replace('#', ''); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); };
  const A = p(a), B = p(b); return `rgb(${A.map((v, i) => Math.round(lerp(v, B[i], k))).join(',')})`;
}
function drawSwitch(g, S, T, cx, cy, on) {
  const w = S.togW, h = S.togH; g.save();
  g.fillStyle = on <= 0 ? T.off : on >= 1 ? T.on : mixHex(T.off, T.on, on);
  g.beginPath(); g.roundRect(cx - w / 2, cy - h / 2, w, h, h / 2); g.fill();
  const r = h / 2 - (S === SKINS.oneui ? 3.4 : 2.6), kx = cx - w / 2 + h / 2 + on * (w - h);
  g.shadowColor = 'rgba(0,0,0,0.22)'; g.shadowBlur = 6; g.shadowOffsetY = 2; g.fillStyle = '#FFFFFF'; g.beginPath(); g.arc(kx, cy, r, 0, TAU); g.fill(); g.restore();
  if (S === SKINS.oneui && on < 0.5) { g.save(); g.strokeStyle = 'rgba(0,0,0,0.12)'; g.lineWidth = 1.2; g.beginPath(); g.arc(kx, cy, r, 0, TAU); g.stroke(); g.restore(); }
}
function statusBar(g, ui, S, T) {
  const { text } = mk(S), oneui = S === SKINS.oneui, y = oneui ? R(19 * K) : R(30 * K);
  text(g, ui.time || (oneui ? '12:45' : '9:41'), oneui ? R(22 * K) : R(52 * K), y, R((oneui ? 14 : 17) * K), oneui ? 500 : 600, T.ink, oneui ? 'left' : 'center');
  g.fillStyle = '#000';
  if (oneui) { g.beginPath(); g.arc(IOS_W / 2, y, 6.5 * K, 0, TAU); g.fill(); }   // punch-hole camera
  else { g.beginPath(); g.roundRect(IOS_W / 2 - 63 * K, 11 * K, 126 * K, 37 * K, 18.5 * K); g.fill(); }   // Dynamic Island
  const x = IOS_W - R((oneui ? 20 : 28) * K), sc = oneui ? 0.82 : 1;
  g.save(); g.translate(x, y); g.scale(sc, sc); g.fillStyle = T.ink;
  if (oneui) { g.beginPath(); g.roundRect(-11 * K, -6.5 * K, 11 * K, 13 * K, 2 * K); g.fill(); g.fillRect(-7.5 * K, -8.5 * K, 4 * K, 2 * K); }   // upright battery
  else {
    g.save(); g.globalAlpha *= 0.4; g.beginPath(); g.roundRect(-25 * K, -6.5 * K, 25 * K, 13 * K, 4 * K); g.fill(); g.restore();
    g.beginPath(); g.roundRect(-23 * K, -4.5 * K, 18 * K, 9 * K, 2.5 * K); g.fill(); g.fillRect(1 * K, -2 * K, 1.6 * K, 4 * K);
  }
  const wx = oneui ? -24 * K : -39 * K;
  for (let i = 0; i < 3; i++) { g.save(); g.strokeStyle = T.ink; g.lineWidth = 2.2 * K; g.lineCap = 'round'; g.beginPath(); g.arc(wx, 5 * K, (3.5 + i * 3.6) * K, -Math.PI * 0.75, -Math.PI * 0.25); g.stroke(); g.restore(); }
  const bx = oneui ? -52 * K : -67 * K;
  for (let i = 0; i < 4; i++) { const h = (4 + i * 2.6) * K; g.beginPath(); g.roundRect(bx + i * 4.6 * K, 5 * K - h, 3 * K, h, 1 * K); g.fill(); }
  g.restore();
}
function searchGlyph(g, x, y, color, s) {
  g.save(); g.strokeStyle = color; g.lineWidth = 2.2 * s; g.lineCap = 'round'; g.beginPath(); g.arc(x, y, 7 * s, 0, TAU); g.moveTo(x + 5 * s, y + 5 * s); g.lineTo(x + 10 * s, y + 10 * s); g.stroke(); g.restore();
}

// ---------- one page ----------
function drawPage(g, ui, p, t, opt) {
  const S = SK(ui), T = TH(ui), { text, fit } = mk(S), oneui = S === SKINS.oneui;
  const page = ui.pages[p], lay = iosPageLayout(page, ui), sc = iosScroll(ui, p, t), sy = sc.y, big = large(page);
  g.fillStyle = T.bg; g.fillRect(0, 0, IOS_W, IOS_H);
  g.save(); g.translate(0, -sy);
  if (oneui && big) {   // the expanded app bar: big centred title in the empty top third, then the toolbar row (back arrow, search)
    text(g, page.title || '', IOS_W / 2, S.status + (S.title - S.nav) * 0.56, fit(g, page.title || '', S.titlePx, 400, IOS_W - 4 * S.mx), 400, T.ink, 'center');
    const ty = S.status + S.title - S.nav / 2;
    if (page.back) chevron(g, R(26 * K), ty, T.ink, K * 0.95, true);
    if (page.search !== false) searchGlyph(g, IOS_W - R(30 * K), ty - 2, T.ink, K * 0.9);
  } else if (!oneui) {
    const y0 = S.status + S.nav;
    if (big) text(g, page.title || '', S.mx + 4, y0 + S.title * 0.5, fit(g, page.title || '', S.titlePx, 700, IOS_W - 2 * S.mx), 700, T.ink);
    if (page.search) {
      const fy = y0 + (big ? S.title : 0) + 8 * K; g.fillStyle = T.field; g.beginPath(); g.roundRect(S.mx, fy, IOS_W - 2 * S.mx, 36 * K, 10 * K); g.fill();
      searchGlyph(g, S.mx + 18 * K, fy + 16 * K, T.sub, K * 0.75); text(g, 'Search', S.mx + 34 * K, fy + 18 * K, S.text, 400, T.sub);
    }
  }
  (page.sections || []).forEach((sec, si) => {
    const L = lay.secs[si], box = L.box, checked = iosChecked(ui, p, si, t);
    if (sec.header) text(g, oneui ? String(sec.header) : String(sec.header).toUpperCase(), S.mx + (oneui ? 10 * K : 16 * K), L.headY, S.small, oneui ? 600 : 400, oneui ? T.sub : T.sub);
    const master = oneui && sec.rows?.length === 1 && sec.rows[0].master;
    if (!master) { g.fillStyle = T.cell; g.beginPath(); g.roundRect(box.x, box.y, box.w, box.h, S.rad); g.fill(); }
    (sec.rows || []).forEach((row, ri) => {
      const r = L.rows[ri], cy = r.y + r.h / 2, first = ri === 0, last = ri === sec.rows.length - 1;
      const pr = tapsOn(ui, p, si, ri).reduce((m, s) => (t >= s.at - 0.02 && t < s.at + 0.5 ? Math.max(m, 1 - smooth((t - s.at - 0.15) / 0.35)) : m), 0);
      if (oneui && row.master) {   // One UI master switch: a full pill, "On" / "Off" label, blue tint when on
        const v = iosToggle(ui, p, si, ri, t), lab = row.label && !master ? row.label : v >= 0.5 ? 'On' : 'Off';
        g.fillStyle = mixHex(T.pillOff, T.pillOn, v); g.beginPath(); g.roundRect(box.x, r.y + 4, box.w, r.h - 8, (r.h - 8) / 2); g.fill();
        text(g, lab, box.x + S.inset + 6, cy, S.text + 2, 600, T.ink);
        drawSwitch(g, S, T, switchX(ui, box) - 6, cy, v);
        return;
      }
      if (pr > 0 && row.toggle === undefined) {   // the grey press highlight (switch rows do not highlight)
        g.save(); g.globalAlpha *= pr; g.fillStyle = T.press; g.beginPath();
        g.roundRect(box.x, r.y, box.w, r.h, [first ? S.rad : 0, first ? S.rad : 0, last ? S.rad : 0, last ? S.rad : 0]); g.fill(); g.restore();
      }
      let tx = box.x + S.inset;
      if (oneui && row.check !== undefined) {   // radio button on the left
        const on = checked === ri, rr = 11 * K; g.save(); g.lineWidth = 2 * K; g.strokeStyle = on ? T.acc : T.chev; g.beginPath(); g.arc(tx + rr, cy, rr, 0, TAU); g.stroke();
        if (on) { g.fillStyle = T.acc; g.beginPath(); g.arc(tx + rr, cy, rr * 0.55, 0, TAU); g.fill(); } g.restore(); tx += rr * 2 + 14 * K;
      }
      const hasIcon = !row.noicon && !row.action && (row.icon || row.color || (iconColor(row.label) && (!oneui || !page.back)));   // One UI sub-pages have no icons
      if (hasIcon && opt.drawTile) { opt.drawTile(g, tx + S.icon / 2, cy, S.icon, row.label, row.color || iconColor(row.label, oneui ? 'oneui' : 'ios'), row.icon); tx += S.icon + (oneui ? 16 : 12) * K; }
      const right = row.toggle !== undefined ? S.togW + 30 * K : (!oneui && row.value) ? 150 : (!oneui && row.check !== undefined) ? 50 : (!oneui && (row.to !== undefined || !row.action)) ? 36 : 16;
      const ink = row.action === 'red' ? T.red : row.action === 'blue' ? T.acc : T.ink, maxW = box.x + box.w - right - tx;
      const second = row.sub || (oneui ? row.value : null);
      if (second) {
        text(g, row.label, tx, cy - 11 * K, fit(g, row.label, S.text, 400, maxW), 400, ink);
        text(g, second, tx, cy + 12 * K, fit(g, second, S.small, 400, maxW), 400, oneui && row.value && !row.sub ? T.value : T.sub);
      } else text(g, row.label, tx, cy, fit(g, row.label, S.text, 400, maxW), 400, ink);
      const rx = box.x + box.w - S.inset;
      if (row.toggle !== undefined) {
        if (oneui && row.to !== undefined) { g.fillStyle = T.sep; g.fillRect(switchX(ui, box) - S.togW / 2 - 16 * K, cy - 14 * K, 1.5, 28 * K); }   // One UI: divider before a switch that also opens a page
        drawSwitch(g, S, T, switchX(ui, box), cy, iosToggle(ui, p, si, ri, t));
      } else if (!oneui && row.check !== undefined) { if (checked === ri) { g.save(); g.strokeStyle = T.acc; g.lineWidth = 3 * K; g.lineCap = 'round'; g.lineJoin = 'round'; g.beginPath(); g.moveTo(rx - 15 * K, cy); g.lineTo(rx - 9 * K, cy + 6 * K); g.lineTo(rx, cy - 7 * K); g.stroke(); g.restore(); } }
      else if (!oneui && (!row.action || row.to !== undefined)) {
        if (row.value) text(g, row.value, rx - 18 * K, cy, fit(g, row.value, S.text, 400, 140), 400, T.value, 'right');
        chevron(g, rx - 4 * K, cy, T.chev, K * 0.8);
      }
      if (!last) { g.fillStyle = T.sep; g.fillRect(oneui ? box.x + S.inset : tx, r.y + r.h - 0.5, box.x + box.w - (oneui ? S.inset : 0) - (oneui ? box.x + S.inset : tx), 1); }
    });
    L.foot.forEach((ln, i) => text(g, ln, S.mx + (oneui ? 10 : 16) * K, box.y + box.h + 8 * K + R(18 * K) * (i + 0.5), S.small, 400, T.sub));
  });
  g.restore();
  // the bar on top: iOS = status + nav bar, small title fading in once the large title scrolls away; One UI = status, plus a collapsed toolbar
  const nav = S.status + S.nav, collapse = oneui ? S.title - S.nav : S.title;
  const solid = big ? smooth((sy - collapse * (oneui ? 0.55 : 0.4)) / (collapse * (oneui ? 0.35 : 0.5))) : 1;
  if (!oneui || solid > 0) {
    g.save(); if (oneui) g.globalAlpha *= solid; g.fillStyle = T.bg; g.fillRect(0, 0, IOS_W, nav);
    if (!oneui && solid > 0) { g.save(); g.globalAlpha *= solid; g.fillStyle = T.sep; g.fillRect(0, nav - 0.5, IOS_W, 1); g.restore(); }
    const ny = S.status + S.nav / 2;
    if (oneui) {
      if (page.back) chevron(g, R(26 * K), ny, T.ink, K * 0.95, true);
      text(g, page.title || '', page.back ? R(48 * K) : S.mx + 10 * K, ny, fit(g, page.title || '', S.text + 2, 600, IOS_W * 0.6), 600, T.ink);
      if (page.search !== false) searchGlyph(g, IOS_W - R(30 * K), ny - 2, T.ink, K * 0.9);
    } else {
      if (!big || solid > 0) { g.save(); g.globalAlpha *= big ? solid : 1; text(g, page.title || '', IOS_W / 2, ny, fit(g, page.title || '', S.text, 600, IOS_W * 0.5), 600, T.ink, 'center'); g.restore(); }
      if (page.back) { chevron(g, 18 * K, ny, T.acc, K * 1.05, true); g.font = S.font(400, S.text); const lab = g.measureText(page.back).width > IOS_W * 0.27 ? 'Back' : page.back; text(g, lab, 28 * K, ny, S.text, 400, T.acc); }   // iOS says "Back" when the title is too long
    }
    g.restore();
  }
  if (oneui) { g.fillStyle = T.bg; g.fillRect(0, 0, IOS_W, S.status); }
  return sc.swipe;
}

/** Draw a phone-settings skin (iOS or One UI) on the 540 x 1170 screen (the caller sets the transform). opt.drawTile comes from uikit (icon tiles). */
export function iosDraw(g, ui, t, opt = {}) {
  const S = SK(ui), T = TH(ui), nav = iosNav(ui, t);
  g.save(); g.beginPath(); g.rect(0, 0, IOS_W, IOS_H); g.clip();
  let swipe = null;
  if (nav.anim) {   // push: the old page drifts left under a dimming veil, the new one slides in from the right (One UI: shorter drift, a fade)
    const { from, to, dir, k } = nav.anim, under = dir > 0 ? from : to, over = dir > 0 ? to : from, kk = dir > 0 ? k : 1 - k, oneui = S === SKINS.oneui;
    g.save(); g.translate(-IOS_W * (oneui ? 0.15 : 0.3) * kk, 0); drawPage(g, ui, under, t, opt); g.fillStyle = `rgba(0,0,0,${0.12 * kk})`; g.fillRect(0, 0, IOS_W, IOS_H); g.restore();
    g.save(); g.translate(IOS_W * (1 - kk) * (oneui ? 0.35 : 1), 0); if (oneui) g.globalAlpha *= smooth(kk / 0.7);
    g.shadowColor = 'rgba(0,0,0,0.18)'; g.shadowBlur = 24; g.fillStyle = T.bg; g.fillRect(0, 0, IOS_W, IOS_H); g.shadowBlur = 0; drawPage(g, ui, over, t, opt); g.restore();
  } else swipe = drawPage(g, ui, nav.page, t, opt);
  statusBar(g, ui, S, T);
  g.fillStyle = T.bar; g.beginPath(); g.roundRect(IOS_W / 2 - 67 * K, IOS_H - 13 * K, 134 * K, 5 * K, 2.5 * K); g.fill();   // home indicator / gesture bar
  const dot = (x, y, a, press) => { g.save(); g.globalAlpha *= a; const r = (21 - 4 * press) * K; g.fillStyle = T.touch; g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill(); g.strokeStyle = T.ring; g.lineWidth = 1.6 * K; g.stroke(); g.restore(); };
  if (swipe && opt.cursor !== false) dot(swipe.x, swipe.y, smooth(swipe.k / 0.15) * (1 - smooth((swipe.k - 0.8) / 0.2)), 0);
  const touch = opt.cursor === false ? null : iosTouch(ui, t);
  if (touch) {
    if (touch.ripple != null) { g.save(); g.globalAlpha *= (1 - touch.ripple) * 0.7; g.strokeStyle = T.ring; g.lineWidth = 2 * K; g.beginPath(); g.arc(touch.x, touch.y, (22 + touch.ripple * 26) * K, 0, TAU); g.stroke(); g.restore(); }
    dot(touch.x, touch.y, touch.alpha, touch.press);
  }
  g.restore();
}
