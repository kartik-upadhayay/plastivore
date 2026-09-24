"""The spine. `python -m plastivore.cli design ...`

Phase 3's go/no-go. Layer A comes from the cache; EVERYTHING ELSE IS
RECOMPUTED, every run, with no caching and no memoisation on this path.

Run it twice with one feedstock number changed and the ranking moves. Run it
twice with the same numbers and the ranking is identical but the timing is
not. Both of those are the point.

stdlib argparse rather than a CLI framework: one command, nothing to install,
nothing to fail at the venue.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from plastivore.cache.provenance import ProvenanceLog
from plastivore.lca.model import LcaModel
from plastivore.models.esm import percentile_of
from plastivore.registry import scaffolds
from plastivore.score.active_site import (
    FIRST_SHELL_A,
    classify_candidate,
    veto_report,
)
from plastivore.score.combine import (
    ADDITIVITY_CAVEAT,
    Candidate,
    generate_combinations,
    generate_singles,
    variant_sequence,
)
from plastivore.score.feedstock import (
    FIT_VIABILITY_FLOOR,
    FeedstockModel,
    ranking_sensitivity,
)
from plastivore.score.intrinsic import IntrinsicScorer
from plastivore.score.pareto import pareto, select_top_k
from plastivore.types import FeedstockSpec, Polymer, Pretreatment


# --------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------


def load_spec(path: Path) -> tuple[FeedstockSpec, str]:
    """Load a preset. Every field is judge-adjustable, so every field is Layer B."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    spec_d = d.get("spec", d)
    spec = FeedstockSpec(
        polymer=Polymer(spec_d.get("polymer", "PET")),
        crystallinity_pct=float(spec_d["crystallinity_pct"]),
        dye_load_pct_owf=float(spec_d["dye_load_pct_owf"]),
        blend_pet_fraction=float(spec_d["blend_pet_fraction"]),
        process_temp_c=float(spec_d["process_temp_c"]),
        process_ph=float(spec_d.get("process_ph", 8.0)),
        particle_size_mm=float(spec_d.get("particle_size_mm", 1.0)),
        pretreatment=Pretreatment(spec_d.get("pretreatment", "none")),
        throughput_t_per_yr=float(spec_d.get("throughput_t_per_yr", 100_000.0)),
    )
    return spec, d.get("display_name", Path(path).stem)


def apply_overrides(spec: FeedstockSpec, overrides: list[str]) -> FeedstockSpec:
    """`--set crystallinity_pct=15`. This is how a judge moves a slider."""
    if not overrides:
        return spec
    values = spec.as_dict()
    for item in overrides:
        if "=" not in item:
            raise SystemExit(f"--set expects field=value, got {item!r}")
        key, raw = item.split("=", 1)
        key = key.strip()
        if key not in FeedstockSpec.field_names():
            raise SystemExit(
                f"unknown feedstock field {key!r}. "
                f"Known: {sorted(FeedstockSpec.field_names())}"
            )
        values[key] = raw.strip()
    return FeedstockSpec(
        polymer=Polymer(values["polymer"]),
        crystallinity_pct=float(values["crystallinity_pct"]),
        dye_load_pct_owf=float(values["dye_load_pct_owf"]),
        blend_pet_fraction=float(values["blend_pet_fraction"]),
        process_temp_c=float(values["process_temp_c"]),
        process_ph=float(values["process_ph"]),
        particle_size_mm=float(values["particle_size_mm"]),
        pretreatment=Pretreatment(values["pretreatment"]),
        throughput_t_per_yr=float(values["throughput_t_per_yr"]),
    )


# --------------------------------------------------------------------------
# The design run
# --------------------------------------------------------------------------



