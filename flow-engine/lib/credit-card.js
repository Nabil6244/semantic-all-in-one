/**
 * What Flow's agent says when an account cannot pay for the videos asked for. It makes and bills nothing, shows a card and
 * waits for a click that never comes. Real cards (2026-12-11 .. 13, 30 batches, 20-33 minutes lost on each):
 *   "You need 45 credits to generate 3 five-second 720p videos with Omni 1.2 Flash, but you have 5 credits remaining
 *    (refreshes 2026-12-14 09:40 UTC). You can upgrade or get more credits, or choose an option below."
 *   "... you currently have 0 credits remaining (refreshing on ...)"
 * Only "0 credits remaining" used to be recognised, but an account nearly always stops with 5-41 credits left.
 *
 * Cards are counted, not just found: the caller compares with the count before its own message, so an older card higher up
 * the same chat never counts again.
 */
const HAVE = /you (?:(?:only|currently|now|still) )*have (?:only )?(\d+) credits? (?:remaining|left)/gi;
const NO_CREDITS = /\b0 credits remaining\b|(?:top up|upgrade) (?:or (?:top up|upgrade) )?(?:your )?(?:credits|plan)/gi;

/** Shortage cards in a page text, oldest first: { need, have, backAt } (need/backAt null when the card does not say). */
export function shortageCards(text) {
  const t = String(text || "");
  const out = [];
  for (const m of t.matchAll(HAVE)) {
    const have = Number(m[1]);
    // The price stands earlier in the same line: "30 credits for 2 videos at 720p (15 credits each), but ..." -> 30.
    const line = t.slice(t.lastIndexOf("\n", m.index) + 1, m.index);
    const prices = [...line.matchAll(/(\d+) credits?\b/gi)].map((p) => Number(p[1]));
    const need = prices.length ? Math.max(...prices) : null;
    const after = t.slice(m.index + m[0].length, m.index + m[0].length + 300).split("\n")[0];
    // "You have 40 credits remaining" on its own is information, not a refusal.
    if (!(have === 0 || (need != null && need > have) || /get more credits/i.test(after))) continue;
    const when = /refresh\w*\s+(?:on\s+)?(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})\s*UTC/i.exec(after);
    out.push({ need, have, backAt: when ? Date.parse(`${when[1]}T${when[2]}:00Z`) || null : null });
  }
  return out;
}

/** How many "cannot pay" replies a page text holds, in any known wording. */
export function creditReplies(text) {
  return shortageCards(text).length + (String(text || "").match(NO_CREDITS) || []).length;
}

/** The newest card for a request of `count` videos, with how many of them the account can still pay for. */
export function newestShortage(text, count) {
  const card = shortageCards(text).at(-1) || { need: null, have: 0, backAt: null };
  const each = card.need && count > 0 ? card.need / count : null;
  return { ...card, affordable: each ? Math.min(count, Math.floor(card.have / each)) : 0 };
}
