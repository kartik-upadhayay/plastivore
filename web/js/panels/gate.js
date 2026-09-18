// THE CENTREPIECE.
//
// Built first, so it is not the thing that runs out of time. The histogram
// matters more than the number: a baseline distribution with the observed
// value marked on it is a claim a judge can evaluate by eye, where a bare
// enrichment factor is a number they have to take on trust.
//
// On anything other than PASS this panel goes red and the design path locks.
// The lock is enforced by the API returning 409; this is only its picture.

import { h, s, fill, kv, copyButton } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api from '../api.js';

const VERDICT_CLASS = { PASS: 'pass', FAIL: 'fail', INCONCLUSIVE: 'inconclusive' };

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
  after.textContent = `criterion ${g.criterion_version} · frozen before the scoring code existed`;

  fill('gate-body',
    verdictRow(g),
    histogram(enr),
    h('div', { class: 'cols c-1-1' },
      h('div', {}, conditionsTable(g), baselines(enr)),
      h('div', {}, discrimination(enr), ablation(enr))),
    stability(g.stability_sign_agreement),
    powerNote(enr),
    enrichmentCaveats(enr),
    h('div', { class: 'btnrow' },
      h('button', { class: 'ghost', onclick: run, disabled: store.get().gateRunning },
        store.get().gateRunning ? 'running…' : 'Re-run the gate'),
      h('span', { class: 'small faint' },
        'Re-running recomputes the permutation test from the frozen benchmark.')));
}

// --------------------------------------------------------------------------

function verdictRow(g) {
  const enr = g.enrichment || {};
  return h('div', {},
    h('div', { class: 'metrics' },
      metric(g.overall, 'verdict', VERDICT_CLASS[g.overall] === 'pass' ? 'accent'
        : VERDICT_CLASS[g.overall] === 'fail' ? 'bad' : 'amber'),
      metric(fmt.num(enr.t_observed, 2), 'T (within-position percentile)', 'accent'),
      metric(fmt.pval(enr.p_value), 'permutation p'),
      metric(`${fmt.num(enr.ci_low, 2)} ${fmt.DASH} ${fmt.num(enr.ci_high, 2)}`,
        'bootstrap 95% CI'),
      metric(fmt.count(enr.n_eligible), 'eligible entries')),
    h('p', { class: 'small' },
      h('b', {}, 'Reason: '), g.reason),
    h('p', { class: 'small faint' },
      'The null for T is exactly 50 by construction: it is the mean of the ',
      'within-position percentiles over all 19 substitutions at a position. ',
      'A benchmark mutation has to beat the other 18 things that could have ',
      'happened at the same site.'));
}

function metric(value, label, cls) {
  return h('div', { class: 'metric' },
    h('span', { class: `v ${cls || ''}` }, value),
    h('span', { class: 'l' }, label));
}

// --------------------------------------------------------------------------
// The histogram. Judge it by eye.
// --------------------------------------------------------------------------

function histogram(enr) {
  const counts = enr.null_histogram;
  const edges = enr.null_bin_edges;
  if (!counts || !edges || counts.length + 1 !== edges.length) {
    return h('p', { class: 'small faint' }, 'No baseline distribution returned.');
  }

  const W = 660, H = 216, L = 44, R = 14, T = 12, B = 34;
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
      class: 'axlab', x: Math.min(x(v) + 5, W - R - 118), y: T + dy,
      text: label,
    }));
  };
  mark(enr.critical_value, 'crit',
    `critical value ${fmt.num(enr.critical_value, 1)} (α = 0.05)`, 26);
  mark(enr.t_observed, 'obs', `observed T = ${fmt.num(enr.t_observed, 2)}`, 12);

  return h('div', {},
    h('h3', {}, 'The baseline this had to beat'),
    s('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img',
      'aria-label': `Null distribution of T with the observed value at ${fmt.num(enr.t_observed, 2)}` },
      bars,
      s('line', { class: 'axis', x1: L, y1: T + ih, x2: W - R, y2: T + ih }),
      ticks, marks,
      s('text', { class: 'axlab', x: L, y: H - 4, text: 'T — mean within-position percentile' }),
      s('text', { class: 'axlab', x: 4, y: T + 8, text: 'draws' })),
    h('p', { class: 'small faint' },
      enr.method_label || '',
      '. Each draw substitutes a random alternative residue ',
      h('b', {}, 'at the same position'), ', which controls for the fact that ',
      'known-good mutations tend to sit at generally tolerant positions. ',
      `Null mean ${fmt.num(enr.null_mean, 2)}, sd ${fmt.num(enr.null_sd, 2)}.`));
}

// --------------------------------------------------------------------------

function conditionsTable(g) {
  const c = g.conditions || {};
  const rows = Object.entries(c).map(([key, v]) => h('tr', { class: v.met ? '' : 'dim' },
    h('td', { class: 'mono' }, key),
    h('td', {}, v.description),
    h('td', { class: 'n mono' }, formatConditionValue(key, v.value)),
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

function formatConditionValue(key, v) {
  return key === 'i' ? fmt.pval(v) : fmt.num(v, 2);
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
// Freeze proof - panel 07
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
    const g = await api.runGate(store.get().scaffold ? store.get().scaffold.id : 'ispetase_wt');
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
