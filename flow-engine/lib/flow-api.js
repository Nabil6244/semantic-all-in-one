/**
 * Flow page helpers — ported from extension background.js patterns.
 * Runs inside Playwright page.evaluate / page context.
 */
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  api,
  secrets,
  urls,
  models,
  aspectRatios,
  timing,
  videoModels,
  videoDurations,
  videoResolutions,
  videoAspectRatios,
  resolveVideoModelKey,
} from "../config.js";
import { batchexecute, resolveImageAspectWireValue } from "./batchexecute-config.js";
import {
  mintCaptchaWithFallback,
  BATCHEXECUTE_HEADERS,
} from "./extension-captcha.js";
import {
  Submission,
  tagSubmission,
  AccountRestrictedError,
  RESTRICTION_REASONS,
  QUOTA_REASONS,
} from "./generation-state.js";

export { api, secrets, urls, models, aspectRatios, timing, videoModels, videoDurations, videoResolutions, videoAspectRatios, resolveVideoModelKey };

export class QuotaError extends Error {
  constructor(m) {
    super(m);
    this.name = "QuotaError";
  }
}
export class RateLimitError extends Error {
  constructor(m) {
    super(m);
    this.name = "RateLimitError";
  }
}
/**
 * The Flow account's Google session is gone or expired — raised ONLY after
 * re-checking the session, never from a bare 401.
 *
 * A 401 alone does not mean the account is signed out: Flow's IMAGE endpoint
 * is project-scoped and current, while the VIDEO endpoint is the legacy
 * global `/v1/video:*` one, and Google can reject the latter while the very
 * same token still generates images fine. Treating that as "signed out"
 * would mark a perfectly good account dead and stop scheduling it.
 */
export class AuthExpiredError extends Error {
  constructor(m) {
    super(m);
    this.name = "AuthExpiredError";
  }
}

/**
 * Google rejected the request even though the account's session is still
 * valid — i.e. the endpoint or its auth contract has moved, not the login.
 */
export class EndpointRejectedError extends Error {
  constructor(m) {
    super(m);
    this.name = "EndpointRejectedError";
  }
}

export class FatalError extends Error {
  constructor(m, recoverable = false) {
    super(m);
    this.name = "FatalError";
    this.recoverable = recoverable;
  }
}

/**
 * Generation RPC returned a body without a usable mediaId — usually a
 * half-ready page / captcha / empty payload, not a hard auth failure.
 */
export class MissingMediaIdError extends Error {
  constructor(m = "No mediaId in generation response") {
    super(m);
    this.name = "MissingMediaIdError";
  }
}

/**
 * Google explicitly reported this video generation workflow as FAILED
 * (poll status matched a confirmed-failed value in VIDEO_STATUS_FAILED —
 * see that constant's own comment for why it currently ships empty).
 * Extends FatalError with recoverable=false so batch-runner.js's existing
 * classification (an instance of FatalError with recoverable=false is NOT
 * retried) fails this scene immediately instead of cycling through
 * waitThenRefresh — retrying a workflow Google has already terminated
 * cannot succeed. providerStatus/providerDetail are attached for
 * diagnostics; never populated with credentials/tokens.
 */
export class VideoGenerationFailedError extends FatalError {
  constructor(providerStatus, providerDetail = null) {
    super(
      providerDetail
        ? `Flow video generation failed (provider status: ${providerStatus}, ${providerDetail})`
        : `Flow video generation failed (provider status: ${providerStatus})`,
      false,
    );
    this.name = "VideoGenerationFailedError";
    this.providerStatus = providerStatus;
    this.providerDetail = providerDetail;
  }
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

/**
 * 4xx answers that do NOT prove the request was refused before anything was created: the server may have been working on it
 * when it gave up (408 Request Timeout, 499 Client Closed Request) or reports a conflict with work in progress (409).
 */
const AMBIGUOUS_4XX = new Set([408, 409, 499]);

/**
 * A generation request that came back with an HTTP or transport error (out.error set by the in-page fetch). A 4xx refusal
 * means nothing was created; a 5xx, an ambiguous 4xx, a timeout or a lost connection after sending may have been accepted.
 */
function transportSubmission(out) {
  if (out?.status >= 400 && out.status < 500 && !AMBIGUOUS_4XX.has(out.status)) return Submission.REJECTED;
  return Submission.UNKNOWN;
}

/**
 * gRPC codes that mean the request was refused as such (bad argument, not found, no permission, quota, precondition,
 * signed out). Any other code — CANCELLED, UNKNOWN, DEADLINE_EXCEEDED, ABORTED, INTERNAL, UNAVAILABLE, DATA_LOSS — or no
 * code at all can be raised after the job was created, so it does not prove that nothing exists.
 */
const REFUSAL_GRPC_CODES = new Set([3, 5, 7, 8, 9, 11, 12, 16]);

/**
 * A 200 answer that carried no result. The account-restriction and quota reasons (confirmed live, gRPC 7 / 8) are refusals.
 * Another ErrorInfo reason is a refusal only with a refusal gRPC code; otherwise the outcome is unknown (returned as UNKNOWN,
 * never resubmitted automatically).
 *
 * A bare refusal gRPC code with no ErrorInfo (live Oct 6: ogiZ0b returned
 * wrb.fr detail `[5]` / NOT_FOUND and empty body in ~0.4s) also proves nothing
 * was created — tag REJECTED so the ledger can auto-resubmit / fall back models
 * instead of trapping the scene in SUBMITTED_UNKNOWN.
 */
function noResultError(reason, rpc, { grpcCode = null, MissingMediaIdErrorClass = null } = {}) {
  if (reason && RESTRICTION_REASONS.has(reason)) return new AccountRestrictedError(reason);
  if (reason && QUOTA_REASONS.has(reason)) return tagSubmission(new QuotaError(`Flow RPC rejected: ${reason}`), Submission.REJECTED);
  if (reason) {
    const Cls = MissingMediaIdErrorClass || Error;
    const refused = REFUSAL_GRPC_CODES.has(grpcCode);
    return tagSubmission(
      new Cls(`Flow RPC ${refused ? "rejected" : "returned an error that may follow creation"}: ${reason}${grpcCode != null ? ` (code ${grpcCode})` : ""}`),
      refused ? Submission.REJECTED : Submission.UNKNOWN,
    );
  }
  if (REFUSAL_GRPC_CODES.has(grpcCode)) {
    const Cls = MissingMediaIdErrorClass || Error;
    return tagSubmission(
      new Cls(`Flow RPC rejected with no media (code ${grpcCode})`),
      Submission.REJECTED,
    );
  }
  return null;
}

/**
 * Temporary lifecycle diagnostics for the Flow page-refresh regression.
 * Never logs cookies, tokens, credentials, or session secrets.
 */
export function logFlowNav(page, action, reason, extra = {}) {
  let url = "";
  let title = "";
  let accountId = "";
  let elapsedSec = null;
  try {
    url = typeof page?.url === "function" ? page.url() : "";
  } catch {
    url = "(unavailable)";
  }
  try {
    accountId = page?.__flowAccountId || extra.accountId || "";
  } catch {
    /* ignore */
  }
  try {
    const openedAt = page?.__flowOpenedAt;
    if (typeof openedAt === "number" && openedAt > 0) {
      elapsedSec = Math.round(((Date.now() - openedAt) / 1000) * 10) / 10;
    }
  } catch {
    /* ignore */
  }
  const parts = [
    "[FLOW NAV DEBUG]",
    accountId ? `Account: ${accountId}` : null,
    extra.worker != null ? `Worker: ${extra.worker}` : null,
    extra.scene != null ? `Scene: ${extra.scene}` : null,
    `Action: ${action}`,
    reason ? `Reason: ${reason}` : null,
    elapsedSec != null ? `Elapsed: ${elapsedSec}s` : null,
    url ? `URL: ${url}` : null,
    extra.targetUrl ? `Target: ${extra.targetUrl}` : null,
  ].filter(Boolean);
  console.error(parts.join(" | "));
  // Best-effort title (async callers may ignore the promise).
  if (page && typeof page.title === "function") {
    Promise.resolve()
      .then(() => page.title())
      .then((t) => {
        title = String(t || "").slice(0, 120);
        if (title) console.error(`[FLOW NAV DEBUG] Title: ${title}`);
      })
      .catch(() => {});
  }
}

/** Navigate with a reason tag so unexpected refreshes are attributable. */
export async function flowGoto(page, targetUrl, reason, opts = {}) {
  logFlowNav(page, "page.goto", reason, { targetUrl });
  return page.goto(targetUrl, opts);
}

/** Reload with a reason tag. */
export async function flowReload(page, reason, opts = {}) {
  logFlowNav(page, "page.reload", reason);
  return page.reload(opts);
}

/** Close newsletter / promo modals that block Flow UI but leave cookies intact. */
export async function dismissBlockingOverlays(page) {
  try {
    await page.keyboard.press("Escape");
    await sleep(250);
  } catch {
    /* ignore */
  }
  try {
    return await safeEvaluate(page, () => {
      const labels = [
        "close",
        "dismiss",
        "no thanks",
        "not now",
        "maybe later",
        "skip",
        "got it",
        "×",
      ];
      let clicked = 0;
      for (const btn of document.querySelectorAll(
        'button, [role="button"], [aria-label*="lose" i]',
      )) {
        const t = (
          btn.textContent ||
          btn.getAttribute("aria-label") ||
          ""
        ).toLowerCase();
        if (labels.some((l) => t.includes(l))) {
          try {
            btn.click();
            clicked++;
          } catch {
            /* ignore */
          }
        }
      }
      return clicked;
    });
  } catch {
    return 0;
  }
}

function isContextDestroyedError(err) {
  const m = String(err?.message || err);
  return (
    m.includes("Execution context was destroyed") ||
    m.includes("context was destroyed") ||
    m.includes("most likely because of a navigation") ||
    m.includes("Target closed") ||
    m.includes("Target page, context or browser has been closed")
  );
}

/** Retry page.evaluate when Flow's SPA navigates mid-call (common on video start). */
async function safeEvaluate(page, fn, arg, { retries = 4, settleMs = 700 } = {}) {
  let lastErr;
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      await page.waitForLoadState("domcontentloaded", { timeout: 20000 }).catch(() => {});
      if (attempt > 0) await sleep(settleMs * attempt);
      if (arg === undefined) return await page.evaluate(fn);
      return await page.evaluate(fn, arg);
    } catch (err) {
      lastErr = err;
      if (!isContextDestroyedError(err) || attempt >= retries) throw err;
    }
  }
  throw lastErr;
}

/**
 * One-shot readiness probe (no wait). Used by recovery to decide whether a
 * reload is needed instead of blindly refreshing on every No mediaId.
 */
export async function checkFlowReady(page) {
  return safeEvaluate(page, () => {
    const hasProject = !!window.location.href.match(/project\/([a-f0-9-]+)/);
    // Google's reCAPTCHA loader can publish a placeholder `enterprise`
    // object before the real script has attached `execute` — confirmed
    // live as "TypeError: grec.execute is not a function" when a call
    // ran in that window (most likely right after a page.reload()).
    const hasRecaptcha =
      typeof grecaptcha !== "undefined" &&
      typeof grecaptcha?.enterprise?.execute === "function";
    return { url: location.href, hasProject, hasRecaptcha };
  });
}

export async function waitForFlowReady(page, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  let lastSnapshot = null;
  while (Date.now() < deadline) {
    try {
      const ready = await checkFlowReady(page);
      lastSnapshot = ready;
      // Require a project URL too — reCAPTCHA also loads on flow.google.com/
      // home, and treating home as "ready" let callers proceed before
      // openOrCreateProject's project navigation finished (or skip waiting
      // after a refresh landed back on home).
      if (ready.hasRecaptcha && ready.hasProject) return ready;
    } catch {
      /* navigation */
    }
    await sleep(800);
  }
  logFlowNav(page, "waitForFlowReady.timeout", "Flow page readiness timeout", {
    targetUrl: lastSnapshot
      ? `hasProject=${!!lastSnapshot.hasProject} hasRecaptcha=${!!lastSnapshot.hasRecaptcha}`
      : "no-snapshot",
  });
  throw new FatalError("Flow page readiness timeout", true);
}

export async function getSessionToken(page) {
  // Flow moved off labs.google onto flow.google.com, and the old
  // `/fx/api/auth/session` REST route no longer exists there at all (it now
  // 200s with the app's HTML shell, not JSON — confirmed live). The new app
  // is built on Google's internal Wiz framework, which never had a session
  // REST endpoint to begin with: it embeds the signed-in session's token
  // directly in the page as `window.WIZ_global_data.SNlM0e` when the page
  // loads. Reading that in-page value (no fetch, no new network request) is
  // the direct replacement for the old response body this function used to
  // return — everything downstream (waitForSessionToken's polling,
  // openOrCreateProject's `if (!token)` check) is unchanged.
  return safeEvaluate(page, () => {
    try {
      const data = window.WIZ_global_data;
      if (!data) return null;
      const raw = data.SNlM0e;
      // Defensive: SNlM0e is a bare string on every page observed so far;
      // tolerate a wrapped {e: "..."} shape too rather than assuming.
      const token = typeof raw === "string" ? raw : (raw && typeof raw.e === "string" ? raw.e : null);
      const trimmed = (token || "").trim();
      return trimmed ? trimmed : null;
    } catch {
      return null;
    }
  });
}

/**
 * Wait for Flow to actually hand out a session token.
 *
 * A fixed sleep was not enough: measured against real signed-in profiles, an
 * immediate read after navigation yields nothing (or a token Google rejects),
 * while the SAME profile answers normally a few seconds later. A single 1500ms
 * wait therefore reported perfectly good accounts as "not signed in" — and only
 * when several were started at once, which is why retrying one at a time
 * appeared to work: that page was already warm.
 */
