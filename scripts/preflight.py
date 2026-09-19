"""Is this laptop ready to demo? One command, one verdict.

WHO THIS IS FOR. Somebody standing at a venue with a projector cable in one
hand, fifteen seconds before it matters. So every line is either a tick or a
problem with an instruction attached, there is no traceback unless something
genuinely broke, and the exit code is the answer: 0 means go.

WHAT IT DOES NOT DO. It does not fix anything. A preflight that repairs what
it finds is a preflight whose passes mean nothing, because the state it
reports is not the state the demo will run in.

IT USES THE DEMO'S OWN PATHS, not a simplified imitation. The gate check runs
the real gate; the design check runs the real Layer B end to end and then
parses the response with a JSON parser armed against `Infinity`, because
Python's own parser accepts tokens the browser rejects and that is how a
working-looking API once shipped a page that could not render.

    python scripts/preflight.py
    python scripts/preflight.py --offline   # also fail if anything reaches out
"""

from __future__ import annotations

import argparse
import json
import math
import os
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

OK, BAD, WARN = "  OK  ", " FAIL ", " WARN "
problems: list[str] = []
warnings: list[str] = []


def ok(label: str, detail: str = "") -> None:
    print(f"[{OK}] {label}" + (f"   {detail}" if detail else ""))


def fail(label: str, what_to_do: str, detail: str = "") -> None:
    print(f"[{BAD}] {label}" + (f"   {detail}" if detail else ""))
    print(f"         -> {what_to_do}")
    problems.append(f"{label}: {what_to_do}")


def warn(label: str, detail: str = "") -> None:
    print(f"[{WARN}] {label}" + (f"   {detail}" if detail else ""))
    warnings.append(label)


def section(title: str) -> None:
    print()
    print(title)
    print("-" * len(title))


# --------------------------------------------------------------------------


def check_environment() -> None:
    section("1. Environment")
    v = sys.version_info
    ok("Python", f"{v.major}.{v.minor}.{v.micro}")

    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    if in_venv:
        ok("Running inside the project venv", sys.prefix)
    else:
        warn("Not running inside a venv", "a stray global package can differ "
                                          "from the one that was tested")

    try:
        import torch
        ok("torch", torch.__version__)
    except Exception as exc:
        fail("torch will not import",
             "activate the project venv: .venv\\Scripts\\activate",
             str(exc)[:120])

    try:
        import numpy
        ok("numpy", numpy.__version__)
    except Exception as exc:
        fail("numpy will not import", "reinstall the venv", str(exc)[:120])


def check_offline(strict: bool) -> None:
    section("2. Offline posture")
    flag = os.environ.get("HF_HUB_OFFLINE")
    if flag in ("1", "true", "True"):
        ok("HF_HUB_OFFLINE is set", flag)
    else:
        fail("HF_HUB_OFFLINE is not set",
             "set HF_HUB_OFFLINE=1 so a cache miss RAISES instead of "
             "silently downloading mid-demo",
             repr(flag))

    # Whether the machine has a route out is INFORMATION, not a verdict: the
    # demo must work either way, and the rehearsal that matters is the one
    # with the wifi physically off.
    try:
        socket.setdefaulttimeout(1.5)
        socket.create_connection(("1.1.1.1", 53)).close()
        reachable = True
    except OSError:
        reachable = False
    if strict and reachable:
        fail("The network is reachable and --offline was requested",
             "turn the wifi off and run this again; that is the rehearsal")
    else:
        ok("Network", "reachable (the demo does not need it)" if reachable
                      else "unreachable - this is the shipping condition")


def check_weights() -> None:
    """The files, not the imports.

    `local_files_only=True` means a missing weight RAISES rather than
    downloading, which is correct and also means the failure lands mid-demo
    instead of here. So this looks at the paths on disk.
    """
    section("3. Model weights, locally")
    from plastivore.config import PATHS, esm2_cache_path
    from plastivore.version import MODEL_IDS

    esm_dir = esm2_cache_path()
    if esm_dir.exists() and any(esm_dir.rglob("*.safetensors")) or (
        esm_dir.exists() and any(esm_dir.rglob("*.bin"))
    ):
        size = sum(f.stat().st_size for f in esm_dir.rglob("*") if f.is_file())
        ok(f"ESM-2 weights   {MODEL_IDS['esm2']}",
           f"{size / 2**30:.2f} GiB at {esm_dir}")
    else:
        fail("ESM-2 weights are not in the local cache",
             "restore the HuggingFace cache; with HF_HUB_OFFLINE=1 a miss "
             "raises rather than downloading, which is the point",
             str(esm_dir))

    ckpt = PATHS.mpnn_checkpoint
    if ckpt.exists():
        ok(f"ProteinMPNN checkpoint   {MODEL_IDS['mpnn']}",
           f"{ckpt.stat().st_size / 2**20:.1f} MiB")
    else:
        fail("ProteinMPNN checkpoint is missing", f"restore {ckpt}", str(ckpt))


