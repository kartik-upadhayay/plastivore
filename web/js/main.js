// Boot, routing, the header strip, and the design run.
//
// The app opens on the HOMEPAGE (Image A, screen 1). From there the first
// invited click is "See the validation" — position is an argument, and the
// argument is that the test comes before the output.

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
import home from './panels/home.js';
import variant from './panels/variant.js';
import about from './panels/about.js';
import help from './panels/help.js';
import exportsheet from './panels/export.js';
import runstatus from './panels/runstatus.js';

const ROUTES = ['home', 'design', 'results', 'variant', 'validation', 'impact',
  'export', 'library', 'about', 'help'];

// TWENTY, AND THE NUMBER MEANS SOMETHING.
//
// Fifty was the search output with a cut-off and nobody scrolled to row 38.
// Ten read well but threw most of the answer away. Front 1 holds 20-23
// candidates at the operating points the presets cover, so twenty makes this
// table ESSENTIALLY THE NON-DOMINATED FRONT rather than an arbitrary slice of
// it - a sentence that can be said out loud, where "the top ten" is not.
//
// This does NOT narrow the search. All 5,979 candidates are still generated,
// vetoed and sorted; the plot still draws the whole first front from the
// scatter payload, which is sampled separately and never stride-drops a
// front-1 point. `top_k` only sets how many rows come back with their carbon
// intervals attached.
const TOP_K = 20;

//: The stepper from Image A, screen 2. Each step is also a destination, so the
//: sidebar never stops being one click to "how do you know this works?".
const STEPS = [
  ['01', 'Specify feedstock', 'design'],
  ['02', 'Search design space', 'results'],
  ['03', 'Validate predictions', 'validation'],
  ['04', 'Review candidates', 'variant'],
  ['05', 'Estimate impact', 'impact'],
  ['06', 'Order sheet', 'export'],
];

//: The four pipeline stages. Image B's best idea, in Image A's palette, driven
//: by the stage times run_design actually measures rather than by a timer.
const STAGES = [
  ['01', 'Retrieval', 'Scaffolds, structure, cached matrices', null],
  ['02', 'Generation', 'Explore the mutation space, apply the veto', 'generate and veto'],
  ['03', 'Prediction', 'Score against the feedstock', 'score against the feedstock'],
  ['04', 'Translation', 'Rank, then the carbon scenario', 'non-dominated sort'],
];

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
  const want = (location.hash || '#home').slice(1);
  const name = ROUTES.includes(want) ? want : 'home';
  store.set({ route: name });

  document.body.classList.toggle('home', name === 'home');
  for (const r of ROUTES) {
    const view = el(`view-${r}`);
    if (view) view.classList.toggle('on', r === name);
  }
  for (const a of document.querySelectorAll('#nav a')) {
    a.classList.toggle('on', a.dataset.route === name);
  }
  paintStepper();
  window.scrollTo(0, 0);

  if (name === 'home') home.render();
  if (name === 'results') {
    results.render(); results.renderWhy(); pareto.render(); structure.render();
  }
  if (name === 'variant') variant.render();
  if (name === 'impact') carbon.render();
  if (name === 'about') about.render();
  if (name === 'help') help.render();
}

