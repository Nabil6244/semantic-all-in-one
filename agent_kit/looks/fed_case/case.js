// fed_case parts: true-crime federal case files. Every part returns an HTML string in frame pixels (1920x1080) for
// the #h layer (`h.innerHTML = F.list(...) + F.chip(...)`), except map helpers (SVG for #s). Most take `k` (0..1) for
// their entry: feed them K.prog(t, K.when('word'), 0.5). The brand bug and the word captions are drawn for you on every
// scene (F.chrome, called by the page wrapper); a scene never draws its own captions.
import { P } from './palette.js';

const cl = (x) => Math.max(0, Math.min(1, x));
const eo = (k) => 1 - (1 - cl(k)) ** 3;
const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
/** Entry style: fade + rise (dy px) + optional scale from s0. */
export const ent = (k, dy = 30, s0 = 1) => { const e = eo(k); return `opacity:${e.toFixed(3)};transform:translateY(${((1 - e) * dy).toFixed(1)}px) scale(${(s0 + (1 - s0) * e).toFixed(4)});`; };
const box = (x, y, w, h, extra = '') => `position:absolute;left:${x}px;top:${y}px;${w ? `width:${w}px;` : ''}${h ? `height:${h}px;` : ''}${extra}`;
/** Words in `hl` (lowercase match, start of word) get the class (y = yellow, r = red). */
export function mark(text, hl = [], cls = 'y') {
  const want = hl.map((s) => String(s).toLowerCase());
  return esc(text).split(/(\s+)/).map((w) => {
    const c = w.toLowerCase().replace(/[^\p{L}\p{N}$%½]/gu, '');
    return c && want.some((h) => c.startsWith(h.replace(/[^\p{L}\p{N}$%½]/gu, ''))) ? `<span class="${cls}">${w}</span>` : w;
  }).join('');
}

// ---- small pieces -----------------------------------------------------------------------------------------------
/** Yellow tag chip (or red: {red: true}) at x, y. Text in CAPS: "~100 FBI AGENTS · 2 POLICE HEADQUARTERS". */
export const chip = (x, y, text, { k = 1, red = false, size = 30, anchor = 'left' } = {}) =>
  `<div class="chip${red ? ' red' : ''}" style="${box(x, y)}font-size:${size}px;${anchor === 'center' ? 'translate:-50% 0;' : ''}${ent(k, 14)}">${esc(text)}</div>`;
/** Small spaced mono kicker ("WHAT A JURY WILL HEAR", "SEIZED · PER THE ADVOCATE"). */
export const kicker = (x, y, text, { k = 1, c = P.yellow, size = 20, anchor = 'left' } = {}) =>
  `<div class="mono" style="${box(x, y)}font-size:${size}px;color:${c};opacity:.85;${anchor === 'center' ? 'translate:-50% 0;white-space:nowrap;' : ''}${ent(k, 8)}">${esc(text)}</div>`;
/** Short red rule (the decor lines at the corners of statement cards). */
export const rule = (x, y, w = 90, { k = 1, c = P.red } = {}) => `<div style="${box(x, y, w * eo(k), 4)}background:${c};"></div>`;

