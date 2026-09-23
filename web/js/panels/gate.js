// THE CENTREPIECE — Image A, screen 5.
//
// Built first, so it is not the thing that runs out of time. The histogram
// matters more than the number: a baseline distribution with the observed
// value marked on it is a claim a judge can evaluate by eye, where a bare
// enrichment factor is a number they have to take on trust.
//
// The mockup's `12.4x enrichment` and `5/5 recovered` are invented, and
// `12.4x` is the most dangerous number in any of them: a plausible-looking
// figure no run produced. What ships here is the enrichment the gate actually
// measured, and a per-entry recovery table naming every published mutation it
// was tested on — including the one it ranks badly.
//
// On anything other than PASS this panel goes red and the design path locks.
// The lock is enforced by the API returning 409; this is only its picture.

import { h, s, fill, kv, copyButton, more } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api from '../api.js';

let onPassed = async () => {};

/** main.js supplies the design run, so a PASS produces a result immediately
 *  rather than leaving an empty table for someone to notice and click. */
export function init(runDesign) { onPassed = runDesign; }

export function render() {
  const st = store.get();
  const g = st.gate;
  const panel = document.getElementById('panel-gate');
  const after = document.getElementById('gate-after');

  if (!g || !g.overall) {
    panel.classList.remove('failed');
    after.textContent = '';
    fill('gate-body',
      h('p', { class: 'small' },
        'The gate has not been run in this session. Until it passes, ',
        h('code', {}, 'POST /api/design'), ' returns ', h('b', {}, '409'), '.'),
      h('div', { class: 'btnrow' },
        h('button', { class: 'primary', onclick: run, disabled: st.gateRunning },
          st.gateRunning ? 'running the gate…' : 'Run the validation gate')));
    return;
  }

  const enr = g.enrichment || {};
  const passed = g.overall === 'PASS';
  panel.classList.toggle('failed', !passed);
  after.textContent = `criterion ${g.criterion_version} · ${fmt.count(g.benchmark_entry_count)} frozen entries`;

  // The left column is the TEST, the right column is the BENCHMARK it was run
  // against. Splitting them that way also balances the heights: the earlier
  // arrangement left 774 px of white under the histogram, because a 14-row
  // recovery list is far taller than two charts.
  // WHAT STAYS VISIBLE IS THE ARGUMENT. What collapses is the apparatus.
  //
  // This screen ran to four screens of scrolling, and somebody who is not a
  // statistician meets that and decides not to engage - which loses us the
  // material the screen exists to show. The shape is now: the verdict, how
  // the gate works, the three charts that make the case, and the one result
  // that FAILED. Everything else is one click away behind a summary that says
  // what is in it. Nothing is deleted.
  fill('gate-body',
    headline(g, enr),
    howItWorks(g, enr),
    h('div', { class: 'cols c-7-5' },
      h('div', {},
        enrichmentBars(enr),
        histogram(enr),
        perEntryStrip(enr),
        // The pullquote sits under the charts rather than beside them: the
        // recovery table is 14 rows tall and the charts are not, so leaving
        // all three right-hand blocks stacked opened a column of white here.
        pullquote()),
      h('div', {}, recovered(enr), benchmarkComposition(g, enr))),
    // The proxy that fails its own validation stays on the surface. Burying
    // the single negative result behind a disclosure would invert the point
    // of volunteering it.
    stability(g.stability_sign_agreement),
    more('The statistics behind this — conditions, baselines, discrimination, ablation, power, and five caveats',
      h('div', { class: 'cols c-1-1' },
        h('div', {}, conditionsTable(g), baselines(enr), powerNote(enr)),
        h('div', {}, discrimination(enr), ablation(enr))),
      enrichmentCaveats(enr)),
    h('div', { class: 'btnrow' },
      h('button', { class: 'ghost', onclick: run, disabled: store.get().gateRunning },
        store.get().gateRunning ? 'running…' : 'Re-run the gate'),
      h('span', { class: 'small faint' },
        'Re-running recomputes the permutation test from the frozen benchmark.')));
}

