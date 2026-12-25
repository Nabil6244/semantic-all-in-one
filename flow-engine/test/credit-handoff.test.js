/**
 * An account that cannot pay for the clips asked for hands them to another account at once (Saad's Mac, 2026-12-25; the same
 * cards cost 20-33 minutes each in 30 real batches of 2026-12-11..13). Flow is faked: no network, no credits.
 * Run: node --test test/credit-handoff.test.js
 */
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

process.env.SA_DATA_DIR = fs.mkdtempSync(path.join(os.tmpdir(), "flow-credit-"));
const { shortageCards, creditReplies, newestShortage } = await import("../lib/credit-card.js");
const { uiFailure } = await import("../lib/flow-ui-experiment.js");
const { runBatchSlice } = await import("../lib/batch-runner.js");
const { GenerationLedger } = await import("../lib/generation-ledger.js");
const { creditRestMs, NO_CREDIT_REST_MS } = await import("../lib/store.js");

// Copied from real ui-agent-diagnostic.log files.
const REAL = [
  ["You need 45 credits to generate 3 five-second 720p videos with Omni 1.2 Flash, but you have 5 credits remaining (refreshes 2026-12-14 09:40 UTC). You can upgrade or get more credits, or choose an option below.", 45, 5],
  ["These 3 videos need 45 credits, and you have 5 credits remaining (refreshing 2026-12-14 01:20 UTC). You can upgrade or get more credits, or choose an option that fits your remaining credits below.", 45, 5],
  ["You need 30 credits for 2 videos at 720p (15 credits each), but you have 20 credits remaining (refreshing 2026-12-13 09:40 UTC). You can upgrade or get more credits, or choose an option below", 30, 20],
  ["This 5-second 720p video requires 15 credits, but you only have 5 credits remaining (refreshing 2026-12-14 01:20 UTC).", 15, 5],
  ["Generating 3 5-second 720p videos with Omni 1.2 Flash costs 45 credits, and you have 41 credits remaining (refreshing 2026-12-11 17:45 UTC). You can upgrade or get more credits, or choose another option below.", 45, 41],
  ["I can't make this video: you currently have 0 credits remaining (refreshing on 2026-11-22).", null, 0],
];

test("every real card is recognised, with its price, balance and refresh time", () => {
  for (const [text, need, have] of REAL) {
    const [c, ...more] = shortageCards(`Show thinking\n\n${text}\n\nGenerate 1 video with Omni 1.2 Flash at 360p (5s, 5 credits)\n`);
    assert.ok(c && !more.length, text);
    assert.deepEqual([c.need, c.have], [need, have], text);
  }
  assert.equal(shortageCards(REAL[0][0])[0].backAt, Date.UTC(2026, 11, 14, 9, 40));
  assert.equal(newestShortage(REAL[4][0], 3).affordable, 2);      // 41 credits pay 2 clips of 15
  assert.equal(newestShortage(REAL[0][0], 3).affordable, 0);
});

test("a balance that covers the job, or a price list, is not a shortage", () => {
  assert.equal(creditReplies("This will use 15 credits. You have 40 credits remaining."), 0);
  assert.equal(creditReplies("Omni 1.2 Flash at 720p (15 credits)\nGenerating 3 videos..."), 0);
});

test("the account rests until Flow's refresh time, else the usual time", () => {
  const now = Date.UTC(2026, 11, 13, 9, 40);
  assert.equal(creditRestMs(now + 3 * 3600e3, now), 3 * 3600e3);
  assert.equal(creditRestMs(null, now), NO_CREDIT_REST_MS);
  assert.equal(creditRestMs(now - 1, now), NO_CREDIT_REST_MS);
});

