// payback PLACES: toon-shaded 3D sets with ink outlines, built from parts for each story. Units are metres; y is up.
//   const S = makeSet({ time: 'day' });          // day | dawn | dusk | night | rain | overcast; ground: grass | dirt | sand | snow | none
//   S.house({ x: -9, z: -6, wall: '#e9e3d2', roof: '#2f6b4a', door: '#8a3b2a' });  S.fence([[-3,-12],[-3,6]]);
//   S.render(t, { pos: [0, 2, 12], look: [0, 1.4, 0], fov: 38 });                  // call it every frame, then draw the cast
//   S.at(x, z, y = 0) -> { x, y, scale, d }     // screen px of a ground point + the person() scale there (d = distance)
//   S.car({ kind: 'suv', x, z, ry })  S.garage({ x, z, open: 0, ry })  S.flowers([[x,z],[x,z]])  S.gravel({ x, z })   // real sizes, ready made
//   People drawn with cast() stand IN the place: whatever is nearer to the camera covers them (S.fronts does it, automatic).
//   S.move(obj, { x, y, z, ry })                // every builder returns its group: move / hide it over t (obj.visible = ...)
import * as THREE from '/agent_kit/lib/three.module.js';
import { P, shade } from './palette.js';

const OUT = 0.035;                                              // ink outline, metres
const TIMES = {
  day:      { top: '#3fa4ee', low: '#d3efff', sun: 2.5, amb: 1.75, sunC: '#fff3d6', dir: [-14, 24, 14], tint: null },
  dawn:     { top: '#f08cb8', low: '#ffcf8f', sun: 2.2, amb: 1.5, sunC: '#ffd9a0', dir: [-22, 13, 12], tint: 'rgba(255,170,90,.07)' },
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
    else if (kind === 'leaves') for (let i = 0; i < 90; i++) { g.fillStyle = i % 3 ? shade(color, -0.12) : lt; g.beginPath(); g.ellipse(r() * 256, r() * 256, 11, 5.5, r() * 3, 0, 7); g.fill(); }
    else if (kind === 'tile') { g.strokeStyle = dk; g.lineWidth = 5; for (let i = 0; i <= 256; i += 64) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i, 256); g.moveTo(0, i); g.lineTo(256, i); g.stroke(); } }
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.anisotropy = 8; return t;
  }
  function mat(color, kind = '', rx = 1, ry = 1, extra = {}) {
    const k = [color, kind, rx.toFixed(1), ry.toFixed(1), JSON.stringify(extra)].join('|');
    if (!mats.has(k)) mats.set(k, new THREE.MeshToonMaterial({ color: kind ? '#ffffff' : color, gradientMap: ramp, ...(kind ? { map: tex(kind, color, rx, ry) } : {}), ...extra }));
    return mats.get(k);
  }
  // ---- meshes with an ink outline ----
  // push every corner out by o along ALL the faces that meet there, so the outline has no gaps at a wheel's rim or on a stone
  function swell(geo, o) {
    const pos = geo.attributes.position, n = geo.attributes.normal, at = new Map(), key = (i) => `${pos.getX(i).toFixed(3)},${pos.getY(i).toFixed(3)},${pos.getZ(i).toFixed(3)}`, ks = [];
    for (let i = 0; i < pos.count; i++) { const k = key(i), v = [n.getX(i), n.getY(i), n.getZ(i)], l = at.get(k) || []; ks.push(k); if (!l.some((q) => q[0] * v[0] + q[1] * v[1] + q[2] * v[2] > 0.9)) l.push(v); at.set(k, l); }
    for (let i = 0; i < pos.count; i++) { const v = at.get(ks[i]).reduce((a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], [0, 0, 0]), L = Math.hypot(...v) || 1, m = o * Math.min(1.5, L) / L; pos.setXYZ(i, pos.getX(i) + v[0] * m, pos.getY(i) + v[1] * m, pos.getZ(i) + v[2] * m); }
  }
  function add(g, geo, m, x, y, z, { ink = true, ry = 0, rx = 0, rz = 0, o = OUT, cast = true } = {}) {
    const me = new THREE.Mesh(geo, m); me.userData.part = true; me.position.set(x, y, z); me.rotation.set(rx, ry, rz); me.castShadow = cast; me.receiveShadow = true;
    if (ink) {
      let og = geo.clone();
      if (geo.type === 'BoxGeometry') { const p = geo.parameters; og = new THREE.BoxGeometry(p.width + 2 * o, p.height + 2 * o, p.depth + 2 * o); }
      else swell(og, o);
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
  const garages = [], layers = [], clouds = [];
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
  // ---- cars: a side outline pushed out to the car's width, real glass, lights and wheels that sit in their arches ----
  const TYRE = '#33353c', GLASS = '#a9dcf2';
  function wheel(g, x, z, r) {
    const q = group(x, z, 0, r, g), s = Math.sign(z), w = r * 0.56; add(q, Cyl(r, r, w, 28), mat(TYRE), 0, 0, 0, { rx: Math.PI / 2, o: 0.02 });
    add(q, Cyl(r * 0.62, r * 0.62, 0.05, 24), mat('#c9ced6'), 0, 0, s * w / 2, { rx: Math.PI / 2, o: 0.012 }); add(q, Cyl(r * 0.2, r * 0.2, 0.05, 14), mat('#6d727d'), 0, 0, s * (w / 2 + 0.03), { rx: Math.PI / 2, ink: false });
    for (let i = 0; i < 5; i++) { const a = i * 1.2566; add(q, Box(r * 0.13, r * 0.36, 0.03), mat('#7b818c'), Math.sin(a) * r * 0.38, Math.cos(a) * r * 0.38, s * (w / 2 + 0.025), { rz: -a, ink: false }); }
  }
  function slab(g, pts, w, m, { x = 0, y = 0, z = 0, bevel = 0.05, o = OUT } = {}) {      // pts = [x, y] corners seen from the side
    const s = new THREE.Shape(); pts.forEach(([a, b], i) => (i ? s.lineTo(a, b) : s.moveTo(a, b))); s.closePath();
    const e = new THREE.ExtrudeGeometry(s, { depth: w - 2 * bevel, bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 2 }); e.translate(0, 0, -w / 2 + bevel); return add(g, e, m, x, y, z, { o });
  }
  // glass: a pane plus a slanted shine; quad = its four corners (lower left first), kept for a driver seen through it
  function pane(g, pts, z, col = GLASS) {
    const s = Math.sign(z), p = new THREE.Shape(); pts.forEach(([a, b], i) => (i ? p.lineTo(a, b) : p.moveTo(a, b))); p.closePath(); const geo = new THREE.ShapeGeometry(p); if (s < 0) geo.rotateY(Math.PI), geo.scale(-1, 1, 1);
    const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: time === 'night' ? shade(col, -0.45) : col, side: THREE.DoubleSide })); m.position.z = z; m.userData.part = true; g.add(m);
    const [x0, y0] = pts[0], [x1] = pts[1], y1 = pts[2][1], w = x1 - x0, h = y1 - y0, q = new THREE.Shape(); q.moveTo(x0 + w * 0.3, y0 + 0.02); q.lineTo(x0 + w * 0.42, y0 + 0.02); q.lineTo(x0 + w * 0.62, y1 - 0.02); q.lineTo(x0 + w * 0.5, y1 - 0.02); q.closePath();
    const sh = new THREE.Mesh(new THREE.ShapeGeometry(q), new THREE.MeshBasicMaterial({ color: '#ffffff', transparent: true, opacity: time === 'night' ? 0.16 : 0.5, side: THREE.DoubleSide })); sh.position.z = z + s * 0.006; g.add(sh);
  }
  const lamp = (g, x, y, z, c = '#fff3b0', h = 0.18, w = 0.3) => { add(g, Box(0.07, h, w), mat(c, '', 1, 1, { emissive: c, emissiveIntensity: time === 'night' || time === 'dusk' ? 0.7 : 0.15 }), x, y, z, { o: 0.014 }); };
  // black paint is drawn as charcoal, or the ink lines and the shading disappear in it
  const paint = (c) => { const n = parseInt(c.slice(1), 16), l = 0.3 * (n >> 16 & 255) + 0.59 * (n >> 8 & 255) + 0.11 * (n & 255); return l < 62 ? '#4a4e59' : c; };
  // sizes in metres: a person (1.78) looks over a sedan's roof and is level with an SUV's
  const CARS = {
    sedan:  { L: 4.7, W: 1.82, r: 0.34, ax: [1.42, -1.38], body: [[-2.32, 0.34], [2.3, 0.34], [2.34, 0.66], [2.1, 0.86], [1.0, 0.98], [-1.7, 1.0], [-2.3, 0.94]], cab: [[-1.75, 0.96], [1.02, 0.96], [0.3, 1.44], [-1.1, 1.46]], win: [[[-1.35, 1.0], [-0.42, 1.0], [-0.42, 1.37], [-1.02, 1.37]], [[-0.32, 1.0], [0.72, 1.0], [0.22, 1.37], [-0.32, 1.37]]] },
    suv:    { L: 4.7, W: 1.95, r: 0.4, ax: [1.45, -1.4], body: [[-2.3, 0.42], [2.28, 0.42], [2.32, 0.98], [2.12, 1.14], [-2.3, 1.14]], cab: [[-2.24, 1.1], [1.04, 1.1], [0.72, 1.84], [-2.18, 1.84]], win: [[[-2.02, 1.18], [-1.24, 1.18], [-1.24, 1.7], [-2.02, 1.7]], [[-1.12, 1.18], [-0.3, 1.18], [-0.3, 1.7], [-1.12, 1.7]], [[-0.18, 1.18], [0.84, 1.18], [0.62, 1.7], [-0.18, 1.7]]], spare: true, boxy: true },
    van:    { L: 5.4, W: 2.0, r: 0.38, ax: [1.75, -1.6], body: [[-2.65, 0.4], [2.6, 0.4], [2.66, 0.95], [1.95, 1.16], [1.2, 2.2], [-2.65, 2.24]], cab: null, win: [[[0.35, 1.2], [1.62, 1.2], [1.12, 1.95], [0.35, 1.95]]] },
    pickup: { L: 5.2, W: 1.92, r: 0.42, ax: [1.62, -1.55], body: [[-2.56, 0.46], [2.52, 0.46], [2.56, 0.98], [2.36, 1.14], [-2.56, 1.14]], cab: [[-0.62, 1.1], [1.24, 1.1], [0.72, 1.8], [-0.52, 1.8]], win: [[[-0.4, 1.18], [0.98, 1.18], [0.6, 1.68], [-0.4, 1.68]]], bed: true },
  };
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
    hedge(pts, { h = 1.4, w = 1.1, color = P.leaf } = {}) {        // one soft clipped shape per stretch, leaves drawn on it, a few loose tufts
      const g = group(); for (let i = 1; i < pts.length; i++) { const [x0, z0] = pts[i - 1], [x1, z1] = pts[i], L = Math.hypot(x1 - x0, z1 - z0), q = group((x0 + x1) / 2, (z0 + z1) / 2, 0, 0, g), b = 0.24, X = L / 2 - b + 0.12, n = Math.max(2, Math.round(L / 0.8)); q.rotation.y = -Math.atan2(z1 - z0, x1 - x0);
        const top = Array.from({ length: n + 1 }, (_, k) => [X - 2 * X * k / n, h - b + (k % 2 ? 0.05 : -0.05) + (R() - 0.5) * 0.06]), geo = new THREE.ExtrudeGeometry(new THREE.Shape([[-X, 0], [X, 0], ...top].map(([a, c]) => new THREE.Vector2(a, c))), { depth: w - 2 * b, bevelEnabled: true, bevelSize: b, bevelThickness: b, bevelSegments: 4 }); geo.translate(0, 0, -w / 2 + b);
        const m = mat(color, 'leaves', 0.7, 0.7); add(q, geo, m, 0, 0, 0, { o: 0.03 }); } g.userData.name = 'the hedge'; return g; },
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
    /** A car at its real size, nose towards +x. kind: sedan | suv | van | pickup. text: a word on its sides. g.win = the driver's window: put the
     *  driver there with cast({ ..., in: g }). */
    car({ kind = 'sedan', x = 0, z = 0, y = 0, ry = 0, color = '#3a6ea5', stripe = '', text = '', parent = scene } = {}) {
      const K = CARS[kind] || CARS.sedan, g = group(x, z, ry, y, parent), col = paint(color), c = mat(col), dk = mat(shade(col, -0.3)), W2 = K.W / 2;
      slab(g, K.body, K.W, c); if (K.cab) slab(g, K.cab, K.W - 0.16, c, { bevel: 0.07 });
      const zs = K.cab ? W2 - 0.055 : W2 + 0.012; K.win.forEach((w) => [-1, 1].forEach((s) => pane(g, w, s * zs)));
      const [fx, fy] = K.cab ? K.cab[1] : [1.95, 1.16], [tx, ty] = K.cab ? K.cab[2] : [1.2, 2.2], L = Math.hypot(tx - fx, ty - fy), ang = Math.atan2(ty - fy, tx - fx);
      add(g, Box(L * 0.8, 0.03, K.W - 0.42), mat(time === 'night' ? shade(GLASS, -0.45) : GLASS), (fx + tx) / 2 + 0.05, (fy + ty) / 2 + 0.035, 0, { rz: ang, o: 0.018 });              // windscreen
      const F = K.body[2][0], R = K.body[0][0], by = K.body[0][1];
      [-1, 1].forEach((s) => { lamp(g, F + 0.03, by + 0.42, s * (W2 - 0.3)); lamp(g, R - 0.03, by + 0.46, s * (W2 - 0.22), '#ff5a48', 0.24, 0.16); add(g, Box(0.12, 0.12, 0.2), dk, fx - 0.28, fy + 0.14, s * (W2 + 0.08), { o: 0.014 });      // lights, mirrors
        add(g, Box(K.L * 0.5, 0.05, 0.02), mat(shade(col, 0.28)), -0.1, by + 0.5, s * (W2 + 0.006), { ink: false }); K.win.forEach((w) => add(g, Box(0.16, 0.04, 0.03), mat('#d5d9e0'), w[0][0] + 0.12, K.cab ? K.cab[0][1] - 0.1 : 1.05, s * (W2 + 0.012), { ink: false })); });     // a light line and door handles
      add(g, Box(0.05, 0.2, K.W * 0.42), mat('#2b2d33'), F + 0.03, by + 0.42, 0, { o: 0.012 }); for (const q of [F + 0.06, R - 0.06]) add(g, Box(0.14, 0.16, K.W - 0.06), mat(kind === 'pickup' || kind === 'suv' ? '#c9ced6' : shade(col, -0.35)), q, by + 0.1, 0, { o: 0.018 });
      if (K.bed) { add(g, Box(1.74, 0.05, K.W - 0.3), mat(shade(col, -0.5)), -1.6, 1.15, 0, { ink: false }); [-1, 1].forEach((s) => add(g, Box(1.86, 0.2, 0.09), c, -1.6, 1.2, s * (W2 - 0.06), { o: 0.02 })); add(g, Box(0.09, 0.2, K.W - 0.04), c, -2.5, 1.2, 0, { o: 0.02 }); }
      if (K.spare) add(g, Cyl(0.34, 0.34, 0.18, 24), mat(TYRE), R - 0.13, 1.05, 0, { rz: Math.PI / 2, o: 0.018 });
      if (stripe) [-1, 1].forEach((s) => add(g, Box(K.L * 0.9, 0.16, 0.03), mat(stripe), 0, by + 0.34, s * (W2 + 0.012), { ink: false }));
      K.ax.forEach((a) => [-1, 1].forEach((s) => { const arch = new THREE.Mesh(new THREE.CircleGeometry(K.r * 1.22, 26), new THREE.MeshBasicMaterial({ color: '#1b1c21', side: THREE.DoubleSide })); arch.position.set(a, K.r + 0.04, s * (W2 + 0.012)); g.add(arch); wheel(g, a, s * (W2 - K.r * 0.2), K.r); }));
      if (text) [-1, 1].forEach((s) => { const t = S.sign({ x: 0, z: 0, y: 0, w: 2.3, h: 0.62, text, bg: col, fg: '#ffffff', posts: false }); g.add(t); t.position.set(-1.2, kind === 'van' ? 1.55 : 0.8, s * (W2 + 0.0)); if (s < 0) t.rotation.y = Math.PI; });
      g.win = { quad: K.win[K.win.length - 1], z: zs, front: F }; g.size = [K.L, K.W]; g.userData.name = kind; return g;
    },
    /** The old name for a pickup (bed: true) or a van-like car. */
    truck({ x = 0, z = 0, ry = 0, color = '#c23b2e', bed = true, stripe = '' } = {}) { return S.car({ kind: bed ? 'pickup' : 'suv', x, z, ry, color, stripe }); },
    /** A working truck, nose towards +x. kind: flatbed (g.deck = the height a car stands at: S.car({ ..., parent: g, x: -1.5, y: g.deck })) | claw
     *  (lift 0..1, carry: a group to hang in the claw) | dump (load: stone colour) | garbage | tow | box. About 7.5-8 m long, cab 2.6 m high. */
    bigTruck({ kind = 'flatbed', x = 0, z = 0, ry = 0, color = '#f2b90f', body = '', text = '', lift = 0, carry = null, load = '#a9a398' } = {}) {
      const g = group(x, z, ry), c = mat(paint(color)), W2 = 1.18, r = 0.48, dark = mat('#4a4e59'), bc = mat(paint(body || (kind === 'flatbed' ? '#2f6fd0' : kind === 'dump' ? '#8d929c' : color)));
      add(g, Box(7.6, 0.28, 1.5), dark, -0.3, 0.86, 0);
      slab(g, [[1.75, 0.72], [3.62, 0.72], [3.66, 1.5], [3.42, 2.62], [1.75, 2.66]], W2 * 2, c, { bevel: 0.07 }); const quad = [[2.2, 1.62], [3.36, 1.62], [3.2, 2.34], [2.2, 2.34]]; [-1, 1].forEach((s) => pane(g, quad, s * (W2 + 0.012)));
      add(g, Box(0.92, 0.03, W2 * 2 - 0.4), mat(time === 'night' ? shade(GLASS, -0.45) : GLASS), 3.6, 2.02, 0, { rz: Math.PI / 2 + 0.21, o: 0.02 }); add(g, Box(0.05, 0.42, 1.2), mat('#33353c'), 3.72, 1.18, 0, { o: 0.014 }); add(g, Box(0.24, 0.26, W2 * 2), mat('#c9ced6'), 3.74, 0.72, 0, { o: 0.02 });
      [-1, 1].forEach((s) => { lamp(g, 3.72, 1.16, s * (W2 - 0.26), '#fff3b0', 0.22, 0.28); add(g, Box(0.1, 0.42, 0.2), dark, 3.42, 2.0, s * (W2 + 0.18), { o: 0.014 }); add(g, Box(0.5, 0.06, 0.2), dark, 2.7, 0.62, s * (W2 + 0.02), { o: 0.014 }); add(g, Box(0.2, 0.05, 0.03), mat('#d5d9e0'), 2.3, 1.42, s * (W2 + 0.02), { ink: false }); });
      add(g, Box(0.24, 0.16, 1.0), mat('#ffb000', '', 1, 1, { emissive: '#ff8a00', emissiveIntensity: 0.6 }), 2.7, 2.78, 0, { o: 0.018 });
      if (kind === 'flatbed' || kind === 'tow') { add(g, Box(5.5, 0.14, W2 * 2), bc, -1.35, 1.08, 0); [-1, 1].forEach((s) => add(g, Box(5.5, 0.08, 0.08), mat('#ffffff'), -1.35, 1.19, s * (W2 - 0.04), { o: 0.012 })); add(g, Box(0.12, 0.9, W2 * 2), bc, 1.42, 1.55, 0); g.deck = 1.16; }
      else if (kind === 'dump') { slab(g, [[-4.0, 1.25], [1.35, 1.06], [1.55, 2.2], [-4.1, 2.2]], W2 * 2, bc); for (let i = 0; i < 6; i++) add(g, Box(0.1, 1.0, 0.05), mat(shade(paint(body || '#8d929c'), -0.2)), -3.6 + i * 0.95, 1.7, W2 + 0.02, { ink: false }); if (load) { const m = S.gravel({ r: 1.0, h: 0.8, color: load, parent: g }); m.scale.set(2.4, 1, 1.02); m.position.set(-1.3, 2.1, 0); } }
      else { slab(g, [[-4.0, 1.02], [1.45, 1.02], [1.45, 2.72], [-3.7, 2.72], [-4.1, 2.2]], W2 * 2, bc, { bevel: 0.07 }); [-1, 1].forEach((s) => { for (let i = 0; i < 5; i++) add(g, Box(0.08, 1.4, 0.05), mat(shade(paint(body || color), -0.16)), -3.3 + i * 1.05, 1.86, s * (W2 + 0.02), { ink: false }); add(g, Box(5.2, 0.12, 0.04), mat('#ffffff'), -1.3, 1.2, s * (W2 + 0.03), { ink: false }); }); }
      if (text) [-1, 1].forEach((s) => { const t = S.sign({ y: 0, w: 2.8, h: 0.5, text, bg: '#ffffff', fg: '#20222a', posts: false }); g.add(t); t.position.set(-1.3, kind === 'flatbed' ? 0.9 : 1.75, s * (W2 + 0.06)); if (s < 0) t.rotation.y = Math.PI; });
      if (kind === 'claw') {                                       // the crane stands behind the cab and swings to the camera side
        const arm = group(1.55, 0, 0, 2.7, g), a = 0.35 + lift * 0.55, y1 = 0.7 + Math.sin(a) * 2.7, x1 = -Math.cos(a) * 2.7, x2 = x1 - 1.9, y2 = y1 - 1.3 + lift * 1.1, bar = (p, q, h) => { const L = Math.hypot(q[0] - p[0], q[1] - p[1]); add(arm, Box(L, h, h), mat('#e8a400'), (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, 1.35, { rz: Math.atan2(q[1] - p[1], q[0] - p[0]) }); };
        add(arm, Cyl(0.24, 0.3, 0.8), dark, 0, 0.3, 0.9); add(arm, Box(0.4, 0.3, 0.9), dark, 0, 0.7, 1.05); bar([0, 0.7], [x1, y1], 0.28); bar([x1, y1], [x2, y2], 0.22); [[0, 0.7], [x1, y1], [x2, y2]].forEach(([p, q]) => add(arm, Cyl(0.2, 0.2, 0.36, 18), dark, p, q, 1.35, { rx: Math.PI / 2, o: 0.018 }));
        [-1, 1].forEach((s) => { add(arm, Box(0.12, 0.6, 0.3), dark, x2 + s * 0.28, y2 - 0.36, 1.35, { rz: s * 0.75, o: 0.018 }); add(arm, Box(0.12, 0.5, 0.3), dark, x2 + s * 0.36, y2 - 0.8, 1.35, { rz: -s * 0.45, o: 0.018 }); });
        if (carry) { arm.add(carry); carry.position.set(x2, y2 - 1.85, 1.35); }
      }
      [2.75, -1.9, -3.1].forEach((a) => [-1, 1].forEach((s) => wheel(g, a, s * (W2 - 0.12), r))); g.win = { quad, z: W2 + 0.012, front: 3.7, sill: 1.62 }; g.size = [7.9, W2 * 2.1]; g.userData.name = `${kind} truck`; return g;
    },
    /** A real garage with an inside: open 0 (shut) .. 1 (open); S.garageDoor(g, k) moves the door. A car put at g.inside (S.car({ ...g.inside })) is
     *  hidden when the door is shut. The door faces +z. */
    garage({ x = 0, z = 0, ry = 0, w = 3.8, d = 5.8, h = 2.75, wall = P.siding, roof = P.roof, door = '#f4f1e8', kind = 'siding', open = 0, rh = 1.2 } = {}) {
      const g = group(x, z, ry), m = mat(wall, kind, d / 3, h / 2.4), t = 0.14, dw = w - 0.9, dh = 2.25; [-1, 1].forEach((s) => add(g, Box(t, h, d), m, s * (w / 2 - t / 2), h / 2, 0)); add(g, Box(w, h, t), m, 0, h / 2, -d / 2 + t / 2);
      [-1, 1].forEach((s) => add(g, Box((w - dw) / 2, h, t), mat(wall, kind, 0.3, h / 2.4), s * (w / 2 - (w - dw) / 4), h / 2, d / 2)); add(g, Box(dw, h - dh, t), mat(wall, kind, dw / 3, 0.2), 0, dh + (h - dh) / 2, d / 2); add(g, Box(w - 0.1, 0.05, d), mat('#b5b0a5'), 0, 0.025, 0, { ink: false, cast: false }); add(g, gable(w + 0.5, d + 0.7, rh), mat(roof, 'shingle', 0.4, 0.4), 0, h, 0);
      const p = group(0, d / 2 + 0.02, 0, 0, g); add(p, Box(dw, dh, 0.08), mat(door), 0, dh / 2, 0); for (let i = 1; i < 4; i++) add(p, Box(dw, 0.04, 0.02), mat('#a9a497'), 0, i * dh / 4, 0.05, { ink: false }); add(p, Box(0.3, 0.06, 0.05), mat('#6d727d'), 0, 0.3, 0.07, { ink: false });
      g.door = p; g.dh = dh; g.inside = { x: x + Math.sin(ry * Math.PI / 180) * -0.1, z: z - 0.1, ry: ry - 90 }; g.userData.name = 'garage'; garages.push(g); S.garageDoor(g, open); return g;
    },
    garageDoor(g, k) { g.openK = k; g.door.scale.y = Math.max(0.06, 1 - k); g.door.position.y = g.dh * (1 - Math.max(0.06, 1 - k)); },
    /** A flower border along points: round leafy bushes with blossoms. kind: lavender | mixed | roses | hydrangea; edge: '#b5553a' = a brick edge. */
    flowers(pts, { kind = 'mixed', w = 0.5, edge = '' } = {}) {
      const g = group(), C = { lavender: ['#8b5cd6', '#a77ae8', '#7446c0'], roses: ['#e8342a', '#ff7a8a', '#c2203a'], hydrangea: ['#6d8df0', '#9ab2ff', '#c48be8'], mixed: ['#ff7ab0', '#ffd21f', '#ffffff', '#a77ae8'] }[kind] || ['#ff7ab0', '#ffd21f'];
      for (let i = 1; i < pts.length; i++) { const [x0, z0] = pts[i - 1], [x1, z1] = pts[i], L = Math.hypot(x1 - x0, z1 - z0), n = Math.max(1, Math.round(L / 0.52)), a = -Math.atan2(z1 - z0, x1 - x0) * 180 / Math.PI;
        for (let k = 0; k < n; k++) { const q = (k + 0.5) / n, b = group(x0 + (x1 - x0) * q, z0 + (z1 - z0) * q, a, 0, g), r = w * (0.52 + R() * 0.1);
          add(b, new THREE.SphereGeometry(r, 16, 12), mat(shade(P.leaf, (R() - 0.5) * 0.2)), 0, r * 0.55, 0, { o: 0.022 }).scale.set(1.12, 0.8, 1);
          for (let f = 0; f < 11; f++) { const u = R() * 6.28, v = 0.25 + R() * 1.0, sx = Math.cos(u) * Math.sin(v), sz = Math.sin(u) * Math.sin(v), sy = Math.cos(v), fr = kind === 'hydrangea' ? 0.1 : 0.062 + R() * 0.02; add(b, new THREE.SphereGeometry(fr, 10, 8), mat(C[f % C.length]), sx * r * 1.12, r * 0.55 + sy * r * 0.84, sz * r, { o: 0.011 }).scale.y = kind === 'lavender' ? 1.7 : 1; } }
        if (edge) { const m = Math.round(L / 0.34); for (let k = 0; k < m; k++) { const q = (k + 0.5) / m, nx = (z1 - z0) / L, nz = -(x1 - x0) / L; add(group(x0 + (x1 - x0) * q + nx * w * 0.72, z0 + (z1 - z0) * q + nz * w * 0.72, a, 0, g), Box(0.3, 0.17, 0.2), mat(shade(edge, (R() - 0.5) * 0.16)), 0, 0.085, 0, { o: 0.014 }); } } } return g;
    },
    /** A mound of gravel, sand or mulch: one rounded heap with stones on it. */
    gravel({ x = 0, z = 0, r = 1.6, h = 0.9, color = '#a9a398', parent = scene } = {}) {
      const g = group(x, z, 0, 0, parent), H = (q) => h * Math.pow(Math.max(0, 1 - q * q), 0.8), geo = new THREE.SphereGeometry(1, 36, 16, 0, Math.PI * 2, 0, Math.PI / 2); add(g, geo, mat(color, 'dirt', 5, 2), 0, -0.02, 0).scale.set(r, h, r);
      for (let i = 0; i < 90; i++) { const q = Math.sqrt(R()) * 1.02, a = R() * 6.28, s = 0.05 + R() * 0.075; const st = add(g, new THREE.IcosahedronGeometry(s, 1), mat(shade(color, (R() - 0.42) * 0.5)), Math.cos(a) * q * r, h * Math.sqrt(Math.max(0, 1 - q * q)) + s * 0.15, Math.sin(a) * q * r, { o: 0.009, ry: R() * 6 }); st.scale.y = 0.75; } g.userData.name = 'gravel'; return g;
    },
    cone({ x = 0, z = 0, s = 1 } = {}) { const g = group(x, z); g.scale.setScalar(s); add(g, Box(0.42, 0.05, 0.42), mat('#e85a00'), 0, 0.025, 0, { o: 0.016 }); add(g, Cyl(0.035, 0.16, 0.68, 22), mat('#ff6a00'), 0, 0.39, 0, { o: 0.016 }); add(g, Cyl(0.085, 0.116, 0.17, 22), mat('#ffffff'), 0, 0.44, 0, { ink: false }); g.userData.name = 'cone'; return g; },
    /** Gold posts with a hanging velvet rope along points. */
    velvetRope(pts, { gap = 1.7, color = '#c0182a' } = {}) { const g = group(), P2 = []; for (let i = 1; i < pts.length; i++) { const [x0, z0] = pts[i - 1], [x1, z1] = pts[i], n = Math.max(1, Math.round(Math.hypot(x1 - x0, z1 - z0) / gap)); for (let k = i === 1 ? 0 : 1; k <= n; k++) P2.push([x0 + (x1 - x0) * k / n, z0 + (z1 - z0) * k / n]); }
      P2.forEach(([x, z], i) => { const p = group(x, z, 0, 0, g); add(p, Cyl(0.18, 0.21, 0.05, 20), mat('#c99a14'), 0, 0.025, 0, { o: 0.014 }); add(p, Cyl(0.03, 0.03, 0.95, 12), mat('#f2c230'), 0, 0.5, 0, { o: 0.014 }); add(p, new THREE.SphereGeometry(0.065, 14, 10), mat('#f2c230'), 0, 1.0, 0, { o: 0.014 }); if (i) { const [a, b] = P2[i - 1]; g.add(S.cord([[a, b, 0.9], [(a + x) / 2, (b + z) / 2, 0.6], [x, z, 0.9]], { color, r: 0.035 })); } }); g.userData.name = 'velvet rope'; return g; },
    /** A ladder leaning towards -z (ry turns it): top = the height it reaches, lean = how far its feet stand out. A climber: cast at [x, z + lean * (1 - y / top), y]. */
    ladder({ x = 0, z = 0, ry = 0, top = 4, lean = 1, w = 0.46, color = '#c9ced6' } = {}) { const g = group(x, z, ry), a = Math.atan2(lean, top), L = Math.hypot(top, lean), q = group(0, lean, 0, 0, g); q.rotation.x = -a; [-1, 1].forEach((s) => add(q, Box(0.07, L, 0.09), mat(color), s * w / 2, L / 2, 0, { o: 0.014 })); for (let y = 0.3; y < L - 0.1; y += 0.32) add(q, Box(w, 0.045, 0.06), mat(shade(color, -0.12)), 0, y, 0.01, { o: 0.01 }); g.userData.name = 'the ladder'; return g; },
    /** A raised deck with a glass railing at the front: people stand on it at y = h. */
    deck({ x = 0, z = 0, w = 7, d = 3, h = 2.6, color = '#9a5f35', rail = 1.0, posts = 4 } = {}) { const g = group(x, z); add(g, Box(w, 0.2, d), mat(color, 'planks', w / 1.4, 1), 0, h - 0.1, 0); for (let i = 0; i < posts; i++) add(g, Box(0.2, h - 0.2, 0.2), mat(shade(color, -0.25)), -w / 2 + 0.2 + i * (w - 0.4) / (posts - 1), (h - 0.2) / 2, d / 2 - 0.15);
      const gm = new THREE.MeshBasicMaterial({ color: '#c4ecf7', transparent: true, opacity: 0.38, side: THREE.DoubleSide }) , side = (len, X, Z, ry) => { const q = group(X, Z, ry, h, g), k = Math.max(1, Math.round(len / 1.5)); add(q, Box(len, 0.07, 0.09), mat('#d5d9e0'), 0, rail, 0, { o: 0.014 }); for (let i = 0; i <= k; i++) add(q, Box(0.06, rail, 0.06), mat('#d5d9e0'), -len / 2 + i * len / k, rail / 2, 0, { o: 0.012 }); for (let i = 0; i < k; i++) { const m = new THREE.Mesh(new THREE.PlaneGeometry(len / k - 0.12, rail - 0.16), gm); m.position.set(-len / 2 + (i + 0.5) * len / k, rail / 2, 0); m.userData.part = true; q.add(m); } };
      side(w, 0, d / 2 - 0.06, 0); side(d, -w / 2 + 0.05, 0, 90); side(d, w / 2 - 0.05, 0, 90); g.userData.name = 'the deck'; return g; },
    freezer({ x = 0, y = 0, z = 0, ry = 0, color = '#f2f1ea', rust = true, parent = scene } = {}) { const g = group(x, z, ry, y, parent); add(g, Box(1.25, 0.8, 0.68), mat(color), 0, 0.44, 0); add(g, Box(1.29, 0.1, 0.72), mat(shade(color, -0.1)), 0, 0.89, 0); add(g, Box(0.4, 0.05, 0.05), mat('#8d929c'), 0, 0.8, 0.37, { o: 0.012 }); if (rust) [[-0.42, 0.18], [0.3, 0.3], [0.45, 0.14]].forEach(([a, b]) => add(g, Box(0.14, 0.07, 0.02), mat('#a8682f'), a, b, 0.345, { ink: false })); g.userData.name = 'freezer'; return g; },
    mailbox({ x = 0, z = 0, ry = 0, color = '#2f6fd0' } = {}) { const g = group(x, z, ry); add(g, Box(0.12, 1.05, 0.12), mat(P.wood2), 0, 0.52, 0); add(g, Box(0.34, 0.34, 0.62), mat(color), 0, 1.2, 0); add(g, Box(0.04, 0.3, 0.06), mat(P.red), 0.2, 1.42, 0.1, { o: 0.015 }); return g; },
    pipe({ x = 0, y = 0.7, z = 0, ry = 0, r = 0.22, l = 0.9, color = '#2b2d33' } = {}) { const g = group(x, z, ry, y); add(g, Cyl(r, r, l, 20), mat(color), 0, 0, 0, { rx: Math.PI / 2 }); add(g, Cyl(r * 0.76, r * 0.76, 0.02, 20), mat('#050505'), 0, 0, l / 2 + 0.012, { rx: Math.PI / 2, ink: false }); return g; },
    pile({ x = 0, z = 0, n = 46, r = 2.6, h = 1.8, colors = ['#8a5a36', '#6e4527', '#a8764c', '#b9b3a6'] } = {}) { const g = group(x, z); for (let i = 0; i < n; i++) { const q = Math.sqrt(R()), a = R() * 6.28; add(g, Box(1.0 + R() * 1.7, 0.08, 0.2 + R() * 0.12), mat(colors[i % colors.length]), Math.cos(a) * q * r, 0.1 + (1 - q) * h * (0.6 + R() * 0.4), Math.sin(a) * q * r, { ry: R() * 6, rz: (R() - 0.5) * 1.1, o: 0.022 }); } return g; },
    cord(pts, { color = '#ff7a12', r = 0.045 } = {}) { const c = new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(p[0], p[2] ?? 0.06, p[1]))); const g = group(); add(g, new THREE.TubeGeometry(c, 90, r, 8), mat(color), 0, 0, 0, { o: 0.02 }); return g; },
    sign({ x = 0, z = 0, ry = 0, text = 'SIGN', w = 1.7, h = 0.8, y = 1.2, bg = '#ffffff', fg = '#c1261d', posts = true } = {}) {
      const g = group(x, z, ry), c = document.createElement('canvas'); c.width = 512; c.height = Math.round(512 * h / w); const q = c.getContext('2d'); q.fillStyle = bg; q.fillRect(0, 0, 512, c.height); q.fillStyle = fg; q.textAlign = 'center'; q.textBaseline = 'middle';
      const L = String(text).split('\n'), draw = () => { q.fillStyle = bg; q.fillRect(0, 0, 512, c.height); q.fillStyle = fg; let fs = c.height * 0.72 / L.length; q.font = `${fs}px "PB Head"`; while (Math.max(...L.map((l) => q.measureText(l).width)) > 460 && fs > 12) { fs -= 4; q.font = `${fs}px "PB Head"`; } L.forEach((l, i) => q.fillText(l, 256, c.height * (i + 0.5) / L.length + 4)); }; draw();
      const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; window.sceneReady = Promise.all([window.sceneReady, document.fonts.load('40px "PB Head"').then(() => { draw(); t.needsUpdate = true; })]);   // no picture before the sign has its real letters
       add(g, Box(w, h, 0.08), mat(bg), 0, y, 0); const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: t })); m.position.set(0, y, 0.05); g.add(m); if (posts) [-1, 1].forEach((s) => add(g, Box(0.09, y, 0.09), mat(P.wood2), s * w * 0.36, y / 2, -0.09)); return g;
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
      camera.fov = fov; camera.position.set(...pos); camera.lookAt(...look); camera.far = 400; camera.updateProjectionMatrix(); camera.updateMatrixWorld();
      clouds.forEach((c, i) => { c.userData.x ??= c.position.x; c.position.x = c.userData.x + t * (0.25 + (i % 3) * 0.08); });
      canvas.style.filter = blur ? `blur(${blur}px)` : ''; canvas.style.transform = blur ? 'scale(1.03)' : '';
      renderer.shadowMap.needsUpdate = true; renderer.render(scene, camera); scene.updateMatrixWorld(); S.frame = (S.frame || 0) + 1;
    },
    /** Distance of a point along the view: what decides who covers whom. */
    depth(x, y, z) { return -new THREE.Vector3(x, y, z).applyMatrix4(camera.matrixWorldInverse).z; },
    /** The parts of the place that stand nearer to the camera than each depth and overlap its box, drawn on see-through layers:
     *  want = [{ d, box: [x0, y0, x1, y1] px }] -> a canvas or null for each. cast() lays them over the person at that depth. */
    fronts(want) {
      const parts = []; scene.traverse((m) => { if (m.isMesh && m.userData.part) parts.push(m); });
      const v = new THREE.Vector3(), info = parts.map((m) => { m.geometry.boundingBox || m.geometry.computeBoundingBox(); const b = m.geometry.boundingBox; let near = 1e9, top = -1e9, x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (let i = 0; i < 8; i++) { v.set(i & 1 ? b.max.x : b.min.x, i & 2 ? b.max.y : b.min.y, i & 4 ? b.max.z : b.min.z).applyMatrix4(m.matrixWorld); top = Math.max(top, v.y); v.applyMatrix4(camera.matrixWorldInverse); const d = -v.z; near = Math.min(near, d); if (d < 0.15) { x0 = y0 = -1e4; x1 = y1 = 1e4; } else { v.applyMatrix4(camera.projectionMatrix); const X = (v.x + 1) * 960, Y = (1 - v.y) * 540; x0 = Math.min(x0, X); x1 = Math.max(x1, X); y0 = Math.min(y0, Y); y1 = Math.max(y1, Y); } }
        return { near, top, x0, y0, x1, y1 }; });
      const all = []; scene.traverse((m) => { if (m.isMesh) all.push([m, m.visible]); }); const out = [], bg = scene.background; let drew = false;
      want.forEach((w, i) => {
        const hit = parts.filter((m, k) => { const q = info[k]; return q.top > 0.3 && q.near < w.d - 0.02 && q.x1 > w.box[0] && q.x0 < w.box[2] && q.y1 > w.box[1] && q.y0 < w.box[3]; });
        if (!hit.length) { out.push(null); return; }
        const kin = new Set(hit.map((m) => m.parent)); parts.forEach((m, k) => { if (kin.has(m.parent) && m.parent !== scene && info[k].near < w.d - 0.02 && info[k].top > 0.3 && !hit.includes(m)) hit.push(m); });   // whole fence, so its planks keep their own outlines
        all.forEach(([m]) => { m.layers.mask = 0; }); hit.forEach((m) => m.traverse((q) => { q.layers.mask = 1; }));
        scene.background = null; renderer.shadowMap.autoUpdate = false; camera.far = w.d; camera.updateProjectionMatrix(); renderer.setClearColor(0, 0); renderer.render(scene, camera); drew = true;
        const c = (layers[i] ||= Object.assign(document.createElement('canvas'), { width: 1920, height: 1080 })), g = c.getContext('2d'); g.clearRect(0, 0, 1920, 1080); g.drawImage(canvas, 0, 0, 1920, 1080);
        c.style.cssText = `position:absolute;left:0;top:0;width:1920px;height:1080px;filter:${canvas.style.filter || 'none'};transform:${canvas.style.transform || 'none'}`; out.push(c);
      });
      if (drew) { all.forEach(([m]) => { m.layers.mask = 1; }); scene.background = bg; camera.far = 400; camera.updateProjectionMatrix(); renderer.render(scene, camera); renderer.shadowMap.autoUpdate = true; }
      return out;
    },
    /** The name of a solid thing a person at (x, z) would be standing inside of, or ''. */
    inside(x, z, h = 0) {                                             // h = how high the person stands (a deck, a ladder)
      const v = new THREE.Vector3(); let hit = ''; scene.traverse((m) => { if (hit || !m.isMesh || !m.userData.part) return; m.geometry.boundingBox || m.geometry.computeBoundingBox(); const b = m.geometry.boundingBox, w = v.set(0, 0, 0).applyMatrix4(m.matrixWorld);
        if (Math.hypot(w.x - x, w.z - z) > 14) return; const hi = new THREE.Box3().copy(b).applyMatrix4(m.matrixWorld); if (hi.max.y < h + 0.32 || hi.min.y > h + 1.7) return;
        const y = Math.max(hi.min.y, h + 0.33) * 0.5 + Math.min(hi.max.y, h + 1.6) * 0.5, p = new THREE.Vector3(x, y, z).applyMatrix4(m.matrixWorld.clone().invert()), pad = -0.02; if (p.x > b.min.x - pad && p.x < b.max.x + pad && p.y >= b.min.y && p.y <= b.max.y && p.z > b.min.z - pad && p.z < b.max.z + pad) { let q = m; while (q && !q.userData.name) q = q.parent; hit = q ? q.userData.name : 'a wall or a prop'; if (h > 0.3 && hit === 'the ladder') hit = ''; } }); return hit;
    },
    /** The driver's window of a car as four screen points, on the side the camera sees; null when it is seen from behind. */
    window(g) {
      const w = g.win; if (!w) return null; const c = camera.position.clone(), L = g.worldToLocal(c), s = L.z >= 0 ? 1 : -1, W = (x, y) => g.localToWorld(new THREE.Vector3(x, y, s * w.z)), px = (p) => { const q = p.clone().project(camera); return [(q.x + 1) * 960, (1 - q.y) * 540]; };
      const q = w.quad, mx = (q[0][0] + q[1][0]) / 2 + 0.08, sill = W(mx, q[0][1]), top = W(mx, q[2][1]); return { pts: q.map(([a, b]) => px(W(a, b))), at: [sill.x, sill.z], sill: sill.y, h: top.y - sill.y, d: S.depth(sill.x, sill.y, sill.z), side: Math.abs(L.z) > 0.4 * Math.abs(L.x - q[0][0]) };
    },
    garages,
    at(x, z, y = 0) {
      const a = new THREE.Vector3(x, y, z).project(camera), b = new THREE.Vector3(x, y, z), up = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion), c = b.clone().add(up.multiplyScalar(1.78)).project(camera);
      const X = (v) => (v.x + 1) / 2 * 1920, Y = (v) => (1 - v.y) / 2 * 1080;
      return { x: X(a), y: Y(a), scale: Math.hypot(X(c) - X(a), Y(c) - Y(a)) / 400, d: b.distanceTo(camera.position), behind: a.z > 1 };
    },
    tint: T.tint, time,
  };
  window.PB_SET = S; return S;
}
