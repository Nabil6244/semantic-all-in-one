// payback colours: bright suburban cartoon. shade(hex, amt): amt < 0 darker, > 0 lighter.
export const P = {
  ink: '#15130f', white: '#ffffff', paper: '#fdfbf4', yellow: '#ffd21f', yellow2: '#ff9d0a', red: '#e8342a', red2: '#a3140f',
  green: '#1f8a4c', blue: '#2f6fd0', navy: '#10131c', mute: '#7d7a72',
  grass: '#63c132', grass2: '#4ea626', dirt: '#a9744a', mud: '#6d5136', sky: '#59b8f5', sky2: '#c9ecff', wood: '#9a5f35', wood2: '#6e3f22',
  stone: '#8d929c', siding: '#e9e3d2', roof: '#5b5560', water: '#2fb6e4', leaf: '#3f9a34', pine: '#1f6d3a',
};
export function shade(hex, amt) {
  const n = parseInt(hex.slice(1), 16), f = (v) => Math.round(amt < 0 ? v * (1 + amt) : v + (255 - v) * amt);
  return '#' + [n >> 16 & 255, n >> 8 & 255, n & 255].map((v) => Math.max(0, Math.min(255, f(v))).toString(16).padStart(2, '0')).join('');
}
