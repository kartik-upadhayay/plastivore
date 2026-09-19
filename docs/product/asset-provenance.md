# ASSET PROVENANCE

**Every file under `web/` that is not code is listed here with where it came
from.** `tests/test_frontend_contract.py` fails if a raster image appears in
`web/` and is not in the table below, so this ledger cannot quietly go stale.

The rule from `handout.md` §8 is *"we ship nothing we do not own"*. The textile
photography in the mockups was of unknown origin and possibly scraped, which is
why none of it is here.

---

## Imagery

| File | Origin | Where it appears |
|---|---|---|
| `web/assets/feedstock-shred.webp` | **Generated**, from a prompt written for this project. Not a photograph of any real waste stream. | Homepage hero |
| `web/assets/fibre-macro.webp` | **Generated**, same. | The framing card on the feedstock screen, and the About column |
| `web/assets/logo-mark.svg` | **Drawn by hand as SVG**, from Kartik's logo artwork (Image C). | Sidebar, top nav, favicon |

**Both images are captioned `illustrative` on the page**, and the About screen
carries a line saying the imagery is generated rather than photographed. They
are decoration, not evidence: nothing on any screen depends on them, and no
claim is made about what they depict.

### Why generated rather than photographed

A stock photograph would need a licence we have not bought, and the mockups'
own imagery has no traceable source. A generated image of *material* invents
nothing that the project asserts: the substrate really is dyed, blended,
shredded polyester, and the picture is doing the job a picture does.

### Why the protein is NOT generated

The molecular render on the homepage and the viewers on the results and variant
screens are drawn from **6EQE's deposited coordinates**, served by this app's
own `/api/scaffolds/{id}/structure` and hashed in the scaffold record.

A generated "protein" would be a fabricated fold. Anyone who reads structures
can tell, and the whole argument of this project is that its numbers are real —
so the picture of the molecule has to be real too. This is the same rule as
`12.4x enrichment`: a plausible-looking invention is worse than nothing.

---

## Fonts

All three faces are **self-hosted** under `web/vendor/fonts/`, with their
licences beside them. No web-font fetch, because the shipping path runs with
the wifi off.

| Family | Licence | Role |
|---|---|---|
| Source Serif 4 | OFL-1.1 | headings |
| IBM Plex Sans | OFL-1.1 | interface |
| IBM Plex Mono | OFL-1.1 | sequences, hashes, identifiers |

## Vendored code

| File | Licence |
|---|---|
| `web/vendor/3Dmol-min.js` | BSD-3-Clause |

`web/vendor/MANIFEST.json` records the exact version, source URL and sha256 of
every vendored file. `web/vendor/LICENSES.md` carries the licence texts.

---

## Structures and data

| File | Origin |
|---|---|
| `data/structures/6eqe.pdb` | RCSB PDB, deposited coordinates. sha256 recorded in the scaffold record and served with the file as `X-Plastivore-Structure-Sha256`. |
| `data/benchmark/known_variants.v1.jsonl` | Assembled from published literature, every entry carrying its citation. Frozen before any scoring code existed; see `docs/science/benchmark-protocol.md`. |
