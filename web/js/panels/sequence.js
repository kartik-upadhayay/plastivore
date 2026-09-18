// Paste something unseen and watch it run.
//
// Three things will happen in front of a judge, and all three are handled
// rather than hoped for:
//   - no structure      -> the MPNN axis is greyed out WITH THE REASON, not
//                          silently absent
//   - a known scaffold  -> "that is IsPETase, I already have it", rather than
//                          staging a progress bar over a cache hit
//   - something random  -> it runs happily, then reports that no catalytic
//                          triad is annotated

import { h, fill, kv } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api, { followJob } from '../api.js';

let box = null;

export function render() {
  const st = store.get();
  if (!box) {
    box = h('textarea', {
      rows: 6, spellcheck: 'false',
      placeholder: '>sp|A0A0K8P6T7|PETH_IDESA  — or paste a bare sequence\nMNFPRASRLMQAAVLGGLMAVSAAATAQTNPYARGPNPTAASLEASAGPFTVRSFTVSRPSGYGAGTVYYPTNAGG…',
    });
  }

  fill('sequence-body',
    h('p', { class: 'small' },
      'A live ESM-2 masked-marginal scan, offline, on this laptop. ',
      'Layer A is a pure function of the sequence, so an unseen sequence is a ',
      'genuine cold computation and the header chip will say ',
      h('code', {}, 'A-computed'), '.'),
    box,
    h('div', { class: 'btnrow' },
      h('button', { class: 'primary', onclick: submit, disabled: st.sequenceRunning },
        st.sequenceRunning ? 'scanning…' : 'Scan this sequence'),
      h('button', { class: 'ghost small', onclick: () => { box.value = ''; clearOut(); } }, 'Clear'),
      st.sequenceJob && st.sequenceRunning
        ? h('button', { class: 'ghost small', onclick: cancel }, 'Cancel')
        : null),
    st.sequenceValidation ? validationBlock(st.sequenceValidation) : null,
    st.sequenceJob ? progressBlock(st.sequenceJob) : null,
    st.sequenceResult ? resultBlock(st.sequenceResult) : null);
}

// --------------------------------------------------------------------------

function validationBlock(v) {
  if (v.known_answer) {
    return h('div', { class: 'note' },
      h('b', {}, 'Already in the library.'), ' ', v.message,
      h('p', { class: 'small tight' },
        `Recognised as ${v.scaffold_id} by sha256 of the sequence, not by name. `,
        'Faking a seven-second wait over a cache hit is exactly the dishonesty ',
        'this architecture exists to prevent.'));
  }
  if (v.accepted === false) {
    // `detected` defaults to "protein", so it only ever heads the message when
    // the server identified something that is NOT protein. Otherwise this said
    // "This looks like protein, not protein."
    const nucleotide = v.detected && v.detected !== 'protein';
    return h('div', { class: 'bad' },
      h('b', {}, nucleotide
        ? `This looks like ${v.detected}, not protein.`
        : 'This sequence cannot be scored as it stands.'),
      h('ul', { style: { margin: '6px 0 0', paddingLeft: '20px' } },
        (v.errors || []).map((e) => h('li', {}, e))));
  }
  return h('div', { class: 'note' },
    kv([
      ['length', `${fmt.count(v.length)} residues`],
      ['header', v.header || '—'],
      ['estimated scan', fmt.secs(v.estimated_scan_seconds, 1)],
    ]),
    (v.warnings || []).length
      ? h('p', { class: 'small', style: { marginTop: '6px' } }, (v.warnings || []).join(' '))
      : null);
}

function progressBlock(job) {
  const pct = Math.round((job.progress || 0) * 100);
  const stages = ['loading model', 'masking', 'forward pass', 'assembling'];
  const current = (job.stage || '').toLowerCase();
  return h('div', { style: { marginTop: '12px' } },
    h('div', { class: 'stages' }, stages.map((sname) => h('span', {
      class: `stage ${current.includes(sname.split(' ')[0]) ? 'run' : (pct > 0 ? 'done' : '')}`,
    }, sname))),
    h('div', { class: 'small' },
      h('span', { class: 'spin' }), ' ', job.stage || 'working',
      job.total ? ` — ${fmt.count(job.done)} / ${fmt.count(job.total)}` : '',
      ` — ${pct}%`),
    h('div', { class: 'bar-outer' }, h('div', { class: 'bar-inner', style: { width: `${pct}%` } })));
}

function resultBlock(r) {
  return h('div', {},
    h('h3', {}, 'Scan complete'),
    r.degraded && r.banner ? h('div', { class: 'bad' }, h('b', {}, r.banner)) : null,
    h('div', { class: 'metrics' },
      met(fmt.count(r.n_positions), 'positions'),
      met(fmt.count(r.n_single_mutants), 'single mutants scored'),
      met(fmt.secs(r.duration_s), 'wall time', 'accent'),
      met(r.peak_vram_gib ? fmt.gib(r.peak_vram_gib) : '—', 'peak VRAM'),
      met(r.device, 'device', r.device === 'cuda' ? 'accent' : 'bad')),
    h('div', { class: 'warn' },
      h('b', {}, 'Structural objective unavailable. '), r.mpnn_axis),
    h('div', { class: 'warn' },
      h('b', {}, 'No catalytic triad. '), r.catalytic_triad,
      ' Without one, no active-site veto can be applied, so nothing here is ',
      'protected from proposing a catalytically dead variant.'),
    h('div', { class: 'caveats' },
      h('h3', {}, 'What this is not'),
      h('ol', {}, (r.caveats || []).map((c) => h('li', {}, c)))));
}

function met(v, l, cls) {
  return h('div', { class: 'metric' },
    h('span', { class: `v ${cls || ''}` }, v), h('span', { class: 'l' }, l));
}

// --------------------------------------------------------------------------

function clearOut() {
  store.set({ sequenceValidation: null, sequenceJob: null, sequenceResult: null });
  render();
}

async function submit() {
  const raw = (box.value || '').trim();
  if (!raw) return;
  store.set({
    sequenceRunning: true, sequenceValidation: null,
    sequenceJob: null, sequenceResult: null,
  });
  render();

  let res;
  try {
    res = await api.ingestSequence(raw);
  } catch (err) {
    // A 400 carries the useful part: position, character, and what it looks like.
    store.set({ sequenceRunning: false, sequenceValidation: { accepted: false, ...err.payload } });
    render();
    return;
  }

  store.set({ sequenceValidation: res });

  if (res.known_answer || !res.job_id) {
    store.set({ sequenceRunning: false });
    render();
    return;
  }

  store.set({ sequenceJob: { id: res.job_id, stage: 'queued', progress: 0 } });
  render();

  followJob(res.job_id, {
    stage: (data) => merge(data),
    progress: (data) => merge(data),
    state: (data) => merge(data),
    close: async () => {
      let result = null;
      try {
        const job = await api.job(res.job_id);
        result = job.result || null;
        if (!result && job.error) {
          store.set({ sequenceValidation: { accepted: false, errors: [job.error] } });
        }
      } catch { /* reported by the absent result below */ }
      store.set({ sequenceRunning: false, sequenceJob: null, sequenceResult: result });
      render();
    },
    dropped: () => {
      store.set({ sequenceRunning: false });
      render();
    },
  });
}

function merge(data) {
  store.set({ sequenceJob: { ...(store.get().sequenceJob || {}), ...data } });
  render();
}

async function cancel() {
  const job = store.get().sequenceJob;
  if (!job) return;
  try { await api.cancelJob(job.id); } catch { /* the close event reports it */ }
}

export default { render };
