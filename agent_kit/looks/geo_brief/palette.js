// geo_brief colours: a dark navy night for drawn places, near-black for briefing cards, one warm amber for "the thing
// we are talking about", red for attacks / damage / the aggressor's land, blue for water / allies / the defender's land.
export const P = {
  night: '#0f1726', night2: '#16213a', sky: '#1b2a46', dusk: '#3a2a3a', horizon: '#c98a5a', fog: '#8d9aab',
  black: '#0a0d12', card: '#141a24', card2: '#1b2331', line: '#2a3446', grid: '#1f2838', mute: '#7d8899', ink: '#e9edf3',
  amber: '#f5b63a', glow: '#ffc65c', yellow: '#f3d34a', red: '#e2463c', redDeep: '#8f2a2c', blue: '#3fa0ff', cyan: '#4fd1ff',
  green: '#45c46a', orange: '#f07a2a',
  land: '#1d2738', land2: '#26324a', water: '#0d1626', border: '#3b4760',
  enemy: '#4a2430', enemyLine: '#c8444a', ally: '#2a4f8f', allyLine: '#5aa8ff', occupied: '#5b2630',
  paper: '#efece4', paperInk: '#1d1f24', paperRule: '#c8c4b8',
  building: '#1a2234', building2: '#222c42', window: '#f2c66b', windowOff: '#2a3447', silhouette: '#0b111c',
};
export const shade = (hex, amt) => {
  const n = parseInt(hex.slice(1), 16), f = (c) => Math.max(0, Math.min(255, Math.round(c + 255 * amt)));
  return '#' + [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(f).map((c) => c.toString(16).padStart(2, '0')).join('');
};
