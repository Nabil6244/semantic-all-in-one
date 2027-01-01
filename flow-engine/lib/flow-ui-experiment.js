/**
 * UI-driven Flow image generation.
 *
 * Drives Flow's actual web UI (real prompt editor, real "Start generation"
 * button) instead of calling the private `ogiZ0b` batchexecute RPC. Built
 * because the direct-RPC path (flow-api.js/generateOneImage) has been
 * consistently rejected by Google with PUBLIC_ERROR_UNUSUAL_ACTIVITY on this
 * account, while this UI-driven path completed successfully in live testing
 * (2026-09-23) — so `generateOneImageViaUI` is now used as the image
 * generation path in batch-runner.js. It does not call `ogiZ0b`,
 * `batchexecute`, or any private RPC anywhere in this file.
 *
 * No stealth/anti-detection behavior: `pressSequentially()` (real per-
 * character keyboard events) is used only because Flow's prompt box is a
 * ProseMirror contenteditable editor that requires real keyboard events to
 * register input at all. No artificial delay is added anywhere.
 *
 * Honest limitation: the "generation complete" detector is a best-effort
 * heuristic (poll for a new <img>/<video> served from the confirmed Flow
 * media CDN host, flow-content.google) rather than a captured, documented
 * DOM signal — it has worked in live testing but hasn't been proven against
 * every UI state (e.g. a failed generation shown in the UI itself).
 */

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createHash } from "node:crypto";
import { waitForFlowReady, MissingMediaIdError, QuotaError } from "./flow-api.js";
import { creditReplies, newestShortage } from "./credit-card.js";
import { Submission, tagSubmission } from "./generation-state.js";
import { attachReferenceImages, attachVoice, clearBlockingOverlay, closePicker } from "./flow-references.js";
import { collectAllStillUrls, collectAllVideoUrls, readPromptsForStillUrls } from "./flow-ui-agent.js";
import { wordsOf } from "./agent-api.js";

/**
 * A UI generation that produced nothing: if Generate was clicked (or the click was attempted) the job may still finish on
 * Flow, so the outcome is UNKNOWN and the page may later show this job's tile; otherwise nothing was submitted.
 */
export function uiFailure(kind, diag) {
  // The account cannot pay: Flow answered, made nothing and billed nothing, although Generate was clicked. As "maybe submitted"
  // the scene was held for a manual Retry and never went to another account (Saad's Mac, 2026-12-25).
  if (diag.outcome === "out_of_credits") {
    const err = new QuotaError(`This Flow account has not enough credits left (${diag.agentReply || "nothing was made or billed"})`);
    err.creditsBackAt = diag.credits?.backAt || null;
    return tagSubmission(err, Submission.REJECTED);
  }
  const clicked = Boolean(diag.generationClickedAt);
  const err = new MissingMediaIdError(
    `Flow UI generation did not produce ${kind === "video" ? "a video" : "an image"} (outcome: ${diag.outcome}${diag.error ? `, ${diag.error}` : ""})`,
  );
  err.generateClicked = clicked;
  err.pageMayShowLateResult = clicked;
  // The page offered no settings control (Flow's agent-panel layout, or right after an agent batch): this account cannot make a
  // single picture now, and nothing was sent. batch-runner hands the scene to another account instead of looping here.
  err.layoutUnsupported = !clicked && diag.outcome === "no_visible_settings_control";
  return tagSubmission(err, clicked ? Submission.UNKNOWN : Submission.NOT_SUBMITTED);
}

const PROMPT_EDITOR_SELECTOR = "div.ProseMirror";
const GENERATE_BUTTON_SELECTOR = 'button[aria-label="Start generation"]';
/**
 * Two legitimate Flow toolbar variants confirmed live (2026-09-23): a
 * project can render either "Settings trigger" (the original selector) or,
 * on accounts assigned to what looks like an "Agent" toolbar experiment
 * cohort, a differently-labeled "Settings" button instead — with the legacy
 * "Settings trigger" element still present in the DOM but explicitly
 * `hidden`. Preference order matches which one has been observed working:
 * "Settings trigger" first (the original, still-common case), "Settings"
 * second. Never assumes either variant is the only one, and never clicks a
 * hidden/disabled element.
 */
const SETTINGS_CONTROL_SELECTORS = ['button[aria-label="Settings trigger"]', 'button[aria-label="Settings"]'];
/** Real button labels confirmed live in the settings panel's mode toggle
 * group (role="radio" buttons: Image / Video / Frames / Ingredients). */
const MODE_TOGGLE_LABEL = { image: "Image", video: "Video", ingredients: "Ingredients" };
/** Confirmed live in earlier ogiZ0b response captures this investigation. */
const MEDIA_HOST = "flow-content.google";
/**
 * Second result-URL shape (confirmed live 2026-09-30 in a real project): a
 * finished video tile is an <img alt="Generated video thumbnail"> on
 * flow.google.com/asb/<token>, which becomes a <video> on
 * flow.google.com/asb/<token>=mm,22,15 (thumbnail and video share the token).
 * Neither lives on MEDIA_HOST nor has "/video/" in it, so a run whose page
 * only ever shows this shape was never detected: the video finished on Flow
 * but the wait loop timed out and it was never downloaded. GET on the
 * "=mm,22,15" URL returns the full video/mp4 with the account's session.
 */