def check_gpu() -> None:
    section("4. Compute device")
    from plastivore.models.device import cuda_status, describe_devices

    st = cuda_status()
    if st.get("available"):
        free = st.get("free_gib")
        ok("CUDA", f"{st.get('name', '?')}  "
                   f"{'free %.2f GiB' % free if free is not None else ''}")
        if free is not None and free < 3.0:
            warn("Under 3 GiB free",
                 "the ladder will drop to a smaller batch; that is expected, "
                 "not a fault")
    else:
        # NOT a failure. The CPU path is a rehearsed fallback, and one of the
        # two required rehearsals runs with CUDA_VISIBLE_DEVICES="" on purpose.
        warn("No CUDA", "the CPU path is the rehearsed fallback; it is slower "
                        "and it works")
    try:
        d = describe_devices()
        ok("Device ladder resolves", json.dumps(d)[:110])
    except Exception as exc:
        fail("The device ladder raised",
             "this is the code that must never degrade silently",
             str(exc)[:160])


def check_library() -> None:
    section("5. Scaffold library")
    from plastivore.registry import scaffolds

    try:
        lib = scaffolds.load_library()
    except Exception as exc:
        fail("The scaffold library will not load",
             "every entry is asserted at load; the message names the entry",
             str(exc)[:300])
        return

    ok(f"{len(lib)} scaffolds, every one asserted",
       ", ".join(sorted(lib)))
    for sid, ls in lib.items():
        by_num = {r.author_num: r.one_letter for r in ls.numbering.residues}
        for letter, pos in ls.scaffold.catalytic_triad.items():
            if by_num.get(pos) != letter:
                fail(f"{sid}: triad does not type-check",
                     "drop the entry rather than shipping it",
                     f"{letter}{pos} is {by_num.get(pos)}")


def check_cache(scaffold_id: str = "ispetase_wt") -> None:
    """Is Layer A cached FOR THE DEVICE THIS RUN WILL USE?

    Counting entries is not enough, and this is the check that caught it.
    `dtype` is part of the Layer A cache key, deliberately - fp16 on a GPU and
    fp32 on a CPU are different computations and pretending otherwise would
    make the cache lie. The consequence is that a cache warmed on the GPU is a
    MISS on the CPU path: ESM-2 recomputes, silently, and the numbers move in
    the fourth decimal.

    A preflight that printed "3 entries cached" and then let the demo spend
    minutes recomputing would be worse than no preflight, so this asks the
    question the demo will ask: is the key we are about to look up present.
    """
    section("6. Layer A cache")
    from plastivore.cache.store import CacheStore
    from plastivore.config import PATHS
    from plastivore.hashing import cache_key, sequence_sha256
    from plastivore.models.device import choose_device
    from plastivore.registry import scaffolds
    from plastivore.version import MODEL_IDS, scorer_version

    if not PATHS.cache_db.exists():
        fail("No cache database",
             "warm it while the network is up: python -m plastivore.cli design",
             str(PATHS.cache_db))
        return
    with CacheStore() as store:
        entries = store.entries()
        if not entries:
            fail("The cache is empty",
                 "warm it while the network is up: "
                 "python -m plastivore.cli design")
            return
        ok(f"{len(entries)} Layer A entries in the store")

        choice = choose_device()
        seq = scaffolds.get(scaffold_id).esm_sequence
        key = cache_key(
            "esm2_masked_marginal",
            scorer_version("esm2_masked_marginal"),
            sequence_sha256=sequence_sha256(seq),
            model_id=MODEL_IDS["esm2"],
            dtype=choice.dtype,
        )
        if store.has(key):
            ok(f"ESM-2 matrix is cached for this device",
               f"{choice.device} {choice.dtype}")
        else:
            fail(
                f"ESM-2 is NOT cached for {choice.device} {choice.dtype}",
                "warm this device once before the demo, or the first request "
                "recomputes ESM-2 from scratch and the scores shift in the "
                "fourth decimal against the cached run",
                f"the store holds {len(entries)} entries, none for this dtype",
            )


def check_gate() -> tuple[object | None, str | None]:
    section("7. Validation gate")
    from plastivore.validation.gate import run_gate

    t0 = time.perf_counter()
    try:
        g = run_gate()
    except Exception as exc:
        fail("The gate raised", "nothing downstream can run without it",
             str(exc)[:300])
        return None, None
    ms = (time.perf_counter() - t0) * 1000.0

    verdict = getattr(getattr(g, "overall", None), "value", str(g.overall))
    token = getattr(getattr(g, "token", None), "token", None)
    if verdict == "PASS" and token:
        ok(f"Gate {verdict}", f"token minted, {ms:.0f} ms")
    elif verdict == "PASS":
        fail("Gate passed but minted no token",
             "the design endpoint will return 409 for everything")
    else:
        # A FAIL here is a real verdict, not a broken laptop. The design path
        # locking is the behaviour, and it is worth demonstrating on purpose.
        warn(f"Gate {verdict}",
             "the design path will be LOCKED and the UI will say so; this is "
             "the gate working, not the laptop failing")
    return g, token


