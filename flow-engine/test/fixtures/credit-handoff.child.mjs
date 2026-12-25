// Run by ../credit-handoff.test.js with module mocking: orchestrator.generate() with fake browsers and a fake batch runner.
import test, { mock } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

process.env.SA_DATA_DIR = fs.mkdtempSync(path.join(os.tmpdir(), "flow-credit-orch-"));
process.env.SA_DOWNLOADS_DIR = process.env.SA_DATA_DIR;
const api = await import("../../lib/flow-api.js");
const accounts = await import("../../lib/accounts.js");
const runner = await import("../../lib/batch-runner.js");
const page = { isClosed: () => false, url: () => "https://x/" };
mock.module("../../lib/flow-api.js", { namedExports: { ...api, openOrCreateProject: async () => "p", waitForFlowReady: async () => {} } });
mock.module("../../lib/accounts.js", { namedExports: { ...accounts, getPage: () => page } });
let empty = new Set();
let calls = [];
mock.module("../../lib/batch-runner.js", { namedExports: { ...runner, runBatchSlice: async ({ accountId, prompts, promptIndices, onProgress }) => {
  calls.push([accountId, prompts.length]);
  const dry = empty.has(accountId);
  const reassign = dry ? prompts.map((p, i) => ({ index: promptIndices[i], prompt: p, promptKey: null, reason: "quota" })) : [];
  if (!dry) prompts.forEach((p, i) => onProgress({ type: "PROMPT_RESULT", index: promptIndices[i], status: "done", submitted: true }));
  return { completed: dry ? 0 : prompts.length, failed: 0, reassign, creditsBackAt: dry ? Date.now() + 2 * 3600e3 : null };
} } });
const orch = await import("../../lib/orchestrator.js");
const store = await import("../../lib/store.js");

async function go(dry, signedIn, chosen, n) {
  fs.rmSync(path.join(process.env.SA_DATA_DIR, "accounts.json"), { force: true });
  for (const id of signedIn) store.upsertAccount({ id, label: id, authenticated: true });
  empty = new Set(dry); calls = [];
  const seen = [];
  const off = orch.__onBroadcastForTest((m) => seen.push(m));
  await orch.generate({ prompts: Array.from({ length: n }, (_, i) => `p${i}`), accountIds: chosen, settings: { mediaKind: "video", outputDir: process.env.SA_DATA_DIR } });
  if (typeof off === "function") off();
  const by = (s) => new Set(seen.filter((m) => m.type === "PROMPT_RESULT" && m.status === s).map((m) => m.index)).size;
  return { done: by("done"), failed: by("failed"), msgs: seen.filter((m) => m.type === "PROMPT_RESULT" && m.status === "failed").map((m) => m.error), ended: seen.some((m) => m.type === "GENERATE_DONE") };
}

test("only one account chosen and it runs dry: the others take every scene", async () => {
  const r = await go(["a"], ["a", "b", "c"], ["a"], 4);
  assert.deepEqual([r.done, r.failed, r.ended], [4, 0, true]);
  const a = store.getAccount("a");
  assert.ok(store.isOutOfCredits(a, "video"));
  assert.ok(a.outOfCredits.video - Date.now() < 3 * 3600e3, "rests until Flow's refresh time, not 12 h");
});

test("the first helper is empty too: the next one takes over", async () => {
  const r = await go(["a", "b"], ["a", "b", "c"], ["a"], 1);
  assert.deepEqual([r.done, r.failed], [1, 0]);
  assert.deepEqual(calls.map((c) => c[0]), ["a", "b", "c"]);
});

test("every account empty: the run ends with a clear reason instead of hanging", async () => {
  const r = await go(["a", "b"], ["a", "b"], ["a"], 2);
  assert.deepEqual([r.done, r.failed, r.ended], [0, 2, true]);
  assert.match(r.msgs[0], /used up on every signed-in account/);
});
