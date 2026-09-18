// Variant detail — Image A, screen 4.
//
// Every number on this screen is computed. The mockup's `Predicted activity
// 8.4`, `Stability ddG +1.2 kcal/mol`, `Est. CO2e 1,420` and `Run #0047` are
// invented, and the two most dangerous are the force-field units and the point
// estimate of CO2e: ours is not a force field, and a single CO2e number is a
// range collapsed.
//
// The footer line from the mockup is KEPT verbatim, because it is the one
// piece of its content that is true.

import { h, fill, copyButton } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api from '../api.js';

const TABS = ['Overview', 'Structure', 'Mutations', 'Performance', 'Carbon impact'];
let tab = 'Overview';
let viewerMounted = null;

export function setTab(name) { tab = name; render(); }

export function render() {
  const st = store.get();
  const v = selected(st);

  if (!v) {
    fill('variant-body',
      h('p', { class: 'small faint' },
        st.designLocked
          ? 'The design path is locked until the gate passes.'
          : 'No variant is selected. Pick one from the results table or the design space.'));
    return;
  }

  const sc = st.scaffold;
  const d = st.design;
  const esm = v.objectives.find((o) => o.name === 'intrinsic_likelihood') || {};
  const fit = v.objectives.find((o) => o.name === 'feedstock_fit') || {};
  const front1 = v.pareto_rank === 1;

  fill('variant-body',
    h('div', { class: 'variant-head' },
      h('h1', {}, v.variant_id),
      h('span', { class: `chip ${front1 ? 'pass' : 'grey'}` },
        front1 ? 'non-dominated' : `front ${v.pareto_rank}`),
      v.is_knee ? h('span', { class: 'chip amberq' }, 'knee') : null),
    h('p', { class: 'variant-sub' },
      `Engineered ${sc ? sc.display_name : 'PET hydrolase'} variant · `,
      h('span', { class: 'mono' }, fmt.mutations(v.mutations))),

    h('div', { class: 'tabs' }, TABS.map((t) => h('button', {
      class: t === tab ? 'on' : '', onclick: () => setTab(t),
    }, t))),

    tab === 'Overview' ? overview(v, sc, esm, fit) : null,
    tab === 'Structure' ? structure(v, sc) : null,
    tab === 'Mutations' ? mutations(v, sc) : null,
    tab === 'Performance' ? performance(v, esm, fit, d) : null,
    tab === 'Carbon impact' ? carbon(v, d) : null,

    footer(st, d));

  if (tab === 'Overview' || tab === 'Structure') mountViewer(sc, v);
}

function selected(st) {
  if (!st.design || !st.selectedVariantId) return null;
  return st.design.variants.find((x) => x.variant_id === st.selectedVariantId) || null;
}

// --------------------------------------------------------------------------

function overview(v, sc, esm, fit) {
  return h('div', { class: 'variant-grid' },
    h('div', {},
      h('div', { class: 'viewer3d', id: 'variant-viewer' },
        h('div', { class: 'fallback' }, 'loading the structure…')),
      h('div', { class: 'legend' },
        dot('var(--amber)', 'mutation sites'),
        dot('var(--accent)', 'catalytic triad'),
        dot('#bcd9d0', 'protein backbone'))),

    h('div', {},
      h('h3', {}, 'Key metrics'),
      h('table', {},
        h('tbody', {},
          metric('Intrinsic likelihood', fmt.score(esm.raw),
            'ESM-2 masked-marginal Δ log-likelihood, summed over the substitutions'),
          metric('Percentile among candidates', fmt.num(esm.percentile, 1),
            `of ${fmt.count((store.get().design || {}).n_candidates)} ranked candidates`),
          metric('Feedstock fit', fmt.num(fit.raw, 4),
            'dimensionless; most coefficients are assumptions'),
          metric('Stability proxy', 'see caveat',
            'ProteinMPNN designability, arbitrary units — NOT a free energy'),
          metric('Min Cα–Cα to the triad', fmt.angstrom(v.min_triad_distance_A)),
          metric('Burial', fmt.num(v.burial, 2), '0 = fully exposed, 1 = fully buried'),
          metric('Active-site zone', v.active_site_zone.replace('_', ' ')),
          metric('CO₂e avoided', fmt.interval(v.co2e_per_tonne),
            'modelled interval, not a point estimate'))),
      v.warnings && v.warnings.length
        ? h('div', { class: 'warn', style: { marginTop: '12px' } },
          v.warnings.map((w) => h('p', { class: 'tight' }, w)))
        : null),

    h('div', {},
      h('h3', {}, 'Mutation map'),
      h('div', { class: 'mutmap' }, v.mutations.map((m) => h('div', { class: 'mutchip' },
        m,
        h('span', { class: 'zone' }, zoneOf(m, sc))))),
      h('p', { class: 'small faint', style: { marginTop: '10px' } },
        'Author numbering, parsed from ',
        sc ? `${sc.pdb_id} chain ${sc.chain}` : 'the structure',
        ' — never inferred by aligning to a UniProt record.')));
}

