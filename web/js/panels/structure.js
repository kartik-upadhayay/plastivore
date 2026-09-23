// THE SEQUENCE TRACK IS BUILT FIRST AND THE VIEWER SECOND.
//
// The track is the WebGL-failure fallback AND the viewer's legend, and unlike
// the viewer it is not on the cut list. It also survives a projector that
// refuses hardware acceleration, which is a real failure mode in a room
// nobody has tested.
//
// 3Dmol is vendored and loaded lazily, so a viewer failure cannot stop the
// rest of the page from rendering.

import { h, s, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api from '../api.js';

let viewer = null;
let loading = null;

export function render() {
  const st = store.get();
  const sc = st.scaffold;
  const after = document.getElementById('structure-after');

  if (!sc) {
    after.textContent = '';
    fill('structure-body', h('p', { class: 'small faint' }, 'Not loaded.'));
    return;
  }

  const variant = selectedVariant(st);
  const positions = variant ? mutatedPositions(variant) : [];
  after.textContent = variant
    ? `${variant.variant_id} · ${fmt.mutations(variant.mutations)}`
    : `${sc.pdb_id} chain ${sc.chain}`;

  fill('structure-body',
    track(sc, positions),
    variant ? variantFacts(variant) : h('p', { class: 'small faint' },
      'Select a variant in the shortlist or on the front to mark it here.'),
    viewerShell(sc, variant));

  mountViewer(sc, positions);
}

function selectedVariant(st) {
  if (!st.design || !st.selectedVariantId) return null;
  return st.design.variants.find((v) => v.variant_id === st.selectedVariantId) || null;
}

function mutatedPositions(v) {
  return v.mutations.map((m) => {
    const hit = /^[A-Z](\d+)[A-Z]$/.exec(m);
    return hit ? Number(hit[1]) : null;
  }).filter((x) => x !== null);
}

// --------------------------------------------------------------------------
// The track
// --------------------------------------------------------------------------

function track(sc, marked) {
  const lo = sc.esm_span[0], hi = sc.esm_span[1];
  const resolvedLo = sc.coverage[0], resolvedHi = sc.coverage[1];
  const W = 620, H = 92, L = 8, R = 8, yBar = 40, barH = 13;
  const px = (p) => L + ((p - lo) / (hi - lo)) * (W - L - R);

  const triad = Object.entries(sc.catalytic_triad || {});
  const marks = [];

  // Unresolved stretches: scored by ESM-2, invisible to ProteinMPNN.
  marks.push(s('rect', { x: px(lo), y: yBar, width: px(hi) - px(lo), height: barH,
    fill: '#eef2f1' }));
  marks.push(s('rect', { x: px(resolvedLo), y: yBar,
    width: px(resolvedHi) - px(resolvedLo), height: barH,
    fill: 'var(--accent-soft)', stroke: 'var(--accent-line)', 'stroke-width': 1 }));

  for (const [aa, pos] of triad) {
    marks.push(s('line', { x1: px(pos), y1: yBar - 9, x2: px(pos), y2: yBar + barH + 4,
      stroke: 'var(--accent)', 'stroke-width': 2 }));
    marks.push(s('text', { class: 'tick', x: px(pos), y: yBar - 13,
      'text-anchor': 'middle', fill: 'var(--accent)', text: `${aa}${pos}` }));
  }

  for (const pos of marked) {
    marks.push(s('circle', { cx: px(pos), cy: yBar + barH + 12, r: 4,
      fill: 'var(--amber)' }));
    marks.push(s('text', { class: 'tick', x: px(pos), y: yBar + barH + 29,
      'text-anchor': 'middle', fill: 'var(--amber)', text: String(pos) }));
  }

  const ruler = [];
  for (let p = Math.ceil(lo / 50) * 50; p <= hi; p += 50) {
    ruler.push(s('line', { class: 'axis', x1: px(p), y1: yBar + barH, x2: px(p), y2: yBar + barH + 3 }));
    ruler.push(s('text', { class: 'tick', x: px(p), y: yBar + barH + 14,
      'text-anchor': 'middle', text: String(p) }));
  }

  return h('div', {},
    h('div', { class: 'seqtrack' },
      s('svg', { viewBox: `0 0 ${W} ${H}`, width: '100%', role: 'img',
        'aria-label': 'Sequence track with the catalytic triad and the selected substitutions' },
        marks, ruler,
        s('text', { class: 'axlab', x: L, y: 14,
          text: `${sc.pdb_id} chain ${sc.chain} · author numbering ${lo}–${hi}` }))),
    h('div', { class: 'legend' },
      h('span', {}, h('i', { style: { background: 'var(--accent-soft)', border: '1px solid var(--accent-line)' } }),
        `resolved ${resolvedLo}–${resolvedHi}`),
      h('span', {}, h('i', { style: { background: '#eef2f1' } }), 'no coordinates — ESM-2 only'),
      h('span', {}, h('i', { style: { background: 'var(--accent)' } }), 'catalytic triad'),
      h('span', {}, h('i', { style: { background: 'var(--amber)' } }), 'selected substitutions')));
}

// --------------------------------------------------------------------------
// WHAT MOVES GOES FIRST.
//
// This panel led with three numbers - distance to the triad, burial,
// active-site zone - and every one is a property of WHERE the chosen
// substitutions sit. They are real and worth showing. But none is a function
// of the feedstock, so they hold still while the sliders move, and two
// presets whose winners share a position report an identical distance. A
// headline number that does not respond to the inputs is exactly how a
// working app persuades somebody it is hardcoded.
//
// So the row is split and both halves say which they are. Fit and the carbon
// interval swing about ninetyfold across the five presets; the geometry moves
// only when the winning variant moves, which is the honest thing to say about
// geometry.
// --------------------------------------------------------------------------

function metric(value, label, cls) {
  return h('div', { class: 'metric' },
    h('span', { class: `v ${cls || ''}` }, value),
    h('span', { class: 'l' }, label));
}

function variantFacts(v) {
  const fit = v.objectives.find((o) => o.name === 'feedstock_fit') || {};
  const esm = v.objectives.find((o) => o.name === 'intrinsic_likelihood') || {};

  return h('div', {},
    h('div', { class: 'factrow' },
      h('span', { class: 'factlab' }, 'Responds to the feedstock you set'),
      h('div', { class: 'metrics' },
        metric(fmt.fit(fit.raw), 'feedstock fit', 'accent'),
        metric(fmt.interval(v.co2e_per_tonne, { withUnit: false }),
          'kg CO₂e avoided per tonne', 'accent'),
        metric(fmt.num(esm.percentile, 1), 'ESM-2 percentile'))),

    h('div', { class: 'factrow' },
      h('span', { class: 'factlab' }, 'Where the substitutions sit'),
      h('div', { class: 'metrics' },
        metric(fmt.angstrom(v.min_triad_distance_A), 'min Cα–Cα to the triad'),
        metric(fmt.num(v.burial, 2), 'burial'),
        metric(v.active_site_zone.replace('_', ' '), 'active-site zone')),
      h('p', { class: 'factnote' },
        'Geometry, read off the deposited coordinates. It changes when the '
        + 'winning variant changes, not when a slider does — so if it holds '
        + 'still while the numbers above move, that is the structure being '
        + 'the same structure.')));
}

// --------------------------------------------------------------------------
// The viewer
// --------------------------------------------------------------------------

function viewerShell(sc, variant) {
  return h('div', {},
    h('div', { class: 'viewer3d', id: 'viewer3d' },
      h('div', { class: 'fallback', id: 'viewer3d-fallback' },
        'Loading the structure…')),
    h('p', { class: 'small faint' },
      'Cartoon with the catalytic triad as sticks',
      variant ? ' and the selected substitutions as spheres' : '',
      '. Rendered from the PDB file this app hashed, served from ',
      h('code', {}, `/api/scaffolds/${sc.id}/structure`), '.'));
}

async function load3Dmol() {
  if (window.$3Dmol) return window.$3Dmol;
  if (loading) return loading;
  loading = new Promise((resolve, reject) => {
    const tag = document.createElement('script');
    tag.src = 'vendor/3Dmol-min.js';
    tag.onload = () => resolve(window.$3Dmol);
    tag.onerror = () => reject(new Error('vendor/3Dmol-min.js failed to load'));
    document.head.appendChild(tag);
  });
  return loading;
}

async function mountViewer(sc, marked) {
  const host = document.getElementById('viewer3d');
  const fallback = document.getElementById('viewer3d-fallback');
  if (!host) return;

  let lib;
  try {
    lib = await load3Dmol();
  } catch (err) {
    showFallback(fallback, 'The 3D viewer could not be loaded. The sequence track above carries the same annotations.');
    return;
  }
  if (!lib) {
    showFallback(fallback, 'The 3D viewer is unavailable. The sequence track above carries the same annotations.');
    return;
  }

  let pdb;
  try {
    const res = await fetch(api.structureUrl(sc.id));
    pdb = await res.text();
  } catch {
    showFallback(fallback, 'The structure file could not be fetched.');
    return;
  }

  try {
    host.replaceChildren();
    viewer = lib.createViewer(host, { backgroundColor: '#fbfcfc' });
    viewer.addModel(pdb, 'pdb');
    viewer.setStyle({}, { cartoon: { color: '#bcd9d0', opacity: 0.92 } });

    const triadNums = Object.values(sc.catalytic_triad || {});
    viewer.setStyle({ resi: triadNums },
      { cartoon: { color: '#0d5c4a' }, stick: { colorscheme: 'greenCarbon', radius: 0.22 } });

    if (marked.length) {
      viewer.setStyle({ resi: marked },
        { cartoon: { color: '#8a5a12' }, sphere: { color: '#8a5a12', radius: 1.5 } });
      for (const p of marked) {
        viewer.addLabel(String(p), {
          position: { resi: p }, backgroundColor: '#fdf4e3', fontColor: '#8a5a12',
          fontSize: 11, backgroundOpacity: 0.9, borderThickness: 0,
        });
      }
    }
    viewer.zoomTo();
    viewer.render();
  } catch (err) {
    // WebGL can be refused outright by a projector's display driver. Say that
    // rather than leaving an empty grey box.
    showFallback(fallback,
      'WebGL is unavailable on this display, so the 3D viewer cannot render. '
      + 'Every annotation it would show is on the sequence track above.');
  }
}

function showFallback(node, message) {
  const host = document.getElementById('viewer3d');
  if (!host) return;
  host.replaceChildren(h('div', { class: 'fallback' }, message));
}

export default { render };