// --------------------------------------------------------------------------

function headline(g, enr) {
  return h('div', {},
    h('div', { class: 'metrics' },
      metric(fmt.num(enr.t_observed, 2), 'T (within-position percentile)', 'accent'),
      metric(fmt.pval(enr.p_value), 'permutation p'),
      metric(`${fmt.num(enr.ci_low, 2)}–${fmt.num(enr.ci_high, 2)}`, 'bootstrap 95% CI'),
      metric(fmt.count(enr.n_eligible), 'eligible entries'),
      metric(fmt.num(enr.auroc, 4), 'AUROC')),
    h('p', { class: 'small' }, h('b', {}, 'Reason: '), g.reason));
}

// --------------------------------------------------------------------------
// THE WHOLE GATE, IN FOUR STEPS.
//
// A statistician reads the histogram and knows what happened. Everybody else
// needs to be told what the test WAS before any of the charts mean anything,
// and a paragraph asking them to hold four ideas at once is how you lose
// them. Four boxes and three arrows hold the same argument at a glance, and
// every number in them is read off the payload rather than written here.
// --------------------------------------------------------------------------

function howItWorks(g, enr) {
  const t = enr.t_observed;
  const steps = [
    ['Freeze a benchmark',
     `${fmt.count(g.benchmark_entry_count)} published variants`,
     'Committed before any scoring code existed'],
    ['Score every one',
     'Within-position percentile',
     'How each known winner ranks among the 19 alternatives at its own site'],
    ['Beat chance',
     t === undefined ? '—' : `${fmt.num(t, 1)} vs 50`,
     'A random substitution averages 50 by construction, so 50 is the null'],
    ['Only then, design',
     g.overall === 'PASS' ? 'Unlocked' : 'Locked',
     'Without a token the design endpoint returns 409'],
  ];

  return h('div', { class: 'gateflow' },
    steps.map(([title, value, sub], i) => [
      h('div', { class: `gf-step ${i === 3 ? (g.overall === 'PASS' ? 'pass' : 'fail') : ''}` },
        h('span', { class: 'gf-title' }, title),
        h('span', { class: 'gf-value' }, value),
        h('span', { class: 'gf-sub' }, sub)),
      i < steps.length - 1 ? h('span', { class: 'gf-arrow', 'aria-hidden': 'true' }) : null,
    ]));
}

function metric(value, label, cls) {
  return h('div', { class: 'metric' },
    h('span', { class: `v ${cls || ''}` }, value),
    h('span', { class: 'l' }, label));
}

// --------------------------------------------------------------------------
// Enrichment, as two bars. The mockup's version of this said "12.4x".
// --------------------------------------------------------------------------

function enrichmentBars(enr) {
  const ours = enr.t_observed;
  const base = enr.null_mean;
  const crit = enr.critical_value;
  if (!Number.isFinite(ours)) return null;
  const pct = (v) => `${Math.max(0, Math.min(100, v))}%`;

  return h('div', {},
    h('h3', {}, 'Ranking of known beneficial mutations'),
    h('div', { class: 'enrichbars' },
      h('div', { class: 'enrichrow' },
        h('div', { class: 'lab' }, h('b', {}, 'PLASTIVORE'), 'position-matched'),
        h('div', { class: 'track' }, h('div', { class: 'fill', style: { width: pct(ours) } })),
        h('div', { class: 'val' }, fmt.num(ours, 2))),
      h('div', { class: 'enrichrow' },
        h('div', { class: 'lab' }, h('b', {}, 'Random baseline'), '10,000 draws'),
        h('div', { class: 'track' }, h('div', { class: 'fill base', style: { width: pct(base) } })),
        h('div', { class: 'val' }, fmt.num(base, 2))),
      h('div', { class: 'enrichrow' },
        h('div', { class: 'lab' }, h('b', {}, 'Pass threshold'), 'pre-registered'),
        h('div', { class: 'track' }, h('div', { class: 'fill base', style: { width: pct(crit) } })),
        h('div', { class: 'val' }, fmt.num(crit, 2)))),
    h('p', { class: 'small faint' },
      'T is the mean within-position percentile, so ',
      h('b', {}, 'the null is exactly 50 by construction'),
      ' — it is the average over all 19 substitutions available at a ',
      'position. A benchmark mutation has to beat the other 18 things that ',
      'could have happened at the same site.'));
}

