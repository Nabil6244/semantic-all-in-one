// prep_desk host: the money_desk host (same suited mustache man), drawing £ instead of $, plus prep-story people.
//   import { host, hostAt, OUTFITS } from '/agent_kit/looks/prep_desk/host.js';
import { host, hostAt, OUTFITS as MD_OUTFITS, setCurrency, FACES, MARKS, POSES, ITEMS } from '../money_desk/host.js';
import { setCurrency as mdCurrency } from '../money_desk/md.js';

setCurrency('£');
mdCurrency('£');

export const OUTFITS = {
  ...MD_OUTFITS,
  neighbour: { suit: '#7d8a4e', suitDark: '#5c6638', tie: '#7d8a4e', hair: '#3a2416', hairDark: '#24160d', stache: '' },
  mum: { suit: '#2f6fd6', suitDark: '#1f4fa8', tie: '#fff', hair: '#a0522d', hairDark: '#7a3e22', skin: '#f3c6a0', stache: '', long: true },
  grandad: { suit: '#6b5a45', suitDark: '#4f4232', tie: '#7d8a4e', hair: '#e6e8ec', hairDark: '#c3c9d2', stache: '#d9dde3', skin: '#f1c9a5' },
  gran: { suit: '#8e5c9e', suitDark: '#6c4479', tie: '#fff', hair: '#e6e8ec', hairDark: '#c3c9d2', skin: '#f1c9a5', stache: '', long: true },
  soldier: { suit: '#5c6638', suitDark: '#454d2a', tie: '#5c6638', hair: '#2a1d17', hairDark: '#1a110c', stache: '' },
  warden: { suit: '#f2b632', suitDark: '#c98c12', tie: '#2f6fd6', hair: '#1d1712', hairDark: '#0f0b08', skin: '#c98d5e', skinShade: '#b07a4e', stache: '' },
};
// prep things the right hand can hold (with pose 'hold' or 'present'): item: 'torch' | 'candle' | 'radio' | 'tin' | 'water'
const INK = '#1a2236', ink = (w = 5) => `stroke="${INK}" stroke-width="${w}" stroke-linejoin="round"`;
ITEMS.torch = (t) => `<g transform="translate(0 -40) rotate(-60)"><path d="M30 -16 L160 -60 Q176 0 160 60 L30 16Z" fill="#ffd75e" opacity="${(0.35 + 0.05 * Math.sin(t * 9)).toFixed(2)}"/>` +
  `<rect x="-60" y="-16" width="80" height="32" rx="8" fill="#e3141b" ${ink()}/><path d="M20 -20 L40 -28 V28 L20 20Z" fill="#9aa3b2" ${ink(4)}/></g>`;
ITEMS.candle = (t) => `<g transform="translate(0 -50)"><rect x="-16" y="-50" width="32" height="80" rx="4" fill="#fbf6ea" ${ink(4)}/><ellipse cx="0" cy="32" rx="34" ry="8" fill="#c9ced6" ${ink(4)}/>` +
  `<g transform="translate(0 -56) scale(${(0.9 + 0.1 * Math.sin(t * 15)).toFixed(2)})"><path d="M0 0 Q-12 -16 0 -40 Q12 -16 0 0Z" fill="#ff9f1c" ${ink(3)}/></g></g>`;
ITEMS.radio = () => `<g transform="translate(0 -50)"><path d="M-30 -40 L-44 -86" stroke="${INK}" stroke-width="5" stroke-linecap="round"/><rect x="-56" y="-42" width="112" height="84" rx="12" fill="#7d8a4e" ${ink()}/>` +
  `<circle cx="-22" cy="2" r="22" fill="#3d4a63" ${ink(4)}/><rect x="10" y="-22" width="34" height="18" rx="3" fill="#fff3c2" ${ink(3)}/></g>`;
ITEMS.tin = () => `<g transform="translate(0 -50)"><rect x="-32" y="-42" width="64" height="84" rx="6" fill="#c9ced6" ${ink()}/><rect x="-32" y="-26" width="64" height="50" fill="#e3141b" ${ink(4)}/><ellipse cy="-42" rx="32" ry="7" fill="#e9ecf1" ${ink(4)}/></g>`;
ITEMS.water = () => `<g transform="translate(0 -60)"><path d="M-30 50 V-30 Q-30 -46 -12 -50 V-64 H12 V-50 Q30 -46 30 -30 V50Z" fill="#d6ecfb" ${ink()}/><path d="M-26 46 V-14 H26 V46Z" fill="#5aa9e6" opacity=".75"/><rect x="-14" y="-76" width="28" height="14" rx="3" fill="#2f6fd6" ${ink(3)}/></g>`;
export { host, hostAt, FACES, MARKS, POSES, ITEMS };