export async function waitForSessionToken(page, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  let delay = 500;
  for (;;) {
    let token = null;
    try {
      token = await getSessionToken(page);
    } catch {
      /* mid-navigation — treated the same as "not ready yet" */
    }
    if (token) return token;
    if (Date.now() >= deadline) return null;
    await sleep(Math.min(delay, Math.max(0, deadline - Date.now())));
    delay = Math.min(delay * 1.6, 3000);
  }
}

export async function getProjectId(page) {
  return safeEvaluate(page, () => {
    const m = window.location.href.match(/project\/([a-f0-9-]+)/);
    return m ? m[1] : null;
  });
}

export async function tryGetAccountEmail(page) {
  return safeEvaluate(page, () => {
    const t = document.body?.innerText || "";
    const m = t.match(/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/);
    return m ? m[0] : null;
  }).catch(() => null);
}

/**
 * Create a new Flow project via the current "jHPbke" batchexecute RPC —
 * confirmed live (see flow-engine investigation notes): clicking "+ New
 * project" on flow.google.com's home page sends exactly
 *   f.req=[[["jHPbke","[\"projects/*\",[null,[\"<title>\"]],[null,22]]",null,"generic"]]]
 * (source-path=/, same bl/f.sid/at sourced from window.WIZ_global_data as
 * every other RPC in this file — no reCAPTCHA token, unlike ogiZ0b/YhhmEf)
 * and gets back `["<new-project-id>", ["<title>"]]`. Replaces the old
 * api.createProjectPath REST call (/fx/api/trpc/project.createProject),
 * which no longer exists on flow.google.com and was failing every project
 * creation with HTTP 400/401.
 */
export async function createFlowProject(page) {
  const title = new Date()
    .toLocaleString("en-GB", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    })
    .replace(",", "");
  const reqId = nextReqId(page);
  const hl = currentHl(page);

  const out = await safeEvaluate(
    page,
    async ({ title, reqId, hl, timeoutMs }) => {
      const wiz = window.WIZ_global_data || {};
      const at = wiz.SNlM0e;
      const bl = wiz.cfb2h;
      const fsid = wiz.FdrFJe;
      if (!at || !bl || !fsid) {
        return { error: "Missing WIZ session state (at/bl/f.sid)", recoverable: true };
      }

      const url =
        "https://flow.google.com/_/AiSandboxAngularFrontend/data/batchexecute" +
        "?rpcids=jHPbke&source-path=%2F" +
        "&bl=" + encodeURIComponent(bl) +
        "&f.sid=" + encodeURIComponent(fsid) +
        "&hl=" + encodeURIComponent(hl) + "&_reqid=" + reqId + "&rt=c";
      const args = ["projects/*", [null, [title]], [null, 22]];
      const bodyStr =
        "f.req=" + encodeURIComponent(JSON.stringify([[["jHPbke", JSON.stringify(args), null, "generic"]]])) +
        "&at=" + encodeURIComponent(at);

      const ac = new AbortController();
      const tm = setTimeout(() => ac.abort(), timeoutMs);
      try {
        const resp = await fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "X-Same-Domain": "1" },
          body: bodyStr,
          credentials: "include",
          signal: ac.signal,
        });
        clearTimeout(tm);
        const text = await resp.text();
        if (!resp.ok) return { error: "HTTP " + resp.status, status: resp.status, errText: text.slice(0, 500) };
        return { success: true, text };
      } catch (e) {
        clearTimeout(tm);
        return { error: e.name === "AbortError" ? "Request timed out" : e.message, isTimeout: e.name === "AbortError" };
      }
    },
    { title, reqId, hl, timeoutMs: timing.apiRequestTimeoutMs },
  );

  if (!out || out.error) {
    throw new FatalError("Could not create Flow project: " + (out?.error || "no response"), true);
  }

  const parsed = parseBatchExecuteResponse(out.text, "jHPbke");
  const projectId = Array.isArray(parsed) && typeof parsed[0] === "string" ? parsed[0] : null;
  if (!projectId) {
    throw new FatalError("Could not create Flow project: no projectId in response", true);
  }
  return projectId;
}

export async function openOrCreateProject(page) {
  let projectId = await getProjectId(page);
  if (projectId) return projectId;

  // Ensure we're on Flow home (not a dead URL). Same domain-check fix as
  // gotoFlow()/checkAuthStatus() — "/tools/flow" only ever existed on the
  // old labs.google URLs; on flow.google.com this must accept the current
  // domain too, or every call forces a needless re-navigation.
  const currentUrl = page.url();
  if (!currentUrl.includes("flow.google.com") && !currentUrl.includes("labs.google")) {
    await flowGoto(page, urls.flowHome, "openOrCreateProject:not-on-flow-domain", {
      waitUntil: "domcontentloaded",
      timeout: 60000,
    });
    await sleep(1500);
  }

  // Poll rather than trusting the sleep above: a signed-in account can need
  // several seconds after navigation before the session route returns JSON.
  const token = await waitForSessionToken(page);
  if (!token) {
    throw new FatalError(
      "Not signed in to Flow — open this account and sign in once",
      false,
    );
  }

  projectId = await createFlowProject(page);
  // This is the intentional first project navigation after create — often
  // visible ~a few seconds after the home page loads. Not a spurious refresh.
  await flowGoto(page, urls.flowProject(projectId), "openOrCreateProject:enter-new-project", {
    waitUntil: "domcontentloaded",
    timeout: 60000,
  });
  await waitForFlowReady(page);
  return projectId;
}

/**
 * `AiSandbox.GetProject` ("ngNC2") — the real Flow UI's own project-load
 * RPC. Confirmed by reading the live AiSandboxAngularFrontend bundle
 * (2026-09-23 investigation): the UI's GENERATE_IMAGE mutation gates its
 * Generate button's enabled state on this query's data already being
 * cached (`Rm: () => !!a.ma.Lc() && !!b.data()`), and the query itself is
 * exactly this RPC:
 *   queryFn: () => fetch(ngNC2, request-name-field = `tools/${toolName}/projects/${id}`)
 * Request is a single resource-name string field (jspb field 1), built
 * from the same api.toolName ("PINHOLE") this file already uses elsewhere
 * — not invented here. No reCAPTCHA token, matching jHPbke's project-
 * creation call (confirmed live: no grecaptcha call appears in the
 * bundle's queryFn for this RPC either).
 */
export async function getFlowProject(page, projectId) {
  const reqId = nextReqId(page);
  const hl = currentHl(page);
  const name = `tools/${api.toolName}/projects/${projectId}`;

  const out = await safeEvaluate(
    page,
    async ({ name, projectId, reqId, hl, timeoutMs }) => {
      const wiz = window.WIZ_global_data || {};
      const at = wiz.SNlM0e;
      const bl = wiz.cfb2h;
      const fsid = wiz.FdrFJe;
      if (!at || !bl || !fsid) {
        return { error: "Missing WIZ session state (at/bl/f.sid)", recoverable: true };
      }

      const url =
        "https://flow.google.com/_/AiSandboxAngularFrontend/data/batchexecute" +
        "?rpcids=ngNC2" +
        "&source-path=" + encodeURIComponent("/project/" + projectId) +
        "&bl=" + encodeURIComponent(bl) +
        "&f.sid=" + encodeURIComponent(fsid) +
        "&hl=" + encodeURIComponent(hl) +
        "&_reqid=" + reqId +
        "&rt=c";

      const bodyStr =
        "f.req=" + encodeURIComponent(JSON.stringify([[["ngNC2", JSON.stringify([name]), null, "generic"]]])) +
        "&at=" + encodeURIComponent(at);

      const ac = new AbortController();
      const tm = setTimeout(() => ac.abort(), timeoutMs);
      try {
        const resp = await fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "X-Same-Domain": "1" },
          body: bodyStr,
          credentials: "include",
          signal: ac.signal,
        });
        clearTimeout(tm);
        const text = await resp.text();
        if (!resp.ok) return { error: "HTTP " + resp.status, status: resp.status, errText: text.slice(0, 500) };
        return { success: true, text };
      } catch (e) {
        clearTimeout(tm);
        return { error: e.name === "AbortError" ? "Request timed out" : e.message, isTimeout: e.name === "AbortError" };
      }
    },
    { name, projectId, reqId, hl, timeoutMs: timing.apiRequestTimeoutMs },
  );

  if (!out || out.error) {
    return { success: false, error: out?.error || "no response" };
  }
  const parsed = parseBatchExecuteResponse(out.text, "ngNC2");
  const reason = extractRpcErrorInfoReason(out.text, "ngNC2");
  const grpcCode = extractRpcErrorGrpcCode(out.text, "ngNC2");
  return { success: !!parsed && !reason, parsed, reason, grpcCode };
}

/**
 * Calls getFlowProject once per (page, projectId) and remembers the
 * outcome on the page object — mirrors the real UI's query-cache
 * semantics (one GetProject per project, not once per generation).
 * Deliberately non-fatal: a failure here is recorded on `diag` but does
 * NOT block the caller from proceeding to ogiZ0b — this exists to test
 * whether GetProject is a precondition ogiZ0b's backend checks for, not
 * to become a new hard failure mode if it errors for an unrelated reason.
 */
async function ensureProjectStateLoaded(page, projectId, diag) {
  if (page.__flowProjectStateLoadedFor === projectId) {
    diag.getProjectCached = true;
    return;
  }
  const startedAt = Date.now();
  let result;
  try {
    result = await getFlowProject(page, projectId);
  } catch (e) {
    result = { success: false, error: e?.message || String(e) };
  }
  diag.getProjectAttempted = true;
  diag.getProjectSuccess = !!result.success;
  diag.getProjectError = result.success ? null : (result.error || result.reason || null);
  diag.getProjectGrpcCode = result.grpcCode ?? null;
  diag.getProjectDurationMs = Date.now() - startedAt;
  if (result.success) page.__flowProjectStateLoadedFor = projectId;
}

function uuid() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 3) | 8).toString(16);
  });
}

/**
 * `_reqid` matching the current Flow frontend's own scheme — confirmed live
 * by fetching and reading the real, current AiSandboxAngularFrontend
 * production bundle (see project notes): the frontend computes
 * `1 + hq + Kb*100000`, where `hq` is seconds-since-local-midnight computed
 * once per page session, and `Kb` is a counter incremented once per request
 * object, shared across every RPC type that page makes (project creation,
 * image/video generation, polling, final detail fetch) — not a fresh random
 * draw per call, and not a process-wide global.
 *
 * This replicates that scope at the narrowest place this codebase actually
 * has a "page session" object: the Playwright `page` itself, which already
 * persists for the lifetime of one Flow browser session and is threaded
 * through every RPC call site (see accounts.js's tagPage / getPage). `hq` is
 * computed once per page (first call lazily initializes it, exactly as the
 * frontend does on its first request), and `Kb` increments on every call
 * regardless of which RPC is being built next.
 */
export function nextReqId(page) {
  if (page.__flowReqIdHq == null) {
    const now = new Date();
    page.__flowReqIdHq = now.getHours() * 3600 + now.getMinutes() * 60 + now.getSeconds();
    page.__flowReqIdCounter = 0;
  }
  const kb = page.__flowReqIdCounter++;
  return 1 + page.__flowReqIdHq + kb * 100000;
}

/**
 * `hl` matching the current Flow frontend's own scheme — confirmed live from
 * the same bundle: `a=window.location.href; Fm(a,"hl")||(a=Zha(a,"hl","en-US"))`.
 * The frontend reads `hl` from the page's own current URL, falling back to
 * `"en-US"` only when the URL doesn't already carry one — it is not a fixed
 * locale. Read here from `page.url()` (no browser round-trip needed, this is
 * a Playwright API available directly in Node) rather than hardcoding a
 * literal.
 */
export function currentHl(page) {
  try {
    const u = new URL(page.url());
    return u.searchParams.get("hl") || "en-US";
  } catch {
    return "en-US";
  }
}

// No longer called (generateOneVideo's current YhhmEf request carries no
// client-supplied seed at all — confirmed live). Left in place rather than
// deleted: removing unused-but-harmless code is out of scope for this change.
function randomSeed() {
  return Math.floor(Math.random() * 300000);
}

/**
 * Fresh seed for the ogiZ0b image-generation call only. Range is a positive,
 * signed-32-bit-safe integer, matching the magnitude of real seeds observed
 * live from Flow's own UI (e.g. 943918382, 1757688819) — any integer is a
 * structurally valid seed, this range simply mirrors what Flow itself sends.
 */
function randomImageSeed() {
  return Math.floor(Math.random() * 0x7fffffff);
}

/**
 * POST to aisandbox with Bearer + reCAPTCHA token minted in-page.
 */
/**
 * Pull `Unknown name "FIELD" at 'requests[0]'` out of a Google 400 body.
 * Returns { field, path } or null.
 */
export function parseUnknownField(errText) {
  if (!errText) return null;
  const m = /Unknown name \\?"([^"\\]+)\\?" at '([^']*)'/.exec(String(errText));
  if (!m) return null;
  return { field: m[1], path: m[2] || "" };
}

/**
 * Remove one unknown field from a request body, at the path Google named.
 * Supports "" (top level) and "requests[N]" / "requests[N].sub.path".
 */
export function stripUnknownField(bodyObj, field, path) {
  if (!bodyObj || !field) return false;
  let target = bodyObj;
  for (const seg of String(path || "").split(".").filter(Boolean)) {
    const idx = /^([A-Za-z_$][\w$]*)\[(\d+)\]$/.exec(seg);
    if (idx) {
      const arr = target?.[idx[1]];
      if (!Array.isArray(arr)) return false;
      target = arr[Number(idx[2])];
    } else {
      target = target?.[seg];
    }
    if (!target || typeof target !== "object") return false;
  }
  if (!(field in target)) return false;
  delete target[field];
  return true;
}

// Backoff for 401s caused by a not-yet-warm Flow session.
const AUTH_RETRY_DELAYS_MS = [2500, 5000, 9000];