// ---- full-frame cards -------------------------------------------------------------------------------------------
/** Big centred statement: ["NOT A CARTEL.", "A DRUG TASK FORCE."] + optional yellow chip under it. hl words in red. */
export function statement(lines, { chip: c = '', k = 1, kc = 1, size = 120, hl = [], hlc = 'y', decor = true, y = 0 } = {}) {
  const L = Array.isArray(lines) ? lines : [lines];
  const fs = Math.min(size, Math.floor(1700 / Math.max(...L.map((l) => l.length * 0.52), 1)));
  const top = 540 - (L.length * fs * 1.0) / 2 - (c ? 40 : 0) + y;
  let o = `<div style="${box(0, top, 1920)}text-align:center;${ent(k, 40, 1.08)}">`
    + L.map((l) => `<div class="head" style="font-size:${fs}px">${mark(l, hl, hlc)}</div>`).join('') + '</div>';
  if (c) o += chip(960, top + L.length * fs + 34, c, { k: kc, anchor: 'center', size: 28 });
  if (decor) o += rule(150, 140, 110, { k }) + rule(1660, 940, 110, { k });
  return o;
}
/** A question card ("WHO WAS THE WHITE DEVIL?"): statement with red corner rules and a slow build. */
export const question = (lines, o = {}) => statement(lines, { size: 110, ...o });
/** Film title over a dark night road: "THE WHITE DEVIL" + mono sub ("A TRUE FEDERAL CASE · BRAND"). t moves the road. */
export function title(text, { sub = '', k = 1, t = 0 } = {}) {
  const dash = Array.from({ length: 9 }, (_, i) => { const p = ((i / 9) + t * 0.18) % 1, yy = 700 + p * p * 420, w = 4 + p * 16, hh = 10 + p * 70;
    return `<div style="${box(960 - w / 2, yy, w, hh)}background:${P.yellow};opacity:${(0.25 + p * 0.6).toFixed(2)}"></div>`; }).join('');
  return `<div style="${box(0, 0, 1920, 1080)}background:linear-gradient(#0b0d12 0%, #15171d 55%, #0a0a0b 100%)"></div>`
    + `<div style="${box(0, 690, 1920, 400)}background:linear-gradient(#141518, #0b0b0c);clip-path:polygon(47% 0,53% 0,100% 100%,0 100%)"></div>`
    + `<div style="${box(1420, 150, 70, 70)}border-radius:50%;background:#d8d6cf;box-shadow:0 0 60px rgba(255,255,240,.35)"></div>`
    + Array.from({ length: 14 }, (_, i) => `<div style="${box(i * 140 - 40, 560 + (i % 3) * 30, 160, 200)}background:#0b0c0f;clip-path:polygon(50% 0,100% 100%,0 100%)"></div>`).join('')
    + dash
    + `<div style="${box(0, 380, 1920)}text-align:center;${ent(k, 30, 1.1)}"><div class="head" style="font-size:150px">${esc(text)}</div>`
    + (sub ? `<div class="mono" style="font-size:20px;color:${P.yellow};margin-top:22px;opacity:.85">${esc(sub)}</div>` : '') + '</div>';
}
/** Numbered list: items appear as `shown` grows (0..n, fractional = the next one entering). Last item red. */
export function list(items, { kicker: kk = '', shown = items.length, x = 150, y = 0, size = 46, redLast = true } = {}) {
  const gap = size * 1.75, top = y || 540 - (items.length * gap) / 2;
  let o = kk ? kicker(x, top - 60, kk) : '';
  items.forEach((it, i) => {
    const k = cl(shown - i); if (k <= 0) return;
    const red = redLast && i === items.length - 1 && items.length > 1;
    o += `<div style="${box(x, top + i * gap)}display:flex;align-items:center;gap:26px;${ent(k, 0, 1)}transform:translateX(${((1 - eo(k)) * -40).toFixed(1)}px)">`
      + `<div class="head" style="width:${size * 1.25}px;height:${size * 1.25}px;display:flex;align-items:center;justify-content:center;font-size:${size * 0.8}px;background:${red ? P.red : P.yellow};color:${red ? '#fff' : P.yellowInk};text-shadow:none">${String(i + 1).padStart(2, '0')}</div>`
      + `<div class="head" style="font-size:${size}px">${esc(it)}</div></div>`;
  });
  return o;
}
/** Dark grid background with soft drifting yellow squares (date cards, chapter openers). t = scene time. */
export function grid(t = 0) {
  let o = `<div style="${box(0, 0, 1920, 1080)}background:#0d0d0e"></div>`;
  for (let i = 0; i < 26; i++) {
    const r = Math.sin(i * 91.7) * 0.5 + 0.5, r2 = Math.sin(i * 13.3) * 0.5 + 0.5;
    const x = (r * 1920 + t * (8 + r2 * 10)) % 1980 - 60, y = r2 * 1080, s = 60 + r * 120;
    o += `<div style="${box(x, y, s, s)}background:${i % 5 === 0 ? '#3a2d0c' : '#2a230f'};opacity:${(0.25 + r2 * 0.35).toFixed(2)};filter:blur(${(8 + r * 18).toFixed(0)}px)"></div>`;
  }
  for (let i = 1; i < 6; i++) o += `<div style="${box(i * 320, 0, 1, 1080)}background:#3b3115;opacity:.35"></div>`;
  for (let i = 1; i < 4; i++) o += `<div style="${box(0, i * 270, 1920, 1)}background:#3b3115;opacity:.35"></div>`;
  return o;
}
/** Huge date ("DECEMBER 15, 2016") with a yellow chip under it ("THURSDAY · HAMMOND · LOUISIANA"), on grid(t). */
export function date(text, { chip: c = '', k = 1, kc = 1, t = 0, bg = true } = {}) {
  const fs = Math.min(180, Math.floor(1700 / (String(text).length * 0.5)));
  return (bg ? grid(t) : '') + `<div style="${box(0, 540 - fs * 0.62, 1920)}text-align:center;${ent(k, 0, 1.25)}"><div class="head" style="font-size:${fs}px">${esc(text)}</div></div>`
    + (c ? chip(960, 540 + fs * 0.5, c, { k: kc, anchor: 'center', size: 28 }) : '');
}
/** Span of time: "FEB 2009 → JAN 2016" big, with a kicker above (the charges' window, a career, a scheme). */
export function span(a, b, { kicker: kk = '', k = 1, kb = 1, x = 960 } = {}) {
  return (kk ? kicker(x, 400, kk, { anchor: 'center' }) : '')
    + `<div style="${box(0, 450, 1920)}text-align:center;white-space:nowrap"><span class="head" style="font-size:130px;${ent(k, 20)}display:inline-block">${esc(a)}</span>`
    + `<span class="head y" style="font-size:110px;margin:0 40px;opacity:${eo(kb)};display:inline-block">→</span>`
    + `<span class="head" style="font-size:130px;${ent(kb, 20)}display:inline-block">${esc(b)}</span></div>` + rule(960 - 60, 640, 120, { k: kb });
}
/** Subject file: the cream dossier card for a person. photo = a real photo URL (K.file(...)) or '' for the silhouette
 *  (then the corner says NO PUBLIC PHOTO USED). facts: 2-3 short lines, each "WHAT · SOURCE". badge: "STAR AGENT". */