def _stability_caveat() -> str:
    """The thermostability stand-in, with the number it actually scores.

    SHIP-CHECKLIST item 1's acceptance is that no ranked shortlist can be
    obtained - CLI, API or export - without the unvalidated status of this
    axis travelling with it. The caveats array is the one thing all three
    surfaces carry, so it says so here, and it says it with the MEASURED rate
    rather than an adjective.

    The rate is read from the frozen benchmark at call time, so it cannot go
    stale the way a number typed into a string would.
    """
    from plastivore.validation.gate import stability_status

    try:
        st = stability_status()
    except Exception:
        # A caveat is not worth failing a run over, but it is worth refusing
        # to soften: if the measurement is unavailable, say that rather than
        # dropping the warning.
        return (
            "ProteinMPNN measures designability given structure, NOT catalytic "
            "activity, and is used here as a stand-in for thermostability. Its "
            "sign agreement against the benchmark could not be read for this "
            "run, so treat the axis as unvalidated."
        )

    ranks = st["ranking_stand_in"] or {}
    proxy = st["proxy"] or {}
    thr = st["threshold"]
    return (
        f"THE THERMOSTABILITY AXIS IS UNVALIDATED, and this ranking leans on "
        f"it. ProteinMPNN measures designability given structure, not free "
        f"energy. Used as the stand-in that shifts each variant's predicted "
        f"optimum temperature, it recovers the published direction on "
        f"{ranks.get('agreed', 0):.0f}/{ranks.get('n', 0):.0f} thermostability "
        f"entries ({ranks.get('rate', float('nan')):.1%}); the penalised "
        f"stability proxy scores {proxy.get('agreed', 0):.0f}/"
        f"{proxy.get('n', 0):.0f} ({proxy.get('rate', float('nan')):.1%}). Both "
        f"are below the project's own {thr:.0%} threshold, and an ablation over "
        f"every combination of the five weights found none that clears it "
        f"(scripts/ablate_stability.py). Rankings that depend on the thermal "
        f"term inherit this."
    )


