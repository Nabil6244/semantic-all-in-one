// Hybrid host (owner, 2026-12-04): Omni 1.2 Flash has a Length slider, so its host clips are asked for as 5 s clips.
import test from "node:test";
import assert from "node:assert/strict";
import { agentVideoMessage } from "../lib/agent-video.js";

test("agent message: 8-second clips when no length is asked", () => {
  const m = agentVideoMessage(["Say hi."]);
  assert.match(m, /its own 8-second video in 720p/);
  assert.doesNotMatch(m, /model/);
});

test("agent message: a 5 s Omni clip when the caller asks for one", () => {
  const m = agentVideoMessage(["Say hi.", "Say bye."], { seconds: 5, model: "Omni 1.2 Flash" });
  assert.match(m, /Make 2 separate videos/);
  assert.match(m, /5-second video made with the Omni 1\.2 Flash model, Length set to 5 seconds, in 720p/);
  assert.match(m, /1\. Say hi\.\n\n2\. Say bye\./);
});
