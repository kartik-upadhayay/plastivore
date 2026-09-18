# ENVIRONMENT — VERIFIED WORKING, REUSE EXACTLY

Everything here was confirmed by running it on this machine. Treat it as
measurement, not recommendation.

**Do not rebuild `.venv`.** It works. Rebuilding it risks landing on a torch
wheel that cannot address this GPU, and the failure mode looks like a driver
problem when it is not.

---

## Machine

| | |
|---|---|
| OS | Windows 11 Home Single Language |
| GPU | **RTX 5050 Laptop GPU, 8 GiB VRAM, 100 W TGP, sm_120 Blackwell** |
| System Python | **3.14.0** (no conda) |
| Package manager | **uv 0.12.8** |
| Node | v25.1.0, npm 11.19.0 |
| git | 2.52.0 |
| Shell | PowerShell is primary; a bash tool is also available |

**PowerPoint Office16** is present at
`C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE`.

**Not installed: PyMOL, ChimeraX, Blender.** Nothing in the shipping path
depends on any of them. ChimeraX would be needed only for ray-traced hero
renders and for producing a `.glb`; that is an optional extra, not a dependency.

---

## The virtual environment

`.venv` is uv-managed and **has no pip inside it**. Install into it from
outside:

```
uv pip install --python .venv/Scripts/python.exe <packages>
```

How it was built, for the record only:

```
uv venv --python 3.14 .venv
uv pip install --python .venv/Scripts/python.exe \
  --index-url https://download.pytorch.org/whl/cu130 torch
uv pip install --python .venv/Scripts/python.exe numpy transformers
```

Contents: **torch 2.14.0+cu130**, **transformers 5.17.0**, numpy 2.5.3,
huggingface_hub 1.31.0, safetensors, tokenizers, typer, rich, httpx, anyio,
h11, jinja2, tqdm, pyyaml.

**No web framework, deliberately.** The HTTP layer is
`http.server.ThreadingHTTPServer` from the standard library. See
`DECISIONS.md` for why that is a choice rather than a limitation.

### The CUDA index is not negotiable

**cu130 / torch 2.14.0 is the only CUDA index with a cp314 win_amd64 wheel.**

- cu128 tops out at 2.11.0 for cp314
- cu129 only has 2.9.0

Installing from the wrong index yields:

```
no kernel image is available for execution on the device
```

which **looks like a driver problem and is not**. It means the wheel has no
sm_120 kernels. The fix is the index URL, never the driver.

---

## Model weights

**ESM-2 650M** (`facebook/esm2_t33_650M_UR50D`) is cached at:

```
C:\Users\karti\.cache\huggingface\hub\models--facebook--esm2_t33_650M_UR50D
```

Loads from that cache with `HF_HUB_OFFLINE=1` and `local_files_only=True`,
651M params.

**CORRECTED 2026-09-18 (D-025).** This previously said **2.6 s** and "cold
start is a non-issue". Measured on this machine:

| | |
|---|---|
| cold, first load after boot | **21.5 s** |
| warm disk, separate processes | **7.6 - 8.6 s** |

**Cold start is therefore NOT a non-issue.** The server must load the model at
startup rather than on the first request, or the first judge interaction pays
20 seconds with no explanation. `serve.py` warms it before it starts listening,
and `scripts/preflight.py` does the same.

`models/esm.py` must raise `ModelWeightsMissing` naming this path rather than
silently reaching the network.

**ProteinMPNN weights** are vendored in the repository at
`ProteinMPNN/vanilla_model_weights/`, `soluble_model_weights/` and
`ca_model_weights/`. The checkpoint used for scoring is
`vanilla_model_weights/v_48_020.pt`.

**Venue wifi is not a dependency.** Nothing in the shipping path touches the
network. `scripts/preflight.py` asserts this.

---

## Gotchas already paid for — do not re-pay

### ProteinMPNN has a Windows path bug

`protein_mpnn_run.py` resolves weights with `file_path.rfind("/")`, which
returns minus one on Windows. `parse_PDB` has the same bug family via
`biounit.rfind("/")` — pass `Path.as_posix()` if you must call it with a path.

**Running in-process avoids the runner entirely.** That is what we do.

### StructureDatasetPDB silently discards the protein

`StructureDatasetPDB` defaults to `max_length=100`. A 265-residue protein is
**silently discarded**, leaving an empty dataset that presents to the caller as
"no structure found".

Pass `max_length=20000` **and assert `len(dataset) == 1`.**

### augment_eps must be zero