const ASB_VIDEO_SUFFIX = "=mm,22,15";
/**
 * Flow's Agent view (the toolbar variant with no Image/Video switch, see
 * runUiGeneration) shows a finished still as <img alt="Option N"> in the chat
 * and as <img alt="Tile displaying a user's image"> in the grid, both on
 * flow.google.com/asb/<token>=s1600-rw (confirmed live 2026-10-03: 80 of 81
 * Agent-view image generations timed out while those tiles sat on the page,
 * because only flow-content.google/image URLs were recognised). GET on
 * "<token>=s0" returns the original JPEG (the "=s1600-rw" form is WebP).
 */
const ASB_IMAGE_SUFFIX = "=s0";
const ASB_TOKEN_RE = /\/asb\/([^=?&#]+)/;

/**
 * Turns an asb thumbnail/video URL into the {mediaId, fifeUrl} pair the rest
 * of the pipeline expects. The token is a signed media reference, so it is
 * never used as the id itself (ids are logged) -- a short hash of it is.
 */
export function resolveAsbVideo(url) {
  const m = ASB_TOKEN_RE.exec(url || "");
  if (!m) return null;
  const base = String(url).split(/[=?&#]/)[0];
  return {
    mediaId: `asb-${createHash("sha256").update(m[1]).digest("hex").slice(0, 16)}`,
    fifeUrl: `${base}${ASB_VIDEO_SUFFIX}`,
  };
}
/** Image counterpart of resolveAsbVideo: {mediaId, fifeUrl} for an asb still. */
export function resolveAsbImage(url) {
  const m = ASB_TOKEN_RE.exec(url || "");
  if (!m) return null;
  const base = String(url).split(/[=?&#]/)[0];
  return {
    mediaId: `asb-${createHash("sha256").update(m[1]).digest("hex").slice(0, 16)}`,
    fifeUrl: `${base}${ASB_IMAGE_SUFFIX}`,
  };
}
/** Any radio in the mode-toggle group is a reliable "settings panel is open"
 * signal, independent of which mode we're about to select. */
const SETTINGS_PANEL_SIGNAL_SELECTOR = 'button[role="radio"]';

/**
 * Reads a candidate Settings control's current state without touching
 * anything — used both to log instrumentation and to decide whether a click
 * actually caused a transition. Never touches cookies/session data.
 */
/** Switch Flow's bottom-bar Agent toggle off if it is on. Returns whether it was on. Never throws. */
export async function turnAgentModeOff(page, { timeoutMs = 5000 } = {}) {
  try {
    const btn = page.locator('button[aria-label="Flow agent"]').or(page.locator("button").filter({ hasText: /^Agent$/i })).first();   // (2026-12-08 label)
    if ((await btn.count()) === 0) return false;
    const on = async () => (await btn.getAttribute("aria-pressed", { timeout: 2000 }).catch(() => null)) === "true";
    if (!(await on())) return false;
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline && (await on())) {
      await btn.click({ timeout: 2000 }).catch(() => {});
      await new Promise((r) => setTimeout(r, 400));
    }
    return true;
  } catch {
    return false;
  }
}

async function inspectSettingsControl(page, control) {
  const attached = await control
    .count()
    .then((c) => c > 0)
    .catch(() => false);
  if (!attached) return { attached: false, visible: false, enabled: null, rect: null, radioCount: 0 };
  const visible = await control.isVisible().catch(() => false);
  const enabled = await control.isEnabled().catch(() => null);
  const rect = await control.boundingBox().catch(() => null);
  const radioCount = await page.locator(SETTINGS_PANEL_SIGNAL_SELECTOR).count().catch(() => 0);
  return { attached, visible, enabled, rect, radioCount };
}

/**
 * Picks the first visible AND enabled Settings control on this page, live,
 * every call — never a stored/cached choice, so it's inherently correct per
 * Page/account and adapts automatically if a page's variant changes between
 * calls. Never returns a hidden or disabled element.
 */
async function findVisibleSettingsControl(page) {
  const checked = [];
  for (const selector of SETTINGS_CONTROL_SELECTORS) {
    const locator = page.locator(selector).first();
    const state = await inspectSettingsControl(page, locator);
    checked.push({ selector, ...state });
    if (state.attached && state.visible && state.enabled) {
      return { selector, locator, checked };
    }
  }
  return { selector: null, locator: null, checked };
}

/**
 * Clicks whichever Settings control is actually visible/clickable on this
 * page and verifies the panel opened (any mode-toggle radio becomes
 * visible), retrying a bounded number of times if it doesn't — rather than
 * sleeping a fixed duration. Confirmed live (2026-09-23 investigation):
 * "Settings trigger" is not the only legitimate control — some accounts
 * render a different "Settings" button instead, with "Settings trigger"
 * present but `hidden`. Re-checks which control is visible on every attempt
 * (not just once) so this adapts even if the variant changes mid-run.
 */
async function openSettingsPanelWithRetry(page, diag, { maxAttempts = 3, perAttemptTimeoutMs = 4000 } = {}) {
  const attempts = [];
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    const { selector, locator, checked } = await findVisibleSettingsControl(page);

    if (!locator) {
      attempts.push({
        attempt,
        ts: new Date().toISOString(),
        candidatesChecked: checked,
        selectedSelector: null,
        clickError: "no visible/enabled Settings control found",
        domChanged: false,
        imageRadioVisibleAfter: false,
      });
      // Confirmed live (2026-09-24 investigation): a fresh project's — and
      // in fact ANY project's — composer/Settings UI takes ~1.4-4.7s to
      // mount after navigation (waitForFlowReady only checks reCAPTCHA + a
      // project URL, not the actual Angular UI). This branch used to `continue`
      // immediately with no wait, so all `maxAttempts` could burn through in
      // well under a second — nowhere near that real render delay. Actually
      // wait for either control to become visible before retrying the find.
      await page
        .waitForSelector(SETTINGS_CONTROL_SELECTORS.join(", "), {
          state: "visible",
          timeout: perAttemptTimeoutMs,
        })
        .catch(() => {});
      continue; // bounded retry — the control may become available shortly
    }

    const before = checked.find((c) => c.selector === selector);

    let clickError = null;
    try {
      await locator.click({ timeout: perAttemptTimeoutMs });
    } catch (e) {
      clickError = e?.message || String(e);
      if (/intercepts pointer events/.test(clickError)) {   // something sits over the page: close it, the next try clicks
        const ov = await clearBlockingOverlay(page).catch(() => null);
        if (ov) (diag.overlaysCleared = diag.overlaysCleared || []).push(ov);
      }
    }

    let imageRadioVisibleAfter = false;
    try {
      await page.locator(SETTINGS_PANEL_SIGNAL_SELECTOR).first().waitFor({ state: "visible", timeout: perAttemptTimeoutMs });
      imageRadioVisibleAfter = true;
    } catch {
      imageRadioVisibleAfter = false;
    }

    const after = await inspectSettingsControl(page, locator);

    attempts.push({
      attempt,
      ts: new Date().toISOString(),
      candidatesChecked: checked,
      selectedSelector: selector,
      controlHiddenOrDisabled: !(before.visible && before.enabled),
      radioCountBefore: before.radioCount,
      radioCountAfter: after.radioCount,
      clickError,
      domChanged: after.radioCount !== before.radioCount,
      imageRadioVisibleAfter,
    });

    if (imageRadioVisibleAfter) {
      diag.settingsTriggerClickAttempts = attempts;
      diag.selectedSettingsSelector = selector;
      return true;
    }
  }
  diag.settingsTriggerClickAttempts = attempts;
  const anyControlEverFound = attempts.some((a) => a.selectedSelector);
  diag.selectedSettingsSelector = attempts.find((a) => a.selectedSelector)?.selectedSelector || null;
  if (!anyControlEverFound) {
    diag.noVisibleSettingsControl = true;
  }
  return false;
}

/** "match" when the tile's Reuse prompt is the prompt that was sent, "mismatch" when it is another, "unreadable" otherwise. */
async function tilePromptCheck(page, url, prompt) {
  try {
    const [tile] = await readPromptsForStillUrls(page, [url]);
    if (!tile?.prompt) return "unreadable";
    const got = wordsOf(tile.prompt);
    const want = wordsOf(prompt);
    return got && want && (got === want || got.includes(want) || want.includes(got)) ? "match" : "mismatch";
  } catch {
    return "unreadable";
  }
}

function writeUiLog(outputDir, entry) {
  try {
    const dir = outputDir || os.tmpdir();
    const logPath = path.join(dir, "flow-ui-generation.log");
    fs.appendFileSync(logPath, JSON.stringify(entry) + "\n");
  } catch (writeErr) {
    console.error(
      `[flow-ui] failed to write log: ${writeErr?.code || "?"} ${writeErr?.message || writeErr}`,
    );
  }
}

/**
 * Live 2026-10-22: a video that has just finished shows as <img alt="Generated video thumbnail"> on
 * flow-content.google/image/... (a JPEG), which is neither a /video/ nor an /asb/ URL, so the wait ran out while the video
 * sat on the page. Hovering the tile loads its <video>, an /asb/ URL that returns the mp4: that URL is returned. If the
 * hover shows nothing, the page is reloaded (at most twice), which redraws the tile as an /asb/ thumbnail the normal
 * check knows. Never clicks anything.
 */
async function videoBehindThumbnail(page, known, diag) {
  const thumb = await page
    .evaluate(
      ({ host, known }) => {
        const el = Array.from(document.querySelectorAll("img[src]")).find(
          (e) => e.src.includes(host) && /video thumbnail/i.test(e.alt || "") && !known.includes(e.src),
        );
        if (!el) return null;
        const r = el.getBoundingClientRect?.() || { x: 0, y: 0, width: 0, height: 0 };
        return { src: el.src, x: r.x + r.width / 2, y: r.y + r.height / 2 };
      },
      { host: MEDIA_HOST, known },
    )
    .catch(() => null);
  if (!thumb) return null;
  diag.videoThumbnailSeen = true;
  await page.mouse?.move(thumb.x, thumb.y).catch(() => {});
  const knownTokens = known.map((u) => ASB_TOKEN_RE.exec(u || "")?.[1]).filter(Boolean);
  for (let i = 0; i < 8; i++) {
    const src = await page
      .evaluate(
        ({ host, knownTokens }) => {
          for (const v of document.querySelectorAll("video")) {
            const u = v.currentSrc || v.src || "";
            const tok = /\/asb\/([^=?&#]+)/.exec(u)?.[1];
            if ((tok && !knownTokens.includes(tok)) || (u.includes(host) && u.includes("/video/"))) return u;
          }
          return null;
        },
        { host: MEDIA_HOST, knownTokens },
      )
      .catch(() => null);
    if (src) {
      diag.videoFoundBy = "hover";
      return src;
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  diag.videoThumbnailReloads = (diag.videoThumbnailReloads || 0) + 1;
  if (diag.videoThumbnailReloads <= 2 && typeof page.reload === "function") {
    await page.reload({ waitUntil: "domcontentloaded" }).catch(() => {});
    await waitForFlowReady(page).catch(() => {});
  }
  return null;
}

/**
 * Core UI-driven generation. Returns the media URL (never downloads it) plus
 * a mediaId parsed from that URL, matching what extractOgiZ0bImageResult
 * already does for the RPC path's response — same {mediaId, fifeUrl} shape.
 */
async function runUiGeneration(page, prompt, opts = {}) {
  const timeoutMs = opts.timeoutMs || 20000;
  const generationTimeoutMs = opts.generationTimeoutMs || 120000;
  const startedAt = Date.now();

  const diag = {
    ts: null,
    stage: "start",
    outcome: "unknown",
    projectPageReached: false,
    modeSelected: null,
    promptEditorFound: false,
    promptEntered: false,
    generationButtonFound: false,
    settingsTriggerClickAttempts: null,
    selectedSettingsSelector: null,
    noVisibleSettingsControl: false,
    preExistingMediaCount: null,
    generationClickedAt: null,
    generationCompletedAt: null,
    generatedImageDetected: false,
    mediaUrlDetected: false,
    totalElapsedMs: null,
    error: null,
  };

  let mediaUrl = null;

  try {
    diag.stage = "waiting_for_flow_ready";
    await waitForFlowReady(page);
    diag.projectPageReached = true;

    // A UI Agent batch leaves Flow's bottom-bar "Agent" toggle on, which hides the settings control this path needs
    // (every first single Generate after an agent batch failed with no_visible_settings_control, then reloaded). Turn it off.
    diag.agentToggleWasOn = await turnAgentModeOff(page);
    // An asset picker left open by the last clip (a voice stays selected in it) takes the Settings click: close it first.
    await closePicker(page).catch(() => {});
    { const ov = await clearBlockingOverlay(page).catch(() => null); if (ov) diag.overlayBefore = ov; }

    // A video with reference pictures (a host who keeps his face) is Flow's "Ingredients" video mode.
    const refs = Array.isArray(opts.referenceImages) ? opts.referenceImages.filter(Boolean) : [];
    const toggleMode = opts.mode === "video" && refs.length ? "ingredients" : opts.mode;
    if (opts.mode && MODE_TOGGLE_LABEL[toggleMode]) {
      diag.stage = "selecting_mode";
      const modeBtn = page
        .locator('button[role="radio"]')
        .filter({ hasText: MODE_TOGGLE_LABEL[toggleMode] })
        .first();

      // Reading the panel's live DOM state on every call (never a stored/
      // shared flag) so this is inherently correct per Page/account — state
      // lives only in that page's own DOM. Confirmed live this is NOT a
      // toggle-state bug: `panelAlreadyOpen` was already correctly `false`
      // on every failing attempt. The actual issue (see
      // openSettingsPanelWithRetry's doc comment) is that the trigger click
      // itself sometimes has no effect, specifically right after a
      // generation completes — handled by retrying the click until the
      // panel's own DOM signal confirms it opened.
      const panelAlreadyOpen = await modeBtn.isVisible().catch(() => false);
      let usedAgentDefaults = false;
      if (!panelAlreadyOpen) {
        const opened = await openSettingsPanelWithRetry(page, diag);
        if (!opened) {
          diag.outcome = diag.noVisibleSettingsControl
            ? "no_visible_settings_control"
            : "settings_trigger_click_no_transition";
          return { mediaId: null, fifeUrl: null, diag };
        }

        // Confirmed live (2026-09-23): the Settings control this opens is
        // not always the classic per-generation Image/Video toggle. On the
        // "Agent" UI variant it instead opens a global generation-defaults
        // dialog (aspect ratio/count/model for image and video, no
        // Image/Video radio) — its own role="radio" buttons (aspect ratio,
        // count) are what satisfied SETTINGS_PANEL_SIGNAL_SELECTOR above.
        // Detect that case by the absence of a matching-labeled radio, close
        // the dialog with its own Back control (not relied on to respond to
        // Escape), and proceed straight to the prompt editor — Agent UI has
        // no per-generation mode step, it just uses the saved defaults.
        const hasModeToggle = (await modeBtn.count().catch(() => 0)) > 0;
        if (!hasModeToggle) {
          usedAgentDefaults = true;
          const backBtn = page.locator('button[aria-label="Back"]').first();
          if (await backBtn.isVisible().catch(() => false)) {
            await backBtn.click().catch(() => {});
          } else {
            await page.keyboard.press("Escape").catch(() => {});
          }
        } else {
          await modeBtn.waitFor({ state: "visible", timeout: timeoutMs }).catch(() => {});
        }
      }

      if (usedAgentDefaults) {
        diag.modeSelected = "agent-defaults";
      } else {
        const alreadySelected = (await modeBtn.getAttribute("aria-checked").catch(() => null)) === "true";
        if (!alreadySelected) {
          await modeBtn.click();
        }
        diag.modeSelected = opts.mode;
        // One picture per prompt: Flow's panel can default to x2 outputs, which painted every scene twice (owner 2027-01-01).
        if (opts.mode === "image") {
          const one = page.locator('button[role="radio"]').filter({ hasText: /^\s*x1\s*$/ }).first();
          if (await one.isVisible().catch(() => false)) {
            if ((await one.getAttribute("aria-checked").catch(() => null)) !== "true") await one.click().catch(() => {});
            diag.outputs = "x1";
          } else diag.outputs = "x1_not_found";
        }

        if (!panelAlreadyOpen) {
          await page.keyboard.press("Escape");
        }
      }
    }

    // Flow's agent-only layout (2026-11-21) has no Video switch, and its Agent settings default to "Confirm before generating:
    // Always": with reference pictures attached the agent made stills and waited for a yes (Prepper Host talking clips came back
    // as images). For a video, that project's agent is set to Never, so the one request becomes the one video.
    // Images too (2026-11-21): on "Always" the agent plans the still and waits for a yes, so every picture sat until the timeout.
    // Every video and image, whatever layout was detected: "not_found" (no Agent settings button) costs nothing.
    if (opts.mode === "video" || opts.mode === "image") {
      diag.stage = "agent_no_confirm";
      diag.agentConfirm = await setAgentConfirmNever(page).catch((e) => `error: ${e?.message || e}`);
    }

    diag.stage = "locating_prompt_editor";
    const editor = page.locator(PROMPT_EDITOR_SELECTOR).first();
    await editor.waitFor({ state: "visible", timeout: timeoutMs });
    diag.promptEditorFound = true;

    diag.stage = "entering_prompt";
    await editor.click();
    await page.keyboard.press(process.platform === "darwin" ? "Meta+A" : "Control+A");
    await page.keyboard.press("Backspace");
    if (refs.length) {
      // Never send the clip without the pictures that were asked for (it would show someone else).
      diag.stage = "attaching_references";
      try {
        const ref = await attachReferenceImages(page, refs);
        diag.references = ref.attached;
        diag.referencesUploaded = ref.uploaded;
        if (ref.missing && ref.missing.length) diag.referencesMissing = ref.missing;
      } catch (e) {
        diag.outcome = "references_not_attached";
        diag.error = e?.message || String(e);
        return { mediaId: null, fifeUrl: null, diag };
      }
      await editor.click();
    }
    if (opts.voice?.name) {
      // One Flow voice for the host in every clip; never send the clip in a made-up voice instead.
      diag.stage = "attaching_voice";
      try {
        diag.voice = await attachVoice(page, opts.voice.name, { performance: opts.voice.performance || "" });
      } catch (e) {
        diag.outcome = "voice_not_attached";
        diag.error = e?.message || String(e);
        return { mediaId: null, fifeUrl: null, diag };
      }
      await editor.click();
    }
    // Flow's Agent UI has no Image/Video switch: its agent decides from the
    // wording, and motion words ("drone glide", "water flow") made it plan a
    // paid 10 s video when an image was requested. The picture stays the
    // scene text; a short trailing line is what keeps it a still.
    const typed = diag.modeSelected === "agent-defaults" ? agentPromptFor(prompt, opts.mode, { references: (diag.references || []).length }) : prompt;
    diag.agentInstructionAdded = typed !== prompt;
    await editor.pressSequentially(typed);
    diag.promptEntered = true;

    diag.stage = "locating_generate_button";
    const genBtn = page.locator(GENERATE_BUTTON_SELECTOR).first();
    await genBtn.waitFor({ state: "visible", timeout: timeoutMs });
    diag.generationButtonFound = true;

    // A batch reuses the same page across multiple images (see batch-runner.js's
    // per-slot loop), so a prior generation's <img src="flow-content.google/...">
    // is still sitting in the DOM. Without this snapshot, the very first poll
    // after clicking Generate could match that leftover element and report it
    // as this generation's result — confirmed live as the "wrong/old image"
    // bug (2026-09-23 investigation): the first image in a fresh project has
    // no pre-existing flow-content.google element and detects correctly, but
    // any subsequent image in the same batch does.
    const preExistingMediaUrls = await page
      .evaluate((host) => {
        const els = Array.from(document.querySelectorAll("img[src], video[src]"));
        return els.filter((el) => el.src && (el.src.includes(host) || el.src.includes("/asb/"))).map((el) => el.src);
      }, MEDIA_HOST)
      .catch(() => []);
    // Flow's gallery is a virtual scroll list: tiles scrolled out of view are not in the DOM, so an older tile that
    // scrolled back in was taken as this generation's image (live 2026-10-21: 8 of 10 single images after an agent
    // batch were another scene's picture). Snapshot the whole gallery, of videos too: an earlier scene's video scrolling
    // back into view was otherwise taken as this scene's.
    const all = await (opts.mode === "video" ? collectAllVideoUrls(page) : collectAllStillUrls(page)).catch(() => []);
    if (Array.isArray(all)) preExistingMediaUrls.push(...all);
    diag.preExistingMediaCount = preExistingMediaUrls.length;

    diag.stage = "clicking_generate";
    // A greyed-out Start generation cannot send anything. Live 2026-10-21 a click on one waited 30 s, threw, and the
    // scene was then held as "maybe sent" (stuck in processing, never retried). Wait for it to enable; if it never
    // does, report NOT sent so the scene is made again.
    const isEnabled = () => (typeof genBtn.isEnabled === "function" ? genBtn.isEnabled().catch(() => false) : true);
    const enabled = await genBtn
      .waitFor({ state: "visible", timeout: 5000 })
      .then(async () => {
        const until = Date.now() + 20000;
        while (Date.now() < until) {
          if (await isEnabled()) return true;
          await new Promise((r) => setTimeout(r, 500));
        }
        return false;
      })
      .catch(() => false);
    if (!enabled) {
      diag.outcome = "generate_button_disabled";
      return { mediaId: null, fifeUrl: null, diag };
    }
    // Whole page text ("" when unreadable). Credit cards already in this chat before the click are not about this scene.
    const bodyText = () => Promise.resolve().then(() => page.locator("body").innerText({ timeout: 2000 })).then((t) => String(t), () => "");
    const creditsBefore = creditReplies(await bodyText());
    diag.generationClickedAt = Date.now();
    try {
      await genBtn.click({ timeout: 15000 });
    } catch (clickErr) {
      // The click never landed if the button went disabled again: nothing was sent.
      if (typeof genBtn.isEnabled === "function" && !(await genBtn.isEnabled().catch(() => true))) {
        diag.generationClickedAt = null;
        diag.outcome = "generate_button_disabled";
        return { mediaId: null, fifeUrl: null, diag };
      }
      throw clickErr;
    }

    diag.stage = "waiting_for_completion";
    const deadline = Date.now() + generationTimeoutMs;
    let unreadable = 0;
    let creditCheckAt = 0;
    while (Date.now() < deadline && !mediaUrl && !opts.shouldStop?.()) {
      // Flow's agent answers in the chat when the account cannot pay (credit-card.js) and makes nothing: stop now instead of
      // waiting out the 9-minute window.
      if (Date.now() - creditCheckAt > 8000) {
        creditCheckAt = Date.now();
        const said = await bodyText();
        if (creditReplies(said) > creditsBefore) {
          diag.outcome = "out_of_credits";
          diag.credits = newestShortage(said, 1);
          diag.agentReply = `${diag.credits.have} left${diag.credits.need ? `, ${diag.credits.need} needed` : ""}`;
          return { mediaId: null, fifeUrl: null, diag };
        }
      }
      mediaUrl = await page
        .evaluate(
          ({ host, known, wantVideo }) => {
            // Video mode must only ever accept a real /video/ URL: a result
            // tile's poster/thumbnail <img> (an /image/ URL) can appear first,
            // and returning it saved image bytes as the scene's .mp4.
            const els = Array.from(document.querySelectorAll("img[src], video[src]"));
            const hit = els.find(
              (el) =>
                el.src &&
                el.src.includes(host) &&
                !known.includes(el.src) &&
                (!wantVideo || el.src.includes("/video/")),
            );
            if (hit) return hit.src;
            // flow.google.com/asb/<token> tiles (see ASB_VIDEO_SUFFIX /
            // ASB_IMAGE_SUFFIX). Compared by token, since the thumbnail, the
            // hovered <video> and the full-size URLs differ only by suffix.
            const tokenOf = (u) => {
              const m = /\/asb\/([^=?&#]+)/.exec(u || "");
              return m ? m[1] : null;
            };
            const knownTokens = new Set(known.map(tokenOf).filter(Boolean));
            const isNew = (el) => {
              const t = tokenOf(el.src);
              return Boolean(t) && !knownTokens.has(t);
            };
            const tile = els.find((el) => {
              if (!isNew(el)) return false;
              if (wantVideo) return el.tagName === "VIDEO" || /video thumbnail/i.test(el.alt || "");
              // Image mode: only a still's own tiles. A "Generated video
              // thumbnail" here means the Agent made a video instead; it is
              // never taken for an image.
              return el.tagName === "IMG" && /^option \d+$|user's image/i.test((el.alt || "").trim());
            });
            return tile ? tile.src : null;
          },
          { host: MEDIA_HOST, known: preExistingMediaUrls, wantVideo: opts.mode === "video" },
        )
        .catch(() => null);
      if (!mediaUrl && opts.mode === "video") mediaUrl = await videoBehindThumbnail(page, preExistingMediaUrls, diag);
      if (mediaUrl && opts.mode !== "video") {
        // Never save a tile without proof it is this prompt's: its Reuse prompt must be the text just sent.
        const check = await tilePromptCheck(page, mediaUrl, prompt);
        diag.promptCheck = check;
        if (check === "mismatch") {
          preExistingMediaUrls.push(mediaUrl);
          mediaUrl = null;
        } else if (check === "unreadable" && ++unreadable < 3) {
          mediaUrl = null;
        }
      }
      if (!mediaUrl) await new Promise((r) => setTimeout(r, 1500));
    }

    if (!mediaUrl) {
      diag.outcome = opts.shouldStop?.() ? "stopped" : "timeout_no_media_detected";
      if (diag.outcome === "timeout_no_media_detected") {
        // The agent chat's last words (a limit, a question, a refusal): with no video tile, that is the only answer Flow gave.
        diag.agentReply = await Promise.resolve().then(() => page.locator("body").innerText({ timeout: 3000 }))
          .then((t) => String(t).replace(/\s+\n/g, "\n").slice(-1500), () => "");
        // What the page actually showed when detection gave up: element
        // counts by host / first path segment / alt text only (never a full
        // URL or token), so a future miss can be told apart in the log.
        diag.mediaInventory = await page
          .evaluate(() => {
            const kind = (u) => {
              try {
                const x = new URL(u, location.href);
                return x.host + "/" + (x.pathname.split("/")[1] || "");
              } catch {
                return "?";
              }
            };
            const counts = {};
            for (const el of document.querySelectorAll("img, video")) {
              const alt = el.alt ? ` alt="${String(el.alt).slice(0, 30)}"` : "";
              const key = `${el.tagName.toLowerCase()} ${kind(el.currentSrc || el.src || "")}${alt}`;
              counts[key] = (counts[key] || 0) + 1;
            }
            return counts;
          })
          .catch(() => null);
      }
      return { mediaId: null, fifeUrl: null, diag };
    }
    diag.generationCompletedAt = Date.now();
    diag.generatedImageDetected = true;
    diag.mediaUrlDetected = true;
    diag.outcome = "success";

    if (!mediaUrl.includes(MEDIA_HOST)) {
      const asb = opts.mode === "video" ? resolveAsbVideo(mediaUrl) : resolveAsbImage(mediaUrl);
      if (asb) {
        diag.mediaUrlKind = "asb";
        return { mediaId: asb.mediaId, fifeUrl: asb.fifeUrl, diag };
      }
    }
    const m =
      opts.mode === "video"
        ? mediaUrl.match(/\/video\/([^?]+)/)
        : mediaUrl.match(/\/image\/([^?]+)/) || mediaUrl.match(/\/video\/([^?]+)/);
    const mediaId = m ? m[1] : null;
    return { mediaId, fifeUrl: mediaUrl, diag };
  } catch (e) {
    diag.outcome = diag.outcome === "unknown" ? "error" : diag.outcome;
    diag.error = e?.message || String(e);
    return { mediaId: null, fifeUrl: null, diag };
  } finally {
    diag.ts = new Date().toISOString();
    diag.totalElapsedMs = Date.now() - startedAt;
    writeUiLog(opts.outputDir, diag);
  }
}

/**
 * Drop-in replacement for generateOneImage(page, projectId, prompt,
 * settings, promptIndex) — same contract ({mediaId, fifeUrl}), same
 * caller-visible errors (MissingMediaIdError on failure/timeout), so
 * batch-runner.js's existing download/retry/error-handling logic works
 * unchanged. `projectId`/`promptIndex` aren't needed by the UI path itself
 * (the page is already on the right project) but are accepted to match the
 * signature exactly.
 */

/**
 * Prompt text for Flow's Agent UI, which picks image vs video from the words
 * alone. A video prompt sent bare could come back as a still, and the video
 * wait then ran its full 9 minutes for nothing. An image prompt must stay the
 * picture itself: a leading command ("Generate one still image only …: <text>")
 * was drawn as the photo when a failed stock search was switched to a still.
 */
/** Agent settings → "Confirm before generating" → Never (per project). Returns "set", "already" or "not_found". */
// Pages already set to Never (the setting is per Flow project, so the key is the page's project URL): no panel round-trip per image.
const confirmNeverDone = new WeakMap();

export async function setAgentConfirmNever(page, { timeoutMs = 6000 } = {}) {
  const where = (() => { try { return String(page.url() || "").split("?")[0]; } catch { return ""; } })();
  if (where && confirmNeverDone.get(page) === where) return "cached";
  const { result, images } = await setAgentConfirmNeverNow(page, { timeoutMs });
  if (where && (result === "set" || result === "already")) confirmNeverDone.set(page, where);
  return images ? `${result}; images ${images}` : result;
}

/**
 * Agent settings → Image defaults (live 2026-12-12, Account 4): Model (Nano Banana 2 Lite / 2.1 / 3), aspect ratio, number of
 * outputs. Flow's default was Nano Banana 3 with x2 outputs: NB3 spends a small daily quota and then stops every batch with a
 * "which model?" card, and x2 paints two pictures per scene. The owner wants Nano Banana 2.1 (free) and one picture per scene.
 * Returns e.g. "2.1 x1", or what could not be found.
 */
export const AGENT_IMAGE_MODEL_RX = /^\W*Nano Banana 2\.1\s*$/;
async function setAgentImageDefaults(page, { timeoutMs = 4000 } = {}) {
  const open = page.locator("button").filter({ hasText: /Image defaults/ }).first();
  if (!(await open.isVisible().catch(() => false))) return "no_image_defaults";
  await open.click();
  const got = [];
  const model = page.getByText(AGENT_IMAGE_MODEL_RX).first();
  if (await model.waitFor({ state: "visible", timeout: timeoutMs }).then(() => true, () => false)) {
    await model.click().catch(() => {});
    got.push("2.1");
  } else got.push("model_not_found");
  const one = page.locator('button[role="radio"]').filter({ hasText: /^\s*x1\s*$/ }).first();
  if (await one.isVisible().catch(() => false)) {
    if ((await one.getAttribute("aria-checked").catch(() => null)) !== "true") await one.click().catch(() => {});
    got.push("x1");
  } else got.push("outputs_not_found");
  await page.waitForTimeout(400);
  const back = page.locator('button[aria-label="Back"]').first();      // back to Agent settings
  if (await back.isVisible().catch(() => false)) await back.click().catch(() => {});
  await page.waitForTimeout(400);
  return got.join(" ");
}

async function setAgentConfirmNeverNow(page, { timeoutMs = 6000 } = {}) {
  const open = page.locator('button[aria-label="Agent settings"]').first();
  if (!(await open.isVisible().catch(() => false))) return { result: "not_found" };
  await open.click();
  const never = page.locator('button[role="radio"]').filter({ hasText: /^\s*Never/ }).first();
  let result = "not_found";
  if (await never.waitFor({ state: "visible", timeout: timeoutMs }).then(() => true, () => false)) {
    if ((await never.getAttribute("aria-checked").catch(() => null)) === "true") result = "already";
    else { await never.click(); result = "set"; }
  }
  const images = await setAgentImageDefaults(page).catch((e) => `error: ${e?.message || e}`);
  // Back to the chat (the panel's own back arrow; Escape as a fallback).
  const back = page.locator('button[aria-label="Back"], button:has-text("arrow_back")').first();
  if (await back.isVisible().catch(() => false)) await back.click().catch(() => {});
  else await page.keyboard.press("Escape").catch(() => {});
  await page.waitForTimeout(600);
  return { result, images };
}

export function agentPromptFor(prompt, mode, { references = 0 } = {}) {
  const text = String(prompt || "").trim();
  if (mode === "video" && references > 0) {
    return `Generate one video clip only, straight away, with the default video model: a single short video with motion and sound, `
      + `not a still image, and do not create any images first. Use the attached picture${references > 1 ? "s" : ""} as ingredients `
      + `for how the person and the place look. ${text}`;
  }
  if (mode === "video") return `Generate one video clip only (a single short video with motion, not a still image): ${text}`;
  if (mode !== "image") return text;
  if (/\b(still photograph|still image|no motion)\b/i.test(text)) return text;
  return `${text}. Still photograph, no motion, no text.`;
}

export async function generateOneImageViaUI(page, projectId, prompt, settings, promptIndex) {
  const { mediaId, fifeUrl, diag } = await runUiGeneration(page, prompt, {
    outputDir: settings?.outputDir,
    mode: "image",
    generationTimeoutMs: settings?.generationTimeoutMs,
  });
  if (!mediaId) throw uiFailure("image", diag);
  return { mediaId, fifeUrl, width: null, height: null, generateClicked: true };
}

/**
 * Drop-in replacement for generateOneVideo(page, projectId, prompt,
 * settings, promptIndex) — the direct-RPC video path (flow-api.js's
 * YhhmEf/as29s calls) was unreliable in the same way the old direct-RPC
 * image path was, and was never migrated to the UI-based approach when
 * generateOneImageViaUI replaced generateOneImage. Same contract
 * ({mediaId, fifeUrl}), same caller-visible MissingMediaIdError on
 * failure/timeout, so batch-runner.js's existing download/retry/error-
 * handling logic works completely unchanged — only which function it calls
 * for a video slot changes (see batch-runner.js). runUiGeneration already
 * handles both modes identically (the Image/Video radio selection, prompt
 * entry, Generate click, and DOM-based media-URL polling are mode-agnostic
 * — see its own `/\/image\/([^?]+)/ || /\/video\/([^?]+)/` match); this
 * simply calls it with mode: "video" and a longer default generation
 * timeout (video generation is well known to take longer than image
 * generation), same as generateOneImageViaUI does for images. No direct
 * RPC, no header/fingerprint changes, no anti-abuse bypass — same waits-
 * for-real-UI-state, no-fixed-sleep synchronization already proven for
 * images.
 */
export async function generateOneVideoViaUI(page, projectId, prompt, settings, promptIndex, { shouldStop } = {}) {
  const { mediaId, fifeUrl, diag } = await runUiGeneration(page, prompt, {
    outputDir: settings?.outputDir,
    mode: "video",
    referenceImages: settings?.referenceImages,
    voice: settings?.voice,
    shouldStop,
    // Flow video jobs routinely run past 3 minutes under load (and several
    // run concurrently across accounts). The old 180s window gave up while
    // Flow was still rendering: the video then finished on Flow, but since
    // Generate was already clicked it was never re-clicked, downloaded, or
    // added. Waiting longer costs no extra credit (still exactly one click)
    // and stays under the app's 12-minute per-scene watchdog.
    generationTimeoutMs: settings?.generationTimeoutMs || 540000,
  });
  // Whether Flow's paid "Start generation" was clicked before detection gave up decides the outcome: the first request may
  // still complete (and bill) on Google's side, so it is never clicked again automatically.
  if (!mediaId) throw uiFailure("video", diag);
  return { mediaId, fifeUrl, width: null, height: null, generateClicked: true };
}

/**
 * Standalone helper for manual/one-off testing: runs the UI generation AND
 * downloads the result to disk itself (the production path above leaves
 * downloading to the existing downloadMedia()/batch-runner.js machinery).
 */
export async function generateImageViaFlowUI(page, prompt, opts = {}) {
  const { mediaId, fifeUrl, diag } = await runUiGeneration(page, prompt, opts);
  if (!fifeUrl) return { ok: false, savedPath: null, mediaUrl: null, diag };
  const resp = await page.context().request.get(fifeUrl);
  if (!resp.ok()) {
    return { ok: false, savedPath: null, mediaUrl: fifeUrl, diag: { ...diag, outcome: "download_failed" } };
  }
  const body = await resp.body();
  const outDir = opts.outputDir || os.tmpdir();
  fs.mkdirSync(outDir, { recursive: true });
  const ext = opts.mode === "video" ? "mp4" : "png";
  const savedPath = path.join(outDir, `flow-ui-experiment-${Date.now()}.${ext}`);
  fs.writeFileSync(savedPath, body);
  return { ok: true, savedPath, mediaUrl: fifeUrl, diag };
}
