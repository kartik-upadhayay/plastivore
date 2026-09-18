// The shortlist.
//
// THE RENDERER REFUSES TO DRAW WITHOUT SERVER-EMITTED CAVEATS. Not "hides the
// caveat block" - refuses, loudly, and says why. A results table that can
// appear without its qualifications is one deploy away from being a results
// table that does.

import { h, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import { summary as specSummary } from './feedstock.js';

const ZONE_LABEL = {
  other: '',
  first_shell: 'first shell',
  triad: 'CATALYTIC TRIAD',
};

let onSelect = () => {};

export function init(selectFn) { onSelect = selectFn; }

export function render() {
  const st = store.get();
  const d = st.design;
  const after = document.getElementById('shortlist-after');

  if (st.designLocked) {
    after.textContent = 'locked';
    fill('shortlist-body', lockedNotice(st));
    return;
  }
  if (!d) {
    after.textContent = '';
    fill('shortlist-body', h('p', { class: 'small faint' },
      st.designRunning ? 'running…' : 'No design has been run yet.'));
    return;
  }

  // ---- THE REFUSAL ------------------------------------------------------
  if (!Array.isArray(d.caveats) || d.caveats.length === 0) {
    after.textContent = 'refused';
    fill('shortlist-body', h('div', { class: 'bad' },
      h('h4', {}, 'Refusing to render this result'),
      h('p', {}, 'The server returned ', h('b', {}, String(d.variants ? d.variants.length : 0)),
        ' variants with an empty ', h('code', {}, 'caveats'), ' array. ',
        'Predictions are only meaningful alongside what they do not mean, so ',
        'this renderer treats missing caveats as a server fault rather than ',
        'drawing the table without them.')));
    return;
  }

  after.textContent =
    `${fmt.count(d.n_candidates)} ranked of ${fmt.count(d.n_proposed)} proposed · `
    + `Layer B ${fmt.ms(d.layer_b_ms)}`;

  fill('shortlist-body',
    h('p', { class: 'small faint' }, specSummary(d.feedstock)),
    counters(d),
    table(d, st.selectedVariantId),
    vetoRow(d),
    coverageRow(d),
    caveats(d.caveats));
}

function lockedNotice(st) {
  const verdict = st.gate ? st.gate.overall : 'not run';
  return h('div', { class: 'locked' },
    h('h3', {}, 'The design path is locked'),
    h('p', {}, 'The validation gate verdict in this session is ',
      h('b', {}, verdict), ', so ', h('code', {}, 'POST /api/design'),
      ' returns ', h('b', {}, '409'), ' and no novel prediction is shown.'),
    h('p', { class: 'tight' },
      'This is enforced in the API, not in the interface. The token is minted ',
      'server-side; the browser cannot produce one.'),
    h('p', { class: 'small' },
      'A tested hypothesis that failed, shown with the method that tested it, ',
      'is a stronger position than an untested claim that succeeded.'));
}

function counters(d) {
  const p = d.pareto || {};
  return h('div', { class: 'metrics' },
    m(fmt.count(d.variants.length), 'shown'),
    m(fmt.count(p.front1_size), 'on front 1', 'accent'),
    m(fmt.count(p.n_fronts), 'fronts'),
    m(fmt.count(d.n_singles), 'single mutants'),
    m(fmt.count(d.n_combinations), 'combinations'),
    m(fmt.ms(d.layer_b_ms), 'layer B'));
}

function m(v, l, cls) {
  return h('div', { class: 'metric' },
    h('span', { class: `v ${cls || ''}` }, v), h('span', { class: 'l' }, l));
}

// --------------------------------------------------------------------------

function table(d, selected) {
  const rows = d.variants.map((v) => {
    const esm = v.objectives.find((o) => o.name === 'intrinsic_likelihood') || {};
    const fit = v.objectives.find((o) => o.name === 'feedstock_fit') || {};
    const zone = ZONE_LABEL[v.active_site_zone] || '';
    return h('tr', {
      class: `pick ${v.variant_id === selected ? 'sel' : ''}`,
      onclick: () => onSelect(v.variant_id),
      ondblclick: () => onSelect(v.variant_id, { open: true }),
      title: [esm.caveat, fit.caveat].filter(Boolean).join('  |  '),
    },
      h('td', { class: 'mono' },
        h('a', {
          href: '#variant',
          onclick: (e) => { e.stopPropagation(); onSelect(v.variant_id, { open: true }); },
        }, v.variant_id)),
      h('td', {},
        h('span', { class: 'mono' }, fmt.mutations(v.mutations)),
        zone ? h('span', { class: 'sub' }, zone) : null,
        v.warnings && v.warnings.length
          ? h('span', { class: 'sub' }, `${v.warnings.length} warning${v.warnings.length > 1 ? 's' : ''}`)
          : null),
      h('td', { class: 'n' }, fmt.count(v.n_mutations)),
      h('td', { class: 'n' }, fmt.score(esm.raw),
        h('span', { class: 'sub' }, `${fmt.num(esm.percentile, 1)} pct`)),
      h('td', { class: 'n' }, fmt.num(fit.raw, 4)),
      h('td', { class: 'n' }, fmt.count(v.pareto_rank),
        v.boundary_point ? h('span', { class: 'sub' }, 'boundary') : null),
      h('td', { class: 'n' }, fmt.angstrom(v.min_triad_distance_A)),
      h('td', { class: 'n' }, fmt.num(v.burial, 2)),
      h('td', { class: 'n' }, fmt.interval(v.co2e_per_tonne, { withUnit: false })));
  });

  return h('div', {},
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'id'),
        h('th', {}, 'substitutions'),
        h('th', { class: 'n' }, 'n'),
        h('th', { class: 'n' }, 'ESM-2 Δ log-lik'),
        h('th', { class: 'n' }, 'feedstock fit'),
        h('th', { class: 'n' }, 'front'),
        h('th', { class: 'n' }, 'min Cα–Cα to triad'),
        h('th', { class: 'n' }, 'burial'),
        h('th', { class: 'n' }, 'kg CO₂e/t'))),
      h('tbody', {}, rows)),
    h('p', { class: 'small faint' },
      'Click a row to select it; click the variant id to open its detail. ',
      'The stability axis is a ', h('b', {}, 'proxy in arbitrary units'),
      ' — ProteinMPNN designability. It is not a free energy and it is ',
      'not a force field.'));
}