def run_design(
    scaffold_id: str,
    spec: FeedstockSpec,
    *,
    top_k: int = 10,
    include_combinations: bool = True,
) -> dict:
    s = scaffolds.get(scaffold_id)
    scorer = IntrinsicScorer()
    fm = FeedstockModel.load()
    lca = LcaModel.load()

    # ---- Layer A: resident or computed once. Not timed as Layer B. -------
    # Fetched ONCE and indexed in memory afterwards. Going back through the
    # cache per candidate would be about 10,000 SQLite lookups and blob reads
    # for a single run -- correct, but it would put disk I/O inside the Layer B
    # timing and make the "under 150 ms" target meaningless.
    lp_esm = scorer.esm_log_probs(scaffold_id)
    lp_mpnn = scorer.mpnn_log_probs(scaffold_id)
    geo_block = scorer.geometry_block(scaffold_id)

    from plastivore.models.esm import CANONICAL_AA
    from plastivore.models.mpnn import MPNN_ALPHABET
    from plastivore.score.intrinsic import GEOMETRY_ROWS

    geo_lookup = {
        int(geo_block[0, i]): {
            name: float(geo_block[r, i]) for r, name in enumerate(GEOMETRY_ROWS)
        }
        for i in range(geo_block.shape[1])
    }
    mpnn_row = {r.author_num: i for i, r in enumerate(s.numbering.residues)}

    def esm_at(pos: int, mt: str) -> float:
        i = s.esm_index(pos)
        wt = s.esm_sequence[i]
        return float(lp_esm[i, CANONICAL_AA.index(mt)]
                     - lp_esm[i, CANONICAL_AA.index(wt)])

    def mpnn_at(pos: int, mt: str) -> float:
        i = mpnn_row[pos]
        wt = s.numbering.residues[i].one_letter
        return float(lp_mpnn[i, MPNN_ALPHABET.index(mt)]
                     - lp_mpnn[i, MPNN_ALPHABET.index(wt)])

    coverage = scorer.covered_positions(scaffold_id)
    esm_positions = coverage["esm2_masked_marginal"]
    mpnn_positions = coverage["mpnn_unconditional"]
    intersection = sorted(esm_positions & mpnn_positions)
    dropped = len(esm_positions - mpnn_positions)

    # ---- Layer B begins. Everything below is recomputed every run. -------
    t0 = time.perf_counter()
    stage_ms: dict[str, float] = {}
    _mark = t0

    def _stage(name: str) -> None:
        nonlocal _mark
        now = time.perf_counter()
        stage_ms[name] = (now - _mark) * 1000.0
        _mark = now

    singles = generate_singles(
        positions=intersection,
        sequence_at=lambda p: s.esm_sequence[s.esm_index(p)],
        esm_score=esm_at,
        mpnn_score=mpnn_at,
        geometry_at=lambda p: geo_lookup[p],
    )
    proposed: list[Candidate] = list(singles)
    if include_combinations:
        proposed += generate_combinations(singles)

    # ---- the active-site veto ---------------------------------------------
    # ProteinMPNN will happily propose mutating the catalytic serine to
    # something that packs better, because it measures designability, not
    # catalysis. A HARD VETO CANNOT BE OUTVOTED by a large gain on another
    # axis, which is exactly why this is a filter and not a penalty.
    #
    # The count is carried through to the response. A filter nobody can see is
    # indistinguishable from a filter that does not exist.
    verdicts = [
        classify_candidate(
            c.positions,
            triad=s.scaffold.catalytic_triad,
            min_triad_distance_A=c.min_triad_distance_A,
            oxyanion_hole=s.scaffold.oxyanion_hole,
        )
        for c in proposed
    ]
    vetoes = veto_report(verdicts)
    candidates: list[Candidate] = []
    zones: list[str] = []
    n_singles_kept = 0
    for c, v in zip(proposed, verdicts):
        if v.vetoed:
            continue
        candidates.append(c)
        zones.append(v.zone.value)
        if not c.is_combination:
            n_singles_kept += 1

    _stage("generate and veto")

    esm_all = [c.esm_score for c in candidates]

    rows = []
    for c in candidates:
        fit = fm.fit(
            spec,
            designability=c.mpnn_score,
            triad_distance_A=c.min_triad_distance_A,
        )
        rows.append((c, fit))

    _stage("score against the feedstock")

    # Is the fit axis carrying any information at all? A Gaussian thermal term
    # underflows: at 95 C every candidate scores about 2e-08, the column reads
    # 0.0000, and the sort below would still hand back a confident leader
    # ranked on floating-point dust. The answer at that operating point is
    # that the PROCESS WINDOW binds, not the protein.
    all_fits = np.array([fit for _, fit in rows], dtype=np.float64)
    best_fit = float(all_fits.max()) if all_fits.size else 0.0
    fit_axis = {
        "best_fit": best_fit,
        "worst_fit": float(all_fits.min()) if all_fits.size else 0.0,
        "floor": FIT_VIABILITY_FLOOR,
        "viable": bool(best_fit >= FIT_VIABILITY_FLOOR),
    }

    obj = np.array([[c.esm_score, fit] for c, fit in rows], dtype=np.float64)
    res = pareto(
        obj,
        higher_is_better=[True, True],
        dropped_for_coverage=dropped * 19,
        dropped_reasons={
            "no resolved structure (ProteinMPNN cannot score)": dropped * 19
        },
    )
    chosen = select_top_k(res, top_k)

    # THE NUMBER THAT EXPLAINS THE ORDER, scaled so the knee reads 100.
    #
    # Every row on front 1 is non-dominated, so a reader sees rows further
    # down the table with a higher ESM or a higher fit than the one above and
    # has nothing on screen to explain it. This is that explanation: how close
    # each candidate sits to the best available compromise, as a percentage of
    # the knee's own distance. It decreases down the table by construction,
    # because the table is sorted by it.
    #
    # NaN off front 1 - the quantity is defined against front 1's extremes and
    # means nothing without them. Reported as None rather than as a zero that
    # would look like a measurement.
    kd = res.knee_distance
    kd_max = float(np.nanmax(kd)) if np.any(np.isfinite(kd)) else 0.0

    def _compromise(i: int) -> float | None:
        if kd.size != len(candidates) or not np.isfinite(kd[i]) or kd_max <= 0:
            return None
        return 100.0 * float(kd[i]) / kd_max

    _stage("non-dominated sort")

    # Which sliders can change the CHOICE, and which only change the OUTCOME.
    # Probed on front 1 rather than on all 6,000 candidates: the answer is
    # local, and front 1 is the set the ranking is actually decided among.
    front1 = np.flatnonzero(res.ranks == res.ranks.min())
    sensitivity = ranking_sensitivity(
        fm,
        spec,
        [
            (rows[i][0].mpnn_score, rows[i][0].min_triad_distance_A)
            for i in front1
        ],
    )
    _stage("ranking sensitivity")

    shortlist = []
    for rank_i, idx in enumerate(chosen, start=1):
        c, fit = rows[idx]
        # One Monte Carlo per variant, then scaled. Calling scenario_annual()
        # separately would re-run the same 20,000 draws for no new information.
        interval = lca.scenario_per_tonne(spec, recoverable_fraction=fit)
        annual = lca.scale_to_annual(interval, spec.throughput_t_per_yr)
        shortlist.append(
            {
                "variant_id": f"PV-{rank_i:03d}",
                "candidate": c,
                "fit": fit,
                "esm_percentile": percentile_of(esm_all, c.esm_score),
                "pareto_rank": int(res.ranks[idx]),
                "crowding": float(res.crowding[idx]),
                "co2e_per_tonne": interval,
                "co2e_annual": annual,
                # bool(), because `idx` is a numpy integer and the comparison
                # yields numpy.bool_ - which is not a JSON type.
                "compromise_pct": _compromise(idx),
                "is_knee": bool(
                    res.knee_index is not None and idx == res.knee_index
                ),
                "active_site_zone": zones[idx],
            }
        )

    _stage("carbon Monte Carlo")
    layer_b_ms = (time.perf_counter() - t0) * 1000.0

    caveats = [
        "Computational predictions only. No wet-lab validation. This is a "
        "prioritised hypothesis list, not a result.",
        *(
            []
            if fit_axis["viable"]
            else [
                f"OUTSIDE THE PROCESS WINDOW. The best feedstock fit in the "
                f"whole field is {best_fit:.2e}, below the "
                f"{FIT_VIABILITY_FLOOR:.0e} floor, so under 0.1% of the "
                f"feedstock is recoverable at this operating point. The "
                f"ranking below is NOT MEANINGFUL: the differences left "
                f"between candidates are smaller than the floor, and no "
                f"variant fixes a reactor run this far from every predicted "
                f"optimum. Move the process temperature back toward the "
                f"scaffold's optimum before reading the shortlist."
            ]
        ),
        "ESM-2 masked marginals measure evolutionary likelihood, not activity.",
        _stability_caveat(),
        *lca.caveats(),
    ]
    if include_combinations:
        caveats.append(ADDITIVITY_CAVEAT)
        caveats.append(
            "Additive scoring SYSTEMATICALLY FAVOURS LARGER COMBINATIONS: "
            "summing favourable per-substitution scores grows with the number "
            "of substitutions, so multi-mutation variants crowd out single "
            "mutants on the likelihood axis. The sum is the correct additive "
            "estimate of the joint log-likelihood ratio, but it carries no "
            "penalty for mutational load, which is real. The per-substitution "
            "mean is shown alongside it so the effect is visible."
        )
    if dropped:
        caveats.append(
            f"{dropped} positions are scorable by ESM-2 but have no resolved "
            f"structure, so {dropped * 19} single mutants were dropped rather "
            f"than scored on a partial axis."
        )
    if vetoes.vetoed:
        caveats.append(
            f"{vetoes.summary()}. Catalytic-triad substitutions are removed "
            f"before ranking rather than penalised, because a large enough "
            f"gain on another axis could otherwise surface a dead enzyme."
        )
    if vetoes.first_shell:
        caveats.append(
            f"{vetoes.first_shell} surviving candidates sit in the first shell "
            f"(within {FIRST_SHELL_A:.0f} A of the triad). They "
            f"are FLAGGED, not removed: the first shell is where real activity "
            f"gains come from. The discrete FIRST_SHELL_PENALTY constant is "
            f"deliberately NOT applied on top, because the feedstock-fit model "
            f"already carries a continuous active-site proximity term and "
            f"applying both would double-count the same effect."
        )

    return {
        "scaffold": s,
        "spec": spec,
        "shortlist": shortlist,
        "pareto": res,
        "n_candidates": len(candidates),
        "n_proposed": len(proposed),
        "n_singles": n_singles_kept,
        "n_combinations": len(candidates) - n_singles_kept,
        "vetoes": vetoes,
        "zones": zones,
        "objectives": obj,
        "fit_axis": fit_axis,
        "ranking_sensitivity": sensitivity,
        "intersection": len(intersection),
        "esm_positions": len(esm_positions),
        "mpnn_positions": len(mpnn_positions),
        "layer_b_ms": layer_b_ms,
        "stage_ms": stage_ms,
        "caveats": caveats,
        "lca": lca,
    }


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------