// --------------------------------------------------------------------------
// The histogram. Judge it by eye.
// --------------------------------------------------------------------------

function histogram(enr) {
  const counts = enr.null_histogram;
  const edges = enr.null_bin_edges;
  if (!counts || !edges || counts.length + 1 !== edges.length) return null;

  const W = 660, H = 208, L = 40, R = 14, T = 14, B = 34;
  const iw = W - L - R, ih = H - T - B;
  const lo = edges[0], hi = edges[edges.length - 1];
  const maxN = Math.max(...counts);
  const x = (v) => L + ((v - lo) / (hi - lo)) * iw;
  const y = (n) => T + ih - (n / maxN) * ih;

  const bars = counts.map((n, i) => s('rect', {
    class: 'bar',
    x: x(edges[i]) + 0.4,
    y: y(n),
    width: Math.max(0.8, x(edges[i + 1]) - x(edges[i]) - 0.8),
    height: T + ih - y(n),
  }));

  const ticks = [];
  for (let v = Math.ceil(lo / 10) * 10; v <= hi; v += 10) {
    ticks.push(s('line', { class: 'axis', x1: x(v), y1: T + ih, x2: x(v), y2: T + ih + 4 }));
    ticks.push(s('text', { class: 'tick', x: x(v), y: T + ih + 15, 'text-anchor': 'middle', text: String(v) }));
  }

  const marks = [];
  const mark = (v, cls, label, dy) => {
    if (!Number.isFinite(v)) return;
    marks.push(s('line', { class: cls, x1: x(v), y1: T - 2, x2: x(v), y2: T + ih }));
    marks.push(s('text', {
      class: 'axlab', x: Math.min(x(v) + 5, W - R - 120), y: T + dy, text: label,
    }));
  };
  mark(enr.critical_value, 'crit',
    `critical value ${fmt.num(enr.critical_value, 1)} (α = 0.05)`, 26);
  mark(enr.t_observed, 'obs', `observed T = ${fmt.num(enr.t_observed, 2)}`, 12);

  return h('div', {},
    h('h3', {}, 'The baseline this had to beat'),
    s('svg', {
      viewBox: `0 0 ${W} ${H}`, width: '100%', role: 'img',
      'aria-label': `Null distribution of T with the observed value at ${fmt.num(enr.t_observed, 2)}`,
    },
      bars,
      s('line', { class: 'axis', x1: L, y1: T + ih, x2: W - R, y2: T + ih }),
      ticks, marks,
      s('text', { class: 'axlab', x: L, y: H - 3, text: 'T — mean within-position percentile' })),
    h('p', { class: 'small faint' },
      enr.method_label || '',
      '. Each draw substitutes a random alternative residue ',
      h('b', {}, 'at the same position'), ', which controls for the fact that ',
      'known-good mutations tend to sit at generally tolerant positions. ',
      `Null mean ${fmt.num(enr.null_mean, 2)}, sd ${fmt.num(enr.null_sd, 2)}.`));
}

// --------------------------------------------------------------------------
// Every benchmark mutation as one dot, against the null it had to beat.
//
// The recovery table beside this gives the same fourteen numbers. This gives
// them as a picture, which is the thing the demo actually asks a judge to do:
// look at where the dots sit relative to the band and decide for yourself.
// --------------------------------------------------------------------------

