// Boot, routing, the header strip, and the design run.
//
// The app opens on VALIDATION, not on the design panel. Position is an
// argument: the first thing anyone sees is the test the scoring had to pass,
// not the output it produced.

import { h, s, el, fill } from './dom.js';
import fmt from './fmt.js';
import * as store from './store.js';
import api, { onLayer, ApiError } from './api.js';

import gate from './panels/gate.js';
import feedstock from './panels/feedstock.js';
import results from './panels/results.js';
import pareto from './panels/pareto.js';
import provenance from './panels/provenance.js';
import carbon from './panels/carbon.js';
import scaffolds from './panels/scaffolds.js';
import sequence from './panels/sequence.js';
import structure from './panels/structure.js';

const ROUTES = ['design', 'results', 'validation', 'impact', 'library'];

// Large enough that the whole first front is present for the plot and the
// table is a shortlist a lab could actually work from.
const TOP_K = 50;

// --------------------------------------------------------------------------
// The header strip. Updated from EVERY response, so it cannot drift.
// --------------------------------------------------------------------------

onLayer((info) => {
  store.recordLayer(info);
  paintStrip();
});

function paintStrip() {
  const st = store.get();
  const a = el('chip-a-val');
  const b = el('chip-b-val');
  if (a) {
    const n = st.layerA.entries;
    a.textContent = n ? `${n} ${n === 1 ? 'entry' : 'entries'}` : '—';
  }
  if (b) b.textContent = st.layerB.ms === null ? '—' : fmt.ms(st.layerB.ms);

  const dev = el('env-device');
  const off = el('env-offline');
  const hz = st.health;
  if (hz && dev) {
    const chosen = hz.device.chosen || {};
    const cpu = chosen.device !== 'cuda';
    dev.className = `env ${cpu ? 'bad' : ''}`;
    dev.replaceChildren();
    dev.append(cpu ? 'CPU ONLY — ' : '', h('b', {},
      cpu ? (chosen.reason || 'no CUDA device') : chosen.device_name));
    dev.title = chosen.reason || '';
  }
  if (hz && off) {
    off.className = `env ${hz.offline_enforced ? '' : 'warn'}`;
    off.replaceChildren(h('b', {}, hz.offline_enforced ? 'OFFLINE ENFORCED' : 'NETWORK REACHABLE'));
  }
}

// --------------------------------------------------------------------------
// Routing
// --------------------------------------------------------------------------

function route() {
  const want = (location.hash || '#validation').slice(1);
  const name = ROUTES.includes(want) ? want : 'validation';
  store.set({ route: name });
  for (const r of ROUTES) {
    const view = el(`view-${r}`);
    if (view) view.classList.toggle('on', r === name);
  }
  for (const a of document.querySelectorAll('#nav a')) {
    a.classList.toggle('on', a.dataset.route === name);
  }
  window.scrollTo(0, 0);
  if (name === 'results') { results.render(); pareto.render(); structure.render(); }
  if (name === 'impact') carbon.render();
}

function paintNavFlag() {
  const st = store.get();
  const flag = el('nav-gate-flag');
  if (!flag) return;
  if (!st.gate) { flag.textContent = ''; flag.className = 'flag'; return; }
  const ok = st.gate.overall === 'PASS';
  flag.textContent = ok ? 'PASS' : st.gate.overall;
  flag.className = `flag ${ok ? 'ok' : 'lock'}`;
}

// --------------------------------------------------------------------------
// The design run
// --------------------------------------------------------------------------