function paintStepper() {
  const st = store.get();
  const here = STEPS.findIndex((x) => x[2] === st.route);
  // Image A shows the stepper on the feedstock screen only. The nav carries
  // icons everywhere else, so the sidebar never holds two numbered lists.
  const box = el('stepper');
  if (box) box.style.display = st.route === 'design' ? '' : 'none';
  fill('stepper',
    h('div', { class: 'steplabel' }, 'Workflow'),
    STEPS.map(([n, label, target], i) => h('a', {
      href: `#${target}`,
      class: `${st.route === target ? 'on' : ''} ${here > -1 && i < here ? 'done' : ''}`,
    },
      h('span', { class: 'dot' }, n),
      h('span', {}, label))));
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
// Tabs on the results view
// --------------------------------------------------------------------------

let resultsTab = 'Design space';
const RESULT_TABS = ['Design space', 'Ranked candidates'];

function paintResultTabs() {
  fill('results-tabs', RESULT_TABS.map((t) => h('button', {
    class: t === resultsTab ? 'on' : '',
    onclick: () => { resultsTab = t; paintResultTabs(); },
  }, t)));
  el('tab-pareto').style.display = resultsTab === 'Design space' ? '' : 'none';
  el('tab-table').style.display = resultsTab === 'Ranked candidates' ? '' : 'none';
}

// --------------------------------------------------------------------------
// The design run
// --------------------------------------------------------------------------

async function runDesign(opts) {
  const st = store.get();
  if (st.designLocked || !st.token) {
    results.render();
    return;
  }
  store.set({ designRunning: true });
  feedstock.render();
  renderPipeline();
  // THE OVERLAY BELONGS TO A DELIBERATE RUN, and only to one.
  //
  // It first went up on every call, which meant it played on page load - boot
  // auto-runs a design when the gate is already open - and again on every
  // nudge of a slider, which live-reruns on a debounce. So the one moment it
  // exists for, pressing Run, was the moment it was least associated with.
  //
  // `progress` is passed by the Run button and by the presets, because those
  // are the two places somebody asks for an answer and waits for it. The
  // startup run and the slider reruns stay silent: the pipeline strip on the
  // feedstock screen already shows those, in place, without covering the
  // control being dragged.
  const showProgress = !!(opts && opts.progress);
  if (showProgress) runstatus.start(st.design);

  // Declared out here on purpose: it is assigned inside the try and read
  // after it, and a `const` in the block would be a ReferenceError at the
  // navigation below - which `node --check` does not catch, because it is a
  // scope error rather than a syntax one.
  let overlayGone = null;

  try {
    const d = await api.design({
      top_k: TOP_K,
      gate_token: st.token,
      feedstock: store.feedstockPayload(),
    });
    // Held, not awaited yet: the panels below still need to paint while the
    // overlay is up, so the results screen is ready the instant it is
    // uncovered rather than assembling in front of the viewer.
    overlayGone = showProgress ? runstatus.finish(d) : null;
    const keep = st.selectedVariantId
      && d.variants.some((v) => v.variant_id === st.selectedVariantId);
    store.set({
      design: d,
      designRunning: false,
      // A new design invalidates the order sheet built from the old one. An
      // export panel still showing yesterday's hashes beside today's table
      // is the exact failure this whole bundle exists to prevent.
      export: null,
      exportError: null,
      selectedVariantId: keep ? st.selectedVariantId : (d.variants[0] || {}).variant_id || null,
      error: null,
    });
  } catch (err) {
    if (err instanceof ApiError && err.isGateLock) {
      // The server refused. Reflect that rather than keeping a stale result.
      if (showProgress) {
        runstatus.fail('The validation gate refused this request (409). '
          + 'The design path is locked until a gate run passes.');
      }
      store.set({ designRunning: false, design: null, designLocked: true, token: null });
    } else {
      if (showProgress) runstatus.fail(err.message);
      store.set({ designRunning: false, error: err.message });
    }
  }

  feedstock.render();
  renderPipeline();
  results.render();
  results.renderWhy();
  pareto.render();
  structure.render();
  carbon.render();
  variant.render();
  exportsheet.render();
  if (store.get().route === 'home') home.render();

  if (opts && opts.navigate && store.get().design) {
    resultsTab = 'Design space';
    paintResultTabs();
    // WAIT FOR THE SCREEN TO BE CLEAR. The response lands at about 450 ms and
    // the sequence runs to about 900, so navigating on arrival put the results
    // page up UNDERNEATH the scrim - you watched it sit there through a
    // translucent sheet, which made the loading state look like decoration
    // over a page that had already finished.
    if (overlayGone) await overlayGone;
    location.hash = '#results';
  }
}

function selectVariant(id, opts) {
  store.set({ selectedVariantId: id });
  results.render();
  pareto.render();
  structure.render();
  variant.render();
  if (opts && opts.open) location.hash = '#variant';
}

// --------------------------------------------------------------------------
// Panel 02 - the pipeline, with MEASURED stage times
// --------------------------------------------------------------------------

function renderPipeline() {
  const st = store.get();
  const d = st.design;
  const after = el('pipeline-after');
  const ms = (d && d.stage_ms) || {};
  after.textContent = d ? `Layer B ${fmt.ms(d.layer_b_ms)}` : '';

  fill('pipeline-body',
    h('div', { class: 'stagestrip' }, STAGES.map(([n, title, sub, key], i) => {
      const running = st.designRunning;
      const done = !!d && !running;
      const isRunning = running && i > 0;
      return h('div', {
        class: `stagecard ${done ? 'done' : ''} ${isRunning ? 'run' : ''}`,
      },
        h('span', { class: `statedot ${done || (running && i === 0) ? 'done' : (isRunning ? 'run' : '')}` }),
        h('span', { class: 'title' },
          h('span', { class: 'n' }, n), title,
          h('span', { class: 'sub' }, sub),
          key && ms[key] !== undefined
            ? h('span', { class: 'ms' }, fmt.ms(ms[key]))
            : (i === 0 && st.health
              ? h('span', { class: 'ms' }, `${fmt.secs(st.health.warm_seconds)} at startup`)
              : null)));
    })),

    d ? progressBar(d) : null,

    h('p', { class: 'small' },
      h('b', {}, 'Layer A'), ' is a pure function of sequence, structure and ',
      'model weights, so it is cached. ', h('b', {}, 'Layer B'), ' is everything ',
      'downstream of a number you can change, so it is recomputed on every ',
      'request and never memoised.'),

    d ? jitterNote(st) : h('p', { class: 'small faint' },
      st.designLocked ? 'Locked until the gate passes.' : 'No run yet.'),

    st.health && st.health.warm_detail
      ? h('details', {},
        h('summary', { class: 'small faint', style: { cursor: 'pointer' } },
          'Layer A warm-up detail'),
        h('table', {},
          h('thead', {}, h('tr', {}, h('th', {}, 'warm-up step'), h('th', { class: 'n' }, 'seconds'))),
          h('tbody', {}, Object.entries(st.health.warm_detail).map(([k, v]) =>
            h('tr', {}, h('td', {}, k), h('td', { class: 'n' }, fmt.num(v, 2)))))),
        h('p', { class: 'small faint' },
          'Paid once, at startup, while nobody is watching — not on the ',
          'first question anyone asks.'))
      : null);
}

function progressBar(d) {
  const stages = Object.entries(d.stage_ms || {});
  if (!stages.length) return null;
  const W = 480;
  let x = 0;
  // A ramp of the accent, not a palette: amber carries a meaning of its own in
  // this app (our assumption), and a stage is not an assumption.
  const colours = ['#0d5c4a', '#2f7d68', '#6aa696', '#bcd9d0'];
  const segs = stages.map(([name, v], i) => {
    const w = (v / d.layer_b_ms) * W;
    // raw-number: SVG coordinate, not display copy.
    const seg = s('rect', {
      x: x.toFixed(1), y: 0, width: Math.max(w, 0.5).toFixed(1), height: 10,
      fill: colours[i % colours.length],
    }, s('title', { text: `${name}: ${fmt.ms(v)}` }));
    x += w;
    return seg;
  });
  return h('div', {},
    s('svg', { viewBox: `0 0 ${W} 10`, width: '100%', height: 10, role: 'img',
      'aria-label': 'Share of Layer B time by stage' }, segs),
    h('div', { class: 'stages' }, stages.map(([name, v]) =>
      h('span', { class: 'stage done' }, name, ' ',
        h('span', { class: 'mono' }, fmt.ms(v))))));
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
// The gate banner above the results, and the verdict chip beside the H1
// --------------------------------------------------------------------------

function renderGateBanner() {
  const st = store.get();
  const g = st.gate;
  const chip = el('gate-verdict-chip');
  if (chip) {
    chip.replaceChildren(g
      ? h('span', { class: `chip ${g.overall === 'PASS' ? 'pass' : 'fail'}` },
        g.overall === 'PASS' ? 'validation passed' : `validation ${g.overall}`)
      : h('span', { class: 'chip grey' }, 'not run'));
  }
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
  paintResultTabs();

  try {
    const [health, list, bench, g, lca, prov] = await Promise.all([
      api.health(), api.scaffolds(), api.benchmark(), api.gate(),
      api.lcaParams(), api.provenance(),
    ]);
    // THE DEMO SCAFFOLD IS NAMED, NOT POSITIONAL.
    //
    // This was `scaffolds[0]`, which was correct for exactly as long as the
    // library held one entry. Phase 8 grew it to six, the endpoint returns
    // them sorted, and `[0]` became `ispetase_fast` - so the sidebar and the
    // 3D viewer showed FAST-PETase and 7SH6 while `/api/design`, whose own
    // default is `ispetase_wt`, went on computing against wild-type IsPETase.
    // The screen disagreed with the numbers on it, silently.
    //
    // Wild type is the right default for a reason, not a preference: the
    // benchmark is curated in 6EQE's author numbering, so it is the scaffold
    // the validation gate's verdict actually covers.
    const DEMO_SCAFFOLD = 'ispetase_wt';
    const first = list.scaffolds.some((x) => x.id === DEMO_SCAFFOLD)
      ? DEMO_SCAFFOLD
      : (list.scaffolds[0] || {}).id;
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

  // ROUTE FIRST, PAINT SECOND.
  //
  // `route()` used to run at the END of this sequence, after seventeen panel
  // renders. Any one of them throwing killed boot() before the router ever
  // painted, and the app froze on whatever view the HTML happened to ship
  // with - every link dead, no error visible, nothing in the interface to say
  // what had gone wrong. Navigation is the last thing that should fail, so it
  // is now the first thing that happens.
  route();

  // And one panel is not allowed to take the rest down with it. A screen that
  // cannot draw is a bug worth seeing, but it is not a reason for the other
  // nine to stay blank, so each is isolated and names itself if it fails.
  for (const [name, paint] of [
    ['header', paintStrip],
    ['nav flag', paintNavFlag],
    ['gate', gate.render],
    ['freeze proof', gate.renderFreeze],
    ['feedstock', feedstock.render],
    ['pipeline', renderPipeline],
    ['gate banner', renderGateBanner],
    ['shortlist', results.render],
    ['why-block', results.renderWhy],
    ['trade-off plot', pareto.render],
    ['structure', structure.render],
    ['provenance', provenance.render],
    ['carbon', carbon.render],
    ['library', scaffolds.render],
    ['sequence', sequence.render],
    ['about', about.render],
    ['help', help.render],
    ['home', home.render],
  ]) {
    try {
      paint();
    } catch (err) {
      // Reported, not swallowed: the console keeps the stack, and the banner
      // says which panel so it can be found without one.
      console.error(`[plastivore] the ${name} panel failed to render`, err);
      const box = el('boot-error');
      if (box) {
        box.style.display = 'block';
        box.appendChild(h('p', { class: 'small tight' },
          h('b', {}, `The ${name} panel failed to render. `),
          'The rest of the interface is unaffected. ', String(err.message)));
      }
    }
  }

  // The gate already ran at server startup, so a token is usually in hand. If
  // the design path is open, produce a first result so the app is never sitting
  // on an empty table waiting to be asked.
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
