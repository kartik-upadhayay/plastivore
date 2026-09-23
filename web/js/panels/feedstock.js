// The input is a waste stream, not a protein.
//
// Sliders WITH numeric entry and units, because `Crystallinity: 0.42` with no
// unit is a dashboard and `42 % crystalline` is a spec. The "compare to" pin
// is what converts "the numbers changed" into "the trade-off moved", which is
// the actual scientific content of the interaction.

import { h, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';

const FIELDS = [
  { key: 'crystallinity_pct', label: 'Crystallinity', unit: '% crystalline',
    min: 0, max: 100, step: 1, dp: 0,
    note: 'Textile polyester runs far above bottle flake.' },
  { key: 'dye_load_pct_owf', label: 'Disperse dye load', unit: '% owf',
    min: 0, max: 8, step: 0.1, dp: 1,
    note: 'Dye and finishing agents foul the binding site.' },
  { key: 'blend_pet_fraction', label: 'Polyester fraction', unit: 'of fibre mass',
    min: 0.1, max: 1, step: 0.01, dp: 2,
    note: 'Cotton physically shields the polyester.' },
  { key: 'process_temp_c', label: 'Process temperature', unit: '°C',
    min: 20, max: 90, step: 1, dp: 0,
    note: 'LCC-ICCG needs 72 °C; FAST-PETase works at 50 °C.' },
  { key: 'process_ph', label: 'Process pH', unit: 'pH',
    min: 4, max: 11, step: 0.1, dp: 1 },
  { key: 'particle_size_mm', label: 'Particle size', unit: 'mm',
    min: 0.1, max: 10, step: 0.1, dp: 1 },
];

const SELECTS = [
  { key: 'polymer', label: 'Polymer', options: ['PET', 'polycotton', 'other'] },
  { key: 'pretreatment', label: 'Pretreatment',
    options: ['none', 'amorphised', 'milled', 'dye_stripped'] },
];

let onRun = () => {};

export function init(runFn) { onRun = runFn; }

export function render() {
  const st = store.get();
  const spec = st.feedstock;
  const pin = st.pinned;

  fill('feedstock-body',
    h('div', { class: 'small faint', style: { marginBottom: '10px' } },
      'Every field here is Layer B. Nothing downstream of this panel is cached.'),

    h('h3', {}, 'Presets'),
    h('div', { class: 'btnrow', style: { marginTop: '0', marginBottom: '14px' } },
      Object.entries(store.PRESETS).map(([id, p]) =>
        h('button', {
          class: 'small ghost', title: p.note,
          onclick: () => { applyPreset(id); },
        }, p.label))),

    SELECTS.map((f) => selectField(f, spec)),
    FIELDS.map((f) => sliderField(f, spec, pin)),

    h('div', { class: 'field' },
      h('label', {}, 'Line throughput', h('span', { class: 'unit' }, 't/yr')),
      h('div', { class: 'row' },
        h('input', {
          type: 'number', value: spec.throughput_t_per_yr, min: 1, step: 1000,
          oninput: (e) => setField('throughput_t_per_yr', Number(e.target.value)),
        }),
        h('span', { class: 'small faint' },
          'Scales the annual interval only. It does not touch the ranking.'))),

    h('div', { class: 'btnrow' },
      h('button', { class: 'ghost small', onclick: pinCurrent },
        pin ? 'Re-pin for comparison' : 'Pin for comparison'),
      pin ? h('button', { class: 'ghost small', onclick: clearPin }, 'Clear pin') : null,
      h('button', { class: 'ghost small', onclick: reset }, 'Reset')),

    pin ? h('p', { class: 'small faint', style: { marginTop: '8px' } },
      'A pinned spec is drawn as a ghost front behind the live one, so the ',
      'front is watched moving rather than compared from memory.') : null,

    designSpace(st),

    st.designLocked
      ? h('div', { class: 'bad', style: { marginTop: '12px' } },
        h('b', {}, 'Design is locked. '),
        'The validation gate has not passed in this session, so ',
        h('code', {}, 'POST /api/design'), ' returns ', h('b', {}, '409'), '.')
      : null);
}

// --------------------------------------------------------------------------
// The DESIGN SPACE callout - Image A, screen 2.
//
// The mockup says "12,481 candidate mutations" and "Estimated time: 2-5
// minutes". Both are invented, and the second one is the more damaging: this
// pipeline returns in a fraction of a second, so promising minutes would make
// the thing look slower than it is AND set an expectation it does not meet.
// --------------------------------------------------------------------------

function designSpace(st) {
  const d = st.design;
  const n = d ? d.n_proposed : null;
  return h('div', { class: 'designspace' },
    h('div', {},
      h('div', { class: 'lab' }, 'Design space'),
      h('div', { class: 'big' }, n === null ? '—' : fmt.count(n)),
      h('div', { class: 'cap' }, 'candidate variants proposed')),
    h('div', { class: 'why' },
      d
        ? h('span', {},
          'Every substitution at each of the ',
          h('b', {}, fmt.count(d.coverage.intersection)),
          ' positions where both objectives are defined, plus combinations. ',
          h('b', {}, fmt.count(d.vetoes ? d.vetoes.vetoed : 0)),
          ' were vetoed at the catalytic triad before ranking.')
        : 'Based on the selected parameters and the structural constraints.'),
    h('div', { class: 'go' },
      h('button', {
        // Pressing Run is a request to SEE the result, so it goes there.
        // A slider nudge re-runs in place: yanking the view out from under
        // someone mid-drag would make the panel unusable.
        class: 'primary', onclick: () => onRun({ navigate: true, progress: true }),
        disabled: st.designLocked || st.designRunning,
      }, st.designRunning ? 'running…' : 'Run PLASTIVORE →'),
      h('div', { class: 'after' },
        d
          ? `Last run: Layer B ${fmt.ms(d.layer_b_ms)}`
          : 'Layer A is already resident, so this is Layer B only.')));
}

function selectField(f, spec) {
  return h('div', { class: 'field' },
    h('label', {}, f.label),
    h('div', { class: 'row' },
      h('select', {
        onchange: (e) => setField(f.key, e.target.value),
      }, f.options.map((o) => h('option', {
        value: o, selected: spec[f.key] === o,
      }, o.replace('_', ' '))))));
}

function sliderField(f, spec, pin) {
  const v = spec[f.key];
  const pv = pin ? pin[f.key] : null;
  const moved = pin && pv !== v;

  const number = h('input', {
    type: 'number', value: fixed(v, f.dp), min: f.min, max: f.max, step: f.step,
    oninput: (e) => setField(f.key, clamp(Number(e.target.value), f)),
  });
  const range = h('input', {
    type: 'range', value: v, min: f.min, max: f.max, step: f.step,
    oninput: (e) => {
      number.value = fixed(Number(e.target.value), f.dp);
      setField(f.key, Number(e.target.value));
    },
  });

  return h('div', { class: 'field' },
    h('label', {},
      h('span', {}, f.label),
      h('span', { class: 'unit' },
        moved ? h('span', { class: 'ghostval' },
          `pinned ${fixed(pv, f.dp)} → `) : null,
        f.unit)),
    h('div', { class: 'row' }, range, number),
    f.note ? h('div', { class: 'small faint' }, f.note) : null);
}

function fixed(v, dp) {
  // raw-number: an <input value>, which must be a bare parseable number.
  return Number(v).toFixed(dp);
}

function clamp(v, f) {
  if (!Number.isFinite(v)) return f.min;
  return Math.min(f.max, Math.max(f.min, v));
}

// --------------------------------------------------------------------------

let debounce = null;

function setField(key, value) {
  store.set({ feedstock: { ...store.get().feedstock, [key]: value } });
  // Re-run on a short debounce so dragging a slider is a live interaction
  // rather than a series of abandoned requests.
  clearTimeout(debounce);
  debounce = setTimeout(() => {
    if (!store.get().designLocked) onRun();
  }, 220);
}

function applyPreset(id) {
  const p = store.PRESETS[id];
  store.set({ feedstock: { ...store.DEFAULT_FEEDSTOCK, ...p.spec } });
  render();
  // NO OVERLAY HERE. A preset's job is to move the sliders to an operating
  // point so you can SEE where they landed - covering them with a loading
  // screen hides the one thing the click was for. The re-run still happens;
  // it just happens quietly, the way a slider change does.
  //
  // The overlay belongs to Run, and only to Run.
  if (!store.get().designLocked) onRun();
}

function pinCurrent() {
  const st = store.get();
  store.set({ pinned: { ...st.feedstock }, pinnedDesign: st.design });
  render();
}

function clearPin() {
  store.set({ pinned: null, pinnedDesign: null });
  render();
}

function reset() {
  store.set({ feedstock: { ...store.DEFAULT_FEEDSTOCK } });
  render();
  if (!store.get().designLocked) onRun();
}

/** A one-line summary for the results header. */
export function summary(spec) {
  return [
    spec.polymer,
    `${fmt.num(spec.crystallinity_pct, 0)}% crystalline`,
    `${fmt.num(spec.dye_load_pct_owf, 1)}% owf dye`,
    `${fmt.num(spec.blend_pet_fraction * 100, 0)}% polyester`,
    `${fmt.num(spec.process_temp_c, 0)} °C`,
    `pH ${fmt.num(spec.process_ph, 1)}`,
    spec.pretreatment === 'none' ? 'untreated' : spec.pretreatment.replace('_', ' '),
  ].join(' · ');
}

export default { init, render, summary };