function perEntryStrip(enr) {
  const pcts = enr.per_entry_percentile || [];
  const labels = enr.entry_labels || [];
  if (pcts.length < 2) return null;

  const W = 660, H = 132, L = 8, R = 8, T = 30, B = 30;
  const iw = W - L - R;
  const x = (v) => L + (Math.max(0, Math.min(100, v)) / 100) * iw;
  const mid = T + (H - T - B) / 2;

  const band = [];
  if (Number.isFinite(enr.null_mean) && Number.isFinite(enr.null_sd)) {
    band.push(s('rect', {
      x: x(enr.null_mean - enr.null_sd), y: T,
      width: x(enr.null_mean + enr.null_sd) - x(enr.null_mean - enr.null_sd),
      height: H - T - B, fill: 'var(--ink-faint)', 'fill-opacity': 0.13,
    }));
  }

  const rules = [
    [50, 'var(--ink-faint)', 'null = 50'],
    [enr.critical_value, 'var(--amber)', 'pass threshold'],
    [enr.t_observed, 'var(--accent)', 'mean of these dots'],
  ].filter(([v]) => Number.isFinite(v)).flatMap(([v, colour, label], i) => [
    s('line', {
      x1: x(v), y1: T - 6, x2: x(v), y2: H - B + 4,
      stroke: colour, 'stroke-width': v === enr.t_observed ? 2 : 1,
      'stroke-dasharray': v === enr.t_observed ? '' : '3 3',
    }),
    s('text', {
      class: 'tick', x: x(v), y: i === 1 ? T - 14 : T - 2,
      'text-anchor': v > 80 ? 'end' : 'middle', fill: colour, text: label,
    }),
  ]);

  // Vertical jitter is deterministic, not random: the same run must draw the
  // same picture twice.
  const dots = pcts.map((v, i) => {
    const dy = ((i % 5) - 2) * 7.5;
    const miss = v <= 50;
    return s('circle', {
      cx: x(v), cy: mid + dy, r: 4.4,
      fill: miss ? 'var(--fail)' : 'var(--accent)',
      'fill-opacity': miss ? 1 : 0.72,
      stroke: '#fff', 'stroke-width': 1,
    }, s('title', { text: `${labels[i] || ''}  ${fmt.num(v, 1)}th percentile` }));
  });

  const ticks = [0, 25, 50, 75, 100].map((v) => s('text', {
    class: 'tick', x: x(v), y: H - 12,
    'text-anchor': v === 0 ? 'start' : v === 100 ? 'end' : 'middle',
    text: String(v),
  }));

  const misses = pcts.filter((v) => v <= 50).length;

  return h('div', {},
    h('h3', {}, 'Every benchmark mutation, as one dot'),
    s('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', role: 'img',
      'aria-label': `${pcts.length} benchmark mutations plotted by percentile; `
        + `${misses} at or below the median` },
      band, rules, dots, ticks,
      s('line', { class: 'axis', x1: L, y1: H - B + 4, x2: W - R, y2: H - B + 4 }),
      s('text', { class: 'axlab', x: L, y: H - 1,
        text: 'within-position percentile' })),
    h('p', { class: 'small faint' },
      'Shaded band is one standard deviation either side of the null mean. ',
      misses
        ? h('span', {},
          h('b', { style: { color: 'var(--fail)' } },
            `${fmt.count(misses)} of ${fmt.count(pcts.length)} fall at or below `
            + 'the median'),
          ' and are drawn in red rather than dropped.')
        : 'Every one of them is above the median.'));
}

// --------------------------------------------------------------------------
// Recovered known mutations. Named, one row each, including the miss.
// --------------------------------------------------------------------------