export function file({ name, aka = '', role = '', facts = [], badge = '', photo = '', k = 1, kb = 1, x = 140, y = 150, w = 1640, h = 680, label = 'SUBJECT FILE' } = {}) {
  const pw = Math.round(w * 0.3);
  const pic = photo ? `<div style="${box(0, 0, pw, h)}background:url('${photo}') center/cover;filter:grayscale(.35) contrast(1.05)"></div>`
    : `<div style="${box(0, 0, pw, h)}background:#ddd7ca"><div class="mono" style="${box(26, 22)}font-size:13px;color:#8a8578;letter-spacing:2px">NO PUBLIC PHOTO USED</div>`
      + `<div style="${box(pw / 2 - 90, h * 0.24, 180, 180)}border-radius:50%;background:#26262a"></div><div style="${box(pw / 2 - 150, h * 0.24 + 190, 300, 220)}border-radius:150px 150px 26px 26px;background:#26262a"></div></div>`;
  const bars = `<div style="${box(26, h - 46, pw - 52, 20)}background:repeating-linear-gradient(90deg,#3a3833 0 3px,transparent 3px 6px,#3a3833 6px 7px,transparent 7px 11px);opacity:.75"></div>`;
  return `<div style="${box(x, y, w, h)}background:${P.cream};box-shadow:0 30px 80px rgba(0,0,0,.6);${ent(k, 50, 0.96)}">`
    + pic + bars + `<div style="${box(pw, 0, 2, h)}background:${P.creamRule}"></div>`
    + `<div style="${box(pw + 70, 66, w - pw - 120)}color:${P.creamInk}">`
    + `<div class="mono" style="font-size:17px;color:${P.red};letter-spacing:3px">${esc(label)}</div>`
    + `<div class="head" style="font-size:${Math.min(120, Math.floor((w - pw - 140) / Math.max(6, name.length * 0.48)))}px;color:${P.creamInk};text-shadow:none;margin-top:14px">${esc(name)}</div>`
    + (aka ? `<div class="head" style="font-size:52px;color:${P.red};text-shadow:none;margin-top:6px">A.K.A. "${esc(aka)}"</div>` : '')
    + (role ? `<div class="mono" style="font-size:19px;color:#5b5850;margin-top:22px;letter-spacing:2px">${esc(role)}</div>` : '')
    + `<div style="margin-top:30px">` + facts.map((f, i) => `<div style="display:flex;gap:16px;align-items:center;font-size:26px;font-weight:800;text-transform:uppercase;letter-spacing:.5px;margin-top:12px;opacity:${eo(cl(k * 2 - 0.6 - i * 0.25))}"><span style="width:12px;height:12px;background:${P.red};flex:none"></span>${esc(f)}</div>`).join('') + `</div></div>`
    + (badge ? `<div class="head" style="${box(w - 360, h - 150, 0, 0)}width:auto;height:auto;padding:12px 22px;border:4px solid ${P.yellow};outline:2px solid ${P.yellow};outline-offset:5px;color:#9a7a07;text-shadow:none;font-size:46px;white-space:nowrap;transform:rotate(-2deg) scale(${(1 + (1 - eo(kb)) * 1.2).toFixed(3)});opacity:${eo(kb)}">${esc(badge)}</div>` : '')
    + '</div>';
}
/** Quote card: red quote marks, big condensed quote, yellow mono source under it. hl words yellow. */
export function quote(text, { source = '', k = 1, hl = [], size = 92 } = {}) {
  return `<div class="head r" style="${box(170, 230)}font-size:150px;line-height:1;${ent(k, 10)}">“</div>`
    + `<div style="${box(260, 330, 1400)}text-align:center;${ent(k, 30)}"><div class="head" style="font-size:${size}px;text-transform:none">${mark(text, hl)}</div>`
    + (source ? `<div class="mono" style="font-size:20px;color:${P.yellow};margin-top:34px;opacity:.85">${esc(source)}</div>` : '') + '</div>';
}
/** Verdict card: the cream comment box with a red top bar, "YOUR VERDICT · COMMENT BELOW", the question and an
 *  "Add a comment..." line (the audience question every few minutes). */
