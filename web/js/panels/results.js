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

// --------------------------------------------------------------------------
// WHY THIS ONE LEADS.
//
// Pressing Run lands you here, and a table of fifty rows does not answer the
// question you actually asked. Every claim below is read off the payload - the
// front size, the percentile, the rank of the fit among the shortlist, the
// distance to the triad - so none of it can drift away from the numbers in the
// table underneath it, and the last paragraph says what it does not establish.
// --------------------------------------------------------------------------

export function renderWhy() {
  const st = store.get();
  const d = st.design;
  const box = document.getElementById('results-why');
  if (!box) return;
  if (!d || st.designLocked || !d.variants.length) { box.replaceChildren(); return; }

  const v = d.variants[0];
  const esm = v.objectives.find((o) => o.name === 'intrinsic_likelihood') || {};
  const fit = v.objectives.find((o) => o.name === 'feedstock_fit') || {};
  const fits = d.variants
    .map((x) => (x.objectives.find((o) => o.name === 'feedstock_fit') || {}).raw)
    .filter((x) => typeof x === 'number');
  const fitRank = fits.filter((x) => x > fit.raw).length + 1;
  const front1 = (d.pareto || {}).front1_size;
  const shell = v.active_site_zone === 'first_shell';

  const reasons = [
    [
      'Nothing dominates it.',
      `It is on front ${fmt.count(v.pareto_rank)} of ${fmt.count((d.pareto || {}).n_fronts)}`
      + `, one of ${fmt.count(front1)} candidates that no other candidate beats on `
      + 'both objectives at once. That is a property of the search, not a weighting '
      + 'anyone chose.',
    ],
    [
      'Evolution tolerates these substitutions.',
      `ESM-2 puts the combination in the ${fmt.num(esm.percentile, 1)}th percentile of `
      + `the ${fmt.count(d.n_candidates)} candidates scored for this scaffold `
      + `(Δ log-likelihood ${fmt.score(esm.raw)}).`,
    ],
    [
      fitRank === 1
        ? 'It is the best fit for the spec you set.'
        : `It is ${ordinal(fitRank)} on feedstock fit.`,
      `Fit ${fmt.num(fit.raw, 4)} against `
      + `${fmt.num(d.feedstock.crystallinity_pct, 0)}% crystallinity, `
      + `${fmt.num(d.feedstock.dye_load_pct_owf, 1)}% owf dye and `
      + `${fmt.num(d.feedstock.process_temp_c, 0)} °C. Change any of those and `
      + 'this ordering changes with them.',
    ],
    [
      shell ? 'It sits in the first shell, and is flagged for it.'
        : 'It stays away from the chemistry.',
      shell
        ? `Its nearest substitution is ${fmt.angstrom(v.min_triad_distance_A)} from the `
          + 'catalytic triad. First-shell positions are where real activity gains come '
          + 'from, so they are kept and flagged rather than removed.'
        : `The nearest substitution is ${fmt.angstrom(v.min_triad_distance_A)} from the `
          + 'catalytic triad, well outside the first shell. It changes the surface the '
          + 'substrate meets, not the residues that do the catalysis.',
    ],
  ];

  box.replaceChildren(h('div', { class: 'why' },
    h('div', { class: 'why-head' },
      h('h3', {}, 'Why this one leads'),
      h('span', { class: 'why-id mono' }, v.variant_id),
      h('span', { class: 'why-mut mono' }, fmt.mutations(v.mutations)),
      h('button', {
        class: 'small ghost', style: { marginLeft: 'auto' },
        onclick: () => onSelect(v.variant_id, { open: true }),
      }, 'Open the full record')),
    h('ol', { class: 'why-list' }, reasons.map(([lead, body]) =>
      h('li', {}, h('b', {}, lead), ' ', body))),
    h('p', { class: 'why-not' },
      h('b', {}, 'What this does not say. '),
      'It is a ranking, not a measurement. Nothing here has been made in a lab. ',
      'The stability axis is a proxy that ',
      h('b', {}, 'fails its own validation'),
      ', the combination score assumes the three substitutions act independently, ',
      'and the carbon figure is a modelled interval conditioned on the fit score '
      + 'above. All of that is itemised below.')));
}

function ordinal(n) {
  const suffix = n % 100 >= 11 && n % 100 <= 13 ? 'th'
    : ['th', 'st', 'nd', 'rd'][n % 10] || 'th';
  return `${fmt.count(n)}${suffix}`;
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

export default { init, render, renderWhy };
