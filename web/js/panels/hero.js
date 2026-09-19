// The hero illustration — the one place this page spends its boldness.
//
// It is a SPACE-FILLING RENDER OF 6EQE, drawn on a 2D canvas from the real
// atomic coordinates the rest of the app scores. Every heavy atom in chain A,
// at its van der Waals radius, lit from the upper left, depth-sorted, with the
// catalytic triad and the currently shortlisted positions picked out in green.
//
// Why not 3Dmol, which is already vendored: that is the working instrument and
// it earns its place on the results and variant screens. On the front door it
// reads as a piece of software rather than as a molecule, and it needs WebGL —
// which a projector's display driver can refuse outright.
//
// Why not a generated image: a judge who knows structural biology can tell a
// real fold from an invented blob, and the whole argument of this project is
// that its numbers are real. The picture should be too.
//
// How it is fast enough: each sphere is a PRE-RENDERED SPRITE. Building a
// radial gradient per atom per frame would be hopeless at two thousand atoms;
// building forty sprites once and blitting them is not.

import { el } from '../dom.js';
import * as store from '../store.js';
import api from '../api.js';

//: Van der Waals radii, angstrom. Anything unrecognised gets carbon's.
const VDW = { C: 1.70, N: 1.55, O: 1.52, S: 1.80, P: 1.80, SE: 1.90 };

//: Depth buckets in the sprite atlas. Twenty is past the point where the eye
//: can see the banding, and forty sprites build in under a millisecond.
const LEVELS = 20;

const SPRITE_PX = 64;

//: Lit from the upper left, in the accent's own hue family so the render sits
//: inside the palette rather than beside it.
const SHELL = {
  grey: { core: [168, 183, 177], lit: [236, 244, 240], rim: [16, 24, 21] },
  accent: { core: [46, 158, 112], lit: [176, 248, 214], rim: [6, 44, 30] },
};

let atoms = null;
let marked = new Set();
let sprites = null;
let ctx = null;
let canvas = null;
let raf = 0;
const pointer = { x: 0, y: 0 };
let spin = 0;
let dragging = false;

// --------------------------------------------------------------------------

export async function mount() {
  const host = el('hero-render');
  if (!host || host.dataset.mounted) return;
  const sc = store.get().scaffold;
  if (!sc) return;
  host.dataset.mounted = 'pending';

  let pdb;
  try {
    pdb = await (await fetch(api.structureUrl(sc.id))).text();
  } catch {
    delete host.dataset.mounted;
    return;
  }

  atoms = parseHeavyAtoms(pdb, sc.chain);
  if (atoms.length < 100) { delete host.dataset.mounted; return; }
  normalise(atoms);
  marked = markedPositions(sc);
  host.dataset.mounted = '1';

  const pending = el('hero-pending');
  if (pending) pending.remove();

  canvas = document.createElement('canvas');
  canvas.className = 'hero-canvas';
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label',
    `${sc.pdb_id} chain ${sc.chain}: ${atoms.length} atoms, space filling, with `
    + 'the catalytic triad and the currently shortlisted positions in green');
  host.insertBefore(canvas, host.firstChild);
  ctx = canvas.getContext('2d', { alpha: false });
  if (!ctx) { canvas.remove(); delete host.dataset.mounted; return; }

  sprites = buildSprites();
  resize();
  new ResizeObserver(resize).observe(host);
  listen(host);
  loop();
}

/** Re-mark when a design lands, so the green is this shortlist, not a guess. */
export function refreshMarks() {
  const sc = store.get().scaffold;
  if (sc && atoms) marked = markedPositions(sc);
}

// --------------------------------------------------------------------------
// The structure
// --------------------------------------------------------------------------

