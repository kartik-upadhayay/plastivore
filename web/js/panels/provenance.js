// "Is it hardcoded?" - the answer is a button.
//
// Recomputing proves something ran. The ranking coming back UNCHANGED proves
// the cache was telling the truth, and that is the stronger claim, so the
// design is re-run automatically afterwards and the two shortlists compared.

import { h, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api, { followJob } from '../api.js';

let onRecomputed = () => {};

export function init(afterRecompute) { onRecomputed = afterRecompute; }

export function render() {
  const st = store.get();
  const p = st.provenance;
  const after = document.getElementById('provenance-after');

  if (!p) {
    after.textContent = '';
    fill('provenance-body', h('p', { class: 'small faint' }, 'Not loaded.'));
    return;
  }

  const sum = p.summary || {};
  after.textContent = `tier ${sum.tier} · ${fmt.count(sum.entry_count)} entries · ${fmt.bytes(sum.total_bytes)}`;

  fill('provenance-body',
    h('p', {},
      'Exactly one thing is cached: a model forward pass over a ',
      h('b', {}, 'fixed'), ' sequence and structure. That is a pure function — ',
      'same input, same weights, same answer, every time. ',
      h('b', {}, 'Nothing that depends on the feedstock is cached. Ever.')),

    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'scorer'), h('th', {}, 'version'),
        h('th', { class: 'n' }, 'computed in'), h('th', { class: 'n' }, 'size'),
        h('th', {}, 'value sha256'), h('th', {}, ''))),
      h('tbody', {}, (p.entries || []).map(entryRow))),

    h('div', { class: 'btnrow' },
      h('button', { class: 'ghost', onclick: verify, disabled: st.verifyRunning },
        'Verify integrity'),
      h('button', { class: 'primary', onclick: () => recompute(null),
        disabled: st.recomputeRunning },
        st.recomputeRunning ? 'recomputing…' : 'Recompute everything from scratch'),
      h('span', { class: 'small faint' }, 'Purges, recomputes on the GPU, then re-runs the design.')),

    st.recomputeJob ? jobProgress(st.recomputeJob) : null,
    st.recompute ? recomputeResult(st.recompute) : null,
    st.verify ? verifyResult(st.verify) : null,

    h('div', { class: 'warn', style: { marginTop: '16px' } },
      h('b', {}, 'Bit-identity is not claimed here. '),
      'fp16 GPU reductions are not bit-deterministic under all conditions, so ',
      'the result is reported against a ', h('b', {}, 'stated tolerance'), '. ',
      'The one place bit-identity is claimed is the ProteinMPNN parity test, ',
      'where it was measured.'));
}

function entryRow(e) {
  return h('tr', {},
    h('td', { class: 'mono' }, e.scorer),
    h('td', { class: 'mono' }, e.scorer_version),
    h('td', { class: 'n' }, fmt.ms(e.duration_ms)),
    h('td', { class: 'n' }, fmt.bytes(e.byte_length)),
    h('td', { class: 'mono', title: e.value_sha256 }, fmt.sha(e.value_sha256, 16)),
    h('td', {},
      e.scorer === 'geometry'
        ? h('span', { class: 'small faint' }, 'derived from the PDB')
        : h('button', { class: 'small ghost', onclick: () => recompute([e.scorer]) },
          'recompute')));
}

// --------------------------------------------------------------------------

function jobProgress(job) {
  const pct = Math.round((job.progress || 0) * 100);
  return h('div', { style: { marginTop: '10px' } },
    h('div', { class: 'small' },
      h('span', { class: 'spin' }), ' ', job.stage || 'working', ' — ', `${pct}%`),
    h('div', { class: 'bar-outer' }, h('div', { class: 'bar-inner', style: { width: `${pct}%` } })));
}

