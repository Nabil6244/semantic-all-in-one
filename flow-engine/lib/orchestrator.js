import {
  listAccounts,
  createAccount,
  updateAccount,
  removeAccount,
  getAccount,
  getVideoLoads,
  addVideoLoad,
  markOutOfCredits,
  isOutOfCredits,
  creditRestMs,
} from "./store.js";
import {
  openAccountBrowser,
  closeAccountBrowser,
  gotoFlow,
  closeAllBrowsers,
  openBrowserCount,
  inspectAccountPage,
} from "./accounts.js";
import {
  checkAuthStatus,
  dismissBlockingOverlays,
  openOrCreateProject,
  waitForFlowReady,
  logFlowNav,
} from "./flow-api.js";
import { resetAccountLocks, runBatchSlice } from "./batch-runner.js";
import { activeAgentScenes, agentSceneKey, runAgentSlice } from "./agent-runner.js";
import { planImageJob, runAgentPool } from "./agent-pool.js";
import { withReferenceSettings } from "./flow-references.js";
import { accountIdentity } from "./profile-identity.js";
import { DOWNLOADS_ROOT } from "./paths.js";
import { agent as agentConfig, timing } from "../config.js";
import fs from "node:fs";
import { defaultLedger, generationKey, scopeOf, LedgerState } from "./generation-ledger.js";

/** @type {Set<(msg: object) => void>} */
const listeners = new Set();

let stopAll = false;
let running = false;
/** Serialize GENERATE so concurrent Retry / asset jobs never race the running flag. */
let generateChain = Promise.resolve();
/**
 * Bumped when a run starts and when one is cut off (forceEndRun). A run whose number is no longer current is stopped
 * (its shouldStop is true) and silent (its finally changes no shared state), even if a stuck step returns much later.
 */
let runSeq = 0;
/** GENERATE_DONE of the live run, so a forced end can still close it for the app. */
let liveDonePayload = null;
let stopTimer = null;
/**
 * After Stop, a run that has not ended by itself is cut off this long later.
 * 30s matches agent.stopGraceMs so finished Agent tiles can still download.
 */
export const STOP_FORCE_AFTER_MS = 30000;
/**
 * After asking a previous run to stop, wait at least this long for a cooperative
 * wind-down (Agent download grace) before considering a force-cut.
 */
export const PREVIOUS_RUN_COOPERATIVE_MS = 30000;
/**
 * A new GENERATE only force-cuts the previous run when it has shown no progress
 * for this long (slow healthy jobs keep ticking BATCH_PROGRESS / downloads).
 * Frozen tabs stop reporting activity and get cut; 20s-of-wall-clock alone was
 * cutting healthy slow Agent batches.
 */
export const PREVIOUS_RUN_STUCK_MS = 180000;
/** @deprecated use PREVIOUS_RUN_STUCK_MS — kept so older tests/imports still resolve. */
export const PREVIOUS_RUN_GRACE_MS = PREVIOUS_RUN_STUCK_MS;
const accountProgress = new Map();
/** Throttle full STATE broadcasts during high-frequency BATCH_PROGRESS. */
let lastProgressStateAt = 0;
/** Last time the live run reported real work (progress / download / status). */
let lastRunActivityAt = 0;

/** Mark that the live run is still making progress (used by endPreviousRun). */
export function noteRunActivity(at = Date.now()) {
  lastRunActivityAt = Math.max(lastRunActivityAt, Number(at) || Date.now());
}

/** Test hook. */
export function __lastRunActivityAtForTest() {
  return lastRunActivityAt;
}

/** True when preparation failed because the Google session is gone (not a transient SPA glitch). */
export function isSignedOutPrepareError(err) {
  const msg = String(err?.message || err || "");
  return /not signed in/i.test(msg);
}

/** Honest failure text after rotation — do not blame rate limit/quota when accounts were signed out. */
/**
 * A hand-back that means this account can take no more single scenes in this job: quota, a restriction, or a page without its settings
 * control (live 2026-11-02: Accounts 6 and 7 kept being given new scenes, each failing and reloading, 19 wasted tries in one job).
 */
export function exhaustsAccount(reason) {
  return reason === "quota" || reason === "restricted" || reason === "layout";
}

/**
 * Signed-in accounts outside this job's choice that can take scenes its own accounts can no longer pay for, least-used first.
 * The same rule as at the start of a run, where other accounts step in when every chosen one is empty.
 */
export function spareAccounts(all, selected, kind, loads = new Map()) {
  const chosen = new Set(selected.map((a) => a.id));
  return all.filter((a) => a.authenticated && !chosen.has(a.id) && !isOutOfCredits(a, kind))
    .sort((a, b) => (loads.get(a.id) || 0) - (loads.get(b.id) || 0));
}

export function failMessageForPending(item, selected = [], exhaustedAccounts = new Set()) {
  const reason = String(item?.reason || "");
  if (reason === "layout") {
    return "No Flow account could make this single picture (their Flow pages show no settings control). Nothing was generated; Retry it, or use Generate scenes so the agent makes it.";
  }
  if (reason === "prepare_failed" || isSignedOutPrepareError(item)) {
    return "No signed-in Flow accounts could open for this scene. Open Accounts, sign in again, then Retry.";
  }
  if (reason === "auth_expired") {
    return "Flow signed out during generation. Sign in again in Accounts, then Retry this scene.";
  }
  if (reason === "quota") {
    return "Flow credits or daily quota are used up on every signed-in account. Nothing was made for this scene. Add an account with credits (or wait for the daily refresh), then Retry.";
  }
  return "Rate limit / quota persists after account rotation — skipping";
}

/**
 * Cap simultaneous Chrome/Flow workers.
 *
 * Real-world: 1–5 accounts OK, ~10 starts hanging, 20 hangs. Never fan out to
 * every signed-in account just because the prompt count is large — queue the
 * remaining work onto the active worker pool / standby rotation instead.
 */
export function computeFlowWorkerCount(promptCount, accountCount, maxParallel) {
  const prompts = Math.max(0, Number(promptCount) || 0);
  const accounts = Math.max(0, Number(accountCount) || 0);
  const cap = Math.min(
    10,
    Math.max(1, Number(maxParallel) || timing.maxParallelAccounts || 10),
  );
  if (prompts <= 0 || accounts <= 0) return 0;
  return Math.min(accounts, prompts, cap);
}

/**
 * Results of recent agent runs, by output folder, so an app that lost its connection can ask for what it missed
 * (server.js RUN_EVENTS) instead of treating the run as failed. Only agent runs are recorded; the last few are kept.
 */
const agentRunEvents = new Map();
const AGENT_RUNS_KEPT = 4;
let recordingAgentRun = null;   // output folder of the agent run in progress