export async function apiPost(
  page,
  url,
  bodyObj,
  recaptchaAction,
  _retriedFields,
  _authAttempt,
) {
  const siteKey = secrets.recaptchaSiteKey;
  const timeoutMs = timing.apiRequestTimeoutMs;

  const out = await safeEvaluate(
    page,
    async ({ url, bodyObj, siteKey, recaptchaAction, timeoutMs }) => {
      const tokenRes = await fetch("/fx/api/auth/session", {
        credentials: "include",
      });
      if (!tokenRes.ok) return { error: "No auth session", recoverable: true };
      const { access_token: auth } = await tokenRes.json();
      if (!auth) return { error: "No access_token", recoverable: true };

      const grec = window.grecaptcha?.enterprise;
      if (!grec) return { error: "No reCAPTCHA", recoverable: true };
      const captcha = await grec.execute(siteKey, { action: recaptchaAction });
      if (!captcha) return { error: "reCAPTCHA execute failed", recoverable: true };

      if (bodyObj.clientContext?.recaptchaContext) {
        bodyObj.clientContext.recaptchaContext.token = captcha;
      }
      if (Array.isArray(bodyObj.requests)) {
        for (const req of bodyObj.requests) {
          if (req.clientContext?.recaptchaContext) {
            req.clientContext.recaptchaContext.token = captcha;
          }
        }
      }

      const ac = new AbortController();
      const tm = setTimeout(() => ac.abort(), timeoutMs);
      try {
        const rp = await fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "text/plain;charset=UTF-8",
            Authorization: "Bearer " + auth,
          },
          body: JSON.stringify(bodyObj),
          signal: ac.signal,
        });
        clearTimeout(tm);
        const tx = await rp.text();
        if (!rp.ok) {
          return {
            error: "HTTP " + rp.status,
            status: rp.status,
            errText: tx.substring(0, 500),
          };
        }
        try {
          return { success: true, data: JSON.parse(tx) };
        } catch {
          return { success: true, data: tx };
        }
      } catch (e) {
        clearTimeout(tm);
        return {
          error: e.name === "AbortError" ? "Request timed out" : e.message,
          isTimeout: e.name === "AbortError",
        };
      }
    },
    { url, bodyObj, siteKey, recaptchaAction, timeoutMs },
  );

  if (!out) throw new FatalError("Page evaluate failed", true);
  if (out.error) {
    if (out.status === 429 || (out.errText || "").includes("RESOURCE_EXHAUSTED")) {
      let reason = "RESOURCE_EXHAUSTED";
      try {
        const m = JSON.parse(out.errText);
        reason =
          m?.error?.details?.[0]?.reason || m?.error?.status || reason;
      } catch {}
      if (reason.includes("PER_MODEL") || reason.includes("DAILY_QUOTA") || QUOTA_REASONS.has(reason) || /QUOTA_REACHED|CREDIT/i.test(reason)) {
        throw new QuotaError(
          "Daily quota reached for this model — try another model or account",
        );
      }
      throw new RateLimitError("Rate limited by Google");
    }
    if (
      out.status === 401 ||
      (out.errText || "").includes("UNAUTHENTICATED") ||
      (out.errText || "").includes("invalid authentication credentials")
    ) {
      // A 401 here is usually a RACE, not a signed-out account. Flow's SPA
      // needs a few seconds after navigation before /fx/api/auth/session
      // hands out a token Google will accept, and video jobs fire in that
      // first second (see generateOneVideo). Measured directly against all
      // nine signed-in profiles: querying immediately returns a token that
      // the API answers 401 to, while the same profile answers 200 once the
      // page has settled. So back off and retry with a fresh token before
      // concluding anything about the account.
      const authAttempt = (_authAttempt || 0) + 1;
      if (authAttempt <= AUTH_RETRY_DELAYS_MS.length) {
        const waitMs = AUTH_RETRY_DELAYS_MS[authAttempt - 1];
        console.warn(
          `[FLOW] 401 from ${url.split("/").pop()} — session likely not warm yet; ` +
            `retrying in ${waitMs}ms (attempt ${authAttempt}/${AUTH_RETRY_DELAYS_MS.length})`,
        );
        await sleep(waitMs);
        await waitForFlowReady(page).catch(() => {});
        return apiPost(page, url, bodyObj, recaptchaAction, _retriedFields, authAttempt);
      }

      // Retries exhausted — now it is worth deciding whose fault it is.
      let stillSignedIn = false;
      try {
        stillSignedIn = !!(await getSessionToken(page));
      } catch {
        stillSignedIn = false;
      }
      if (stillSignedIn) {
        throw new EndpointRejectedError(
          `Google kept rejecting this request (401) after ${authAttempt - 1} retries ` +
            `while the account is still signed in — endpoint ${url}`,
        );
      }
      throw new AuthExpiredError(
        "Flow account is signed out — open Accounts and sign in again",
      );
    }
    if (out.status === 403 || out.recoverable) {
      throw new FatalError(out.error + (out.errText ? ": " + out.errText : ""), true);
    }
    if (out.status === 400) {
      // Google periodically drops or renames fields in this private API
      // (e.g. `videoLengthSeconds` disappeared from batchAsyncGenerateVideoText,
      // which failed every video job with INVALID_ARGUMENT). The request is
      // rejected outright, so nothing was generated and retrying is safe.
      // Strip exactly the field Google named and retry once per field, rather
      // than pinning the payload to a shape Google may change again.
      const unknown = parseUnknownField(out.errText);
      const tried = _retriedFields || new Set();
      if (unknown && !tried.has(unknown.field)) {
        if (stripUnknownField(bodyObj, unknown.field, unknown.path)) {
          tried.add(unknown.field);
          console.warn(
            `[FLOW] Google rejected unknown field "${unknown.field}" at ` +
              `'${unknown.path}' — retrying without it.`,
          );
          return apiPost(page, url, bodyObj, recaptchaAction, tried, _authAttempt);
        }
      }
      throw new Error("Rejected (400): " + (out.errText || out.error));
    }
    throw new Error(out.error + (out.errText ? ": " + out.errText : ""));
  }
  return out.data;
}

/**
 * batchexecute codec — narrowly scoped to what Flow's ogiZ0b call needs.
 * Not a general RPC framework: just enough to build one request envelope
 * and parse one response back out.
 *
 * Request shape (confirmed live, see flow-engine/README or investigation
 * notes): f.req=[[[rpcid, JSON.stringify(args), null, "generic"]]]&at=<token>
 *
 * Response shape: Google's standard anti-hijacking-prefixed, length-chunked
 * batchexecute format:
 *   )]}'
 *   <byte-length>
 *   [["wrb.fr", rpcid, "<json-encoded-result>", null, null, null, "generic"], ...]
 *   <byte-length>
 *   [["e", 4, null, null, <n>]]
 */
function buildBatchExecuteRequest(rpcid, args, atToken) {
  const envelope = [[[rpcid, JSON.stringify(args), null, "generic"]]];
  return "f.req=" + encodeURIComponent(JSON.stringify(envelope)) + "&at=" + encodeURIComponent(atToken);
}

// Length-prefixed chunks: a line holding a declared byte length, then that
// many bytes of JSON. NOT sliced by that declared length — verified live
// against a real captured response that the declared count is 2 bytes
// larger than what a JS string's .length actually measures after
// fetch()/page.evaluate() has already decoded the body (almost certainly
// a \r\n vs \n line-ending difference between Google's byte count and the
// normalized string Playwright hands back). Every chunk's JSON is emitted
// on its own single line in every response observed, so splitting on "\n"
// and skipping bare-integer length-marker lines is both simpler and
// actually correct against live data, where the byte-slicing approach
// this replaces was not. Malformed/truncated input just yields nothing
// parseable rather than throwing — callers treat "not found" as a
// generation failure.
//
// Shared by parseBatchExecuteResponse (decodes entry[2], the success
// payload) and extractRpcErrorInfoReason (searches the whole entry, since a
// rejection puts its detail at a different position and leaves entry[2]
// null) — both need the identical "find the wrb.fr entry for this rpcid"
// step, just different things done with it afterwards.
function findWrbFrEntry(text, rpcid) {
  let body = String(text || "");
  if (body.startsWith(")]}'")) body = body.slice(4);

  const lines = body.split("\n");
  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || /^\d+$/.test(line)) continue; // blank or a length-marker line
    let arr;
    try {
      arr = JSON.parse(line);
    } catch {
      continue;
    }
    if (!Array.isArray(arr)) continue;
    for (const entry of arr) {
      if (Array.isArray(entry) && entry[0] === "wrb.fr" && entry[1] === rpcid) {
        return entry;
      }
    }
  }
  return null;
}

export function parseBatchExecuteResponse(text, rpcid) {
  const entry = findWrbFrEntry(text, rpcid);
  if (!entry || typeof entry[2] !== "string") return null;
  try {
    return JSON.parse(entry[2]);
  } catch {
    return null;
  }
}

/**
 * Pull the reason out of a `google.rpc.ErrorInfo` detail when Google
 * rejects an RPC at the application level (200 OK, but no usable result —
 * confirmed live for both `PUBLIC_ERROR_UNUSUAL_ACTIVITY` (gRPC code 7,
 * anti-abuse) and `PUBLIC_ERROR_USER_QUOTA_REACHED` (gRPC code 8, quota) on
 * this exact wrb.fr envelope shape:
 *   ["wrb.fr", rpcid, null, null, null,
 *     [<grpcCode>, null, [["type.googleapis.com/google.rpc.ErrorInfo", ["<REASON>"]]]],
 *     "generic"]
 * Deliberately does NOT hardcode a fixed set of reasons — it searches for
 * the ErrorInfo type marker and returns whatever reason string sits next to
 * it, so a reason neither of the two observed so far still gets surfaced
 * instead of silently falling back to a generic "no mediaId" message.
 * Returns null when no ErrorInfo detail is present (including the ordinary
 * success shape, and malformed/unparseable input).
 */
export function extractRpcErrorInfoReason(text, rpcid) {
  const entry = findWrbFrEntry(text, rpcid);
  if (!entry) return null;
  return findErrorInfoReason(entry);
}

function findErrorInfoReason(node, depth = 0) {
  if (depth > 8 || !Array.isArray(node)) return null;
  if (
    node[0] === "type.googleapis.com/google.rpc.ErrorInfo" &&
    Array.isArray(node[1]) &&
    typeof node[1][0] === "string"
  ) {
    return node[1][0];
  }
  for (const child of node) {
    const found = findErrorInfoReason(child, depth + 1);
    if (found) return found;
  }
  return null;
}

/**
 * The leading gRPC status code sitting alongside the ErrorInfo detail on a
 * rejected wrb.fr entry (see extractRpcErrorInfoReason's own doc comment for
 * the exact envelope shape — this reads entry[5][0], the same position that
 * was 7 for PUBLIC_ERROR_UNUSUAL_ACTIVITY and 8 for
 * PUBLIC_ERROR_USER_QUOTA_REACHED in the real captures this file already
 * cites). Recorded in the diagnostics, and used by noResultError to decide
 * whether an ErrorInfo answer proves the request was refused.
 */
export function extractRpcErrorGrpcCode(text, rpcid) {
  const entry = findWrbFrEntry(text, rpcid);
  const detail = entry ? entry[5] : null;
  return Array.isArray(detail) && typeof detail[0] === "number" ? detail[0] : null;
}

/**
 * Symmetric, passive, per-generation-attempt diagnostic — fires on BOTH
 * success and failure, at every RPC site that calls it, so a future incident
 * can compare a successful attempt's timings/shape against a failing one
 * instead of only ever having detail captured on failure (the exact gap
 * that blocked the 2026-09-23 investigation: a real success and a real
 * failure happened ~3.5 hours apart on the same account/project/code, and
 * neither had any captured telemetry to compare).
 *
 * Deliberately narrow: every field here is non-sensitive metadata (ids,
 * timestamps, durations, counts, booleans, HTTP/gRPC status codes, the
 * already-safe ErrorInfo reason string). Never the WIZ token values
 * (at/bl/f.sid), never the reCAPTCHA token, never cookies — those never
 * enter this function's arguments at all, so there is nothing to
 * accidentally include.
 *
 * Written to its own file, additive to (not replacing) the existing
 * ogiz0b-diagnostic.log/yhhmef-diagnostic.log raw-response captures.
 */
function writeGenerationDiagnostic(settings, entry) {
  try {
    const diagDir = settings?.outputDir || os.tmpdir();
    const diagPath = path.join(diagDir, "generation-diagnostic.log");
    fs.appendFileSync(diagPath, JSON.stringify(entry) + "\n");
  } catch (writeErr) {
    // Best-effort only — a diagnostic-logging failure must never mask or
    // alter the real generation outcome.
    console.error(
      `[generation-diagnostic] failed to write: ${writeErr?.code || "?"} ${writeErr?.message || writeErr}`,
    );
  }
}

/**
 * Page/context lifecycle facts for the diagnostic entry — pageCreatedAt
 * comes from accounts.js's tagPage() (page.__flowOpenedAt, already set on
 * every page there for exactly this purpose), and pageReused/contextAgeMs
 * are derived here from a passive per-page attempt counter. Never touches
 * account lifecycle, browser launch, or context creation itself — purely
 * reads existing state and counts calls.
 */
function pageLifecycleFields(page) {
  let priorAttempts = 0;
  try {
    priorAttempts = page.__flowGenerationAttempts || 0;
    page.__flowGenerationAttempts = priorAttempts + 1;
  } catch {
    /* best-effort only */
  }
  const pageCreatedAt = page?.__flowOpenedAt || null;
  return {
    accountId: page?.__flowAccountId || null,
    pageCreatedAt: pageCreatedAt ? new Date(pageCreatedAt).toISOString() : null,
    pageReused: priorAttempts > 0,
    contextAgeMsAtStart: pageCreatedAt ? Date.now() - pageCreatedAt : null,
  };
}

