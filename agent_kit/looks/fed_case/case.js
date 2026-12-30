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
  const slots = [[150, 150], [1340, 150], [150, 740], [1340, 740], [150, 445], [1340, 445]], cw = 430, ch = 120, cx = 960, cy = 540;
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
export function subscribe({ ground = true, brand = (window.BRAND || 'CASE FILES'), tagline = 'REAL FEDERAL CASES · REAL COURT FILES · REAL NUMBERS', k = 1, kc = 0, t = 0 } = {}) {
  const [a, ...rest] = String(brand).toUpperCase().split(' ');
  const on = kc >= 0.5;
  return (ground ? grid(t) : '') + `<div style="${box(0, 360, 1920)}text-align:center;${ent(k, 20)}"><span class="head" style="font-size:96px">${esc(a)}</span>`
    + (rest.length ? `<span class="head" style="font-size:96px;background:${P.red};padding:0 18px;margin-left:24px">${esc(rest.join(' '))}</span>` : '')
    + `<div class="mono" style="font-size:20px;color:${P.yellow};margin-top:26px">${esc(tagline)}</div>`
    + `<div class="head" style="display:inline-block;margin-top:40px;padding:14px 36px;font-size:54px;background:${on ? '#3a3a3e' : P.red};transform:scale(${(1 - Math.sin(Math.PI * cl(kc * 2)) * 0.06).toFixed(3)})">${on ? 'SUBSCRIBED ✓' : 'SUBSCRIBE'}</div></div>`;
}

// ---- the second set (2026-12-24, from three full reference films) -------------------------------------------------
/** Frame for a scene rendered with "inset": true (the news clip sits in a window, 1500x844 at 210,78): the look of every
 *  SOUND BITE: hairline yellow border, "● NEWS" source line, who is speaking. The clip keeps its own sound and captions. */
