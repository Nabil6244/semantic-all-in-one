// iPhone + Samsung Settings skins (lib/uikit_ios.mjs): draws at every moment, pushes / pops pages on the script, scrolls a low row into view before its tap,
// flips toggles and moves checks after the tap, and shows a tap dot only around each tap. Run: node --test test/uikit_ios.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { mockCanvas } from '../lib/mockcanvas.mjs';
import { uiDraw } from '../lib/uikit.mjs';
import { iosNav, iosScroll, iosToggle, iosChecked, iosTouch, iosFocus, iosPageLayout, IOS_H } from '../lib/uikit_ios.mjs';

const many = (n) => Array.from({ length: n }, (_, i) => ({ label: `Row ${i}`, icon: 'gear' }));
const UI = { skin: 'ios', theme: 'light',
  pages: [
    { title: 'Settings', search: true, sections: [{ rows: many(5) }, { header: 'More', rows: [...many(8), { label: 'Privacy & Security', icon: 'lock', color: '#0a84ff', to: 1 }] }] },
    { title: 'Privacy & Security', back: 'Settings', sections: [{ header: 'Security', footer: 'Choose which accessories may connect while your iPhone is locked, and ask before anything new does.',
      rows: [{ label: 'Wired Accessories', value: 'Always Ask', to: 2 }, { label: 'Lockdown Mode', toggle: false }] }] },
    { title: 'Wired Accessories', back: 'Privacy', large: false, sections: [{ header: 'Allow accessories to connect', rows: [{ label: 'Always Ask', check: false }, { label: 'Ask for New Accessories', check: false }, { label: 'Automatically Allow When Unlocked', check: true }, { label: 'Always Allow', check: false }] }] },
  ],
  script: [{ at: 3, page: 0, sec: 1, row: 8 }, { at: 5, page: 1, sec: 0, row: 1 }, { at: 6.5, page: 1, sec: 0, row: 0 }, { at: 8.5, page: 2, sec: 0, row: 0 }, { at: 10, back: true }] };

test('draws at every moment without a broken number, both skins, light and dark', () => {
  for (const skin of ['ios', 'oneui']) for (const theme of ['light', 'dark']) for (let t = 0; t <= 12; t += 0.13) {
    const { g, bad } = mockCanvas(540, 1170);
    uiDraw(g, { ...UI, skin, theme }, t, {});
    assert.deepEqual(bad, [], `${skin} ${theme} t=${t.toFixed(2)}`);
  }
});

test('Samsung: same script, same pages; master pill taps anywhere on the pill and flips', () => {
  const S = { ...UI, skin: 'oneui' };
  assert.equal(iosNav(S, 4).page, 1); assert.equal(iosNav(S, 7.5).page, 2); assert.equal(iosNav(S, 11).page, 1);
  const lay = iosPageLayout(S.pages[0], S), r = lay.secs[1].rows[8], at = iosScroll(S, 0, 2.98).y;
  assert.ok(r.y + r.h - at < IOS_H - 60 && r.y - at > 150, 'low row scrolled on screen');
  const M = { skin: 'oneui', pages: [{ title: 'Auto Blocker', back: 'x', sections: [{ rows: [{ label: 'Auto Blocker', toggle: false, master: true }] }] }], script: [{ at: 1, page: 0, sec: 0, row: 0 }] };
  assert.equal(iosToggle(M, 0, 0, 0, 0.9), 0); assert.equal(iosToggle(M, 0, 0, 0, 1.5), 1);
  const d = iosTouch(M, 1.01); assert.ok(d && Math.abs(d.x - 270) < 5, 'pill is tapped in its middle');
  for (const t of [0, 1, 1.2, 2]) { const { g, bad } = mockCanvas(540, 1170); uiDraw(g, M, t, {}); assert.deepEqual(bad, []); }
});

test('pages push on a tapped row with `to` and pop on back', () => {
  assert.equal(iosNav(UI, 2.9).page, 0);
  assert.ok(iosNav(UI, 3.3).anim, 'push in flight just after the tap');
  assert.equal(iosNav(UI, 4).page, 1);
  assert.equal(iosNav(UI, 5.5).page, 1, 'a toggle row does not navigate');
  assert.equal(iosNav(UI, 7.5).page, 2);
  assert.equal(iosNav(UI, 11).page, 1, 'back pops one page');
});