// ---------------------------------------------------------------------------
// TEMPORARY read-only outgoing-request capture (see project notes) — for a
// one-off protocol comparison against a real captured human browser request.
// Purely passive: a Playwright `page.on("request")` listener observes the
// one real network request the existing code already sends; it never
// intercepts, blocks, modifies, delays, or replays anything, and adds no
// headers. This is the only way to see headers a real Chromium network
// stack adds (sec-ch-ua*, sec-fetch-*, x-client-data, etc.) — page-level
// JavaScript can never read those, by browser design, regardless of what
// instrumentation runs inside page.evaluate(). Remove this block (and its
// one call site in generateOneImageInner) once the investigation is done.
// ---------------------------------------------------------------------------

const NEVER_LOG_HEADERS = new Set(["cookie", "authorization"]);
const REDACT_VALUE_HEADERS = new Set(["x-browser-validation", "x-client-data"]);
const CAPTURED_HEADER_NAMES = [
  "x-browser-channel", "x-browser-copyright", "x-browser-validation", "x-browser-year",
  "x-client-data", "x-same-domain",
  "sec-ch-ua", "sec-ch-ua-arch", "sec-ch-ua-bitness", "sec-ch-ua-form-factors",
  "sec-ch-ua-full-version", "sec-ch-ua-full-version-list", "sec-ch-ua-mobile",
  "sec-ch-ua-model", "sec-ch-ua-platform", "sec-ch-ua-platform-version", "sec-ch-ua-wow64",
  "sec-fetch-dest", "sec-fetch-mode", "sec-fetch-site",
  "origin", "referer", "accept", "accept-language", "content-type", "priority", "user-agent",
];

function sanitizeHeaders(rawHeaders) {
  const out = {};
  for (const name of CAPTURED_HEADER_NAMES) {
    const val = rawHeaders?.[name];
    if (val === undefined) {
      out[name] = { present: false };
    } else if (NEVER_LOG_HEADERS.has(name) || REDACT_VALUE_HEADERS.has(name)) {
      out[name] = { present: true, value: "<PRESENT_REDACTED>" };
    } else {
      out[name] = { present: true, value: val };
    }
  }
  return out;
}

/** Structural-only description — never a raw value for strings (length only). */
function describeStructure(value, depth = 0) {
  if (depth > 10) return { type: "max-depth" };
  if (value === null) return { type: "null" };
  if (value === undefined) return { type: "undefined" };
  if (Array.isArray(value)) {
    return { type: "array", length: value.length, items: value.map((v) => describeStructure(v, depth + 1)) };
  }
  if (typeof value === "string") return { type: "string", length: value.length };
  if (typeof value === "number") return { type: "number", value };
  if (typeof value === "boolean") return { type: "boolean", value };
  if (typeof value === "object") {
    const keys = Object.keys(value);
    const fields = {};
    for (const k of keys) fields[k] = describeStructure(value[k], depth + 1);
    return { type: "object", keys: keys.length, fields };
  }
  return { type: typeof value };
}

function sanitizeUrl(urlStr) {
  try {
    const u = new URL(urlStr);
    return {
      pathname: u.pathname,
      queryParamNames: Array.from(u.searchParams.keys()),
      rpcids: u.searchParams.get("rpcids"),
      sourcePath: u.searchParams.get("source-path"),
      blPresent: u.searchParams.has("bl"),
      fsidPresent: u.searchParams.has("f.sid"),
      hl: u.searchParams.get("hl"),
      reqid: u.searchParams.get("_reqid"),
      rt: u.searchParams.get("rt"),
    };
  } catch {
    return null;
  }
}

/** Decodes the real outgoing POST body's f.req into a structural summary,
 * redacting the `at` token and any string content (lengths only). */
function sanitizeFReqBody(postData) {
  if (!postData) return null;
  const params = new URLSearchParams(postData);
  const fReq = params.get("f.req");
  const atPresent = params.has("at");
  if (!fReq) return { fReqPresent: false, atPresent };
  let outer;
  try {
    outer = JSON.parse(fReq);
  } catch {
    return { fReqPresent: true, parseError: true, atPresent };
  }
  const entry = outer?.[0]?.[0];
  const rpcid = Array.isArray(entry) ? entry[0] : null;
  const argsStr = Array.isArray(entry) ? entry[1] : null;
  let argsStructure = null;
  if (typeof argsStr === "string") {
    try {
      argsStructure = describeStructure(JSON.parse(argsStr));
    } catch {
      argsStructure = { parseError: true, length: argsStr.length };
    }
  }
  return {
    fReqPresent: true,
    atPresent,
    outerShape: Array.isArray(outer) ? describeStructure(outer.map((a) => (Array.isArray(a) ? a.map(() => "<entry>") : a))) : null,
    rpcid,
    thirdElement: Array.isArray(entry) ? entry[2] : undefined,
    fourthElement: Array.isArray(entry) ? entry[3] : undefined,
    argsStructure,
  };
}

function writeRequestCaptureLog(settings, entry) {
  try {
    const diagDir = settings?.outputDir || os.tmpdir();
    const diagPath = path.join(diagDir, "ogiz0b-request-capture.log");
    fs.appendFileSync(diagPath, JSON.stringify(entry) + "\n");
  } catch (writeErr) {
    console.error(
      `[ogiz0b-request-capture] failed to write: ${writeErr?.code || "?"} ${writeErr?.message || writeErr}`,
    );
  }
}

/**
 * Attach a one-shot, passive listener for the next request matching
 * `rpcids=<rpcid>`. Never blocks, modifies, or delays the request — Playwright
 * request listeners are observers, not interceptors (that's `page.route()`,
 * not used here). Resolves with the Playwright Request object, or null if it
 * doesn't fire within `timeoutMs`.
 */
function captureNextRequest(page, rpcid, timeoutMs = 15000) {
  // Test doubles (unit-test fakePage objects) don't implement Playwright's
  // event API — skip capture entirely rather than throw, since this is
  // passive/best-effort instrumentation, never something callers depend on.
  if (typeof page?.on !== "function" || typeof page?.off !== "function") {
    return Promise.resolve(null);
  }
  return new Promise((resolve) => {
    let done = false;
    const onRequest = (req) => {
      if (done) return;
      if (req.url().includes(`rpcids=${rpcid}`)) {
        done = true;
        page.off("request", onRequest);
        resolve(req);
      }
    };
    page.on("request", onRequest);
    setTimeout(() => {
      if (done) return;
      done = true;
      page.off("request", onRequest);
      resolve(null);
    }, timeoutMs);
  });
}

/**
 * Pull {mediaId, fifeUrl, width, height} out of ogiZ0b's decoded result.
 * Anchored to the observed shape (parsed[0][0] = the media entry, its
 * field[6][0] = detail array containing the flow-content.google URL
 * somewhere, its last element = [width, height]) but searches rather than
 * assumes exact indices for the URL specifically, since "Google's response
 * shape drifts" was already true of the old REST response and is expected
 * to remain true here.
 */