export function newsFrame({ source = '', dateText = '', who = '', role = '', chip: c = '', k = 1, kw = 1, kc = 1 } = {}) {
  const meta = [source, dateText].filter(Boolean).map(esc).join(' · ');
  return `<div style="${box(208, 76, 1500, 844)}border:2px solid ${P.yellow};opacity:${(0.85 * eo(k)).toFixed(2)};box-shadow:0 0 0 1px #000, 0 30px 90px rgba(0,0,0,.7)"></div>`
    + `<div class="mono" style="${box(210, 36)}font-size:17px;color:#d9d9d9;display:flex;gap:16px;align-items:center;opacity:${eo(k)}"><span style="background:${P.red};color:#fff;padding:3px 10px;letter-spacing:2px">● NEWS</span><span style="opacity:.85">${meta}</span></div>`
    + (who ? `<div style="${box(236, 104)}width:auto;background:rgba(12,12,13,.88);border-left:8px solid ${P.yellow};padding:10px 24px 12px;${ent(kw, 0)}transform:translateX(${((1 - eo(kw)) * -50).toFixed(1)}px)"><div class="head" style="font-size:40px">${esc(who)}</div>${role ? `<div class="mono" style="font-size:15px;color:${P.yellow};margin-top:4px">${esc(role)}</div>` : ''}</div>` : '')
    + (c ? chip(960, 852, c, { k: kc, anchor: 'center', size: 32 }) : '');
}
/** Warm light leak over the first moments of a card (t = scene time): the reference's cut accent. */
export const leak = (t, { at = 0, dur = 0.7, side = 'left', op = 0.75 } = {}) => {
  const k = (t - at) / dur; if (k < 0 || k > 1) return '';
  const x = side === 'left' ? -900 + k * 1500 : 1500 - k * 1500;
  return `<div style="${box(x, -200, 1500, 1500)}background:radial-gradient(ellipse at center, rgba(255,120,40,${(op * (1 - k)).toFixed(3)}) 0%, rgba(224,50,43,${(op * 0.6 * (1 - k)).toFixed(3)}) 35%, transparent 68%);mix-blend-mode:screen"></div>`;
};
/** Film title on a dark brick wall found by a moving flashlight. t = scene time, d = scene length. */
export function titleWall(text, { sub = '', k = 1, t = 0, d = 4 } = {}) {
  const p = cl(t / d), lx = 520 + p * 900, ly = 470 + Math.sin(p * 5) * 60;
  let wall = '';
  for (let r = 0; r < 14; r++) for (let c = -1; c < 13; c++) {
    const v = Math.sin(r * 12.9 + c * 78.2) * 0.5 + 0.5;
    wall += `<div style="${box(c * 164 + (r % 2) * 82, r * 80, 158, 74)}background:rgb(${Math.round(58 + v * 26)},${Math.round(44 + v * 18)},${Math.round(34 + v * 12)});border-radius:3px"></div>`;
  }
  return `<div style="${box(0, 0, 1920, 1080)}background:#0b0a09;overflow:hidden">${wall}</div>`
    + `<div style="${box(0, 0, 1920, 1080)}background:radial-gradient(circle at ${lx.toFixed(0)}px ${ly.toFixed(0)}px, rgba(255,214,140,.16) 0, rgba(8,8,9,.72) 420px, rgba(6,6,7,.965) 760px)"></div>`
    + `<div style="${box(0, 380, 1920)}text-align:center;${ent(k, 0, 1.18)}"><div class="head" style="font-size:${Math.min(170, Math.floor(1760 / Math.max(8, text.length * 0.5)))}px">${esc(text)}</div>`
    + (sub ? `<div class="mono" style="font-size:21px;color:${P.yellow};margin-top:26px">${esc(sub)}</div>` : '') + '</div>';
}
/** How it was done, step by step: boxes that get a red X as each step is said (`shown` 0..n); the coming ones stay dim. */
export function checklist(items, { kicker: kk = '', shown = 0, x = 330, size = 62 } = {}) {
  const gap = size * 2, top = 540 - (items.length * gap) / 2 + 20;
  return (kk ? kicker(x, top - 80, kk) : '') + items.map((it, i) => {
    const k = cl(shown - i), e = eo(k);
    return `<div style="${box(x, top + i * gap)}display:flex;align-items:center;gap:34px;opacity:${(0.2 + 0.8 * e).toFixed(2)}">`
      + `<svg width="${size}" height="${size}" viewBox="0 0 60 60"><rect x="3" y="3" width="54" height="54" fill="none" stroke="${k > 0 ? P.red : '#77757c'}" stroke-width="4"/>`
      + `<path d="M15 15 L45 45" stroke="${P.red}" stroke-width="7" stroke-dasharray="43" stroke-dashoffset="${(43 * (1 - cl(k * 2))).toFixed(1)}"/><path d="M45 15 L15 45" stroke="${P.red}" stroke-width="7" stroke-dasharray="43" stroke-dashoffset="${(43 * (1 - cl(k * 2 - 1))).toFixed(1)}"/></svg>`
      + `<div class="head" style="font-size:${size}px;white-space:nowrap">${esc(it)}</div></div>`;
  }).join('');
}
/** Line-up of people [{name, role, photo?, stamp?}] (2-8): photo or silhouette against a height chart; red stamps land as `stamped` grows. */
export function lineup(people, { kicker: kk = '', shown = people.length, stamped = 0, y = 250 } = {}) {
  const n = people.length, w = Math.min(420, (1640 - (n - 1) * 34) / n), hh = Math.min(500, w * 1.22), x0 = 960 - (n * w + (n - 1) * 34) / 2;
  return (kk ? kicker(960, y - 74, kk, { anchor: 'center' }) : '') + people.map((p, i) => {
    const k = cl(shown - i); if (k <= 0) return '';
    const ks = p.stamp ? cl(stamped - i) : 0, x = x0 + i * (w + 34);
    const bg = p.photo ? `background:url('${p.photo}') ${p.pos || 'center'}/${p.fit || 'cover'} #26262a;filter:grayscale(.3) contrast(1.06)` : `background:repeating-linear-gradient(#d9d4c8 0 ${(hh / 6 - 3).toFixed(1)}px,#b9b3a4 0 ${(hh / 6).toFixed(1)}px)`;
    return `<div style="${box(x, y, w, hh)}${ent(k, 46)}"><div style="${box(0, 0, w, hh)}overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,.6);${bg}">`
      + (p.photo ? '' : `<div style="${box(w * 0.3, hh * 0.2, w * 0.4, w * 0.4)}border-radius:50%;background:#232327"></div><div style="${box(w * 0.14, hh * 0.2 + w * 0.43, w * 0.72, hh)}border-radius:${w * 0.34}px ${w * 0.34}px 0 0;background:#232327"></div>`) + '</div>'
      + (ks > 0 ? `<div class="head" style="${box(w / 2, hh * 0.56)}translate:-50% 0;white-space:nowrap;font-size:${Math.min(64, w / 5.4).toFixed(0)}px;background:${P.red};padding:4px 16px;text-shadow:none;transform:rotate(-5deg) scale(${(1 + (1 - eo(ks)) * 1.4).toFixed(3)});opacity:${eo(ks)}">${esc(p.stamp)}</div>` : '')
      + `<div class="head" style="${box(-20, hh + 20, w + 40)}text-align:center;font-size:${Math.min(50, w / 7).toFixed(0)}px">${esc(p.name)}</div>`
      + (p.role ? `<div class="mono" style="${box(-20, hh + 28 + Math.min(50, w / 7), w + 40)}text-align:center;font-size:${Math.min(17, w / 20).toFixed(0)}px;letter-spacing:1px;color:${P.yellow}">${esc(p.role)}</div>` : '') + '</div>';
  }).join('');
}
/** A wall of small people, one per person / conviction (n up to 400): `lit` of them (0..n) turn yellow. The big number sits on the left. */
export function crowd(n, { lit = 0, label = '', sub = '', value = null, k = 1 } = {}) {
  const cols = Math.ceil(Math.sqrt(n * 1.15)), rows = Math.ceil(n / cols), W0 = 980, H0 = 760, cw = W0 / cols, chh = Math.min(H0 / rows, cw * 1.5), x0 = 850, y0 = 520 - (rows * chh) / 2;
  let g = '';
  for (let i = 0; i < n; i++) {
    const c = i % cols, r = Math.floor(i / cols), x = x0 + (c + 0.5) * cw, y = y0 + (r + 0.5) * chh, u = Math.min(cw, chh * 0.7) * 0.5, on = cl(lit - i);
    const col = on > 0 ? P.yellow : '#3a3a41', s = 1 + Math.sin(Math.PI * on) * 0.35;
    g += `<g transform="translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(${s.toFixed(2)})" fill="${col}"><circle cy="${(-u * 0.62).toFixed(1)}" r="${(u * 0.42).toFixed(1)}"/><path d="M${(-u * 0.72).toFixed(1)} ${(u * 0.95).toFixed(1)} a${(u * 0.72).toFixed(1)} ${(u * 0.95).toFixed(1)} 0 0 1 ${(u * 1.44).toFixed(1)} 0 Z"/></g>`;
  }
  return `<svg width="1920" height="1080" style="position:absolute;left:0;top:0;opacity:${eo(k)}">${g}</svg><div style="${box(110, 330, 690)}${ent(k, 24)}"><div class="head y" style="font-size:250px">${esc(value ?? Math.round(lit))}</div>`
    + `<div style="width:300px;height:5px;background:${P.red};margin:16px 0 24px"></div><div class="head" style="font-size:60px;line-height:1.08">${esc(label)}</div>` + (sub ? `<div class="mono" style="font-size:17px;color:${P.mute};margin-top:20px;letter-spacing:2px">${esc(sub)}</div>` : '') + '</div>';
}
/** Timeline: a red line that grows through dated events [{date, text, red?}] (3-6); shown 0..n. */
export function timeline(events, { kicker: kk = '', shown = events.length } = {}) {
  const n = events.length, x0 = 290, gap = 1340 / Math.max(1, n - 1), y = 520, tip = x0 + gap * Math.max(0, Math.min(n - 1, shown - 1));
  return (kk ? kicker(120, 150, kk) : '') + `<div style="${box(x0, y - 2, 1340, 4)}background:#303036"></div><div style="${box(x0, y - 4, Math.max(0, tip - x0), 8)}background:${P.red}"></div>`
    + events.map((e, i) => { const k = cl(shown - i); if (k <= 0) return ''; const x = x0 + i * gap, up = i % 2 === 0, w = Math.min(420, gap * 1.5);
      return `<div style="${box(x - 15, y - 15, 30, 30)}border-radius:50%;background:${e.red ? P.red : P.yellow};box-shadow:0 0 0 8px rgba(245,197,24,.16);transform:scale(${eo(k).toFixed(3)})"></div><div style="${box(x - 1, up ? y - 90 : y + 20, 3, 70)}background:#55555c;opacity:${eo(k)}"></div>`
        + `<div style="${box(Math.max(110, Math.min(1810 - w, x - w / 2)), up ? y - 286 : y + 100, w)}height:190px;display:flex;flex-direction:column;justify-content:${up ? 'flex-end' : 'flex-start'};text-align:center;${ent(k, up ? -20 : 20)}"><div class="head" style="font-size:58px;color:${e.red ? P.red : P.yellow}">${esc(e.date)}</div><div class="head" style="font-size:32px;margin-top:12px;line-height:1.12">${esc(e.text)}</div></div>`; }).join('');
}
/** A real picture from the case behind a card (a cell, the courthouse, the street), dark and grey, slowly moving: put it FIRST in h.innerHTML
 *  so number, quote, versus and statement cards never sit on plain black. url = K.file('<still cut from a report>'); light 0.3-0.5. */