function recovered(enr) {
  const labels = enr.entry_labels || [];
  const pcts = enr.per_entry_percentile || [];
  const ids = enr.entry_ids || [];
  if (!labels.length || labels.length !== pcts.length) return null;

  const rows = labels.map((label, i) => {
    const pct = pcts[i];
    const ok = pct > 50;
    // The internal entry id (`ispetase-b07`) was on a second line here. It is
    // bookkeeping, not something a judge needs, and it doubled the height of
    // this list. It survives as the tooltip.
    return h('div', { class: 'row', title: ids[i] || '' },
      h('span', { class: ok ? 'tick' : 'cross' }, ok ? tickIcon() : crossIcon()),
      h('span', { class: 'src mono' }, label),
      h('span', { class: 'cnt' }, fmt.num(pct, 1)));
  });
  const hits = pcts.filter((p) => p > 50).length;

  return h('div', { class: 'recovered' },
    h('h4', {}, 'Recovered known mutations'),
    h('p', { class: 'small faint tight' },
      'Published, measured, beneficial. The figure is each one’s percentile ',
      'among the 19 substitutions available at its own position.'),
    h('p', { class: 'tight' },
      h('b', {}, `${fmt.count(hits)} of ${fmt.count(pcts.length)}`),
      ' rank above the within-position median.'),
    rows,
    h('p', { class: 'small faint', style: { marginTop: '10px' } },
      'The one below 50 is shown rather than dropped. A recovery panel that ',
      'only lists successes is a marketing claim, not a measurement.'));
}

/** Line icons, drawn. Dingbat glyphs depend on whatever font the machine
 *  happens to have, and the rule for this app is line icons or none. */
function tickIcon() {
  return s('svg', { width: 13, height: 13, viewBox: '0 0 14 14', fill: 'none',
    stroke: 'currentColor', 'stroke-width': 1.8, 'stroke-linecap': 'round',
    'stroke-linejoin': 'round' },
    s('path', { d: 'M2.5 7.4 5.6 10.5 11.5 3.8' }));
}

function crossIcon() {
  return s('svg', { width: 13, height: 13, viewBox: '0 0 14 14', fill: 'none',
    stroke: 'currentColor', 'stroke-width': 1.8, 'stroke-linecap': 'round' },
    s('path', { d: 'M3.4 3.4 10.6 10.6M10.6 3.4 3.4 10.6' }));
}

/** What the frozen benchmark is made of, and what was excluded from the test.
 *
 * The mockup lists three datasets with 51, 37 and 62 mutants. Ours has 29
 * entries, and the exclusions matter more than the total: 14 of the 29 are
 * eligible for the primary test, and every one of the other 15 is excluded for
 * a stated reason rather than quietly dropped. */
function benchmarkComposition(g, enr) {
  const counts = (store.get().benchmark || {}).counts_by_label || {};
  const excluded = enr.excluded || {};
  if (!Object.keys(counts).length) return null;

  return h('div', { style: { marginTop: '16px' } },
    h('h3', {}, 'The frozen benchmark'),
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'class'), h('th', { class: 'n' }, 'entries'), h('th', {}, ''))),
      h('tbody', {},
        Object.entries(counts).map(([label, n]) => h('tr', {},
          h('td', {}, label),
          h('td', { class: 'n' }, fmt.count(n)),
          h('td', { class: 'small faint' },
            label === 'beneficial' ? 'the primary test'
              : label === 'deleterious' ? 'the negatives AUROC needs'
                : 'reported, not tested'))),
        h('tr', {},
          h('td', {}, h('b', {}, 'eligible for the primary test')),
          h('td', { class: 'n' }, h('b', {}, fmt.count(enr.n_eligible))),
          h('td', { class: 'small faint' }, 'beneficial, on a scaffold in the library')))),
    h('h4', {}, 'Excluded, with the reason'),
    h('table', {},
      h('tbody', {}, Object.entries(excluded).map(([reason, n]) => h('tr', {},
        h('td', { class: 'small' }, reason),
        h('td', { class: 'n' }, fmt.count(n)))))),
    h('p', { class: 'small faint' },
      'The primary objective was declared singular in advance, so nothing here ',
      'can be swapped in after the fact to improve the verdict.'));
}

function pullquote() {
  return h('div', { class: 'pullquote' },
    'The system has to enrich for known winners before it is allowed to ',
    'propose new ones.',
    h('cite', {}, 'PLASTIVORE design principle — enforced as a 409, not as a convention'));
}

// --------------------------------------------------------------------------