def _fmt_interval(iv) -> str:
    """Always `low - high`. Never a midpoint; the type does not have one."""
    return f"{iv.low:,.0f}-{iv.high:,.0f}"


def print_report(out: dict) -> None:
    s, spec = out["scaffold"], out["spec"]
    print()
    print("=" * 108)
    print(f"PLASTIVORE  design  |  scaffold {s.id}  ({s.scaffold.pdb_id} chain "
          f"{s.scaffold.chain})")
    print("=" * 108)

    print("\nFEEDSTOCK  (every field judge-adjustable, therefore all Layer B)")
    d = spec.as_dict()
    print(f"  polymer {d['polymer']:<12} crystallinity {d['crystallinity_pct']:>5.1f}%"
          f"   dye {d['dye_load_pct_owf']:>4.1f}% owf   PET fraction "
          f"{d['blend_pet_fraction']:.2f}")
    print(f"  temp {d['process_temp_c']:>5.1f} C      pH {d['process_ph']:>4.1f}"
          f"              particle {d['particle_size_mm']:>4.1f} mm   "
          f"pretreat {d['pretreatment']}")
    print(f"  throughput {d['throughput_t_per_yr']:,.0f} t/yr")

    print(f"\nCANDIDATES  {out['n_candidates']:,} "
          f"({out['n_singles']:,} single + {out['n_combinations']:,} combinatorial)")
    print(f"  coverage: ESM-2 {out['esm_positions']} positions, "
          f"ProteinMPNN {out['mpnn_positions']}, intersection "
          f"{out['intersection']}")
    print(f"  dropped for lack of structural coverage: "
          f"{out['pareto'].dropped_for_coverage:,} single mutants")
    print(f"  Pareto fronts: {out['pareto'].n_fronts},  front 1 holds "
          f"{out['pareto'].front1_indices.size} candidates")

    print("\nSHORTLIST")
    hdr = (f"  {'#':>2} {'variant':<8} {'mutations':<34} {'n':>2} "
           f"{'ESM-2':>8} {'/mut':>7} {'pct':>6} {'fit':>6} {'rank':>5} "
           f"{'triad A':>8} {'kg CO2e/t':>14}")
    print(hdr)
    print("  " + "-" * (len(hdr) - 2))
    for i, r in enumerate(out["shortlist"], start=1):
        c = r["candidate"]
        muts = c.label if len(c.label) <= 34 else c.label[:31] + "..."
        knee = " <- knee" if r["is_knee"] else ""
        print(
            f"  {i:>2} {r['variant_id']:<8} {muts:<34} {c.n_mutations:>2} "
            f"{c.esm_score:>8.3f} {c.esm_score / c.n_mutations:>7.3f} "
            f"{r['esm_percentile']:>5.1f}% "
            f"{r['fit']:>6.3f} {r['pareto_rank']:>5} "
            f"{c.min_triad_distance_A:>8.1f} "
            f"{_fmt_interval(r['co2e_per_tonne']):>14}{knee}"
        )
    print("  n = number of substitutions; ESM-2 is the ADDITIVE sum over them, "
          "/mut is the per-substitution mean.")

    lca = out["lca"]
    head_t = lca.headline_per_tonne()
    head_y = lca.headline_annual(spec.throughput_t_per_yr)
    print("\nCARBON  (scenario model conditioned on the shortlist; "
          "modelled, not measured)")
    print(f"  published headline, unconditioned : "
          f"{_fmt_interval(head_t)} kg CO2e/t  |  "
          f"{_fmt_interval(head_y)} t CO2e/yr")
    best = out["shortlist"][0]
    print(f"  this feedstock, top candidate     : "
          f"{_fmt_interval(best['co2e_per_tonne'])} kg CO2e/t  |  "
          f"{_fmt_interval(best['co2e_annual'])} t CO2e/yr")
    print("  intervals only. no midpoints: the Interval type has no such property.")

    print("\nPROVENANCE")
    store_entries = ProvenanceLog(IntrinsicScorer().store).entries()
    for e in store_entries:
        print(f"  LAYER A  {e.scorer:<22} {e.key}")
        print(f"           computed {e.created_at}  in {e.duration_ms:,.0f} ms  "
              f"value sha256 {e.value_sha256[:16]}...")
    print(f"  LAYER B  recomputed now in {out['layer_b_ms']:.1f} ms  "
          f"(never cached, never memoised)")

    print("\nCAVEATS  (server-emitted, non-empty by construction)")
    for c in out["caveats"]:
        print(f"  - {c}")
    print()


