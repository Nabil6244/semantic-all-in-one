// Runs inside the hidden browser. Builds ONE map from /spec.json and exposes
// window.renderFrame(t): evaluates the shared camera + imagery selection for
// time t (seconds), draws that exact frame, and resolves with a JPEG (base64)
// once every tile for it is on screen.
import * as maplibregl from '/maplibre/maplibre-gl.mjs';
import { createCamera, metersPerPixel, frameWidthKm, easings } from '/lib/camera.mjs';
import { selectLayers } from '/lib/imagery.mjs';
import { createOverlay } from '/lib/draw.mjs';
import { freezeWindows } from '/lib/events.mjs';
import { Grid, resolveRamp, imageSize, renderGridRGBA, mercY } from '/lib/raster.mjs';
import { FILL_ROLES } from '/lib/style.mjs';
import { lifeAlpha } from '/lib/anim.mjs';
import { createGfx, drawGfx } from '/gfx/lib/render.mjs';   // gfx-core: universal templates (charts, facts, text styles)
import { footageWindows, shiftedEvent } from '/lib/hybrid.mjs';

const clamp01 = (v) => Math.max(0, Math.min(1, v));

/** A picture/clip frame from the local server. One dropped request ("Failed to fetch") or a frame not written yet must
 *  not end a long render: retry a few times, then name the picture in the error. */
async function fetchBitmap(url) {
  let last = null;
  for (let attempt = 0; attempt < 5; attempt++) {
    if (attempt) await new Promise((r) => setTimeout(r, 300 * attempt));
    try {
      const res = await fetch(url, { cache: 'no-store' });
      if (res.ok) return await createImageBitmap(await res.blob());
      last = `HTTP ${res.status}`;
      if (res.status === 404 && attempt >= 2) break;   // really missing: stop early
    } catch (err) { last = String((err && err.message) || err); }
  }
  throw new Error(`picture ${url} could not be loaded (${last})`);
}

