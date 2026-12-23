// Open news article pages in headless Chrome: final URL, headline, text, photos, embedded clips, a screenshot.
// usage: node pages.mjs in.json out.json shots_dir     (in.json = [{"id":..,"url":..}])
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from '../flow-engine/node_modules/playwright/index.mjs';

const [inFile, outFile, shotDir] = process.argv.slice(2);
const items = JSON.parse(fs.readFileSync(inFile, 'utf8'));
fs.mkdirSync(shotDir, { recursive: true });
const browser = await chromium.launch({ headless: true, channel: 'chrome' });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 1600 }, deviceScaleFactor: 1.5,
  userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36' });
const out = [];
const HIDE = `[id*="cookie" i],[class*="cookie" i],[id*="consent" i],[class*="consent" i],[class*="modal" i],[class*="popup" i],
  [class*="newsletter" i],[class*="paywall" i],[class*="sticky" i],[id*="sp_message" i],[class*="overlay" i],[aria-modal="true"],
  iframe[src*="ads"],[class*="advert" i],[id*="google_ads" i],
  [class*="carousel" i],[class*="playlist" i],[class*="swiper" i],[class*="slick" i],[class*="related" i],[class*="video-list" i],
  [class*="jw-" i],[class*="vjs-" i],[class*="video-player" i],[class*="anvplayer" i]`;
for (const it of items) {
  const page = await ctx.newPage();
  const rec = { id: it.id, url: it.url };
  try {
    await page.goto(it.url, { waitUntil: 'domcontentloaded', timeout: 40000 });
    for (let i = 0; i < 20 && /news\.google\.com/.test(page.url()); i++) await page.waitForTimeout(500);
    await page.waitForTimeout(2500);
    rec.final = page.url();
    const info = await page.evaluate(() => {
      const meta = n => (document.querySelector(`meta[property="${n}"],meta[name="${n}"]`) || {}).content || '';
      const h1 = (document.querySelector('h1') || {}).innerText || '';
      const paras = [...document.querySelectorAll('article p, main p, p')].map(p => p.innerText.trim())
        .filter(t => t.length > 60).slice(0, 40);
      const embeds = new Set();
      document.querySelectorAll('a[href],iframe[src],blockquote[cite],video source[src],video[src]').forEach(e => {
        const u = e.href || e.src || e.getAttribute('cite') || '';
        if (/tiktok\.com\/@[^/]+\/video\/\d+|(twitter|x)\.com\/\w+\/status\/\d+|youtube\.com\/(embed|watch|shorts)|youtu\.be\/|facebook\.com\/.+\/videos|facebook\.com\/(reel|watch)|instagram\.com\/(p|reel)\/|\.mp4(\?|$)|\.m3u8/.test(u)) embeds.add(u);
      });
      const OTHER = /carousel|slider|swiper|slick|related|recommend|trending|latest|more-stories|playlist|video-list|outbrain|taboola|sidebar|promo/i;
      const elsewhere = el => { for (let e = el; e && e !== document.body; e = e.parentElement) {
        if (OTHER.test((e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className) + ' ' + (e.id || '')) || e.tagName === 'ASIDE') return true; } return false; };
      const imgs = [...document.querySelectorAll('article img, main img, figure img')]
        .filter(i => !elsewhere(i))
        .map(i => ({ src: i.currentSrc || i.src, w: i.naturalWidth, h: i.naturalHeight,
                     cap: ((i.closest('figure') || {}).innerText || i.alt || '').trim().slice(0, 300) }))
        .filter(i => i.w >= 600 && /^https?:/.test(i.src));
      return { title: meta('og:title') || document.title, h1, site: meta('og:site_name'), image: meta('og:image'),
               published: meta('article:published_time') || meta('datePublished') || '', paras, embeds: [...embeds], imgs };
    });
    Object.assign(rec, info);
    for (let y = 0; y < 4; y++) { await page.mouse.wheel(0, 900); await page.waitForTimeout(400); }
    await page.evaluate(() => document.querySelectorAll('img[loading="lazy"]').forEach(i => { i.loading = 'eager'; }));
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(1500);
    await page.addStyleTag({ content: `${HIDE}{display:none !important}` }).catch(() => {});
    const h1 = await page.$('h1');
    if (h1) await h1.scrollIntoViewIfNeeded().catch(() => {});
    await page.evaluate(() => { const h = document.querySelector('h1'); if (h) window.scrollBy(0, h.getBoundingClientRect().top - 140); });
    await page.waitForTimeout(800);
    rec.shot = path.join(shotDir, `${it.id}.png`);
    await page.screenshot({ path: rec.shot, fullPage: false });
  } catch (e) { rec.error = String(e).slice(0, 200); }
  out.push(rec);
  await page.close();
}
await browser.close();
fs.writeFileSync(outFile, JSON.stringify(out, null, 1));
console.log(`pages: ${out.filter(r => !r.error).length}/${out.length} opened`);
