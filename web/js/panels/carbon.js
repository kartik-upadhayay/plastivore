// Carbon, as intervals. There is no midpoint anywhere on this panel, because
// `fmt` will not produce one and `Interval` does not have one.
//
// The callout at the top is not a disclaimer to be minimised. It is the
// sentence that makes the rest of the panel defensible.

import { h, s, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';

export function render() {
  const st = store.get();
  const lca = st.lca;
  const d = st.design;
  const after = document.getElementById('carbon-after');

  if (!lca) {
    after.textContent = '';
    fill('carbon-body', h('p', { class: 'small faint' }, 'Not loaded.'));
    return;
  }
  after.textContent = `${fmt.count(lca.assumption_count)} of ${fmt.count(lca.parameters.length)} parameters are assumptions`;

  fill('carbon-body',
    h('div', { class: 'warn' },
      h('b', {}, 'Scenario model conditioned on the shortlist. Modelled, not measured. No wet-lab validation.'),
      ' Reported as an interval because the underlying parameters are ',
      'published as ranges, and collapsing a range to a single number invents ',
      'precision no source supports.'),

    headline(lca, st),
    d ? variantBars(d) : h('p', { class: 'small faint' }, 'Run a design to see per-variant intervals.'),
    d && d.lca_sensitivity ? tornado(d.lca_sensitivity) : null,
    parameters(lca),
    excluded(lca));
}

// --------------------------------------------------------------------------

function headline(lca, st) {
  const perT = lca.headline_per_tonne;
  const annual = lca.headline_annual;
  return h('div', {},
    h('h3', {}, 'Unconditioned headline'),
    h('div', { class: 'metrics' },
      h('div', { class: 'metric' },
        h('span', { class: 'v accent' }, fmt.interval(perT, { withUnit: false })),
        h('span', { class: 'l' }, 'kg CO₂e avoided per tonne')),
      h('div', { class: 'metric' },
        h('span', { class: 'v accent' }, fmt.interval(annual, { withUnit: false })),
        h('span', { class: 'l' }, 't CO₂e per year at 100,000 t/yr')),
      h('div', { class: 'metric' },
        h('span', { class: 'v' }, fmt.band(perT)),
        h('span', { class: 'l' }, 'Monte Carlo p05–p95, per tonne'))),
    h('p', { class: 'small faint' },
      'The p05–p95 band comes from 20,000 draws and is narrower than the ',
      'analytic bounds. It is ', h('b', {}, 'not'), ' a midpoint and it is not ',
      'a better estimate — it is what the sampling says, shown beside what ',
      'the arithmetic guarantees.'));
}

// --------------------------------------------------------------------------

function variantBars(d) {
  const vs = d.variants.slice(0, 10);
  if (!vs.length) return null;
  const hi = Math.max(...vs.map((v) => v.co2e_per_tonne.high));
  const W = 620, rowH = 22, L = 84, R = 92;
  const H = vs.length * rowH + 34;
  const px = (v) => L + (v / hi) * (W - L - R);

  const rows = vs.map((v, i) => {
    const y = 16 + i * rowH;
    const iv = v.co2e_per_tonne;
    return s('g', {},
      s('title', { text: `${v.variant_id}  ${fmt.interval(iv)}` }),
      s('text', { class: 'tick', x: 0, y: y + 4, text: v.variant_id }),
      s('line', { class: 'ivband', x1: px(iv.low), y1: y, x2: px(iv.high), y2: y }),
      s('line', { class: 'ivbar', x1: px(iv.p05), y1: y, x2: px(iv.p95), y2: y }),
      s('text', { class: 'tick', x: px(iv.high) + 7, y: y + 4,
        text: fmt.interval(iv, { withUnit: false }) }));
  });

  return h('div', {},
    h('h3', {}, 'Per variant, conditioned on this feedstock'),
    s('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', role: 'img',
      'aria-label': 'Per-variant CO2e intervals' },
      rows,
      s('line', { class: 'axis', x1: L, y1: H - 16, x2: W - R, y2: H - 16 }),
      s('text', { class: 'axlab', x: L, y: H - 3, text: 'kg CO₂e avoided per tonne' })),
    h('div', { class: 'legend' },
      h('span', {}, h('i', { style: { background: 'var(--accent-line)' } }), 'analytic bounds'),
      h('span', {}, h('i', { style: { background: 'var(--accent)' } }), 'Monte Carlo p05–p95')),
    h('p', { class: 'small faint' },
      'The per-variant interval scales with the feedstock-fit score, which is ',
      h('b', {}, 'interpreted as the modelled recoverable mass fraction'),
      '. That interpretation is an assumption, and it is the load-bearing one.'));
}

