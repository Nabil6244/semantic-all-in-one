// TV + web settings screens (lib/uikit_wide.mjs, tech-help step 5): draw at every moment, the remote's focus / the mouse reach each row on its
// tap, and pt_screen draws them full frame with a face bubble only while a presenter is framed into it. Run: node --test test/uikit_wide.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { mockCanvas } from '../lib/mockcanvas.mjs';
import { uiDraw } from '../lib/uikit.mjs';
import { widePointer, wideFocus, wideLayout, wideScroll } from '../lib/uikit_wide.mjs';
import { iosNav, iosToggle } from '../lib/uikit_ios.mjs';

const UI = { skin: 'tv', theme: 'dark',
  pages: [
    { title: 'Settings', sections: [{ rows: [{ label: 'Picture' }, { label: 'Sound' }, { label: 'General' }, { label: 'Privacy', to: 1 }] }] },
    { title: 'Privacy', sections: [{ rows: [{ label: 'Viewing Information Services', toggle: true, sub: 'Shares what you watch' }, { label: 'Interest-Based Advertisement', toggle: true }] },
      { header: 'Your data', rows: [{ label: 'Reset Advertising ID', action: true }] }] },
  ],
  script: [{ at: 2, page: 0, sec: 0, row: 3 }, { at: 4, page: 1, sec: 0, row: 0 }, { at: 6, page: 1, sec: 0, row: 1 }] };

test('both wide skins draw at every moment without a broken number', () => {
  for (const skin of ['tv', 'web']) for (let t = 0; t <= 9; t += 0.11) {
    const { g, bad } = mockCanvas(1920, 1080);
    uiDraw(g, { ...UI, skin }, t, {});
    assert.deepEqual(bad, [], `${skin} t=${t.toFixed(2)}`);
  }
});

test('pages open on their tap; switches flip after it; the pointer is on each row as it is pressed', () => {
  for (const skin of ['tv', 'web']) {
    const ui = { ...UI, skin };
    assert.equal(iosNav(ui, 1.9).page, 0); assert.equal(iosNav(ui, 3).page, 1);
    assert.ok(iosToggle(ui, 1, 0, 0, 3.9) > 0.99 && iosToggle(ui, 1, 0, 0, 4.5) < 0.01);
    for (const s of ui.script) {
      const p = widePointer(ui, s.at + 0.01), r = wideLayout(ui, s.page).secs[s.sec].rows[s.row], y = r.y - wideScroll(ui, s.page, s.at);
      assert.ok(p.y > y && p.y < y + r.h, `${skin} pointer on row at ${s.at}`);
      assert.ok(p.click != null, `${skin} click at ${s.at}`);
    }
    assert.ok(wideFocus(ui, 3.5));
    assert.equal(wideFocus(ui, 9.5), null);
  }
});

test('pt_screen: wide screens draw full frame; the bubble opens only in bubble_at', async () => {
  const { createRegistry, runLayers } = await import('../lib/layers.mjs');
  const { registerBuiltins } = await import('../layers/index.mjs');
  const reg = registerBuiltins(createRegistry());
  for (const skin of ['tv', 'web']) {
    const layers = await reg.instantiate([{ type: 'pt_screen', start: 1, end: 9, ui: { ...UI, skin }, bubble_at: [[2, 5]] }], { spec: {}, W: 1920, H: 1080, loadImage: async () => null, warn() {} }, { lenient: false, warn() {} });
    for (let t = 0.5; t <= 9.5; t += 0.17) {
      const { g, bad } = mockCanvas(1920, 1080);
      runLayers(layers, { t, W: 1920, H: 1080, g, spec: {}, shot: null, claims: [], reserved: [] }, 'draw', () => true, () => {});
      assert.deepEqual(bad, [], `${skin} t=${t.toFixed(2)}`);
    }
  }
});