export function verdict(questionText, { k = 1, label = 'YOUR VERDICT · COMMENT BELOW' } = {}) {
  return `<div style="${box(330, 300, 1260, 0)}height:auto;background:${P.cream};box-shadow:0 30px 80px rgba(0,0,0,.6);border-top:10px solid ${P.red};padding:36px 50px 40px;${ent(k, 40, 0.95)}">`
    + `<div class="mono" style="font-size:16px;color:#6d6a61">${esc(label)}</div>`
    + `<div class="head" style="font-size:62px;color:${P.creamInk};text-shadow:none;text-transform:none;margin-top:14px;line-height:1.08">${esc(questionText)}</div>`
    + `<div style="display:flex;gap:14px;align-items:center;margin-top:26px;font-size:24px;color:#4a4842"><span style="width:26px;height:26px;border:3px solid #4a4842;border-radius:4px"></span>Add a comment...</div></div>`;
}
/** Chapter card: "CASE FILE · CHAPTER 02" + big title + red rules. */
export function chapter(n, text, { k = 1, t = 0, label = 'CASE FILE' } = {}) {
  return `<div style="${box(0, 430, 1920)}text-align:center;${ent(k, 20)}"><div class="mono" style="font-size:21px;color:${P.yellow}">${esc(label)} · CHAPTER ${String(n).padStart(2, '0')}</div>`
    + `<div style="width:${(380 * eo(k)).toFixed(0)}px;height:3px;background:${P.yellow};margin:16px auto 22px;opacity:.7"></div>`
    + `<div class="head" style="font-size:130px">${esc(text)}</div>`
    + `<div style="width:${(360 * eo(k * 1.3 - 0.3)).toFixed(0)}px;height:5px;background:${P.red};margin:20px auto 0"></div></div>`;
}
/** Flow of steps with arrows ("ARREST · PROPERTY TAKEN → CASE ENDS → WAIT ~1 YEAR → NOBODY ASKS → KEPT"). shown 0..n. */
export function flow(steps, { shown = steps.length, y = 470, redLast = true } = {}) {
  const n = steps.length, bw = Math.min(330, (1700 - (n - 1) * 70) / n), total = n * bw + (n - 1) * 70, x0 = 960 - total / 2;
  let o = '';
  steps.forEach((s, i) => {
    const k = cl(shown - i); if (k <= 0) return;
    const red = redLast && i === n - 1, x = x0 + i * (bw + 70);
    o += `<div class="head" style="${box(x, y, bw, 0)}height:auto;min-height:120px;display:flex;align-items:center;justify-content:center;text-align:center;font-size:${Math.min(46, bw / 6)}px;border:3px solid ${red ? P.red : P.yellow};background:rgba(0,0,0,.35);padding:10px;box-sizing:border-box;${ent(k, 20)}">${esc(s)}</div>`;
    if (i < n - 1 && shown - i > 0.6) o += `<div class="head" style="${box(x + bw + 14, y + 30)}font-size:52px;color:#cfcfcf;opacity:${eo((shown - i - 0.6) * 2)}">→</div>`;
  });
  return o;
}
/** Court document: a paper page (left) with a typed header, paragraphs (the indictment's own words), one highlighted
 *  sentence (hl = a phrase inside a paragraph; khl 0..1 sweeps the yellow marker), an optional red stamp ("FALSE",
 *  "SEALED", "GUILTY"), and on the right a kicker + big claim ("SWORN IN: NOV 24, 1997"). scroll 0..1 moves the page up. */