export function back(t, url, { light = 0.4, zoom = 0.0065, x = 5, blur = 1.5 } = {}) {
  return `<div style="position:absolute;inset:-50px;overflow:hidden"><div style="position:absolute;inset:0;background:url('${url}') center/cover;filter:grayscale(.8) contrast(1.15) brightness(${light}) blur(${blur}px);transform:scale(${(1.05 + zoom * t).toFixed(4)}) translateX(${(-x * t).toFixed(1)}px)"></div><div style="position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,rgba(9,9,11,.25),rgba(9,9,11,.82))"></div></div>`;
}
/** Backs that CUT with the words: list = [[time, url], ...] (the first at 0); each new picture lands with a small push. Use on lists, receipts,
 *  "pay / refuse" cards and the subscribe card, so a card longer than 4 s never sits on one picture. */
export function backs(t, list, opts = {}) {
  let i = 0;
  while (i + 1 < list.length && t >= list[i + 1][0]) i++;
  const q = t - list[i][0], push = i ? 1 + 0.07 * Math.exp(-q * 7) : 1;
  return `<div style="position:absolute;inset:0;transform:scale(${push.toFixed(4)})">${back(q, list[i][1], { zoom: 0.014, x: i % 2 ? -9 : 9, ...opts })}</div>`;
}
/** One full-frame picture as a scene of its own: a painted reconstruction (tag 'ILLUSTRATION') or a sharp real photo (tag = its source).
 *  from / to = {x, y, z}: the camera, x / y in % of the picture (what to look at), z = zoom. dark 0..1 = the shade. d = scene length. */
