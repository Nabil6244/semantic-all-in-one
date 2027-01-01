// payback painted cast: paint pose sheets with Flow (pictures only). Called by agent_kit/paint_cast.py; the Flow server must be up.
//   node agent_kit/paint_sheets.mjs job.json     job = { id, raw, sheets: [{ name, prompt, refs: [], tall: false }] }  (tall = a 9:16 picture)
// One result line per sheet: SHEET <name> <path> | MISSING <name>. Exit 4 = Flow is busy with another job (nothing was sent: a new
// GENERATE would stop that job).
import WebSocket from '../flow-engine/node_modules/ws/wrapper.mjs';
import fs from 'node:fs';

const job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
fs.mkdirSync(job.raw, { recursive: true });
const ws = new WebSocket('ws://127.0.0.1:8787/ws');
let state = null, accounts = [], last = '', onMsg = () => {};
ws.on('message', (d) => { let m; try { m = JSON.parse(String(d)); } catch { return; } const s = m.state || m; if (typeof s.running === 'boolean') state = s.running; if (m.accounts) accounts = m.accounts;
  for (const a of m.accounts || []) { const g = a.progress || {}, line = `${a.label}: ${g.status} ${g.message || ''}`; if (g.status && g.status !== 'idle' && line !== last) { last = line; console.log('FLOW', line.slice(0, 200)); } }
  onMsg(m); });
ws.on('close', () => { console.log('ERROR the Flow engine closed while painting; finished sheets are kept'); process.exit(5); });
await new Promise((ok, bad) => { ws.on('open', ok); ws.on('error', bad); });
for (let i = 0; i < 20 && state === null; i++) await new Promise((r) => setTimeout(r, 250));
if (state !== false) { console.log(state ? 'BUSY Flow is making something else; nothing was sent' : 'BUSY Flow did not say it is free; nothing was sent'); process.exit(4); }
// sheets with the same references go together; one GENERATE at a time
// Flow accounts never used for sheets, by exact label (owner 2026-12-24: skip Account 3). FLOW_SKIP_ACCOUNTS="A,B" changes the list, "" clears it.
const SKIP = new Set((process.env.FLOW_SKIP_ACCOUNTS ?? 'Account 3').split(',').map((x) => x.trim()).filter(Boolean));
if (!accounts.some((a) => a.authenticated && !SKIP.has(a.label))) { console.log(`ERROR no signed-in Flow account left after skipping ${[...SKIP].join(', ')}; nothing was sent`); process.exit(3); }     // an empty list would mean "use them all"
// Flow mode as the app's Settings -> Flow picks it (paint_cast.py passes FLOW_PAINT_MODE): agent = many pictures in one request.
const MODE = ['agent', 'ui', 'rpc'].includes(process.env.FLOW_PAINT_MODE) ? process.env.FLOW_PAINT_MODE : 'ui';
console.log(`FLOW mode ${MODE}`);
const groups = new Map(); for (const s of job.sheets) { const k = JSON.stringify([s.refs || [], !!s.tall]); groups.set(k, [...(groups.get(k) || []), s]); }
let ok = 0;
for (const [k, list] of groups) {
  const [refs, tall] = JSON.parse(k), got = {}, seen = {}, raw = `${job.raw}/run-${Date.now()}`; fs.mkdirSync(raw, { recursive: true }); let done = false;
  onMsg = (m) => {
    if (m.type === 'PROMPT_RESULT' && Number.isInteger(m.index)) { seen[m.index] = true; const p = m.path || (m.paths || [])[0]; if (p && !got[m.index]) got[m.index] = p; }
    if (m.generateError) { console.log('ERROR', String(m.generateError).slice(0, 200)); done = true; }
    if (m.type === 'GENERATE_DONE' && Object.keys(seen).length >= list.length) done = true;
    if (Object.keys(got).length >= list.length) done = true;
  };
  ws.send(JSON.stringify({ type: 'GENERATE', prompts: list.map((s) => s.prompt.replace(/\s*\n\s*/g, ' ')).join('\n'), settings: {
    mediaKind: 'image', model: 'BELUGA', aspectRatio: tall ? 'IMAGE_ASPECT_RATIO_PORTRAIT' : 'IMAGE_ASPECT_RATIO_LANDSCAPE', imageCount: 1, autoDownload: true, outputDir: raw, folder: job.id,
    generationMode: MODE /* agent batches many; ui one by one; rpc paints, then its download is often refused (HTTP 401) */, ...(refs.length ? { referenceImages: refs } : {}), delayMin: 2, delayMax: 4, refreshFrequency: 50 }, accountIds: accounts.filter((a) => a.authenticated && !SKIP.has(a.label)).slice(0, MODE === 'agent' ? Math.max(1, Math.ceil(list.length / 8)) : list.length).map((a) => a.id) }));     // no more accounts than needed: each extra one waits its 20 s turn for nothing (agent: ~8 pictures per account request)
  const end = Date.now() + 15 * 60 * 1000; while (!done && Date.now() < end) await new Promise((r) => setTimeout(r, 500));
  list.forEach((s, i) => { if (got[i] && fs.existsSync(got[i])) { ok++; console.log(`SHEET ${s.name} ${got[i]}`); } else console.log(`MISSING ${s.name}`); });
  for (let i = 0; i < 60 && state; i++) await new Promise((r) => setTimeout(r, 500));       // the engine is free again before the next group
}
ws.removeAllListeners('close'); ws.close(); process.exit(ok === job.sheets.length ? 0 : 3);
