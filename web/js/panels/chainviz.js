// The landing page's second visual: a polymer chain being cut.
//
// It replaced a space-filling render of 6EQE, which was real and was not
// beautiful — a grey blob is a grey blob. The front door's job is to make
// someone want to look, and the real structure still carries the evidence
// where evidence is the point: the Results and Variant screens.
//
// THIS IS DELIBERATELY ABSTRACT, AND LABELLED SCHEMATIC. It is not a fake
// protein. That distinction is the whole reason it is safe to make it
// pretty: a made-up fold would be a claim, and anyone who reads structures
// would catch it. A chain of beads coming apart claims nothing — it is the
// project's own metaphor, and the same idea as the logo, where one fragment
// is cleaved off in grey.
//
// Canvas 2D, ~340 shapes a frame, no WebGL.

import { el } from '../dom.js';

const BG = '#040a08';

//: Back chains are dim and thin, front chains bright and thick. Depth is what
//: keeps a field of lines from reading as wallpaper.
const CHAIN_COLOURS = [
  [16, 34, 26], [21, 52, 38], [28, 78, 56], [40, 116, 82], [79, 191, 144],
];
const CLEAVED = [143, 167, 158];

const CHAINS = 9;
const NODES = 26;

let ctx = null;
let canvas = null;
let chains = [];
let raf = 0;
let w = 0;
let hgt = 0;
let dpr = 1;
const pointer = { x: 0, y: 0 };

export function mount(hostId = 'chain-render') {
  const host = el(hostId);
  if (!host || host.dataset.mounted) return;
  host.dataset.mounted = '1';

  const pending = host.querySelector('.pending');
  if (pending) pending.remove();

  canvas = document.createElement('canvas');
  canvas.className = 'chain-canvas';
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label',
    'Schematic animation: polymer chains drifting, each one cleaved in turn '
    + 'and its fragment drifting away');
  host.insertBefore(canvas, host.firstChild);
  ctx = canvas.getContext('2d', { alpha: false });
  if (!ctx) { canvas.remove(); delete host.dataset.mounted; return; }

  chains = build();
  resize();
  new ResizeObserver(resize).observe(host);

  host.addEventListener('pointermove', (e) => {
    const r = host.getBoundingClientRect();
    pointer.x = ((e.clientX - r.left) / r.width - 0.5) * 2;
    pointer.y = ((e.clientY - r.top) / r.height - 0.5) * 2;
  });
  host.addEventListener('pointerleave', () => { pointer.x = 0; pointer.y = 0; });

  loop();
}

// --------------------------------------------------------------------------

/** Deterministic pseudo-random, so the same page draws the same field twice.
 *  A different arrangement on every reload would make the demo unrehearsable. */
function rng(seed) {
  let x = seed;
  return () => {
    x = (x * 1103515245 + 12345) & 0x7fffffff;
    return x / 0x7fffffff;
  };
}

function build() {
  const r = rng(20260919);
  //: Depth is assigned by shuffled rank, not by index, so a chain low in the
  //: frame is not automatically the one in front.
  const order = Array.from({ length: CHAINS }, (_, i) => i)
    .map((i) => ({ i, k: r() }))
    .sort((a, b) => a.k - b.k)
    .map((o) => o.i);
  return Array.from({ length: CHAINS }, (_, i) => {
    const depth = order[i] / (CHAINS - 1);   // 0 back, 1 front
    return {
      depth,
      // Evenly spread across the height with a small jitter. Pure sampling
      // clumps, and a clumped field leaves half the frame empty.
      y: 0.10 + (i / (CHAINS - 1)) * 0.80 + (r() - 0.5) * 0.06,
      amp: 0.04 + r() * 0.10,                // wave height, as a fraction
      waves: 0.8 + r() * 1.5,                // wavelengths across the canvas
      phase: r() * Math.PI * 2,
      drift: (0.012 + r() * 0.030) * (r() > 0.45 ? 1 : -1),
      // Each chain cuts on its own clock, so the field is never in step.
      cutAt: 6 + Math.floor(r() * (NODES - 12)),
      cutPeriod: 5.5 + r() * 7,
      cutOffset: r() * 10,
    };
  });
}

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

function loop() {
  const reduce = window.matchMedia
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const t0 = performance.now();
  let px = 0, py = 0;

  const step = (now) => {
    // Frozen but composed under reduced motion, rather than blank.
    const t = reduce ? 4.2 : (now - t0) / 1000;
    px += (pointer.x - px) * 0.05;
    py += (pointer.y - py) * 0.05;
    draw(t, px, py);
    raf = requestAnimationFrame(step);
  };
  cancelAnimationFrame(raf);
  raf = requestAnimationFrame(step);
}