export function doc({ court = 'UNITED STATES DISTRICT COURT', caseNo = '', heading = '', paras = [], hl = '', khl = 1, stamp = '', kst = 1,
  side = null, k = 1, ks = 1, scroll = 0, x = 60, y = 50, w = 760 } = {}) {
  window.CAP_BOX = true;   // the caption gets a dark box so it reads over the white page
  const body = paras.map((p, i) => {
    let t = esc(p);
    if (hl && p.includes(hl)) {
      t = t.replace(esc(hl), `<span style="background:linear-gradient(90deg, ${P.highlight} ${(khl * 100).toFixed(1)}%, transparent ${(khl * 100).toFixed(1)}%)">${esc(hl)}</span>`);
    }
    return `<p style="margin:0 0 18px;text-indent:44px">${i + 1}. ${t}</p>`;
  }).join('');
  let o = `<div style="${box(x, y - scroll * 300, w, 0)}height:${1100 + scroll * 300}px;background:#f7f5ef;box-shadow:0 30px 80px rgba(0,0,0,.6);padding:46px 56px;box-sizing:border-box;color:#1c1c1c;font-family:'FC Serif',Georgia,serif;font-size:25px;line-height:1.42;font-weight:600;${ent(k, 60)}">`
    + (caseNo ? `<div style="font-family:Arial;font-size:15px;color:#2b4fa3;margin-bottom:18px">${esc(caseNo)}</div>` : '')
    + `<div style="text-align:center;font-weight:800;font-size:24px;letter-spacing:1px">${esc(court)}</div>`
    + (heading ? `<div style="text-align:center;font-weight:800;font-size:23px;margin:14px 0 26px;text-decoration:underline">${esc(heading)}</div>` : '<div style="height:24px"></div>')
    + body + '</div>';
  if (stamp) o += `<div class="head" style="${box(x + 70, y + 330)}font-size:96px;color:${P.red};text-shadow:none;border:6px solid ${P.red};padding:2px 18px;transform:rotate(-6deg) scale(${(1 + (1 - eo(kst)) * 1.6).toFixed(3)});opacity:${(0.88 * eo(kst)).toFixed(3)}">${esc(stamp)}</div>`;
  if (side) o += kicker(x + w + 90, 360, side.kicker || '', { k: ks, size: 18 })
    + `<div class="head" style="${box(x + w + 90, 420, 1920 - x - w - 180)}font-size:${side.size || 84}px;${ent(ks, 20)}">${mark(side.big || '', side.hl || [], 'y')}</div>`
    + rule(x + w + 90, 420 + (side.lines || 2) * (side.size || 84) + 20, 90, { k: ks });
  return o;
}
/** Big number: "$27,656" in yellow (count it with K.countUp), a red rule, a label and a dim mono sub line. */
export function bigNum(value, { label = '', sub = '', k = 1, c = P.yellow, size = 210 } = {}) {
  return `<div style="${box(0, 300, 1920)}text-align:center;${ent(k, 0, 1.15)}"><div class="head" style="font-size:${size}px;color:${c}">${esc(value)}</div>`
    + `<div style="width:${(520 * eo(k)).toFixed(0)}px;height:4px;background:${P.red};margin:26px auto 30px"></div>`
    + (label ? `<div class="head" style="font-size:62px">${esc(label)}</div>` : '')
    + (sub ? `<div class="mono" style="font-size:17px;color:#5c5c62;margin-top:16px">${esc(sub)}</div>` : '') + '</div>';
}
/** Two numbers side by side (then vs now, claimed vs real, them vs him): a = {value, label}, b = {value, label, red}. */
export function versus(a, b, { kicker: kk = '', k = 1, kb = 1 } = {}) {
  const one = (o, x, kk2, red) => `<div style="${box(x, 360, 760)}text-align:center;${ent(kk2, 30)}"><div class="head" style="font-size:150px;color:${red ? P.red : P.yellow}">${esc(o.value)}</div>`
    + `<div class="head" style="font-size:48px;margin-top:20px">${esc(o.label)}</div></div>`;
  return (kk ? kicker(960, 250, kk, { anchor: 'center' }) : '') + one(a, 160, k, a.red) + `<div style="${box(959, 350, 2, 360 * eo(kb))}background:#3a3a40"></div>`
    + `<div class="head" style="${box(910, 470)}font-size:60px;color:#666;opacity:${eo(kb)}">VS</div>` + one(b, 1000, kb, b.red !== false);
}
/** Org chart: the leader box in the middle (yellow border) and name cards around it (cream), dashed yellow links.
 *  center = {name, role}; nodes = [{name, sub, tag}] (up to 6); shown 0..n brings the nodes in one by one. */