def check_design(gate) -> None:
    section("8. One real design request")
    from plastivore.api.routes import Router
    from plastivore.api.state import AppState

    state = AppState()
    # WARM IT FIRST, exactly as `serve.py` does. A token's fingerprint covers
    # the benchmark hash, and an unwarmed AppState has not loaded the
    # benchmark yet - so it mints a token against an empty hash and then
    # rejects it a line later. The server always warms; a preflight that did
    # not would report a 409 the demo will never see.
    try:
        state.warm(scaffold_id="ispetase_wt")
    except Exception as exc:
        fail("Warm-up raised", "the server does this at startup too",
             str(exc)[:200])
        return
    try:
        state.run_gate()
    except Exception as exc:
        fail("The gate raised inside the server state",
             "the design path cannot be exercised", str(exc)[:200])
        return
    router = Router(state)

    token = state.token
    payload = json.dumps({
        "top_k": 5,
        # The server mints it; a client cannot. Passing the real one is the
        # only way to exercise the path a judge will see.
        "gate_token": getattr(token, "token", token),
        "feedstock": {"crystallinity_pct": 30.0, "process_temp_c": 50.0},
    }).encode()

    t0 = time.perf_counter()
    res = router.dispatch("POST", "/api/design", payload, {})
    ms = (time.perf_counter() - t0) * 1000.0

    if res.status == 409:
        warn("Design returned 409", "the gate did not pass, so the lock is "
                                    "doing its job")
        return
    if res.status != 200:
        fail(f"Design returned {res.status}",
             "read the body below", res.body[:200].decode("utf-8", "replace"))
        return

    # THE BROWSER'S PARSER, NOT PYTHON'S. `json.loads` accepts `Infinity`,
    # `-Infinity` and `NaN`; `JSON.parse` rejects all three outright, so a
    # response that is fine here can throw before a single row renders.
    def refuse(token):
        raise ValueError(f"the response contains the bare token {token!r}, "
                         f"which JSON.parse rejects")

    try:
        body = json.loads(res.body, parse_constant=refuse)
    except ValueError as exc:
        fail("The design response is not browser-parseable JSON",
             "sanitise it in routes.finite() before it is serialised",
             str(exc)[:200])
        return

    n = len(body.get("variants", []))
    if n == 0:
        fail("The design returned an empty shortlist",
             "the search produced nothing to show")
        return
    if not body.get("caveats"):
        fail("The design returned no caveats",
             "the renderer refuses to draw without them, by design")
        return

    ok(f"{n} variants, {len(body['caveats'])} caveats", f"{ms:.0f} ms")
    lead = body["variants"][0]
    ok("Lead variant", f"{lead['variant_id']} {'+'.join(lead['mutations'])}")
    if not lead.get("is_knee"):
        warn("The lead is not the knee",
             "front 1 may be too small to have one; check the Results copy")


def check_export(gate) -> None:
    section("9. The order sheet")
    from plastivore.cli import run_design
    from plastivore.export import build_bundle
    from plastivore.types import FeedstockSpec

    try:
        design = run_design("ispetase_wt", FeedstockSpec(), top_k=5)
        b = build_bundle(design, gate=gate)
    except Exception as exc:
        fail("The export raised", "Phase 7 is broken", str(exc)[:240])
        return

    rows = b.csv_text.count("\n") - 1
    try:
        b.csv_text.encode("ascii")
        b.fasta_text.encode("ascii")
    except UnicodeEncodeError:
        fail("The export is not ASCII",
             "a BOM-less non-ASCII CSV can be mis-imported by a spreadsheet")
        return
    if "\r" in b.csv_text:
        fail("The export has CRLF line endings",
             "the hashes in the manifest would not describe the files")
        return
    ok(f"Bundle {b.run_id}", f"{rows} rows, csv {b.csv_sha256[:12]}")


# --------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true",
                    help="also fail if the network is reachable")
    args = ap.parse_args()

    print("PLASTIVORE preflight")
    print("=" * 62)

    check_environment()
    check_offline(args.offline)
    check_weights()
    check_gpu()
    check_library()
    check_cache()
    gate, _token = check_gate()
    check_design(gate)
    check_export(gate)

    print()
    print("=" * 62)
    if problems:
        print(f"NOT READY - {len(problems)} problem(s):")
        for i, p in enumerate(problems, 1):
            print(f"  {i}. {p}")
        return 1
    if warnings:
        print(f"READY, with {len(warnings)} thing(s) worth knowing:")
        for w in warnings:
            print(f"  - {w}")
        return 0
    print("READY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