// --------------------------------------------------------------------------
// The veto count is SHOWN. A filter nobody can see is indistinguishable from
// a filter that does not exist.
// --------------------------------------------------------------------------

function vetoRow(d) {
  const v = d.vetoes;
  if (!v) return null;
  const open = { value: false };
  const detail = h('div', { style: { display: 'none' } },
    h('table', {},
      h('thead', {}, h('tr', {}, h('th', {}, 'reason'), h('th', { class: 'n' }, 'candidates'))),
      h('tbody', {}, Object.entries(v.reasons || {}).map(([r, n]) =>
        h('tr', {}, h('td', {}, r), h('td', { class: 'n' }, fmt.count(n)))))),
    h('p', { class: 'small faint' },
      'ProteinMPNN will happily propose mutating the catalytic serine to ',
      'something that packs better, because it measures designability, not ',
      'catalysis. A hard veto cannot be outvoted by a large gain on another ',
      'axis; a penalty can.'));

  return h('div', { class: 'warn', style: { marginTop: '14px' } },
    h('b', {}, v.summary),
    v.first_shell
      ? h('span', {}, ` · ${fmt.count(v.first_shell)} surviving candidates sit in the first shell and are flagged, not removed.`)
      : null,
    h('button', {
      class: 'small ghost', style: { marginLeft: '10px' },
      onclick: (e) => {
        open.value = !open.value;
        detail.style.display = open.value ? 'block' : 'none';
        e.target.textContent = open.value ? 'hide' : 'show the breakdown';
      },
    }, 'show the breakdown'),
    detail);
}

function coverageRow(d) {
  const c = d.coverage || {};
  return h('p', { class: 'small faint' },
    `Coverage: ESM-2 scores ${fmt.count(c.esm_positions)} positions, `,
    `ProteinMPNN ${fmt.count(c.mpnn_positions)}. Ranking uses the `,
    h('b', {}, `intersection of ${fmt.count(c.intersection)}`),
    `, and ${fmt.count(d.dropped_for_coverage)} single mutants were dropped `,
    'rather than scored on a partial axis.');
}

// --------------------------------------------------------------------------

function caveats(list) {
  return h('div', { class: 'caveats' },
    h('h3', {}, `What this is not (${list.length})`),
    h('ol', {}, list.map((c, i) => h('li', { class: i === 0 ? 'first' : '' }, c))),
    h('p', { class: 'small faint' },
      'Emitted by the server with the result, not written into the page.'));
}

export default { init, render };
