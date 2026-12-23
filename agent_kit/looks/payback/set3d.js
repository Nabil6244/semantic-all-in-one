// payback PLACES: toon-shaded 3D sets with ink outlines, built from parts for each story. Units are metres; y is up.
//   const S = makeSet({ time: 'day' });          // day | dusk | night | rain | overcast; ground: grass | dirt | sand | snow | none
//   S.house({ x: -9, z: -6, wall: '#e9e3d2', roof: '#2f6b4a', door: '#8a3b2a' });  S.fence([[-3,-12],[-3,6]]);
//   S.render(t, { pos: [0, 2, 12], look: [0, 1.4, 0], fov: 38 });                  // call it every frame, then draw the cast
//   S.at(x, z, y = 0) -> { x, y, scale, d }     // screen px of a ground point + the person() scale there (d = distance)
//   S.move(obj, { x, y, z, ry })                // every builder returns its group: move / hide it over t (obj.visible = ...)
import * as THREE from '/agent_kit/lib/three.module.js';
import { P, shade } from './palette.js';

const OUT = 0.035;                                              // ink outline, metres
const TIMES = {
  day:      { top: '#3fa4ee', low: '#d3efff', sun: 2.5, amb: 1.75, sunC: '#fff3d6', dir: [-14, 24, 14], tint: null },
  dusk:     { top: '#5a4a9a', low: '#ffb070', sun: 2.0, amb: 1.25, sunC: '#ffb573', dir: [-24, 9, 10], tint: 'rgba(255,120,40,.10)' },
  night:    { top: '#0a1130', low: '#26376e', sun: 0.8, amb: 0.95, sunC: '#a9c0ff', dir: [12, 22, 10], tint: 'rgba(16,24,80,.30)' },
  rain:     { top: '#525f70', low: '#8e9aa8', sun: 0.9, amb: 1.45, sunC: '#dfe8f2', dir: [-10, 26, 12], tint: 'rgba(40,56,80,.16)' },
  overcast: { top: '#8794a3', low: '#cfd6dc', sun: 1.2, amb: 1.6, sunC: '#f1f3f5', dir: [-10, 26, 12], tint: null },
};

function rnd(seed) { let s = seed * 7919 + 13; return () => ((s = (s * 16807) % 2147483647) / 2147483647); }

