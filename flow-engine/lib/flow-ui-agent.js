/**
 * Bulk image generation through Flow's Agent UI (not StreamChat RPC, not Create mode).
 *
 * Critical (live 2026-10-20): the bottom-bar "Agent" toggle must be aria-pressed=true
 * before pasting. If it stays false, "Start generation" is Create mode and makes ONE
 * image from the whole message. With Agent on, the same Start generation arrow plans N stills.
 *
 * Assignment: NEVER by gallery order (that mismatched scenes live). After tiles appear,
 * each tile's "Reuse prompt" is clicked — Flow fills the editor with the exact scene
 * text — then mapUiTilesToScenes / mapCallsToScenes ties tiles to scenes by that text.
 */

import fs from "node:fs";
import path from "node:path";
import { waitForFlowReady } from "./flow-api.js";
import { Submission, tagSubmission } from "./generation-state.js";
import { resolveAsbImage, setAgentConfirmNever } from "./flow-ui-experiment.js";
import { attachReferenceImages } from "./flow-references.js";

const PROMPT_EDITOR_SELECTOR = 'div.ProseMirror[aria-label="What do you want to create?"], div.ProseMirror';
const GENERATE_BUTTON_SELECTOR = 'button[aria-label="Start generation"]';
const MEDIA_HOST = "flow-content.google";
const ASB_TOKEN_RE = /\/asb\/([^=?&#]+)/;
/** page.evaluate has no timeout of its own: a frozen Flow tab used to hang a batch (and Stop) forever. */
export const PAGE_CALL_TIMEOUT_MS = 10000;

/** `promise`, or `fallback` once `ms` pass (a hung page call never holds the run). */
export function bounded(promise, ms, fallback) {
  let timer;
  const timeout = new Promise((resolve) => { timer = setTimeout(() => resolve(fallback), ms); });
  return Promise.race([Promise.resolve(promise).catch(() => fallback), timeout]).finally(() => clearTimeout(timer));
}

/** Like bounded(), but a page call that does not answer throws (callers that cannot guess a result). */
export function boundedOrThrow(promise, ms, what) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`Flow page did not answer (${what}) within ${Math.round(ms / 1000)} s`)), ms);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

export function writeUiAgentLog(outputDir, diag) {
  if (!outputDir) return;
  try {
    const dir = path.join(outputDir, "agent");
    fs.mkdirSync(dir, { recursive: true });
    fs.appendFileSync(path.join(dir, "ui-agent-diagnostic.log"), `${JSON.stringify(diag)}\n`);
  } catch {
    /* ignore */
  }
}

/** Stable identity for a media URL (host path or asb token). */
export function mediaKey(url) {
  if (!url) return null;
  const asb = ASB_TOKEN_RE.exec(url);
  if (asb) return `asb:${asb[1]}`;
  try {
    const u = new URL(url, "https://flow.google.com");
    return `${u.host}${u.pathname}`;
  } catch {
    return url;
  }
}

/**
 * Still-image tile URLs on the page. Gallery tiles often have empty/generic alts
 * (live: strict Option-N filter only saw 1 of 5). Skip video thumbnails and tiny icons.
 */
const REFERENCE_TILE_WAIT_MS = 12000;      // how long a fresh reference upload may take to show in the gallery before Generate