export function agentRunEventsFor(outputDir) {
  return agentRunEvents.get(String(outputDir || "")) || null;
}

function recordAgentEvent(msg) {
  if (!recordingAgentRun) return;
  const t = msg?.type;
  const terminal = t === "PROMPT_RESULT" || t === "GENERATE_DONE" || (t === "BATCH_PROGRESS" && (msg.status === "done" || msg.status === "failed"));
  if (!terminal) return;
  const list = agentRunEvents.get(recordingAgentRun);
  if (list) list.push(msg);
}

function broadcast(msg) {
  recordAgentEvent(msg);
  for (const fn of listeners) {
    try {
      fn(msg);
    } catch {}
  }
}

export function onHudMessage(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** The Google address this account's profile is signed into. The profile's own record wins over the page scan, which
 *  finds nothing on today's Flow page (only an avatar) and could pick up an unrelated address; the saved one is the last
 *  known, so a signed-out row still says which Gmail to sign back in with. */
function knownEmail(a, st = null) {
  return accountIdentity(a.id)?.email || st?.email || a.email || null;
}

/** Serialize Refresh / Sign-in per account so they cannot navigate the same tab at once. */
const accountOpTail = new Map();
/** @type {Map<string, AbortController>} */
const loginAbortByAccount = new Map();

async function withAccountOp(accountId, fn) {
  const prev = accountOpTail.get(accountId) || Promise.resolve();
  let release;
  const gate = new Promise((r) => {
    release = r;
  });
  const tail = prev.catch(() => {}).then(() => gate);
  accountOpTail.set(accountId, tail);
  await prev.catch(() => {});
  try {
    return await fn();
  } finally {
    release();
    if (accountOpTail.get(accountId) === tail) accountOpTail.delete(accountId);
  }
}

function cancelLogin(accountId, reason = "cancelled") {
  const ac = loginAbortByAccount.get(accountId);
  if (ac) {
    try {
      ac.abort(reason);
    } catch {
      /* ignore */
    }
    loginAbortByAccount.delete(accountId);
  }
}

function markSignedIn(accountId, a, st) {
  updateAccount(accountId, {
    authenticated: true,
    email: knownEmail(a, st),
    lastChecked: Date.now(),
  });
  accountProgress.set(accountId, {
    status: "idle",
    message: "Signed in",
  });
  pushState();
  return getAccount(accountId);
}

function logAuth(accountId, label, st) {
  const sig = st?.signals || {};
  console.error(
    `[FLOW AUTH] account=${label || accountId} decision=${st?.decision || "?"} ` +
      `authenticated=${!!st?.authenticated} uncertain=${!!st?.uncertain} ` +
      `reason=${st?.reason || st?.error || ""} ` +
      `signals[token=${sig.hasToken ? "y" : "n"} avatar=${sig.hasAvatar ? "y" : "n"} ` +
      `cookies=${sig.hasGoogleCookies ? "y" : "n"} signInCta=${sig.hasSignInCta ? "y" : "n"} ` +
      `ready=${sig.readyState || "?"}] url=${st?.url || ""}`,
  );
}

function accountPublic(a) {
  const prog = accountProgress.get(a.id) || {
    status: "idle",
    message: "",
    completed: 0,
    failed: 0,
    total: 0,
  };
  return {
    id: a.id,
    label: a.label,
    email: knownEmail(a),
    authenticated: !!a.authenticated,
    lastChecked: a.lastChecked || 0,
    progress: prog,
  };
}

export function getState() {
  return {
    type: "STATE",
    accounts: listAccounts().map(accountPublic),
    running,
    downloadsRoot: DOWNLOADS_ROOT,
    generateError: null,
  };
}

export function pushState(extra = {}) {
  broadcast({ ...getState(), ...extra });
}

export async function addAccount(label) {
  const a = createAccount(label);
  accountProgress.set(a.id, { status: "idle", message: "Added — sign in next" });
  pushState();
  return a;
}

/**
 * Open a real Chrome window for this account so the user can sign in once.
 * Navigates at most once (gotoFlow), then only observes the page until the
 * session is confirmed, the attempt is cancelled, or the timeout hits.
 */
export async function loginAccount(accountId, { timeoutMs = 10 * 60 * 1000 } = {}) {
  const a = getAccount(accountId);
  if (!a) throw new Error("Unknown account");

  cancelLogin(accountId, "restart");
  const ac = new AbortController();
  loginAbortByAccount.set(accountId, ac);

  return withAccountOp(accountId, async () => {
    accountProgress.set(accountId, {
      status: "login",
      message: "Browser opened — sign in to Google Flow…",
    });
    pushState();

    try {
      const { page } = await openAccountBrowser(accountId, { headed: true });
      // Single navigation for the whole attempt. After this, checks are passive.
      await gotoFlow(page);
      logFlowNav(page, "login.open", "opened Flow once; observing passively", {
        accountId,
      });

      const deadline = Date.now() + timeoutMs;
      let delay = 1200;
      while (Date.now() < deadline) {
        if (stopAll || ac.signal.aborted) break;

        // Passive: no goto/reload, no overlay clicking that can re-trigger nav.
        const st = await checkAuthStatus(page, {
          waitForTokenMs: 4000,
          dismissOverlays: false,
          accountLabel: a.label || accountId,
        });
        logAuth(accountId, a.label, st);

        if (st.authenticated) {
          loginAbortByAccount.delete(accountId);
          return markSignedIn(accountId, a, st);
        }

        accountProgress.set(accountId, {
          status: "login",
          message: st.uncertain
            ? "Waiting for Google sign-in… (page still settling)"
            : "Waiting for Google sign-in…",
        });
        pushState();

        await new Promise((r) => {
          const t = setTimeout(r, delay);
          const onAbort = () => {
            clearTimeout(t);
            r();
          };
          if (ac.signal.aborted) {
            onAbort();
            return;
          }
          ac.signal.addEventListener("abort", onAbort, { once: true });
        });
        delay = Math.min(Math.round(delay * 1.35), 4000);
      }

      if (ac.signal.aborted && !stopAll) {
        accountProgress.set(accountId, {
          status: "idle",
          message: "Sign-in cancelled",
        });
        pushState();
        return getAccount(accountId);
      }

      accountProgress.set(accountId, {
        status: "error",
        message: "Sign-in timed out — click Sign in again",
      });
      pushState();
      throw new Error("Sign-in timed out");
    } finally {
      if (loginAbortByAccount.get(accountId) === ac) {
        loginAbortByAccount.delete(accountId);
      }
    }
  });
}

export async function refreshAccount(accountId) {
  const a = getAccount(accountId);
  if (!a) throw new Error("Unknown account");

  // A Refresh must not race Sign-in's observer on the same tab.
  cancelLogin(accountId, "refresh");

  return withAccountOp(accountId, async () => {
    accountProgress.set(accountId, { status: "checking", message: "Checking…" });
    pushState();

    const prevAuthed = !!a.authenticated;
    try {
      const { page } = await openAccountBrowser(accountId, { headed: true });
      await gotoFlow(page);

      let st = null;
      const attempts = 3;
      for (let i = 0; i < attempts; i++) {
        st = await checkAuthStatus(page, {
          waitForTokenMs: i === 0 ? 10000 : 6000,
          dismissOverlays: i === 0,
          accountLabel: a.label || accountId,
        });
        logAuth(accountId, a.label, st);
        if (st.authenticated || (!st.uncertain && !st.authenticated)) break;
        accountProgress.set(accountId, {
          status: "checking",
          message: `Checking… (retry ${i + 1}/${attempts})`,
        });
        pushState();
        await new Promise((r) => setTimeout(r, 1000 * (i + 1)));
      }

      if (st?.uncertain) {
        // Keep the previous auth bit — a flaky load is not a sign-out.
        updateAccount(accountId, {
          email: knownEmail(a, st),
          lastChecked: Date.now(),
        });
        accountProgress.set(accountId, {
          status: prevAuthed ? "idle" : "error",
          message: prevAuthed
            ? "Check inconclusive — left as signed in"
            : "Check inconclusive — try Sign in",
        });
      } else if (st?.authenticated) {
        markSignedIn(accountId, a, st);
        accountProgress.set(accountId, { status: "idle", message: "OK" });
      } else {
        updateAccount(accountId, {
          authenticated: false,
          email: knownEmail(a, st),
          lastChecked: Date.now(),
        });
        accountProgress.set(accountId, {
          status: "error",
          message: "Not signed in — click Sign in",
        });
      }
    } catch (e) {
      // Failures are unknown, never a forced sign-out.
      updateAccount(accountId, { lastChecked: Date.now() });
      accountProgress.set(accountId, {
        status: "error",
        message: `Check failed — ${e.message}`,
      });
      console.error(
        `[FLOW AUTH] account=${a.label || accountId} decision=refresh-error ` +
          `authenticated=${prevAuthed} uncertain=true reason=${e.message}`,
      );
    }
    pushState();
  });
}

export async function refreshAll() {
  for (const a of listAccounts()) {
    await refreshAccount(a.id);
  }
}

export async function renameAccount(accountId, label) {
  updateAccount(accountId, { label: String(label || "").trim() || "Account" });
  pushState();
}

export async function deleteAccount(accountId) {
  await closeAccountBrowser(accountId);
  // Leave profile dir on disk so re-add can reuse cookies if same id — but we
  // remove the registry entry. Optionally wipe profile:
  try {
    const { profileDir } = await import("./paths.js");
    fs.rmSync(profileDir(accountId), { recursive: true, force: true });
  } catch {}
  removeAccount(accountId);
  accountProgress.delete(accountId);
  pushState();
}

/**
 * Warm each account: open browser, ensure auth, create a fresh project.
 * Called automatically at the start of Generate.
 */
async function prepareAccount(accountId, label) {
  accountProgress.set(accountId, {
    status: "preparing",
    message: "Opening browser + creating project…",
    completed: 0,
    failed: 0,
    total: 0,
  });
  pushState();

  const { page } = await openAccountBrowser(accountId, { headed: true });
  await gotoFlow(page);
  await dismissBlockingOverlays(page);
  let st = await checkAuthStatus(page, {
    waitForTokenMs: 12000,
    dismissOverlays: false,
    accountLabel: label,
  });
  logAuth(accountId, label, st);
  if (!st.authenticated) {
    await dismissBlockingOverlays(page);
    await new Promise((r) => setTimeout(r, 800));
    st = await checkAuthStatus(page, {
      waitForTokenMs: 8000,
      dismissOverlays: false,
      accountLabel: label,
    });
    logAuth(accountId, label, st);
  }
  // Generation needs a real WIZ token — avatar-only is not enough here.
  if (!st.authenticated || !st.signals?.hasToken) {
    // Only flip the registry to signed-out when the check was conclusive.
    if (!st.uncertain) {
      updateAccount(accountId, { authenticated: false, lastChecked: Date.now() });
    } else {
      updateAccount(accountId, { lastChecked: Date.now() });
    }
    try {
      await closeAccountBrowser(accountId);
    } catch {}
    accountProgress.set(accountId, {
      status: "error",
      message: st.uncertain
        ? "Could not confirm sign-in — open Accounts and try Sign in"
        : "Signed out — open Accounts and sign in again",
    });
    pushState();
    throw new Error(`Account "${label}" is not signed in`);
  }
  updateAccount(accountId, {
    authenticated: true,
    email: knownEmail(getAccount(accountId) || { id: accountId }, st),   // st.email alone was null and wiped the saved address
    lastChecked: Date.now(),
  });

  const projectId = await openOrCreateProject(page);
  await waitForFlowReady(page);
  accountProgress.set(accountId, {
    status: "ready",
    message: `Project ${projectId.slice(0, 8)}…`,
    projectId,
  });
  pushState();
  return page;
}

/**
 * Order accounts so the LEAST cumulatively-loaded gets the biggest slice.
 *
 * splitPrompts() hands its `rem` extra prompts to the FIRST slices, and
 * slices[i] belongs to workers[i]. Ordering workers by ascending cumulative
 * VIDEO load therefore routes those extras to the accounts that have run the
 * fewest video jobs so far — without touching splitPrompts or its <=1
 * per-batch invariant, which still holds for any ordering.
 *
 * VIDEO only: IMAGE is free, so image batches keep their existing order.
 * Ties break on the account's original position, so the result is
 * deterministic rather than dependent on Map/sort instability.
 */
export function orderWorkersByVideoLoad(workers, isVideo, loadsOverride) {
  if (!isVideo || workers.length < 2) return workers;
  let loads = loadsOverride;
  if (!loads) {
    try {
      loads = getVideoLoads();
    } catch {
      return workers;             // fairness is best-effort, never fatal
    }
  }
  return workers
    .map((a, i) => ({ a, i, load: loads.get(a.id) || 0 }))
    .sort((x, y) => x.load - y.load || x.i - y.i)
    .map((e) => e.a);
}

export function splitPrompts(prompts, n, keys = null) {
  const slices = Array.from({ length: n }, () => ({
    prompts: [],
    indices: [],
    keys: [],
  }));
  if (n === 0) return slices;
  const base = Math.floor(prompts.length / n);
  let rem = prompts.length % n;
  let offset = 0;
  for (let i = 0; i < n; i++) {
    const size = base + (rem > 0 ? 1 : 0);
    if (rem > 0) rem--;
    for (let j = 0; j < size; j++) {
      slices[i].prompts.push(prompts[offset]);
      slices[i].indices.push(offset);
      slices[i].keys.push(keys ? keys[offset] ?? null : null);
      offset++;
    }
  }
  return slices;
}

/**
 * Queue GENERATE calls. A leftover Node process after app relaunch used to keep
 * `running === true` forever (STOP only sets stopAll); Retry then threw
 * "A batch is already running" for every scene. Soft-stop nudges an active
 * batch; force-reset clears a stuck flag so the next job can start.
 */
export function generate(opts) {
  // Never chained blindly: a previous run stuck on a step that never returns used to hold every later GENERATE forever.
  const run = endPreviousRun(generateChain).then(() => runGenerate(opts));
  // Keep the chain alive after failures so later jobs still run.
  generateChain = run.catch(() => {});
  return run;
}

/**
 * Prompts whose generation Flow already accepted on a specific account (ledger state ACCEPTED / MEDIA_ID_KNOWN /
 * DOWNLOAD_FAILED) can only be resumed from that account. Move each into its owner's slice when the owner is a worker,
 * or add the owner as a worker when it is a signed-in standby. Returns the (possibly extended) worker list and slices.
 */
export function routeToOwners(workers, slices, selected, ownerOf) {
  const outWorkers = [...workers];
  const outSlices = slices.map((sl) => ({ prompts: [...sl.prompts], indices: [...sl.indices], keys: [...(sl.keys || [])] }));
  for (let w = 0; w < outSlices.length; w++) {
    for (let j = outSlices[w].indices.length - 1; j >= 0; j--) {
      const owner = ownerOf(outSlices[w].indices[j]);
      if (!owner || owner === outWorkers[w].id) continue;
      let target = outWorkers.findIndex((a) => a.id === owner);
      if (target < 0) {
        const standby = selected.find((a) => a.id === owner);
        if (!standby) continue;             // owner not available: the batch runner reports it, never resubmits
        outWorkers.push(standby);
        outSlices.push({ prompts: [], indices: [], keys: [] });
        target = outWorkers.length - 1;
      }
      for (const field of ["prompts", "indices", "keys"]) {
        const [v] = outSlices[w][field].splice(j, 1);
        outSlices[target][field].push(v);
      }
    }
  }
  return { workers: outWorkers, slices: outSlices };
}

const delay = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * Wait for the previous run; ask it to stop. Give it a short cooperative window,
 * then force-cut only if it has shown no progress for `stuckMs` (default 3 min).
 * A slow but healthy job keeps reporting activity and is never cut for wall-clock alone.
 * `stuckMs` may be a small number in tests (cooperative wait shrinks to match).
 */
export async function endPreviousRun(previous, stuckMs = PREVIOUS_RUN_STUCK_MS, deps = {}) {
  const stuck = Math.max(1, Number(stuckMs) || PREVIOUS_RUN_STUCK_MS);
  const cooperativeMs = Math.min(PREVIOUS_RUN_COOPERATIVE_MS, stuck);
  let ended = false;
  const done = previous.then(() => { ended = true; }, () => { ended = true; });
  await Promise.race([done, delay(0)]);
  if (ended) return false;
  stopAll = true;
  await Promise.race([done, delay(cooperativeMs)]);
  if (ended) return false;
  while (!ended) {
    const idleFor = Date.now() - (lastRunActivityAt || 0);
    if (idleFor >= stuck) {
      await forceEndRun("a new Generate was started and the previous run looked stuck (no progress)", deps);
      return true;
    }
    await Promise.race([done, delay(Math.min(500, stuck))]);
  }
  return false;
}

/**
 * Cut off the live run without waiting for it. Its Flow tabs are closed (a page call stuck on a frozen tab fails at
 * once), the account chains it holds are dropped, its agent scenes are released for Retry (marked "may have been made",
 * never sent again automatically), and the app gets GENERATE_DONE so nothing waits on it.
 */
export async function forceEndRun(reason, deps = {}) {
  const close = deps.closeAllBrowsers || closeAllBrowsers;
  clearTimeout(stopTimer);
  stopTimer = null;
  const wasRunning = running;
  runSeq++;
  stopAll = true;
  running = false;
  console.warn(`[flow] Run cut off: ${reason}`);
  try {
    await Promise.race([close(), delay(15000)]);
  } catch {}
  resetAccountLocks();
  if (activeAgentScenes.size) {
    try {
      const ledger = deps.ledger || (await defaultLedger());
      for (const key of activeAgentScenes.keys()) {
        if (ledger.get(key)?.state === LedgerState.SUBMITTING) {
          ledger.put(key, { state: LedgerState.SUBMITTED_UNKNOWN, error: `run cut off: ${reason}` });
        }
      }
    } catch {}
    activeAgentScenes.clear();
  }
  for (const [id, p] of accountProgress.entries()) {
    if (!id.startsWith("__") && ["running", "checking", "waiting"].includes(p?.status)) {
      accountProgress.set(id, { ...p, status: "idle", message: "Stopped" });
    }
  }
  pushState({ generateError: wasRunning ? `Stopped: ${reason}.` : null });
  if (wasRunning) broadcast({ ...(liveDonePayload || { type: "GENERATE_DONE" }), forced: true });
  liveDonePayload = null;
  return wasRunning;
}

/** Test hook: put the engine in the "a run is live" state without opening Flow. Returns that run's stop check. */
export function __startFakeRunForTest(donePayload = { type: "GENERATE_DONE", outputDir: null }) {
  stopAll = false;
  running = true;
  const mySeq = ++runSeq;
  liveDonePayload = donePayload;
  noteRunActivity();
  return { stopped: () => stopAll || mySeq !== runSeq, isCurrent: () => mySeq === runSeq };
}

/** Test hook: subscribe to broadcasts. */
export function __onBroadcastForTest(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

async function runGenerate({ prompts, settings, accountIds, promptKeys = null }) {
  // Wait for a live batch; if the flag is stuck with no work, force-clear it.
  const waitDeadline = Date.now() + 15_000;
  while (running) {
    stopAll = true;
    if (Date.now() >= waitDeadline) {
      running = false;
      break;
    }
    await new Promise((r) => setTimeout(r, 250));
  }

  const all = listAccounts();
  const signedIn = (accountIds?.length
    ? all.filter((a) => accountIds.includes(a.id))
    : all
  ).filter((a) => a.authenticated);
  // An account that ran out of credits in an earlier run is skipped (store.markOutOfCredits) while any other has some left.
  const runKind = String(settings?.mediaKind || "").toLowerCase() === "video" ? "video" : "image";
  const withCredits = signedIn.filter((a) => !isOutOfCredits(a, runKind));
  // Every account asked for is empty: other signed-in accounts that still have credits take the job, instead of the empty
  // ones being tried again one after another (owner 2026-12-17: "sends to an account with no credits, then another, both retry").
  const others = withCredits.length || !accountIds?.length ? []
    : all.filter((a) => a.authenticated && !accountIds.includes(a.id) && !isOutOfCredits(a, runKind));
  const selected = withCredits.length ? withCredits : others.length ? others : signedIn;
  if (withCredits.length < signedIn.length) {
    const skipped = signedIn.filter((a) => isOutOfCredits(a, runKind)).map((a) => a.label).join(", ");
    broadcast({ type: "status", message: withCredits.length
      ? `Skipping ${skipped}: out of Flow credits earlier today`
      : others.length ? `${skipped} ran out of Flow credits earlier; using ${others.map((a) => a.label).join(", ")} instead`
        : `Every account ran out of Flow credits earlier; trying them again` });
  }

  const donePayload = { type: "GENERATE_DONE", outputDir: settings?.outputDir || null };

  if (!selected.length) {
    pushState({
      generateError:
        "No signed-in accounts. Add accounts and complete Sign in first.",
    });
    broadcast(donePayload);
    return;
  }
  if (!prompts?.length) {
    pushState({ generateError: "Paste at least one prompt." });
    broadcast(donePayload);
    return;
  }

  stopAll = false;
  running = true;
  const mySeq = ++runSeq;
  liveDonePayload = donePayload;
  noteRunActivity();
  /** This run should stop: Stop was pressed, or it was cut off (a newer run may have cleared stopAll since). */
  const stopped = () => stopAll || mySeq !== runSeq;
  // One id per run: the ledger uses it to tell "the user was told in an earlier run and asked again" from "this run".
  settings = { ...settings, _runId: `run-${Date.now()}-${Math.random().toString(36).slice(2, 8)}` };
  // Reference images (a phone render, a character sheet): validated here, so a bad path stops the run before anything is sent, and the
  // run goes the UI agent route, the only one that can attach them (even for a single scene).
  settings = withReferenceSettings(settings);

  const agentRequested = String(settings?.generationMode || "").toLowerCase() === "agent" && String(settings?.mediaKind || "").toLowerCase() !== "video";
  // Scenes still inside an agent request that has not returned: a second request (Retry, a rerun, either path) could make
  // the same image twice, so they are held back and told why. Checked for every image job.
  const busyIndices = new Set();
  let poolItems = [];
  let agentPool = false;
  if (String(settings?.mediaKind || "").toLowerCase() !== "video" && (agentRequested || activeAgentScenes.size)) {
    const plan = planImageJob({ prompts, promptKeys, settings, ledger: await defaultLedger(), active: activeAgentScenes, keyOf: agentSceneKey, agentRequested,
      minScenes: settings.referenceKey ? 1 : agentConfig.minScenes });
    for (const { index, prompt, by } of plan.busy) {
      busyIndices.add(index);
      broadcast({ type: "PROMPT_RESULT", index, prompt, status: "failed", needsAction: true,
        error: `Still being made by the Flow agent on ${by.accountLabel || "another account"} — nothing was sent again. It appears when that request finishes.`,
        message: `Still being made by the Flow agent on ${by.accountLabel || "another account"} — nothing was sent again.` });
    }
    poolItems = plan.poolItems;
    // Agent mode for jobs of agent.minScenes or more NEW images (download-only and saved scenes do not count); smaller jobs
    // take the standard path exactly as with agent mode off.
    agentPool = plan.agentPool;
  }
  // Bounded Chrome fan-out — never open every signed-in account at once.
  // Unused authenticated accounts remain on standby for rate-limit rotation.
  const workerCount = computeFlowWorkerCount(
    prompts.length,
    selected.length,
    timing.maxParallelAccounts,
  );
  // Only VIDEO consumes Flow credits; IMAGE is free and keeps existing order.
  const isVideoBatch = String(settings?.mediaKind || "").toLowerCase() === "video";
  // Order BEFORE truncating: slicing first would pick the first `workerCount`
  // accounts by list order, so a low-load account further down the list could
  // never be reached whenever prompts.length < selected.length (the common
  // retry case). For IMAGE the ordering is a no-op, so this stays exactly
  // `selected.slice(0, workerCount)` as before.
  const workers = orderWorkersByVideoLoad(selected, isVideoBatch).slice(0, workerCount);
  for (const a of selected) {
    const used = workers.some((w) => w.id === a.id);
    accountProgress.set(a.id, {
      status: "idle",
      message: used ? "Starting…" : "Standby (rate-limit rotation)",
      completed: 0,
      failed: 0,
      total: 0,
    });
  }
  pushState({ generateError: null });

  /** @type {Map<number, Set<string>>} */
  const triedByIndex = new Map();
  /** Accounts that hit hard quota and should not receive more work this run. */
  const exhaustedAccounts = new Set();
  /** An account ran out of credits during this run: its scenes may go to signed-in accounts outside the job's choice. */
  let ranOutOfCredits = false;
  const total = prompts.length;
  let caught = null;

  const markTried = (index, accountId) => {
    if (!triedByIndex.has(index)) triedByIndex.set(index, new Set());
    triedByIndex.get(index).add(accountId);
  };

  const remainingAccountsFor = (index) =>
    selected.filter(
      (a) => !exhaustedAccounts.has(a.id) && !(triedByIndex.get(index) || new Set()).has(a.id),
    );

  /**
   * Get a ready page for this account, retrying transient preparation failures.
   *
   * A single throw here used to condemn the account's ENTIRE slice: runPass
   * catches it once, reassigns every prompt as "prepare_failed" and marks the
   * account exhausted. On a 100+ scene project all workers start navigating at
   * the same moment, so a transient "Execution context was destroyed" during
   * that first navigation failed hundreds of scenes instantly — which is what
   * a whole run of images falling back to stock actually was.
   *
   * Preparation is cheap and generates nothing, so retrying it costs no Flow
   * credit; only a genuinely broken account reaches the throw now.
   */
  async function ensurePrepared(account, attempts = 3) {
    const { getPage } = await import("./accounts.js");
    let lastErr;
    for (let attempt = 1; attempt <= attempts; attempt++) {
      try {
        let page = getPage(account.id);
        if (!page || page.isClosed()) {
          await prepareAccount(account.id, account.label);
          page = getPage(account.id);
        } else {
          // Reused Chrome window — ensure we're on a live project, not mid-navigation.
          await openOrCreateProject(page);
          await waitForFlowReady(page);
        }
        if (!page) throw new Error("Browser closed for " + account.label);
        return page;
      } catch (e) {
        lastErr = e;
        // Signed-out is permanent for this run: do not sleep/retry on the same
        // dead /about tab (that used to consume the whole 180s idle budget).
        if (isSignedOutPrepareError(e)) {
          updateAccount(account.id, { authenticated: false, lastChecked: Date.now() });
          try {
            await closeAccountBrowser(account.id);
          } catch {}
          accountProgress.set(account.id, {
            status: "error",
            message: "Signed out — open Accounts and sign in again",
          });
          pushState();
          break;
        }
        if (stopped() || attempt >= attempts) break;
        accountProgress.set(account.id, {
          status: "checking",
          message: `Preparing… (attempt ${attempt + 1}/${attempts})`,
        });
        pushState();
        // Let the SPA finish whatever navigation broke the last attempt.
        // This 3000*attempt sleep is a known ~3–4s delayed re-entry point —
        // log it so a visible refresh after that delay is attributable.
        const backoffMs = 3000 * attempt;
        logFlowNav(getPage(account.id), "ensurePrepared.retry", String(e?.message || e), {
          accountId: account.id,
          targetUrl: `backoffMs=${backoffMs} nextAttempt=${attempt + 1}/${attempts}`,
        });
        await new Promise((r) => setTimeout(r, backoffMs));
      }
    }
    throw lastErr || new Error("Could not prepare " + account.label);
  }

  /**
   * Run prompt slices on the given accounts in parallel.
   * Returns items that need another account (rate limit / quota handoff).
   */
  async function runPass(passWorkers, slices) {
    /** @type {{ index: number, prompt: string, reason?: string, fromAccountId: string }[]} */
    const reassign = [];

    await Promise.all(
      passWorkers.map(async (a, i) => {
        const slice = slices[i];
        if (!slice?.prompts?.length) {
          accountProgress.set(a.id, {
            status: "idle",
            message: "No prompts assigned",
            completed: 0,
            failed: 0,
            total: 0,
          });
          pushState();
          return;
        }

        for (const idx of slice.indices) markTried(idx, a.id);

        let page;
        try {
          page = await ensurePrepared(a);
        } catch (e) {
          accountProgress.set(a.id, { status: "error", message: e.message });
          pushState();
          for (let j = 0; j < slice.prompts.length; j++) {
            reassign.push({
              index: slice.indices[j],
              prompt: slice.prompts[j],
              promptKey: slice.keys?.[j] ?? null,
              reason: "prepare_failed",
              fromAccountId: a.id,
            });
          }
          exhaustedAccounts.add(a.id);
          return;
        }

        accountProgress.set(a.id, {
          status: "running",
          message: `0 / ${slice.prompts.length}`,
          completed: 0,
          failed: 0,
          total: slice.prompts.length,
        });
        pushState();

        let sliceVideoJobs = 0;
        const result = await runBatchSlice({
          page,
          prompts: slice.prompts,
          promptIndices: slice.indices,
          promptKeys: slice.keys,
          totalAbsolute: total,
          settings: { ...settings, folder: a.label },
          // label + short id: two accounts whose labels read alike never share a folder
          folderLabel: `${a.label}-${String(a.id).slice(0, 6)}`,
          accountId: a.id,
          accountLabel: a.label,
          workerIndex: i,
          shouldStop: stopped,
          onProgress: (evt) => {
            const cur = accountProgress.get(a.id) || {};
            if (evt.type === "BATCH_PROGRESS") {
              accountProgress.set(a.id, {
                ...cur,
                status: evt.status === "failed" ? "running" : evt.status || "running",
                message: evt.message || cur.message,
                completed: evt.completed ?? cur.completed,
                failed: evt.failed ?? cur.failed,
                total: slice.prompts.length,
                index: evt.index,
              });
              broadcast({
                type: "BATCH_PROGRESS",
                accountId: a.id,
                label: a.label,
                ...evt,
              });
            } else if (evt.type === "BATCH_DONE") {
              accountProgress.set(a.id, {
                status: "done",
                message: `Done · ${evt.completed} ok · ${evt.failed} fail`,
                completed: evt.completed,
                failed: evt.failed,
                total: slice.prompts.length,
                folder: evt.folder,
              });
            } else if (evt.type === "PROMPT_RESULT") {
              // Count only jobs this account actually SPENT a credit on.
              // A "rate_limited" result with reassign:true never ran here —
              // it is handed to another account — so counting it would
              // penalize an account for work it did not do.
              if (isVideoBatch && evt.submitted) {
                sliceVideoJobs += 1;
              }
              broadcast({
                type: "PROMPT_RESULT",
                accountId: a.id,
                label: a.label,
                ...evt,
              });
            } else if (evt.type === "status") {
              accountProgress.set(a.id, {
                ...cur,
                message: evt.message || cur.message,
              });
            }
            // Always forward BATCH_PROGRESS / PROMPT_RESULT; throttle full STATE
            // snapshots so N Chrome workers cannot flood the UI websocket.
            const now = Date.now();
            const throttle = Number(timing.progressStateThrottleMs) || 250;
            const important =
              evt.type === "BATCH_DONE" ||
              evt.type === "PROMPT_RESULT" ||
              evt.status === "failed" ||
              evt.status === "done";
            noteRunActivity(now);
            if (important || now - lastProgressStateAt >= throttle) {
              lastProgressStateAt = now;
              pushState();
            }
          },
        });

        if (result?.authExpired) {
          // Leaving the account flagged authenticated meant every later batch
          // picked it again and failed the same way, with a raw Google 401 as
          // the only clue. Mark it signed out so the UI can say so and the
          // scheduler stops choosing it.
          updateAccount(a.id, { authenticated: false, lastChecked: Date.now() });
          exhaustedAccounts.add(a.id);
          accountProgress.set(a.id, {
            status: "error",
            message: "Signed out — click Sign in for this account",
          });
          pushState();
        }

        // Flush this slice's consumed VIDEO jobs once, so a 50-clip slice is
        // one small JSON write rather than 50. Best-effort: fairness must
        // never break a batch that otherwise succeeded.
        if (isVideoBatch && sliceVideoJobs > 0) {
          try {
            addVideoLoad(a.id, sliceVideoJobs);
          } catch {}
        }

        let benched = false;
        for (const item of result?.reassign || []) {
          if (exhaustsAccount(item.reason)) exhaustedAccounts.add(a.id);
          if (item.reason === "quota" && !benched) {
            benched = true;
            ranOutOfCredits = true;
            try { markOutOfCredits(a.id, isVideoBatch ? "video" : "image", creditRestMs(result?.creditsBackAt)); } catch {}
          }
          reassign.push({ ...item, fromAccountId: a.id });
        }
      }),
    );

    return reassign;
  }

  /** An agent job through the worker pool (agent-pool.js): every healthy selected account, one request each at a time. */
  async function runAgentJob() {
    const outKey = String(settings?.outputDir || "");
    agentRunEvents.set(outKey, []);
    while (agentRunEvents.size > AGENT_RUNS_KEPT) agentRunEvents.delete(agentRunEvents.keys().next().value);
    recordingAgentRun = outKey;
    const poolAccounts = selected.slice(0, Math.max(1, timing.maxParallelAccounts));
    for (const a of poolAccounts) {
      accountProgress.set(a.id, { status: "idle", message: "Agent: waiting for a batch", completed: 0, failed: 0, total: 0 });
    }
    pushState();
    const forward = (a) => (evt) => {
      const cur = accountProgress.get(a.id) || {};
      if (evt.type === "BATCH_PROGRESS") {
        accountProgress.set(a.id, { ...cur, status: evt.status === "failed" ? "running" : evt.status || "running",
          message: evt.message || cur.message, completed: (cur.completed || 0) + (evt.status === "done" ? 1 : 0),
          failed: (cur.failed || 0) + (evt.status === "failed" ? 1 : 0), index: evt.index });
        broadcast({ type: "BATCH_PROGRESS", accountId: a.id, label: a.label, ...evt });
      } else if (evt.type === "PROMPT_RESULT") {
        broadcast({ type: "PROMPT_RESULT", accountId: a.id, label: a.label, ...evt });
      } else if (evt.type === "status") {
        accountProgress.set(a.id, { ...cur, message: evt.message || cur.message });
      }
      const now = Date.now();
      noteRunActivity(now);
      const important = evt.type === "PROMPT_RESULT" || evt.status === "failed" || evt.status === "done";
      if (important || now - lastProgressStateAt >= (Number(timing.progressStateThrottleMs) || 250)) {
        lastProgressStateAt = now;
        pushState();
      }
    };
    const sliceArgs = (a, page, items, extra = {}) => {
      // A Retry's permission is not carried to a batch handed on after an account broke mid-request.
      const noConfirm = new Set(items.filter((it) => it.noConfirm && it.promptKey != null).map((it) => String(it.promptKey)));
      const confirmResubmitKeys = (settings.confirmResubmitKeys || []).filter((k) => !noConfirm.has(String(k)));
      return {
        page, prompts: items.map((it) => it.prompt), promptIndices: items.map((it) => it.index), promptKeys: items.map((it) => it.promptKey),
        totalAbsolute: total, settings: { ...settings, folder: a.label, confirmResubmitKeys, ...extra },
        folderLabel: `${a.label}-${String(a.id).slice(0, 6)}`, accountId: a.id, accountLabel: a.label, workerIndex: 0,
        shouldStop: stopped, onProgress: forward(a),
      };
    };
    {
      const res = await runAgentPool({
        items: poolItems,
        accounts: poolAccounts,
        isStopped: stopped,
        prepare: (a) => ensurePrepared(a),
        runSlice: ({ account, page, items }) => runAgentSlice({ ...sliceArgs(account, page, items, { agentMinScenes: 0 }), deferFallback: true }),
        runStandard: ({ account, page, items }) => runBatchSlice(sliceArgs(account, page, items)),
        onAccountState: (a, status, message) => {
          if (message === "Signed out") updateAccount(a.id, { authenticated: false, lastChecked: Date.now() });
          accountProgress.set(a.id, { ...(accountProgress.get(a.id) || {}), status: status === "cooldown" ? "waiting" : status, message });
          pushState();
        },
        batchGapMs: Number(settings.agentBatchGapMs ?? agentConfig.batchGapMs),
        ui: settings.agentViaUi !== false,
        maxChars: settings.agentViaUi !== false ? agentConfig.uiMaxMessageChars : agentConfig.maxMessageChars,
      });
      for (const { item, reason } of res.unrun) {
        emitFinalFail(item.index, item.prompt, reason === "stopped"
          ? "Stopped before it was sent to Flow — nothing was generated."
          : reason === "layout"
            ? "Flow's page could not make this picture (no settings control, and its agent made none) — nothing was generated. Use Retry."
            : "No healthy Flow account was left for this scene — nothing was generated. Use Retry.");
      }
      broadcast({ type: "status", message: `Agent job: ${res.batchesRun} request(s) on ${res.accountsUsed.size} account(s), up to ${res.maxConcurrent} at once` });
      return res.batchesRun;
    }
  }

  function emitFinalFail(index, prompt, message) {
    broadcast({
      type: "PROMPT_RESULT",
      index,
      prompt,
      status: "failed",
      error: message,
      message,
    });
    broadcast({
      type: "BATCH_PROGRESS",
      index,
      total,
      status: "failed",
      message,
    });
  }

  try {
    // Prepare once inside runPass (per worker). A previous redundant
    // Promise.all(ensurePrepared) here + ensurePrepared again in runPass
    // double-initialized every account: openOrCreateProject / waitForFlowReady
    // ran twice before the first generation, which could surface as a second
    // navigation shortly after the page appeared ready.
    // Jobs Flow already accepted go back to the account that owns them (only it can poll and download them).
    const ledger = await defaultLedger();
    const scope = scopeOf(settings?.outputDir);
    const mediaKind = isVideoBatch ? "video" : "image";
    const ownerOf = (index) => {
      const p = prompts[index];
      const pk = promptKeys?.[index];
      const key = generationKey({ mediaKind, prompt: pk != null ? `${pk}\u0000${p}` : `#${index}\u0000${p}`, settings, slot: 0, scope });
      const e = ledger.get(key);
      return e && [LedgerState.ACCEPTED, LedgerState.MEDIA_ID_KNOWN, LedgerState.DOWNLOAD_FAILED].includes(e.state) ? e.accountId : null;
    };
    if (agentPool) {
      const n = await runAgentJob();
      accountProgress.set("__passes_run__", { completed: n, failed: 0, total: n });
      return;   // finally below: running = false, final state, GENERATE_DONE
    }
    const routed = routeToOwners(workers, splitPrompts(prompts, workers.length, promptKeys), selected, ownerOf);
    if (busyIndices.size) {
      // Held back above (still inside an agent request): never handed to the standard path.
      routed.slices = routed.slices.map((sl) => dropIndices(sl, busyIndices));
    }
    let pending = await runPass(routed.workers, routed.slices);
    let passesRun = 1;

    // Rotate: reassign rate-limited / quota-handed prompts to other accounts.
    let rotateRound = 0;
    while (pending.length && !stopped() && rotateRound < selected.length + 1) {
      rotateRound++;
      /** @type {Map<string, { prompts: string[], indices: number[] }>} */
      const byAccount = new Map();
      // Re-read once per round: earlier rounds/slices have since flushed.
      let rotationLoads = new Map();
      if (isVideoBatch) {
        try {
          rotationLoads = getVideoLoads();
        } catch {}
      }
      // The accounts chosen for this job ran dry mid-run: other signed-in accounts with credits join in, a few at a time.
      const stranded = ranOutOfCredits ? pending.filter((it) => !remainingAccountsFor(it.index).length).length : 0;
      if (stranded) {
        const spare = spareAccounts(listAccounts(), selected, runKind, rotationLoads);
        const join = spare.slice(0, computeFlowWorkerCount(stranded, spare.length, timing.maxParallelAccounts));
        if (join.length) {
          selected.push(...join);
          broadcast({ type: "status", message: `The chosen Flow account(s) ran out of credits; ${join.map((a) => a.label).join(", ")} take(s) the remaining ${stranded} scene(s)` });
        }
      }
      /** @type {{ index: number, prompt: string }[]} */
      const noAccountLeft = [];

      for (const item of pending) {
        const candidates = remainingAccountsFor(item.index);
        if (!candidates.length) {
          noAccountLeft.push(item);
          continue;
        }
        // Prefer an account that is not currently exhausted; pick round-robin by load.
        // For VIDEO, ties break on CUMULATIVE load so rotation also moves work
        // toward accounts that have spent the fewest credits so far.
        candidates.sort((a, b) => {
          const la = (byAccount.get(a.id)?.prompts.length || 0);
          const lb = (byAccount.get(b.id)?.prompts.length || 0);
          if (la !== lb) return la - lb;
          if (!isVideoBatch) return 0;
          return (rotationLoads.get(a.id) || 0) - (rotationLoads.get(b.id) || 0);
        });
        const pick = candidates[0];
        if (!byAccount.has(pick.id)) {
          byAccount.set(pick.id, { prompts: [], indices: [], keys: [] });
        }
        const bucket = byAccount.get(pick.id);
        bucket.prompts.push(item.prompt);
        bucket.indices.push(item.index);
        bucket.keys.push(item.promptKey ?? null);
      }

      for (const item of noAccountLeft) {
        emitFinalFail(
          item.index,
          item.prompt,
          failMessageForPending(item, selected, exhaustedAccounts),
        );
      }

      if (!byAccount.size) break;

      const passWorkers = [];
      const slices = [];
      for (const a of selected) {
        const bucket = byAccount.get(a.id);
        if (!bucket?.prompts?.length) continue;
        passWorkers.push(a);
        slices.push(bucket);
        accountProgress.set(a.id, {
          status: "running",
          message: `Rotating ${bucket.prompts.length} prompt(s)…`,
          completed: 0,
          failed: 0,
          total: bucket.prompts.length,
        });
      }
      pushState();
      broadcast({
        type: "status",
        message: `Rate-limit rotation round ${rotateRound}: ${passWorkers.length} account(s), ${
          [...byAccount.values()].reduce((n, b) => n + b.prompts.length, 0)
        } prompt(s)`,
      });

      pending = await runPass(passWorkers, slices);
      passesRun += 1;
    }

    // Anything still pending after rotation budget → fail.
    for (const item of pending) {
      emitFinalFail(
        item.index,
        item.prompt,
        failMessageForPending(item, selected, exhaustedAccounts),
      );
    }

    // Stash so finally knows we actually attempted work.
    accountProgress.set("__passes_run__", { completed: passesRun, failed: 0, total: passesRun });
  } catch (e) {
    caught = e;
  } finally {
    if (mySeq !== runSeq) {
      // Cut off by forceEndRun, which already ended this run for the app; a newer run may be live now.
      return;
    }
    clearTimeout(stopTimer);
    stopTimer = null;
    liveDonePayload = null;
    running = false;
    const passesMeta = accountProgress.get("__passes_run__");
    accountProgress.delete("__passes_run__");
    let anyWork = 0;
    for (const [id, p] of accountProgress.entries()) {
      if (id.startsWith("__")) continue;
      anyWork += (Number(p.completed) || 0) + (Number(p.failed) || 0);
    }
    const extra = {};
    if (caught) {
      extra.generateError = caught.message;
    } else if (anyWork === 0 && prompts?.length && !(passesMeta && passesMeta.completed > 0)) {
      extra.generateError = "Batch ended before any prompt ran.";
    }
    pushState(extra);
    broadcast(donePayload);
    recordingAgentRun = null;   // an agent run's record ends with its GENERATE_DONE
  }
}

/**
 * Stop always works: the run gets `forceAfterMs` (default 30s, Agent download grace) to end by itself
 * (finished images are saved), then it is cut off (forceEndRun) however stuck it is. `force` cuts it off at once.
 */
export function stopGenerate({ force = false, forceAfterMs = STOP_FORCE_AFTER_MS, deps = {} } = {}) {
  stopAll = true;
  pushState();
  if (!running) return;
  if (force) {
    forceEndRun("Stop was forced", deps).catch(() => {});
    return;
  }
  if (stopTimer) return;
  const seq = runSeq;
  stopTimer = setTimeout(() => {
    stopTimer = null;
    if (running && runSeq === seq) forceEndRun("Stop was pressed and the run did not end by itself", deps).catch(() => {});
  }, forceAfterMs);
}

/** Clear a stuck `running` flag left by a previous app session. */
export function resetGenerateState() {
  clearTimeout(stopTimer);
  stopTimer = null;
  runSeq++;   // a leftover run that wakes later stays stopped and silent
  stopAll = true;
  running = false;
  resetAccountLocks();
  pushState({ generateError: null });
}

export async function closeBrowsers() {
  const before = openBrowserCount();
  stopAll = true;
  await closeAllBrowsers();
  pushState({ browsersClosed: before });
  return before;
}

export async function shutdown() {
  stopAll = true;
  await closeAllBrowsers();
}

/** TEMPORARY — see accounts.js's inspectAccountPage doc comment. */
export async function inspectAccount(accountId) {
  return inspectAccountPage(accountId);
}

/** A slice without the given scene indices (scenes held back because an agent request is still making them). */
function dropIndices(slice, drop) {
  if (!slice?.indices) return slice;
  const keep = slice.indices.map((idx, j) => (drop.has(idx) ? -1 : j)).filter((j) => j >= 0);
  return {
    ...slice,
    prompts: keep.map((j) => slice.prompts[j]),
    indices: keep.map((j) => slice.indices[j]),
    keys: slice.keys ? keep.map((j) => slice.keys[j]) : slice.keys,
  };
}