`augment_eps` defaults to `0.05`, which adds Gaussian noise to coordinates.
Left at the default, results are non-deterministic and **the cache lies** —
which destroys the recompute proof, the single most persuasive thing in the
demo. Set it to `0.0`.

### k_neighbors comes from the checkpoint

`k_neighbors = checkpoint['num_edges']` (= 48 for `v_48_020`). **Never
hardcode it** — it silently differs between checkpoints.

### tied_featurize returns 20 values, and residue_idx is at index 12

**CORRECTED 2026-09-18 (D-025).** This previously read "index 11 of the
tail", which is **wrong** and was found by running the code.

The return order is:

```
0 X_out   1 S   2 mask   3 lengths   4 chain_M   5 chain_encoding_all
6 letter_list_list          7 visible_list_list
8 masked_list_list          9 masked_chain_length_list_list
10 chain_M_pos             11 omit_AA_mask
12 residue_idx   <-- THIS ONE      13 dihedral_mask
14 tied_pos_list_of_lists_list ... 19 tied_beta
```

So `residue_idx` is **absolute index 12**, i.e. `rest[6]` after unpacking the
first six. `rest[11]` is `pssm_log_odds_all`, and passing that in raises
`RuntimeError: Index tensor must have the same number of dimensions as input
tensor` deep inside `gather_edges` -- far from the actual mistake, and it does
not mention residue_idx at all.

**Unpack by absolute index and assert**, which is what `models/mpnn.py` does:
it checks the arity is 20 and that `residue_idx` has the same leading shape as
`S`. Counting tail offsets is what went wrong.

### Literature numbering is PDB author numbering, not UniProt

6EQE chain A runs **29-293**, with the catalytic triad at **S160 / D206 /
H237**. Parse residue numbers from the PDB directly.

**Do not align to the UniProt record.** 6EQE carries a C-terminal LEH tag
remnant, so it is not a contiguous window of the UniProt sequence, and a naive
alignment silently yields **10.6% identity** and plausible-looking garbage.

**Assert on mismatch and name every disagreeing position.** For 6EQE
specifically: author and UniProt numbering coincide, `author_offset = 0`,
coverage `(29, 290)`, excluded `(291, 292, 293)` = the LEH tag remnant.
**Do not generalise from this — build and assert the map per scaffold.**

### The permission classifier blocks freshly cloned third-party code

The auto-mode permission classifier will block running newly cloned
third-party code. Expect it and ask, rather than working around it.

---

## The working in-process ProteinMPNN call site

This exact code has been run and produces output bit-identical to the CLI.

```python
sys.path.insert(0, 'ProteinMPNN')
from protein_mpnn_utils import (
    ProteinMPNN, parse_PDB, tied_featurize, StructureDatasetPDB)

ckpt = torch.load('ProteinMPNN/vanilla_model_weights/v_48_020.pt',
                  map_location=dev, weights_only=False)
model = ProteinMPNN(ca_only=False, num_letters=21,
                    node_features=128, edge_features=128, hidden_dim=128,
                    num_encoder_layers=3, num_decoder_layers=3,
                    augment_eps=0.0, k_neighbors=ckpt['num_edges'])
model.load_state_dict(ckpt['model_state_dict'])
model.to(dev).eval()

pdb = parse_PDB('6eqe.pdb', ca_only=False)
ds = StructureDatasetPDB(pdb, truncate=None, max_length=20000)
X, S, mask, lengths, chain_M, chain_encoding_all, *_rest = tied_featurize(
    [ds[0]], dev, {pdb[0]['name']: (['A'], [])},
    None, None, None, None, None, ca_only=False)
# tied_featurize returns 20 values. residue_idx is ABSOLUTE INDEX 12,
# i.e. _rest[6] here -- NOT _rest[11], which is pssm_log_odds_all.
# Corrected in D-025; models/mpnn.py unpacks by absolute index and
# asserts the arity and shape rather than counting tail offsets.
residue_idx = _rest[6]
log_p = model.unconditional_probs(X, mask, residue_idx, chain_encoding_all)
# -> [1, L, 21]
```

The reference output it must reproduce is the fixture at
`tests/fixtures/mpnn/6eqe_unconditional.npz`, with keys `log_p` (1, 265, 21),
`S` (265,), `mask`, `design_mask`. `tests/test_mpnn_parity.py` enforces this
permanently.

---

## Power

The laptop must be **on mains with the Windows power plan pinned to High
Performance** for every rehearsal and for the demo. A 100 W TGP laptop GPU
throttles hard on battery, and the 7.1 s scan becomes roughly 40 s. This is a
demo-killer that looks like a software problem.