function dot(colour, label) {
  return h('span', {}, h('i', { style: { background: colour } }), label);
}

function metric(k, v, note) {
  return h('tr', {},
    h('td', {}, k, note ? h('span', { class: 'sub' }, note) : null),
    h('td', { class: 'n mono' }, v));
}

const AA3 = {
  A: 'Ala',
  R: 'Arg',
  N: 'Asn',
  D: 'Asp',
  C: 'Cys',
  Q: 'Gln',
  E: 'Glu',
  G: 'Gly',
  H: 'His',
  I: 'Ile',
  L: 'Leu',
  K: 'Lys',
  M: 'Met',
  F: 'Phe',
  P: 'Pro',
  S: 'Ser',
  T: 'Thr',
  W: 'Trp',
  Y: 'Tyr',
  V: 'Val',
};

function zoneOf(mutation, sc) {
  const hit = /^([A-Z])(\d+)([A-Z])$/.exec(mutation);
  if (!hit) return '';
  const pos = Number(hit[2]);
  if (sc && Object.values(sc.catalytic_triad || {}).includes(pos)) {
    return 'CATALYTIC — should have been vetoed';
  }
  return `${AA3[hit[1]] || hit[1]} → ${AA3[hit[3]] || hit[3]}`;
}

// --------------------------------------------------------------------------

function structure(v, sc) {
  return h('div', {},
    h('div', { class: 'viewer3d', id: 'variant-viewer' },
      h('div', { class: 'fallback' }, 'loading the structure…')),
    h('div', { class: 'legend' },
      dot('var(--amber)', 'mutation sites'),
      dot('var(--accent)', 'catalytic triad'),
      dot('#bcd9d0', 'protein backbone')),
    sequenceBlock(v, sc));
}

function sequenceBlock(v, sc) {
  if (!sc) return null;
  const seq = sc.esm_sequence;
  const start = sc.esm_span[0];
  const muts = new Map();
  for (const m of v.mutations) {
    const hit = /^([A-Z])(\d+)([A-Z])$/.exec(m);
    if (hit) muts.set(Number(hit[2]), hit[3]);
  }
  const triad = new Set(Object.values(sc.catalytic_triad || {}));

  const out = [];
  let plain = '';
  const flushPlain = () => { if (plain) { out.push(plain); plain = ''; } };
  let mutated = '';
  for (let i = 0; i < seq.length; i++) {
    const pos = start + i;
    const aa = muts.has(pos) ? muts.get(pos) : seq[i];
    mutated += aa;
    if (muts.has(pos)) {
      flushPlain();
      out.push(h('span', { class: 'mut', title: `${seq[i]}${pos}${aa}` }, aa));
    } else if (triad.has(pos)) {
      flushPlain();
      out.push(h('span', { class: 'triad', title: `catalytic ${aa}${pos}` }, aa));
    } else {
      plain += aa;
    }
  }
  flushPlain();

  const fasta = `>${v.variant_id} ${v.mutations.join('/')} | ${sc.pdb_id} chain ${sc.chain} | positions ${start}-${sc.esm_span[1]}\n`
    + (mutated.match(/.{1,60}/g) || []).join('\n');

  return h('div', { style: { marginTop: '22px' } },
    h('div', { class: 'seqhead' },
      h('span', { class: 't' }, 'Amino-acid sequence'),
      h('span', { class: 'small faint' },
        `${fmt.count(seq.length)} residues, author ${start}–${sc.esm_span[1]}`),
      h('span', { class: 'sp' }),
      copyButton(() => fasta, 'copy FASTA')),
    h('p', { class: 'seqblock' }, out),
    h('p', { class: 'small faint' },
      'Substitutions in accent, the catalytic triad in amber. This is the ',
      'sequence a synthesis order would carry — it is a hypothesis, not a ',
      'validated construct.'));
}

