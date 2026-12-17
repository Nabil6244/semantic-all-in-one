/**
 * Flow's agent paints with Nano Banana 3 (live 2026-12-11): past its small daily quota it shows a choice card and waits for a click,
 * and "Show thinking" under every reply looked like work in progress. Run: node --test test/agent-quota-card.test.js
 */
import test from "node:test";
import assert from "node:assert/strict";

const { quotaCardsIn, pasteMarker } = await import("../lib/flow-ui-agent.js");

const msg = "Generate exactly 4 still images (photos only, not videos), one per scene below.\nS01: a red barn at dawn in the snow";
const marker = pasteMarker(msg);

test("quota card with too few Nano Banana 3 pictures switches to 2.1", () => {
  const body = `${msg}\nShow thinking\nYou requested 4 images, but 🍌 Nano Banana 3 has 1 image left (resets in about 23 hours).\nradio_button_unchecked\nGenerate 1 image with 🍌 Nano Banana 3\nradio_button_unchecked\nSwitch to 🍌 Nano Banana 2.1\nradio_button_unchecked\nSwitch to 🍌 Nano Banana 2 Lite`;
  const q = quotaCardsIn(body, marker);
  assert.equal(q.count, 1);
  assert.equal(q.requested, 4);
  assert.equal(q.choice.label, "nano_banana_2_1");
});

test("2.1 is picked even when Nano Banana 3 quota covers the batch (2.1 is free)", () => {
  const body = `${msg}\nYou requested 4 images, which will use all 4 remaining images in your 🍌 Nano Banana 3 daily quota.\nGenerate 4 images with 🍌 Nano Banana 3\nSwitch to 🍌 Nano Banana 2 Lite\nSwitch to 🍌 Nano Banana 2.1`;
  assert.equal(quotaCardsIn(body, marker).choice.label, "nano_banana_2_1");
  const onlyNb3 = `${msg}\nYou requested 4 images, which will use all 4 remaining images.\nGenerate 4 images with 🍌 Nano Banana 3`;
  assert.equal(quotaCardsIn(onlyNb3, marker).choice.label, "generate");
});

test("only 2 Lite offered: picks it; nothing offered: no choice", () => {
  const lite = `${msg}\nYou requested 4 images, but you only have 1 image left.\nGenerate 1 image with 🍌 Nano Banana 3\nSwitch to 🍌 Nano Banana 2 Lite`;
  assert.equal(quotaCardsIn(lite, marker).choice.label, "nano_banana_2_lite");
  const none = `${msg}\nYou requested 4 images, but you only have 1 image left.\nGenerate 1 image with 🍌 Nano Banana 3`;
  assert.equal(quotaCardsIn(none, marker).choice, null);
});

test("cards above our message are not ours", () => {
  const body = `You requested 2 images, but 🍌 Nano Banana 3 has 1 image left.\nSwitch to 🍌 Nano Banana 2.1\n${msg}\nGenerating 4 images...`;
  assert.equal(quotaCardsIn(body, marker).count, 0);
});

test("daily image limit card (2026-12-17) with bare Nano Banana 2.1 button", () => {
  const body = `${msg}\nYou've reached your daily image limit for 🍌 Nano Banana 3. 0 requested images remaining, which resets in about 6 hours. You can wait for the reset, upgrade to raise the limit, or switch to another available model below.\n🍌 Nano Banana 2.1\n🍌 Nano Banana 2 Lite`;
  const q = quotaCardsIn(body, marker);
  assert.equal(q.count, 1);
  assert.equal(q.dailyLimit, true);
  assert.equal(q.requested, 0);
  assert.equal(q.choice.label, "nano_banana_2_1");
  assert.equal(q.choice.rx.test("🍌 Nano Banana 2.1"), true);
});

test("daily image limit card above our message is not ours", () => {
  const body = `You've reached your daily image limit for 🍌 Nano Banana 3.\n🍌 Nano Banana 2.1\n${msg}\nGenerating...`;
  assert.equal(quotaCardsIn(body, marker).count, 0);
});
