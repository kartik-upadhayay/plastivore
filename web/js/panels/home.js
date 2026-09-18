// The homepage — Image A, screen 1.
//
// The only dark surface in the app, and deliberately so: it is the front door,
// not the dashboard. Image B's dark treatment was rejected for the working
// screens because it is muddy on a weak projector; a hero band is a different
// job and reads as editorial rather than as a generic AI dashboard.
//
// The hero image is RENDERED FROM 6EQE COORDINATES by 3Dmol, not a stock
// photograph. The asset-provenance rule is that we ship nothing we do not own,
// and the textile photography in the mockups is of unknown origin.

import { h, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api from '../api.js';

//: Every figure here is from handout §11 and carries its source on screen.
//: None of them are ours to round.
const STATS = [
  { n: '<1%', l: 'of clothing is recycled back into clothing', src: 'Ellen MacArthur Foundation' },
  { n: '7.8 Mt', l: "India's annual textile waste", src: 'UNEP' },
  { n: '59%', l: 'polyester share of global fibre output, 2024', src: 'Textile Exchange 2025' },
  { n: '98%', l: 'of recycled polyester comes from bottles, not clothes', src: 'Textile Exchange 2025' },
];

const STEPS = [
  ['01', 'Retrieval',
   'A curated scaffold library of characterised PET hydrolases, with residue numbering parsed from the structure rather than inferred by alignment.'],
  ['02', 'Generation',
   'Every substitution at every position where both objectives are defined, plus combinations. The catalytic triad is vetoed outright.'],
  ['03', 'Prediction',
   'ESM-2 650M masked marginals for evolutionary likelihood; ProteinMPNN v_48_020 for designability given the structure.'],
  ['04', 'Translation',
   'Non-dominated sort against the feedstock, then a Monte Carlo carbon scenario reported as an interval.'],
];

export function render() {
  const st = store.get();

  fill('statrow', STATS.map((s) => h('div', { class: 'tile' },
    h('span', { class: 'n' }, s.n),
    h('span', { class: 'l' }, s.l),
    h('span', { class: 'l', style: { opacity: '.72', marginTop: '3px' } }, s.src))));

  const v = document.getElementById('hero-version');
  if (v) v.textContent = st.health ? `PLASTIVORE v${st.health.app_version}` : 'PLASTIVORE';

  fill('home-how',
    h('h2', {}, 'How it works'),
    h('p', { class: 'sub' },
      'Four stages. The first three are a pure function of sequence, structure '
      + 'and model weights, so they are computed once and cached; everything '
      + 'downstream of your feedstock is recomputed on every request.'),
    h('div', { class: 'howgrid' }, STEPS.map(([n, t, p]) =>
      h('div', { class: 'step' },
        h('div', { class: 'n' }, n),
        h('h3', {}, t),
        h('p', {}, p)))));

  const g = st.gate;
  const enr = (g && g.enrichment) || {};
  fill('home-science',
    h('h2', {}, 'Proven against known science, before anything novel is shown'),
    h('p', { class: 'sub' },
      'The scoring has to rank mutations that other people published and '
      + 'measured above random substitutions ', h('b', {}, 'at the same positions'),
      ' — which controls for the fact that known-good mutations tend to sit '
      + 'at generally tolerant sites. Until it does, ',
      h('code', {}, 'POST /api/design'), ' returns ', h('b', {}, '409'), '.'),
    g
      ? h('div', { class: 'bigrow' },
        cell(g.overall, 'gate verdict', g.overall === 'PASS' ? null : 'the design path is locked'),
        cell(fmt.num(enr.t_observed, 2), 'T — mean within-position percentile',
          'the null is exactly 50 by construction'),
        cell(fmt.pval(enr.p_value), 'permutation p',
          enr.method_label || ''))
      : h('p', { class: 'small faint' }, 'The gate has not been run in this session.'),
    h('p', { class: 'small' },
      h('a', { href: '#validation' }, 'See exactly how that was measured →')));

  mountHeroRender();
}

function cell(v, u, n) {
  return h('div', { class: 'cell' },
    h('span', { class: 'v' }, v),
    h('span', { class: 'u' }, u),
    n ? h('span', { class: 'n' }, n) : null);
}

// --------------------------------------------------------------------------
// The hero render. Ours, from coordinates.
// --------------------------------------------------------------------------

let mountedKey = null;

async function mountHeroRender() {
  // Re-mount once a design has landed, so the marked positions are the ones
  // the shortlist actually proposes rather than an empty set.
  const key = store.get().design ? 'with-design' : 'bare';
  if (mountedKey === key) return;
  const host = document.getElementById('hero-render');
  const pending = document.getElementById('hero-pending');
  if (!host) return;
  // Same trap as the variant viewer: a hidden host is 0x0 and 3Dmol would
  // create a canvas that never draws.
  if (!host.clientWidth || !host.clientHeight) return;
  mountedKey = key;

  const st = store.get();
  const sc = st.scaffold;
  if (!sc) { if (pending) pending.textContent = 'structure not loaded'; return; }
  // Clear any previous canvas but KEEP the callout: it names the residues the
  // green marks stand for, and a legend that disappears on re-render is worse
  // than no legend at all.
  const callout = host.querySelector('.callout');
  host.replaceChildren();

  let lib;
  try {
    lib = await loadViewer();
  } catch {
    fallback(pending, sc);
    return;
  }

  let pdb;
  try {
    pdb = await (await fetch(api.structureUrl(sc.id))).text();
  } catch {
    fallback(pending, sc);
    return;
  }

  try {
    const viewer = lib.createViewer(host, { backgroundColor: '#060c0a' });
    viewer.addModel(pdb, 'pdb');
    // Space-filling, so it reads as a molecule at a glance rather than as a
    // diagram. Greys for the body, accent for the residues we would change.
    viewer.setStyle({}, { sphere: { color: '#8e9a96', scale: 0.92 } });
    // Green marks the triad and the positions the CURRENT shortlist proposes
    // changing. Both come from data: the triad from the scaffold record, the
    // positions from the design the server just returned. Picking residues by
    // eye to make the picture look better would put invented numbers on the
    // homepage, which is the one thing the mockups were rejected for.
    const triad = Object.values(sc.catalytic_triad || {});
    viewer.setStyle({ resi: triad }, { sphere: { color: '#4fbf90', scale: 1.05 } });
    const proposed = designPositions().filter((r) => !triad.includes(r));
    if (proposed.length) {
      viewer.setStyle({ resi: proposed }, { sphere: { color: '#2f8f68', scale: 0.98 } });
    }
    viewer.zoomTo();
    viewer.zoom(1.35);
    viewer.rotate(18, 'y');
    viewer.render();
    if (callout) host.appendChild(callout);
  } catch {
    fallback(pending, sc);
  }
}

/** Positions the current shortlist proposes mutating. Real, or empty. */
function designPositions() {
  const d = store.get().design;
  if (!d) return [];
  const out = new Set();
  for (const v of d.variants.slice(0, 12)) {
    for (const m of v.mutations) {
      const hit = /^[A-Z](\d+)[A-Z]$/.exec(m);
      if (hit) out.add(Number(hit[1]));
    }
  }
  return [...out];
}

function loadViewer() {
  if (window.$3Dmol) return Promise.resolve(window.$3Dmol);
  return new Promise((resolve, reject) => {
    const tag = document.createElement('script');
    tag.src = 'vendor/3Dmol-min.js';
    tag.onload = () => resolve(window.$3Dmol);
    tag.onerror = () => reject(new Error('3Dmol did not load'));
    document.head.appendChild(tag);
  });
}

/** WebGL can be refused outright by a projector's display driver. Say so. */
function fallback(pending, sc) {
  const host = document.getElementById('hero-render');
  if (!host) return;
  pending = h('div', { class: 'pending' });
  host.replaceChildren(pending);
  pending.replaceChildren(
    h('div', {},
      h('div', { style: { fontSize: '13px', marginBottom: '6px' } },
        `${sc.pdb_id} chain ${sc.chain}`),
      h('div', {},
        'WebGL is unavailable on this display, so the structure cannot be ',
        'rendered here. Every annotation it carries is on the sequence track ',
        'in the Results view.')));
}

export default { render };