def print_gate(res) -> None:
    """The gate report. Printed in full whatever the verdict."""
    e = res.enrichment
    fp = res.freeze_proof

    print()
    print("=" * 100)
    print(f"VALIDATION GATE  |  scaffold {res.scaffold_id}  |  "
          f"criterion {res.criterion_version} (frozen before the data)")
    print("=" * 100)

    print(f"\n  VERDICT: {res.overall.value}")
    print(f"  {res.reason}")
    if res.design_locked:
        print("  DESIGN PANEL LOCKED. POST /api/design returns 409 without a "
              "valid token.")

    print("\nPRE-REGISTERED CONDITIONS")
    for key in ("i", "ii", "iii"):
        c = res.conditions[key]
        mark = "MET    " if c["met"] else "NOT MET"
        print(f"  ({key})  {mark}  {c['description']:<46} observed "
              f"{c['value']:.4f}")

    print("\nPRIMARY TEST  (position-matched, the only test that gates)")
    print(f"  T (mean within-position percentile) : {e.t_observed:.2f}"
          f"   null = 50 by construction")
    print(f"  p-value                             : {e.p_value:.4f}")
    print(f"  method                              : {e.method_label}")
    print(f"  bootstrap 95% CI                    : "
          f"{e.ci_low:.2f} - {e.ci_high:.2f}")
    print(f"  eligible entries                    : {e.n_eligible}")
    print(f"  top-decile enrichment               : "
          f"{e.top_decile_enrichment:.2f}x   (exact null "
          f"{e.top_decile_null_expectation:.3f}; reported, non-gating)")

    print("\n  null distribution (position-matched randomisation)")
    hist, edges = np.histogram(e.null_distribution, bins=28)
    peak = max(hist) or 1
    for i, count in enumerate(hist):
        lo, hi = edges[i], edges[i + 1]
        bar = "#" * int(46 * count / peak)
        marker = ""
        if lo <= e.t_observed < hi:
            marker = "  <-- T observed"
        print(f"    {lo:6.1f}-{hi:6.1f} |{bar:<46}|{marker}")
    print(f"    observed T = {e.t_observed:.2f}, critical value at alpha = "
          f"{e.critical_value:.2f}")

    print("\nPOWER NOTE  (generated from the data, never hand-written)")
    for line in _wrap(e.power_note, 94):
        print(f"  {line}")

    print("\nREPORTED, NON-GATING")
    print(f"  global-baseline T        : {e.t_global:.2f}   "
          f"(positional confound NOT controlled)")
    if e.auroc is not None:
        print(f"  AUROC vs {e.n_negatives} negatives  : {e.auroc:.3f}   "
              f"(FLOOR TEST - see caveats)")
    for k, v in sorted(e.recovery.items()):
        print(f"  recovery at k={k:<3}        : {v:.1%}")
    for name, val in sorted(e.ablation.items()):
        print(f"  ablation {name:<15} : mean within-position percentile "
              f"{val:.2f}")
    if res.stability:
        st = res.stability
        print(f"  stability sign-agreement : {st.agreed}/{st.n} = {st.rate:.1%} "
              f"(pooled across axes - do not quote this alone)")
        for axis, d in sorted(st.by_axis.items()):
            claimed = "  <- the axis the proxy CLAIMS" if axis == "thermostability" else ""
            print(f"      {axis:<22} {int(d['agreed'])}/{int(d['n'])} = "
                  f"{d['rate']:.1%}{claimed}")
        if st.claim_supported is False:
            print()
            for line in _wrap("  !! " + st.verdict_text, 94):
                print(f"  {line}")

    print("\nEXCLUSIONS  (reported, never silently dropped)")
    for reason, n in sorted(e.excluded.items(), key=lambda kv: -kv[1]):
        print(f"  {n:>3}  {reason}")

    print("\nFREEZE PROOF")
    print(f"  benchmark sha256 : {fp.benchmark_sha256}")
    print(f"  entries          : {fp.entry_count}")
    print(f"  protocol added   : {fp.protocol_first_commit_date}")
    print(f"  criterion added  : {fp.criterion_first_commit_date}")
    print(f"  benchmark added  : {fp.benchmark_first_commit_date}")
    print(f"  protocol is ancestor of benchmark  : {fp.protocol_is_ancestor}")
    print(f"  criterion is ancestor of benchmark : {fp.criterion_is_ancestor}")
    print(f"  scorers present at freeze tag      : "
          f"{fp.scorers_present_at_freeze}")
    print(f"  PROOF HOLDS      : {fp.holds}")
    print("  dates alone prove nothing; ordering rests on commit ancestry.")
    print("  run these yourself:")
    for cmd in fp.verify_commands:
        print(f"    $ {cmd}")

    print("\nCAVEATS")
    for c in res.caveats:
        for line in _wrap(f"- {c}", 94):
            print(f"  {line}")

    print(f"\n  token: {'minted' if res.token else 'NOT MINTED'}"
          f"{' (' + res.token.token[:12] + '...)' if res.token else ''}")
    print()


