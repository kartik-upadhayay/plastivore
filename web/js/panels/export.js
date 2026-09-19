// The order sheet.
//
// Every other screen is a view onto a computation. This one hands over a file,
// and a file survives being separated from the screen that explained it - so
// the things this panel says are the things that have to be true when the CSV
// is open in somebody else's spreadsheet with no context at all.
//
// THE PREVIEW IS THE REAL FILE. `preview` comes from the server parsing back
// the bytes it just wrote, not from re-rendering the shortlist into a
// table-that-looks-like-a-CSV. A mock-up would be a second implementation of
// the format, and it would drift.
//
// DOWNLOADS ARE BLOBS, NOT LINKS. The shipping path runs with the wifi off and
// the file contents are already in the response, so saving one needs no second
// request. A download that could fail at the venue is not a deliverable.

import { h, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api from '../api.js';

const FILE_NOTE = {
  'shortlist.csv':
    'One row per shortlisted variant, with every objective, the front rank, '
    + 'the geometry and the carbon interval as two columns.',
  'shortlist.fasta':
    'The full protein sequence for each variant. Every description line '
    + 'repeats that it is a prediction, because this is the file that gets '
    + 'pasted into an ordering form.',
  'run_manifest.json':
    'What decided the other two: scorer versions, the structure and sequence '
    + 'hashes, the gate verdict, and the exact feedstock.',
};

export function render() {
  const st = store.get();
  const after = document.getElementById('export-after');
  const box = document.getElementById('export-body');
  if (!box) return;

  if (st.designLocked) {
    after.textContent = 'locked';
    fill('export-body', h('div', { class: 'locked' },
      h('h3', {}, 'The order sheet is locked too'),
      h('p', {}, 'The export endpoint sits behind the same gate as the design '
        + 'endpoint and returns ', h('b', {}, '409'), ' without a '
        + 'server-minted token. A file somebody could act on is a stronger '
        + 'claim than a screen, not a weaker one, so it is not the way round '
        + 'the lock.')));
    return;
  }

  if (!st.design) {
    after.textContent = '';
    fill('export-body', h('p', { class: 'small faint' },
      'Run a design first — the order sheet is built from the shortlist you '
      + 'are looking at.'));
    return;
  }

  const ex = st.export;
  after.textContent = ex ? `run ${ex.run_id}` : '';

  fill('export-body',
    letterhead(st, ex),
    h('div', { class: 'row gap' },
      h('button', {
        class: ex ? 'ghost' : '',
        disabled: st.exportRunning ? '' : null,
        onclick: build,
      }, st.exportRunning ? 'Building…' : (ex ? 'Rebuild' : 'Build the order sheet')),
      ex ? h('span', { class: 'small faint' },
        'Also written to ', h('code', {}, ex.written_to)) : null),
    st.exportError ? h('div', { class: 'bad' },
      h('h4', {}, 'The export failed'),
      h('p', {}, String(st.exportError))) : null,
    ex ? files(ex) : null,
    ex ? preview(ex) : null,
    ex ? provenance(ex) : null);
}

async function build() {
  const st = store.get();
  store.set({ exportRunning: true, exportError: null });
  render();
  try {
    const ex = await api.export({
      gate_token: st.token,
      top_k: (st.design.variants || []).length || 10,
      feedstock: store.feedstockPayload(),
    });
    store.set({ export: ex, exportRunning: false });
  } catch (e) {
    store.set({ exportError: e.message || String(e), exportRunning: false });
  }
  render();
}

// --------------------------------------------------------------------------

function letterhead(st, ex) {
  const d = st.design;
  const spec = d.feedstock || {};
  return h('div', { class: 'letterhead' },
    h('div', { class: 'lh-top' },
      h('img', { src: 'assets/logo-mark.svg', alt: '', width: 26, height: 26 }),
      h('span', { class: 'wm' }, 'PLASTIVORE'),
      h('span', { class: 'lh-kind' }, 'Synthesis shortlist')),
    h('p', { class: 'lh-what' },
      h('b', {}, 'This is a prioritised hypothesis list. '),
      'Nothing in it has been expressed, purified or assayed. Every number is '
      + 'a computational prediction, and the ranking is a suggestion from a '
      + 'trade-off, not a measurement of activity.'),
    h('dl', { class: 'lh-meta' },
      dt('Scaffold', `${d.scaffold_id || 'ispetase_wt'}`),
      dt('Variants', fmt.count((d.variants || []).length)),
      dt('Searched', `${fmt.count(d.n_candidates)} of ${fmt.count(d.n_proposed)} proposed`),
      dt('Feedstock', `${fmt.num(spec.crystallinity_pct, 0)}% crystallinity · `
        + `${fmt.num(spec.dye_load_pct_owf, 1)}% owf dye · `
        + `${fmt.num(spec.process_temp_c, 0)} °C · pH ${fmt.num(spec.process_ph, 1)}`),
      ex ? dt('Run', ex.run_id) : null));
}

function dt(k, v) {
  return [h('dt', {}, k), h('dd', {}, v)];
}

// --------------------------------------------------------------------------

function files(ex) {
  const names = Object.keys(ex.files);
  return h('div', { class: 'filelist' },
    h('h4', {}, 'Three files'),
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'file'),
        h('th', { class: 'n' }, 'size'),
        h('th', {}, 'sha256'),
        h('th', {}, ''))),
      h('tbody', {}, names.map((name) => {
        const f = ex.files[name];
        return h('tr', {},
          h('td', {},
            h('span', { class: 'mono' }, name),
            h('span', { class: 'sub' }, FILE_NOTE[name] || '')),
          h('td', { class: 'n mono' }, fmt.bytes(f.bytes)),
          // The hash is shown next to the button that saves the file, so the
          // two can be compared without leaving the screen.
          h('td', { class: 'mono small' }, fmt.sha(f.sha256, 16)),
          h('td', { class: 'n' },
            h('button', {
              class: 'small',
              onclick: () => save(name, f),
            }, 'Save')));
      }))));
}

