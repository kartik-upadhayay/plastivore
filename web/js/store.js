// One state object, one subscribe. No framework.
//
// The gate token lives on the SERVER. What is held here is only the opaque
// string the server minted; the browser cannot produce one, which is the whole
// point of the lock.

const listeners = new Set();

export const DEFAULT_FEEDSTOCK = {
  polymer: 'PET',
  crystallinity_pct: 30,
  dye_load_pct_owf: 0,
  blend_pet_fraction: 1.0,
  process_temp_c: 50,
  process_ph: 8.0,
  particle_size_mm: 1.0,
  pretreatment: 'none',
  throughput_t_per_yr: 100000,
};

// Named process conditions taken from the two landmark hydrolases and from
// what a Panipat line actually handles. Not invented "easy / medium / hard".
export const PRESETS = {
  'panipat-blend': {
    label: 'Panipat post-consumer blend',
    note: 'Dyed, cotton-blended, untreated. The case mechanical recycling fails.',
    spec: {
      polymer: 'polycotton',
      crystallinity_pct: 42, dye_load_pct_owf: 2.5, blend_pet_fraction: 0.65,
      process_temp_c: 50, process_ph: 8.0, particle_size_mm: 4.0,
      pretreatment: 'none',
    },
  },
  'lcc-iccg-conditions': {
    label: 'LCC-ICCG conditions',
    note: 'Amorphised pre-treated flake at 72 °C — what the 2020 process requires.',
    spec: {
      crystallinity_pct: 12, dye_load_pct_owf: 0, blend_pet_fraction: 1.0,
      process_temp_c: 72, process_ph: 8.0, particle_size_mm: 0.5,
      pretreatment: 'amorphised',
    },
  },
  'fast-petase-conditions': {
    label: 'FAST-PETase conditions',
    note: 'Untreated post-consumer PET at 50 °C — packaging, not fabric.',
    spec: {
      crystallinity_pct: 30, dye_load_pct_owf: 0, blend_pet_fraction: 1.0,
      process_temp_c: 50, process_ph: 8.0, particle_size_mm: 1.0,
      pretreatment: 'none',
    },
  },
};

const state = {
  // server facts
  health: null,
  scaffolds: [],
  scaffold: null,
  benchmark: null,

  // the gate
  gate: null,
  gateRunning: false,
  token: null,
  designLocked: true,

  // design
  feedstock: { ...DEFAULT_FEEDSTOCK },
  pinned: null,          // the "compare to" ghost
  pinnedDesign: null,
  design: null,
  designRunning: false,
  selectedVariantId: null,
  // ON by default: a clean front on an empty axis looks like a drawing.
  // The same front standing out of two thousand grey candidates looks
  // like a search, because it is one.
  showDominated: true,

  // the order sheet. Built on demand rather than with every run: it re-runs
  // the design server-side, and doing that on every slider nudge would put a
  // second full Layer B pass behind a drag.
  export: null,
  exportRunning: false,
  exportError: null,

  // side panels
  lca: null,
  provenance: null,
  verify: null,

  // live sequence
  sequenceJob: null,
  sequenceResult: null,

  // header strip
  layerA: { entries: 0 },
  layerB: { ms: null, at: null, history: [] },

  // ui
  route: 'design',
  error: null,
};

export function get() {
  return state;
}

export function set(patch) {
  Object.assign(state, patch);
  for (const fn of listeners) fn(state, patch);
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** Records a Layer B timing. Kept as a short history because IDENTICAL
 *  REQUESTS SHOULD NOT PRODUCE IDENTICAL TIMINGS - the jitter is the evidence
 *  that nothing downstream of the feedstock is being memoised. */
export function recordLayer(info) {
  if (!info || !info.layer) return;
  if (info.layer.startsWith('A')) {
    set({ layerA: { ...state.layerA, lastHit: info.at } });
    return;
  }
  const history = [info.computeMs, ...state.layerB.history].slice(0, 8);
  set({ layerB: { ms: info.computeMs, at: info.at, history } });
}

/** The feedstock as the API wants it. */
export function feedstockPayload() {
  return { ...state.feedstock };
}

/** True when the spec differs from the pinned comparison. */
export function isDirtyAgainstPin() {
  if (!state.pinned) return false;
  return Object.keys(state.feedstock).some(
    (k) => state.feedstock[k] !== state.pinned[k]
  );
}

export default { get, set, subscribe, recordLayer, feedstockPayload, PRESETS };