test('a row below the fold scrolls into view before its tap, then stays', () => {
  assert.equal(iosScroll(UI, 0, 0).y, 0);
  const at = iosScroll(UI, 0, 2.98).y, lay = iosPageLayout(UI.pages[0], UI), r = lay.secs[1].rows[8];
  assert.ok(at > 0, 'scrolled');
  assert.ok(r.y - at > 150 && r.y + r.h - at < IOS_H - 100, 'tapped row is on screen at the tap');
  assert.ok(iosScroll(UI, 0, 2.2).swipe, 'a swipe dot drags while it scrolls');
});

test('toggles flip and checks move only after their tap', () => {
  assert.equal(iosToggle(UI, 1, 0, 1, 4.9), 0);
  assert.equal(iosToggle(UI, 1, 0, 1, 5.5), 1);
  assert.equal(iosChecked(UI, 2, 0, 8.4), 2);
  assert.equal(iosChecked(UI, 2, 0, 8.7), 0);
});

test('tap dot only around a tap, and focus points at the coming row', () => {
  assert.equal(iosTouch(UI, 1), null);
  const d = iosTouch(UI, 5.02); assert.ok(d && d.alpha > 0.5 && d.x > 380, 'dot sits on the switch');
  const f = iosFocus(UI, 4.2); assert.ok(f && f.at === 5 && f.y > 0 && f.y < IOS_H);
});

test('pt_screen: the panel draws at every moment (both skins), and punches in only around taps', async () => {
  const { createRegistry, runLayers } = await import('../lib/layers.mjs');
  const { registerBuiltins } = await import('../layers/index.mjs');
  const { punch } = await import('../layers/pt_screen.mjs');
  const reg = registerBuiltins(createRegistry());
  for (const skin of ['ios', 'oneui']) {
    const layers = await reg.instantiate([{ type: 'pt_screen', start: 2, end: 14, ui: { ...UI, skin } }], { spec: {}, W: 1920, H: 1080, loadImage: async () => null, warn() {} }, { lenient: false, warn() {} });
    for (let t = 1.5; t <= 14.5; t += 0.21) {
      const { g, bad } = mockCanvas(1920, 1080);
      runLayers(layers, { t, W: 1920, H: 1080, g, spec: {}, shot: null, claims: [], reserved: [] }, 'draw', () => true, () => {});
      assert.deepEqual(bad, [], `${skin} t=${t.toFixed(2)}`);
    }
  }
  assert.equal(punch(UI, 1), 0);
  assert.ok(punch(UI, 3) > 0.9 && punch(UI, 5.1) > 0.9);
});

test('pt_path and pt_clipping (news + comment) draw at every moment without a broken number', async () => {
  const { createRegistry, runLayers } = await import('../lib/layers.mjs');
  const { registerBuiltins } = await import('../layers/index.mjs');
  const reg = registerBuiltins(createRegistry());
  const defs = [
    { type: 'pt_path', start: 1, end: 9, items: [{ text: 'Settings', at: 0 }, { text: 'Privacy & Security', at: 1.5 }, { text: 'Tracking', at: 3 }, { text: 'Allow Apps to Request to Track', at: 4.5 }, { text: 'Extra', at: 5 }], state: { text: 'OFF', at: 6 } },
    { type: 'pt_clipping', start: 0.5, end: 6, kicker: 'Research', headline: 'Modified charging cables can hack your phone in seconds', highlight: 'hack your phone', hl_at: 1.5 },
    { type: 'pt_clipping', kind: 'comment', start: 0.5, end: 6, name: 'Viewer question', headline: 'Is my phone really listening to me all day?', highlight: 'listening' },
  ];
  const layers = await reg.instantiate(defs, { spec: {}, W: 1920, H: 1080, loadImage: async () => null, warn() {} }, { lenient: false, warn() {} });
  for (let t = 0; t <= 10; t += 0.17) {
    const { g, bad } = mockCanvas(1920, 1080);
    runLayers(layers, { t, W: 1920, H: 1080, g, spec: {}, shot: null, claims: [], reserved: [] }, 'draw', () => true, () => {});
    assert.deepEqual(bad, [], `t=${t.toFixed(2)}`);
  }
});