// --------------------------------------------------------------------------

function tornado(rows) {
  const W = 620, rowH = 26, L = 246, R = 74;
  const H = rows.length * rowH + 26;
  const max = Math.max(...rows.map((r) => r.share_of_spread), 0.0001);

  const bars = rows.map((r, i) => {
    const y = 10 + i * rowH;
    const w = (r.share_of_spread / max) * (W - L - R);
    return s('g', {},
      s('title', { text: `${r.name}: high/low ratio ${fmt.ratio(r.spread_ratio)}` }),
      s('text', { class: 'tick', x: 0, y: y + 12,
        text: r.name.replace(/_/g, ' ') }),
      s('rect', {
        x: L, y: y + 2, width: Math.max(w, 0.6), height: 13,
        fill: r.is_assumption ? 'var(--amber)' : 'var(--accent)',
        'fill-opacity': r.inactive ? 0.18 : 0.85,
      }),
      s('text', { class: 'tick', x: L + Math.max(w, 0.6) + 7, y: y + 13,
        text: r.inactive ? 'not active' : fmt.ratePct(r.share_of_spread) }));
  });

  const published = rows.filter((r) => !r.is_assumption)
    .reduce((a, r) => a + r.share_of_spread, 0);

  return h('div', {},
    h('h3', {}, 'Where the width comes from'),
    s('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', role: 'img',
      'aria-label': 'Contribution of each parameter to the interval width' }, bars),
    h('div', { class: 'legend' },
      h('span', {}, h('i', { style: { background: 'var(--accent)' } }), 'published range'),
      h('span', {}, h('i', { style: { background: 'var(--amber)' } }), 'our assumption')),
    h('p', { class: 'small' },
      h('b', {}, `${fmt.ratePct(published)} of the interval's width is inherited from published ranges`),
      ', not introduced by our two assumptions.'),
    h('p', { class: 'small faint' },
      'Exact, not sampled. The scenario is a product of independent factors, ',
      'so each parameter’s high/low ratio is its contribution and the ratios ',
      'multiply back to the total. No central case has to be invented — which ',
      'matters, because this model does not have one.'));
}

// --------------------------------------------------------------------------

function parameters(lca) {
  return h('div', {},
    h('h3', {}, 'Parameters'),
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'parameter'), h('th', { class: 'n' }, 'range'),
        h('th', {}, 'unit'), h('th', {}, 'source'))),
      h('tbody', {}, lca.parameters.map((p) => h('tr', { class: p.is_assumption ? 'dim' : '' },
        h('td', {}, p.name.replace(/_/g, ' '),
          p.is_assumption ? h('span', { class: 'sub' },
            h('span', { class: 'chip amberq' }, 'assumption')) : null),
        h('td', { class: 'n mono' }, fmt.interval({ low: p.low, high: p.high, unit: '' }, { withUnit: false })),
        h('td', {}, fmt.unit(p.unit) || '—'),
        h('td', { class: 'small' }, p.source))))));
}

function excluded(lca) {
  const items = Object.entries(lca.excluded || {});
  return h('div', {},
    h('h3', {}, 'Deliberately excluded'),
    h('table', {},
      h('tbody', {}, items.map(([k, v]) => h('tr', {},
        h('td', {}, k.replace(/_/g, ' ')),
        h('td', { class: 'small' }, v))))),
    h('div', { class: 'warn' },
      h('b', {}, 'Excluding enzyme production makes this estimate optimistic.'),
      ' The direction of the bias is stated rather than left to be discovered.'));
}

export default { render };