export function org(center, nodes, { kicker: kk = '', k = 1, shown = nodes.length } = {}) {
  const slots = [[40, 60], [1450, 60], [40, 760], [1450, 760], [40, 410], [1450, 410]], cw = 430, ch = 120, cx = 960, cy = 540;
  let lines = '', cards = '';
  nodes.slice(0, 6).forEach((n, i) => {
    const kk2 = cl(shown - i); if (kk2 <= 0) return;
    const [x, y] = slots[i], ax = x < 900 ? x + cw : x, ay = y + ch / 2;
    lines += `<line x1="${ax}" y1="${ay}" x2="${ax + (cx - ax) * eo(kk2)}" y2="${ay + (cy - ay) * eo(kk2)}" stroke="${P.yellow}" stroke-width="3" stroke-dasharray="10 9" opacity=".8"/>`;
    cards += `<div style="${box(x, y, cw, ch)}background:${P.cream};box-shadow:0 14px 40px rgba(0,0,0,.5);padding:16px 22px;box-sizing:border-box;${ent(kk2, 20)}">`
      + `<div class="mono" style="font-size:13px;color:#6d6a61">${esc(n.tag || `PERSON ${i + 1}`)}</div><div class="head" style="font-size:42px;color:${P.creamInk};text-shadow:none">${esc(n.name)}</div>`
      + (n.sub ? `<div class="mono" style="font-size:12px;color:#6d6a61;letter-spacing:2px">${esc(n.sub)}</div>` : '') + '</div>';
  });
  return (kk ? kicker(40, 20, kk, { size: 16 }) : '') + `<svg width="1920" height="1080" style="position:absolute;left:0;top:0">${lines}</svg>` + cards
    + `<div style="${box(cx - 230, cy - 80, 460, 0)}height:auto;border:4px solid ${P.yellow};background:#141416;padding:14px 20px;box-sizing:border-box;text-align:center;${ent(k, 0, 0.9)}">`
    + `<div class="mono" style="font-size:13px;color:${P.mute}">${esc(center.role || 'LEADER')}</div><div class="head" style="font-size:50px">${esc(center.name)}</div></div>`;
}
/** Photo card for a real person or place: the photo framed on the left/right with a name plate and a source line. */
export function photo(url, { name = '', role = '', source = '', side = 'left', k = 1, kn = 1, w = 820, h = 760 } = {}) {
  const x = side === 'left' ? 150 : 1920 - 150 - w, y = 540 - h / 2;
  return `<div style="${box(x, y, w, h)}background:url('${url}') center/cover;box-shadow:0 30px 80px rgba(0,0,0,.6);outline:3px solid ${P.yellow};outline-offset:10px;${ent(k, 40, 0.97)}"></div>`
    + `<div style="${box(side === 'left' ? x + w + 90 : 150, 430, 820)}${ent(kn, 20)}"><div class="head" style="font-size:96px">${esc(name)}</div>`
    + (role ? `<div class="chip" style="margin-top:20px;font-size:30px">${esc(role)}</div>` : '')
    + (source ? `<div class="mono" style="font-size:15px;color:${P.mute};margin-top:22px">${esc(source)}</div>` : '') + '</div>';
}
/** Newspaper headline clipping: outlet + date + the headline (hl words underlined red). */
export function headline({ outlet, dateText = '', text, hl = [], k = 1, rot = -1.5 } = {}) {
  return `<div style="${box(310, 280, 1300, 0)}height:auto;background:#f4f1e8;padding:40px 56px 50px;box-shadow:0 30px 80px rgba(0,0,0,.6);transform:rotate(${rot}deg);color:#151515;${ent(k, 50)}">`
    + `<div style="font-family:'FC Serif',Georgia,serif;font-weight:700;font-size:40px;border-bottom:3px solid #151515;padding-bottom:10px;display:flex;justify-content:space-between;align-items:baseline">${esc(outlet)}<span class="mono" style="font-size:16px;color:#6a675e">${esc(dateText)}</span></div>`
    + `<div style="font-family:'FC Serif',Georgia,serif;font-weight:700;font-size:64px;line-height:1.1;margin-top:26px">${mark(text, hl, 'r')}</div></div>`;
}
/** The channel's subscribe moment: brand logo, tagline, and a SUBSCRIBE button that turns to SUBSCRIBED ✓ (kc 0..1). */
export function subscribe({ brand = (window.BRAND || 'CASE FILES'), tagline = 'REAL FEDERAL CASES · REAL COURT FILES · REAL NUMBERS', k = 1, kc = 0, t = 0 } = {}) {
  const [a, ...rest] = String(brand).toUpperCase().split(' ');
  const on = kc >= 0.5;
  return grid(t) + `<div style="${box(0, 360, 1920)}text-align:center;${ent(k, 20)}"><span class="head" style="font-size:96px">${esc(a)}</span>`
    + (rest.length ? `<span class="head" style="font-size:96px;background:${P.red};padding:0 18px;margin-left:24px">${esc(rest.join(' '))}</span>` : '')
    + `<div class="mono" style="font-size:20px;color:${P.yellow};margin-top:26px">${esc(tagline)}</div>`
    + `<div class="head" style="display:inline-block;margin-top:40px;padding:14px 36px;font-size:54px;background:${on ? '#3a3a3e' : P.red};transform:scale(${(1 - Math.sin(Math.PI * cl(kc * 2)) * 0.06).toFixed(3)})">${on ? 'SUBSCRIBED ✓' : 'SUBSCRIBE'}</div></div>`;
}

