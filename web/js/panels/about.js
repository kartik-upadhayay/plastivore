// About — Image A, screen 7.
//
// The photograph at right is a GENERATED image of textile fibre, captioned as
// such, with the provenance ledger named on the card. The mockup's own
// photography had no traceable source; this is the version we own.
// See docs/product/asset-provenance.md.

import { h, fill } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';

const POINTS = [
  ['Open science',
   'Built on public data and published methods. Every model, structure and '
   + 'benchmark entry carries its citation, and the residue numbering is '
   + 'parsed from the deposited structure rather than inferred.'],
  ['Real-world focus',
   'Designed for textile waste as it actually arrives — dyed, crystalline, '
   + 'cotton-blended — not for the clean bottle flake that today’s best '
   + 'engineered hydrolases were validated on.'],
  ['Validated before it predicts',
   'The scoring must beat a position-matched random baseline on mutations '
   + 'other people published and measured. Until it does, the design endpoint '
   + 'returns 409. That is enforced in the API, not in this interface.'],
  ['Honest about what it is not',
   'Every result carries the caveats the server emitted with it, including one '
   + 'that says the stability proxy does not support its own claim. This is a '
   + 'prioritised hypothesis list, not a wet-lab result.'],
];

export function render() {
  const st = store.get();
  const hz = st.health || {};
  const b = st.benchmark || {};

  fill('about-body',
    h('div', { class: 'aboutgrid' },
      h('div', {},
        h('h1', {}, 'A different materials future.'),
        h('p', { class: 'lede' },
          'PLASTIVORE is a research prototype. It applies protein language '
          + 'models to accelerate enzyme discovery for textile waste — a step '
          + 'towards a circular, low-carbon industry, not a finished product.'),
        h('div', { class: 'aboutlist' }, POINTS.map(([t, p]) =>
          h('div', { class: 'item' },
            icon(),
            h('div', {}, h('h4', {}, t), h('p', {}, p))))),

        h('h3', {}, 'What is running right now'),
        h('table', {},
          h('tbody', {},
            row('Stack', 'ESM-2 650M + ProteinMPNN v_48_020'),
            row('Scaffold', st.scaffold
              ? `${st.scaffold.display_name} · ${st.scaffold.pdb_id} chain ${st.scaffold.chain}`
              : '—'),
            row('Benchmark', `${fmt.count(b.entry_count)} entries · `
              + `sha256 ${fmt.sha(b.sha256, 16)}`),
            row('Device', hz.device ? (hz.device.chosen || {}).device_name || '—' : '—'),
            row('Network', hz.offline_enforced
              ? 'offline enforced — nothing on the shipping path reaches the network'
              : 'NOT enforced'),
            row('Version', `v${hz.app_version || '?'} · schema ${hz.schema_version || '?'}`))),

        h('p', { class: 'small faint' },
          'Built by Kartik · Team Argus · solo developer.')),

      h('div', { class: 'photocard', style: { minHeight: '340px' } },
        h('div', { class: 'big' }, 'Different materials.', h('br'), 'A cleaner tomorrow.'),
        h('div', { class: 'sm' },
          'Enzymatic depolymerisation is the only known route that returns '
          + 'mixed textile polyester to virgin-grade monomer. The route is '
          + 'real. The blocker is the catalyst.'),
        h('div', { class: 'credit' },
          'Imagery on this site is generated, not photographed · '
          + 'see docs/product/asset-provenance.md'))));
}

function row(k, v) {
  return h('tr', {}, h('td', {}, k), h('td', { class: 'mono small' }, v));
}

/** A hairline square. Line icons or none - never emoji. */
function icon() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('width', '16');
  svg.setAttribute('height', '16');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.style.marginTop = '3px';
  const r = document.createElementNS(ns, 'rect');
  r.setAttribute('x', '1.5'); r.setAttribute('y', '1.5');
  r.setAttribute('width', '13'); r.setAttribute('height', '13');
  r.setAttribute('fill', 'none');
  r.setAttribute('stroke', '#0d5c4a');
  r.setAttribute('stroke-width', '1.2');
  const l = document.createElementNS(ns, 'path');
  l.setAttribute('d', 'M4.5 8.2 L7 10.7 L11.5 5.5');
  l.setAttribute('fill', 'none');
  l.setAttribute('stroke', '#0d5c4a');
  l.setAttribute('stroke-width', '1.4');
  svg.append(r, l);
  return svg;
}

export default { render };