// --------------------------------------------------------------------------

function mutations(v, sc) {
  return h('div', {},
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'substitution'), h('th', {}, 'wild type'),
        h('th', {}, 'variant'), h('th', { class: 'n' }, 'position'),
        h('th', {}, 'note'))),
      h('tbody', {}, v.mutations.map((m) => {
        const hit = /^([A-Z])(\d+)([A-Z])$/.exec(m) || [];
        const pos = Number(hit[2]);
        const triad = sc && Object.values(sc.catalytic_triad || {}).includes(pos);
        return h('tr', {},
          h('td', { class: 'mono' }, m),
          h('td', { class: 'mono' }, hit[1] || '—'),
          h('td', { class: 'mono' }, hit[3] || '—'),
          h('td', { class: 'n' }, fmt.count(pos)),
          h('td', { class: 'small' }, triad
            ? h('b', { style: { color: 'var(--fail)' } }, 'catalytic residue')
            : 'surface or second shell'));
      }))),
    h('div', { class: 'warn', style: { marginTop: '14px' } },
      h('b', {}, 'Combination scores assume the single-mutant effects add. '),
      'Epistasis is real — the LCC-ICCG D238C–S283C disulfide is a ',
      'counterexample in our own benchmark — so this is a first-order ',
      'approximation, not a prediction of the combination’s behaviour.'),
    sequenceBlock(v, sc));
}

// --------------------------------------------------------------------------

function performance(v, esm, fit, d) {
  return h('div', {},
    h('h3', {}, 'Objectives, with what each one does not mean'),
    h('table', {},
      h('thead', {}, h('tr', {},
        h('th', {}, 'objective'), h('th', { class: 'n' }, 'value'),
        h('th', {}, 'what it is not'))),
      h('tbody', {},
        h('tr', {},
          h('td', {}, 'intrinsic likelihood',
            h('span', { class: 'sub' }, 'ESM-2 650M masked marginal')),
          h('td', { class: 'n mono' }, fmt.score(esm.raw)),
          h('td', { class: 'small' }, esm.caveat)),
        h('tr', {},
          h('td', {}, 'feedstock fit',
            h('span', { class: 'sub' }, 'conditioned on the current spec')),
          h('td', { class: 'n mono' }, fmt.num(fit.raw, 4)),
          h('td', { class: 'small' }, fit.caveat)))),
    h('div', { class: 'bad', style: { marginTop: '16px' } },
      h('b', {}, 'There is no stability number on this screen, deliberately. '),
      'The stability proxy makes exactly one quantitative claim — that it ',
      'tracks thermostability — and the benchmark does not support it: sign ',
      'agreement on that axis is at the chance level. The ranking works; the ',
      'stability estimate does not, yet.'),
    d ? h('div', { class: 'caveats' },
      h('h3', {}, `What this is not (${d.caveats.length})`),
      h('ol', {}, d.caveats.map((c, i) => h('li', { class: i === 0 ? 'first' : '' }, c))))
      : null);
}