export function extractOgiZ0bImageResult(parsed) {
  let mediaId = null;
  let fifeUrl = null;
  let width = null;
  let height = null;
  try {
    const entry = parsed?.[0]?.[0];
    if (Array.isArray(entry)) {
      if (typeof entry[0] === "string") mediaId = entry[0];
      const detail = entry[6]?.[0];
      if (Array.isArray(detail)) {
        const url = detail.find((v) => typeof v === "string" && v.startsWith("https://flow-content.google/"));
        if (url) fifeUrl = url;
      }
      const dims = entry[entry.length - 1];
      if (Array.isArray(dims) && dims.length === 2) {
        if (typeof dims[0] === "number") width = dims[0];
        if (typeof dims[1] === "number") height = dims[1];
      }
    }
  } catch {
    /* fall through to the last-resort scan below */
  }
  if (!fifeUrl && parsed) {
    // Last-resort deep scan — mirrors the old generateOneImage's own
    // defensive fallback for response-shape drift.
    const blob = JSON.stringify(parsed);
    const m = blob.match(/https:\/\/flow-content\.google\/[^"\\]+/i);
    if (m) fifeUrl = m[0].replace(/\\u003d/g, "=").replace(/\\u0026/g, "&");
  }
  if (!mediaId && fifeUrl) {
    const m = fifeUrl.match(/\/image\/([^?]+)/);
    if (m) mediaId = m[1];
  }
  return { mediaId, fifeUrl, width, height };
}

export async function generateOneImage(page, projectId, prompt, settings, promptIndex) {
  // Symmetric per-attempt diagnostic (see writeGenerationDiagnostic's doc
  // comment) — accumulated below and always written in the finally block,
  // whichever way this call exits, so a success and a failure produce the
  // same shape of record.
  const diag = {
    ts: null,
    rpc: "ogiZ0b",
    promptIndex,
    ...pageLifecycleFields(page),
    url: "https://flow.google.com/_/AiSandboxAngularFrontend/data/batchexecute?rpcids=ogiZ0b",
    flowReadyAt: null,
    getProjectAttempted: false,
    getProjectCached: false,
    getProjectSuccess: null,
    getProjectError: null,
    getProjectGrpcCode: null,
    getProjectDurationMs: null,
    recaptchaExecuteStartedAt: null,
    recaptchaExecuteEndedAt: null,
    recaptchaExecuteDurationMs: null,
    rpcSentAt: null,
    rpcRespondedAt: null,
    httpStatus: null,
    responseLength: null,
    hasWizState: null,
    grpcCode: null,
    errorInfoReason: null,
    mediaId: null,
    outcome: "unknown",
    totalElapsedMs: null,
  };
  const callStartedAt = Date.now();

  try {
    return await generateOneImageInner(page, projectId, prompt, settings, promptIndex, diag);
  } catch (err) {
    // Anything not classified where it was thrown: before the request left, nothing exists; after, it may.
    throw tagSubmission(err, diag.sendStarted ? Submission.UNKNOWN : Submission.NOT_SUBMITTED);
  } finally {
    diag.ts = new Date().toISOString();
    diag.totalElapsedMs = Date.now() - callStartedAt;
    writeGenerationDiagnostic(settings, diag);
  }
}

async function generateOneImageInner(page, projectId, prompt, settings, promptIndex, diag) {
  // Parity with generateOneVideo: never fire the API call while Flow's SPA is
  // still navigating. Without this the image path raced the page and threw
  // "Execution context was destroyed" — the video path already waited, which
  // is why videos succeeded and images failed in the same run.
  await waitForFlowReady(page);
  diag.flowReadyAt = new Date().toISOString();

  // Reproduces the real Flow UI's own precondition for generation: its
  // GENERATE_IMAGE mutation only enables once AiSandbox.GetProject ("ngNC2")
  // has loaded this project's state (see getFlowProject's doc comment).
  // Non-fatal by design — see ensureProjectStateLoaded's doc comment.
  await ensureProjectStateLoaded(page, projectId, diag);

  const seed =
    settings.seedMode === "fixed" && settings.seedValue != null
      ? settings.seedValue
      : randomImageSeed();
  const model = settings.model || models.default;
  const aspectWire = resolveImageAspectWireValue(settings.aspectRatio || aspectRatios.default);
  const uuidA = uuid();
  const uuidB = uuid();
  const uuidC = uuid();
  // Match Flow's own SPA: hq/Kb _reqid + hl from the page URL (not extension random "en").
  // Extension-style reqids were answered with PUBLIC_ERROR_UNUSUAL_ACTIVITY after the 2026-10-18 Flow cut.
  const reqId = nextReqId(page);
  const hl = currentHl(page);

  const captchaAction = api.recaptchaAction;
  const captchaMintStartedAt = Date.now();
  let captchaMint;
  try {
    captchaMint = await mintCaptchaWithFallback(page, captchaAction);
  } catch (e) {
    diag.outcome = "recaptcha_failed";
    diag.recaptchaExecuteStartedAt = new Date(captchaMintStartedAt).toISOString();
    diag.recaptchaExecuteEndedAt = new Date().toISOString();
    throw new FatalError(`reCAPTCHA mint failed: ${e?.message || e}`, true);
  }
  const captchaMintEndedAt = Date.now();
  diag.recaptchaExecuteStartedAt = new Date(captchaMintStartedAt).toISOString();
  diag.recaptchaExecuteEndedAt = new Date(captchaMintEndedAt).toISOString();
  diag.recaptchaExecuteDurationMs = captchaMint.durationMs ?? captchaMintEndedAt - captchaMintStartedAt;
  diag.captchaMintedOn = captchaMint.mintedOn;

  // TEMPORARY — see the request-capture block above this function. Passive
  // only; does not affect the request below in any way.
  const requestCreatedAt = Date.now();
  const captureP = captureNextRequest(page, "ogiZ0b");

  // The send boundary: from here on the request may reach Google, so the call is never re-run (a page navigation during it
  // is an unknown outcome, not a reason to send it again).
  diag.sendStarted = true;
  const out = await safeEvaluate(
    page,
    async ({ projectId, model, prompt, seed, aspectWire, imageRpcId, batchexecutePath, captcha, uuidA, uuidB, uuidC, reqId, hl, timeoutMs, batchHeaders }) => {
      // WIZ_global_data carries the page's own CSRF/session state — same
      // mechanism getSessionToken()/checkAuthStatus() already read from
      // (SNlM0e), plus the batchexecute query params (cfb2h -> bl,
      // FdrFJe -> f.sid), confirmed live against this exact page.
      const wiz = window.WIZ_global_data || {};
      const at = wiz.SNlM0e;
      const bl = wiz.cfb2h;
      const fsid = wiz.FdrFJe;
      const hasWizState = !!(at && bl && fsid);
      if (!hasWizState) {
        return { error: "Missing WIZ session state (at/bl/f.sid)", recoverable: true, hasWizState };
      }
      if (!captcha) {
        return { error: "reCAPTCHA token missing", recoverable: true, hasWizState };
      }

      // Positional structure reproduced exactly as captured live — see
      // flow-engine investigation notes. "context" is reused verbatim at
      // both the per-request position and the batch-level position, exactly
      // as observed; array positions are the confirmed jspb wire encoding
      // for FlowService.BatchGenerateImages ("ogiZ0b"), not invented here.
      const context = [null, 22, null, null, null, projectId, null, null, null, null, [captcha, 1]];
      const request = [
        null, null, null,
        seed,              // field 4 — confirmed via static trace of the
                            // real Flow client (see investigation notes)
        aspectWire,
        model,
        null,
        context,
        [[[prompt]]],
        null, null, null,
        uuidA,
        uuidB,
      ];
      const args = [null, [request], 1, context, [uuidC]];

      const url =
        "https://flow.google.com" + batchexecutePath +
        "?rpcids=" + encodeURIComponent(imageRpcId) +
        "&source-path=" + encodeURIComponent("/project/" + projectId) +
        "&bl=" + encodeURIComponent(bl) +
        "&f.sid=" + encodeURIComponent(fsid) +
        "&hl=" + encodeURIComponent(hl) +
        "&_reqid=" + reqId +
        "&rt=c";

      const bodyStr =
        "f.req=" + encodeURIComponent(JSON.stringify([[ [imageRpcId, JSON.stringify(args), null, "generic"] ]])) +
        "&at=" + encodeURIComponent(at);

      const ac = new AbortController();
      const tm = setTimeout(() => ac.abort(), timeoutMs);
      const rpcSentAt = Date.now();
      try {
        const resp = await fetch(url, {
          method: "POST",
          headers: batchHeaders,
          body: bodyStr,
          credentials: "include",
          signal: ac.signal,
        });
        clearTimeout(tm);
        const text = await resp.text();
        const rpcRespondedAt = Date.now();
        const timing_ = { hasWizState, rpcSentAt, rpcRespondedAt };
        if (!resp.ok) {
          return { error: "HTTP " + resp.status, status: resp.status, errText: text.slice(0, 500), ...timing_ };
        }
        return { success: true, text, ...timing_ };
      } catch (e) {
        clearTimeout(tm);
        return {
          error: e.name === "AbortError" ? "Request timed out" : e.message,
          isTimeout: e.name === "AbortError",
          hasWizState, rpcSentAt,
        };
      }
    },
    {
      projectId,
      model,
      prompt,
      seed,
      aspectWire,
      imageRpcId: batchexecute.rpcids.imageGenerate,
      batchexecutePath: batchexecute.path,
      captcha: captchaMint.token,
      uuidA,
      uuidB,
      uuidC,
      reqId,
      hl,
      timeoutMs: timing.apiRequestTimeoutMs,
      batchHeaders: BATCHEXECUTE_HEADERS,
    },
    { retries: 0 },
  );

  // TEMPORARY — resolve/write the passive capture. Read-only observation of
  // a request that has already been sent by the code above; this can never
  // affect `out` or anything that follows, and never throws.
  try {
    const capturedReq = await captureP;
    if (capturedReq) {
      let postData = null;
      try {
        postData = capturedReq.postData();
      } catch {}
      let rawHeaders = null;
      try {
        rawHeaders = await capturedReq.allHeaders();
      } catch {
        try {
          rawHeaders = capturedReq.headers();
        } catch {}
      }
      writeRequestCaptureLog(settings, {
        ts: new Date().toISOString(),
        rpc: "ogiZ0b",
        requestCreatedAt: new Date(requestCreatedAt).toISOString(),
        capturedAt: new Date().toISOString(),
        elapsedMsBeforeCaptured: Date.now() - requestCreatedAt,
        method: capturedReq.method(),
        url: sanitizeUrl(capturedReq.url()),
        headers: sanitizeHeaders(rawHeaders || {}),
        fReq: sanitizeFReqBody(postData),
      });
    } else {
      writeRequestCaptureLog(settings, { ts: new Date().toISOString(), rpc: "ogiZ0b", captured: false });
    }
  } catch (captureErr) {
    console.error(`[ogiz0b-request-capture] capture failed: ${captureErr?.message || captureErr}`);
  }

  if (!out) {
    diag.outcome = "evaluate_failed";
    throw tagSubmission(new FatalError("Page evaluate failed", true), Submission.UNKNOWN);
  }
  diag.hasWizState = out.hasWizState ?? diag.hasWizState;
  // recaptcha* fields already set from /about mint above — do not clobber.
  diag.rpcSentAt = out.rpcSentAt ? new Date(out.rpcSentAt).toISOString() : null;
  diag.rpcRespondedAt = out.rpcRespondedAt ? new Date(out.rpcRespondedAt).toISOString() : null;
  if (out.error) {
    diag.outcome = "rpc_error";
    diag.httpStatus = out.status ?? null;
    // out.recoverable: the in-page check failed before fetch() was called, so nothing was sent.
    const sub = out.recoverable ? Submission.NOT_SUBMITTED : transportSubmission(out);
    if (out.status === 429) throw tagSubmission(new RateLimitError("Rate limited by Google"), sub);
    if (out.status === 401 || out.recoverable) {
      // Same race apiPost() already documents: the session can be a few
      // seconds from warm right after navigation. One re-check + retry,
      // reusing the same session-readiness wait as the rest of the file.
      await waitForFlowReady(page).catch(() => {});
      const stillSignedIn = await getSessionToken(page).catch(() => null);
      if (!stillSignedIn) {
        throw tagSubmission(new AuthExpiredError("Flow account is signed out — open Accounts and sign in again"), sub);
      }
      throw tagSubmission(new EndpointRejectedError(
        `Google rejected the image generation request (${out.status || out.error}) while the account is still signed in`,
      ), sub);
    }
    throw tagSubmission(new Error(out.error + (out.errText ? ": " + out.errText : "")), sub);
  }
  diag.httpStatus = 200;
  diag.responseLength = out.text.length;

  const parsed = parseBatchExecuteResponse(out.text, "ogiZ0b");
  const { mediaId, fifeUrl, width, height } = extractOgiZ0bImageResult(parsed);
  if (!mediaId) {
    const reason = extractRpcErrorInfoReason(out.text, "ogiZ0b");
    diag.outcome = "no_media_id";
    diag.errorInfoReason = reason;
    diag.grpcCode = extractRpcErrorGrpcCode(out.text, "ogiZ0b");
    // TEMPORARY diagnostic capture, same convention as generateOneVideo's
    // yhhmef-diagnostic.log (see project notes) — passive only, never
    // fires on success, never alters control flow. Written to the run
    // folder so a real image-generation failure can be inspected after the
    // fact instead of only ever seeing the generic thrown message.
    try {
      const diagDir = settings.outputDir || os.tmpdir();
      const diagPath = path.join(diagDir, "ogiz0b-diagnostic.log");
      fs.appendFileSync(
        diagPath,
        JSON.stringify({
          ts: new Date().toISOString(),
          host: os.hostname(),
          rpc: "ogiZ0b",
          promptIndex,
          prompt,
          model,
          httpStatus: 200,
          responseLength: out.text.length,
          errorInfoReason: reason,
          parsed,
          rawResponse: out.text,
        }) + "\n",
      );
    } catch (writeErr) {
      // Best-effort only — a diagnostic-logging failure must never mask
      // the real error thrown below.
      console.error(
        `[ogiz0b-diagnostic] failed to write diagnostic: ${writeErr?.code || "?"} ${writeErr?.message || writeErr}`,
      );
    }
    const refused = noResultError(reason, "ogiZ0b", { grpcCode: diag.grpcCode, MissingMediaIdErrorClass: MissingMediaIdError });
    if (refused) throw refused;
    // A 200 we could not read: the image may exist.
    throw tagSubmission(new MissingMediaIdError("No mediaId in generation response"), Submission.UNKNOWN);
  }
  diag.outcome = "success";
  diag.mediaId = mediaId;
  return { mediaId, fifeUrl, width, height };
}

/**
 * Mirror Flow's duration tab in the editor — ported verbatim from
 * background.js's syncFlowVideoDuration (chrome.scripting -> page.evaluate).
 * Best-effort: generation still proceeds if the tab isn't found.
 */
export async function syncFlowVideoDuration(page, seconds) {
  const allowed = new Set(videoDurations.options.map((o) => o.value));
  if (!allowed.has(seconds)) return;
  await page
    .evaluate(async (dur) => {
      const wait = (ms) => new Promise((r) => setTimeout(r, ms));
      const label = `${dur}s`;
      for (let attempt = 0; attempt < 20; attempt++) {
        const tab = [...document.querySelectorAll('[role="tab"]')].find(
          (el) => (el.textContent || "").trim() === label,
        );
        if (tab) {
          tab.click();
          await wait(400);
          return { ok: true };
        }
        await wait(250);
      }
      return { ok: false };
    }, seconds)
    .catch(() => null);
}

/**
 * Video RPC lifecycle — confirmed live (see flow-engine investigation notes):
 *   YhhmEf (start) -> workflowId/mediaId -> jwpduf (poll, ~5-8s interval)
 *   -> status 3 (complete) -> as29s (fetch final detail) -> signed
 *   flow-content.google/video/... URL.
 *
 * Every workflow entry across all three RPCs shares one recognizable shape:
 * [workflowId, projectId, mediaId, "CAE", null, DETAIL, ...] — "CAE" is a
 * stable literal marker observed in every response. Searching for it (rather
 * than hardcoding each RPC's different wrapping depth: YhhmEf nests it one
 * level deeper than jwpduf, and as29s returns it unwrapped) is the same
 * "search, don't assume a fixed index" approach extractOgiZ0bImageResult
 * already uses for response-shape drift.
 */
function looksLikeUuid(s) {
  return typeof s === "string" &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(s);
}

/**
 * Workflow row shape: [workflowId, projectId, mediaId, marker, null, DETAIL, ...].
 * Older captures used marker === "CAE"; current Omni/abra YhhmEf responses
 * use null in that slot (confirmed live 2026-10-05) but keep the same
 * three leading UUIDs. Accept either so start/poll/final extraction still
 * finds the row after Google drops the literal.
 */
function findVideoWorkflowEntry(node, depth = 0) {
  if (!Array.isArray(node) || depth > 6) return null;
  if (
    looksLikeUuid(node[0]) &&
    looksLikeUuid(node[1]) &&
    looksLikeUuid(node[2]) &&
    (node[3] === "CAE" || node[3] == null)
  ) {
    return node;
  }
  for (const child of node) {
    const found = findVideoWorkflowEntry(child, depth + 1);
    if (found) return found;
  }
  return null;
}

function deepFindVideoContentUrl(node) {
  if (typeof node === "string" && node.startsWith("https://flow-content.google/video/")) return node;
  if (Array.isArray(node)) {
    for (const child of node) {
      const found = deepFindVideoContentUrl(child);
      if (found) return found;
    }
  }
  return null;
}

// Status marker observed at workflowEntry[5][8][0] (DETAIL[8], itself a
// single-element array). Confirmed live across 5 consecutive polls: stayed
// 2 while processing, flipped to 3 on the same poll the CDN URL first
// appeared.
const VIDEO_STATUS_PENDING = 2;
const VIDEO_STATUS_COMPLETE = 3;

// A real Google Flow workflow HAS since been observed reaching a visible
// "Failed" state in the Flow web UI (2026-09-19 report), proving a FAILED
// value does exist on Google's side — but no live poll response was
// captured at the moment it happened, so the actual numeric value is NOT
// yet known to this codebase. This set intentionally ships EMPTY rather
// than guessing: populate it (e.g. `new Set([4])`) the moment a real
// pollVideoStatus response is captured with entry[5][8][0] holding the
// failed workflow's status — see the "raw_video_status" diagnostic log
// line below, which exists specifically to capture that value the next
// time a workflow fails. Until then, an unrecognized status is treated as
// UNKNOWN (logged, poll continues under the existing timeout), never
// silently promoted to FAILED — see pollVideoStatus.
// Exported (not just module-private) so tests can inject an assumed value
// to prove the detection MECHANISM works end-to-end — see
// flow-engine/test/video-poll-status.test.js's "CONFIRMED FAILED" cases —
// without that constituting a real captured value. Production code must
// never populate this except from a live-captured response.
export const VIDEO_STATUS_FAILED = new Set();

export function extractVideoStartResult(parsed) {
  const entry = findVideoWorkflowEntry(parsed);
  return {
    workflowId: entry ? entry[0] || null : null,
    mediaId: entry ? entry[2] || null : null,
  };
}

export function extractVideoPollStatus(parsed) {
  const entry = findVideoWorkflowEntry(parsed);
  const detail = entry ? entry[5] : null;
  const statusArr = Array.isArray(detail) ? detail[8] : null;
  const status = Array.isArray(statusArr) ? statusArr[0] : null;
  return {
    status,
    workflowId: entry ? entry[0] || null : null,
    mediaId: entry ? entry[2] || null : null,
    // A short, capped, non-sensitive preview of the surrounding DETAIL
    // array — structural shape only (numbers/booleans/short strings), for
    // the diagnostic log below. Never intended to (and structurally
    // cannot, given entry[5]'s own observed contents) carry cookies,
    // tokens, or credentials — those live in WIZ_global_data, a completely
    // separate object never touched here.
    detailPreview: safeJsonPreview(detail, 200),
  };
}

/** JSON.stringify capped to `maxLen` chars — never throws on cyclic/odd input. */
function safeJsonPreview(value, maxLen) {
  try {
    const s = JSON.stringify(value);
    if (s == null) return null;
    return s.length > maxLen ? s.slice(0, maxLen) + "…" : s;
  } catch {
    return null;
  }
}

export function extractAs29sVideoResult(parsed) {
  const entry = findVideoWorkflowEntry(parsed);
  let fifeUrl = deepFindVideoContentUrl(parsed);
  if (!fifeUrl && parsed) {
    // Last-resort deep scan, same convention as extractOgiZ0bImageResult.
    const blob = JSON.stringify(parsed);
    const m = blob.match(/https:\/\/flow-content\.google\/video\/[^"\\]+/i);
    if (m) fifeUrl = m[0].replace(/\\u003d/g, "=").replace(/\\u0026/g, "&");
  }
  return {
    mediaId: entry ? entry[2] || null : null,
    workflowId: entry ? entry[0] || null : null,
    fifeUrl,
  };
}

/**
 * Compact mode string YhhmEf expects. Two genuinely different shapes exist,
 * both confirmed via real live captures (not guessed):
 *
 *  - Veo 3.1 models (lite/fast/quality): Flow's own UI has NO duration or
 *    resolution picker for these at all — each is a single fixed
 *    combination, and the mode string IS the model key verbatim, e.g.
 *    "veo_3_1_t2v_lite" (live-confirmed). "veo_3_1_t2v_fast" and
 *    "veo_3_1_t2v_quality" follow the identical naming pattern — the exact
 *    same literal already used as their videoModels config key — so this
 *    is reusing a proven naming pattern, not guessing at an unrelated,
 *    structurally different value the way the old 720p bug was.
 *
 *  - "abra" (Flow's current UI displays it as "Omni 1.1 Flash"): the one
 *    model with a real duration (4/6/8/10s) and resolution (360p/720p)
 *    picker. Mode string: "abra_t2v_{duration}s" + "_360p" ONLY if
 *    resolution is 360p — 720p is the unmarked default and gets NO suffix.
 *    Live-confirmed:
 *      "abra_t2v_4s_360p"  (360p, 4s)
 *      "abra_t2v_6s_360p"  (360p, 6s)
 *      "abra_t2v_4s"       (720p, 4s — no suffix)
 *    8s/10s are the same "{n}s" substitution into this already-confirmed
 *    template, not a new guess. The OLD code had the resolution rule
 *    backwards — it always appended an explicit "_720p" suffix, which
 *    Google rejected with an application-level NOT_FOUND (wrb.fr status
 *    code 5). That backwards assumption is what broke every video
 *    generation until this was captured live and fixed.
 *
 * Aspect ratio (portrait/landscape) is deliberately NOT part of this
 * string: the prior working implementation computed a "_portrait" variant
 * via resolveVideoModelKey() but then stripped it again before use, so
 * aspect ratio has never actually varied the video mode string — only
 * image generation's aspectRatio does anything today.
 */
function buildVideoModeString(settings) {
  const modelKey = resolveVideoModelKey(settings.videoModel, false);
  if (modelKey !== "abra") return modelKey;

  const allowedDurations = videoDurations.options.map((o) => o.value);
  const requested = Number(settings.videoDuration);
  const duration = allowedDurations.includes(requested) ? requested : videoDurations.default;
  const suffix = settings.videoResolution === "360p" ? "_360p" : "";
  return `abra_t2v_${duration}s${suffix}`;
}

/**
 * Poll one video workflow via jwpduf until it completes. No client-supplied
 * seed and no reCAPTCHA token are sent by jwpduf itself (confirmed live —
 * only the initial YhhmEf call carries the captcha context); this only needs
 * at/bl/f.sid, same WIZ_global_data source as everywhere else in this file.
 */
export async function pollVideoStatus(page, workflowId, projectId) {
  const maxTries = Math.max(1, Math.ceil(timing.videoPollTimeoutMs / timing.videoPollIntervalMs));
  let errStreak = 0;
  // Last unrecognized (neither PENDING nor COMPLETE) status seen this poll
  // loop — carried into the timeout message so a timeout caused by a
  // genuinely weird/new status is distinguishable from ordinary "still
  // processing" (task: "preserve the raw provider status if useful for
  // diagnostics" — this is the un-short-circuited fallback for when
  // VIDEO_STATUS_FAILED doesn't (yet) recognize the value).
  let lastUnknownStatus = null;
  for (let i = 0; i < maxTries; i++) {
    await sleep(timing.videoPollIntervalMs);

    const reqId = nextReqId(page);
    const hl = currentHl(page);
    const out = await safeEvaluate(
      page,
      async ({ workflowId, reqId, hl, timeoutMs }) => {
        const wiz = window.WIZ_global_data || {};
        const at = wiz.SNlM0e;
        const bl = wiz.cfb2h;
        const fsid = wiz.FdrFJe;
        if (!at || !bl || !fsid) {
          return { error: "Missing WIZ session state (at/bl/f.sid)", recoverable: true };
        }
        const url =
          "https://flow.google.com/_/AiSandboxAngularFrontend/data/batchexecute" +
          "?rpcids=jwpduf&bl=" + encodeURIComponent(bl) +
          "&f.sid=" + encodeURIComponent(fsid) +
          "&hl=" + encodeURIComponent(hl) + "&_reqid=" + reqId + "&rt=c";
        const args = [null, null, [[workflowId]]];
        const bodyStr =
          "f.req=" + encodeURIComponent(JSON.stringify([[["jwpduf", JSON.stringify(args), null, "generic"]]])) +
          "&at=" + encodeURIComponent(at);
        const ac = new AbortController();
        const tm = setTimeout(() => ac.abort(), timeoutMs);
        try {
          const resp = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "X-Same-Domain": "1" },
            body: bodyStr,
            credentials: "include",
            signal: ac.signal,
          });
          clearTimeout(tm);
          const text = await resp.text();
          if (!resp.ok) return { error: "HTTP " + resp.status, status: resp.status, errText: text.slice(0, 500) };
          return { success: true, text };
        } catch (e) {
          clearTimeout(tm);
          return { error: e.name === "AbortError" ? "Request timed out" : e.message, isTimeout: e.name === "AbortError" };
        }
      },
      { workflowId, reqId, hl, timeoutMs: timing.apiRequestTimeoutMs },
    );

    if (!out) throw new FatalError("Page evaluate failed", true);
    if (out.error) {
      if (out.status === 429) throw new RateLimitError("Rate limited by Google");
      if (out.status === 401 || out.recoverable) {
        if (++errStreak >= 5) {
          await waitForFlowReady(page).catch(() => {});
          const stillSignedIn = await getSessionToken(page).catch(() => null);
          if (!stillSignedIn) {
            throw new AuthExpiredError("Flow account is signed out — open Accounts and sign in again");
          }
          throw new EndpointRejectedError(
            `Google kept rejecting video polling (${out.status || out.error}) while the account is still signed in`,
          );
        }
        continue;
      }
      if (++errStreak >= 5) throw new Error("Video polling failed repeatedly: " + out.error);
      continue;
    }
    errStreak = 0;

    const parsed = parseBatchExecuteResponse(out.text, "jwpduf");
    const { status, mediaId, detailPreview } = extractVideoPollStatus(parsed);

    // COMPLETE wins outright — even on the very same poll a FAILED-set
    // value might otherwise match (task: "COMPLETE race... success must
    // still win"). status/mediaId come from the SAME extraction call, so
    // there is no separate "did the URL show up" check to race against.
    if (status === VIDEO_STATUS_COMPLETE) {
      return { workflowId, mediaId };
    }

    if (VIDEO_STATUS_FAILED.has(status)) {
      throw new VideoGenerationFailedError(status, detailPreview);
    }

    if (status !== VIDEO_STATUS_PENDING) {
      // UNKNOWN: neither the known PENDING nor COMPLETE value, and not
      // (yet) a confirmed FAILED value either. Log it for future capture,
      // but do NOT guess — keep polling under the existing timeout, per
      // "do not silently map arbitrary unknown values to FAILED without
      // evidence."
      lastUnknownStatus = { status, detailPreview };
      console.error(
        `[FLOW] pollVideoStatus workflow=${workflowId} raw_video_status=${JSON.stringify(status)} recognized=false detail=${detailPreview ?? "null"}`,
      );
    }
    // status === VIDEO_STATUS_PENDING -> keep polling, nothing to log.
  }
  if (lastUnknownStatus) {
    throw new Error(
      "Video generation timed out after " + Math.round(timing.videoPollTimeoutMs / 1000) + "s" +
        ` (last provider status: ${JSON.stringify(lastUnknownStatus.status)}, unrecognized — not a confirmed failure)`,
    );
  }
  throw new Error("Video generation timed out after " + Math.round(timing.videoPollTimeoutMs / 1000) + "s");
}

/**
 * Generate one text->video job via the current YhhmEf/jwpduf/as29s lifecycle
 * and poll it to completion. Same {mediaId, fifeUrl} return contract
 * batch-runner.js already destructures, so callers are unchanged.
 */
export async function generateOneVideo(page, projectId, prompt, settings, promptIndex, { onAccepted } = {}) {
  // Symmetric per-attempt diagnostic — same convention as generateOneImage's
  // (see writeGenerationDiagnostic's doc comment). "stage" tracks how far
  // the lifecycle (YhhmEf start -> poll -> as29s final) got before the
  // outcome was known, so a start-stage rejection and a final-stage
  // rejection are still distinguishable in the same record shape.
  const videoDiag = {
    ts: null,
    rpc: "YhhmEf",
    promptIndex,
    ...pageLifecycleFields(page),
    url: "https://flow.google.com/_/AiSandboxAngularFrontend/data/batchexecute?rpcids=YhhmEf",
    stage: "start",
    flowReadyAt: null,
    recaptchaExecuteStartedAt: null,
    recaptchaExecuteEndedAt: null,
    recaptchaExecuteDurationMs: null,
    rpcSentAt: null,
    rpcRespondedAt: null,
    httpStatus: null,
    responseLength: null,
    hasWizState: null,
    grpcCode: null,
    errorInfoReason: null,
    workflowId: null,
    finalRpcSentAt: null,
    finalRpcRespondedAt: null,
    finalHttpStatus: null,
    mediaId: null,
    outcome: "unknown",
    totalElapsedMs: null,
  };
  const videoCallStartedAt = Date.now();

  try {
    return await generateOneVideoInner(page, projectId, prompt, settings, promptIndex, videoDiag, onAccepted);
  } catch (err) {
    // Once a workflow id came back the video exists on Flow: whatever failed after that (polling, the final fetch) is only
    // ever retried by resuming THIS workflow. Before the send boundary nothing exists; between the two it may.
    if (videoDiag.workflowId) throw tagSubmission(err, Submission.ACCEPTED, { workflowId: videoDiag.workflowId, stage: videoDiag.stage });
    throw tagSubmission(err, videoDiag.sendStarted ? Submission.UNKNOWN : Submission.NOT_SUBMITTED);
  } finally {
    videoDiag.ts = new Date().toISOString();
    videoDiag.totalElapsedMs = Date.now() - videoCallStartedAt;
    writeGenerationDiagnostic(settings, videoDiag);
  }
}

async function generateOneVideoInner(page, projectId, prompt, settings, promptIndex, videoDiag, onAccepted) {
  // Never fire the API call while Flow's SPA is still navigating — same
  // reason generateOneImage waits (see its comment).
  await waitForFlowReady(page);
  videoDiag.flowReadyAt = new Date().toISOString();

  const mode = buildVideoModeString(settings);
  const uuidA = uuid();
  const uuidB = uuid();
  const uuidC = uuid();
  // Match Flow's own SPA (same as image path / agent path).
  const reqId = nextReqId(page);
  const hl = currentHl(page);

  const captchaAction = api.videoRecaptchaAction;
  const captchaMintStartedAt = Date.now();
  let captchaMint;
  try {
    captchaMint = await mintCaptchaWithFallback(page, captchaAction);
  } catch (e) {
    videoDiag.outcome = "recaptcha_failed";
    videoDiag.recaptchaExecuteStartedAt = new Date(captchaMintStartedAt).toISOString();
    videoDiag.recaptchaExecuteEndedAt = new Date().toISOString();
    throw new FatalError(`reCAPTCHA mint failed: ${e?.message || e}`, true);
  }
  videoDiag.recaptchaExecuteStartedAt = new Date(captchaMintStartedAt).toISOString();
  videoDiag.recaptchaExecuteEndedAt = new Date().toISOString();
  videoDiag.recaptchaExecuteDurationMs =
    captchaMint.durationMs ?? Date.now() - captchaMintStartedAt;
  videoDiag.captchaMintedOn = captchaMint.mintedOn;

  // The send boundary (see generateOneImageInner): never re-run, a navigation during it is an unknown outcome.
  videoDiag.sendStarted = true;
  const out = await safeEvaluate(
    page,
    async ({ projectId, mode, prompt, captcha, uuidA, uuidB, uuidC, reqId, hl, timeoutMs, batchHeaders }) => {
      // Safe, non-secret diagnostic snapshot — never includes cookies, the
      // WIZ token itself, or the reCAPTCHA token, only presence/shape facts.
      const diag = {
        url: location.href,
        userAgent: navigator.userAgent,
        hasAt: false,
        hasBl: false,
        hasFsid: false,
        tokenLength: captcha ? String(captcha).length : 0,
      };

      const wiz = window.WIZ_global_data || {};
      const at = wiz.SNlM0e;
      const bl = wiz.cfb2h;
      const fsid = wiz.FdrFJe;
      diag.hasAt = !!at;
      diag.hasBl = !!bl;
      diag.hasFsid = !!fsid;
      if (!at || !bl || !fsid) {
        return { error: "Missing WIZ session state (at/bl/f.sid)", recoverable: true, diag };
      }
      if (!captcha) {
        return { error: "reCAPTCHA token missing", recoverable: true, diag };
      }

      // Positional structure reproduced exactly as captured live for
      // FlowService's video-generation RPC ("YhhmEf") — see flow-engine
      // investigation notes. Same context object shape as ogiZ0b's image
      // path, confirmed byte-identical.
      const context = [null, 22, null, null, null, projectId, null, null, null, null, [captcha, 1]];
      // FIVE elements, matching a live-captured successful generation.
      const request = [
        [null, null, [[[prompt]]]],
        mode,
        2,
        null,
        [null, null, null, null, uuidA, uuidB],
      ];
      const args = [[request], context, [uuidC, 2]];

      const url =
        "https://flow.google.com/_/AiSandboxAngularFrontend/data/batchexecute" +
        "?rpcids=YhhmEf" +
        "&source-path=" + encodeURIComponent("/project/" + projectId) +
        "&bl=" + encodeURIComponent(bl) +
        "&f.sid=" + encodeURIComponent(fsid) +
        "&hl=" + encodeURIComponent(hl) +
        "&_reqid=" + reqId +
        "&rt=c";

      const bodyStr =
        "f.req=" + encodeURIComponent(JSON.stringify([[["YhhmEf", JSON.stringify(args), null, "generic"]]])) +
        "&at=" + encodeURIComponent(at);

      const ac = new AbortController();
      const tm = setTimeout(() => ac.abort(), timeoutMs);
      const rpcSentAt = Date.now();
      try {
        const resp = await fetch(url, {
          method: "POST",
          headers: batchHeaders,
          body: bodyStr,
          credentials: "include",
          signal: ac.signal,
        });
        clearTimeout(tm);
        const text = await resp.text();
        const rpcRespondedAt = Date.now();
        const timing_ = { rpcSentAt, rpcRespondedAt };
        if (!resp.ok) {
          return { error: "HTTP " + resp.status, status: resp.status, errText: text.slice(0, 500), diag, ...timing_ };
        }
        return { success: true, text, diag, ...timing_ };
      } catch (e) {
        clearTimeout(tm);
        return {
          error: e.name === "AbortError" ? "Request timed out" : e.message,
          isTimeout: e.name === "AbortError",
          diag, rpcSentAt,
        };
      }
    },
    {
      projectId,
      mode,
      prompt,
      captcha: captchaMint.token,
      uuidA,
      uuidB,
      uuidC,
      reqId,
      hl,
      timeoutMs: timing.apiRequestTimeoutMs,
      batchHeaders: BATCHEXECUTE_HEADERS,
    },
    { retries: 0 },
  );

  // TEMPORARY diagnostic capture (see project notes) — passive only, never
  // alters control flow, never fires on success. Written to the run folder
  // (already available via settings.outputDir) so a failure on any machine
  // can be inspected after the fact without DevTools. Called from both the
  // pre-YhhmEf failure branch (WIZ/reCAPTCHA/HTTP) and the parsed-but-empty
  // branch below, so every failure stage carries the same safe context.
  const writeYhhmEfDiagnostic = (extra) => {
    const diagDir = settings.outputDir || os.tmpdir();
    const diagPath = path.join(diagDir, "yhhmef-diagnostic.log");
    try {
      fs.appendFileSync(
        diagPath,
        JSON.stringify({
          ts: new Date().toISOString(),
          host: os.hostname(),
          promptIndex,
          prompt,
          mode,
          diag: out?.diag || null,
          ...extra,
        }) + "\n",
      );
    } catch (writeErr) {
      // Best-effort only — a diagnostic-logging failure must never mask
      // the real error thrown below. Still surface exactly what went wrong
      // (code/message/path only — no diagnostic content) so a failure to
      // write can itself be diagnosed instead of vanishing silently.
      console.error(
        `[yhhmef-diagnostic] failed to write to ${diagPath}: ${writeErr?.code || "?"} ${writeErr?.message || writeErr}`,
      );
    }
  };

  videoDiag.hasWizState = out ? !!(out.diag?.hasAt && out.diag?.hasBl && out.diag?.hasFsid) : null;
  // recaptcha* already set from /about mint — do not clobber with missing out fields.
  videoDiag.rpcSentAt = out?.rpcSentAt ? new Date(out.rpcSentAt).toISOString() : null;
  videoDiag.rpcRespondedAt = out?.rpcRespondedAt ? new Date(out.rpcRespondedAt).toISOString() : null;

  if (!out) {
    videoDiag.outcome = "evaluate_failed";
    throw tagSubmission(new FatalError("Page evaluate failed", true), Submission.UNKNOWN);
  }
  if (out.error) {
    videoDiag.outcome = "rpc_error";
    videoDiag.httpStatus = out.status ?? null;
    writeYhhmEfDiagnostic({ stage: "pre-YhhmEf", error: out.error, status: out.status ?? null, errText: out.errText ?? null });
    const sub = out.recoverable ? Submission.NOT_SUBMITTED : transportSubmission(out);
    if (out.status === 429) throw tagSubmission(new RateLimitError("Rate limited by Google"), sub);
    if (out.status === 401 || out.recoverable) {
      await waitForFlowReady(page).catch(() => {});
      const stillSignedIn = await getSessionToken(page).catch(() => null);
      if (!stillSignedIn) {
        throw tagSubmission(new AuthExpiredError("Flow account is signed out — open Accounts and sign in again"), sub);
      }
      throw tagSubmission(new EndpointRejectedError(
        `Google rejected the video generation request (${out.status || out.error}) while the account is still signed in`,
      ), sub);
    }
    throw tagSubmission(new Error(out.error + (out.errText ? ": " + out.errText : "")), sub);
  }

  videoDiag.httpStatus = 200;
  videoDiag.responseLength = out.text.length;

  const startParsed = parseBatchExecuteResponse(out.text, "YhhmEf");
  const { workflowId } = extractVideoStartResult(startParsed);
  if (!workflowId) {
    writeYhhmEfDiagnostic({
      stage: "post-YhhmEf",
      httpStatus: 200,
      parsed: startParsed,
      rawResponse: out.text,
    });
    // A 200 OK with no usable result can mean genuinely different things
    // (a bad request, an application-level NOT_FOUND, Google's anti-abuse
    // system, a quota hold — all confirmed live to hit this exact branch).
    // Surface whatever ErrorInfo reason Google actually sent rather than
    // hardcoding a single recognized value — PUBLIC_ERROR_UNUSUAL_ACTIVITY
    // and PUBLIC_ERROR_USER_QUOTA_REACHED are both real observed reasons on
    // this exact branch, and a reason not yet seen should still be named
    // instead of silently collapsing into a generic message.
    const reason = extractRpcErrorInfoReason(out.text, "YhhmEf");
    videoDiag.outcome = "no_workflow_id";
    videoDiag.errorInfoReason = reason;
    videoDiag.grpcCode = extractRpcErrorGrpcCode(out.text, "YhhmEf");
    const refused = noResultError(reason, "YhhmEf", { grpcCode: videoDiag.grpcCode });
    if (refused) throw refused;
    // A 200 we could not read (for example Google changed the response shape): the job may have been created.
    throw tagSubmission(new Error("Video generation did not start — no media returned"), Submission.UNKNOWN);
  }
  videoDiag.workflowId = workflowId;
  if (onAccepted) onAccepted(workflowId);   // recorded before polling, so a crash from here on resumes instead of resubmitting
  return finishVideoJob(page, workflowId, projectId, videoDiag);
}

/**
 * Poll an accepted video workflow to completion and fetch its final media (jwpduf, then as29s). Read-only: never creates
 * anything, so it is safe to repeat for the same workflow.
 */
async function finishVideoJob(page, workflowId, projectId, videoDiag) {
  videoDiag.stage = "poll";
  await pollVideoStatus(page, workflowId, projectId);
  videoDiag.stage = "final";

  // Final detail fetch — as29s carries the actual signed /video/ URL, which
  // jwpduf's own responses never do (only status + thumbnail become
  // available mid-poll). No captcha token needed (confirmed live).
  const finalReqId = nextReqId(page);
  const finalHl = currentHl(page);
  const finalOut = await safeEvaluate(
    page,
    async ({ workflowId, reqId, hl, timeoutMs }) => {
      const wiz = window.WIZ_global_data || {};
      const at = wiz.SNlM0e;
      const bl = wiz.cfb2h;
      const fsid = wiz.FdrFJe;
      if (!at || !bl || !fsid) {
        return { error: "Missing WIZ session state (at/bl/f.sid)", recoverable: true };
      }
      const url =
        "https://flow.google.com/_/AiSandboxAngularFrontend/data/batchexecute" +
        "?rpcids=as29s&bl=" + encodeURIComponent(bl) +
        "&f.sid=" + encodeURIComponent(fsid) +
        "&hl=" + encodeURIComponent(hl) + "&_reqid=" + reqId + "&rt=c";
      const args = [workflowId];
      const bodyStr =
        "f.req=" + encodeURIComponent(JSON.stringify([[["as29s", JSON.stringify(args), null, "generic"]]])) +
        "&at=" + encodeURIComponent(at);
      const ac = new AbortController();
      const tm = setTimeout(() => ac.abort(), timeoutMs);
      const rpcSentAt = Date.now();
      try {
        const resp = await fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8", "X-Same-Domain": "1" },
          body: bodyStr,
          credentials: "include",
          signal: ac.signal,
        });
        clearTimeout(tm);
        const text = await resp.text();
        const rpcRespondedAt = Date.now();
        if (!resp.ok) return { error: "HTTP " + resp.status, status: resp.status, errText: text.slice(0, 500), rpcSentAt, rpcRespondedAt };
        return { success: true, text, rpcSentAt, rpcRespondedAt };
      } catch (e) {
        clearTimeout(tm);
        return { error: e.name === "AbortError" ? "Request timed out" : e.message, isTimeout: e.name === "AbortError", rpcSentAt };
      }
    },
    { workflowId, reqId: finalReqId, hl: finalHl, timeoutMs: timing.apiRequestTimeoutMs },
  );

  videoDiag.finalRpcSentAt = finalOut?.rpcSentAt ? new Date(finalOut.rpcSentAt).toISOString() : null;
  videoDiag.finalRpcRespondedAt = finalOut?.rpcRespondedAt ? new Date(finalOut.rpcRespondedAt).toISOString() : null;

  if (!finalOut || finalOut.error) {
    videoDiag.outcome = "final_fetch_failed";
    videoDiag.finalHttpStatus = finalOut?.status ?? null;
    // Generation completed but the final detail fetch failed — surface
    // whatever the poll already knew rather than losing the result entirely.
    throw new Error(
      "Video finished generating but the final detail fetch (as29s) failed: " +
        (finalOut?.error || "no response"),
    );
  }
  videoDiag.finalHttpStatus = 200;

  const finalParsed = parseBatchExecuteResponse(finalOut.text, "as29s");
  const { mediaId, fifeUrl } = extractAs29sVideoResult(finalParsed);
  if (!mediaId) {
    const reason = extractRpcErrorInfoReason(finalOut.text, "as29s");
    videoDiag.outcome = "no_media_id";
    videoDiag.errorInfoReason = reason;
    videoDiag.grpcCode = extractRpcErrorGrpcCode(finalOut.text, "as29s");
    if (reason) throw new MissingMediaIdError(`Flow RPC rejected: ${reason}`);
    throw new MissingMediaIdError("No mediaId in video generation response");
  }
  videoDiag.outcome = "success";
  videoDiag.mediaId = mediaId;
  return { mediaId, fifeUrl };
}