const MP4 = Buffer.concat([Buffer.from([0, 0, 0, 24]), Buffer.from("ftypmp42"), Buffer.alloc(20000, 1)]);
async function slice({ n, agent = false, deps }) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "flow-credit-run-"));
  const ledger = new GenerationLedger(path.join(dir, "ledger.json"));
  const events = [];
  const result = await runBatchSlice({
    page: {}, prompts: Array.from({ length: n }, (_, i) => `clip ${i}`), promptIndices: Array.from({ length: n }, (_, i) => i),
    promptKeys: Array.from({ length: n }, (_, i) => `s${i}`), totalAbsolute: n,
    settings: { mediaKind: "video", agentVideoBatch: agent, outputDir: dir, delayMin: 0, delayMax: 0, refreshFrequency: 1000, _runId: "r1", model: "GEM_PIX_2" },
    folderLabel: "a", accountId: "a", accountLabel: "a", shouldStop: () => false, onProgress: (e) => events.push(e),
    deps: { sleep: async () => {}, openOrCreateProject: async () => "p", waitForFlowReady: async () => {}, flowReload: async () => {}, flowGoto: async () => {},
      checkFlowReady: async () => ({ hasProject: true, hasRecaptcha: true }), createFlowProject: async () => "p2",
      downloadMedia: async (_p, _i, dest) => { fs.mkdirSync(path.dirname(dest), { recursive: true }); fs.writeFileSync(dest, MP4); }, ledger, ...deps },
  });
  return { result, ledger, results: events.filter((e) => e.type === "PROMPT_RESULT") };
}

test("single clips: a clicked Generate answered by a credit card hands this and every later clip on, none is held as 'maybe sent'", async () => {
  let calls = 0;
  const backAt = Date.now() + 3600e3;
  const { result, results, ledger } = await slice({ n: 3, deps: { generateOneMedia: async () => {
    calls++;
    if (calls === 1) return { mediaId: "m1", via: "ui" };
    throw uiFailure("video", { outcome: "out_of_credits", generationClickedAt: 1, credits: { have: 5, need: 15, backAt } });
  } } });
  assert.equal(calls, 2, "no second try on the empty account");
  assert.deepEqual(result.reassign.map((r) => [r.index, r.reason]), [[1, "quota"], [2, "quota"]]);
  assert.equal(result.failed, 0);
  assert.equal(result.creditsBackAt, backAt);
  assert.ok(!results.some((r) => r.needsAction));
  assert.ok(Object.values(ledger._load().entries).every((e) => e.state !== "SUBMITTED_UNKNOWN" && e.state !== "submitted_unknown"));
});

test("a real unknown outcome after the click is still never sent again", async () => {
  const { result } = await slice({ n: 1, deps: { generateOneMedia: async () => {
    throw uiFailure("video", { outcome: "timeout_no_media_detected", generationClickedAt: 1 });
  } } });
  assert.equal(result.reassign.length, 0);
  assert.equal(result.failed, 1);
});

test("agent batch: 41 credits for 3 clips makes the 2 that fit here, the third goes on", async () => {
  const asked = [];
  const { result } = await slice({ n: 3, agent: true, deps: { generateAgentVideos: async (_p, { prompts }) => {
    asked.push(prompts.length);
    if (prompts.length === 3) return { videos: [], diag: { outcome: "out_of_credits", outOfCredits: true, credits: newestShortage(REAL[4][0], 3) } };
    return { videos: prompts.map((_, i) => ({ mediaId: `v${i}`, path: `/x/${i}.mp4` })), diag: { outcome: "success" } };
  } } });
  assert.deepEqual(asked, [3, 2]);
  assert.equal(result.completed, 2);
  assert.deepEqual(result.reassign.map((r) => [r.index, r.reason]), [[2, "quota"]]);
});

test("agent batch: 5 credits hands all clips on after one message; a card that keeps coming never loops", async () => {
  for (const credits of [newestShortage(REAL[0][0], 4), { need: 60, have: 41, affordable: 2, backAt: null }]) {
    let asked = 0;
    const { result } = await slice({ n: 6, agent: true, deps: { generateAgentVideos: async () => {
      asked++;
      return { videos: [], diag: { outcome: "out_of_credits", outOfCredits: true, credits } };
    } } });
    assert.equal(asked, credits.affordable ? 2 : 1);
    assert.deepEqual(result.reassign.map((r) => r.index), [0, 1, 2, 3, 4, 5]);
    assert.equal(result.failed, 0);
  }
});

test("whole engine run: the chosen account runs dry, other signed-in accounts finish the job", () => {
  const here = path.dirname(fileURLToPath(import.meta.url));
  // Inside node --test, a child that inherits NODE_TEST_CONTEXT skips its tests and still exits 0.
  const { NODE_TEST_CONTEXT, ...env } = process.env;
  const child = spawnSync(process.execPath, ["--experimental-test-module-mocks", "--test-reporter=tap", path.join(here, "fixtures", "credit-handoff.child.mjs")],
    { encoding: "utf8", timeout: 60000, env });
  assert.equal(child.status, 0, `child test run failed:\n${child.stdout}\n${child.stderr}`);
  assert.match(child.stdout, /# pass 3/);
});
