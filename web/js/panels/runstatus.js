// What the machine is doing, while it does it.
//
// Pressing Run used to swap screens in one frame. The work is genuinely fast -
// Layer B is a few hundred milliseconds - so the result simply appeared, and a
// result that appears instantly reads as a lookup rather than as a search.
// Nobody believes six thousand candidates were ranked in the time it took the
// page to repaint, even when they were.
//
// EVERY LINE THIS SHOWS IS A REAL STAGE. The pipeline really does read cached
// matrices, enumerate single mutants, veto the catalytic triad, score against
// the feedstock, sort by dominance and run the carbon Monte Carlo, in that
// order. The counts are read from the LAST completed run, not invented, and a
// stage with nothing measured yet simply carries no number.
//
// IT DOES NOT INVENT A CLOCK. There is no percentage, no countdown, no
// fabricated elapsed time. The ring is indeterminate on purpose: "working" is
// the only thing we honestly know mid-flight. A millisecond figure appears
// once, at the end, and it is the one the server measured.
//
// The ~900 ms floor is a presentation choice and nothing else. It keeps the
// sequence legible instead of flashing past. The real Layer B time is shown
// when it arrives and is often much smaller than the floor - which is the
// honest way round: the interface waits for the eye, then reports what the
// computer actually took.

import { h, el, fill } from '../dom.js';
import fmt from '../fmt.js';

// The six stages, in the order `run_design` performs them. `count` names the
// field on the previous payload that says how big the job was, so a line can
// carry a real number instead of an adjective.
const STEPS = [
  {
    label: 'Reading cached matrices',
    detail: 'ESM-2 650M and ProteinMPNN v_48_020, from Layer A',
    count: null,
  },
  {
    label: 'Enumerating the mutation space',
    detail: 'every substitution at every scorable position',
    count: (d) => `${fmt.count(d.n_proposed)} candidates`,
  },
  {
    label: 'Applying the active-site veto',
    detail: 'catalytic-triad substitutions removed before ranking',
    count: (d) => `${fmt.count(d.vetoes && d.vetoes.vetoed)} vetoed`,
  },
  {
    label: 'Scoring against your feedstock',
    detail: 'accessibility, thermal match, chemical tolerance',
    count: (d) => `${fmt.count(d.n_candidates)} scored`,
  },
  {
    label: 'Sorting by dominance',
    detail: 'non-dominated sort over both objectives at once',
    count: (d) => `front 1 holds ${fmt.count((d.pareto || {}).front1_size)}`,
  },
  {
    label: 'Running the carbon scenario',
    detail: 'Monte Carlo, reported as an interval and never a midpoint',
    count: null,
  },
];

// Long enough to read a line, short enough not to be a wait. Presentation
// only: it never stands in for a measurement.
const FLOOR_MS = 900;
const STEP_MS = FLOOR_MS / STEPS.length;

let host = null;
let raf = 0;
let startedAt = 0;
let settled = null;     // the payload, once it lands
let closing = false;

// Resolves when the overlay has finished leaving. The caller navigates on
// THIS rather than on the response, because the response lands at ~450 ms and
// the sequence runs to ~900: switching screens on arrival revealed the
// results page UNDERNEATH the scrim, so you watched it sit there through a
// translucent sheet and the loading state looked like decoration over a page
// that was already done.
let doneResolve = null;
let donePromise = Promise.resolve();

function ensureHost() {
  if (host && host.isConnected) return host;
  host = document.createElement('div');
  host.className = 'runstatus';
  host.setAttribute('role', 'status');
  host.setAttribute('aria-live', 'polite');
  document.body.appendChild(host);
  return host;
}