/**
 * Resume a video Flow already accepted (after a poll/final-fetch failure, a stop, or a restart): poll + final fetch only.
 * Errors are tagged ACCEPTED with the workflow id, so a caller can never mistake them for "not created".
 */
export async function resumeVideo(page, workflowId, projectId, settings = {}) {
  const videoDiag = { ts: null, rpc: "resume", workflowId, stage: "poll", outcome: "unknown", ...pageLifecycleFields(page) };
  const started = Date.now();
  try {
    await waitForFlowReady(page);
    return await finishVideoJob(page, workflowId, projectId, videoDiag);
  } catch (err) {
    throw tagSubmission(err, Submission.ACCEPTED, { workflowId, stage: videoDiag.stage });
  } finally {
    videoDiag.ts = new Date().toISOString();
    videoDiag.totalElapsedMs = Date.now() - started;
    writeGenerationDiagnostic(settings, videoDiag);
  }
}

/** What kind of media the bytes are: "image", "video" or null (HTML, JSON, an error page, a truncated body). */
export function mediaKindOf(buf) {
  if (!buf || buf.length < 32) return null;
  const b = Buffer.isBuffer(buf) ? buf : Buffer.from(buf);
  if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return "image";            // PNG
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return "image";                              // JPEG
  if (b[0] === 0x47 && b[1] === 0x49 && b[2] === 0x46) return "image";                              // GIF
  if (b.slice(0, 4).toString("latin1") === "RIFF" && b.slice(8, 12).toString("latin1") === "WEBP") return "image";
  if (b.slice(4, 8).toString("latin1") === "ftyp") return "video";                                  // MP4 / MOV
  if (b[0] === 0x1a && b[1] === 0x45 && b[2] === 0xdf && b[3] === 0xa3) return "video";            // WebM / Matroska
  return null;
}

