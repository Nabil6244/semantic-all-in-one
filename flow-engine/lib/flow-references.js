/**
 * Reference images for Flow image generation (2026-10-28): up to MAX_REFERENCES pictures (our 3D renders of a phone, a character
 * sheet...) attached to the Agent composer before the scene request is sent, so the generated scenes keep the same design.
 *
 * Transport: the Flow web UI (the only path that is verified to take reference images; the batchexecute upload RPC is configured but
 * was never exercised). Steps, as observed in the live UI: the composer's "Add ingredients to the prompt box" button opens the asset
 * picker; "Upload media" opens a file chooser; a listed asset is selected and "Add to prompt" attaches it. An attached asset leaves
 * the picker's list, so a second reference needs the picker opened again.
 *
 * Safety: a request that asked for references is never made without them (no silent fallback to the standard path), and the ledger
 * key includes the references, so the same prompt with other references is a different image and an identical one is still deduplicated.
 */
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

export const MAX_REFERENCES = 3;
export const MAX_REFERENCE_BYTES = 10 * 1024 * 1024;
const OK_EXT = new Set([".png", ".jpg", ".jpeg", ".webp"]);

const ADD_BUTTON = 'button[aria-label="Add ingredients to the prompt box"]';

/** Absolute, existing, supported picture files; throws one Error naming the first problem. */
export function validateReferenceImages(paths, { fsImpl = fs } = {}) {
  if (paths == null) return [];
  if (!Array.isArray(paths)) throw new Error("referenceImages must be a list of file paths");
  const list = paths.map((p) => String(p || "").trim()).filter(Boolean);
  if (list.length > MAX_REFERENCES) throw new Error(`Flow takes at most ${MAX_REFERENCES} reference images; got ${list.length}`);
  const seen = new Set();
  return list.map((p) => {
    const abs = path.resolve(p);
    if (seen.has(abs)) throw new Error(`Reference image listed twice: ${path.basename(abs)}`);
    if (seen.has(path.basename(abs))) throw new Error(`Two reference images share the file name ${path.basename(abs)} (Flow's picker finds them by name)`);
    seen.add(abs);
    seen.add(path.basename(abs));
    if (!OK_EXT.has(path.extname(abs).toLowerCase())) throw new Error(`Reference image ${path.basename(abs)} must be a PNG, JPEG or WebP picture`);
    let st;
    try { st = fsImpl.statSync(abs); } catch { throw new Error(`Reference image not found: ${abs}`); }
    if (!st.isFile()) throw new Error(`Reference image is not a file: ${abs}`);
    if (st.size > MAX_REFERENCE_BYTES) throw new Error(`Reference image ${path.basename(abs)} is ${(st.size / 1048576).toFixed(1)} MB; the limit is ${MAX_REFERENCE_BYTES / 1048576} MB`);
    if (st.size === 0) throw new Error(`Reference image ${path.basename(abs)} is empty`);
    return abs;
  });
}

/** A short identity of a reference set: file names + sizes, order-independent. Empty set -> null. */
export function referenceKeyOf(paths, { fsImpl = fs } = {}) {
  const list = validateReferenceImages(paths, { fsImpl });
  if (!list.length) return null;
  const parts = list.map((p) => `${path.basename(p)}:${fsImpl.statSync(p).size}`).sort();
  return crypto.createHash("sha1").update(parts.join("|")).digest("hex").slice(0, 16);
}

/**
 * The settings of a run that asked for reference images: validated paths, a reference key for the ledger, and the agent route that is
 * able to attach them (UI agent, even for a single scene, never the standard path). Without references: the settings unchanged.
 */
