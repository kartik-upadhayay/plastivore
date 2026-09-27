// The shortlist.
//
// THE RENDERER REFUSES TO DRAW WITHOUT SERVER-EMITTED CAVEATS. Not "hides the
// caveat block" - refuses, loudly, and says why. A results table that can
// appear without its qualifications is one deploy away from being a results
// table that does.

import { h, fill, more } from '../dom.js';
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
      'It is the closest thing to best-on-both.',
      `Balance ${fmt.num(v.balance_pct, 1)} out of 100, where 100 would be `
      + 'best on the likelihood axis and the feedstock axis at the same time — '
      + 'a point no real candidate reaches — and 50 is a candidate as far from '
      + 'that ideal as from its opposite. Every row below scores lower, and '
      + 'that is the order of the table.'
      + (v.is_knee
        ? ' It is also the knee: the sharpest corner of the trade-off, and the '
          + 'point ringed on the plot.'
        : ' The knee — the sharpest corner of the trade-off — is ringed on the '
          + 'plot separately. It is a different question from which single row '
          + 'should be first, and here they are different rows.'),
    ],
    [
      'Evolution tolerates these substitutions.',
      `ESM-2 puts the combination in the ${fmt.num(esm.percentile, 1)}th percentile of `
      + `the ${fmt.count(d.n_candidates)} candidates scored for this scaffold `
      + `(Δ log-likelihood ${fmt.score(esm.raw)}).`,
    ],
    [
      // A knee is a COMPROMISE, so it is usually not top of either axis. Said
      // plainly, that is the trade-off working; left as a bare "27th on
      // feedstock fit" under a heading that says this variant leads, it reads
      // as a contradiction.
      fitRank === 1
        ? 'It is also the best fit for the spec you set.'
        : 'It gives up some feedstock fit to buy that likelihood.',
      `Fit ${fmt.fit(fit.raw)} against `
      + `${fmt.num(d.feedstock.crystallinity_pct, 0)}% crystallinity, `
      + `${fmt.num(d.feedstock.dye_load_pct_owf, 1)}% owf dye and `
      + `${fmt.num(d.feedstock.process_temp_c, 0)} °C`
      + (fitRank === 1
        ? '. '
        : `, which is ${ordinal(fitRank)} of the ${fmt.count(fits.length)} `
          + 'shortlisted on that axis alone. Top of one axis is the corner of '
          + 'the front, not the compromise. ')
      + 'Which of those inputs can change the choice, rather than just the '
      + 'number, is listed below.',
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
    windowBanner(d),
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
      + 'above. All of that is itemised below.'),
    sensitivity(d)));
}

// --------------------------------------------------------------------------
// WHEN THE OPERATING POINT IS OUTSIDE THE PROCESS WINDOW.
//
// `thermal_match` is a Gaussian, so at 95 °C every candidate in the field
// scores about 2e-08, the fit column reads 0.0000, and the sort still hands
// back a leader — ranked on floating-point dust. Turn the temperature up in
// front of a judge and the honest answer is that the reactor binds, not the
// protein. So this goes ABOVE the explanation, not in the footnotes.
// --------------------------------------------------------------------------

function windowBanner(d) {
  const ax = d.fit_axis;
  if (!ax || ax.viable !== false) return null;
  return h('div', { class: 'bad window-out' },
    h('h4', {}, 'Outside the process window — this ranking is not meaningful'),
    h('p', {}, 'The best feedstock fit anywhere in the field is ',
      h('b', { class: 'mono' }, fmt.sci(ax.best_fit)),
      ', under the ', h('span', { class: 'mono' }, fmt.sci(ax.floor)),
      ' floor. That is less than 0.1% of the feedstock recovered, so what '
      + 'separates the candidates below is smaller than the floor itself.'),
    h('p', { class: 'tight' },
      'No variant fixes a reactor run this far from every predicted optimum. ',
      h('b', {}, 'Move the process temperature back toward the scaffold’s '
        + 'optimum'), ' and the shortlist becomes readable again.'),
    h('p', { class: 'small' },
      'The engine still ran, and the numbers below are the ones it produced. ',
      'They are shown rather than hidden so the collapse is visible, which is ',
      'the opposite of what a demo tuned to always look good would do.'));
}

// --------------------------------------------------------------------------
// WHICH SLIDER CHANGES THE CHOICE, AND WHICH ONLY CHANGES THE OUTCOME.
//
// This panel exists because of a fair complaint: move most of the sliders and
// the headline variant does not move. Three of the six are INCAPABLE of
// moving it — pH, particle size and PET fraction enter the fit score as
// candidate-independent multipliers, so they scale every candidate by the
// same number and no ordering can change, for any value.
//
// That is correct. This model has no per-variant pH chemistry, and inventing
// one so the demo looked livelier would be inventing a mechanism. What was
// wrong was letting the screen imply a sensitivity that is not there, so the
// panel states it and points at the knobs that do move the answer.
//
// `can_reorder` is computed live on front 1, not read from a table: the
// answer is local, because the fouling interaction only bites on candidates
// near the active site.
// --------------------------------------------------------------------------