function recomputeResult(r) {
  const rows = Object.entries(r.axes || {}).map(([axis, v]) => h('tr', {},
    h('td', { class: 'mono' }, axis),
    h('td', { class: 'n mono' }, fmt.sci(v.max_abs_delta)),
    h('td', { class: 'n' }, fmt.ms(v.recompute_ms)),
    h('td', {}, h('span', { class: `chip ${v.within_tolerance ? 'quiet' : 'fail'}` },
      v.within_tolerance ? 'within tolerance' : 'OUTSIDE TOLERANCE'))));

  return h('div', { class: 'note', style: { marginTop: '12px' } },
    h('h4', {}, 'Recomputed live'),
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'axis'), h('th', { class: 'n' }, 'max abs delta'),
        h('th', { class: 'n' }, 'recompute'), h('th', {}, ''))),
      h('tbody', {}, rows)),
    h('p', { class: 'small tight' },
      `Tolerance ${r.tolerance}. `, r.note),
    r.ranking_unchanged === undefined ? null
      : h('p', { class: 'small' },
        h('b', {}, r.ranking_unchanged
          ? 'The shortlist came back identical.'
          : 'The shortlist changed after recompute.'),
        r.ranking_unchanged
          ? ' Recomputing proved something ran; the ranking returning unchanged proves the cache was returning the truth.'
          : ' That is reported rather than hidden — it means the cached values and the fresh ones disagree enough to move the ordering.'));
}

function verifyResult(v) {
  const problems = v.problems || [];
  return h('div', { class: v.ok ? 'note' : 'bad', style: { marginTop: '12px' } },
    h('b', {}, v.ok ? 'Integrity verified. ' : 'INTEGRITY CHECK FAILED. '),
    v.error
      ? String(v.error)
      : h('span', {},
        `Every one of the ${fmt.count(v.checked)} cached blobs was rehashed and `,
        problems.length
          ? h('b', {}, `${fmt.count(problems.length)} did not match its recorded sha256.`)
          : 'matched the sha256 recorded when it was written.'),
    problems.length
      ? h('ul', { class: 'small' }, problems.map((x) =>
        h('li', { class: 'mono' }, typeof x === 'string' ? x : JSON.stringify(x))))
      : null);
}

// --------------------------------------------------------------------------

async function verify() {
  store.set({ verifyRunning: true });
  render();
  try {
    const v = await api.verifyProvenance();
    store.set({ verify: v, verifyRunning: false });
  } catch (err) {
    store.set({ verifyRunning: false, verify: { ok: false, error: err.message } });
  }
  render();
}

async function recompute(axes) {
  store.set({ recomputeRunning: true, recompute: null, recomputeJob: null });
  render();
  let accepted;
  try {
    accepted = await api.recompute(axes ? { axes } : {});
  } catch (err) {
    store.set({ recomputeRunning: false, error: err.message });
    render();
    return;
  }

  followJob(accepted.job_id, {
    progress: (data) => {
      store.set({ recomputeJob: { ...(store.get().recomputeJob || {}), ...data } });
      render();
    },
    state: (data) => {
      store.set({ recomputeJob: { ...(store.get().recomputeJob || {}), ...data } });
      render();
    },
    close: async () => {
      let result = null;
      try {
        const job = await api.job(accepted.job_id);
        result = job.result || null;
      } catch { /* the summary below reports its own absence */ }
      store.set({ recomputeRunning: false, recomputeJob: null, recompute: result });
      render();
      if (result) await compareRanking(result);
    },
  });
}

/** Re-runs the design and reports whether the ordering survived. */
async function compareRanking(result) {
  const before = store.get().design;
  if (!before) { render(); return; }
  const beforeIds = before.variants.map((v) => v.mutations.join('+'));
  await onRecomputed();
  const after = store.get().design;
  const afterIds = after ? after.variants.map((v) => v.mutations.join('+')) : [];
  const same = beforeIds.length === afterIds.length
    && beforeIds.every((x, i) => x === afterIds[i]);
  store.set({ recompute: { ...result, ranking_unchanged: same } });
  render();
}

export default { init, render };