function carbon(v, d) {
  return h('div', {},
    h('div', { class: 'warn' },
      h('b', {}, 'Scenario model conditioned on the shortlist. Modelled, not '
        + 'measured. No wet-lab validation.')),
    h('div', { class: 'bigrow' },
      h('div', { class: 'cell' },
        h('span', { class: 'v' }, fmt.interval(v.co2e_per_tonne, { withUnit: false })),
        h('span', { class: 'u' }, 'kg CO₂e avoided per tonne'),
        h('span', { class: 'n' }, `Monte Carlo p05–p95 ${fmt.band(v.co2e_per_tonne)}`)),
      h('div', { class: 'cell' },
        h('span', { class: 'v' }, fmt.interval(v.co2e_annual, { withUnit: false })),
        h('span', { class: 'u' }, 't CO₂e avoided per year'),
        h('span', { class: 'n' },
          `at ${fmt.count(d ? d.feedstock.throughput_t_per_yr : 0)} t/yr line throughput`)),
      h('div', { class: 'cell' },
        h('span', { class: 'v' }, fmt.num(
          v.objectives.find((o) => o.name === 'feedstock_fit').raw, 4)),
        h('span', { class: 'u' }, 'modelled recoverable mass fraction'),
        h('span', { class: 'n' }, 'the load-bearing assumption of the model'))),
    h('p', { class: 'small faint' },
      'Reported as an interval because the underlying parameters are published ',
      'as ranges. Collapsing one to a single number invents precision that no ',
      'source supports — which is why ',
      h('a', { href: '#impact' }, 'the impact panel'),
      ' shows where the width comes from.'));
}

// --------------------------------------------------------------------------

function footer(st, d) {
  const hz = st.health || {};
  const b = st.benchmark || {};
  return h('div', { class: 'footnote' },
    h('span', {}, h('b', {}, 'Computational predictions only. Not experimentally validated.')),
    h('span', { class: 'r' },
      `ESM-2 650M + ProteinMPNN v_48_020 · benchmark ${fmt.sha(b.sha256, 12)} `
      + `· ${fmt.count(b.entry_count)} entries · Layer B `
      + `${d ? fmt.ms(d.layer_b_ms) : '—'} · v${hz.app_version || '?'}`));
}

// --------------------------------------------------------------------------

async function mountViewer(sc, v) {
  const host = document.getElementById('variant-viewer');
  if (!host || !sc) return;
  // A host inside a hidden view is 0x0, and 3Dmol will happily create a
  // zero-size canvas and then never redraw. Do not record the mount in that
  // case, or the viewer stays blank for the rest of the session.
  if (!host.clientWidth || !host.clientHeight) return;
  const key = `${sc.id}:${v.variant_id}:${tab}`;
  if (viewerMounted === key) return;
  viewerMounted = key;

  let lib;
  try {
    lib = window.$3Dmol || await new Promise((res, rej) => {
      const t = document.createElement('script');
      t.src = 'vendor/3Dmol-min.js';
      t.onload = () => res(window.$3Dmol);
      t.onerror = () => rej(new Error('no 3Dmol'));
      document.head.appendChild(t);
    });
  } catch {
    host.replaceChildren(h('div', { class: 'fallback' },
      'The 3D viewer could not load. The sequence track in Results carries the '
      + 'same annotations.'));
    return;
  }

  let pdb;
  try {
    pdb = await (await fetch(api.structureUrl(sc.id))).text();
  } catch {
    host.replaceChildren(h('div', { class: 'fallback' }, 'The structure file could not be fetched.'));
    return;
  }

  const marked = v.mutations.map((m) => {
    const hit = /^[A-Z](\d+)[A-Z]$/.exec(m);
    return hit ? Number(hit[1]) : null;
  }).filter(Boolean);

  try {
    host.replaceChildren();
    const viewer = lib.createViewer(host, { backgroundColor: '#fbfcfc' });
    viewer.addModel(pdb, 'pdb');
    viewer.setStyle({}, { cartoon: { color: '#bcd9d0', opacity: 0.95 } });
    const triad = Object.values(sc.catalytic_triad || {});
    viewer.setStyle({ resi: triad },
      { cartoon: { color: '#0d5c4a' }, stick: { colorscheme: 'greenCarbon', radius: 0.22 } });
    if (marked.length) {
      viewer.setStyle({ resi: marked },
        { cartoon: { color: '#8a5a12' }, sphere: { color: '#8a5a12', radius: 1.6 } });
    }
    viewer.zoomTo();
    viewer.render();
  } catch {
    host.replaceChildren(h('div', { class: 'fallback' },
      'WebGL is unavailable on this display, so the viewer cannot render. Every '
      + 'annotation it would show is on the sequence track in Results.'));
  }
}

export default { render, setTab };