def _wrap(text: str, width: int) -> list[str]:
    import textwrap

    return textwrap.wrap(text, width=width) or [""]


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="plastivore", description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)

    d = sub.add_parser("design", help="rank variants for a feedstock")
    d.add_argument("--scaffold", default="ispetase_wt")
    d.add_argument("--feedstock", required=True, type=Path)
    d.add_argument("--top-k", type=int, default=10)
    d.add_argument("--set", dest="overrides", action="append", default=[],
                   metavar="FIELD=VALUE",
                   help="override a feedstock field, e.g. crystallinity_pct=15")
    d.add_argument("--no-combinations", action="store_true")

    sub.add_parser("scaffolds", help="list the scaffold library")

    g = sub.add_parser("gate", help="run the pre-registered validation gate")
    g.add_argument("--scaffold", default="ispetase_wt")
    g.add_argument("--report", action="store_true", help="full report")
    g.add_argument("--json", dest="as_json", action="store_true")

    lc = sub.add_parser("lca", help="print the published headline intervals")
    lc.add_argument("--throughput", type=float, default=100_000.0)

    args = ap.parse_args(argv)

    if args.command == "scaffolds":
        for sid in scaffolds.ids():
            s = scaffolds.get(sid)
            print(f"{sid:<16} {s.scaffold.display_name:<28} "
                  f"{s.scaffold.pdb_id} chain {s.scaffold.chain}  "
                  f"coverage {s.numbering.coverage}  "
                  f"triad {s.scaffold.catalytic_triad}")
        return 0

    if args.command == "gate":
        from plastivore.validation.gate import run_gate

        res = run_gate(args.scaffold)
        if args.as_json:
            print(json.dumps(res.as_dict(), indent=2, default=str))
        else:
            print_gate(res)
        # Exit 0 whatever the verdict. A FAIL is a RESULT, not a tooling
        # error, and making it exit non-zero would tempt someone to "fix" it.
        return 0

    if args.command == "lca":
        m = LcaModel.load()
        pt, an = m.headline_per_tonne(), m.headline_annual(args.throughput)
        print(f"per tonne : {_fmt_interval(pt)} {pt.unit}")
        print(f"annual    : {_fmt_interval(an)} {an.unit} "
              f"at {args.throughput:,.0f} t/yr")
        print(f"\nassumptions in amber: "
              f"{len(m.params.assumptions())} of {len(m.params.all_ranges())}")
        for p in m.params.assumptions():
            print(f"  - {p.name} ({p.low}-{p.high} {p.unit})")
        return 0

    spec, name = load_spec(args.feedstock)
    spec = apply_overrides(spec, args.overrides)
    out = run_design(
        args.scaffold,
        spec,
        top_k=args.top_k,
        include_combinations=not args.no_combinations,
    )
    print_report(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
