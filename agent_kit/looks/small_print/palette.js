// small_print colours: aged paper, warm brown-black ink, muted vintage map pastels, one red for the key fact.
export const P = {
  paper: '#e9e1cd', paper2: '#ddd3bb', paperDark: '#cfc4a8', card: '#f5f1e6', ink: '#2b2621', mute: '#7d7466', rule: '#b9ae96',
  red: '#b8372d', redSoft: '#d9786c', gold: '#c99a2e', yellow: '#efd36a', hl: '#f1dc7a', blue: '#2f5e93', blueSoft: '#7ea3c7',
  green: '#4f7f3f', navy: '#33496b',
  // vintage political map
  sea: '#a9c6d3', seaDeep: '#93b3c3', land: '#e7d9b5', border: '#8b7f68',
  mapYellow: '#e4cd6b', mapPink: '#dc9c92', mapTan: '#d6b98a', mapLilac: '#bfaed3', mapGreen: '#a9bf86', mapBlue: '#9cb5d4',
  // places
  sky: '#b9ccd6', skyLow: '#dfe3dc', dusk: '#e8b38a', night: '#2e3a55', grass: '#93a364', grassDark: '#7d8d54', soil: '#8a7a5a',
  mountain: '#8f9aa5', mountainDark: '#76828e', snow: '#f4f2ec', ice: '#eef1f2', wood: '#7a5a3e', woodDark: '#5a4230',
  wall: '#ecdcb8', column: '#e4d2aa', carpet: '#a8322c', panel: '#3e5478', panelDark: '#33476a', brick: '#8a5a44',
  skin: '#f1c9a2', skinShade: '#ddb08a', skinDark: '#b98a64', skinDarkShade: '#a07450',
};
export const shade = (hex, amt) => {
  const n = parseInt(hex.slice(1), 16), f = (c) => Math.max(0, Math.min(255, Math.round(c + 255 * amt)));
  return '#' + [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(f).map((c) => c.toString(16).padStart(2, '0')).join('');
};