// ---- footage overlays (pages that start with `// overlay`) ------------------------------------------------------
/** News footage dressing (real TV news clips from kit `news`): the source line top left ("● NEWS  WDSU · DEC 15, 2016 · FBI SPOKESMAN"), thin corner
 *  brackets, and chips (chip yellow, chip2 red) under the source line, clear of the station's lower third (top: false puts them
 *  bottom left, for clips without one). source/dateText come from media/news.json (channel, upload date). */
export function news({ source = '', dateText = '', who = '', chip: c = '', chip2 = '', k = 1, kc = 1, kc2 = 1, live = true, frame = true, top = true } = {}) {
  window.CAP_BOX = true;   // real news has its own tickers and lower thirds at the bottom: the caption gets a dark box
  const meta = [source, dateText, who].filter(Boolean).map(esc).join(' · ');
  let o = `<div style="${box(0, 0, 1920, 1080)}box-shadow:inset 0 0 220px rgba(0,0,0,.65)"></div>`;
  if (frame) {
    const b = (x, y, sx, sy) => `<div style="${box(x, y, 60, 60)}border-${sy}:3px solid ${P.yellow};border-${sx}:3px solid ${P.yellow};opacity:.75"></div>`;
    o += b(70, 70, 'left', 'top') + b(1790, 70, 'right', 'top') + b(70, 950, 'left', 'bottom') + b(1790, 950, 'right', 'bottom');
  }
  o += `<div class="mono" style="${box(80, 30)}font-size:17px;color:#d9d9d9;display:flex;gap:16px;align-items:center;opacity:${eo(k)}">`
    + (live ? `<span style="background:${P.red};color:#fff;padding:3px 10px;letter-spacing:2px">● NEWS</span>` : '') + `<span style="opacity:.8">${meta}</span></div>`;
  const cy = top ? 96 : 830;   // top: clear of the station's own lower third
  if (c) o += chip(110, cy, c, { k: kc, size: 32 });
  if (chip2) o += chip(110, cy + (top ? 62 : -70), chip2, { k: kc2, red: true, size: 28 });
  return o;
}
/** Lower third over footage: name in condensed caps + role, on a dark bar with a yellow edge. */
export const lowerThird = (name, role = '', { k = 1 } = {}) =>
  `<div style="${box(110, 790, 0, 0)}width:auto;height:auto;background:rgba(12,12,13,.86);border-left:8px solid ${P.yellow};padding:14px 30px 16px;${ent(k, 0)}transform:translateX(${((1 - eo(k)) * -60).toFixed(1)}px)">`
  + `<div class="head" style="font-size:52px">${esc(name)}</div>${role ? `<div class="mono" style="font-size:17px;color:${P.yellow};margin-top:6px">${esc(role)}</div>` : ''}</div>`;
