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
/**
 * THE PRESETS HAVE TO LAND ON DIFFERENT ANSWERS, or they teach nothing.
 *
 * The first set did not. Two of the three sat at 50 °C, and temperature is
 * the axis that actually reorders the shortlist — a variant's designability
 * shifts its own predicted optimum, so moving the reactor moves which variant
 * is right. Everything else those two differed on (PET fraction, particle
 * size) multiplies every candidate by the same number and cannot change the
 * ranking at all. Clicking between them showed an identical top three, which
 * reads as a broken engine rather than as the model being honest.
 *
 * These five are spread across the two interactions the model genuinely
 * carries — process temperature, and fouling from dye and crystallinity near
 * the active site — so each lands on a different lead variant, with fit
 * spanning 0.004 to 0.372.
 *
 * None is tuned to look different. Each is an operating point somebody would
 * actually run, and the note says which.
 */
export const PRESETS = {
  'panipat-blend': {
    label: 'Panipat post-consumer blend',
    note: 'Dyed, cotton-blended, untreated, run mild. The case mechanical recycling fails.',
    spec: {
      polymer: 'polycotton',
      crystallinity_pct: 42, dye_load_pct_owf: 2.5, blend_pet_fraction: 0.65,
      process_temp_c: 50, process_ph: 8.0, particle_size_mm: 4.0,
      pretreatment: 'none',
    },
  },
  'panipat-near-tg': {
    label: 'Same waste, run hot',
    // The comparison the Pareto front exists for: identical feedstock, the
    // reactor pushed toward PET's glass transition. More polymer is reachable
    // and the enzyme is closer to dying, so the right variant changes.
    note: 'The same Panipat blend at 68 °C, near PET’s glass transition.',
    spec: {
      polymer: 'polycotton',
      crystallinity_pct: 42, dye_load_pct_owf: 2.5, blend_pet_fraction: 0.65,
      process_temp_c: 68, process_ph: 8.0, particle_size_mm: 4.0,
      pretreatment: 'none',
    },
  },
  'dark-dyed': {
    label: 'Dark-dyed, heavily crystalline',
    // The other real interaction: fouling weighs on substitutions near the
    // active site more than on distal ones, so a heavy dye load moves the
    // choice away from substrate-facing mutations.
    note: 'Deep-shade fabric, 6% owf dye, run cool. The worst realistic case.',
    spec: {
      polymer: 'polycotton',
      crystallinity_pct: 48, dye_load_pct_owf: 6.0, blend_pet_fraction: 0.60,
      process_temp_c: 45, process_ph: 8.0, particle_size_mm: 6.0,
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