function conditionsTable(g) {
  const c = g.conditions || {};
  const rows = Object.entries(c).map(([key, v]) => h('tr', { class: v.met ? '' : 'dim' },
    h('td', { class: 'mono' }, key),
    h('td', {}, v.description),
    h('td', { class: 'n mono' }, key === 'i' ? fmt.pval(v.value) : fmt.num(v.value, 2)),
    h('td', {}, h('span', { class: `chip ${v.met ? 'quiet' : 'fail'}` }, v.met ? 'met' : 'not met'))));

  return h('div', {},
    h('h3', {}, 'The pre-registered conditions'),
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, ''), h('th', {}, 'condition'),
        h('th', { class: 'n' }, 'observed'), h('th', {}, ''))),
      h('tbody', {}, rows)),
    h('p', { class: 'small faint' },
      'All three were written down before any scoring code existed. ',
      h('b', {}, 'A significant p with T below 60 is a FAIL'), ' — ',
      'the criterion refuses to let a large sample turn a trivial effect into ',
      'a pass.'));
}

function baselines(enr) {
  return h('div', {},
    h('h3', {}, 'Both baselines'),
    kv([
      ['position-matched T', h('b', {}, fmt.num(enr.t_observed, 2))],
      ['global T', fmt.num(enr.t_global, 2)],
      ['top-decile enrichment', `${fmt.num(enr.top_decile_enrichment, 2)}×`],
      ['null expectation', fmt.num(enr.top_decile_null_expectation, 4)],
    ]),
    h('p', { class: 'small faint' },
      'The global percentile ranks each mutation against every substitution ',
      'at every position. It is the easier test and it is reported anyway, so ',
      'the harder number cannot be mistaken for the only one available.'));
}

function discrimination(enr) {
  return h('div', {},
    h('h3', {}, 'Discrimination'),
    kv([
      ['AUROC', h('b', {}, fmt.num(enr.auroc, 4))],
      ['negatives in the benchmark', fmt.count(enr.n_negatives)],
      ['recovery @ top 10', fmt.ratePct(enr.recovery && enr.recovery['10'])],
      ['recovery @ top 50', fmt.ratePct(enr.recovery && enr.recovery['50'])],
    ]),
    h('p', { class: 'small faint' },
      'AUROC is only meaningful because the benchmark contains ',
      h('b', {}, 'deliberate negatives'), ' — the catalytic-triad ',
      'knockouts. A benchmark of positives alone can measure recall but it ',
      'cannot measure discrimination.'));
}

function ablation(enr) {
  const ab = enr.ablation || {};
  return h('div', {},
    h('h3', {}, 'Ablation'),
    h('table', {},
      h('thead', {}, h('tr', {}, h('th', {}, 'objective'), h('th', { class: 'n' }, 'T'))),
      h('tbody', {},
        h('tr', {}, h('td', {}, 'ESM-2 only'), h('td', { class: 'n' }, fmt.num(ab.esm_only, 2))),
        h('tr', {}, h('td', {}, 'ProteinMPNN only'), h('td', { class: 'n' }, fmt.num(ab.mpnn_only, 2))))),
    h('p', { class: 'small faint' },
      'Neither objective carries the other, so the trade-off front is ',
      h('b', {}, 'justified on trade-off grounds, not accuracy grounds'),
      '. Combining them does not make the ranking more accurate; it makes the ',
      'competing demands visible.'));
}

// --------------------------------------------------------------------------
// The result that does NOT hold. It is not buried.
// --------------------------------------------------------------------------

