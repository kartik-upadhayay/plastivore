// The hero illustration — Image A, screen 1.
//
// NOT the 3Dmol viewer. That is the working tool and it belongs on the results
// and variant screens; on the front door it reads as a piece of software
// rather than as a molecule.
//
// This is an INLINE SVG built from 6EQE's real alpha-carbon coordinates,
// projected to two dimensions and depth-shaded. It is interactive: it drifts on
// its own and follows the pointer. Three things that buys us:
//
//   * it is ours, from data - no stock photography, and the green marks are the
//     catalytic triad and the positions the current shortlist proposes, not
//     residues chosen because they looked good;
//   * it needs no WebGL, so a projector that refuses hardware acceleration
//     still shows the hero rather than a grey box;
//   * it is one file of SVG, so it scales to any display without going soft.

import { h, s, el } from '../dom.js';
import * as store from '../store.js';
import api from '../api.js';

const W = 600;
const H = 430;

//: Depth shading. Far atoms recede into the background, near atoms come
//: forward - which is the whole reason a flat projection reads as a solid.
const FAR = [0x23, 0x2c, 0x2a];
const NEAR = [0xb4, 0xc1, 0xbc];
const ACCENT_FAR = [0x1d, 0x52, 0x38];
const ACCENT_NEAR = [0x6f, 0xd8, 0xa8];

let atoms = null;      // [{x, y, z, resi}]
let marked = null;     // Set of author numbers drawn in accent
let nodes = [];        // circle elements, held in depth order
let raf = null;
let pointer = { x: 0, y: 0 };
let spin = 0;
let backbone = null;

export async function mount() {
  const host = el('hero-render');
  if (!host || host.dataset.mounted) return;
  const sc = store.get().scaffold;
  if (!sc) return;
  // Claim the host BEFORE the first await. `render()` runs twice - once at
  // boot and once when the design lands - and both calls would otherwise get
  // past the guard while the fetch was still in flight, mounting two SVGs.
  host.dataset.mounted = 'pending';

  let pdb;
  try {
    pdb = await (await fetch(api.structureUrl(sc.id))).text();
  } catch {
    delete host.dataset.mounted;
    return;  // the static pending message stays, and says what it is
  }

  atoms = parseAlphaCarbons(pdb, sc.chain);
  if (atoms.length < 20) { delete host.dataset.mounted; return; }
  centre(atoms);
  host.dataset.mounted = '1';

  build(host, sc);
  listen(host);
  loop();
}

/** Re-mark when a design lands, so the green is the current shortlist. */
export function refreshMarks() {
  const sc = store.get().scaffold;
  if (!sc || !nodes.length) return;
  marked = markedPositions(sc);
}

// --------------------------------------------------------------------------
// The structure
// --------------------------------------------------------------------------

/** Alpha carbons only: 265 of them draw and animate smoothly, where every
 *  heavy atom is ~2,000 and would make the front door stutter. */
function parseAlphaCarbons(pdb, chain) {
  const out = [];
  for (const line of pdb.split('\n')) {
    if (!line.startsWith('ATOM')) continue;
    if (line.slice(12, 16).trim() !== 'CA') continue;
    const alt = line[16];
    if (alt !== ' ' && alt !== 'A') continue;
    if (chain && line[21] !== chain) continue;
    out.push({
      x: parseFloat(line.slice(30, 38)),
      y: parseFloat(line.slice(38, 46)),
      z: parseFloat(line.slice(46, 54)),
      resi: parseInt(line.slice(22, 26), 10),
    });
  }
  return out.filter((a) => Number.isFinite(a.x));
}

function centre(list) {
  let cx = 0, cy = 0, cz = 0;
  for (const a of list) { cx += a.x; cy += a.y; cz += a.z; }
  cx /= list.length; cy /= list.length; cz /= list.length;
  let max = 1;
  for (const a of list) {
    a.x -= cx; a.y -= cy; a.z -= cz;
    max = Math.max(max, Math.hypot(a.x, a.y, a.z));
  }
  const k = (Math.min(W, H) * 0.52) / max;
  for (const a of list) { a.x *= k; a.y *= k; a.z *= k; }
}

function markedPositions(sc) {
  const set = new Set(Object.values(sc.catalytic_triad || {}));
  const d = store.get().design;
  if (d) {
    for (const v of d.variants.slice(0, 10)) {
      for (const m of v.mutations) {
        const hit = /^[A-Z](\d+)[A-Z]$/.exec(m);
        if (hit) set.add(Number(hit[1]));
      }
    }
  }
  return set;
}

// --------------------------------------------------------------------------
// Drawing
// --------------------------------------------------------------------------