export function picture(t, url, { tag = 'ILLUSTRATION', from = { x: 50, y: 50, z: 1.06 }, to = { x: 50, y: 50, z: 1.2 }, d = 5, dark = 0.22, mono = 0 } = {}) {
  const q = Math.min(1.25, t / Math.max(1, d)), m = (i) => from[i] + (to[i] - from[i]) * q, push = 1 + 0.05 * Math.exp(-t * 7), z = m('z') * push;
  const tx = Math.max(-(z - 1) * 50, Math.min((z - 1) * 50, (50 - m('x')) * z)), ty = Math.max(-(z - 1) * 50, Math.min((z - 1) * 50, (50 - m('y')) * z));
  return `<div style="position:absolute;inset:0;overflow:hidden;background:#0b0b0d"><img src="${url}" style="position:absolute;width:100%;height:100%;object-fit:cover;transform:translate(${tx.toFixed(3)}%,${ty.toFixed(3)}%) scale(${z.toFixed(5)});filter:contrast(1.06) saturate(${mono ? 0 : 0.88}) brightness(${(1 - dark * 0.55).toFixed(3)})">
    <div style="position:absolute;inset:0;background:linear-gradient(0deg,rgba(8,8,10,${(0.55 + dark).toFixed(2)}) 0%,rgba(8,8,10,0) 34%),radial-gradient(ellipse at 50% 45%,rgba(0,0,0,0) 52%,rgba(0,0,0,.5) 100%)"></div>
    ${tag ? `<div class="mono" style="position:absolute;left:44px;top:36px;font-size:18px;letter-spacing:3px;color:#fff;background:rgba(10,10,12,.78);padding:7px 14px">${esc(tag)}</div>` : ''}</div>`;
}
/** A small real photo from the case file (too small for the full frame): a white-bordered print on its own blurred dark enlargement, with its source. */
export function evidence(t, url, { source = '', k = 1, w = 1130, ratio = 0.72, rot = -1.2, x = 0 } = {}) {
  const e = eo(k), z = 1 + 0.012 * t, ph = Math.round(w * ratio);
  return `<div style="position:absolute;inset:0;overflow:hidden;background:#0b0b0d"><img src="${url}" style="position:absolute;inset:-60px;width:2040px;height:1200px;object-fit:cover;filter:blur(26px) brightness(.36) saturate(.7);transform:scale(${(1.06 + 0.01 * t).toFixed(4)})">
    <div style="position:absolute;left:${960 + x - w / 2}px;top:${470 - ph / 2}px;width:${w}px;height:${ph}px;border:12px solid #f1ede4;box-shadow:0 30px 80px rgba(0,0,0,.75);overflow:hidden;opacity:${e.toFixed(3)};transform:rotate(${(rot * (1.6 - 0.6 * e)).toFixed(3)}deg) scale(${((1.12 - 0.12 * e) * (1 + 0.006 * t)).toFixed(5)})"><img src="${url}" style="width:100%;height:100%;object-fit:cover;transform:scale(${z.toFixed(5)});filter:contrast(1.05)"></div>
    ${source ? `<div class="mono" style="position:absolute;left:44px;top:36px;font-size:18px;letter-spacing:3px;color:#fff;background:rgba(10,10,12,.78);padding:7px 14px">${esc(source)}</div>` : ''}</div>`;
}
/** The bill: a printed receipt whose lines [{label, value}] print one by one (shown 0..n), then the total slams in (kt). */
export function receipt(lines, { head = 'THE BILL', total = '', totalLabel = 'TOTAL', source = '', shown = lines.length, kt = 0, k = 1 } = {}) {
  const w = 1060, h = 250 + lines.length * 92 + 210, y = 500 - h / 2;
  return `<div style="${box(960 - w / 2, y, w, h)}background:#f3efe4;color:#1b1a18;box-shadow:0 40px 100px rgba(0,0,0,.7);${ent(k, 90)}clip-path:polygon(0 0,100% 0,100% calc(100% - 16px),${Array.from({ length: 27 }, (_, i) => `${(100 - (i / 26) * 100).toFixed(2)}% ${i % 2 ? '100%' : 'calc(100% - 16px)'}`).join(',')})">`
    + `<div class="head" style="${box(0, 40, w)}text-align:center;font-size:66px;color:#1b1a18;text-shadow:none">${esc(head)}</div>` + (source ? `<div class="mono" style="${box(0, 122, w)}text-align:center;font-size:16px;color:#7b766a;letter-spacing:2px">${esc(source)}</div>` : '')
    + `<div style="${box(60, 172, w - 120)}border-top:3px dashed #8c877a"></div>`
    + lines.map((l, i) => { const q = cl(shown - i); return q <= 0 ? '' : `<div class="mono" style="${box(70, 204 + i * 92, w - 140)}display:flex;justify-content:space-between;font-size:33px;letter-spacing:0;opacity:${eo(q)};clip-path:inset(0 ${((1 - q) * 100).toFixed(1)}% 0 0)"><span>${esc(l.label)}</span><span>${esc(l.value)}</span></div>`; }).join('')
    + `<div style="${box(60, h - 218, w - 120)}border-top:3px dashed #8c877a"></div>` + (kt > 0 ? `<div class="head" style="${box(70, h - 178, w - 140)}display:flex;justify-content:space-between;align-items:center;font-size:88px;text-shadow:none;color:#1b1a18"><span style="font-size:58px">${esc(totalLabel)}</span><span style="color:${P.red};display:inline-block;transform:scale(${(1 + (1 - eo(kt)) * 0.9).toFixed(3)});opacity:${eo(kt)}">${esc(total)}</span></div>` : '') + '</div>';
}
/** Recorded call: two names, a live waveform and the words as they are said. text appears with kq (0..1). from / to = {name, sub}. */
export function wiretap({ from, to, text = '', source = '', label = 'RECORDED CALL', t = 0, k = 1, kq = 1, hl = [], live = true } = {}) {
  const who = (p, x, red) => `<div style="${box(x, 190, 420)}text-align:center;${ent(k, 30)}"><div style="width:190px;height:190px;border-radius:50%;margin:0 auto;border:5px solid ${red ? P.red : P.yellow};background:#1d1d21;position:relative;overflow:hidden"><div style="${box(62, 34, 66, 66)}border-radius:50%;background:#77757c"></div><div style="${box(30, 112, 130, 120)}border-radius:60px 60px 0 0;background:#77757c"></div></div><div class="head" style="font-size:50px;margin-top:22px">${esc(p.name)}</div><div class="mono" style="font-size:16px;color:${P.mute};letter-spacing:2px;margin-top:6px">${esc(p.sub || '')}</div></div>`;
  let bars = '';
  for (let i = 0; i < 46; i++) { const a = Math.abs(Math.sin(i * 1.7 + t * 7.3) * Math.sin(i * 0.61 - t * 4.1)) * (0.35 + 0.65 * Math.sin(Math.PI * i / 45)), hh = 8 + (live ? a : 0.08) * 170; bars += `<rect x="${620 + i * 15}" y="${(290 - hh / 2).toFixed(1)}" width="7" height="${hh.toFixed(1)}" rx="3" fill="${i / 45 < cl(k * 1.4) ? P.yellow : '#333'}"/>`; }
  return `<svg width="1920" height="1080" style="position:absolute;left:0;top:0">${bars}</svg>` + who(from, 140, false) + who(to, 1360, true)
    + `<div class="mono" style="${box(960, 150)}translate:-50% 0;white-space:nowrap;font-size:19px;color:#fff;opacity:${eo(k)}"><span style="color:${P.red};opacity:${Math.sin(t * 6) > -0.2 ? 1 : 0.25}">●</span> ${esc(label)}</div>`
    + (text ? `<div class="head" style="${box(210, 640, 1500)}text-align:center;text-transform:none;font-size:92px;line-height:1.08;${ent(kq, 30)}">“${mark(text, hl)}”</div>` : '') + (source ? kicker(960, 890, source, { k: kq, anchor: 'center', size: 17 }) : '');
}
/** Reconstruction: a night street from above the pavement (SVG for #s). car 0..1 = the car arriving, walk 0..1 = the figure walking in with the
 *  bag, take 0..1 = the bag goes from the figure to the car. Always add F.camHud + the "RECONSTRUCTION" tag. */