export async function collectStillUrls(page) {
  return bounded(page
    .evaluate((host) => {
      const out = [];
      const seen = new Set();
      const push = (src) => {
        if (!src || seen.has(src)) return;
        seen.add(src);
        out.push(src);
      };
      // Gallery tiles only. The agent's chat shows copies of its images ("Option 1".."Option 6", live 2026-10-21 and
      // 2026-11-04): counting them whenever no tile was in the DOM filled the expected count, ended the wait while the agent
      // was still painting, and every copy then failed as tile_not_found (a prompt is only read from a gallery tile), so 7 of
      // 12 and 10 of 11 scenes were made again. An image outside the gallery can never be placed, so it is never counted.
      const tiles = document.querySelectorAll("flow-grid-tile-container img, flow-grid-tile-container video");
      for (const el of tiles) {
        const src = el.currentSrc || el.src || "";
        if (!src) continue;
        const alt = (el.alt || "").trim();
        if (el.tagName === "VIDEO" || /video thumbnail/i.test(alt)) continue;
        const isAsb = /\/asb\//.test(src);
        const isHost = src.includes(host);
        if (!isAsb && !isHost) continue;
        if (isHost && !/\/image\//.test(src) && !/\/asb\//.test(src)) continue;
        const w = el.naturalWidth || el.width || 0;
        const h = el.naturalHeight || el.height || 0;
        if ((w > 0 && w < 64) || (h > 0 && h < 64)) continue;
        push(src);
      }
      return out;
    }, MEDIA_HOST), PAGE_CALL_TIMEOUT_MS, []);
}

/**
 * Flow's gallery is a virtual scroll list (live 2026-10-20: "cdk-virtual-scrollable", ~10 of 24+ tiles in the DOM at once).
 * A tile scrolled out of view does not exist on the page: it can be neither counted nor have its Reuse prompt clicked.
 * scrollGallery moves that list: "top", "down" (most of one screen) or "keep"; returns where it is.
 */
async function scrollGallery(page, how) {
  return bounded(page.evaluate((mode) => {
    const first = document.querySelector("flow-grid-tile-container");
    let el = first?.parentElement;
    while (el && el !== document.body) {
      if (/(auto|scroll)/.test(getComputedStyle(el).overflowY) && el.scrollHeight > el.clientHeight + 4) break;
      el = el.parentElement;
    }
    if (!el || el === document.body) el = document.scrollingElement || document.documentElement;
    if (mode === "top") el.scrollTop = 0;
    else if (mode === "down") el.scrollTop = el.scrollTop + Math.max(200, el.clientHeight * 0.8);
    return { top: el.scrollTop, atEnd: el.scrollTop + el.clientHeight >= el.scrollHeight - 4 };
  }, how), PAGE_CALL_TIMEOUT_MS, { top: 0, atEnd: true });
}

const SCROLL_SETTLE_MS = 350;
/** A request with some but not all stills is over only after this long with no new tile (12 s cut 24-scene runs short). */
export const PARTIAL_QUIET_MS = 45000;
const MAX_SCROLL_STEPS = 80;

/** Video tile URLs on the page (a <video>, its "Generated video thumbnail", or a flow-content.google /video/ URL). */
export async function collectVideoUrls(page) {
  return bounded(page
    .evaluate((host) => {
      const out = [];
      for (const el of document.querySelectorAll("img, video")) {
        const src = el.currentSrc || el.src || "";
        if (!src || out.includes(src)) continue;
        const isVideo = el.tagName === "VIDEO" || /video thumbnail/i.test(el.alt || "");
        if ((isVideo && /\/asb\//.test(src)) || (src.includes(host) && /\/video\//.test(src))) out.push(src);
      }
      return out;
    }, MEDIA_HOST), PAGE_CALL_TIMEOUT_MS, []);
}

/** Every video in the project, by scrolling the whole virtual gallery (ends back at the top). */
export async function collectAllVideoUrls(page) {
  return collectAllStillUrls(page, collectVideoUrls);
}

/** Every still in the project, top to bottom, by scrolling the whole virtual gallery (ends back at the top). */
export async function collectAllStillUrls(page, collect = collectStillUrls) {
  const out = [];
  const seen = new Set();
  const add = (urls) => {
    for (const u of urls) {
      const k = mediaKey(u);
      if (k && !seen.has(k)) { seen.add(k); out.push(u); }
    }
  };
  await scrollGallery(page, "top");
  await new Promise((r) => setTimeout(r, SCROLL_SETTLE_MS));
  for (let step = 0; step < MAX_SCROLL_STEPS; step++) {
    add(await collect(page));
    const pos = await scrollGallery(page, "down");
    if (pos.atEnd) {
      await new Promise((r) => setTimeout(r, SCROLL_SETTLE_MS));
      add(await collect(page));
      break;
    }
    await new Promise((r) => setTimeout(r, SCROLL_SETTLE_MS));
  }
  await scrollGallery(page, "top");
  return out;
}

/** Scroll until the tile for `key` is in the DOM: down from where the list is, then once more from the top. */
async function revealTile(page, key) {
  const present = () => bounded(page.evaluate((wantKey) => {
    const asbTok = wantKey.startsWith("asb:") ? wantKey.slice(4) : null;
    for (const c of document.querySelectorAll("flow-grid-tile-container")) {
      const src = c.querySelector("img")?.getAttribute("src") || "";
      if (asbTok ? src.includes(asbTok) : src.includes(wantKey.split("/").pop())) return true;
    }
    return false;
  }, key), PAGE_CALL_TIMEOUT_MS, false);
  for (let pass = 0; pass < 2; pass++) {
    if (pass === 1) {
      await scrollGallery(page, "top");
      await new Promise((r) => setTimeout(r, SCROLL_SETTLE_MS));
    }
    for (let step = 0; step < MAX_SCROLL_STEPS; step++) {
      if (await present()) return true;
      const pos = await scrollGallery(page, "down");
      await new Promise((r) => setTimeout(r, SCROLL_SETTLE_MS));
      if (pos.atEnd) {
        if (await present()) return true;
        break;
      }
    }
  }
  return false;
}

export function resolveStillUrl(url) {
  if (!url) return null;
  if (url.includes(MEDIA_HOST)) {
    const m = url.match(/\/image\/([^?]+)/);
    return m ? { mediaId: m[1], fifeUrl: url } : null;
  }
  return resolveAsbImage(url);
}

/**
 * The bulk scene list we pasted (not one tile's prompt): its header, or two or more "S01:" scene lines. Real tile prompts
 * are often 1,500-2,500 chars (style blocks), so length is never the test — a 500-char cap dropped every tile (2026-10-20).
 */
export function isBulkAgentMessage(text) {
  const t = String(text || "");
  return /^Generate exactly \d+ still images/i.test(t.trim()) || (t.match(/^\s*S\d{2,3}:/gm) || []).length >= 2;
}

const squash = (t) => String(t || "").replace(/\s+/g, " ").trim();

/**
 * Clear the prompt editor so a failed Reuse cannot leave the bulk agent message
 * in place (that made every tile "match" every scene and uniqueness failed).
 */
async function clearPromptEditor(page) {
  await bounded(page.evaluate(() => {
    const el = document.querySelector("div.ProseMirror");
    if (!el) return;
    el.focus();
    document.execCommand("selectAll", false, null);
    document.execCommand("delete", false, null);
  }), PAGE_CALL_TIMEOUT_MS, undefined);
}

/**
 * For each new still URL, read Flow's per-tile prompt via that tile's "Reuse prompt"
 * button (exact scene text live). Never reuse a stale editor value from a previous
 * tile or from the bulk paste. Returns [{ url, mediaId, fifeUrl, prompt, ariaLabel }].
 */
export async function readPromptsForStillUrls(page, urls) {
  const out = [];
  for (const url of urls) {
    const resolved = resolveStillUrl(url);
    if (!resolved?.mediaId) continue;
    const key = mediaKey(url);
    await revealTile(page, key);
    await clearPromptEditor(page);

    const noMeta = { ariaLabel: "", clickedReuse: false, src: "" };
    const meta = await bounded(page
      .evaluate(
        ({ wantKey }) => {
          const tokenOf = (u) => {
            const m = /\/asb\/([^=?&#]+)/.exec(u || "");
            if (m) return `asb:${m[1]}`;
            try {
              const x = new URL(u, location.href);
              return `${x.host}${x.pathname}`;
            } catch {
              return null;
            }
          };
          const asbTok = wantKey.startsWith("asb:") ? wantKey.slice(4) : null;
          for (const container of document.querySelectorAll("flow-grid-tile-container")) {
            const img = container.querySelector("img");
            const src = img?.currentSrc || img?.src || "";
            if (!src) continue;
            const k = tokenOf(src);
            const hit = k === wantKey || (asbTok && src.includes(asbTok));
            if (!hit) continue;
            const ariaLabel = container.getAttribute("aria-label") || "";
            const btn = container.querySelector('button[aria-label="Reuse prompt"]');
            if (btn) {
              btn.scrollIntoView({ block: "center", inline: "nearest" });
              btn.click();
            }
            return { ariaLabel, clickedReuse: Boolean(btn), src };
          }
          return { ariaLabel: "", clickedReuse: false, src: "" };
        },
        { wantKey: key },
      ), PAGE_CALL_TIMEOUT_MS, noMeta);

    let editorText = "";
    let lastSeen = "";
    if (meta.clickedReuse) {
      const deadline = Date.now() + 6000;
      while (Date.now() < deadline) {
        editorText = await bounded(
          page.evaluate(() => (document.querySelector("div.ProseMirror")?.innerText || "").trim()),
          PAGE_CALL_TIMEOUT_MS, "");
        lastSeen = editorText || lastSeen;
        if (editorText && !isBulkAgentMessage(editorText)) {
          break;
        }
        editorText = "";
        await new Promise((r) => setTimeout(r, 200));
      }
    }

    const prompt = editorText || "";
    if (!prompt) {
      // No reliable prompt — skip (never fall back to bulk editor or order).
      out.push({
        url,
        mediaId: resolved.mediaId,
        fifeUrl: resolved.fifeUrl,
        prompt: "",
        ariaLabel: meta.ariaLabel || "",
        reuseFailed: true,
        why: !meta.src ? "tile_not_found" : !meta.clickedReuse ? "no_reuse_button" : lastSeen ? "bulk_text_in_editor" : "editor_stayed_empty",
      });
      continue;
    }
    out.push({
      url,
      mediaId: resolved.mediaId,
      fifeUrl: resolved.fifeUrl,
      prompt,
      ariaLabel: meta.ariaLabel || "",
    });
  }
  const kept = out.filter((t) => t.prompt);
  // Why each unread tile was dropped (diagnostic log only).
  Object.defineProperty(kept, "failures", { value: out.filter((t) => !t.prompt).map((t) => t.why), enumerable: false });
  return kept;
}

async function mediaInventory(page) {
  return bounded(page
    .evaluate(() => {
      const kind = (u) => {
        try {
          const x = new URL(u, location.href);
          return `${x.host}/${x.pathname.split("/")[1] || ""}`;
        } catch {
          return "?";
        }
      };
      const counts = {};
      for (const el of document.querySelectorAll("img, video")) {
        const src = el.currentSrc || el.src || "";
        const alt = el.alt ? ` alt="${String(el.alt).slice(0, 40)}"` : "";
        const wh = `${el.naturalWidth || 0}x${el.naturalHeight || 0}`;
        const key = `${el.tagName.toLowerCase()} ${kind(src)} ${wh}${alt}`;
        counts[key] = (counts[key] || 0) + 1;
      }
      return counts;
    }), PAGE_CALL_TIMEOUT_MS, null);
}

/**
 * Flow's agent refuses a whole request in its chat ("This generation might violate our policies. Please try a different
 * prompt ...", live 2026-11-02): no image is made for any scene of that paste. Only the chat AFTER this paste is read: an account
 * whose chat still showed old refusals (earlier projects) had its batches taken for refused within seconds, and 51 scenes went
 * one by one (live 2026-11-02, Accounts 6, 7 and 9), so the count before the click was not enough.
 */
export const REFUSAL_PATTERNS = [/might violate our polic/gi, /violates? (?:our|google'?s) (?:usage )?polic/gi, /try a different prompt/gi, /can(?:'|no)t (?:help with|generate|create) (?:that|this)/gi, /unable to (?:generate|create) (?:that|this|an image)/gi];
export function countRefusals(text) {
  const t = String(text || "");
  return REFUSAL_PATTERNS.reduce((n, rx) => n + (t.match(new RegExp(rx.source, "gi")) || []).length, 0);
}
/** The refusals in `text` after the last place this paste (`marker`, a line of it) appears; 0 when the paste is not found. */
export function refusalsAfter(text, marker) {
  const t = String(text || ""); const m = String(marker || "").trim();
  if (!m) return 0;
  const at = t.lastIndexOf(m);
  return at < 0 ? 0 : countRefusals(t.slice(at + m.length));
}
/** A line of the pasted message distinctive enough to find it in the chat (the first scene line, cut short so wrapping cannot split it). */
export function pasteMarker(message) {
  const line = String(message || "").split("\n").map((l) => l.trim()).find((l) => l.length >= 24) || "";
  return line.slice(0, 32);
}
export const REFUSAL_GRACE_MS = 20000;      // a refusal ends the wait only when no picture came in this long after the click
async function agentRefusals(page, marker) {
  return refusalsAfter(await bounded(page.evaluate(() => document.body?.innerText || ""), PAGE_CALL_TIMEOUT_MS, ""), marker);
}

/**
 * True while Flow is still working on this agent request.
 * Live 2026-11-05 (sedi / Accounts 7–9): Flow showed Stop + gallery tiles stuck at
 * "99%" for 90+ s with no "Thinking"/"Generating" text. The old busy check treated
 * that as idle, ended the wait, and never downloaded the stills that finished later.
 * Idle generate uses the arrow_forward icon; in-flight uses stop / Stop.
 * Timeout → still busy (not idle).
 */
export async function agentStillBusy(page) {
  return bounded(
    page.evaluate(() => {
      // "Show thinking" is a link under every finished agent reply (live 2026-12-11): it is not work in progress, and read as
      // "Thinking" it kept every request "busy" until its whole timeout.
      const text = (document.body?.innerText || "").slice(0, 20000).replace(/show thinking/gi, "");
      if (/\bThinking\b|\bGenerating\b/i.test(text)) return true;
      // Stop replaces Start generation while a run is in flight (aria-label or visible label).
      // Material icon ligature on that button is "stop" while busy and "arrow_forward" when idle
      // (confirmed in sedi stall dumps).
      for (const btn of document.querySelectorAll("button")) {
        const aria = (btn.getAttribute("aria-label") || "").trim();
        const label = (btn.innerText || btn.textContent || "").trim();
        if (/^stop(\s+generation)?$/i.test(aria) || /^stop$/i.test(label)) {
          if (btn.offsetParent !== null || btn.getClientRects().length) return true;
        }
      }
      // Incomplete gallery tiles (sedi screenshots: empty frames showing "99%").
      for (const el of document.querySelectorAll("flow-grid-tile-container")) {
        if (/\b\d{1,3}\s*%/.test(el.innerText || el.textContent || "")) return true;
      }
      return false;
    }),
    PAGE_CALL_TIMEOUT_MS, true);
}

/**
 * A request whose agent shows no sign of life is over early instead of after the whole wait (live 2026-11-04: Accounts 6 and 7
 * sat 195 s and 5 min on requests Flow never started, while other accounts were idle). Signs of life: the busy text
 * ("Thinking"/"Generating"/visible Stop), a new tile, or the chat growing after our message. Anything uncertain counts as life
 * (a page call that times out is "busy"), so a slow but working request always keeps its full wait.
 */
export const NO_ACTIVITY_MS = 90000;

/**
 * Google's anti-abuse answer shown on the page ("unusual activity"), as the UI and agent modes show it (the API path already reads
 * PUBLIC_ERROR_UNUSUAL_ACTIVITY). Only text after our own message counts, or a banner / dialog / toast, so an old message further up
 * the chat never stops a new request.
 */
export const UNUSUAL_RX = /unusual (?:activity|traffic)|PUBLIC_ERROR_UNUSUAL|automated (?:queries|requests)/i;
export function unusualIn({ body = "", alerts = "", marker = "" } = {}) {
  if (UNUSUAL_RX.test(String(alerts || ""))) return true;
  const t = String(body || "");
  const at = marker ? t.lastIndexOf(marker) : -1;
  return at >= 0 && UNUSUAL_RX.test(t.slice(at + marker.length));
}
async function unusualShown(page, marker = "") {
  const got = await bounded(page.evaluate(() => ({
    body: document.body?.innerText || "",
    alerts: [...document.querySelectorAll('[role="alert"], [role="alertdialog"], [role="dialog"], [aria-live], mat-snack-bar-container, .mat-mdc-snack-bar-container')]
      .map((el) => el.innerText || "").join("\n"),
  })), PAGE_CALL_TIMEOUT_MS, null);
  return got ? unusualIn({ ...got, marker }) : false;
}
/**
 * Flow's agent now paints with Nano Banana 3 (live 2026-12-11, Accounts 3-6), which has a small daily quota. When a batch asks for
 * more pictures than are left, the agent answers with a choice card and waits for a click:
 *   "You requested 4 images, but 🍌 Nano Banana 3 has 1 image left ... choose an option below."
 *   ○ Generate 1 image with 🍌 Nano Banana 3   ○ Switch to 🍌 Nano Banana 2.1   ○ Switch to 🍌 Nano Banana 2 Lite
 * Newer card (live 2026-12-17): no "You requested N" / "Switch to" wording — instead:
 *   "You've reached your daily image limit for 🍌 Nano Banana 3 ... switch to another available model below."
 *   [Nano Banana 2.1]  [Nano Banana 2 Lite]
 * Nothing was ever clicked, so every request sat out its whole timeout with no pictures. Reads the cards after our message
 * (the last part of the page when our message is not found) and says which option makes the WHOLE batch:
 * Nano Banana 2.1 (free) first, else 2 Lite, else Nano Banana 3 when its quota covers the request. null when no option makes every picture.
 */
export const QUOTA_CARD_RX = /You requested (\d+) images?\b|You've reached your daily image limit\b/gi;
const NB21_SWITCH_RX = /Switch to\s*\S*\s*Nano Banana 2\.1/i;
const NB21_BARE_RX = /(?:🍌\s*)?Nano Banana 2\.1\b/i;
const NB_LITE_SWITCH_RX = /Switch to\s*\S*\s*Nano Banana 2 Lite/i;
const NB_LITE_BARE_RX = /(?:🍌\s*)?Nano Banana 2 Lite\b/i;

export function quotaCardsIn(body, marker = "") {
  const t = String(body || "");
  const at = marker ? t.lastIndexOf(marker) : -1;
  const tail = at >= 0 ? t.slice(at + marker.length) : t.slice(-6000);
  const cards = [...tail.matchAll(QUOTA_CARD_RX)];
  if (!cards.length) return { count: 0, choice: null, markerFound: at >= 0 };
  const last = cards[cards.length - 1];
  const card = tail.slice(last.index, last.index + 1200);
  const requested = Number(last[1]) || 0;
  const dailyLimit = /You've reached your daily image limit/i.test(last[0]);
  const generate = card.match(/Generate (\d+) images? with\s*\S*\s*(Nano Banana[^\n]*)/i);
  const options = [];
  // Nano Banana 2.1 is free: always first (owner, 2026-12-12). Then 2 Lite; Nano Banana 3 only when neither is offered.
  // Daily-limit cards (2026-12-17) offer bare model buttons with no "Switch to" prefix.
  if (NB21_SWITCH_RX.test(card)) options.push({ label: "nano_banana_2_1", rx: NB21_SWITCH_RX });
  else if (dailyLimit && NB21_BARE_RX.test(card)) options.push({ label: "nano_banana_2_1", rx: NB21_BARE_RX });
  if (NB_LITE_SWITCH_RX.test(card)) options.push({ label: "nano_banana_2_lite", rx: NB_LITE_SWITCH_RX });
  else if (dailyLimit && NB_LITE_BARE_RX.test(card)) options.push({ label: "nano_banana_2_lite", rx: NB_LITE_BARE_RX });
  if (generate && Number(generate[1]) >= requested) options.push({ label: "generate", rx: /Generate \d+ images? with/i });
  return { count: cards.length, requested, dailyLimit, choice: options[0] || null, options, markerFound: at >= 0 };
}

/** Clicks one option of the newest quota card ("Switch to 🍌 Nano Banana 2.1" ...). True when something was clicked. */
async function clickQuotaOption(page, rx) {
  const tries = [
    page.locator('button, [role="radio"], [role="button"], [role="option"], label, li').filter({ hasText: rx }).last(),
    page.getByText(rx).last(),
  ];
  for (const loc of tries) {
    if ((await bounded(loc.count(), PAGE_CALL_TIMEOUT_MS, 0)) === 0) continue;
    const ok = await bounded(loc.click({ timeout: PAGE_CALL_TIMEOUT_MS }).then(() => true, () => false), PAGE_CALL_TIMEOUT_MS + 1000, false);
    if (ok) return true;
  }
  return false;
}

export const REPLY_GROWTH_CHARS = 40;
export function agentLooksDead({ sinceClickMs, everBusy, tiles, replyGrowth, noActivityMs = NO_ACTIVITY_MS }) {
  if (everBusy || tiles > 0) return false;
  if (replyGrowth == null || replyGrowth >= REPLY_GROWTH_CHARS) return false;
  return sinceClickMs >= noActivityMs;
}

/** Characters of page text after the last place our message (`marker`) appears; null when unreadable or not found. */
async function textAfterMarker(page, marker) {
  const t = await bounded(page.evaluate(() => document.body?.innerText || ""), PAGE_CALL_TIMEOUT_MS, null);
  if (t == null || !marker) return null;
  const at = t.lastIndexOf(marker);
  return at < 0 ? null : t.length - at - marker.length;
}

/**
 * What the account's page shows when its agent never started: a screenshot and the text after our message, next to the
 * diagnostic log, so the real cause (a dialog, a limit message, a paste never sent) can be read afterwards.
 */
export async function saveStallEvidence(page, outputDir, marker) {
  if (!outputDir) return null;
  try {
    const dir = path.join(outputDir, "agent");
    fs.mkdirSync(dir, { recursive: true });
    const stamp = new Date().toISOString().replace(/[:.]/g, "-");
    const png = path.join(dir, `stall-${stamp}.png`);
    const txt = path.join(dir, `stall-${stamp}.txt`);
    await bounded(page.screenshot({ path: png, fullPage: false }), PAGE_CALL_TIMEOUT_MS, null);
    const body = await bounded(page.evaluate(() => document.body?.innerText || ""), PAGE_CALL_TIMEOUT_MS, "");
    const editor = await bounded(page.evaluate(() => document.querySelector("div.ProseMirror")?.innerText || ""), PAGE_CALL_TIMEOUT_MS, "");
    const at = marker ? body.lastIndexOf(marker) : -1;
    fs.writeFileSync(txt, [
      `url: ${typeof page.url === "function" ? page.url() : ""}`,
      `message still in the editor: ${Boolean(marker && editor.includes(marker))}`,
      "--- page text after our message ---",
      at >= 0 ? body.slice(at, at + 6000) : "(our message was not found on the page)",
      "--- end of page text ---",
      body.slice(-3000),
    ].join("\n"));
    return { screenshot: fs.existsSync(png) ? path.basename(png) : null, text: path.basename(txt) };
  } catch {
    return null;
  }
}

/** Bottom-bar Agent toggle (aria-pressed true when Agent mode is on). Flow's 2026-12-08 layout (flow.google.com) labels it
 * "Flow agent" with only a spark / spark_off icon inside, so it is found by its label as well as by the old "Agent" text. */
function agentToggle(page) {
  return page.locator('button[aria-label="Flow agent"]').or(page.locator("button").filter({ hasText: /^Agent$/i })).first();
}

/**
 * The other Flow layout (live 2026-10-21, Account 6): no Agent toggle at all — the agent is a chat panel that is always
 * open on the right, with the same "What do you want to create?" editor and Start generation button. Its "Agent
 * instructions" button only shows while the agent is active (same signal as the toggle layout).
 */
// The agent chat panel's own controls. Flow's 2026-11-21 layout dropped "Agent instructions": its always-open panel shows
// "Agent settings", "Open session history" and Close instead (live, Account 4). Missing it, every batch waited 15 s twice and
// then made all scenes one by one (~30 s each).
export const AGENT_PANEL_SELECTOR =
  'button[aria-label="Agent instructions"], button[aria-label="Agent settings"], button[aria-label="Open session history"]';

async function agentPanelOpen(page) {
  const panel = page.locator(AGENT_PANEL_SELECTOR).first();
  if ((await bounded(panel.count(), PAGE_CALL_TIMEOUT_MS, 0)) === 0) return false;
  return Boolean(await bounded(panel.isVisible(), PAGE_CALL_TIMEOUT_MS, false));
}

async function agentModeOn(page) {
  const btn = agentToggle(page);
  if ((await bounded(btn.count(), PAGE_CALL_TIMEOUT_MS, 0)) === 0) return agentPanelOpen(page);
  return (await bounded(btn.getAttribute("aria-pressed", { timeout: PAGE_CALL_TIMEOUT_MS }), PAGE_CALL_TIMEOUT_MS, null)) === "true";
}

/**
 * Turn on Flow's Agent mode. Create mode's Start generation makes one image;
 * Agent mode's same button plans one still per scene in the pasted message.
 */
export async function ensureAgentMode(page, { timeoutMs = 15000 } = {}) {
  const deadline = Date.now() + timeoutMs;
  const btn = agentToggle(page);
  // Either layout's control: the toggle, or the chat panel's own buttons (no 15 s wait for a toggle that is not there).
  await Promise.any([
    btn.waitFor({ state: "visible", timeout: timeoutMs }),
    page.locator(AGENT_PANEL_SELECTOR).first().waitFor({ state: "visible", timeout: timeoutMs }),
  ]).catch(() => {});
  if ((await bounded(btn.count(), PAGE_CALL_TIMEOUT_MS, 0)) === 0) {
    // Chat-panel layout: no toggle to press; the agent is on when its panel is open.
    if (await agentPanelOpen(page)) return { ok: true, reason: "agent_panel" };
    return { ok: false, reason: "agent_toggle_missing" };
  }
  while (Date.now() < deadline) {
    if (await agentModeOn(page)) {
      // Agent instructions control appears once Agent is active (confirmed live).
      return { ok: true, reason: "pressed" };
    }
    await bounded(btn.click({ timeout: PAGE_CALL_TIMEOUT_MS }), PAGE_CALL_TIMEOUT_MS, undefined);
    await new Promise((r) => setTimeout(r, 500));
  }
  return { ok: await agentModeOn(page), reason: (await agentModeOn(page)) ? "pressed" : "toggle_stuck" };
}

async function setEditorText(page, editor, text) {
  await editor.click();
  await page.keyboard.press(process.platform === "darwin" ? "Meta+A" : "Control+A");
  await page.keyboard.press("Backspace");
  const ok = await boundedOrThrow(page.evaluate((t) => {
    const el =
      document.querySelector('div.ProseMirror[aria-label="What do you want to create?"]') ||
      document.querySelector("div.ProseMirror");
    if (!el) return false;
    el.focus();
    return document.execCommand("insertText", false, t);
  }, text), PAGE_CALL_TIMEOUT_MS, "paste the scene list");
  if (!ok) await page.keyboard.insertText(text);
}

/**
 * One Agent-UI bulk request: enable Agent mode, paste `message`, click Start
 * generation, wait until `expectedCount` new stills (or timeout / stop).
 */
export async function generateAgentBatchViaUI(page, {
  message,
  expectedCount,
  timeoutMs = 300000,
  shouldStop = null,
  outputDir = null,
  referenceImages = [],
  noActivityMs = NO_ACTIVITY_MS,
} = {}) {
  const startedAt = Date.now();
  const diag = {
    ts: null,
    stage: "start",
    outcome: "unknown",
    expectedCount: Number(expectedCount) || 0,
    foundCount: 0,
    generationClickedAt: null,
    agentMode: null,
    error: null,
    totalElapsedMs: null,
  };
  const n = Math.max(0, Number(expectedCount) || 0);
  if (!message || !n) {
    diag.outcome = "bad_args";
    writeUiAgentLog(outputDir, diag);
    throw tagSubmission(new Error("UI agent requires a message and expectedCount >= 1"), Submission.NOT_SUBMITTED);
  }

  try {
    diag.stage = "waiting_for_flow_ready";
    await waitForFlowReady(page);

    diag.stage = "ensure_agent_mode";
    const mode = await ensureAgentMode(page);
    diag.agentMode = mode;
    if (!mode.ok) {
      diag.outcome = "agent_mode_off";
      writeUiAgentLog(outputDir, { ...diag, ts: new Date().toISOString(), totalElapsedMs: Date.now() - startedAt });
      throw tagSubmission(
        new Error("Flow UI Agent toggle could not be turned on (would Create one image instead of a bulk batch)"),
        Submission.NOT_SUBMITTED,
      );
    }

    // Flow's agent-only layout (2026-11-21) defaults to "Confirm before generating: Always": the agent lists its plan and waits
    // for a yes, so a pasted scene list made nothing until the reply timed out and every scene fell back to one-by-one stills.
    diag.stage = "agent_confirm_never";
    diag.agentConfirm = await bounded(setAgentConfirmNever(page), 20000, "timeout").catch((e) => `error: ${e?.message || e}`);

    if (referenceImages && referenceImages.length) {
      diag.stage = "attaching_references";
      try {
        const ref = await attachReferenceImages(page, referenceImages);
        diag.references = ref.attached;
        diag.referencesUploaded = ref.uploaded;
        if (ref.missing && ref.missing.length) {      // some later references could not be attached: sent with the ones that were; the picker text is kept for the fix
          diag.referencesMissing = ref.missing;
          try { fs.writeFileSync(path.join(outputDir, "reference-picker.txt"), ref.pickerText || ""); } catch {}
        }
      } catch (e) {
        // Never send the scenes without the pictures that were asked for.
        diag.outcome = "references_not_attached";
        diag.error = e?.message || String(e);
        throw tagSubmission(new Error(`Reference images were not attached, nothing was sent: ${diag.error}`), Submission.NOT_SUBMITTED);
      }
    }

    if (await unusualShown(page)) {
      // Google is already showing "unusual activity" on this account: nothing is pasted, its scenes go to another account.
      diag.outcome = "unusual_activity";
      writeUiAgentLog(outputDir, { ...diag, ts: new Date().toISOString(), totalElapsedMs: Date.now() - startedAt });
      const err = new Error("Flow shows 'unusual activity' on this account (before anything was sent)");
      err.unusual = true;
      throw tagSubmission(err, Submission.NOT_SUBMITTED);
    }

    diag.stage = "locating_prompt_editor";
    const editor = page.locator(PROMPT_EDITOR_SELECTOR).first();
    await editor.waitFor({ state: "visible", timeout: 20000 });

    diag.stage = "entering_message";
    await setEditorText(page, editor, message);
    diag.messageChars = String(message).length;

    // Flow may cut a very long paste: never send a scene list that lost scenes (the runner splits the batch and retries).
    const pasted = await bounded(
      page.evaluate(() => (document.querySelector("div.ProseMirror")?.innerText || "")), PAGE_CALL_TIMEOUT_MS, null);
    diag.pastedChars = pasted == null ? null : squash(pasted).length;
    if (pasted != null && squash(pasted).length < squash(message).length * 0.97) {
      diag.outcome = "paste_truncated";
      await clearPromptEditor(page);
      const err = new Error(`Flow kept ${diag.pastedChars} of ${squash(message).length} characters of the scene list`);
      err.pasteTruncated = true;
      throw tagSubmission(err, Submission.NOT_SUBMITTED);
    }

    // Re-check Agent is still on after typing (UI can reset the toggle).
    if (!(await agentModeOn(page))) {
      const again = await ensureAgentMode(page, { timeoutMs: 8000 });
      diag.agentModeRecheck = again;
      if (!again.ok) {
        diag.outcome = "agent_mode_lost";
        writeUiAgentLog(outputDir, { ...diag, ts: new Date().toISOString(), totalElapsedMs: Date.now() - startedAt });
        throw tagSubmission(new Error("Flow Agent mode turned off before send"), Submission.NOT_SUBMITTED);
      }
    }

    const known = new Set((await collectAllStillUrls(page)).map(mediaKey).filter(Boolean));
    // A reference uploaded just now lands in the gallery a few seconds later, as a tile like any still: wait for it (nothing is generated
    // yet, so every new tile is an upload) and count it as already there. Counted as new, it filled the expected count and ended the wait
    // while the agent was still painting (Jung Theory 2026-11-08: timeout_no_media 11 s after the click, references ["jungref1_..."]).
    const uploads = (diag.referencesUploaded || []).length;
    if (uploads) {
      const before = known.size;
      for (let waited = 0; waited < REFERENCE_TILE_WAIT_MS && known.size - before < uploads; waited += 1000) {
        await new Promise((r) => setTimeout(r, 1000));
        for (const u of await collectAllStillUrls(page)) { const k = mediaKey(u); if (k) known.add(k); }
      }
      diag.referenceTilesSeen = known.size - before;
    }
    diag.preExistingStillCount = known.size;

    diag.stage = "locating_generate_button";
    const genBtn = page.locator(GENERATE_BUTTON_SELECTOR).first();
    await genBtn.waitFor({ state: "visible", timeout: 15000 });

    if (shouldStop?.()) {
      diag.outcome = "stopped_before_click";
      throw tagSubmission(new Error("Stopped before the agent request was sent"), Submission.NOT_SUBMITTED);
    }

    diag.stage = "clicking_generate";
    const marker = pasteMarker(message);
    diag.generationClickedAt = Date.now();
    await genBtn.click();

    diag.stage = "waiting_for_stills";
    const ordered = [];
    const seen = new Set();
    const deadline = Date.now() + timeoutMs;
    let lastNewAt = Date.now();
    let everBusy = false;
    let replyBase = null;
    let replyGrowth = null;
    let quotaAnswered = 0;
    while (Date.now() < deadline && !shouldStop?.()) {
      // The whole gallery, not just the rendered window: new tiles below it were invisible and the wait ended early.
      const urls = await collectAllStillUrls(page);
      for (const url of urls) {
        const key = mediaKey(url);
        if (!key || known.has(key) || seen.has(key)) continue;
        seen.add(key);
        ordered.push({ key, url });
        lastNewAt = Date.now();
      }
      const busy = await agentStillBusy(page);
      diag.agentBusy = busy;
      if (busy) everBusy = true;
      if (ordered.length < n) {
        // A Nano Banana 3 quota card waits for a click (agent is idle while it waits). Answer before the
        // "no activity" give-up, including the 2026-12-17 daily-limit card with bare model buttons.
        const body = await bounded(page.evaluate(() => document.body?.innerText || ""), PAGE_CALL_TIMEOUT_MS, null);
        const q = body == null ? null : quotaCardsIn(body, marker);
        // Our message not found on the page (Account 3's layout): only a card asking for exactly this batch's count is ours.
        // Daily-limit cards have no requested count — accept them only when our paste marker is on the page.
        if (q && q.count > quotaAnswered && (q.markerFound || q.requested === n)) {
          quotaAnswered = q.count;
          diag.quotaCards = (diag.quotaCards || []).concat({
            requested: q.requested, dailyLimit: !!q.dailyLimit,
            options: (q.options || []).map((o) => o.label), choice: q.choice?.label || null,
          });
          const clicked = q.choice ? await clickQuotaOption(page, q.choice.rx) : false;
          diag.quotaCards[diag.quotaCards.length - 1].clicked = clicked;
          if (!clicked) {
            diag.quotaBlocked = true;      // no option makes the pictures: hand the scenes on now, not after the whole wait
            break;
          }
          lastNewAt = Date.now();
          everBusy = true;                 // the agent works on after the click: never "dead" because of the card
        }
      }
      if (!everBusy && !ordered.length) {
        const after = await textAfterMarker(page, marker);
        if (after != null) {
          if (replyBase == null) replyBase = after;
          replyGrowth = after - replyBase;
        }
        if (agentLooksDead({ sinceClickMs: Date.now() - diag.generationClickedAt, everBusy, tiles: ordered.length, replyGrowth, noActivityMs })) {
          diag.noActivity = true;      // never started: its scenes go on now (see agent-runner noPictureAnywhere)
          break;
        }
      }
      if (!ordered.length && Date.now() - diag.generationClickedAt > 3000 && (await unusualShown(page, marker))) {
        diag.unusual = true;         // Google answered this paste with "unusual activity": nothing will come, hand the scenes on now
        break;
      }
      if (ordered.length >= n && !busy) break;
      if (!busy && !ordered.length && Date.now() - diag.generationClickedAt > REFUSAL_GRACE_MS && (await agentRefusals(page, marker)) > 0) {
        diag.refused = true;      // refused in reply to THIS paste and nothing made: stop now, not after the whole timeout
        break;
      }
      if (ordered.length >= n && Date.now() - lastNewAt > 8000) break;
      // Some stills but not all: the agent paints in bursts and its busy text is not reliable, so allow a long quiet gap.
      if (ordered.length > 0 && ordered.length < n && !busy && Date.now() - lastNewAt > PARTIAL_QUIET_MS) break;
      await new Promise((r) => setTimeout(r, 1500));
    }

    // Last look before prompt reading: a tile can land in the same beat we would have given up
    // (sedi 2026-11-05: Accounts 7–9 abandoned, then preExistingStillCount grew on the next try).
    for (const url of await collectAllStillUrls(page)) {
      const key = mediaKey(url);
      if (!key || known.has(key) || seen.has(key)) continue;
      seen.add(key);
      ordered.push({ key, url });
    }

    diag.stage = "reading_tile_prompts";
    // Take every new tile we saw (not only first N) so out-of-order gallery still maps by text.
    // Gallery order (top to bottom), so each tile is found by scrolling a little further down.
    const wanted = new Set(ordered.map((o) => o.key));
    const urls = (await collectAllStillUrls(page)).filter((u) => wanted.has(mediaKey(u)));
    for (const o of ordered) if (!urls.some((u) => mediaKey(u) === o.key)) urls.push(o.url);
    const images = await readPromptsForStillUrls(page, urls);
    diag.foundCount = images.length;
    diag.rawTileCount = ordered.length;
    diag.promptedCount = images.filter((t) => t.prompt).length;
    diag.samplePrompts = images.map((t) => String(t.prompt || "").slice(0, 100));
    diag.promptLengths = images.map((t) => String(t.prompt || "").length);
    diag.reuseFailures = images.failures || [];
    diag.agentModeFinal = await agentModeOn(page);
    if (images.length < n) diag.mediaInventory = await mediaInventory(page);
    diag.outcome =
      images.length >= n && images.every((t) => t.prompt)
        ? "success"
        : images.length > 0
          ? "partial"
          : diag.refused
            ? "refused"
            : diag.unusual
              ? "unusual_activity"
            : diag.quotaBlocked
              ? "quota_blocked"
            : shouldStop?.()
              ? "stopped"
              : diag.noActivity
                ? "no_activity"
                : "timeout_no_media";
    diag.everBusy = everBusy;
    diag.replyGrowth = replyGrowth;
    if (!images.length && !diag.refused && !shouldStop?.()) diag.stallEvidence = await saveStallEvidence(page, outputDir, marker);

    return { clicked: true, images, diag };
  } catch (e) {
    if (e?.submission) throw e;
    diag.outcome = diag.generationClickedAt ? "error_after_click" : "error_before_click";
    diag.error = e?.message || String(e);
    const err = e instanceof Error ? e : new Error(String(e));
    throw tagSubmission(err, diag.generationClickedAt ? Submission.UNKNOWN : Submission.NOT_SUBMITTED);
  } finally {
    diag.ts = new Date().toISOString();
    diag.totalElapsedMs = Date.now() - startedAt;
    writeUiAgentLog(outputDir, diag);
  }
}