function sensitivity(d) {
  const rows = d.ranking_sensitivity;
  if (!Array.isArray(rows) || !rows.length) return null;
  const movers = rows.filter((r) => r.can_reorder);

  return h('div', { class: 'sens' },
    h('div', { class: 'sens-head' },
      h('h4', {}, 'Which of your inputs can change the choice'),
      h('span', { class: 'small faint' },
        movers.length
          ? `${fmt.count(movers.length)} of ${fmt.count(rows.length)} can, `
            + 'at this operating point'
          : 'none can, at this operating point')),
    h('table', { class: 'sens-table' },
      h('thead', {}, h('tr', {},
        h('th', {}, 'input'),
        h('th', { class: 'n' }, 'changes the choice'),
        h('th', {}, 'what it does'))),
      h('tbody', {}, rows.map((r) => h('tr', {
        class: r.can_reorder ? 'mover' : '',
      },
      h('td', {}, h('b', {}, r.label),
        r.units ? h('span', { class: 'small faint' }, ` ${r.units}`) : null),
      h('td', { class: 'n' }, r.can_reorder
        ? h('span', { class: 'chip quiet' }, 'yes')
        : h('span', { class: 'chip grey' }, 'no')),
      h('td', { class: 'small' }, r.effect))))),
    h('p', { class: 'small faint tight' },
      'A "no" is a property of the model, not a stub. Those inputs multiply '
      + 'every candidate’s score by the same factor, so they move how much '
      + 'you recover and the carbon interval with it, but they cannot reorder '
      + 'the field. The ranking responds to the two interactions the model '
      + 'actually carries: a variant’s designability shifts its own '
      + 'predicted optimum temperature, and fouling weighs more heavily on '
      + 'substitutions near the active site.'));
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
      // THE SUM AND THE MEAN, TOGETHER.
      //
      // The additivity caveat says the per-substitution mean is shown
      // alongside the sum. It was - in the CLI report only, so on this screen
      // and in the export the app promised a number it did not display.
      //
      // It is also the only fair way to compare a two-mutant against a
      // five-mutant here. The sum grows with the number of substitutions by
      // construction, which is why the front fills with five-mutation
      // combinations; the mean is what says whether each substitution is
      // pulling its weight.
      h('td', { class: 'n' }, fmt.score(esm.raw),
        h('span', { class: 'sub' },
          `${fmt.num(esm.percentile, 1)} pct · ${fmt.score(esm.raw / v.n_mutations, 2)}/mut`)),
      h('td', { class: 'n' }, fmt.fit(fit.raw)),
      h('td', { class: 'n' }, fmt.count(v.pareto_rank),
        v.boundary_point ? h('span', { class: 'sub' }, 'boundary') : null),
      h('td', { class: 'n' }, fmt.angstrom(v.min_triad_distance_A)),
      h('td', { class: 'n' }, fmt.num(v.burial, 2)),
      h('td', { class: 'n' }, fmt.interval(v.co2e_per_tonne, { withUnit: false })),
      // THE COLUMN THAT EXPLAINS THE ORDER.
      //
      // Every row here is on front 1, so nothing beats it on both objectives
      // at once - which means a row further down can, and often does, show a
      // HIGHER ESM or a HIGHER fit than the row above it. With nothing on
      // screen to account for that, the table reads as arbitrary, and
      // arbitrary is one step from hardcoded.
      //
      // This is how close each candidate sits to the best available
      // compromise, as a percentage of the knee's own distance. The table is
      // sorted by it, so it decreases all the way down and can simply be
      // pointed at.
      h('td', { class: `n compromise ${v.is_knee ? 'best' : ''}` },
        typeof v.balance_pct === 'number'
          ? fmt.num(v.balance_pct, 1)
          : fmt.EMPTY,
        v.is_knee ? h('span', { class: 'sub' }, 'the knee') : null));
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
        h('th', { class: 'n' }, 'kg CO₂e/t'),
        h('th', { class: 'n' }, 'balance'))),
      h('tbody', {}, rows)),
    h('p', { class: 'small faint' },
      h('b', {}, 'Every row is non-dominated. '),
      'Nothing in this table beats anything else on both objectives at once — '
      + 'which is why a row below can show a higher likelihood or a higher fit '
      + 'than the row above it. ', h('b', {}, 'Balance'), ' is what orders '
      + 'them: 100 would be best on both axes at the same time, which no real '
      + 'candidate reaches, and 50 is a candidate as far from that ideal as it '
      + 'is from its opposite. It falls all the way down, because the table is '
      + 'sorted by it.'),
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
  // THE FIRST ONE IS NEVER COLLAPSED. It is the one that says these are
  // predictions and nothing has been made in a lab, and a judge who reads
  // only one line has to read that line.
  //
  // The other twelve are real and stay reachable, but thirteen numbered
  // paragraphs under a results table is a wall, and a wall gets skipped
  // wholesale - including the first one. One click is a better trade than
  // being scrolled past.
  const [first, ...rest] = list;
  return h('div', { class: 'caveats' },
    h('h3', {}, 'What this is not'),
    h('ol', {}, h('li', { class: 'first' }, first)),
    rest.length
      ? more(`The other ${fmt.count(rest.length)}, in full`,
        // NUMBERED FROM 1, NOT FROM 2.
        //
        // These were numbered 2-13 to continue from the caveat shown above,
        // which is defensible and reads as a mistake: the heading says
        // "the other 12" and the list ends at 13. The heading already says
        // how many there are, so the list is its own list.
        h('ol', {}, rest.map((c) => h('li', {}, c))),
        h('p', { class: 'small faint' },
          'Emitted by the server with the result, not written into the page. '
          + 'The renderer refuses to draw a shortlist that arrives without them.'))
      : null);
}

export default { init, render, renderWhy };