function _looksLikeMedia(buf, kind = null) {
  const got = mediaKindOf(buf);
  return got != null && (!kind || got === kind);
}

function _kindForPath(p) {
  const ext = String(p).toLowerCase().split(".").pop();
  if (["mp4", "mov", "webm", "m4v"].includes(ext)) return "video";
  if (["png", "jpg", "jpeg", "webp", "gif"].includes(ext)) return "image";
  return null;
}

/**
 * Download media into destPath. Tries direct URL (fifeUrl) first, then the
 * labs.google redirect-by-id, then an in-page authenticated fetch.
 * Retries briefly — Flow often returns a mediaId before the CDN object is ready,
 * which previously looked like "generated in browser but never downloaded".
 */
export async function downloadMedia(page, mediaId, destPath, directUrl = null, { kind = null } = {}) {
  // The bytes must be the kind the file is named for: an image poster saved as a scene's .mp4 is a broken scene.
  const wantKind = kind || _kindForPath(destPath);
  const { mkdirSync, writeFileSync, renameSync, rmSync } = await import("node:fs");
  const pathMod = await import("node:path");
  mkdirSync(pathMod.dirname(destPath), { recursive: true });
  // Write to a temp name and rename into place, so destPath only ever exists
  // as a complete file. The Python side picks up <run>/**/NNN.mp4 straight
  // off disk (e.g. after a STOP/timeout), and a direct write let it copy a
  // half-written video into the project as a READY asset.
  // Unique per call, so two downloads aimed at the same name can never write into each other's temp file.
  const partPath = `${destPath}.${process.pid}.${crypto.randomUUID().slice(0, 8)}.part`;

  const tryWrite = async (label, getter) => {
    try {
      const body = await getter();
      if (!body || body.length < 64) {
        return { ok: false, error: `${label}: empty body`, retryable: true };
      }
      if (!_looksLikeMedia(body, wantKind)) {
        if (mediaKindOf(body)) {
          return { ok: false, error: `${label}: got ${mediaKindOf(body)} bytes, expected ${wantKind}`, retryable: true };
        }
        const head = Buffer.from(body).slice(0, 80).toString("utf8").replace(/\s+/g, " ");
        const retryable =
          /not ready|pending|404|403|429|empty|json|html|<!doctype/i.test(head) ||
          head.trim().startsWith("{") ||
          head.trim().startsWith("<");
        return {
          ok: false,
          error: `${label}: not media bytes (${head.slice(0, 60)})`,
          retryable,
        };
      }
      writeFileSync(partPath, Buffer.from(body));
      renameSync(partPath, destPath);
      return { ok: true };
    } catch (e) {
      try {
        rmSync(partPath, { force: true });
      } catch {}
      const msg = String(e.message || e);
      const retryable = /HTTP 404|HTTP 403|HTTP 429|HTTP 5\d\d|timeout|ECONN|socket|not ready/i.test(msg);
      return { ok: false, error: `${label}: ${msg}`, retryable };
    }
  };

  const attemptOnce = async () => {
    const errors = [];
    let anyRetryable = false;

    if (directUrl) {
      const r = await tryWrite("directUrl", async () => {
        const resp = await page.context().request.get(directUrl, {
          maxRedirects: 10,
          timeout: timing.apiRequestTimeoutMs,
        });
        if (!resp.ok()) throw new Error(`HTTP ${resp.status()}`);
        return await resp.body();
      });
      if (r.ok) return { ok: true };
      errors.push(r.error);
      anyRetryable = anyRetryable || !!r.retryable;
    }

    // NOT updated for the labs.google -> flow.google.com migration (unlike
    // urls.flowHome/flowProject and checkAuthStatus's domain check above):
    // whether this backend path moved with the frontend, or is still served
    // from labs.google as a separate backend host, isn't confirmed. If media
    // downloads start failing after the migration, check this first — direct
    // fifeUrl (tried before this redirect fallback) may be masking it for now.
    const redirectUrl = `https://labs.google${api.mediaRedirectPath}?name=${encodeURIComponent(mediaId)}`;
    const r2 = await tryWrite("redirect", async () => {
      const resp = await page.context().request.get(redirectUrl, {
        maxRedirects: 10,
        timeout: timing.apiRequestTimeoutMs,
      });
      if (!resp.ok()) throw new Error(`HTTP ${resp.status()}`);
      const body = await resp.body();
      const asText = Buffer.from(body).slice(0, 200).toString("utf8").trim();
      if (asText.startsWith("{") || asText.startsWith("[")) {
        let parsed;
        try {
          parsed = JSON.parse(Buffer.from(body).toString("utf8"));
        } catch {
          return body;
        }
        const nested =
          parsed?.result?.data?.json?.url ||
          parsed?.result?.data?.url ||
          parsed?.url ||
          parsed?.downloadUrl ||
          null;
        if (typeof nested === "string" && nested.startsWith("http")) {
          const resp2 = await page.context().request.get(nested, {
            maxRedirects: 10,
            timeout: timing.apiRequestTimeoutMs,
          });
          if (!resp2.ok()) throw new Error(`nested HTTP ${resp2.status()}`);
          return await resp2.body();
        }
      }
      return body;
    });
    if (r2.ok) return { ok: true };
    errors.push(r2.error);
    anyRetryable = anyRetryable || !!r2.retryable;

    const r3 = await tryWrite("pageFetch", async () => {
      const buf = await safeEvaluate(page, async ({ redirectPath, id }) => {
        const r = await fetch(`${redirectPath}?name=${encodeURIComponent(id)}`, {
          credentials: "include",
        });
        if (!r.ok) throw new Error("HTTP " + r.status);
        const ab = await r.arrayBuffer();
        return Array.from(new Uint8Array(ab));
      }, { redirectPath: api.mediaRedirectPath, id: mediaId });
      return Buffer.from(buf);
    });
    if (r3.ok) return { ok: true };
    errors.push(r3.error);
    anyRetryable = anyRetryable || !!r3.retryable;

    return {
      ok: false,
      retryable: anyRetryable,
      error: errors.join(" | "),
    };
  };

  // CDN / redirect often lags behind "mediaId ready" — especially for video.
  const delays = [0, 1500, 3000, 5000, 8000, 12000, 20000];
  let lastError = "";
  for (let i = 0; i < delays.length; i++) {
    if (delays[i] > 0) await sleep(delays[i]);
    const result = await attemptOnce();
    if (result.ok) return;
    lastError = result.error || "unknown download error";
    if (!result.retryable) break;
  }

  throw new Error(
    `Flow generated media but download failed for ${mediaId}: ${lastError}`,
  );
}