export function makeSet({ time = 'day', ground = 'grass', seed = 1, hills = true, size = 90, canvas = null } = {}) {
  if (!canvas) {
    canvas = document.createElement('canvas'); canvas.width = 1920; canvas.height = 1080; canvas.id = 'set3d';
    const cam = document.getElementById('cam') || document.body; cam.insertBefore(canvas, cam.firstChild);
  }
  const T = TIMES[time] || TIMES.day, R = rnd(seed);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1); renderer.setSize(canvas.width, canvas.height, false);
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(38, canvas.width / canvas.height, 0.1, 400);
  scene.add(new THREE.HemisphereLight('#ffffff', '#b9c39a', T.amb));
  const sun = new THREE.DirectionalLight(T.sunC, T.sun); sun.position.set(...T.dir); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -26, right: 26, top: 26, bottom: -26, near: 1, far: 90 });
  sun.shadow.bias = -0.0008; sun.shadow.normalBias = 0.04; scene.add(sun);
  // three flat light steps = the cartoon shading
  const ramp = new THREE.DataTexture(new Uint8Array([150, 205, 255]), 3, 1, THREE.RedFormat);
  ramp.minFilter = ramp.magFilter = THREE.NearestFilter; ramp.needsUpdate = true;
  const inkM = new THREE.MeshBasicMaterial({ color: P.ink, side: THREE.BackSide });
  const plateM = new THREE.MeshBasicMaterial({ color: P.ink }), mats = new Map();

  // ---- drawn textures ----
  function tex(kind, color, rx = 1, ry = 1) {
    const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d'), r = rnd(seed + kind.length * 31);
    g.fillStyle = color; g.fillRect(0, 0, 256, 256); const dk = shade(color, -0.16), lt = shade(color, 0.12);
    if (kind === 'siding') { for (let y = 0; y < 256; y += 32) { g.fillStyle = dk; g.fillRect(0, y, 256, 4); g.fillStyle = lt; g.fillRect(0, y + 4, 256, 3); } }
    else if (kind === 'planks') { for (let x = 0; x < 256; x += 42) { g.fillStyle = [color, lt, shade(color, -0.07)][(x / 42) % 3 | 0]; g.fillRect(x, 0, 42, 256); g.fillStyle = shade(color, -0.4); g.fillRect(x, 0, 4, 256); } }
    else if (kind === 'stone') { g.fillStyle = shade(color, -0.45); g.fillRect(0, 0, 256, 256); for (let y = 0; y < 4; y++) for (let x = -1; x < 4; x++) { g.fillStyle = shade(color, (r() - 0.5) * 0.3); g.fillRect(x * 86 + (y % 2) * 43 + 3, y * 64 + 3, 80, 58); } }
    else if (kind === 'shingle') { for (let y = 0; y < 8; y++) for (let x = -1; x < 8; x++) { g.fillStyle = shade(color, (r() - 0.5) * 0.18); g.fillRect(x * 36 + (y % 2) * 18, y * 32, 34, 30); g.fillStyle = shade(color, -0.35); g.fillRect(x * 36 + (y % 2) * 18, y * 32 + 29, 36, 3); } }
    else if (kind === 'lawn') { g.fillStyle = shade(color, 0.07); g.fillRect(0, 0, 128, 256); g.strokeStyle = dk; g.lineWidth = 2; for (let i = 0; i < 46; i++) { const x = r() * 250, y = r() * 250; g.beginPath(); g.moveTo(x, y); g.lineTo(x + 3, y - 8); g.moveTo(x + 4, y); g.lineTo(x + 9, y - 7); g.stroke(); } }
    else if (kind === 'dirt') { for (let i = 0; i < 60; i++) { g.fillStyle = r() > 0.5 ? dk : lt; g.beginPath(); g.ellipse(r() * 256, r() * 256, 3 + r() * 9, 2 + r() * 4, 0, 0, 7); g.fill(); } }
    else if (kind === 'tile') { g.strokeStyle = dk; g.lineWidth = 5; for (let i = 0; i <= 256; i += 64) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i, 256); g.moveTo(0, i); g.lineTo(256, i); g.stroke(); } }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.anisotropy = 8; return t;
  }
  function mat(color, kind = '', rx = 1, ry = 1, extra = {}) {
    const k = [color, kind, rx.toFixed(1), ry.toFixed(1), JSON.stringify(extra)].join('|');
    if (!mats.has(k)) mats.set(k, new THREE.MeshToonMaterial({ color: kind ? '#ffffff' : color, gradientMap: ramp, ...(kind ? { map: tex(kind, color, rx, ry) } : {}), ...extra }));
    return mats.get(k);
  }
  // ---- meshes with an ink outline ----
  function add(g, geo, m, x, y, z, { ink = true, ry = 0, rx = 0, rz = 0, o = OUT, cast = true } = {}) {
    const me = new THREE.Mesh(geo, m); me.position.set(x, y, z); me.rotation.set(rx, ry, rz); me.castShadow = cast; me.receiveShadow = true;
    if (ink) {
      let og = geo.clone();
      if (geo.type === 'BoxGeometry') { const p = geo.parameters; og = new THREE.BoxGeometry(p.width + 2 * o, p.height + 2 * o, p.depth + 2 * o); }
      else { const pos = og.attributes.position, n = og.attributes.normal; for (let i = 0; i < pos.count; i++) pos.setXYZ(i, pos.getX(i) + n.getX(i) * o, pos.getY(i) + n.getY(i) * o, pos.getZ(i) + n.getZ(i) * o); }
      me.add(new THREE.Mesh(og, inkM));
      const q = geo.type === 'BoxGeometry' && geo.parameters;      // a thin plate on a wall: its back outline is inside the wall, so frame its front
      if (q && q.depth <= 0.2 && q.width > q.depth && q.height > q.depth) { const e = Math.min(o, Math.min(q.width, q.height) * 0.09), f = new THREE.Mesh(new THREE.BoxGeometry(q.width + 2 * e, q.height + 2 * e, q.depth * 0.7), plateM); me.add(f); }
    }
    g.add(me); return me;
  }
  const group = (x = 0, z = 0, ry = 0, y = 0, parent = scene) => { const g = new THREE.Group(); g.position.set(x, y, z); g.rotation.y = ry * Math.PI / 180; parent.add(g); return g; };
  const Box = (w, h, d) => new THREE.BoxGeometry(w, h, d), Cyl = (r1, r2, h, n = 18) => new THREE.CylinderGeometry(r1, r2, h, n);
  function box(o) { const g = group(o.x, o.z, o.ry, o.y); add(g, Box(o.w ?? 1, o.h ?? 1, o.d ?? 1), mat(o.color || P.wood, o.tex || '', o.rx || 1, o.rv || 1), 0, (o.h ?? 1) / 2, 0); return g; }
  function cyl(o) { const g = group(o.x, o.z, o.ry, o.y); add(g, Cyl(o.r2 ?? o.r ?? 0.3, o.r ?? 0.3, o.h ?? 1), mat(o.color || P.stone), 0, (o.h ?? 1) / 2, 0, { rx: o.lie ? Math.PI / 2 : 0 }); return g; }
  function gable(w, d, h) {                                      // a roof prism, ridge along x
    const s = new THREE.Shape(); s.moveTo(-d / 2, 0); s.lineTo(d / 2, 0); s.lineTo(0, h); s.closePath();
    const g = new THREE.ExtrudeGeometry(s, { depth: w, bevelEnabled: false }); g.translate(0, 0, -w / 2); g.rotateY(Math.PI / 2); return g;
  }
  function window_(g, x, y, z, w = 1.1, h = 1.1, lit = time === 'night' || time === 'dusk', ry = 0) {
    const f = group(x, z, ry, y, g); add(f, Box(w + 0.2, h + 0.2, 0.08), mat('#ffffff'), 0, 0, 0);
    add(f, Box(w, h, 0.1), mat(lit ? '#ffd978' : '#8fd0ee', '', 1, 1, lit ? { emissive: '#b57a10' } : {}), 0, 0, 0.02, { ink: false });
    add(f, Box(0.06, h, 0.12), mat('#ffffff'), 0, 0, 0.03, { ink: false }); add(f, Box(w, 0.06, 0.12), mat('#ffffff'), 0, 0, 0.03, { ink: false }); return f;
  }

  // ---- ground, sky, hills ----
  const G = { grass: ['lawn', P.grass], dirt: ['dirt', P.dirt], sand: ['dirt', '#e2c48c'], snow: ['dirt', '#eef4fa'] }[ground];
  if (G) { const m = new THREE.Mesh(new THREE.PlaneGeometry(size * 2, size * 2), mat(G[1], G[0], size / 3, size / 3)); m.rotation.x = -Math.PI / 2; m.receiveShadow = true; scene.add(m); }
  if (hills && ground !== 'none') for (let i = 0; i < 9; i++) {
    const r = 16 + R() * 14, m = new THREE.Mesh(new THREE.SphereGeometry(r, 28, 14), mat(shade(ground === 'snow' ? '#dfe9f2' : '#6fbf4a', (R() - 0.5) * 0.2)));
    m.scale.y = 0.26 + R() * 0.12; m.position.set(-88 + i * 22 + R() * 6, -1, -62 - R() * 16); scene.add(m);
  }
  const clouds = [];
  if (time === 'day' || time === 'dusk') for (let i = 0; i < 8; i++) {
    const g = group(-70 + i * 20 + R() * 9, -72, 0, 21 + R() * 15); const cm = new THREE.MeshBasicMaterial({ color: time === 'day' ? '#ffffff' : '#ffd9c0' });
    for (let k = 0; k < 4; k++) { const b = new THREE.Mesh(new THREE.SphereGeometry(1.5 + R() * 1.5, 14, 10), cm); b.position.set(k * 2.1, R() * 0.7, 0); b.scale.y = 0.66; g.add(b); } clouds.push(g);
  }
  function skyTex() {
    const c = document.createElement('canvas'); c.width = 8; c.height = 256; const g = c.getContext('2d'), l = g.createLinearGradient(0, 0, 0, 256);
    l.addColorStop(0, T.top); l.addColorStop(0.72, T.low); l.addColorStop(1, T.low); g.fillStyle = l; g.fillRect(0, 0, 8, 256);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  }
  scene.background = skyTex();

  // ---- builders (each returns its group) ----
  const S = {
    THREE, scene, camera, group, mat, box, cyl, add: (g, geo, m, x = 0, y = 0, z = 0, o = {}) => add(g || scene, geo, m, x, y, z, o),
    house({ x = 0, z = 0, ry = 0, w = 9, d = 7, h = 3.1, wall = P.siding, roof = P.roof, door = '#8a3b2a', kind = 'siding', porch = true, garage = false, windows = 2, rh = 2.1 } = {}) {
      const g = group(x, z, ry); add(g, Box(w, h, d), mat(wall, kind, w / 3, h / 2.4), 0, h / 2, 0);
      add(g, gable(w + 0.9, d + 1.1, rh), mat(roof, 'shingle', 0.4, 0.4), 0, h, 0);
      const dx = garage ? -w * 0.12 : 0; add(g, Box(1.25, 2.35, 0.1), mat('#ffffff'), dx, 1.2, d / 2 + 0.03); add(g, Box(1.0, 2.15, 0.12), mat(door), dx, 1.1, d / 2 + 0.06);
      add(g, new THREE.SphereGeometry(0.06, 10, 8), mat('#f2c230'), dx + 0.36, 1.1, d / 2 + 0.16, { ink: false });
      const wx = garage ? [-w * 0.36] : windows > 2 ? [-w * 0.38, -w * 0.2, w * 0.22, w * 0.38] : [-w * 0.3, w * 0.3]; wx.forEach((q) => window_(g, q, 1.75, d / 2 + 0.05, 1.3, 1.15));
      [-1, 1].forEach((s) => window_(g, s * (w / 2 + 0.04), 1.75, 0, 1.2, 1.1, undefined, s * 90));
      if (garage) { add(g, Box(w * 0.36, 2.4, 0.1), mat('#f4f1e8'), w * 0.27, 1.2, d / 2 + 0.05); for (let i = 1; i < 4; i++) add(g, Box(w * 0.36, 0.05, 0.12), mat('#b9b4a6'), w * 0.27, i * 0.6, d / 2 + 0.06, { ink: false }); }
      if (porch) { add(g, Box(3.2, 0.24, 1.8), mat('#c9b79a', 'planks', 2, 1), dx, 0.12, d / 2 + 0.9); [-1.45, 1.45].forEach((q) => add(g, Box(0.16, 2.5, 0.16), mat('#ffffff'), dx + q, 1.45, d / 2 + 1.65)); add(g, Box(3.6, 0.16, 2.1), mat(shade(roof, -0.1)), dx, 2.78, d / 2 + 1.0); }
      return g;
    },
    shed({ x = 0, z = 0, ry = 0, w = 4.4, d = 3.6, h = 2.5, wall = P.wood, roof = P.wood2 } = {}) {
      const g = group(x, z, ry); add(g, Box(w, h, d), mat(wall, 'planks', w / 1.6, 1), 0, h / 2, 0); add(g, gable(w + 0.6, d + 0.7, 1.3), mat(roof, 'shingle', 0.5, 0.5), 0, h, 0);
      add(g, Box(1.1, 2.0, 0.1), mat(shade(wall, -0.35)), -w * 0.2, 1.0, d / 2 + 0.04); window_(g, w * 0.26, 1.5, d / 2 + 0.05, 0.9, 0.8); return g;
    },
    barn({ x = 0, z = 0, ry = 0, w = 10, d = 8, h = 4.4, wall = '#b23a2c', roof = '#4a4650', open = true } = {}) {
      const g = group(x, z, ry); add(g, Box(w, h, d), mat(wall, 'planks', w / 1.6, 1), 0, h / 2, 0); const r = gable(d + 0.8, w + 1, 3.2); add(g, r, mat(roof, 'shingle', 0.4, 0.4), 0, h, 0, { ry: Math.PI / 2 });
      add(g, Box(3.6, 3.4, 0.1), mat(open ? '#2a1a12' : shade(wall, -0.2)), 0, 1.7, d / 2 + 0.04); [-1, 1].forEach((s) => add(g, Box(0.22, 3.6, 0.16), mat('#ffffff'), s * 1.9, 1.8, d / 2 + 0.06)); add(g, Box(4.0, 0.22, 0.16), mat('#ffffff'), 0, 3.55, d / 2 + 0.06); return g;
    },
    fence(pts, { color = '#d9b98a', h = 1.7, gap = 0.34, kind = 'planks' } = {}) {
      const g = group();
      for (let i = 1; i < pts.length; i++) {
        const [x0, z0] = pts[i - 1], [x1, z1] = pts[i], L = Math.hypot(x1 - x0, z1 - z0), a = -Math.atan2(z1 - z0, x1 - x0), n = Math.max(1, Math.round(L / gap)), s = group((x0 + x1) / 2, (z0 + z1) / 2, 0, 0, g); s.rotation.y = a;
        if (kind === 'picket' || kind === 'planks') for (let k = 0; k < n; k++) add(s, Box(kind === 'picket' ? 0.16 : gap - 0.03, h - (k % 2) * 0.05, 0.06), mat(shade(color, (R() - 0.5) * 0.1)), -L / 2 + (k + 0.5) * L / n, h / 2, 0, { o: 0.02 });
        [0.3, 0.75].forEach((q) => add(s, Box(L, 0.1, 0.06), mat(shade(color, -0.15)), 0, h * q, -0.07, { ink: false }));
      } return g;
    },
    hedge(pts, { h = 1.4, color = P.leaf } = {}) {
      const g = group(); for (let i = 1; i < pts.length; i++) { const [x0, z0] = pts[i - 1], [x1, z1] = pts[i], L = Math.hypot(x1 - x0, z1 - z0), n = Math.max(1, Math.round(L / 1.0));
        for (let k = 0; k < n; k++) { const q = (k + 0.5) / n; add(g, new THREE.SphereGeometry(0.76 + R() * 0.14, 14, 10), mat(shade(color, (R() - 0.5) * 0.24)), x0 + (x1 - x0) * q, h * 0.5, z0 + (z1 - z0) * q, { o: 0.03 }).scale.set(1, h / 1.35, 0.95); } } return g;
    },
    wall({ x = 0, z = 0, ry = 0, w = 6, h = 1.4, d = 0.5, y = 0, color = P.stone, kind = 'stone' } = {}) { const g = group(x, z, ry, y); add(g, Box(w, h, d), mat(color, kind, w / 1.7, h / 1.1), 0, h / 2, 0); add(g, Box(w + 0.16, 0.14, d + 0.16), mat(shade(color, 0.25)), 0, h + 0.07, 0); return g; },
    tree({ x = 0, z = 0, s = 1, kind = 'round', color = '' } = {}) {
      const g = group(x, z, R() * 360); g.scale.setScalar(s);
      if (kind === 'pine') { add(g, Cyl(0.16, 0.22, 1.2), mat(P.wood2), 0, 0.6, 0); [[1.7, 2.2, 1.9], [1.35, 1.9, 3.0], [0.95, 1.7, 4.1]].forEach(([r, h, y], i) => add(g, new THREE.ConeGeometry(r, h, 9), mat(shade(color || P.pine, i * 0.07)), 0, y, 0)); }
      else { add(g, Cyl(0.18, 0.28, 2.2), mat(P.wood2), 0, 1.1, 0); [[0, 3.2, 0, 1.45], [0.95, 2.7, 0.2, 1.0], [-0.9, 2.8, -0.2, 1.05], [0.1, 2.6, 0.9, 0.95]].forEach(([a, b, c, r], i) => add(g, new THREE.SphereGeometry(r, 16, 12), mat(shade(color || P.leaf, i * 0.06)), a, b, c)); }
      return g;
    },
    patch({ x = 0, z = 0, w = 4, d = 4, y = 0.02, color = '#d9cfbb', kind = 'tile', ry = 0, h = 0.06 } = {}) { const g = group(x, z, ry, y); add(g, Box(w, h, d), mat(color, kind, w / 2.4, d / 2.4), 0, h / 2, 0, { o: 0.02, cast: false }); return g; },
    road({ z = 9, w = 6, color = '#4d525b' } = {}) { const g = group(0, z); add(g, Box(size * 2, 0.05, w), mat(color), 0, 0.03, 0, { ink: false, cast: false }); for (let i = -14; i < 14; i++) add(g, Box(1.6, 0.02, 0.16), mat('#ffd34a'), i * 4, 0.07, 0, { ink: false, cast: false }); add(g, Box(size * 2, 0.16, 1.3), mat('#cfcabd', 'tile', 60, 1), 0, 0.08, -w / 2 - 0.65, { ink: false }); return g; },
    puddle({ x = 0, z = 0, r = 2, color = P.water, y = 0.04, sx = 1.5 } = {}) { const g = group(x, z, 0, y), m = new THREE.Mesh(new THREE.CircleGeometry(r, 40), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.85 })); m.rotation.x = -Math.PI / 2; m.scale.x = sx; g.add(m); return g; },
    pool({ x = 0, z = 0, w = 7, d = 4, color = P.water, deck = '#e6d9bd' } = {}) { const g = group(x, z); add(g, Box(w + 3, 0.12, d + 3), mat(deck, 'tile', w / 2, d / 2), 0, 0.06, 0, { cast: false }); add(g, Box(w + 0.4, 0.16, d + 0.4), mat('#ffffff'), 0, 0.09, 0, { cast: false }); const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshBasicMaterial({ color })); m.rotation.x = -Math.PI / 2; m.position.y = 0.19; g.add(m); g.water = m; return g; },
    hotTub({ x = 0, z = 0, r = 1.5, color = '#7a4a2c', water = P.water } = {}) { const g = group(x, z); add(g, Cyl(r, r, 0.95, 28), mat(color, 'planks', 9, 1), 0, 0.475, 0); add(g, Cyl(r + 0.1, r + 0.1, 0.12, 28), mat('#ece7da'), 0, 0.97, 0); const m = new THREE.Mesh(new THREE.CircleGeometry(r - 0.15, 32), new THREE.MeshBasicMaterial({ color: water })); m.rotation.x = -Math.PI / 2; m.position.y = 1.05; g.add(m); g.water = m; return g; },
    truck({ x = 0, z = 0, ry = 0, color = '#c23b2e', bed = true, stripe = '' } = {}) {
      const g = group(x, z, ry), c = mat(color); add(g, Box(5.2, 0.75, 1.9), c, 0, 0.95, 0); add(g, Box(bed ? 1.9 : 3.0, 0.85, 1.75), c, bed ? 0.35 : -0.2, 1.7, 0);
      [-1, 1].forEach((s) => add(g, Box(bed ? 1.5 : 2.6, 0.55, 0.04), mat('#bfe6f7'), bed ? 0.35 : -0.2, 1.75, s * 0.89, { ink: false })); add(g, Box(0.05, 0.6, 1.5), mat('#bfe6f7'), bed ? 1.31 : 1.31, 1.72, 0, { ink: false });
      if (bed) add(g, Box(1.9, 0.1, 1.5), mat(shade(color, -0.5)), -1.55, 1.34, 0, { ink: false }); if (stripe) [-1, 1].forEach((s) => add(g, Box(5.1, 0.2, 0.04), mat(stripe), 0, 1.0, s * 0.96, { ink: false }));
      [[1.6, 0.95], [-1.6, 0.95], [1.6, -0.95], [-1.6, -0.95]].forEach(([a, b]) => { add(g, Cyl(0.46, 0.46, 0.3, 20), mat('#26262a'), a, 0.46, b, { rx: Math.PI / 2 }); add(g, Cyl(0.2, 0.2, 0.34, 14), mat('#c9ccd2'), a, 0.46, b, { rx: Math.PI / 2, ink: false }); });
      [-0.6, 0.6].forEach((q) => add(g, Box(0.06, 0.2, 0.34), mat('#fff3b0'), 2.62, 1.02, q, { ink: false })); return g;
    },
    mailbox({ x = 0, z = 0, ry = 0, color = '#2f6fd0' } = {}) { const g = group(x, z, ry); add(g, Box(0.12, 1.05, 0.12), mat(P.wood2), 0, 0.52, 0); add(g, Box(0.34, 0.34, 0.62), mat(color), 0, 1.2, 0); add(g, Box(0.04, 0.3, 0.06), mat(P.red), 0.2, 1.42, 0.1, { o: 0.015 }); return g; },
    pipe({ x = 0, y = 0.7, z = 0, ry = 0, r = 0.22, l = 0.9, color = '#2b2d33' } = {}) { const g = group(x, z, ry, y); add(g, Cyl(r, r, l, 20), mat(color), 0, 0, 0, { rx: Math.PI / 2 }); add(g, Cyl(r * 0.76, r * 0.76, 0.02, 20), mat('#050505'), 0, 0, l / 2 + 0.012, { rx: Math.PI / 2, ink: false }); return g; },
    pile({ x = 0, z = 0, n = 46, r = 2.6, h = 1.8, colors = ['#8a5a36', '#6e4527', '#a8764c', '#b9b3a6'] } = {}) { const g = group(x, z); for (let i = 0; i < n; i++) { const q = Math.sqrt(R()), a = R() * 6.28; add(g, Box(1.0 + R() * 1.7, 0.08, 0.2 + R() * 0.12), mat(colors[i % colors.length]), Math.cos(a) * q * r, 0.1 + (1 - q) * h * (0.6 + R() * 0.4), Math.sin(a) * q * r, { ry: R() * 6, rz: (R() - 0.5) * 1.1, o: 0.022 }); } return g; },
    cord(pts, { color = '#ff7a12', r = 0.045 } = {}) { const c = new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(p[0], p[2] ?? 0.06, p[1]))); const g = group(); add(g, new THREE.TubeGeometry(c, 90, r, 8), mat(color), 0, 0, 0, { o: 0.02 }); return g; },
    sign({ x = 0, z = 0, ry = 0, text = 'SIGN', w = 1.7, h = 0.8, y = 1.2, bg = '#ffffff', fg = '#c1261d', posts = true } = {}) {
      const g = group(x, z, ry), c = document.createElement('canvas'); c.width = 512; c.height = Math.round(512 * h / w); const q = c.getContext('2d'); q.fillStyle = bg; q.fillRect(0, 0, 512, c.height); q.fillStyle = fg; q.textAlign = 'center'; q.textBaseline = 'middle';
      const L = String(text).split('\n'), draw = () => { q.fillStyle = bg; q.fillRect(0, 0, 512, c.height); q.fillStyle = fg; let fs = c.height * 0.72 / L.length; q.font = `${fs}px "PB Head"`; while (Math.max(...L.map((l) => q.measureText(l).width)) > 460 && fs > 12) { fs -= 4; q.font = `${fs}px "PB Head"`; } L.forEach((l, i) => q.fillText(l, 256, c.height * (i + 0.5) / L.length + 4)); }; draw();
      const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; document.fonts.load('40px "PB Head"').then(() => { draw(); t.needsUpdate = true; }); add(g, Box(w, h, 0.08), mat(bg), 0, y, 0); const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: t })); m.position.set(0, y, 0.05); g.add(m); if (posts) [-1, 1].forEach((s) => add(g, Box(0.09, y, 0.09), mat(P.wood2), s * w * 0.36, y / 2, -0.09)); return g;
    },
    /** An indoor room open to the camera (+z): floor, back wall, side walls. Use ground: 'none' and time for the light. */
    room({ w = 9, d = 6, h = 3.4, wall = '#d8b98c', floor = '#a9744a', wallKind = '', floorKind = 'planks', window = true, x = 0, z = 0 } = {}) {
      const g = group(x, z), H = h * 3;                              // walls run past the top of the picture: never sky indoors
      add(g, Box(w, 0.1, d), mat(floor, floorKind, w / 2, d / 2), 0, -0.05, 0, { ink: false }); add(g, Box(w, H, 0.1), mat(wall, wallKind, w / 2, H / 2), 0, H / 2, -d / 2, { ink: false, cast: false });
      [-1, 1].forEach((s) => add(g, Box(0.1, H, d), mat(shade(wall, -0.12), wallKind, d / 2, H / 2), s * w / 2, H / 2, 0, { ink: false, cast: false })); add(g, Box(w, 0.2, 0.06), mat('#ffffff'), 0, 0.1, -d / 2 + 0.08, { ink: false }); if (window) window_(g, w * 0.24, 1.95, -d / 2 + 0.08, 1.7, 1.3); return g;
    },
    table({ x = 0, z = 0, ry = 0, w = 2.2, d = 1.1, h = 0.95, color = P.wood } = {}) { const g = group(x, z, ry); add(g, Box(w, 0.12, d), mat(color, 'planks', 2, 1), 0, h, 0); [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([a, b]) => add(g, Box(0.12, h, 0.12), mat(shade(color, -0.2)), a * (w / 2 - 0.12), h / 2, b * (d / 2 - 0.12))); return g; },
    shelves({ x = 0, z = 0, ry = 0, w = 3, h = 2.8, color = '#ee6a1c', stock = ['#d2433a', '#3a7fd2', '#f2c230', '#8d929c', '#3f9a54'] } = {}) { const g = group(x, z, ry); [-1, 1].forEach((s) => add(g, Box(0.12, h, 0.7), mat(color), s * w / 2, h / 2, 0)); for (let k = 0; k < 4; k++) { const y = 0.25 + k * h / 4; add(g, Box(w, 0.08, 0.7), mat(color), 0, y, 0); let q = -w / 2 + 0.3; while (q < w / 2 - 0.25) { const bw = 0.22 + R() * 0.3, bh = 0.2 + R() * 0.28; add(g, Box(bw, bh, 0.42), mat(stock[R() * stock.length | 0]), q + bw / 2, y + 0.04 + bh / 2, 0.05, { o: 0.015 }); q += bw + 0.06; } } return g; },
    counter({ x = 0, z = 0, ry = 0, w = 3, color = '#3f6b52', top = '#e9e4d8' } = {}) { const g = group(x, z, ry); add(g, Box(w, 1.0, 0.8), mat(color), 0, 0.5, 0); add(g, Box(w + 0.1, 0.1, 0.9), mat(top), 0, 1.05, 0); for (let i = 0; i < Math.round(w); i++) add(g, Box(0.8, 0.7, 0.04), mat(shade(color, 0.12)), -w / 2 + 0.5 + i * (w / Math.round(w)), 0.5, 0.42, { o: 0.012 }); return g; },
    move(g, { x, y, z, ry } = {}) { if (x !== undefined) g.position.x = x; if (y !== undefined) g.position.y = y; if (z !== undefined) g.position.z = z; if (ry !== undefined) g.rotation.y = ry * Math.PI / 180; },
    render(t, { pos = [0, 2, 12], look = [0, 1.4, 0], fov = 38, blur = 0 } = {}) {
      camera.fov = fov; camera.position.set(...pos); camera.lookAt(...look); camera.updateProjectionMatrix(); camera.updateMatrixWorld();
      clouds.forEach((c, i) => { c.userData.x ??= c.position.x; c.position.x = c.userData.x + t * (0.25 + (i % 3) * 0.08); });
      canvas.style.filter = blur ? `blur(${blur}px)` : ''; canvas.style.transform = blur ? 'scale(1.03)' : '';
      renderer.render(scene, camera);
    },
    at(x, z, y = 0) {
      const a = new THREE.Vector3(x, y, z).project(camera), b = new THREE.Vector3(x, y, z), up = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion), c = b.clone().add(up.multiplyScalar(1.78)).project(camera);
      const X = (v) => (v.x + 1) / 2 * 1920, Y = (v) => (1 - v.y) / 2 * 1080;
      return { x: X(a), y: Y(a), scale: Math.hypot(X(c) - X(a), Y(c) - Y(a)) / 400, d: b.distanceTo(camera.position), behind: a.z > 1 };
    },
    tint: T.tint, time,
  };
  return S;
}