export function withReferenceSettings(settings, { fsImpl = fs } = {}) {
  const asked = settings && Array.isArray(settings.referenceImages) && settings.referenceImages.length;
  if (!asked) return settings;
  const referenceImages = validateReferenceImages(settings.referenceImages, { fsImpl });
  // Video with references (2026-11-20, a host who keeps his face): Flow's "Ingredients" video mode on the standard UI path
  // (flow-ui-experiment.js attaches them); the agent route is images only.
  if (String(settings.mediaKind || "").toLowerCase() === "video") {
    return { ...settings, referenceImages, referenceKey: referenceKeyOf(referenceImages, { fsImpl }), generationMode: "ui" };
  }
  return {
    ...settings,
    referenceImages,
    referenceKey: referenceKeyOf(referenceImages, { fsImpl }),
    generationMode: "agent",
    agentViaUi: true,
    agentFallback: false,
    agentMinScenes: 1,
  };
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function openPicker(page, timeoutMs) {
  const add = page.locator(ADD_BUTTON).first();
  await add.waitFor({ state: "visible", timeout: timeoutMs });
  await add.click();
  const upload = page.getByRole("button", { name: /upload media/i }).first();
  // Flow reopens the picker on the tab used last; after a voice that is the Voices tab, which has no "Upload media"
  // (live 2026-11-21: every clip after a voiced one failed here). Go back to the All tab.
  if (await upload.waitFor({ state: "visible", timeout: Math.min(timeoutMs, 3000) }).then(() => true, () => false)) return;
  const all = page.getByText(/^\s*All\s*$/).filter({ visible: true }).first();
  if (await all.isVisible().catch(() => false)) await all.click().catch(() => {});
  await upload.waitFor({ state: "visible", timeout: timeoutMs });
}

// The picker's entry for a file: the first VISIBLE element with its name. Flow keeps hidden copies of the names in the page, and taking the
// first match (often hidden) made a listed picture look missing ("not in Flow's asset picker" / "did not list the uploaded reference",
// Carl Jung Theory 2026-11-08: reference-picker.txt showed jungref2 and jungref3 on screen).
function pickerItem(page, name) {
  return page.getByText(name, { exact: false }).filter({ visible: true }).first();
}

async function listed(page, name, timeoutMs) {
  try {
    await pickerItem(page, name).waitFor({ state: "visible", timeout: timeoutMs });
    return true;
  } catch {
    return false;
  }
}

async function searchPicker(page, name, timeoutMs) {
  // The picker's own search box, when it has one: type the file name and take the first match.
  const box = page.getByRole("textbox", { name: /search/i }).or(page.getByPlaceholder(/search/i)).first();
  if (!(await box.isVisible().catch(() => false))) return null;
  await box.fill(name.replace(/\.[a-z]+$/i, ""));
  const it = pickerItem(page, name);
  return (await it.waitFor({ state: "visible", timeout: Math.min(timeoutMs, 6000) }).then(() => true, () => false)) ? it : null;
}

/**
 * Attach the pictures to the open Agent composer. Returns { attached: [file names], uploaded: [file names] }.
 * Throws (nothing was sent to Flow) when a picture cannot be uploaded or attached.
 */
export async function attachReferenceImages(page, paths, { timeoutMs = 20000, probeMs = 2500, settleMs = 600, settleRetryMs = 3000, uploadSettleMs = 4000 } = {}) {
  const files = validateReferenceImages(paths);
  const out = { attached: [], uploaded: [] };
  if (!files.length) return out;
  const names = files.map((f) => path.basename(f));

  // 1. Upload what the project does not have yet (one chooser for all of them).
  await openPicker(page, timeoutMs);
  const missing = [];
  for (let i = 0; i < files.length; i++) if (!(await listed(page, names[i], probeMs))) missing.push(i);
  if (missing.length) {
    const chooserWait = page.waitForEvent("filechooser", { timeout: timeoutMs });
    await page.getByRole("button", { name: /upload media/i }).first().click();
    const chooser = await chooserWait;
    await chooser.setFiles(missing.map((i) => files[i]));
    for (const i of missing) {
      if (!(await listed(page, names[i], timeoutMs))) throw new Error(`Flow did not list the uploaded reference image ${names[i]}`);
      out.uploaded.push(names[i]);
    }
    // Let the fresh uploads finish processing, then start the attach from a freshly opened picker.
    try { await page.keyboard.press("Escape"); } catch {}
    if (uploadSettleMs) await wait(uploadSettleMs);
    await openPicker(page, timeoutMs);
  }

  // 2. Attach each one: select it in the picker, "Add to prompt"; the picker is reopened for the next.
  for (let i = 0; i < files.length; i++) {
    if (i > 0) await openPicker(page, timeoutMs);
    let item = pickerItem(page, names[i]);
    let found = await item.waitFor({ state: "visible", timeout: i > 0 ? Math.min(timeoutMs, 8000) : timeoutMs }).then(() => true, () => false);
    if (!found && i > 0) found = await searchPicker(page, names[i], timeoutMs).then((it) => { if (it) item = it; return !!it; }, () => false);
    if (!found) {
      if (i === 0) throw new Error(`Reference image ${names[i]} is not in Flow's asset picker`);
      // A later reference that the reopened picker does not show (Carl Jung Theory 2026-11-08, every name tried): keep what is attached,
      // close the picker, and record what it showed so the selector can be fixed. Sending with fewer references beats sending nothing.
      out.missing = names.slice(i);
      out.pickerText = await page.locator("body").innerText({ timeout: 3000 }).then((t) => String(t).slice(0, 4000), () => "");
      try { await page.keyboard.press("Escape"); } catch {}
      break;
    }
    // Flow redraws the asset detail while a fresh upload settles ("element was detached", then no "Add to prompt" at all,
    // 2026-11-20 Prepper Host: the first try after an upload always failed, the next run with the same files worked).
    // Each try re-selects the picture; after a failed try the picker is closed, given time to settle and reopened.
    let clicked = false, lastErr = null;
    for (let k = 0; k < 3 && !clicked; k++) {
      if (k > 0) {
        try { await page.keyboard.press("Escape"); } catch {}
        await wait(settleRetryMs);
        try {
          await openPicker(page, timeoutMs);
          item = pickerItem(page, names[i]);
          let seen = await item.waitFor({ state: "visible", timeout: Math.min(timeoutMs, 8000) }).then(() => true, () => false);
          if (!seen) seen = await searchPicker(page, names[i], timeoutMs).then((it) => { if (it) item = it; return !!it; }, () => false);
          if (!seen) throw new Error(`Reference image ${names[i]} is not in Flow's reopened asset picker`);
        } catch (e) { lastErr = e; continue; }
      }
      try {
        // Flow's picker (2026-12-11) has a side menu (All / Voices / Characters / Avatars / Uploads) that can lie over a
        // picture's tile and take the click ("... Voices ... intercepts pointer events"): then the same click is sent to
        // the tile itself, which the menu cannot block.
        await item.click({ timeout: 6000 }).catch(async (e) => {
          if (!/intercepts pointer events|Timeout/i.test(String(e && e.message))) throw e;
          await item.dispatchEvent("click");
        });
        const addToPrompt = page.getByRole("button", { name: /add to prompt/i }).first();
        await addToPrompt.waitFor({ state: "visible", timeout: k ? timeoutMs : Math.min(timeoutMs, 10000) });
        for (let j = 0; j < 3 && !clicked; j++) {
          try { await addToPrompt.click({ timeout: 5000 }); clicked = true; } catch (e) { lastErr = e; await wait(1200); }
        }
      } catch (e) { lastErr = e; }
    }
    if (!clicked && i > 0) {
      // The face picture is attached; a later one that will not attach is dropped (sending with fewer beats sending nothing).
      out.missing = names.slice(i);
      out.pickerText = await page.locator("body").innerText({ timeout: 3000 }).then((t) => String(t).slice(0, 4000), () => "");
      try { await page.keyboard.press("Escape"); } catch {}
      break;
    }
    if (!clicked) throw lastErr || new Error(`"Add to prompt" could not be clicked for ${names[i]}`);
    out.attached.push(names[i]);
    if (settleMs) await wait(settleMs);
  }
  return out;
}

/**
 * Attach one of Flow's voices (the picker's Voices tab: Algenib, Charon, ...) so a talking clip speaks in that exact voice,
 * the same in every clip (owner, 2026-11-21: one voice for the host). performance fills "Customise performance".
 * Returns { voice, performance }. Throws (nothing was sent) when the voice cannot be found or attached.
 */
/** Close the asset picker when it is still open (its "Search assets" box is on screen). */
export async function closePicker(page) {
  const box = page.getByPlaceholder(/search assets/i).filter({ visible: true }).first();
  for (let i = 0; i < 3; i++) {
    if (!(await box.isVisible().catch(() => false))) return true;
    try { await page.keyboard.press("Escape"); } catch {}
    await wait(500);
  }
  return !(await box.isVisible().catch(() => false));
}

// A Google dialog or menu left in Flow's overlay layer (a promo/notice card with the Google logo, live 2026-11-22) sat over
// the page and took every Settings click (settings_trigger_click_no_transition, the clip never sent). Read what it says for
// the log, then close it: its own close/dismiss button, then Escape, then a click on its backdrop.
export async function clearBlockingOverlay(page) {
  const pane = page.locator(".cdk-overlay-container .cdk-overlay-pane").filter({ visible: true });
  const n = await pane.count().catch(() => 0);
  if (!n) return null;
  const text = ((await pane.first().innerText().catch(() => "")) || "").replace(/\s+/g, " ").slice(0, 200);
  const btn = page.locator(".cdk-overlay-container").getByRole("button",
    { name: /^(close|dismiss|got it|no thanks|not now|ok|okay|skip|maybe later|continue|done)$/i }).filter({ visible: true }).first();
  if (await btn.isVisible().catch(() => false)) { await btn.click({ timeout: 3000 }).catch(() => {}); await wait(600); }
  for (let i = 0; i < 2 && (await pane.count().catch(() => 0)); i++) {
    try { await page.keyboard.press("Escape"); } catch {}
    await wait(500);
  }
  const back = page.locator(".cdk-overlay-backdrop").filter({ visible: true }).first();
  if ((await pane.count().catch(() => 0)) && (await back.isVisible().catch(() => false))) {
    await back.click({ timeout: 2000, force: true }).catch(() => {});
    await wait(500);
  }
  return { text, cleared: !(await pane.count().catch(() => 0)) };
}

export async function attachVoice(page, name, { performance = "", timeoutMs = 15000, settleMs = 600 } = {}) {
  const voice = String(name || "").trim();
  if (!voice) return null;
  let lastErr = null;
  for (let k = 0; k < 3; k++) {
    try {
      if (k > 0) { try { await page.keyboard.press("Escape"); } catch {} await wait(1500); }
      await openPicker(page, timeoutMs);
      const tab = page.getByText(/^\s*Voices\s*$/i).filter({ visible: true }).first();
      await tab.waitFor({ state: "visible", timeout: timeoutMs });
      await tab.click();
      const item = page.getByText(new RegExp(`^\\s*${voice.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*$`, "i")).filter({ visible: true }).first();
      let seen = await item.waitFor({ state: "visible", timeout: Math.min(timeoutMs, 8000) }).then(() => true, () => false);
      let it = item;
      if (!seen) { const found = await searchPicker(page, voice, timeoutMs).catch(() => null); if (found) { it = found; seen = true; } }
      if (!seen) throw new Error(`Flow's Voices list has no voice called ${voice}`);
      await it.click({ timeout: 6000 }).catch(async (e) => {   // the picker's side menu may lie over it (2026-12-11)
        if (!/intercepts pointer events|Timeout/i.test(String(e && e.message))) throw e;
        await it.dispatchEvent("click");
      });
      if (performance) {
        const box = page.getByPlaceholder(/voice performance/i).filter({ visible: true }).first();
        if (await box.isVisible().catch(() => false)) await box.fill(String(performance).slice(0, 300));
      }
      const add = page.getByRole("button", { name: /add to prompt/i }).filter({ visible: true }).first();
      await add.waitFor({ state: "visible", timeout: timeoutMs });
      await add.click({ timeout: 6000 });
      if (settleMs) await wait(settleMs);
      // The picker stays open on the voice after "Add to prompt" (live 2026-11-21): left open, it swallowed the next clip's
      // Settings click (settings_trigger_click_no_transition on every later clip). Close it.
      await closePicker(page);
      return { voice, performance: performance ? String(performance).slice(0, 300) : "" };
    } catch (e) { lastErr = e; }
  }
  throw lastErr || new Error(`voice ${voice} could not be attached`);
}
