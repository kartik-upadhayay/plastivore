"""Which term in the stability proxy is costing it its own claim?

SHIP-CHECKLIST item 2. The proxy makes exactly one quantitative claim - that
the SIGN of its output tracks the direction of a published stability change -
and on the axis it claims, thermostability, it agrees on 7 of 14. That is
chance.

This ablates the terms so the failure has an address rather than a verdict:
the structural term alone, each penalty added in turn, each penalty removed
from the whole, and - the one that matters for the app - the RAW ProteinMPNN
score, because that is what the ranking path actually uses.

NOTHING HERE TUNES ANYTHING. It reports what the existing weights do on the
frozen benchmark. If some configuration clears the threshold that is a lead to
be tested on data it was not chosen against, not a licence to ship the winner:
picking the best of nine configurations on n=14 and quoting its rate is
exactly how a 50% method becomes an 80% claim.

    python scripts/ablate_stability.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from plastivore.models.mpnn import MPNN_ALPHABET  # noqa: E402
from plastivore.registry import scaffolds  # noqa: E402
from plastivore.score.intrinsic import GEOMETRY_ROWS, IntrinsicScorer  # noqa: E402
from plastivore.score.stability import (  # noqa: E402
    CHARGED,
    CLAIM_THRESHOLD,
    VOLUME,
    W_BURIAL,
    W_BURIED_CHARGE,
    W_GLYCINE_LOSS,
    W_PROLINE,
    W_VOLUME,
)
from plastivore.types import BenchmarkVariant, Label  # noqa: E402
from plastivore.validation.benchmark import load_benchmark  # noqa: E402

SCAFFOLD = "ispetase_wt"


# --- the terms, separated so they can be switched on and off individually ---

def t_structural(mp, b, wt, mt):
    return mp * (1.0 + W_BURIAL * b)


def t_raw(mp, b, wt, mt):
    """No burial weighting. THIS IS WHAT THE RANKING PATH ACTUALLY USES."""
    return mp


def t_buried_charge(mp, b, wt, mt):
    return -W_BURIED_CHARGE * b if mt in CHARGED and wt not in CHARGED else 0.0


def t_proline(mp, b, wt, mt):
    return -W_PROLINE * (0.5 + 0.5 * b) if mt == "P" and wt != "P" else 0.0


def t_glycine(mp, b, wt, mt):
    return -W_GLYCINE_LOSS if wt == "G" and mt != "G" else 0.0


def t_volume(mp, b, wt, mt):
    dv = abs(VOLUME.get(mt, 140.0) - VOLUME.get(wt, 140.0))
    return -W_VOLUME * b * (dv / 100.0)


PENALTIES = {
    "buried_charge": t_buried_charge,
    "proline": t_proline,
    "glycine": t_glycine,
    "volume": t_volume,
}


def build_records():
    """One tuple per eligible entry, under the gate's own filter.

    Same scaffold, single mutations only, no epistatic sets, a stated
    direction - so the ablation runs over exactly the entries the reported
    rate came from.
    """
    s = scaffolds.get(SCAFFOLD)
    scorer = IntrinsicScorer()
    lp_mpnn = scorer.mpnn_log_probs(SCAFFOLD)
    mpnn_row = {r.author_num: i for i, r in enumerate(s.numbering.residues)}

    gb = scorer.geometry_block(SCAFFOLD)
    burial_of = {
        int(gb[0, i]): float(gb[GEOMETRY_ROWS.index("burial"), i])
        for i in range(gb.shape[1])
    }

    out = []
    for e in load_benchmark().entries:
        if e.scaffold_id != SCAFFOLD or e.is_epistatic_set:
            continue
        if e.effect_direction not in ("increase", "decrease"):
            continue
        wt, pos, mt = BenchmarkVariant.parse_mutation(e.mutations[0])
        i = mpnn_row.get(pos)
        if i is None or mt not in MPNN_ALPHABET:
            continue
        mp = float(
            lp_mpnn[i, MPNN_ALPHABET.index(mt)]
            - lp_mpnn[i, MPNN_ALPHABET.index(wt)]
        )
        axis = ("thermostability" if e.label is Label.BENEFICIAL
                else "hydrolytic activity")
        out.append((axis, e.effect_direction, mp, burial_of.get(pos, 0.0),
                    wt, mt, e.mutations[0]))
    return out


def rate(records, terms, axis=None):
    """Sign agreement. A value of exactly zero counts as disagreement."""
    hits = total = 0
    for ax, direction, mp, b, wt, mt, _lab in records:
        if axis and ax != axis:
            continue
        v = sum(f(mp, b, wt, mt) for f in terms)
        hits += int((v > 0.0) if direction == "increase" else (v < 0.0))
        total += 1
    return hits, total, (hits / total if total else float("nan"))


def line(name, records, terms):
    ht, nt, rt = rate(records, terms, "thermostability")
    ha, na, ra = rate(records, terms, "hydrolytic activity")
    flag = "   <- clears its own threshold" if rt >= CLAIM_THRESHOLD else ""
    print(f"  {name:32s} thermo {ht:2d}/{nt:2d} = {rt:5.1%}   "
          f"activity {ha:2d}/{na:2d} = {ra:5.1%}{flag}")


def main() -> int:
    records = build_records()
    n_thermo = sum(1 for r in records if r[0] == "thermostability")
    print(f"Stability proxy ablation - {len(records)} eligible entries, "
          f"{n_thermo} on the claimed axis")
    print(f"The proxy's own threshold is {CLAIM_THRESHOLD:.0%} on thermostability.\n")

    print("BASE TERMS")
    line("raw MPNN (the ranking path)", records, [t_raw])
    line("structural = MPNN x (1+burial)", records, [t_structural])
    print()

    print("STRUCTURAL PLUS ONE PENALTY")
    for name, fn in PENALTIES.items():
        line(f"structural + {name}", records, [t_structural, fn])
    print()

    print("FULL PROXY, ONE PENALTY REMOVED")
    allp = list(PENALTIES.values())
    for name, fn in PENALTIES.items():
        line(f"full minus {name}", records,
             [t_structural, *[f for f in allp if f is not fn]])
    line("FULL PROXY (shipped)", records, [t_structural, *allp])
    print()

    # The failures by name, so this is inspectable rather than a rate.
    print("WHERE THE SHIPPED PROXY DISAGREES, on thermostability")
    terms = [t_structural, *allp]
    for ax, direction, mp, b, wt, mt, lab in records:
        if ax != "thermostability":
            continue
        v = sum(f(mp, b, wt, mt) for f in terms)
        if not ((v > 0.0) if direction == "increase" else (v < 0.0)):
            print(f"    {lab:8s} expected {direction:8s} proxy {v:+8.3f}"
                  f"   (mpnn {mp:+.3f}, burial {b:.2f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