/**
 * Pure decision for Accounts auth state. Kept free of Playwright so unit
 * tests can pin the Refresh-All / Sign-in false-negative cases.
 *
 * Prefer SNlM0e (required for generation). Fall back to avatar / Google
 * cookies only when the page is stable and not clearly a signed-out /about
 * marketing shell. Loading / evaluate failures are `uncertain` — callers
 * must NOT flip the row to "Not signed in".
 */
export function decideAuthStatus(signals = {}) {
  const {
    token = null,
    url = "",
    readyState = "",
    hasSignInCta = false,
    hasAvatar = false,
    hasGoogleCookies = false,
    evaluateError = null,
    pageUnreachable = false,
  } = signals;

  const onFlow =
    /flow\.google\.com/i.test(url) || /labs\.google/i.test(url);
  const onAbout = /flow\.google\.com\/about(?:[/?#]|$)/i.test(url);
  const loading =
    pageUnreachable ||
    !!evaluateError ||
    !onFlow ||
    (readyState && readyState !== "complete" && readyState !== "interactive");

  if (token) {
    return {
      authenticated: true,
      uncertain: false,
      decision: "wiz-token",
      reason: "SNlM0e present",
    };
  }
  if (loading) {
    return {
      authenticated: false,
      uncertain: true,
      decision: "unknown-loading",
      reason: evaluateError
        ? `check failed: ${evaluateError}`
        : !onFlow
          ? `not on Flow yet (${url || "empty-url"})`
          : `page not settled (readyState=${readyState || "unknown"})`,
    };
  }
  // Stable /about with a Sign-in CTA and no avatar is Google's signed-out
  // marketing shell (confirmed live against profiles that redirect there).
  if ((onAbout || hasSignInCta) && !hasAvatar) {
    return {
      authenticated: false,
      uncertain: false,
      decision: "signed-out-shell",
      reason: onAbout
        ? "stable /about without session token"
        : "stable Sign-in CTA without avatar",
    };
  }
  // Avatar alone is too easy to false-positive on marketing chrome; require
  // Google cookies too, and never trust leftover cookies on a Sign-in shell.
  if (hasAvatar && hasGoogleCookies && !hasSignInCta) {
    return {
      authenticated: true,
      uncertain: false,
      decision: "dom-avatar",
      reason: "logged-in avatar + Google cookies on a settled Flow page",
    };
  }
  if (hasGoogleCookies && !hasSignInCta && !onAbout) {
    // Cookies without a Sign-in CTA on the app shell usually means the WIZ
    // token is still hydrating — do not mark signed-out yet.
    return {
      authenticated: false,
      uncertain: true,
      decision: "unknown-cookies-only",
      reason: "Google cookies present but no WIZ token yet",
    };
  }
  return {
    authenticated: false,
    uncertain: false,
    decision: "no-signals",
    reason: "no token or signed-in avatar on a settled Flow page",
  };
}

/** Collect passive DOM / cookie signals — never navigates or clicks. */
export async function collectAuthSignals(page) {
  let url = "";
  try {
    url = page.url();
  } catch {
    return { pageUnreachable: true, url: "", evaluateError: "page.url() failed" };
  }

  let token = null;
  let tokenError = null;
  try {
    token = await getSessionToken(page);
  } catch (e) {
    tokenError = e?.message || String(e);
  }

  let dom = {
    readyState: "",
    hasSignInCta: false,
    hasAvatar: false,
  };
  let domError = null;
  try {
    dom = await safeEvaluate(page, () => {
      const readyState = document.readyState || "";
      const nodes = [
        ...document.querySelectorAll("a, button, img, [role='button']"),
      ];
      let hasSignInCta = false;
      let hasAvatar = false;
      for (const el of nodes) {
        const al = (el.getAttribute("aria-label") || "").toLowerCase();
        const t = (el.textContent || "").trim().toLowerCase();
        if (/sign[\s-]?in|log[\s-]?in/.test(al) || /sign[\s-]?in|log[\s-]?in/.test(t)) {
          hasSignInCta = true;
        }
        // Flow's signed-in header uses a "Google Account" control or a
        // single-letter circular avatar button (e.g. "Y").
        if (
          al.includes("google account") ||
          (al.includes("account") && !/sign|add|create|switch account/.test(al))
        ) {
          hasAvatar = true;
        }
        const label = (el.textContent || "").trim();
        if (
          el.tagName === "BUTTON" &&
          /^[A-Za-z]$/.test(label) &&
          !/sign|log|menu|more|help|close|discord|instagram/.test(al + t)
        ) {
          hasAvatar = true;
        }
      }
      const body = (document.body?.innerText || "").slice(0, 4000);
      if (/sign out|sign-out|manage account|\bcredits\b/i.test(body) && !hasSignInCta) {
        hasAvatar = true;
      }
      return { readyState, hasSignInCta, hasAvatar };
    });
  } catch (e) {
    domError = e?.message || String(e);
  }

  let hasGoogleCookies = false;
  try {
    const ctx = page.context?.();
    if (ctx && typeof ctx.cookies === "function") {
      const cookies = await ctx.cookies([
        "https://accounts.google.com",
        "https://www.google.com",
        "https://flow.google.com",
      ]);
      hasGoogleCookies = cookies.some((c) =>
        /^(SID|__Secure-1PSID|__Secure-3PSID|SAPISID)$/.test(c.name),
      );
    }
  } catch {
    /* cookie read is best-effort */
  }

  return {
    token: token || null,
    url,
    readyState: dom.readyState || "",
    hasSignInCta: !!dom.hasSignInCta,
    hasAvatar: !!dom.hasAvatar,
    hasGoogleCookies,
    evaluateError: tokenError || domError || null,
    pageUnreachable: false,
  };
}

/**
 * Observe auth on the current page. Callers that need the Flow home URL must
 * navigate themselves (gotoFlow) — this function never page.goto / reload, so
 * Sign-in polling cannot fight the tab into a reload loop.
 *
 * @param {import('playwright').Page} page
 * @param {{
 *   waitForTokenMs?: number,
 *   dismissOverlays?: boolean,
 *   accountLabel?: string,
 * }} [opts]
 */
export async function checkAuthStatus(page, opts = {}) {
  const waitForTokenMs = opts.waitForTokenMs ?? 12000;
  const dismissOverlays = opts.dismissOverlays === true;
  const accountLabel = opts.accountLabel || page?.__flowAccountId || "";

  try {
    if (dismissOverlays) {
      await dismissBlockingOverlays(page);
    }

    // Give a freshly opened home page time to publish SNlM0e, but do not
    // navigate. Mid-reload evaluate failures stay "not ready" inside the wait.
    let token = null;
    if (waitForTokenMs > 0) {
      token = await waitForSessionToken(page, waitForTokenMs);
    } else {
      try {
        token = await getSessionToken(page);
      } catch {
        token = null;
      }
    }

    const signals = await collectAuthSignals(page);
    if (token) signals.token = token;

    // One short settle retry when the first pass looks like "still loading".
    let decision = decideAuthStatus(signals);
    if (decision.uncertain && waitForTokenMs > 0) {
      await sleep(1500);
      const retryToken = await waitForSessionToken(page, Math.min(6000, waitForTokenMs));
      const retrySignals = await collectAuthSignals(page);
      if (retryToken) retrySignals.token = retryToken;
      Object.assign(signals, retrySignals);
      decision = decideAuthStatus(signals);
    }

    const email =
      decision.authenticated && signals.token
        ? await tryGetAccountEmail(page)
        : null;
    const url = signals.url || (() => {
      try {
        return page.url();
      } catch {
        return "";
      }
    })();

    logFlowNav(page, "auth.decision", decision.reason, {
      accountId: accountLabel,
      targetUrl: [
        `decision=${decision.decision}`,
        `authenticated=${decision.authenticated}`,
        `uncertain=${decision.uncertain}`,
        `token=${signals.token ? "yes" : "no"}`,
        `avatar=${signals.hasAvatar ? "yes" : "no"}`,
        `cookies=${signals.hasGoogleCookies ? "yes" : "no"}`,
        `signInCta=${signals.hasSignInCta ? "yes" : "no"}`,
        `readyState=${signals.readyState || "?"}`,
      ].join(" "),
    });

    return {
      authenticated: !!decision.authenticated,
      uncertain: !!decision.uncertain,
      decision: decision.decision,
      reason: decision.reason,
      email,
      url,
      hasProject: !!url.match(/project\/([a-f0-9-]+)/),
      signals: {
        hasToken: !!signals.token,
        hasAvatar: !!signals.hasAvatar,
        hasGoogleCookies: !!signals.hasGoogleCookies,
        hasSignInCta: !!signals.hasSignInCta,
        readyState: signals.readyState || "",
      },
    };
  } catch (e) {
    logFlowNav(page, "auth.decision", `check failed: ${e.message}`, {
      accountId: accountLabel,
      targetUrl: "decision=unknown-error authenticated=false uncertain=true",
    });
    return {
      authenticated: false,
      uncertain: true,
      decision: "unknown-error",
      reason: e.message,
      error: e.message,
    };
  }
}
