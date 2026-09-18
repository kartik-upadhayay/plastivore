"""
PLASTIVORE dry run, part 2 -- structure-conditioned scoring with ProteinMPNN.

Reads the unconditional per-position log-probabilities ProteinMPNN computed from
the IsPETase crystal structure (PDB 6EQE), aligns PDB numbering to the UniProt
sequence, and ranks all single mutants the same way the ESM-2 pass did.

Purpose: test whether structure conditioning recovers S121E, the FAST-PETase
substitution that sequence likelihood alone ranked poorly. S121E was originally
found by a structure-based method, so this is the ablation from Section 04 of
the concept note, in miniature.
"""

import numpy as np

MPNN_ALPHABET = "ACDEFGHIKLMNPQRSTVWYX"

THREE2ONE = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C", "GLN": "Q",
    "GLU": "E", "GLY": "G", "HIS": "H", "ILE": "I", "LEU": "L", "LYS": "K",
    "MET": "M", "PHE": "F", "PRO": "P", "SER": "S", "THR": "T", "TRP": "W",
    "TYR": "Y", "VAL": "V",
}

# Catalytic triad of IsPETase, in the same numbering the papers use.
TRIAD = {160: "S", 206: "D", 237: "H"}

FAST_PETASE = ["S121E", "D186H", "R224Q", "N233K", "R280A"]

# Measured on this machine in the ESM-2 pass (dryrun_score.py)
ESM_PCT = {"S121E": 59.2, "D186H": 90.1, "R224Q": 89.8, "N233K": 86.3, "R280A": 97.5}


def pdb_ca_residues(path: str, chain: str = "A"):
    """Ordered (author_resnum, one_letter) for CA atoms -- the numbering the papers use."""
    out, seen = [], set()
    with open(path) as fh:
        for line in fh:
            if not line.startswith("ATOM") or line[12:16].strip() != "CA":
                continue
            if line[21] != chain or line[16] not in (" ", "A"):
                continue
            num = int(line[22:26])
            if num in seen:
                continue
            seen.add(num)
            out.append((num, THREE2ONE.get(line[17:20].strip(), "X")))
    return out


def main() -> None:
    print("=" * 70)
    print("PLASTIVORE dry run -- part 2: ProteinMPNN (structure-conditioned)")
    print("=" * 70)

    d = np.load("mpnn_out/unconditional_probs_only/6eqe.npz")
    print("npz arrays:", {k: d[k].shape for k in d.files})

    log_p = d["log_p"]
    if log_p.ndim == 3:                 # [batch, L, 21]
        log_p = log_p[0]
    S = d["S"]
    if S.ndim == 2:
        S = S[0]

    pdb_seq = "".join(MPNN_ALPHABET[i] for i in S)
    L = len(pdb_seq)
    print(f"\nstructure  : 6EQE chain A, {L} resolved residues")
    print(f"  starts   : {pdb_seq[:30]}...")

    # Author numbering straight from the PDB -- no alignment guesswork.
    residues = pdb_ca_residues("6eqe.pdb")
    if len(residues) != L:
        raise SystemExit(f"FAIL: {len(residues)} CA residues but ProteinMPNN scored {L}.")
    mismatch = sum(1 for (_, a), b in zip(residues, pdb_seq) if a != b)
    print(f"numbering  : PDB author numbering {residues[0][0]}-{residues[-1][0]}, "
          f"{mismatch} sequence mismatches vs ProteinMPNN")
    if mismatch:
        raise SystemExit("FAIL: residue identities disagree -- mapping is unsafe.")

    triad_ok = all(dict(residues).get(p) == a for p, a in TRIAD.items())
    print(f"triad check: S160/D206/H237 present = {triad_ok}")

    # Score every single mutant: log P(mut | structure) - log P(wt | structure)
    scored = []
    for i, (resnum, wt) in enumerate(residues):
        if wt not in MPNN_ALPHABET[:20]:
            continue
        wt_lp = log_p[i, MPNN_ALPHABET.index(wt)]
        for j, mt in enumerate(MPNN_ALPHABET[:20]):
            if mt == wt:
                continue
            scored.append((f"{wt}{resnum}{mt}", float(log_p[i, j] - wt_lp)))

    scored.sort(key=lambda x: -x[1])
    n = len(scored)
    rank_of = {m: i for i, (m, _) in enumerate(scored)}
    print(f"\nranked {n} single mutants from structure alone.")

    print("\nFAST-PETase substitutions -- sequence vs structure scoring:")
    print(f"  {'mutation':<10}{'ESM-2 pct':>12}{'MPNN pct':>12}{'shift':>10}   note")
    mpnn_pcts = []
    for m in FAST_PETASE:
        if m not in rank_of:
            print(f"  {m:<10}{'-- not in resolved structure --':>44}")
            continue
        pct = 100.0 * (1 - rank_of[m] / n)
        mpnn_pcts.append(pct)
        esm = ESM_PCT[m]
        shift = pct - esm
        note = ""
        if m == "S121E":
            note = "<-- the ablation test"
        print(f"  {m:<10}{esm:>11.1f}%{pct:>11.1f}%{shift:>+10.1f}   {note}")

    if mpnn_pcts:
        print(f"\n  mean percentile -- ESM-2 : {np.mean(list(ESM_PCT.values())):.1f}%")
        print(f"  mean percentile -- MPNN  : {np.mean(mpnn_pcts):.1f}%")

    print("\n" + "=" * 70)
    print("Both scoring paths now run locally on real data.")
    print("=" * 70)


if __name__ == "__main__":
    main()
