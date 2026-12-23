import { makeSet } from '/agent_kit/looks/payback/set3d.js';
import { LOOKS } from '/agent_kit/looks/payback/actor.js';
export const GUS = { ...LOOKS.hero };
export const PRESTON = { ...LOOKS.richguy, top: 'robe', color: '#6b2f8a', trim: '#ffd21f' };
export const DRY = { ...LOOKS.richguy };
export const TUB = [5.2, 1.2];
export const CORD = [[3.8, 1.4], [2.6, 2.3], [1.2, 1.2], [-0.4, 2.2], [-2.2, 1.0], [-3.6, 1.9], [-4.6, 0.2], [-4.6, -1.2]];
export function yard(time, { lights = false, water, steam = true } = {}) {
  const S = makeSet({ time });
  S.house({ x: -8.4, z: -5, w: 8.4, wall: '#efe2bf', roof: '#2f6b4a', door: '#a8432f' });
  S.house({ x: 9.5, z: -7, w: 12, h: 3.8, wall: '#f4f2ee', roof: '#343846', door: '#17181d', windows: 4 });
  S.hedge([[0, -9], [0, -0.4]]); S.patch({ x: 5.4, z: 1, w: 8, d: 6 });
  S.tree({ x: -14, z: -1, s: 1.25 }); S.tree({ x: 2.4, z: -11, kind: 'pine', s: 1.5 }); S.tree({ x: 17, z: -4, s: 1.2 }); S.tree({ x: -3, z: -13, s: 1.4 });
  S.tub = S.hotTub({ x: TUB[0], z: TUB[1], water: water || '#2fb6e4' });
  S.cord(CORD); S.bulbs = [];
  if (lights) for (let i = 0; i < 15; i++) { const g = S.group(1.5 + i * 0.62, -1.6, 0, 3.0 - Math.sin(i / 14 * 3.14) * 0.5); S.add(g, new S.THREE.SphereGeometry(0.1, 10, 8), new S.THREE.MeshBasicMaterial({ color: ['#ffd21f', '#ff6a5a', '#5ad1ff', '#8dff7a'][i % 4] }), 0, 0, 0, { o: 0.02 }); S.bulbs.push(g); }
  return S;
}
/** The outdoor wall of Gus's house with the outlet (close insert). */
export function outletWall(time) {
  const S = makeSet({ time, hills: false }); S.box({ x: 0, z: -0.3, w: 8, h: 4, d: 0.4, color: '#efe2bf', tex: 'siding', rx: 3, rv: 2 });
  S.box({ x: 0, z: -0.06, y: 0.86, w: 0.5, h: 0.6, d: 0.1, color: '#c9ccd2' }); return S;
}
export function timerBox(S, on) { const g = S.group(0, 0.04, 0, 0.92); S.add(g, new S.THREE.BoxGeometry(0.34, 0.46, 0.16), S.mat('#2b2f3a'), 0, 0.2, 0.05); S.add(g, new S.THREE.CylinderGeometry(0.12, 0.12, 0.05, 24), S.mat('#ffffff'), 0, 0.28, 0.14, { rx: Math.PI / 2, o: 0.012 }); g.hand = S.add(g, new S.THREE.BoxGeometry(0.02, 0.1, 0.02), S.mat('#e8342a'), 0, 0.31, 0.18, { ink: false }); g.led = S.add(g, new S.THREE.SphereGeometry(0.028, 12, 8), new S.THREE.MeshBasicMaterial({ color: on ? '#4dff6a' : '#e8342a' }), 0, 0.08, 0.14, { o: 0.01 }); return g; }