/** "Reconstruction" / "File footage (not this case)" tag, top left in mono, for stock or illustrative footage. */
export const fileTag = (text = 'FILE · STOCK FOOTAGE (NOT THIS CASE)', { k = 1 } = {}) =>
  `<div class="mono" style="${box(80, 30)}font-size:16px;color:#cfcfcf;opacity:${(0.75 * eo(k)).toFixed(2)}">● ${esc(text)}</div>`;

// ---- maps: use geo_brief's B.map / B.pin / B.route in svg #s with these colours ------------------------------------
export const MAP = { land: P.land, border: P.border, water: P.water, glowC: P.yellow };

// ---- chrome: brand bug + word captions, drawn by the page wrapper on every scene --------------------------------
const STOP = new Set(('the a an and or but of to in on at for with from that this these those is are was were be been it its they them their there then than '
  + 'when what which who whom his her he she we our us not no so as by up down out into over just even more most very can could would should will has have had do '
  + 'does did about after before while also all any each every some one only like how why here where until i you your my me him himself herself itself if').split(' '));
const NUMW = /^(\$?\d[\d,.]*%?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion)$/i;
let _chunks = null;
function chunks() {
  if (_chunks) return _chunks;
  const W = window.WORDS || [], out = [];
  let cur = [];
  W.forEach((w, i) => {
    cur.push(w);
    const nx = W[i + 1], end = /[.,;:?!]$/.test(w.w);
    if (!nx || cur.length >= 5 || (end && cur.length >= 2) || (nx && nx.s - w.e > 0.45)) { out.push(cur); cur = []; }
  });
  _chunks = out.map((c, i) => {
    const clean = (s) => s.replace(/[^\p{L}\p{N}$%']/gu, '');
    let pick = c.filter((w) => NUMW.test(clean(w.w)));
    if (!pick.length) pick = c.filter((w, j) => j > 0 && /^[A-Z]/.test(clean(w.w)) && !STOP.has(clean(w.w).toLowerCase()));
    if (!pick.length) pick = [...c].filter((w) => !STOP.has(clean(w.w).toLowerCase()) && clean(w.w).length >= 5).sort((a, b) => clean(b.w).length - clean(a.w).length).slice(0, 1);
    return { s: c[0].s, e: out[i + 1] ? out[i + 1][0].s : c[c.length - 1].e + 0.6, words: c, hl: new Set(pick.slice(0, 2)) };
  });
  return _chunks;
}
export function captionHtml(t) {
  const c = chunks().find((x) => t >= x.s - 0.05 && t < x.e);
  if (!c) return '';
  const box_ = window.CAP_BOX ? 'background:rgba(10,10,11,.72);padding:6px 18px;' : '';
  return `<div style="position:absolute;left:0;right:0;bottom:${window.CAP_Y ?? 58}px;text-align:center"><span style="${box_}font-family:'FC Sans',Arial;font-weight:800;font-size:40px;color:#fff;`
    + `text-shadow:0 2px 6px rgba(0,0,0,.95),0 0 22px rgba(0,0,0,.8)">`
    + c.words.map((w) => (c.hl.has(w) ? `<span style="color:${P.yellow}">${esc(w.w)}</span>` : esc(w.w))).join(' ') + '</span></div>';
}
export function bugHtml() {
  const [a, ...rest] = String(window.BRAND || 'CASE FILES').toUpperCase().split(' ');
  return `<div style="position:absolute;right:42px;top:24px;font-family:'FC Head',Impact;font-size:27px;letter-spacing:.5px;color:#fff;opacity:.92">${esc(a)}`
    + (rest.length ? ` <span style="background:${P.red};padding:0 7px">${esc(rest.join(' '))}</span>` : '') + '</div>';
}
/** Called by the page wrapper after every renderAt(t). window.NO_CAPTIONS / window.NO_BUG turn a part off. */
export function chrome(t) {
  let el = document.getElementById('fcChrome');
  if (!el) { el = document.createElement('div'); el.id = 'fcChrome'; el.style.cssText = 'position:absolute;inset:0;pointer-events:none;z-index:50'; document.body.appendChild(el); }
  el.innerHTML = (window.NO_BUG ? '' : bugHtml()) + (window.NO_CAPTIONS ? '' : captionHtml(t));
}