export function street(t, { car = 0, walk = 1, take = 0, plate = '' } = {}) {
  const e = eo(car), cx = 2350 - e * 1330, fx = 200 + walk * 480, bob = walk < 1 ? Math.abs(Math.sin(walk * 34)) * 6 : 0, st = walk < 1 ? Math.sin(walk * 34) * 26 : 7;
  let o = `<defs><linearGradient id="fcSky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0a0d14"/><stop offset="1" stop-color="#1b2029"/></linearGradient><radialGradient id="fcLamp"><stop offset="0" stop-color="#ffcf7a" stop-opacity=".6"/><stop offset="1" stop-color="#ffcf7a" stop-opacity="0"/></radialGradient><linearGradient id="fcBeam" x1="1" y1="0" x2="0" y2="0"><stop offset="0" stop-color="#fff2c4" stop-opacity=".55"/><stop offset="1" stop-color="#fff2c4" stop-opacity="0"/></linearGradient></defs><rect width="1920" height="1080" fill="url(#fcSky)"/>`;
  for (let i = 0; i < 9; i++) { const w = 190 + (i * 67) % 90, hh = 260 + (i * 131) % 230, x = i * 222 - 20; o += `<rect x="${x}" y="${700 - hh}" width="${w}" height="${hh}" fill="${i % 2 ? '#12151c' : '#0f1218'}"/>`; for (let r = 0; r < Math.floor(hh / 62); r++) for (let c = 0; c < 4; c++) o += `<rect x="${x + 18 + c * (w / 4.3)}" y="${720 - hh + r * 60}" width="22" height="30" fill="${(i * 7 + r * 5 + c * 3) % 9 === 0 ? '#c99a45' : '#1b202a'}"/>`; }
  o += `<rect y="690" width="1920" height="90" fill="#262a31"/><rect y="776" width="1920" height="10" fill="#3a3f48"/><rect y="786" width="1920" height="294" fill="#15171b"/>`;
  for (let i = 0; i < 8; i++) o += `<rect x="${i * 270 - 60}" y="944" width="130" height="9" fill="#8c7b3a" opacity=".6"/>`;
  for (const x of [420, 1330]) o += `<ellipse cx="${x}" cy="760" rx="330" ry="70" fill="url(#fcLamp)"/><path d="M${x} 760 V330 q0 -34 44 -34" stroke="#30353e" stroke-width="12" fill="none"/><circle cx="${x + 46}" cy="300" r="78" fill="url(#fcLamp)"/><circle cx="${x + 46}" cy="300" r="13" fill="#ffe0a0"/>`;
  const bagAt = take <= 0 ? [fx + 40, 700 - bob] : [fx + 40 + (cx - 40 - fx - 40) * eo(take), 700 - Math.sin(Math.PI * cl(take)) * 50 - eo(take) * 10];
  o += `<g transform="translate(${fx.toFixed(1)} ${(560 - bob).toFixed(1)})" stroke-linecap="round"><ellipse cx="4" cy="${(212 + bob).toFixed(1)}" rx="70" ry="11" fill="#000" opacity=".45"/><path d="M0 112 L${(-st).toFixed(1)} 206 M0 112 L${st.toFixed(1)} 206" stroke="#0a0a0c" stroke-width="25"/><path d="M-31 26 q31 -26 62 0 l8 92 h-78z" fill="#1f232b" stroke="#454b57" stroke-width="2"/><path d="M26 36 L${take > 0.05 && take < 0.95 ? '78 82' : '42 122'}" stroke="#262b34" stroke-width="20"/><path d="M-26 36 L-38 112" stroke="#191c22" stroke-width="20"/><circle cy="-12" r="29" fill="#3a3029"/><path d="M-32 -12 q0 -38 32 -38 t32 38 q-32 -14 -64 0z" fill="#111317"/></g>`;
  if (car > 0) o += `<g transform="translate(${cx.toFixed(1)} 742)"><ellipse cx="260" cy="126" rx="320" ry="20" fill="#000" opacity=".5"/><path d="M-20 52 L-560 10 V130 L-20 84z" fill="url(#fcBeam)"/><path d="M-20 100 V54 q4 -22 44 -28 l86 -12 q52 -66 128 -66 h98 q70 0 122 62 l58 12 q26 6 26 34 v44z" fill="#252a35" stroke="#59606f" stroke-width="3"/><path d="M136 12 q42 -46 102 -46 h12 v46z M268 -34 h66 q48 0 86 46 H268z" fill="#0c0f15" stroke="#59606f" stroke-width="2"/><rect x="-16" y="54" width="34" height="18" rx="6" fill="#fff4cf"/><rect x="520" y="54" width="22" height="20" rx="4" fill="${P.red}"/>${[96, 428].map((x) => `<circle cx="${x}" cy="104" r="43" fill="#08090b"/><circle cx="${x}" cy="104" r="23" fill="#58606d"/><path d="M${x - 23} 104 H${x + 23} M${x} 81 V127" stroke="#20242c" stroke-width="5" transform="rotate(${(-e * 1330 * 1.33).toFixed(0)} ${x} 104)"/>`).join('')}<circle cx="196" cy="-6" r="15" fill="#3a3029"/><path d="M170 30 q26 -30 52 0z" fill="#171a20"/></g>`;
  if (take < 0.98) o += `<g transform="translate(${bagAt[0].toFixed(1)} ${bagAt[1].toFixed(1)})"><path d="M-14 -20 q14 -20 28 0" stroke="${P.yellow}" stroke-width="5" fill="none"/><rect x="-27" y="-20" width="54" height="46" rx="7" fill="${P.yellow}"/><text y="14" text-anchor="middle" font-family="FC Head" font-size="31" fill="#16130a">$</text></g>`;
  return o;
}
/** Surveillance camera dressing: REC, time code, corner marks, scan lines and the honest "RECONSTRUCTION" tag. zoomTo = [x, y, k] draws a target box. */
export function camHud(t, { label = 'FBI SURVEILLANCE', dateText = '', target = null, targetText = '', tag = 'RECONSTRUCTION' } = {}) {
  const f = Math.floor((t % 1) * 30), s = Math.floor(t) % 60, two = (n) => String(n).padStart(2, '0');
  let o = `<div style="${box(0, 0, 1920, 1080)}background:repeating-linear-gradient(rgba(0,0,0,.16) 0 2px,transparent 2px 5px);box-shadow:inset 0 0 260px rgba(0,0,0,.8)"></div>`;
  for (const [x, y, a, b] of [[60, 78, 'left', 'top'], [1790, 78, 'right', 'top'], [60, 880, 'left', 'bottom'], [1790, 880, 'right', 'bottom']]) o += `<div style="${box(x, y, 70, 70)}border-${a}:4px solid #e8e8e8;border-${b}:4px solid #e8e8e8;opacity:.75"></div>`;
  o += `<div class="mono" style="${box(100, 104)}font-size:24px;color:#fff"><span style="color:${P.red};opacity:${t % 1 < 0.6 ? 1 : 0.15}">●</span> REC &nbsp; ${esc(label)}</div><div class="mono" style="${box(100, 146)}font-size:19px;color:#ddd;opacity:.85">${esc(dateText)} &nbsp; ${two(s)}:${two(f)}</div>`
    + `<div class="mono" style="${box(1510, 910)}white-space:nowrap;font-size:16px;color:${P.yellow}">${esc(tag)}</div>`;
  if (target) { const [x, y, w, h2, k] = target, g = (1 - eo(k)) * 90; if (k > 0) o += `<div style="${box(x - g, y - g, w + 2 * g, h2 + 2 * g)}border:4px solid ${P.red};opacity:${eo(k)}"></div>` + (targetText ? chip(x, y - 50, targetText, { k, red: true, size: 27 }) : ''); }
  return o;
}
/** Real street / satellite map ground (the `satellite` tool, style "dark" or plain): pushes in from `from` to `to` ({x, y, z}: frame point and zoom).
 *  Returns {html, pt(x, y)}: pt gives where a map point is on screen now, for pins drawn on top. */