function stability(sa) {
  if (!sa) return null;
  const axes = sa.by_axis || {};
  const claimed = sa.claimed_axis;
  const rows = Object.entries(axes).map(([axis, v]) => h('tr', { class: axis === claimed ? 'sel' : '' },
    h('td', {}, axis, axis === claimed ? h('span', { class: 'sub' }, 'the axis the proxy claims') : null),
    h('td', { class: 'n' }, `${fmt.count(v.agreed)} / ${fmt.count(v.n)}`),
    h('td', { class: 'n' }, fmt.ratePct(v.rate))));

  const bad = sa.claim_supported === false;
  return h('div', { class: bad ? 'bad' : 'note' },
    h('h4', {}, bad ? 'The stability proxy does not support its own claim'
      : 'Stability proxy, sign agreement'),
    h('p', { class: 'tight' }, sa.verdict_text),
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'assay axis'), h('th', { class: 'n' }, 'agreed'),
        h('th', { class: 'n' }, 'rate'))),
      h('tbody', {}, rows)),
    h('p', { class: 'small', style: { marginTop: '9px' } },
      h('b', {}, `The pooled rate of ${fmt.ratePct(sa.rate)} must never be quoted alone.`),
      ' It averages an axis the proxy claims with one it does not. ',
      h('b', {}, 'The ranking works; the stability estimate does not, yet.')),
    h('p', { class: 'small faint tight' }, sa.caveat));
}

function powerNote(enr) {
  if (!enr.power_note) return null;
  return h('div', {},
    h('h3', {}, 'Power'),
    h('p', { class: 'small' }, enr.power_note),
    h('p', { class: 'small faint' },
      'Generated from the run, not written by hand, so it cannot go stale. ',
      `Minimum detectable effect at this n: T = ${fmt.num(enr.minimum_detectable_effect, 2)}.`));
}

function enrichmentCaveats(enr) {
  if (!enr.caveats || !enr.caveats.length) return null;
  return h('div', { class: 'caveats' },
    h('h3', {}, 'Caveats on this test'),
    h('ol', {}, enr.caveats.map((c) => h('li', {}, c))));
}

// --------------------------------------------------------------------------
// Freeze proof
// --------------------------------------------------------------------------

export function renderFreeze() {
  const st = store.get();
  const g = st.gate;
  const b = st.benchmark;
  const fp = (g && g.freeze_proof) || (b && b.freeze_proof);
  if (!fp) {
    fill('freeze-body', h('p', { class: 'small faint' }, 'Not loaded.'));
    return;
  }
  const sha = fp.benchmark_sha256 || (b && b.sha256) || '';

  fill('freeze-body',
    h('p', {},
      'The obvious objection is that the benchmark was tuned until it passed. ',
      'So it was frozen before any scoring code existed, and that is checkable ',
      'on this laptop right now.'),
    h('div', { class: 'metrics' },
      metric(fp.holds ? 'HOLDS' : 'BROKEN', 'freeze proof', fp.holds ? 'accent' : 'bad'),
      metric(fmt.count(fp.entry_count), 'benchmark entries'),
      metric(fp.protocol_is_ancestor_of_benchmark ? 'yes' : 'no', 'protocol precedes data'),
      metric(String((fp.scorer_paths_present_at_freeze_tag || []).length), 'scorer files at the freeze tag')),
    h('h3', {}, 'Benchmark sha256'),
    h('p', { class: 'mono code' }, sha),
    h('div', { class: 'btnrow' }, copyButton(() => sha, 'copy the full hash')),
    h('div', { class: 'warn' },
      h('b', {}, 'Dates alone prove nothing. '), fp.dates_alone_prove_nothing,
      ' The commit hash is deliberately ', h('b', {}, 'not'), ' recorded in the ',
      'artefact either, so the proof survives a history rewrite.'),
    h('h3', {}, 'Run these yourself'),
    h('pre', { class: 'code' }, (fp.verify_commands || []).join('\n')),
    h('p', { class: 'small faint' },
      'The second returns nothing: no scorer existed in the tree at that commit.'));
}

// --------------------------------------------------------------------------

export async function run() {
  store.set({ gateRunning: true });
  render();
  try {
    const st = store.get();
    const g = await api.runGate(st.scaffold ? st.scaffold.id : 'ispetase_wt');
    store.set({
      gate: g,
      token: g.token ? g.token.token : null,
      designLocked: g.design_locked !== false,
      gateRunning: false,
    });
  } catch (err) {
    store.set({ gateRunning: false, error: err.message });
  }
  render();
  renderFreeze();
  if (!store.get().designLocked) await onPassed();
}

export default { init, render, renderFreeze, run };
