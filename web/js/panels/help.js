// Help.
//
// The link used to go to Library, which was a bug. What replaces it is not a
// stub: a judge who picks up the keyboard has about a minute to work out what
// they are looking at, and this is the page that answers the four questions
// they will actually have — what the chips mean, what to press, what to do
// when something looks wrong, and what the words mean.
//
// Everything here that has a number in it reads that number off the live
// state, so the page cannot describe a machine other than the one running it.

import { h, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';

const SCREENS = [
  ['New design', '#design',
   'Set the waste stream. Every field is recomputed on each request; none of it '
   + 'is cached. The candidate count and the veto count update with it.'],
  ['Results', '#results',
   'The design space as a scatter of every candidate scored, the non-dominated '
   + 'front picked out, and the ranked shortlist. Opens by explaining why the '
   + 'top variant ranks where it does.'],
  ['Validation', '#validation',
   'The test the scoring had to pass before any of this was allowed to display, '
   + 'the freeze proof for the benchmark, and the cache with a recompute button.'],
  ['Impact', '#impact',
   'The carbon scenario, as intervals, with the parameters and their sources '
   + 'and an exact account of where the width of the interval comes from.'],
  ['Library', '#library',
   'The scaffold this is built on, its numbering authority, and a box to paste '
   + 'a sequence of your own for a live scan.'],
];

const ACTIONS = [
  ['Move a slider on New design',
   'The ranking re-sorts and the Layer B timer in the bar changes. Set it back '
   + 'and the ranking returns, but the timing does not repeat exactly — '
   + 'identical timings would mean a lookup table.'],
  ['Press Run PLASTIVORE',
   'Runs the pipeline and takes you to Results, which opens with why the top '
   + 'variant leads.'],
  ['Pin for comparison, then change the spec',
   'The previous front is drawn behind the live one as a dashed ghost, so the '
   + 'trade-off is watched moving rather than remembered.'],
  ['Click a variant id',
   'Opens its full record: the structure, the mutation map, the objectives with '
   + 'their caveats, and the synthesis-ready sequence.'],
  ['Recompute everything from scratch, on Validation',
   'Purges the cache, recomputes on the GPU, reports the maximum absolute '
   + 'difference against a stated tolerance, then re-runs the design and says '
   + 'whether the ranking came back unchanged.'],
  ['Paste a sequence in Library',
   'A live scan on this machine, offline. A sequence already in the library is '
   + 'recognised by hash and returns the cached scan rather than faking a wait.'],
];

const VOCAB = [
  ['Layer A / Layer B',
   'Layer A is a pure function of sequence, structure and model weights, so it '
   + 'is cached: the same input cannot produce a different answer. Layer B is '
   + 'everything downstream of a number you can change, and it is recomputed '
   + 'every request. The two chips in the bar say which you are looking at.'],
  ['T',
   'The mean within-position percentile of the benchmark mutations. Its null is '
   + 'exactly 50 by construction, because it averages over all 19 substitutions '
   + 'available at a position — so a benchmark mutation has to beat the '
   + 'other 18 things that could have happened at the same site.'],
  ['Non-dominated front',
   'The candidates that no other candidate beats on every objective at once. '
   + 'It is a property of the search, not a weighting anyone chose, which is '
   + 'why there is a front rather than a single winner.'],
  ['Stability proxy',
   'ProteinMPNN designability, in arbitrary units. It is NOT a free energy and '
   + 'there is no force field anywhere in this app. On this benchmark it fails '
   + 'the one quantitative claim it makes; the Validation screen shows that '
   + 'rather than hiding it.'],
  ['Veto',
   'Substitutions at the catalytic triad are removed before ranking rather than '
   + 'penalised, because a large enough gain on another axis could otherwise '
   + 'surface a dead enzyme. The count is shown; a filter nobody can see is '
   + 'indistinguishable from one that is not there.'],
  ['Freeze proof',
   'Evidence that the benchmark entered the repository before any scoring code '
   + 'existed — by commit ancestry, not by dates, because every commit that '
   + 'day shares one date.'],
  ['Interval',
   'A range reported as a range. Carbon figures are never given as one number: '
   + 'the underlying parameters are published as ranges, and collapsing one '
   + 'invents precision no source supports.'],
];

export function render() {
  const st = store.get();
  const hz = st.health || {};
  const dev = (hz.device || {}).chosen || {};
  const g = st.gate;

  fill('help-body',
    h('div', { class: 'cols c-7-5' },
      h('div', {},
        h('h3', {}, 'The five screens'),
        h('table', {},
          h('tbody', {}, SCREENS.map(([name, href, what]) => h('tr', {},
            h('td', { style: { whiteSpace: 'nowrap' } },
              h('a', { href }, name)),
            h('td', { class: 'small' }, what))))),

        h('h3', {}, 'Things worth trying'),
        h('table', {},
          h('tbody', {}, ACTIONS.map(([what, effect]) => h('tr', {},
            h('td', {}, what),
            h('td', { class: 'small' }, effect))))),

        h('h3', {}, 'Vocabulary'),
        h('dl', { class: 'helpdl' }, VOCAB.flatMap(([term, meaning]) => [
          h('dt', {}, term),
          h('dd', {}, meaning),
        ]))),

      h('div', {},
        h('h3', {}, 'This machine, right now'),
        h('table', {},
          h('tbody', {},
            row('Compute', dev.device === 'cuda'
              ? `${dev.device_name} · ${dev.dtype}`
              : 'CPU — the bar turns red when this happens, because an '
                + 'answer believed to have come from the GPU when it did not '
                + 'is a misrepresentation'),
            row('Network', hz.offline_enforced
              ? 'offline enforced — nothing on this path can reach it'
              : 'NOT enforced'),
            row('Warm-up', hz.warm_seconds
              ? `${fmt.secs(hz.warm_seconds)} before the server accepted a request`
              : '—'),
            row('Gate', g ? `${g.overall} · design path ${g.design_locked ? 'LOCKED' : 'open'}`
              : 'not run'),
            row('Cached entries', fmt.count((st.provenance || {}).summary
              ? st.provenance.summary.entry_count : 0)))),

        h('h3', {}, 'If something looks wrong'),
        h('dl', { class: 'helpdl' },
          h('dt', {}, 'The design panel is locked'),
          h('dd', {}, 'That is the gate refusing, and it is the point. ',
            h('code', {}, 'POST /api/design'), ' returns ', h('b', {}, '409'),
            ' until the validation gate passes in this session. Run it from the ',
            h('a', { href: '#validation' }, 'Validation'), ' screen.'),
          h('dt', {}, 'The bar says CPU ONLY in red'),
          h('dd', {}, 'The GPU was unavailable when the server started. Results '
            + 'are still correct, but a scan takes far longer. Check the laptop '
            + 'is on mains and on a performance power plan, then restart.'),
          h('dt', {}, 'A 3D viewer says WebGL is unavailable'),
          h('dd', {}, 'Some display drivers refuse it. Every annotation the '
            + 'viewer would show is on the sequence track above it, which is '
            + 'plain SVG and always renders.'),
          h('dt', {}, 'The page says it cannot reach the API'),
          h('dd', {}, 'The server is not running. Start it with ',
            h('code', {}, '.\\run.ps1'), ' and wait for it to warm up — it '
            + 'deliberately does not listen until the models are loaded and the '
            + 'gate has run.')),

        h('h3', {}, 'The API, if you would rather read JSON'),
        h('p', { class: 'small' },
          'Every screen here is a view over these. Nothing is computed in the '
          + 'browser except the charts.'),
        h('pre', { class: 'code' },
          'GET  /api/health\n'
          + 'GET  /api/scaffolds        /api/scaffolds/ispetase_wt\n'
          + 'GET  /api/benchmark        hash and freeze proof, not the entries\n'
          + 'GET  /api/gate             /api/lca/params   /api/provenance\n'
          + 'POST /api/gate/run         mints a token on PASS\n'
          + 'POST /api/design           409 without that token\n'
          + 'POST /api/sequence/ingest  202 and a job, then SSE\n'
          + 'POST /api/recompute        /api/provenance/verify'),
        h('p', { class: 'small faint' },
          'The benchmark endpoint deliberately does not serve the entries. '
          + 'Withholding them keeps the displayed verdict something the server '
          + 'computed rather than something this page could have assembled.'))));
}

function row(k, v) {
  return h('tr', {}, h('td', { style: { whiteSpace: 'nowrap' } }, k),
    h('td', { class: 'small' }, v));
}

export default { render };