export function mapCam(url, t, d, { from = { x: 960, y: 540, z: 1 }, to = { x: 960, y: 540, z: 1.25 }, dark = 0.35 } = {}) {
  const e = (1 - Math.cos(Math.PI * cl(t / d))) / 2, z = from.z + (to.z - from.z) * e, fx = from.x + (to.x - from.x) * e, fy = from.y + (to.y - from.y) * e;
  const lx = Math.min(0, Math.max(1920 - 1920 * z, 960 - fx * z)), ly = Math.min(0, Math.max(1080 - 1080 * z, 540 - fy * z));
  return { z, pt: (x, y) => [lx + x * z, ly + y * z], html: `<img src="${url}" style="position:absolute;left:0;top:0;width:1920px;height:1080px;transform-origin:0 0;transform:translate(${lx.toFixed(2)}px,${ly.toFixed(2)}px) scale(${z.toFixed(4)})"><div style="${box(0, 0, 1920, 1080)}background:rgba(8,9,12,${dark});box-shadow:inset 0 0 300px rgba(0,0,0,.85)"></div>` };
}
/** Pin on a map: pulsing dot + label plate. side: 'right' | 'left'. */
export function mapPin(x, y, name, { sub = '', k = 1, t = 0, red = false, side = 'right' } = {}) {
  if (k <= 0) return '';
  const c = red ? P.red : P.yellow, pu = (t * 0.8) % 1;
  return `<div style="${box(x - 60 * pu, y - 60 * pu, 120 * pu, 120 * pu)}border-radius:50%;border:3px solid ${c};opacity:${((1 - pu) * 0.8).toFixed(2)};box-sizing:border-box"></div><div style="${box(x - 13, y - 13, 26, 26)}border-radius:50%;background:${c};box-shadow:0 0 0 6px rgba(0,0,0,.55);transform:scale(${eo(k).toFixed(3)})"></div>`
    + `<div style="${side === 'right' ? box(x + 34, y - 34) : `position:absolute;right:${1920 - x + 34}px;top:${y - 34}px;`}white-space:nowrap;background:rgba(10,10,12,.9);border-${side === 'right' ? 'left' : 'right'}:6px solid ${c};padding:8px 20px 10px;${ent(k, 12)}"><div class="head" style="font-size:38px">${esc(name)}</div>${sub ? `<div class="mono" style="font-size:15px;color:${c};letter-spacing:1px;margin-top:4px">${esc(sub)}</div>` : ''}</div>`;
}
/** A dashed route through screen points [[x, y], ...] drawn on by k (SVG, put it in an <svg> or #s of an overlay). */
export function route(pts, k, { c = P.yellow, w = 7 } = {}) {
  if (k <= 0) return '';
  const len = pts.slice(1).map((p, i) => Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1])), all = len.reduce((a, b) => a + b, 0); let left = all * cl(k), d = `M${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;
  for (let i = 1; i < pts.length && left > 0; i++) { const q = Math.min(1, left / len[i - 1]); d += ` L${(pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * q).toFixed(1)} ${(pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * q).toFixed(1)}`; left -= len[i - 1]; }
  return `<svg width="1920" height="1080" style="position:absolute;left:0;top:0"><path d="${d}" fill="none" stroke="#000" stroke-opacity=".6" stroke-width="${w + 7}" stroke-linejoin="round"/><path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linejoin="round" stroke-dasharray="20 13"/></svg>`;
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