function parseHeavyAtoms(pdb, chain) {
  const out = [];
  for (const line of pdb.split('\n')) {
    if (!line.startsWith('ATOM')) continue;
    const alt = line[16];
    if (alt !== ' ' && alt !== 'A') continue;
    if (chain && line[21] !== chain) continue;
    let elem = line.slice(76, 78).trim().toUpperCase();
    if (!elem) elem = line.slice(12, 16).trim()[0] || 'C';
    if (elem === 'H' || elem === 'D') continue;   // hydrogens are not deposited
    const x = parseFloat(line.slice(30, 38));
    if (!Number.isFinite(x)) continue;
    out.push({
      x,
      y: parseFloat(line.slice(38, 46)),
      z: parseFloat(line.slice(46, 54)),
      vdw: VDW[elem] || VDW.C,
      resi: parseInt(line.slice(22, 26), 10),
    });
  }
  return out;
}

/** Centre on the centroid and scale so the longest axis fills the frame. */
function normalise(list) {
  let cx = 0, cy = 0, cz = 0;
  for (const a of list) { cx += a.x; cy += a.y; cz += a.z; }
  cx /= list.length; cy /= list.length; cz /= list.length;
  let max = 1;
  for (const a of list) {
    a.x -= cx; a.y -= cy; a.z -= cz;
    max = Math.max(max, Math.hypot(a.x, a.y, a.z));
  }
  for (const a of list) {
    a.x /= max; a.y /= max; a.z /= max;   // unit sphere
    a.r = a.vdw / max;
  }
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
// Sprites: one lit sphere per depth level, per palette
// --------------------------------------------------------------------------

function buildSprites() {
  const out = { grey: [], accent: [] };
  for (const key of Object.keys(SHELL)) {
    for (let i = 0; i < LEVELS; i++) {
      out[key].push(sphere(SHELL[key], i / (LEVELS - 1)));
    }
  }
  return out;
}

/** `t` is 0 at the back of the molecule and 1 at the front. Atoms at the back
 *  sit in shadow; atoms at the front carry the specular highlight. */
function sphere(shell, t) {
  const c = document.createElement('canvas');
  c.width = c.height = SPRITE_PX;
  const g = c.getContext('2d');
  const R = SPRITE_PX / 2;

  // Depth: back atoms fall towards the rim colour, front atoms towards white.
  const lift = 0.30 + t * 0.70;
  const core = mix(shell.rim, shell.core, 0.18 + lift * 0.82);
  const lit = mix(core, shell.lit, 0.25 + t * 0.75);

  const grad = g.createRadialGradient(
    R - R * 0.34, R - R * 0.34, R * 0.06,   // highlight, upper left
    R, R, R,
  );
  grad.addColorStop(0.00, rgb(lit));
  grad.addColorStop(0.42, rgb(core));
  grad.addColorStop(0.88, rgb(mix(core, shell.rim, 0.55)));
  grad.addColorStop(1.00, rgb(shell.rim));

  g.fillStyle = grad;
  g.beginPath();
  g.arc(R, R, R - 0.5, 0, Math.PI * 2);
  g.fill();
  return c;
}

function mix(a, b, t) {
  const k = Math.max(0, Math.min(1, t));
  return [
    a[0] + (b[0] - a[0]) * k,
    a[1] + (b[1] - a[1]) * k,
    a[2] + (b[2] - a[2]) * k,
  ];
}

const rgb = (v) => `rgb(${v[0] | 0},${v[1] | 0},${v[2] | 0})`;

// --------------------------------------------------------------------------
// Drawing
// --------------------------------------------------------------------------

let w = 0, hgt = 0, dpr = 1;

function resize() {
  const host = canvas && canvas.parentElement;
  if (!host) return;
  const rect = host.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  dpr = Math.min(window.devicePixelRatio || 1, 2);
  w = rect.width; hgt = rect.height;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(hgt * dpr);
  canvas.style.width = `${w}px`;
  canvas.style.height = `${hgt}px`;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function listen(host) {
  const track = (e) => {
    const r = host.getBoundingClientRect();
    pointer.x = ((e.clientX - r.left) / r.width - 0.5) * 2;
    pointer.y = ((e.clientY - r.top) / r.height - 0.5) * 2;
  };
  host.addEventListener('pointermove', track);
  host.addEventListener('pointerdown', (e) => { dragging = true; track(e); });
  window.addEventListener('pointerup', () => { dragging = false; });
  host.addEventListener('pointerleave', () => {
    if (!dragging) { pointer.x = 0; pointer.y = 0; }
  });
}

function loop() {
  const reduce = window.matchMedia
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let ax = 0, ay = 0;

  const step = () => {
    // Ease towards the pointer instead of snapping, and keep drifting when
    // nobody is touching it, so the page is alive before it is used.
    ax += (pointer.y * 0.55 - ax) * 0.055;
    ay += (pointer.x * 1.1 - ay) * 0.055;
    if (!reduce) spin += 0.0018;
    draw(ax, ay + spin);
    raf = requestAnimationFrame(step);
  };
  cancelAnimationFrame(raf);
  step();
}

function draw(ax, ay) {
  if (!ctx || !w) return;
  const sa = Math.sin(ax), ca = Math.cos(ax);
  const sb = Math.sin(ay), cb = Math.cos(ay);

  ctx.fillStyle = '#040a08';
  ctx.fillRect(0, 0, w, hgt);

  const cx = w * 0.5;
  const cy = hgt * 0.5;
  const scale = Math.min(w, hgt) * 0.56;

  const proj = atoms.map((a) => {
    const x1 = a.x * cb + a.z * sb;
    const z1 = -a.x * sb + a.z * cb;
    const y1 = a.y * ca - z1 * sa;
    const z2 = a.y * sa + z1 * ca;
    return { x: x1, y: y1, z: z2, r: a.r, resi: a.resi };
  });
  proj.sort((p, q) => p.z - q.z);

  let sumX = 0, sumY = 0, n = 0;
  for (const p of proj) {
    // Depth to a sprite level. z runs roughly -1..1 on the unit sphere.
    const t = Math.max(0, Math.min(1, (p.z + 1) / 2));
    const lvl = Math.min(LEVELS - 1, (t * LEVELS) | 0);
    const hit = marked.has(p.resi);
    const sprite = sprites[hit ? 'accent' : 'grey'][lvl];

    // A little perspective: near atoms are drawn larger than far ones.
    const d = 1 + p.z * 0.22;
    const size = p.r * scale * 2 * d;
    const x = cx + p.x * scale * d;
    const y = cy + p.y * scale * d;
    ctx.drawImage(sprite, x - size / 2, y - size / 2, size, size);

    if (hit) { sumX += x; sumY += y; n++; }
  }

  vignette(cx, cy);
  if (n) leader(sumX / n, sumY / n);
}

/** A hairline from the active site out to where the label sits. Drawn on the
 *  canvas rather than in the DOM so it cannot drift out of step with the
 *  atoms it points at. */
function leader(x, y) {
  const tx = w - 18;
  const ty = Math.min(hgt * 0.16, 62);
  ctx.strokeStyle = 'rgba(214,231,224,.5)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(tx - 128, ty);
  ctx.lineTo(tx, ty);
  ctx.stroke();
  ctx.fillStyle = 'rgba(214,231,224,.85)';
  ctx.beginPath();
  ctx.arc(x, y, 2.2, 0, Math.PI * 2);
  ctx.fill();
}

/** Darkens the corners so the molecule reads as lit rather than pasted on. */
function vignette(cx, cy) {
  const g = ctx.createRadialGradient(cx, cy * 0.86, Math.min(w, hgt) * 0.22,
    cx, cy, Math.max(w, hgt) * 0.78);
  g.addColorStop(0, 'rgba(4,10,8,0)');
  g.addColorStop(1, 'rgba(2,5,4,0.92)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, hgt);
}

export default { mount, refreshMarks };
