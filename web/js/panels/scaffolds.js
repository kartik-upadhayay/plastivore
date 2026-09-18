// The scaffold library.
//
// The numbering note is the point of this panel. Author numbering is parsed
// from the structure and never inferred by aligning to a UniProt record, so
// the residue this app calls S160 is the residue the PDB file calls S160.

import { h, fill, kv, copyButton } from '../dom.js';
import fmt from '../fmt.js';
import * as store from '../store.js';
import api from '../api.js';

export function render() {
  const st = store.get();
  const s = st.scaffold;
  const after = document.getElementById('scaffolds-after');

  if (!s) {
    after.textContent = '';
    fill('scaffolds-body', h('p', { class: 'small faint' }, 'Not loaded.'));
    return;
  }
  after.textContent = `${fmt.count(st.scaffolds.length)} in the library`;

  // Sequence order, not dictionary order: a serine hydrolase triad written
  // D206 - H237 - S160 reads like a mistake to anyone who knows one.
  const triad = Object.entries(s.catalytic_triad || {})
    .sort((a, b) => a[1] - b[1])
    .map(([aa, n]) => `${aa}${n}`).join(' · ');

  fill('scaffolds-body',
    st.scaffolds.length > 1
      ? h('div', { class: 'btnrow', style: { marginTop: 0 } },
        st.scaffolds.map((x) => h('button', {
          class: `small ${x.id === s.id ? 'primary' : 'ghost'}`,
          onclick: () => choose(x.id),
        }, x.display_name)))
      : null,

    h('div', { class: 'cols c-1-1' },
      h('div', {},
        h('h3', {}, s.display_name),
        kv([
          ['organism', h('i', {}, s.organism)],
          ['structure', `${s.pdb_id} chain ${s.chain}`],
          ['catalytic triad', h('b', { class: 'mono' }, triad)],
          ['coverage', `author ${fmt.count(s.coverage[0])}–${fmt.count(s.coverage[1])}`],
          ['ESM sequence', `${fmt.count(s.esm_sequence.length)} residues, span ${s.esm_span[0]}–${s.esm_span[1]}`],
          ['T optimum', s.topt_c ? `${fmt.num(s.topt_c, 0)} °C` : '—'],
          ['Tm', s.tm_c ? `${fmt.num(s.tm_c, 0)} °C` : '—'],
          ['oxyanion hole', (s.oxyanion_hole || []).length
            ? s.oxyanion_hole.join(', ')
            : h('span', { class: 'faint' }, 'deliberately not annotated')],
        ]),
        h('p', { class: 'small faint' },
          'The oxyanion hole is left empty rather than filled from memory. ',
          'The veto code for it exists and fires when the annotation is ',
          'supplied; an invented annotation would protect nothing and claim ',
          'that it did.')),

      h('div', {},
        h('h3', {}, 'Numbering authority'),
        h('div', { class: 'note' }, s.uniprot_note),
        kv([
          ['UniProt (citation only)', s.uniprot],
          ['author offset', String(s.author_offset)],
          ['excluded author numbers', (s.excluded_author_nums || []).length
            ? s.excluded_author_nums.join(', ') : 'none'],
          ['internal gaps', (s.internal_gaps || []).length
            ? s.internal_gaps.map((g) => g.join('–')).join(', ') : 'none'],
        ]),
        h('h3', {}, 'Structure sha256'),
        h('p', { class: 'mono code' }, s.pdb_sha256),
        h('div', { class: 'btnrow' },
          copyButton(() => s.pdb_sha256, 'copy'),
          h('a', { class: 'small', href: api.structureUrl(s.id) }, 'download the PDB')))),

    s.provenance && s.provenance.length
      ? h('div', {},
        h('h3', {}, 'Provenance'),
        h('ul', { class: 'small' }, s.provenance.map((p) => h('li', {}, p))))
      : null,

    s.notes ? h('div', {}, h('h3', {}, 'Notes'), h('p', { class: 'small' }, s.notes)) : null);
}

async function choose(id) {
  try {
    const s = await api.scaffold(id);
    store.set({ scaffold: s });
  } catch (err) {
    store.set({ error: err.message });
  }
  render();
}

export default { render };
