// fed_case colours: near-black charcoal for every card, one warm yellow for tags, numbers and the key word, red for the
// bad thing (false, stolen, charged, the last item of a list), cream paper for subject files, verdicts and documents.
export const P = {
  black: '#0c0c0d', char: '#151517', char2: '#1d1d20', line: '#2c2c31', mute: '#8a8a90', ink: '#f1efe9', white: '#ffffff',
  yellow: '#f5c518', yellowInk: '#16130a', red: '#e0322b', redDeep: '#8e1d1a', cream: '#ece7dc', creamInk: '#1a1a1c',
  creamRule: '#cfc8b8', highlight: 'rgba(245, 214, 60, .55)', blue: '#3b82f6',
  land: '#1a1a1d', land2: '#232327', water: '#0d0d0f', border: '#34343a',
};
export const shade = (hex, amt) => {
  const n = parseInt(hex.slice(1), 16), f = (c) => Math.max(0, Math.min(255, Math.round(c + 255 * amt)));
  return '#' + [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(f).map((c) => c.toString(16).padStart(2, '0')).join('');
};
