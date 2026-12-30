// payback PARTS: stamps, name bars, day cards, evidence papers, phones, prices, camera frame, final bill, word captions.
// Parts that return svg go in #tags (tags.innerHTML = V.stamp(...)); parts that return html go in V.over(html) (above the picture,
// never inside the camera). k = 0..1 appearing, or pass t and at.
import { P, shade } from './palette.js';
import { clamp, easeOutBack, easeOutCubic } from '/agent_kit/lib/kit.js';
import { issue } from './actor.js';
const I = P.ink, esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const pop = (t, at, d = 0.28) => (t < at ? 0 : easeOutBack(clamp((t - at) / d)));

/** The tilted yellow words at the top: 1-4 words, the fact of the line ("$412 POWER BILL"). bad: red (a loss, a threat). */
export function stamp(t, at, text, { x = 960, y = 132, size = 92, bad = false, rot = -3, until = 1e9 } = {}) {
  if (t < at || t > until) return '';
  const k = clamp((t - at) / 0.2), s = k < 1 ? 1.9 - 0.9 * easeOutCubic(k) : 1 + 0.03 * Math.max(0, 1 - (t - at - 0.2) * 6), id = `sg${bad ? 'r' : 'y'}`;
  const [a, b] = bad ? ['#ff6a58', P.red] : [P.yellow, P.yellow2], fit = Math.min(size, 1500 / (String(text).length * 0.47));
  const tx = (dx, dy, f, w) => `<text x="${dx}" y="${dy}" text-anchor="middle" font-family="PB Head,Impact" font-size="${fit}" letter-spacing="2" fill="${f}" ${w ? `stroke="${I}" stroke-width="${w}" stroke-linejoin="round" paint-order="stroke"` : ''}>${esc(text)}</text>`;
  return `<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset=".35" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs><g transform="translate(${x} ${y}) rotate(${rot}) skewX(-9) scale(${s.toFixed(3)})" opacity="${clamp(k * 2)}">${tx(7, 9, I, 22)}${tx(0, 0, `url(#${id})`, 18)}</g>`;
}
/** Name bar for a new person: black name, yellow role. Slides in at the left. */
export function nameBar(t, at, name, role, { y = 800, x = 70, until = 1e9 } = {}) {
  if (t < at || t > until) return ''; const k = easeOutCubic(clamp((t - at) / 0.3)), w = Math.max(name.length * 31, role.length * 17) + 56;
  return `<g transform="translate(${x - (1 - k) * 700} ${y})"><rect width="${w}" height="74" fill="${I}"/><text x="24" y="57" font-family="PB Head,Impact" font-size="54" letter-spacing="1.5" fill="#fff">${esc(name.toUpperCase())}</text><rect y="74" width="${w}" height="42" fill="${P.yellow}"/><text x="24" y="106" font-family="PB Sans" font-size="28" fill="${I}">${esc(role.toUpperCase())}</text></g>`;
}
/** A small tag with a line to a thing on screen. */
export function tag(t, at, text, x, y, { tx = x, ty = y + 90, c = P.green } = {}) {
  const k = pop(t, at); if (!k) return ''; const w = String(text).length * 19 + 40;
  return `<g opacity="${clamp(k)}"><path d="M${x} ${y} L${tx} ${ty}" stroke="#fff" stroke-width="6"/><circle cx="${tx}" cy="${ty}" r="10" fill="#fff" stroke="${I}" stroke-width="4"/><g transform="translate(${x} ${y}) scale(${k.toFixed(3)})"><rect x="${-w / 2}" y="-28" width="${w}" height="56" rx="8" fill="${c}" stroke="#fff" stroke-width="4"/><text y="12" text-anchor="middle" font-family="PB Head,Impact" font-size="34" letter-spacing="1" fill="#fff">${esc(text)}</text></g></g>`;
}
export function bubble(t, at, text, x, y, { w = 420, dir = -1 } = {}) { const k = pop(t, at); if (!k) return ''; return `<g transform="translate(${x} ${y}) scale(${k.toFixed(3)})"><path d="M${-w / 2} -70 q0 -30 30 -30 h${w - 60} q30 0 30 30 v60 q0 30 -30 30 h${-(w - 60) / 2 + dir * 40} l${dir * 40} 54 l${-dir * 6} -54 H${-w / 2 + 30} q-30 0 -30 -30z" fill="#fff" stroke="${I}" stroke-width="7" stroke-linejoin="round"/><text y="-22" text-anchor="middle" font-family="PB Sans" font-size="52" fill="${I}">${esc(text)}</text></g>`; }
/** Rain / steam / splash over the picture. */
export function rain(t, n = 90, o = 0.5) { let g = ''; for (let i = 0; i < n; i++) { const a = (i * 7919) % 1920, sp = 1500 + (i * 37) % 700, y = (t * sp + (i * 5381) % 1300) % 1300 - 120; g += `<path d="M${a + 40 - y * 0.06} ${y} l-7 74" stroke="#e8f4ff" stroke-width="3" opacity="${o}"/>`; } return g; }
export function steam(t, x, y, s = 1, n = 6) { let g = ''; for (let i = 0; i < n; i++) { const p = (t * 0.45 + i / n) % 1; g += `<circle cx="${x + Math.sin(p * 5 + i * 2) * 34 * s + (i - n / 2) * 26 * s}" cy="${y - p * 210 * s}" r="${(16 + p * 34) * s}" fill="#fff" opacity="${(0.42 * (1 - p)).toFixed(2)}"/>`; } return g; }
export function sparks(t, at, x, y, n = 12, c = P.yellow) { const k = (t - at) / 0.55; if (k < 0 || k > 1) return ''; let g = ''; for (let i = 0; i < n; i++) { const a = i / n * 6.283 + 0.3, r = 40 + 170 * easeOutCubic(k); g += `<path d="M${x + Math.cos(a) * r * 0.6} ${y + Math.sin(a) * r * 0.6} L${x + Math.cos(a) * r} ${y + Math.sin(a) * r}" stroke="${c}" stroke-width="${12 * (1 - k)}" stroke-linecap="round"/>`; } return g; }
/** The home security camera frame. */
export function cctv(t, { cam = 'CAM 01 · YARD', stamp: st = 'SAT 21:00:00' } = {}) { const c = `stroke="#fff" stroke-width="6" fill="none"`; return `<g font-family="PB Head,Impact" font-size="36" fill="#fff" letter-spacing="2"><path d="M70 150 V70 H150 M1770 70 H1850 V150 M1850 930 V1010 H1770 M150 1010 H70 V930" ${c}/><circle cx="112" cy="122" r="12" fill="${P.red}" opacity="${t % 1 < 0.55 ? 1 : 0.15}"/><text x="136" y="136">REC</text><text x="1812" y="136" text-anchor="end">${esc(cam)}</text><text x="1812" y="984" text-anchor="end">${esc(st)}</text></g>`; }

// ---- html cards ----
export function over(html) { let el = document.getElementById('pbOver'); if (!el) { el = document.createElement('div'); el.id = 'pbOver'; el.style.cssText = 'position:absolute;inset:0;pointer-events:none;z-index:20'; document.body.appendChild(el); } el.innerHTML = html; }
const at_ = (x, y, w, k, rot, body, cls = 'card', st = '') => `<div class="${cls}" data-pbcard="1" style="position:absolute;left:${x}px;top:${y}px;width:${w}px;transform:translate(-50%,-50%) rotate(${rot}deg) scale(${Math.max(0, k).toFixed(3)});${st}">${body}</div>`;
/** Full-screen day card between acts: dayCard(t, 'DAY 1', 'MONDAY'). */
export function dayCard(t, big, small = '') { const k = pop(t, 0.02, 0.3); return `<div style="position:absolute;inset:0;background:${P.navy};display:flex;flex-direction:column;align-items:center;justify-content:center;transform-origin:center"><div class="head" style="font-size:230px;color:${P.yellow};transform:scale(${(0.6 + 0.4 * k + t * 0.012).toFixed(3)}) skewX(-7deg)">${esc(big)}</div><div class="head" style="font-size:88px;color:#fff;opacity:${clamp((t - 0.25) * 6)};letter-spacing:6px">${esc(small)}</div></div>`; }
/** An official paper: lines = strings; mark = index of the line being read (yellow sweep mk 0..1); stampText slams on at sk. */
export function paper({ k = 1, title = 'NOTICE', sub = '', lines = [], mark = -1, mk = 0, stampText = '', sk = 0, x = 960, y = 500, w = 860, rot = -1.5, bar = P.green, bad = true } = {}) {
  return at_(x, y, w, k, rot, `<div class="head" style="background:${bar};color:#fff;font-size:44px;padding:14px 34px;border-radius:8px 8px 0 0">${esc(title)}</div><div style="padding:24px 38px 34px"><div style="font-size:27px;color:${P.mute}">${esc(sub)}</div>${lines.map((l, i) => `<div style="font-size:40px;line-height:1.2;margin-top:18px"><span style="background:linear-gradient(${P.yellow},${P.yellow}) no-repeat 0 0/${i === mark ? clamp(mk) * 100 : 0}% 100%;padding:2px 8px;margin-left:-8px">${esc(l)}</span></div>`).join('')}</div>${stampText && sk > 0 ? `<div class="head" style="position:absolute;right:30px;bottom:26px;font-size:62px;color:${bad ? P.red : P.green};border:8px solid ${bad ? P.red : P.green};border-radius:12px;padding:4px 22px;transform:rotate(-9deg) scale(${(2 - clamp(sk)).toFixed(2)});opacity:${clamp(sk * 2)}">${esc(stampText)}</div>` : ''}`);
}
/** A shop receipt that prints down: items = [['OUTDOOR TIMER', '$8.99']]. */
export function receipt({ k = 1, shop = 'HARDWARE', items = [], total = '', show = 1, x = 960, y = 500, w = 520, rot = 2 } = {}) { const n = Math.max(1, Math.ceil(items.length * clamp(show * 1.25))); return at_(x, y, w, k, rot, `<div style="padding:30px 34px 40px;text-align:center"><div class="head" style="font-size:62px;color:${P.yellow2}">${esc(shop)}</div><div style="border-top:4px dashed ${I};margin:14px 0"></div>${items.map((r, i) => `<div style="display:flex;justify-content:space-between;font-size:33px;margin:10px 0;opacity:${i < n ? 1 : 0}"><span>${esc(r[0])}</span><span>${esc(r[1])}</span></div>`).join('')}<div style="border-top:4px dashed ${I};margin:14px 0"></div><div class="head" style="display:flex;justify-content:space-between;font-size:56px;color:${P.red};opacity:${show > 0.75 ? 1 : 0}"><span>TOTAL</span><span>${esc(total)}</span></div></div>`, 'card', 'border-radius:4px'); }
/** Price cards: items = [{ svg, price, label }], each pops at its own time in ats (scene seconds). */
export function priceCards(t, items, ats, { y = 500 } = {}) { const n = items.length, gap = 470; return items.map((it, i) => at_(960 + (i - (n - 1) / 2) * gap, y, 400, pop(t, ats[i] ?? 0) * (n === 1 ? 1.4 : n === 2 ? 1.2 : 1), (i % 2 ? 1.5 : -1.5), `<div style="padding:26px 20px 30px;text-align:center"><svg viewBox="-100 -100 200 200" width="230" height="230">${it.svg}</svg><div class="head" style="font-size:104px;color:${P.yellow2};-webkit-text-stroke:3px ${I}">${esc(it.price)}</div><div class="head" style="font-size:38px">${esc(it.label)}</div></div>`)).join(''); }
/** A phone with a post or chat: msgs = [{ me, text }] shown up to n (the first one is there from the start: a phone never opens empty); view = svg
 *  (444 x 250) on top, for a camera alert or a video; or post = { name, text, svg, likes }. */
export function phone({ k = 1, title = 'MESSAGES', msgs = null, n = 99, post = null, view = '', x = 960, y = 520, rot = 0 } = {}) { n = Math.floor(n); const pic = view ? `<svg viewBox="0 0 444 250" width="100%" style="display:block;background:#10163a">${view}</svg>` : ''; const body = post ? `<div style="padding:22px"><div style="font-size:30px">${esc(post.name)}</div><div style="font-size:33px;line-height:1.2;margin:10px 0 14px">${esc(post.text)}</div><svg viewBox="0 0 400 260" width="100%" style="border-radius:10px;background:#cfe9f7">${post.svg || ''}</svg><div style="font-size:32px;color:${P.red};margin-top:12px">♥ ${esc(post.likes ?? '')}</div></div>` : `<div style="padding:22px;display:flex;flex-direction:column;gap:16px">${(msgs || []).slice(0, Math.max(1, n)).map((m) => `<div style="align-self:${m.me ? 'flex-end' : 'flex-start'};max-width:82%;background:${m.me ? P.blue : '#e6e6ea'};color:${m.me ? '#fff' : I};font-size:34px;line-height:1.18;padding:14px 20px;border-radius:24px">${esc(m.text)}</div>`).join('')}</div>`; return at_(x, y, 480, k, rot, `<div class="head" style="background:${P.green};color:#fff;text-align:center;font-size:38px;padding:14px">${esc(title)}</div><div data-body="1" style="background:#fff;min-height:${post ? 380 : 220}px;max-height:640px">${pic}${body}</div>`, '', `border:18px solid #17181d;border-radius:46px;overflow:hidden;box-shadow:0 26px 50px rgba(0,0,0,.5)`); }
/** The final bill: rows = [['Demolition', '$145,000']], n shown; total counts at the end. */
/** Two bills side by side, the closing scoreboard ("Preston's tab ... my net cost"): each side { title, rows, total, bar, n, tk }. */
export function splitBill({ k = 1, left, right, y = 470 } = {}) { return [left, right].map((b, i) => finalBill({ k: b.k ?? k, x: i ? 1405 : 515, y, w: 830, size: 0.8, ...b, bar: b.bar || (i ? P.green : P.red) })).join(''); }
/** How many rows of a bill to show at t: each row appears when its own amount is said (rows = [['Fine', '$3,500']]); rowsSaid(t, rows).n and .tk for finalBill. */
export function rowsSaid(t, rows, total = '') {
  const said = (window.PB_PLAN || {}).amounts || [], when = (v, after) => { const x = parseFloat(String(v).replace(/[^\d.]/g, '')), hit = said.find((q) => Math.abs(q.v - x) < 0.005 && q.s >= after - 0.01); return hit ? hit.s : null; };
  let after = 0, n = 0; rows.forEach((r, i) => { const a = when(r[1], after); if (a !== null) after = a; if (t >= (a ?? after + 0.35 * i) - 0.1) n = i + 1; }); const a = when(total, after); return { n, tk: (t - (a ?? after + 0.8)) / 0.3 };
}
export function finalBill({ k = 1, title = 'FINAL BILL', rows = [], n = 99, total = '', tk = 0, x = 960, y = 480, w = 1000, bar = P.red, size = 1 } = {}) { return at_(x, y, w, k, 0, `<div class="head" style="background:${bar};color:#fff;text-align:center;font-size:62px;padding:14px;border-radius:8px 8px 0 0">${esc(title)}</div><div style="padding:22px 46px 30px">${rows.map((r, i) => `<div style="display:flex;justify-content:space-between;gap:24px;font-size:${46 * size}px;margin:14px 0;opacity:${i < n ? 1 : 0.38}"><span>${esc(r[0])}</span><span style="color:${bar};visibility:${i < n ? 'visible' : 'hidden'}">${esc(r[1])}</span></div>`).join('')}<div style="border-top:6px solid ${I};margin:16px 0 8px"></div><div class="head" style="display:flex;justify-content:space-between;font-size:${86 * size}px;opacity:${clamp(tk)}"><span>TOTAL</span><span style="color:${bar}">${esc(total)}</span></div></div>`); }
export const dim = (k = 0.55) => `<div style="position:absolute;inset:0;background:rgba(10,14,24,${k})"></div>`;

// ---- word captions, drawn for every scene ----
export function caption(t) {
  const W = window.WORDS || []; let i = -1; W.forEach((w, n) => { if (w.s <= t + 0.04) i = n; }); if (i < 0 || t > W[i].e + 0.9) return '';
  const groups = []; let g = []; W.forEach((w, n) => { const prev = W[n - 1]; if (g.length && (g.length >= 5 || g.map((q) => W[q].w).join(' ').length + w.w.length > 26 || /[.!?,:;]$/.test(prev.w) || (prev.who || '') !== (w.who || '') || w.s - prev.e > 0.5)) { groups.push(g); g = []; } g.push(n); }); if (g.length) groups.push(g);
  const cur = groups.find((q) => q.includes(i)); return `<div style="position:absolute;left:0;right:0;bottom:62px;text-align:center;font-family:'PB Sans',Arial;font-size:54px;color:#fff;paint-order:stroke;-webkit-text-stroke:13px ${I};letter-spacing:.3px">${cur.map((n) => `<span style="color:${n === i ? P.yellow : '#fff'}">${esc(W[n].w)}</span>`).join(' ')}</div>`;
}
export function chrome(t) { let el = document.getElementById('pbCap'); if (!el) { el = document.createElement('div'); el.id = 'pbCap'; el.style.cssText = 'position:absolute;inset:0;pointer-events:none;z-index:50'; document.body.appendChild(el); } el.innerHTML = window.NO_CAPTIONS ? '' : caption(t); 
  const card = document.getElementById('pbOver');                     // papers and cards are never still: one slow push, no bobbing
  if (card) card.style.transform = `scale(${(1.012 + 0.05 * (1 - Math.exp(-t * 0.24))).toFixed(4)})`;
  if (/scale|translate|rotate/.test(document.body.style.transform)) issue('the whole picture is being zoomed or moved, which looks like shaking; move the 3D camera slowly instead');
  cardCheck(t);
}

// ---- what is on the cards at t (audit_stills runs this through every scene; render_all waits until it is clean) ----
const seenText = (el, not) => { let s = ''; const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); while (w.nextNode()) { const p = w.currentNode.parentElement; if (not && p.closest(not)) continue; let q = p, o = 1; while (q && q !== el.parentElement) { const c = getComputedStyle(q); o *= +c.opacity; if (c.visibility === 'hidden' || c.display === 'none') o = 0; q = q.parentElement; } if (o > 0.3) s += ' ' + w.currentNode.data; } return s.replace(/\s+/g, ' ').trim(); };
export function cardCheck(t) {
  if (!window.PB_CHECK) return; const box = document.getElementById('pbOver'), cards = box ? [...box.querySelectorAll('.card,[data-pbcard]')] : [];
  cards.forEach((el) => {
    const r = el.getBoundingClientRect(); if (r.width < 60 || r.height < 40) return;              // still popping in
    const title = (el.querySelector('.head')?.textContent || el.textContent).trim().slice(0, 40), body = seenText(el, '.head:first-child'), pics = [...el.querySelectorAll('svg,img,canvas')].filter((q) => q.tagName === 'IMG' ? q.naturalWidth : q.tagName === 'CANVAS' || q.childElementCount);
    if (!body && !pics.length) return void issue(`the card '${title || 'untitled'}' is empty when it appears; its text must be there when it appears`);
    const paper = el.querySelector('[data-body]'); if (paper && r.width > 250) { const R = paper.getBoundingClientRect(), low = Math.max(0, ...[...paper.querySelectorAll('div,svg,img')].filter((q) => q.children.length === 0 || q.tagName === 'svg').map((q) => q.getBoundingClientRect().bottom)); if ((low - R.top) / R.height < 0.4) issue(`the phone '${title}' is mostly blank; add messages or a picture (view / post.svg)`); }
    if (r.width < 1900 && (r.left < -4 || r.right > 1924 || r.top < -4 || r.bottom > 1084)) issue(`the card '${title}' runs off the screen; make it smaller or split it`);
    el.querySelectorAll('img').forEach((q) => { if (q.complete && !q.naturalWidth) issue(`the card '${title}' has a picture that does not load`); });
  });
  const p = window.PB_PLAN || {}; if (!p.hero) return;                                            // the scoreboard: every amount is on the card while it is read
  const text = cards.map((el) => seenText(el)).join(' ').replace(/,/g, '');
  (p.amounts || []).forEach((q) => { if (t < q.s + 0.5 || t > q.s + 1.2) return; const v = q.v % 1 ? [String(q.v), q.v.toFixed(2)] : [String(q.v), q.v.toFixed(2)]; if (!v.some((x) => new RegExp(`(^|[^\\d.])${x.replace('.', '\\.')}(?![\\d])`).test(text))) issue(`${q.v.toLocaleString('en-US')} is being read at ${q.s.toFixed(1)}s but is not on the card; put it in a row (V.rowsSaid shows each row on its amount)`); });
}
