// The homepage — Image A, screen 1.
//
// The only dark surface in the app, and deliberately so: it is the front door,
// not the dashboard. Image B's dark treatment was rejected for the working
// screens because it is muddy on a weak projector; a hero band is a different
// job and reads as editorial rather than as a generic AI dashboard.
//
// Two visuals, and they answer different questions.
//
// The hero is a generated photograph of the substrate - the waste that exists.
// The band below it is `chainviz.js`: an abstract, LABELLED SCHEMATIC of a
// polymer chain being cut. It used to be a space-filling render of 6EQE, which
// was real and was not beautiful. The real structures stay where they are
// evidence rather than decoration: Results and Variant detail.

import { h, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import chainviz from './chainviz.js';

//: Every figure here is from handout §11 and carries its source on screen.
//: None of them are ours to round.
const STATS = [
  { n: '<1%', l: 'of clothing is recycled back into clothing', src: 'Ellen MacArthur Foundation' },
  { n: '7.8 Mt', l: "India's annual textile waste", src: 'UNEP' },
  { n: '59%', l: 'polyester share of global fibre output, 2024', src: 'Textile Exchange 2025' },
  { n: '98%', l: 'of recycled polyester comes from bottles, not clothes', src: 'Textile Exchange 2025' },
];

const STEPS = [
  ['01', 'Retrieval',
   'A curated scaffold library of characterised PET hydrolases, with residue numbering parsed from the structure rather than inferred by alignment.'],
  ['02', 'Generation',
   'Every substitution at every position where both objectives are defined, plus combinations. The catalytic triad is vetoed outright.'],
  ['03', 'Prediction',
   'ESM-2 650M masked marginals for evolutionary likelihood; ProteinMPNN v_48_020 for designability given the structure.'],
  ['04', 'Translation',
   'Non-dominated sort against the feedstock, then a Monte Carlo carbon scenario reported as an interval.'],
];

export function render() {
  const st = store.get();

  fill('statrow', STATS.map((s) => h('div', { class: 'tile' },
    h('span', { class: 'n' }, s.n),
    h('span', { class: 'l' }, s.l),
    h('span', { class: 'l', style: { opacity: '.72', marginTop: '3px' } }, s.src))));

  const v = document.getElementById('hero-version');
  if (v) v.textContent = st.health ? `PLASTIVORE v${st.health.app_version}` : 'PLASTIVORE';

  fill('home-how',
    h('h2', {}, 'How it works'),
    h('p', { class: 'sub' },
      'Four stages. The first three are a pure function of sequence, structure '
      + 'and model weights, so they are computed once and cached; everything '
      + 'downstream of your feedstock is recomputed on every request.'),
    h('div', { class: 'howgrid' }, STEPS.map(([n, t, p]) =>
      h('div', { class: 'step' },
        h('div', { class: 'n' }, n),
        h('h3', {}, t),
        h('p', {}, p)))));

  const g = st.gate;
  const enr = (g && g.enrichment) || {};
  fill('home-science',
    h('h2', {}, 'Proven against known science, before anything novel is shown'),
    h('p', { class: 'sub' },
      'The scoring has to rank mutations that other people published and '
      + 'measured above random substitutions ', h('b', {}, 'at the same positions'),
      ' — which controls for the fact that known-good mutations tend to sit '
      + 'at generally tolerant sites. Until it does, ',
      h('code', {}, 'POST /api/design'), ' returns ', h('b', {}, '409'), '.'),
    g
      ? h('div', { class: 'verdicts' },
        cell(g.overall, 'gate verdict',
          g.overall === 'PASS' ? 'checked at startup, before anything was shown'
            : 'the design path is locked'),
        cell(fmt.num(enr.t_observed, 2), 'T — mean within-position percentile',
          'the null is exactly 50 by construction'),
        cell(fmt.pval(enr.p_value), 'permutation p',
          `${fmt.count(enr.n_eligible)} published mutations, `
          + '10,000 position-matched draws'))
      : h('p', { class: 'sub' }, 'The gate has not been run in this session.'),
    h('p', { class: 'more' },
      h('a', { href: '#validation' }, 'See exactly how that was measured →')));

  chainviz.mount();
}

function cell(v, u, n) {
  return h('div', { class: 'cell' },
    h('span', { class: 'v' }, v),
    h('span', { class: 'u' }, u),
    n ? h('span', { class: 'n' }, n) : null);
}


export default { render };