async function setup() {
  const spec = await (await fetch('/spec.json')).json();
  const W = spec.width, H = spec.height;
  // 4K export: the layout stays W x H (camera, zoom, card positions are unchanged); every frame has R times the pixels.
  const R = spec.pixel_scale || 1;
  const providers = spec.providers; // coarse -> fine, resolved by the renderer
  const byId = Object.fromEntries(providers.map((p) => [p.id, p]));
  const imagery = spec.imagery;
  const camera = createCamera({ camera: spec.camera, width: W, height: H, duration: spec.duration, freeze: freezeWindows(spec.events) });
  await document.fonts.load("800 40px PakMapSans");
  if ((spec.events || []).some((e) => e.type === 'map_template')) { await document.fonts.load("800 40px GfxSans"); await document.fonts.load("600 40px GfxSerif"); await document.fonts.load("italic 500 40px GfxSerif"); }
  const overlays = spec.overlays || {};
  const tokens = spec.tokens || {};
  const offline = spec.imagery_enabled === false; // tests: no tiles, flat colour instead
  // Tilted 3D terrain shots (owner, 2026-12-02: livelier map): windows [{t_in, t_out, pitch, bearing, rate, exaggeration}]
  // planned by hybrid.compile on mountain / coast beats. None = the flat top-down map exactly as before.
  const TILTS = ((spec.hybrid && spec.hybrid.tilts) || spec.tilts || []).filter((w) => w && w.t_out > w.t_in);
  const TILT_RAMP_S = 1.6;
  // a city close-up window (buildings: true) also dives in to its own zoom while it tilts, so the 3D buildings read
  const BUILDINGS = spec.buildings_ready === true && TILTS.some((w) => w.buildings);

  // ---- tile protocol: fetch from the local cache server; optionally key out black "no data" ----
  const clearPng = await (async () => {
    const c = new OffscreenCanvas(1, 1);
    c.getContext('2d').clearRect(0, 0, 1, 1);
    return (await c.convertToBlob({ type: 'image/png' })).arrayBuffer();
  })();
  async function keyBlack(blob) {
    const bmp = await createImageBitmap(blob);
    const c = new OffscreenCanvas(bmp.width, bmp.height), g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(bmp, 0, 0);
    const img = g.getImageData(0, 0, c.width, c.height), d = img.data;
    for (let i = 0; i < d.length; i += 4) {
      const lum = d[i] + d[i + 1] + d[i + 2];
      if (lum < 18) d[i + 3] = 0;
      else if (lum < 54) d[i + 3] = Math.round(((lum - 18) / 36) * 255);
    }
    g.putImageData(img, 0, 0);
    return (await c.convertToBlob({ type: 'image/png' })).arrayBuffer();
  }
  // A tile is one of three things: imagery, legitimately none (404: outside the layer's coverage, drawn transparent as
  // before), or a download that failed (503). A failed tile is never drawn transparent -- that left black land in the
  // video. It is drawn from the best lower-resolution imagery there is: the same layer one zoom level coarser (and
  // so on), else a coarser layer. Only when nothing at all can be shown does the render stop (renderFrame).
  const tileStats = { failed: 0, invalid: 0, fromParent: 0, fromCoarserLayer: 0, missing: [] };
  window.__tileStats = tileStats;
  // A downloaded tile that cannot be decoded is not imagery. Nor is an all-black tile from a layer with no "no data"
  // black (Blue Marble covers the whole globe; its darkest real tiles, deep ocean, never go below r+g+b of about 24, so
  // "every pixel under 12" leaves a wide margin). A layer whose black means "no data" (Landsat) keeps its black tiles:
  // they are legitimate and keyed out as before.
  async function validTile(blob, provider) {
    let bmp;
    try { bmp = await createImageBitmap(blob); } catch { return false; }
    if (provider?.blackIsNodata) return true;
    const c = new OffscreenCanvas(32, 32), g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(bmp, 0, 0, 32, 32);
    const d = g.getImageData(0, 0, 32, 32).data;
    for (let i = 0; i < d.length; i += 4) if (d[i] + d[i + 1] + d[i + 2] >= 12) return true;
    return false;
  }
  const invalidTiles = new Set();   // tiles that stayed invalid after a fresh download: failed for the rest of the render
  const RAW_TILES = new Set(['aws_terrarium', 'ofm_buildings']);   // elevation / vector tiles: not pictures to check
  async function getTile(id, z, x, y) {
    const key = `${id} ${z}/${x}/${y}`;
    if (invalidTiles.has(key)) return { failed: true };
    for (const refetch of [false, true]) {   // an invalid tile is downloaded once more, bypassing the cached copy
      const res = await fetch(`/tile/${id}/${z}/${x}/${y}${refetch ? '?refetch=1' : ''}`).catch(() => null);
      if (!res || !res.ok) return res && res.status === 404 ? { none: true } : { failed: true };
      const blob = await res.blob();
      if (RAW_TILES.has(id)) return { blob };
      if (await validTile(blob, byId[id])) return { blob };
    }
    invalidTiles.add(key);
    tileStats.invalid++;
    return { failed: true };
  }
  // The part of an ancestor tile (k levels up) that covers tile x/y, enlarged to a full tile.
  async function cropAncestor(blob, k, x, y) {
    const bmp = await createImageBitmap(blob), n = 1 << k, s = bmp.width / n;
    const c = new OffscreenCanvas(bmp.width, bmp.height), g = c.getContext('2d');
    g.imageSmoothingQuality = 'high';
    g.drawImage(bmp, (x % n) * s, (y % n) * s, s, s, 0, 0, bmp.width, bmp.height);
    return c.convertToBlob({ type: 'image/png' });
  }
  async function fallbackTile(p, z, x, y) {
    for (let k = 1; k <= z; k++) {   // same layer, coarser zoom
      const r = await getTile(p.id, z - k, x >> k, y >> k);
      if (r.blob) { tileStats.fromParent++; return { blob: await cropAncestor(r.blob, k, x, y), from: p }; }
      if (r.none) break;   // the layer has nothing here at all: try a coarser layer
    }
    for (let i = providers.findIndex((q) => q.id === p.id) - 1; i >= 0; i--) {   // providers run coarse -> fine
      const q = providers[i];
      for (let k = Math.max(0, z - q.maxNativeZoom); k <= z; k++) {
        const r = await getTile(q.id, z - k, x >> k, y >> k);
        if (r.blob) { tileStats.fromCoarserLayer++; return { blob: k ? await cropAncestor(r.blob, k, x, y) : r.blob, from: q }; }
        if (r.none) break;
      }
    }
    return null;
  }
  // terrarium elevation 0 m is rgb(128,0,0): a terrain tile that cannot be had is drawn flat, never a hole 32 km deep
  const flatDem = await (async () => {
    const c = new OffscreenCanvas(256, 256), g2 = c.getContext('2d');
    g2.fillStyle = 'rgb(128,0,0)'; g2.fillRect(0, 0, 256, 256);
    return (await c.convertToBlob({ type: 'image/png' })).arrayBuffer();
  })();
  maplibregl.addProtocol('pkt', async (params) => {
    const m = params.url.match(/^pkt:\/\/([\w-]+)\/(\d+)\/(\d+)\/(\d+)/);
    if (!m) return { data: clearPng };
    const [id, z, x, y] = [m[1], Number(m[2]), Number(m[3]), Number(m[4])];
    if (id === 'aws_terrarium') {
      const r = await getTile(id, z, x, y);
      return { data: r.blob ? await r.blob.arrayBuffer() : flatDem };
    }
    if (id === 'ofm_buildings') {   // a building tile that cannot be had is simply empty: that block has no 3D buildings
      const r = await getTile(id, z, x, y);
      return { data: r.blob ? await r.blob.arrayBuffer() : new ArrayBuffer(0) };
    }
    let tile = await getTile(id, z, x, y), from = byId[id];
    if (tile.none) return { data: clearPng };
    if (tile.failed) {
      tileStats.failed++;
      tile = byId[id] ? await fallbackTile(byId[id], z, x, y) : null;
      if (!tile) { tileStats.missing.push(`${id} ${z}/${x}/${y}`); return { data: clearPng }; }
      from = tile.from;
    }
    return { data: from?.blackIsNodata ? await keyBlack(tile.blob) : await tile.blob.arrayBuffer() };
  });

  // ---- style: one raster layer per provider, graded the same way ----
  const g = imagery.grade || {};
  const sources = {}, layers = [{ id: 'space', type: 'background', paint: { 'background-color': offline ? '#3b5d3a' : '#03070d' } }];
  if (!offline) {
    for (const p of providers) {
      // tileSize / R: at pixel_scale 2 MapLibre fetches tiles one zoom level finer, so the imagery is sharper, not just enlarged
      sources[p.id] = { type: 'raster', tiles: [`pkt://${p.id}/{z}/{x}/{y}`], tileSize: p.tileSize / R, minzoom: 0, maxzoom: p.maxNativeZoom };
      layers.push({ id: `img-${p.id}`, type: 'raster', source: p.id, layout: { visibility: 'none' }, paint: {
        'raster-fade-duration': 0, 'raster-opacity': 1,
        'raster-saturation': g.saturation ?? 0, 'raster-contrast': g.contrast ?? 0,
        'raster-brightness-min': g.brightness_min ?? 0, 'raster-brightness-max': g.brightness_max ?? 1,
        'raster-hue-rotate': g.hue_rotate ?? 0 } });
    }
  }
  const map = new maplibregl.Map({
    container: 'map',
    style: {
      version: 8, sources, layers,
      // every value is set per frame from t; MapLibre's default 300 ms paint transition only delayed 'idle', never changed the frame
      transition: { duration: 0, delay: 0 },
      // globe when far out, ordinary flat map when close, blended in between
      projection: spec.flat_only ? { type: 'mercator' }
        : { type: ['interpolate', ['linear'], ['zoom'], 4, 'vertical-perspective', 6, 'mercator'] },
    },
    interactive: false, attributionControl: false, fadeDuration: 0, maxZoom: BUILDINGS ? Math.max(16, ...TILTS.map((w) => (w.zoom || 0) + 1)) : 14, maxPitch: TILTS.length ? 70 : 0,
    canvasContextAttributes: { preserveDrawingBuffer: true, antialias: true },
  });
  await new Promise((resolve, reject) => { map.once('load', resolve); map.once('error', (e) => reject(e.error || e)); });

  // ---- vector overlays: country borders + translucent fills ----
  const fills = overlays.fills || [];
  if (overlays.borders || fills.length) {
    map.addSource('countries', { type: 'geojson', data: '/data/countries.geojson' });
    fills.forEach((f, i) => {
      map.addLayer({ id: `fill-${i}`, type: 'fill', source: 'countries', filter: ['in', ['get', 'iso'], ['literal', f.iso]],
        paint: { 'fill-color': tokens[f.color] || f.color || '#DF2721', 'fill-opacity': 0, 'fill-antialias': true } });
    });
    if (overlays.borders) {
      map.addLayer({ id: 'borders', type: 'line', source: 'countries', layout: { 'line-join': 'round' },
        paint: { 'line-color': '#ffffff', 'line-opacity': 0.92, 'line-width': ['interpolate', ['linear'], ['zoom'], 1, 0.7, 4, 1.6, 8, 2.6] } });
    }
  }

  // ---- fill events (translucent regions with an outline), timed like any other layer ----
  const hold = spec.hybrid && spec.hybrid.pause_overlays ? footageWindows(spec.events || []) : []; // Hybrid Map: map layers' clocks stop under footage
  const fillEvents = (spec.events || []).filter((e) => e.type === 'fill');
  const OUTLINE_DRAW_S = 1.4;   // how long an outline takes to go round its region
  const countriesData = fillEvents.some((e) => !e.polys && e.outline !== false) ? await (await fetch('/data/countries.geojson')).json() : null;
  function countryPolys(iso) {
    const want = new Set([].concat(iso || []));
    const out = [];
    for (const f of (countriesData && countriesData.features) || []) {
      if (!want.has(f.properties && f.properties.iso)) continue;
      const gm = f.geometry || {};
      if (gm.type === 'Polygon') out.push(gm.coordinates);
      else if (gm.type === 'MultiPolygon') out.push(...gm.coordinates);
    }
    return out;
  }
  function outlineGradient(e, prog) {
    // the region's own colour (owner, 2026-12-02): a white trace vanished into the white country borders under it
    const c = e.outline_color || e.color || FILL_ROLES[e.role || 'primary'] || '#ffffff', p = Math.max(0.001, Math.min(0.999, prog));
    return ['step', ['line-progress'], c, p, 'rgba(0,0,0,0)'];
  }
  const outlineDrawn = new Map();
  // A country fill uses the one shared 'countries' source (its filter picks the country): a source per fill loaded the whole
  // world's shapes once per fill, and the hundreds of fills of a 40-minute Hybrid film crashed every map browser (Target crashed).
  fillEvents.forEach((e) => {
    const colour = e.color || FILL_ROLES[e.role || 'primary'];
    if (e.polys) {
      map.addSource(`fe-${e.id}`, { type: 'geojson', data: { type: 'Feature', geometry: { type: 'MultiPolygon', coordinates: e.polys } } });
    } else if (!map.getSource('countries')) {
      map.addSource('countries', { type: 'geojson', data: '/data/countries.geojson' });
    }
    const source = e.polys ? `fe-${e.id}` : 'countries';
    const filter = e.polys ? undefined : ['in', ['get', 'iso'], ['literal', e.iso]];
    map.addLayer({ id: `fe-${e.id}`, type: 'fill', source, ...(filter ? { filter } : {}), paint: { 'fill-color': colour, 'fill-opacity': 0, 'fill-antialias': true } }, map.getLayer('borders') ? 'borders' : undefined);
    if (e.outline !== false) {
      // the outline traces itself round the region before the fill comes in (owner, 2026-12-02): its own small source of
      // the region's rings as lines, with line metrics so a gradient can cut it at the drawn length
      const rings = (e.polys || countryPolys(e.iso)).flatMap((poly) => poly);
      map.addSource(`fe-ol-${e.id}`, { type: 'geojson', lineMetrics: true, data: { type: 'Feature', geometry: { type: 'MultiLineString', coordinates: rings } } });
      map.addLayer({ id: `fe-line-${e.id}`, type: 'line', source: `fe-ol-${e.id}`, layout: { 'line-join': 'round', 'line-cap': 'round' }, paint: { 'line-gradient': outlineGradient(e, 0.001), 'line-opacity': 0, 'line-width': ['interpolate', ['linear'], ['zoom'], 1, 2, 6, 4.5] } }, map.getLayer('borders') ? 'borders' : undefined);
    }
  });

  // ---- 3D terrain for the tilted shots ----
  if (TILTS.length && !offline) {
    map.addSource('dem', { type: 'raster-dem', tiles: ['pkt://aws_terrarium/{z}/{x}/{y}'], encoding: 'terrarium', tileSize: 256, maxzoom: 12 });
    map.addLayer({ id: 'relief', type: 'hillshade', source: 'dem', layout: { visibility: 'none' },
      paint: { 'hillshade-exaggeration': 0.35, 'hillshade-shadow-color': '#0b1a24', 'hillshade-highlight-color': '#fff6e0', 'hillshade-accent-color': '#0b1a24' } },
      map.getLayer('borders') ? 'borders' : undefined);
  }
  if (BUILDINGS && !offline) {
    map.addSource('ofm', { type: 'vector', tiles: ['pkt://ofm_buildings/{z}/{x}/{y}'], minzoom: 0, maxzoom: 14, tileSize: 512 });
    map.addLayer({ id: 'buildings3d', type: 'fill-extrusion', source: 'ofm', 'source-layer': 'building', minzoom: 12.5, layout: { visibility: 'none' },
      paint: { 'fill-extrusion-color': '#ece6da', 'fill-extrusion-opacity': 0, 'fill-extrusion-vertical-gradient': true,
        'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 8], 'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0] } });
  }
  let buildingsGrow = null;
  let terrainOn = null;
  function tiltAt(t) {
    for (const w of TILTS) {
      if (t <= w.t_in || t >= w.t_out) continue;
      const ramp = Math.min(w.ramp ?? TILT_RAMP_S, (w.t_out - w.t_in) / 2);
      const k = easings.inOut(clamp01(Math.min(t - w.t_in, w.t_out - t) / ramp));
      return { k, w, pitch: (w.pitch ?? 50) * k, bearing: ((w.bearing ?? 0) + (w.rate ?? 2.5) * (t - w.t_in)) * k };
    }
    return null;
  }
  function applyTilt(t) {
    const tl = offline ? null : tiltAt(t);
    const want = tl ? (tl.w.exaggeration ?? 1.5) : null;
    if (TILTS.length && !offline && want !== terrainOn) {
      map.setTerrain(want ? { source: 'dem', exaggeration: want } : null);
      map.setLayoutProperty('relief', 'visibility', want ? 'visible' : 'none');
      terrainOn = want;
    }
    if (tl && map.getLayer('relief')) map.setPaintProperty('relief', 'hillshade-exaggeration', 0.35 * tl.k);
    if (map.getLayer('buildings3d')) {
      const g = tl && tl.w.buildings ? Math.round(tl.k * 50) / 50 : 0;   // the buildings rise out of the map with the tilt
      if (g !== buildingsGrow) {
        map.setLayoutProperty('buildings3d', 'visibility', g > 0 ? 'visible' : 'none');
        if (g > 0) {
          map.setPaintProperty('buildings3d', 'fill-extrusion-height', ['*', ['coalesce', ['get', 'render_height'], 8], g]);
          map.setPaintProperty('buildings3d', 'fill-extrusion-base', ['*', ['coalesce', ['get', 'render_min_height'], 0], g]);
          map.setPaintProperty('buildings3d', 'fill-extrusion-opacity', 0.9);
        }
        buildingsGrow = g;
      }
    }
    return tl;
  }

  // ---- value overlays (colour-ramp rasters from data, clipped to a region) ----
  const valueOverlays = (spec.events || []).filter((e) => e.type === 'value_overlay');
  for (const e of valueOverlays) {
    const g = e.grid, bin = atob(g.b64), bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const values = g.type === 'i16' ? new Int16Array(bytes.buffer) : new Float32Array(bytes.buffer);
    const grid = new Grid({ west: g.west, south: g.south, east: g.east, north: g.north, cols: g.cols, rows: g.rows, values, nodata: g.nodata });
    const [w, s, ee, n] = e.bbox, size = imageSize(e.bbox, (e.max_px ?? 1800) * R), cv = document.createElement('canvas');
    cv.width = size.width; cv.height = size.height;
    const cx = cv.getContext('2d'), img = cx.createImageData(size.width, size.height);
    img.data.set(renderGridRGBA(grid, e.bbox, resolveRamp(e.ramp, e.min, e.max), size));
    cx.putImageData(img, 0, 0);
    if (e.clip_rings) {
      const y0 = mercY(n), y1 = mercY(s);
      cx.globalCompositeOperation = 'destination-in'; cx.fillStyle = '#000'; cx.beginPath();
      for (const poly of e.clip_rings) for (const ring of poly) ring.forEach(([lon, lat], i) => {
        const x = ((lon - w) / (ee - w)) * size.width, y = ((mercY(lat) - y0) / (y1 - y0)) * size.height;
        i ? cx.lineTo(x, y) : cx.moveTo(x, y);
      });
      cx.fill('evenodd');
    }
    map.addSource(`vo-${e.id}`, { type: 'image', url: cv.toDataURL('image/png'), coordinates: [[w, n], [ee, n], [ee, s], [w, s]] });
    map.addLayer({ id: `vo-${e.id}`, type: 'raster', source: `vo-${e.id}`, layout: { visibility: 'none' }, paint: { 'raster-opacity': 0, 'raster-fade-duration': 0, 'raster-resampling': 'linear' } }, map.getLayer('borders') ? 'borders' : undefined);
  }

  // ---- 2D compositing canvas: map -> ocean lift -> (debug HUD) -> JPEG ----
  const out = document.createElement('canvas');
  const OW = W * R, OH = H * R;   // the output frame in pixels
  out.width = OW; out.height = OH;
  const ctx = out.getContext('2d');
  const mapCanvas = map.getCanvas();
  const hudFont = `600 ${Math.round(OH * 0.022)}px monospace`;
  // The overlay works in output pixels (it scales its 1920x1080 design by height / 1080 itself); map points are in layout px.
  const overlay = createOverlay({
    spec: R === 1 ? spec : { ...spec, width: OW, height: OH }, ctx, gfx: { createGfx, drawGfx },
    project: (lon, lat) => { const p = map.project([lon, lat]); return p ? { x: p.x * R, y: p.y * R } : null; },
    unproject: (x, y) => map.unproject([x / R, y / R]),
    fetchMedia: (id, frame) => fetchBitmap(frame == null ? `/media/${id}` : `/media/${id}/${frame}`),
  });

  function applyState(t, c) {
    const mpp = metersPerPixel(c.lat, c.zoom);
    const sel = selectLayers(providers, mpp, c.lat, imagery);
    if (!offline) {
      for (const s of sel) {
        const id = `img-${s.id}`;
        map.setLayoutProperty(id, 'visibility', s.opacity > 0 ? 'visible' : 'none');
        if (s.opacity > 0) map.setPaintProperty(id, 'raster-opacity', s.opacity);
      }
    }
    for (const e of fillEvents) {
      const tin = shiftedEvent(e, t, hold).t_in;
      const draws = e.outline !== false;
      // with an outline the fill waits until the line is half way round, so the region is drawn, then filled
      const a = lifeAlpha(t, draws ? tin + OUTLINE_DRAW_S * 0.5 : tin, e.t_out, e.fade_in ?? 0.4, 0.3);
      map.setPaintProperty(`fe-${e.id}`, 'fill-opacity', a * (e.opacity ?? 0.45));
      if (draws) {
        const la = lifeAlpha(t, tin, e.t_out, 0.15, 0.3);
        const prog = Math.round(easings.out(clamp01((t - tin) / OUTLINE_DRAW_S)) * 400) / 400;
        if (outlineDrawn.get(e.id) !== prog) { map.setPaintProperty(`fe-line-${e.id}`, 'line-gradient', outlineGradient(e, prog)); outlineDrawn.set(e.id, prog); }
        map.setPaintProperty(`fe-line-${e.id}`, 'line-opacity', la * 0.95);
      }
    }
    for (const e of valueOverlays) {
      const a = lifeAlpha(t, shiftedEvent(e, t, hold).t_in, e.t_out, e.fade_in ?? 0.6, 0.4) * (e.opacity ?? 0.8);
      map.setLayoutProperty(`vo-${e.id}`, 'visibility', a > 0 ? 'visible' : 'none');
      if (a > 0) map.setPaintProperty(`vo-${e.id}`, 'raster-opacity', a);
    }
    fills.forEach((f, i) => {
      const k = easings.out(clamp01((t - (f.t ?? 0)) / Math.max(0.01, f.dur ?? 0.3)));
      map.setPaintProperty(`fill-${i}`, 'fill-opacity', (f.opacity ?? 0.5) * k);
    });
    return { sel, mpp };
  }

  // The frame is captured when the map is idle (every tile drawn). The 45 s check no longer captures whatever is on
  // screen: a slow tile (retries, then fallbacks) can take longer than that, and capturing then left an empty area.
  // Past 45 s the frame waits on while tiles are still loading, and the render stops with a clear error after
  // map_ready_timeout_s (default 10 min) rather than capture a half-drawn map.
  const READY_LIMIT_MS = (spec.map_ready_timeout_s ?? 600) * 1000;
  const waitDrawn = () => new Promise((resolve, reject) => {
    const started = performance.now();
    let timer;
    const onIdle = () => { clearTimeout(timer); resolve(); };
    const check = () => {
      if (map.areTilesLoaded()) { map.off('idle', onIdle); resolve(); return; }   // drawable: every tile is in
      if (performance.now() - started >= READY_LIMIT_MS) {
        map.off('idle', onIdle);
        reject(new Error(`the map imagery for this frame was still loading after ${Math.round(READY_LIMIT_MS / 1000)} s, so the render stopped rather than capture a half-drawn map. Check the internet connection and render again.`));
        return;
      }
      timer = setTimeout(check, Math.min(45000, Math.max(1000, READY_LIMIT_MS - (performance.now() - started))));
    };
    timer = setTimeout(check, Math.min(45000, READY_LIMIT_MS));
    map.once('idle', onIdle);
    map.triggerRepaint();
  });

  // drawFrame(t) draws frame t and starts its JPEG encode in the background (canvas.toBlob: the same encoder and quality as
  // toDataURL, run off the main thread); takeFrame() hands back the oldest encoded frame. The renderer asks for frame t's
  // JPEG while frame t+1 is being drawn, so the encode no longer adds to each frame's time. renderFrame(t) is both at once.
  const encoded = [];
  const toBase64 = (blob) => new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).slice(String(r.result).indexOf(',') + 1));
    r.onerror = () => reject(r.error || new Error('could not read the encoded frame'));
    r.readAsDataURL(blob);
  });
  window.drawFrame = async (t) => {
    await composeFrame(t);
    encoded.push(new Promise((resolve, reject) => out.toBlob((b) => (b ? resolve(b) : reject(new Error('the frame could not be encoded'))), 'image/jpeg', 0.92)).then(toBase64));
  };
  window.takeFrame = async () => {
    if (!encoded.length) throw new Error('no frame was drawn');
    return encoded.shift();
  };
  // Every piece of a render (lib/segments.mjs) starts with the map's tile memory empty, however the pieces are shared out:
  // MapLibre's cache of tiles seen earlier can change a few pixels of a later fly-to, so a piece drawn by another renderer
  // (or reused from the last render) would not be exactly the frames one renderer makes without this.
  window.freshStart = () => {
    for (const id of Object.keys(map.style.tileManagers || {})) map.style._clearSource(id);
  };
  window.renderFrame = async (t) => {
    await composeFrame(t);
    return out.toDataURL('image/jpeg', 0.92).slice('data:image/jpeg;base64,'.length);
  };

  async function composeFrame(t) {
    const c = camera.at(t);
    const tl = applyTilt(t);
    const close = tl && tl.w.zoom && BUILDINGS;
    const zoom = close ? c.zoom + (Math.max(c.zoom, tl.w.zoom) - c.zoom) * tl.k : c.zoom;
    // a city close-up glides to its own place (the beat's city) as it dives, and back to the camera's path as it rises
    let lon = c.lon, lat = c.lat;
    if (close && tl.w.lon != null && tl.w.lat != null) {
      const dl = ((tl.w.lon - c.lon + 540) % 360) - 180;
      const kc = clamp01(tl.k * 1.6);   // over the city first, then the last of the dive: never a sweep at street level
      lon = c.lon + dl * kc; lat = c.lat + (tl.w.lat - c.lat) * kc;
    }
    map.jumpTo({ center: [((lon + 540) % 360) - 180, lat], zoom, pitch: tl ? tl.pitch : 0, bearing: tl ? tl.bearing : 0 });
    const { sel } = applyState(t, zoom === c.zoom ? c : { ...c, zoom, lat });   // the imagery follows a close-up's own zoom
    await waitDrawn();
    if (tileStats.missing.length) {
      throw new Error(`map imagery could not be downloaded for ${tileStats.missing.length} tile(s) (e.g. ${tileStats.missing[0]}) and no lower-resolution imagery was available to stand in, so the render stopped rather than draw black land. Check the internet connection and render again.`);
    }
    ctx.globalCompositeOperation = 'source-over';
    // The globe leaves the sky around it transparent, and this canvas keeps the previous frame. Clear it first, or a zoom-out
    // (smaller globe each frame) shows the earlier, larger globes through the gap as rippled bands.
    ctx.fillStyle = '#03070d';
    ctx.fillRect(0, 0, OW, OH);
    ctx.drawImage(mapCanvas, 0, 0, OW, OH);
    if (imagery.ocean_lift && !offline) {
      ctx.globalCompositeOperation = 'lighten';
      ctx.fillStyle = imagery.ocean_lift;
      ctx.fillRect(0, 0, OW, OH);
      ctx.globalCompositeOperation = 'source-over';
    }
    await overlay.prepare(t);
    overlay.draw(t);
    if (spec.debug_hud) {
      ctx.font = hudFont; ctx.textBaseline = 'top';
      const lines = [`t ${t.toFixed(2)}s  zoom ${c.zoom.toFixed(2)}  frame ${frameWidthKm(c.lat, c.zoom, W).toFixed(0)} km`,
        sel.map((s) => `${s.id.replace('nasa_', '')} ${(s.opacity * 100).toFixed(0)}%`).join('  ')];
      lines.forEach((ln, i) => { ctx.fillStyle = 'rgba(0,0,0,0.6)'; ctx.fillRect(10, 10 + i * OH * 0.03, ctx.measureText(ln).width + 12, OH * 0.03); ctx.fillStyle = '#fff'; ctx.fillText(ln, 16, 12 + i * OH * 0.03); });
    }
  }
  window.__ready = true;
}

setup().catch((err) => { window.__error = String((err && err.message) || err); });