// --------------------------------------------------------------------------

function draw(t, px, py) {
  if (!ctx || !w) return;
  ctx.fillStyle = BG;
  ctx.fillRect(0, 0, w, hgt);

  for (const c of chains) {
    drawChain(c, t, px, py);
  }
  vignette();
}

function drawChain(c, t, px, py) {
  const depth = c.depth;
  const colour = CHAIN_COLOURS[Math.round(depth * (CHAIN_COLOURS.length - 1))];
  const lw = 2.4 + depth * 7.2;
  const nodeR = 2.6 + depth * 6.4;

  // The cut opens, holds, and closes. easeInOut on the way out so the break
  // reads as a snap rather than a slide.
  const cycle = ((t + c.cutOffset) % c.cutPeriod) / c.cutPeriod;
  const open = cycle < 0.5
    ? ease(Math.min(1, cycle * 3.2))
    : 1 - ease(Math.min(1, (cycle - 0.5) * 2.6));
  const gap = open * (26 + depth * 52);

  // Parallax: front chains move further under the pointer than back ones.
  const ox = px * (6 + depth * 26);
  const oy = py * (4 + depth * 18);

  const pts = [];
  for (let i = 0; i < NODES; i++) {
    const u = i / (NODES - 1);
    const x = -0.08 + u * 1.16;
    const wave = Math.sin(c.phase + t * c.drift * 9 + x * Math.PI * 2 * c.waves);
    const past = i > c.cutAt;
    pts.push({
      x: x * w + ox + (past ? gap : 0),
      y: (c.y + wave * c.amp) * hgt + oy + (past ? gap * 0.34 : 0),
      past,
    });
  }

  // The fragment that came off desaturates towards the logo's grey.
  const tail = mix(colour, CLEAVED, 0.25 + open * 0.6);

  strokeRun(pts.slice(0, c.cutAt + 1), colour, lw);
  strokeRun(pts.slice(c.cutAt + 1), tail, lw * (1 - open * 0.18));

  for (const p of pts) {
    const base = p.past ? tail : colour;
    ctx.fillStyle = rgb(mix(base, [222, 240, 233], 0.10 + depth * 0.26));
    ctx.beginPath();
    ctx.arc(p.x, p.y, nodeR, 0, Math.PI * 2);
    ctx.fill();
  }

  // The break itself: two bright caps facing each other across the gap.
  if (open > 0.06) {
    const a = pts[c.cutAt];
    const b = pts[c.cutAt + 1];
    if (a && b) {
      // raw-number: a colour alpha, not display copy.
      ctx.fillStyle = `rgba(150, 240, 200, ${(0.28 + open * 0.6).toFixed(3)})`;
      for (const p of [a, b]) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, nodeR * 1.22, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }
}

function strokeRun(pts, colour, lw) {
  if (pts.length < 2) return;
  ctx.strokeStyle = rgb(colour);
  ctx.lineWidth = lw;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(pts[0].x, pts[0].y);
  // Quadratic through the midpoints: a smooth chain, not a dot-to-dot.
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i].x + pts[i + 1].x) / 2;
    const my = (pts[i].y + pts[i + 1].y) / 2;
    ctx.quadraticCurveTo(pts[i].x, pts[i].y, mx, my);
  }
  const last = pts[pts.length - 1];
  ctx.lineTo(last.x, last.y);
  ctx.stroke();
}

function vignette() {
  const g = ctx.createRadialGradient(w * 0.5, hgt * 0.5, Math.min(w, hgt) * 0.2,
    w * 0.5, hgt * 0.5, Math.max(w, hgt) * 0.72);
  g.addColorStop(0, 'rgba(4,10,8,0)');
  g.addColorStop(0.55, 'rgba(3,8,6,0.35)');
  g.addColorStop(1, 'rgba(2,5,4,0.97)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, hgt);
}

const ease = (x) => (x < 0.5 ? 2 * x * x : 1 - (2 - 2 * x) ** 2 / 2);

function mix(a, b, t) {
  const k = Math.max(0, Math.min(1, t));
  return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k,
    a[2] + (b[2] - a[2]) * k];
}

const rgb = (v) => `rgb(${v[0] | 0},${v[1] | 0},${v[2] | 0})`;

export default { mount };