async function runDesign() {
  const st = store.get();
  if (st.designLocked || !st.token) {
    results.render();
    return;
  }
  store.set({ designRunning: true });
  feedstock.render();
  renderPipeline();

  try {
    const d = await api.design({
      top_k: TOP_K,
      gate_token: st.token,
      feedstock: store.feedstockPayload(),
    });
    const keep = st.selectedVariantId
      && d.variants.some((v) => v.variant_id === st.selectedVariantId);
    store.set({
      design: d,
      designRunning: false,
      selectedVariantId: keep ? st.selectedVariantId : (d.variants[0] || {}).variant_id || null,
      error: null,
    });
  } catch (err) {
    if (err instanceof ApiError && err.isGateLock) {
      // The server refused. Reflect that rather than keeping a stale result.
      store.set({ designRunning: false, design: null, designLocked: true, token: null });
    } else {
      store.set({ designRunning: false, error: err.message });
    }
  }

  feedstock.render();
  renderPipeline();
  results.render();
  pareto.render();
  structure.render();
  carbon.render();
}

function selectVariant(id) {
  store.set({ selectedVariantId: id });
  results.render();
  pareto.render();
  structure.render();
}

// --------------------------------------------------------------------------
// Panel 02 - the pipeline, with MEASURED stage times
// --------------------------------------------------------------------------

function renderPipeline() {
  const st = store.get();
  const d = st.design;
  const after = el('pipeline-after');

  const stages = d && d.stage_ms ? Object.entries(d.stage_ms) : [];
  after.textContent = d ? `Layer B ${fmt.ms(d.layer_b_ms)}` : '';

  fill('pipeline-body',
    h('p', { class: 'small' },
      h('b', {}, 'Layer A'), ' is a pure function of sequence, structure and ',
      'model weights, so it is cached. ', h('b', {}, 'Layer B'), ' is everything ',
      'downstream of a number a judge can change, so it is recomputed on every ',
      'request and never memoised.'),

    st.designRunning
      ? h('div', { class: 'small' }, h('span', { class: 'spin' }), ' running Layer B…')
      : null,

    stages.length
      ? h('div', {},
        h('div', { class: 'stages' },
          stages.map(([name, ms]) => h('span', { class: 'stage done' },
            name, ' ', h('span', { class: 'mono' }, fmt.ms(ms))))),
        stageBars(stages, d.layer_b_ms))
      : h('p', { class: 'small faint' },
        st.designLocked ? 'Locked until the gate passes.' : 'No run yet.'),

    d ? jitterNote(st) : null,

    h('div', { class: 'note' },
      h('b', {}, 'Layer A warm-up: '),
      st.health
        ? `${fmt.secs(st.health.warm_seconds)} before the server started listening. `
        : '',
      'ESM-2 cold start is paid once, at startup, while nobody is watching — ',
      'not on the first question anyone asks.'),

    st.health && st.health.warm_detail
      ? h('table', {},
        h('thead', {}, h('tr', {}, h('th', {}, 'warm-up step'), h('th', { class: 'n' }, 'seconds'))),
        h('tbody', {}, Object.entries(st.health.warm_detail).map(([k, v]) =>
          h('tr', {}, h('td', {}, k), h('td', { class: 'n' }, fmt.num(v, 2))))))
      : null);
}

function stageBars(stages, total) {
  const W = 480, H = 22, L = 0;
  let x = L;
  const segs = [];
  // A ramp of the accent, not a palette: amber carries a meaning of its own
  // in this app (our assumption), and a stage is not an assumption.
  const colours = ['#0d5c4a', '#2f7d68', '#6aa696', '#bcd9d0'];
  stages.forEach(([name, ms], i) => {
    const w = (ms / total) * W;
    // raw-number: SVG geometry, not display copy.
    segs.push(s('rect', { x: x.toFixed(1), y: 4, width: Math.max(w, 0.5).toFixed(1), height: 12,
      fill: colours[i % colours.length] },
      s('title', { text: `${name}: ${fmt.ms(ms)}` })));
    x += w;
  });
  return s('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', height: H, role: 'img',
    'aria-label': 'Share of Layer B time by stage' }, segs);
}