function build(host, sc) {
  marked = markedPositions(sc);
  nodes = atoms.map(() => s('circle', { cx: 0, cy: 0, r: 0, fill: '#000' }));

  backbone = s('polyline', {
    id: 'hero-backbone', fill: 'none', stroke: 'rgba(143,167,158,.45)',
    'stroke-width': 1.4, 'stroke-linejoin': 'round',
  });
  const leader = s('line', {
    id: 'hero-leader', stroke: 'rgba(231,239,235,.55)', 'stroke-width': 1,
  });
  const svg = s('svg', {
    viewBox: `0 0 ${W} ${H}`, width: '100%', height: '100%',
    preserveAspectRatio: 'xMidYMid meet',
    role: 'img',
    'aria-label': `${sc.pdb_id} chain ${sc.chain}, alpha-carbon trace, with the `
      + 'catalytic triad and the currently shortlisted positions marked',
    style: 'display:block;cursor:grab',
  }, backbone, leader, nodes);

  const pending = el('hero-pending');
  if (pending) pending.remove();
  host.insertBefore(svg, host.firstChild);
}

function listen(host) {
  host.addEventListener('pointermove', (e) => {
    const r = host.getBoundingClientRect();
    pointer.x = ((e.clientX - r.left) / r.width - 0.5) * 2;
    pointer.y = ((e.clientY - r.top) / r.height - 0.5) * 2;
  });
  host.addEventListener('pointerleave', () => { pointer.x = 0; pointer.y = 0; });
}

function loop() {
  const reduce = window.matchMedia
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  let ax = 0, ay = 0;
  const step = () => {
    // Ease toward the pointer rather than snapping to it; the drift continues
    // on its own so the hero is alive before anyone touches it.
    ax += (pointer.y * 0.45 - ax) * 0.06;
    ay += (pointer.x * 0.9 - ay) * 0.06;
    if (!reduce) spin += 0.0016;
    draw(ax, ay + spin);
    raf = requestAnimationFrame(step);
  };
  cancelAnimationFrame(raf);
  step();
}

function draw(ax, ay) {
  const sa = Math.sin(ax), ca = Math.cos(ax);
  const sb = Math.sin(ay), cb = Math.cos(ay);

  const proj = atoms.map((a, i) => {
    const x1 = a.x * cb + a.z * sb;
    const z1 = -a.x * sb + a.z * cb;
    const y1 = a.y * ca - z1 * sa;
    const z2 = a.y * sa + z1 * ca;
    return { i, x: x1, y: y1, z: z2, resi: a.resi };
  });
  proj.sort((p, q) => p.z - q.z);   // far first, so near atoms paint over them

  const zs = proj.map((p) => p.z);
  const zmin = zs[0], zmax = zs[zs.length - 1] || 1;
  const span = zmax - zmin || 1;

  if (backbone) {
    // Sequence order, not depth order: this is the chain, so it has to follow
    // the residues rather than the painter's algorithm.
    const seq = proj.slice().sort((p, q) => p.resi - q.resi);
    // raw-number: SVG coordinates, not display copy.
    backbone.setAttribute('points', seq
      .map((p) => `${(W / 2 + p.x).toFixed(1)},${(H / 2 + p.y).toFixed(1)}`)
      .join(' '));
  }

  let sumX = 0, sumY = 0, n = 0;
  for (let k = 0; k < proj.length; k++) {
    const p = proj[k];
    const t = (p.z - zmin) / span;            // 0 = furthest, 1 = nearest
    const hit = marked && marked.has(p.resi);
    const c = mix(hit ? ACCENT_FAR : FAR, hit ? ACCENT_NEAR : NEAR, 0.25 + t * 0.75);
    const node = nodes[k];
    // raw-number: SVG coordinates, not display copy.
    node.setAttribute('cx', (W / 2 + p.x).toFixed(1));
    node.setAttribute('cy', (H / 2 + p.y).toFixed(1));
    node.setAttribute('r', (10 + t * 8).toFixed(1));
    node.setAttribute('fill', c);
    if (hit) { sumX += W / 2 + p.x; sumY += H / 2 + p.y; n++; }
  }

  const leader = document.getElementById('hero-leader');
  if (leader && n) {
    // raw-number: SVG coordinates, not display copy.
    leader.setAttribute('x1', (sumX / n).toFixed(1));
    leader.setAttribute('y1', (sumY / n).toFixed(1));
    leader.setAttribute('x2', (W - 96).toFixed(1));
    leader.setAttribute('y2', '46');
  }
}

function mix(a, b, t) {
  const c = (i) => Math.round(a[i] + (b[i] - a[i]) * Math.max(0, Math.min(1, t)));
  return `rgb(${c(0)},${c(1)},${c(2)})`;
}

export default { mount, refreshMarks };
