// Run by test/video-no-reclick.test.js with --experimental-test-module-mocks.
// Drives the REAL runBatchSlice retry loop; only the browser-touching
// modules are stubbed, so we can count paid "Start generation" clicks.
import test, { mock } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

// Its own data folder: without it the fake clips were written into the user's real Flow job ledger.
process.env.SA_DATA_DIR = fs.mkdtempSync(path.join(os.tmpdir(), "no-reclick-data-"));
const realApi = await import("../../lib/flow-api.js");
const { Submission, tagSubmission } = await import("../../lib/generation-state.js");
const { MissingMediaIdError } = realApi;

const ctl = { calls: 0, behavior: null, downloadFails: false };

mock.module("../../lib/flow-api.js", {
  namedExports: {
    ...realApi,
    timing: { ...realApi.timing, sessionRetrySeconds: [0, 0, 0], rateLimitRetrySeconds: [0, 0], quotaRetrySeconds: [0, 0] },
    openOrCreateProject: async () => "test-project-id",
    waitForFlowReady: async () => {},
    checkFlowReady: async () => ({ hasProject: true, hasRecaptcha: true }),
    flowReload: async () => {},
    downloadMedia: async (_page, _id, dest) => {
      if (ctl.downloadFails) throw new Error("download failed: network reset");
      fs.writeFileSync(dest, Buffer.alloc(256, 1));
    },
  },
});

const fakeGenerate = async () => {
  ctl.calls += 1;
  return ctl.behavior(ctl.calls);
};
const realUi = await import("../../lib/flow-ui-experiment.js");
mock.module("../../lib/flow-ui-experiment.js", {
  namedExports: { ...realUi, generateOneVideoViaUI: fakeGenerate, generateOneImageViaUI: fakeGenerate },
});

const { runBatchSlice } = await import("../../lib/batch-runner.js");

function missing(generateClicked) {
  const err = new MissingMediaIdError("Flow UI generation did not produce media (outcome: timeout_no_media_detected)");
  err.generateClicked = generateClicked;
  return tagSubmission(err, generateClicked ? Submission.UNKNOWN : Submission.NOT_SUBMITTED);   // as uiFailure does
}

async function runOne(mediaKind) {
  const events = [];
  await runBatchSlice({
    page: { __flowAccountId: "acct-test" },
    prompts: ["a plane taking off"],
    promptIndices: [0],
    totalAbsolute: 1,
    settings: { mediaKind, outputDir: fs.mkdtempSync(path.join(os.tmpdir(), "no-reclick-")) },
    folderLabel: "acct-test",
    shouldStop: () => false,
    onProgress: (e) => events.push(e),
    accountId: "acct-test",
    accountLabel: "Test",
    workerIndex: 0,
  });
  const result = events.find((e) => e.type === "PROMPT_RESULT");
  return { result };
}

function reset(behavior, { downloadFails = false } = {}) {
  ctl.calls = 0;
  ctl.behavior = behavior;
  ctl.downloadFails = downloadFails;
}

test("video: a detection timeout AFTER the paid click is never re-clicked", async () => {
  reset(() => { throw missing(true); });
  const { result } = await runOne("video");
  assert.equal(ctl.calls, 1, "Start generation was clicked more than once for one video prompt");
  assert.equal(result.status, "failed");
  assert.match(result.error, /not resubmitted/i);
});

test("video: a download failure after a successful generation is never re-clicked", async () => {
  reset(() => ({ mediaId: "m1", fifeUrl: null }), { downloadFails: true });
  const { result } = await runOne("video");
  assert.equal(ctl.calls, 1, "a finished video was generated again because its download failed");
  assert.equal(result.status, "failed");
  assert.match(result.error, /will not be generated twice/);
});

test("video: a failure BEFORE the paid click is still retried (safe, no credit spent)", async () => {
  reset((n) => {
    if (n === 1) throw missing(false);
    return { mediaId: "m1", fifeUrl: null };
  });
  const { result } = await runOne("video");
  assert.equal(ctl.calls, 2);
  assert.equal(result.status, "done");
});

test("image: a click with no confirmed result is not clicked again in the same run", async () => {
  reset(() => { throw missing(true); });
  const { result } = await runOne("image");
  assert.equal(ctl.calls, 1);
  assert.equal(result.status, "failed");
});