/** Called the moment the request goes out. `previous` is the last payload. */
export function start(previous) {
  startedAt = performance.now();
  settled = null;
  closing = false;
  donePromise = new Promise((res) => { doneResolve = res; });

  const node = ensureHost();
  node.classList.remove('leaving');
  node.classList.add('on');

  fill(node,
    h('div', { class: 'rs-card' },
      h('div', { class: 'rs-head' },
        h('span', { class: 'rs-ring' }),
        h('span', { class: 'rs-title' }, 'Designing against your feedstock')),
      h('ol', { class: 'rs-steps' }, STEPS.map((s, i) => h('li', {
        class: 'rs-step', id: `rs-step-${i}`,
      },
      h('span', { class: 'rs-dot' }),
      h('span', { class: 'rs-label' }, s.label),
      h('span', { class: 'rs-detail' }, s.detail),
      // The number comes from the LAST run. On a first run there is nothing
      // to quote, and the line carries no number rather than a plausible
      // looking guess.
      h('span', { class: 'rs-count' },
        previous && s.count ? s.count(previous) : '')))),
      h('p', { class: 'rs-foot' },
        'Layer B. Nothing downstream of a feedstock number is cached, so all '
        + 'of this is recomputed every run.')));

  cancelAnimationFrame(raf);
  raf = requestAnimationFrame(tick);
}

function tick(now) {
  const elapsed = now - startedAt;

  // Which line to highlight. A PACING device, not a measurement - the real
  // per-stage times arrive with the response and are shown on the pipeline
  // strip. Nothing here is presented as a duration.
  const reached = settled
    ? STEPS.length
    : Math.min(STEPS.length - 1, Math.floor(elapsed / STEP_MS));

  for (let i = 0; i < STEPS.length; i++) {
    const li = el(`rs-step-${i}`);
    if (!li) continue;
    li.classList.toggle('done', i < reached);
    li.classList.toggle('now', i === reached && !settled);
  }

  // Leave only when the work is finished AND the sequence has been readable.
  if (settled && elapsed >= FLOOR_MS && !closing) {
    closing = true;
    close(settled);
    return;
  }
  raf = requestAnimationFrame(tick);
}

/**
 * Called when the response lands. The overlay may still be mid-sequence.
 *
 * Returns a promise that resolves once it has actually gone, so the caller
 * can hold the screen change until there is nothing in front of it.
 */
export function finish(design) {
  settled = design || {};
  return donePromise;
}

/** For callers that need to wait without having a payload to hand. */
export function closed() {
  return donePromise;
}

export function fail(message) {
  const node = ensureHost();
  cancelAnimationFrame(raf);
  node.classList.add('on');
  fill(node,
    h('div', { class: 'rs-card rs-bad' },
      h('div', { class: 'rs-head' },
        h('span', { class: 'rs-title' }, 'The run stopped')),
      h('p', { class: 'rs-foot' }, String(message || 'No reason was given.')),
      h('button', { class: 'small', onclick: hide }, 'Close')));
}

function close(design) {
  const node = ensureHost();
  const ms = design && design.layer_b_ms;
  if (typeof ms === 'number' && !el('rs-total')) {
    const head = node.querySelector('.rs-head');
    if (head) {
      head.appendChild(h('span', { class: 'rs-total', id: 'rs-total' },
        `Layer B ${fmt.ms(ms)}`));
    }
  }
  // One beat on the finished state, so the measured number is readable
  // before the overlay goes.
  setTimeout(hide, 420);
}

function hide() {
  cancelAnimationFrame(raf);
  if (!host) return;
  host.classList.add('leaving');
  host.classList.remove('on');
  setTimeout(() => {
    if (!host) return;
    // BOTH of these, and the order matters. Emptying the children alone left
    // the host itself laid out with `display: flex` from `.leaving`, so an
    // invisible full-screen sheet stayed over the page and ate every click.
    host.classList.remove('leaving');
    fill(host);
    // Only now is the screen clear. Anything waiting to navigate goes here.
    if (doneResolve) { doneResolve(); doneResolve = null; }
  }, 260);
}

export default { start, finish, fail, closed };
