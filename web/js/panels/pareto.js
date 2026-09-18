// The trade-off front. INLINE SVG, NO CHART LIBRARY.
//
// The grey cloud is the argument. A clean front on an empty axis looks like a
// drawing; a clean front standing out of two thousand candidates looks like a
// search, because it is one.
//
// Point radius encodes the number of substitutions, which makes the additivity
// bias visible rather than merely disclosed: summed per-substitution scores
// grow with mutational load, so the large points drift right on their own.

import { h, s, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';

const W = 620, H = 400, L = 56, R = 16, T = 16, B = 46;

let onSelect = () => {};

export function init(selectFn) { onSelect = selectFn; }

export function render() {
  const st = store.get();
  const d = st.design;
  const after = document.getElementById('pareto-after');

  if (!d || !d.scatter) {
    after.textContent = '';
    fill('pareto-body', h('p', { class: 'small faint' },
      st.designLocked ? 'Locked until the gate passes.' : 'No design has been run yet.'));
    return;
  }

  const pts = d.scatter.points;
  after.textContent = `${fmt.count(d.scatter.sampled)} of ${fmt.count(d.scatter.of)} candidates plotted`;

  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  const xlo = Math.min(...xs), xhi = Math.max(...xs);
  const ylo = Math.min(...ys), yhi = Math.max(...ys);
  const px = (v) => L + ((v - xlo) / (xhi - xlo || 1)) * (W - L - R);
  const py = (v) => T + (1 - (v - ylo) / (yhi - ylo || 1)) * (H - T - B);

  // raw-number: every .toFixed below is an SVG coordinate, not display copy.
  // Coordinates are rounded to keep the markup readable when anyone views
  // source; the numbers a reader sees all go through fmt.
  const dominated = st.showDominated
    ? pts.filter((p) => p[2] > 1).map((p) =>
      // raw-number: SVG coordinate, not display copy.
      s('circle', { class: 'dom', cx: px(p[0]).toFixed(1), cy: py(p[1]).toFixed(1), r: 1.9 }))
    : [];

  const front = pts.filter((p) => p[2] === 1)
    .sort((a, b) => a[0] - b[0]);
  const frontLine = s('polyline', {
    class: 'knee', fill: 'none', 'stroke-width': 1,
    // raw-number: SVG coordinate, not display copy.
    points: front.map((p) => `${px(p[0]).toFixed(1)},${py(p[1]).toFixed(1)}`).join(' '),
  });
  const frontDots = front.map((p) =>
    // raw-number: SVG coordinate, not display copy.
    s('circle', { class: 'front', cx: px(p[0]).toFixed(1), cy: py(p[1]).toFixed(1), r: 3.4 }));

  // The pinned comparison, drawn behind as a dashed ghost.
  const pinned = st.pinnedDesign && st.pinnedDesign.scatter
    ? ghostFront(st.pinnedDesign, px, py)
    : null;

  const marks = d.variants.map((v) => {
    const esm = v.objectives.find((o) => o.name === 'intrinsic_likelihood');
    const fit = v.objectives.find((o) => o.name === 'feedstock_fit');
    if (!esm || !fit) return null;
    const cx = px(esm.raw), cy = py(fit.raw);
    const sel = v.variant_id === st.selectedVariantId;
    return s('g', { style: 'cursor:pointer', onclick: () => onSelect(v.variant_id) },
      s('title', { text:
        `${v.variant_id}  ${v.mutations.join(' + ')}\nfront ${v.pareto_rank}` +
        `\nESM-2 ${fmt.score(esm.raw)}   fit ${fmt.num(fit.raw, 4)}` }),
  // raw-number: SVG geometry, not display copy.
      s('circle', {
        class: v.is_knee ? 'knee' : (sel ? 'picked' : 'front'),
        cx: cx.toFixed(1), cy: cy.toFixed(1),
        // raw-number: SVG coordinate, not display copy.
        r: (3 + v.n_mutations * 1.7).toFixed(1),
        fill: v.is_knee || sel ? 'none' : 'var(--accent)',
        'fill-opacity': sel ? 1 : 0.55,
      }));
  }).filter(Boolean);

  fill('pareto-body',
    s('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', role: 'img',
      'aria-label': 'Pareto front of candidate variants' },
      axes(px, py, xlo, xhi, ylo, yhi),
      pinned,
      dominated,
      frontLine, frontDots, marks),
    h('div', { class: 'legend' },
      leg('var(--accent)', 'front 1 — non-dominated'),
      st.showDominated ? leg('#7b8a85', 'dominated') : null,
      leg('var(--amber)', 'knee'),
      h('span', {}, 'radius = number of substitutions'),
      st.pinnedDesign ? h('span', {}, 'dashed = pinned spec') : null),
    h('div', { class: 'btnrow' },
      h('button', {
        class: 'small ghost',
        onclick: () => { store.set({ showDominated: !st.showDominated }); render(); },
      }, st.showDominated ? 'Hide dominated' : `Show all ${fmt.count(d.scatter.sampled)} candidates`)),
    h('p', { class: 'small faint' },
      `Non-dominated sort over the intersection of objective coverage. `,
      `${fmt.count(d.dropped_for_coverage)} single mutants were dropped for `,
      `partial coverage rather than ranked on one axis, and that count is `,
      `reported rather than absorbed.`));
}

function ghostFront(pinnedDesign, px, py) {
  const pts = pinnedDesign.scatter.points.filter((p) => p[2] === 1)
    .sort((a, b) => a[0] - b[0]);
  if (!pts.length) return null;
  return s('polyline', {
    class: 'ghost',
    // raw-number: SVG geometry, not display copy.
    points: pts.map((p) => `${px(p[0]).toFixed(1)},${py(p[1]).toFixed(1)}`).join(' '),
  });
}

function leg(colour, label) {
  return h('span', {}, h('i', { style: { background: colour } }), label);
}

function axes(px, py, xlo, xhi, ylo, yhi) {
  const g = [];
  g.push(s('line', { class: 'axis', x1: L, y1: H - B, x2: W - R, y2: H - B }));
  g.push(s('line', { class: 'axis', x1: L, y1: T, x2: L, y2: H - B }));

  for (let i = 0; i <= 4; i++) {
    const v = xlo + (i / 4) * (xhi - xlo);
    g.push(s('text', { class: 'tick', x: px(v), y: H - B + 15,
      'text-anchor': 'middle', text: fmt.num(v, 1) }));
  }
  for (let i = 0; i <= 4; i++) {
    const v = ylo + (i / 4) * (yhi - ylo);
    g.push(s('line', { class: 'rulel', x1: L, y1: py(v), x2: W - R, y2: py(v) }));
    g.push(s('text', { class: 'tick', x: L - 7, y: py(v) + 3,
      'text-anchor': 'end', text: fmt.num(v, 3) }));
  }
  g.push(s('text', { class: 'axlab', x: (L + W - R) / 2, y: H - 8,
    'text-anchor': 'middle',
    text: 'ESM-2 masked-marginal Δ log-likelihood  —  higher is better' }));
  g.push(s('text', { class: 'axlab', x: -((T + H - B) / 2), y: 13,
    'text-anchor': 'middle', transform: 'rotate(-90)',
    text: 'feedstock fit  —  higher is better' }));
  return g;
}

export default { init, render };