function save(name, f) {
  // A Blob, not a link: the contents are already here, so saving one needs no
  // network at all. `charset=utf-8` and no BOM, matching the bytes on disk and
  // therefore matching the sha256 shown beside the button.
  const blob = new Blob([f.text], { type: f.media_type });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// --------------------------------------------------------------------------

// The columns worth showing inline. The CSV has eighteen; a table of eighteen
// on a projector is a screenshot of a spreadsheet, not a preview. The rest are
// named underneath so nothing looks hidden.
const PREVIEW_COLS = [
  ['variant_id', 'id'],
  ['mutations', 'substitutions'],
  ['pareto_rank', 'front'],
  ['esm2_masked_marginal_raw', 'ESM-2 Δ log-lik'],
  ['feedstock_fit_raw_0_to_1', 'fit'],
  ['co2e_per_tonne_low_kg', 'kg CO₂e/t low'],
  ['co2e_per_tonne_high_kg', 'kg CO₂e/t high'],
];

function preview(ex) {
  const rows = ex.preview || [];
  if (!rows.length) return null;
  const shown = new Set(PREVIEW_COLS.map((c) => c[0]));
  const rest = (ex.columns || []).filter((c) => !shown.has(c));

  return h('div', { class: 'csvpreview' },
    h('h4', {}, 'The first three rows, as they are in the file'),
    h('div', { class: 'scrollx' },
      h('table', { class: 'csvtable' },
        h('thead', {}, h('tr', {},
          PREVIEW_COLS.map(([, label]) => h('th', {}, label)))),
        h('tbody', {}, rows.map((r) => h('tr', {},
          PREVIEW_COLS.map(([key]) => h('td', {
            class: key === 'variant_id' || key === 'mutations' ? 'mono' : 'n mono',
          }, r[key] === '' || r[key] === undefined ? fmt.EMPTY : r[key]))))))),
    h('p', { class: 'small faint' },
      'Parsed back out of the bytes that were written, not re-rendered from '
      + 'the shortlist — so this is the file, not a picture of it. The other ',
      h('b', {}, fmt.count(rest.length)), ' columns are ',
      h('span', { class: 'mono' }, rest.join(', ')), '.'),
    h('p', { class: 'small faint tight' },
      'The carbon figure is two columns because it is an interval. There is '
      + 'no mean column and there is no midpoint column, here or anywhere '
      + 'else, and a test fails if one is ever added.'));
}

// --------------------------------------------------------------------------

function provenance(ex) {
  const m = ex.manifest || {};
  const sc = m.scaffold || {};
  const g = m.validation_gate || null;
  return h('div', { class: 'exprov' },
    h('h4', {}, 'What the manifest pins'),
    h('p', { class: 'small' },
      'On its own a table of mutations is an assertion. Beside these it is a '
      + 'claim somebody can go and check.'),
    h('dl', { class: 'kv' },
      dt('Structure', `${sc.pdb_id || '—'} chain ${sc.chain || '—'}`),
      dt('Coordinates sha256', h('span', { class: 'mono' },
        fmt.sha(sc.structure_sha256, 24))),
      dt('Sequence sha256', h('span', { class: 'mono' },
        fmt.sha(sc.sequence_sha256, 24))),
      g ? dt('Gate', `${g.overall} · benchmark ${fmt.sha(g.benchmark_sha256, 12)} · `
        + `${fmt.count(g.benchmark_entry_count)} entries`) : null,
      dt('Scorers', Object.entries(m.scorers || {})
        .map(([k, v]) => `${k} ${v}`).join(' · ')),
      dt('Selection rule', m.selection_rule || '—')),
    h('p', { class: 'small faint' },
      'The manifest also carries every caveat the server emitted with the '
      + 'result — ', h('b', {}, fmt.count((m.caveats || []).length)),
      ' of them — so they travel with the files rather than staying on this '
      + 'screen.'));
}

export default { render };