function jitterNote(st) {
  const hist = st.layerB.history.filter((x) => Number.isFinite(x));
  if (hist.length < 2) return null;
  const spread = Math.max(...hist) - Math.min(...hist);
  return h('p', { class: 'small faint' },
    'Last ', String(hist.length), ' Layer B timings: ',
    h('span', { class: 'mono' }, hist.map((x) => fmt.num(x, 1)).join(', ')), ' ms. ',
    h('b', {}, `Spread ${fmt.num(spread, 1)} ms. `),
    'Identical timings across identical requests would mean a lookup table.');
}

// --------------------------------------------------------------------------
// The gate banner above the results
// --------------------------------------------------------------------------

function renderGateBanner() {
  const st = store.get();
  const g = st.gate;
  if (!g) { fill('results-gate-banner'); return; }
  const ok = g.overall === 'PASS';
  const enr = g.enrichment || {};
  fill('results-gate-banner',
    h('div', { class: ok ? 'note' : 'bad' },
      h('span', { class: `chip ${ok ? 'pass' : 'fail'}` }, g.overall),
      ' ', h('b', {}, ok ? 'The gate passed before any of this was computed.'
        : 'The gate did not pass, so the design path is locked.'),
      ok ? ` T = ${fmt.num(enr.t_observed, 2)}, p ${fmt.pval(enr.p_value)}, `
        + `95% CI ${fmt.num(enr.ci_low, 2)}–${fmt.num(enr.ci_high, 2)}, `
        + `n = ${fmt.count(enr.n_eligible)}. ` : ' ',
      h('a', { href: '#validation' }, 'See how that was measured'), '.'));
}

// --------------------------------------------------------------------------
// Boot
// --------------------------------------------------------------------------

async function boot() {
  gate.init(runDesign);
  feedstock.init(runDesign);
  results.init(selectVariant);
  pareto.init(selectVariant);
  provenance.init(runDesign);

  window.addEventListener('hashchange', route);

  try {
    const [health, list, bench, g, lca, prov] = await Promise.all([
      api.health(), api.scaffolds(), api.benchmark(), api.gate(),
      api.lcaParams(), api.provenance(),
    ]);
    const first = (list.scaffolds[0] || {}).id;
    const detail = first ? await api.scaffold(first) : null;

    store.set({
      health,
      scaffolds: list.scaffolds,
      scaffold: detail,
      benchmark: bench,
      lca, provenance: prov,
      layerA: { entries: (prov.summary || {}).entry_count || 0 },
      gate: g.has_run ? g : null,
      token: g.has_run && g.token ? g.token.token : null,
      designLocked: !(g.has_run && g.overall === 'PASS' && g.token),
    });

    el('foot-scaffold').textContent = detail
      ? `${detail.display_name} · ${detail.pdb_id} ${detail.chain}` : '—';
    el('foot-bench').textContent = fmt.sha(bench.sha256, 16);
  } catch (err) {
    el('boot-error').style.display = 'block';
    el('boot-error').replaceChildren(
      h('b', {}, 'The interface could not reach the API. '),
      String(err.message),
      h('p', { class: 'small tight' }, 'Start the server with ', h('code', {}, '.\\run.ps1'), '.'));
    return;
  }

  paintStrip();
  paintNavFlag();
  gate.render();
  gate.renderFreeze();
  feedstock.render();
  renderPipeline();
  renderGateBanner();
  results.render();
  pareto.render();
  structure.render();
  provenance.render();
  carbon.render();
  scaffolds.render();
  sequence.render();
  route();

  // The gate already ran at server startup, so a token is usually in hand.
  // If the design path is open, produce a first result so the app is never
  // sitting on an empty table waiting to be asked.
  if (!store.get().designLocked) await runDesign();
}

// Re-paint the pieces that depend on the gate whenever it changes.
store.subscribe((_st, patch) => {
  if ('gate' in patch || 'designLocked' in patch) {
    paintNavFlag();
    renderGateBanner();
  }
  if ('layerA' in patch || 'layerB' in patch || 'health' in patch) paintStrip();
});

boot();
