"""The HTTP layer, against a real server on a real socket.

THE CENTRAL ASSERTION: `POST /api/design` returns **409** without a valid
current gate token. `test_gate_lock.py` covers the token logic; this file
covers the contract a judge could actually observe.
"""

from __future__ import annotations

import http.client
import json
import os
import threading
import time

import pytest

os.environ.setdefault("HF_HUB_OFFLINE", "1")

from plastivore.api.server import make_server  # noqa: E402
from plastivore.api.state import AppState  # noqa: E402

HOST = "127.0.0.1"


@pytest.fixture(scope="module")
def server():
    state = AppState()
    # Layer A is already cached, so this loads no models.
    state.warm(verbose=False)
    srv = make_server(state, host=HOST, port=0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    time.sleep(0.1)
    yield srv, port, state
    srv.shutdown()
    srv.server_close()


def call(port, method, path, body=None, headers=None, timeout=300):
    conn = http.client.HTTPConnection(HOST, port, timeout=timeout)
    payload = json.dumps(body).encode() if body is not None else None
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    conn.request(method, path, body=payload, headers=hdrs)
    r = conn.getresponse()
    raw = r.read()
    out_headers = dict(r.getheaders())
    conn.close()
    try:
        return r.status, json.loads(raw), out_headers
    except (json.JSONDecodeError, UnicodeDecodeError):
        return r.status, raw, out_headers


# --------------------------------------------------------------------------
# THE LOCK
# --------------------------------------------------------------------------


def test_design_without_a_token_returns_409(server):
    """The invariant, observable over HTTP."""
    _srv, port, _state = server
    status, body, _h = call(port, "POST", "/api/design", {"top_k": 3})
    assert status == 409, f"expected 409, got {status}"
    assert "error" in body
    assert "gate" in body["error"].lower()


def test_design_with_a_forged_token_returns_409(server):
    _srv, port, _state = server
    status, _body, _h = call(
        port, "POST", "/api/design", {"top_k": 3, "gate_token": "not-a-real-token"}
    )
    assert status == 409


def test_gate_run_mints_a_token_and_design_then_works(server):
    _srv, port, _state = server
    status, gate, headers = call(port, "POST", "/api/gate/run", {})
    assert status == 200
    assert gate["overall"] in ("PASS", "FAIL", "INCONCLUSIVE")

    if gate["overall"] != "PASS":
        # A non-PASS verdict must keep the design path locked. That is the
        # behaviour being asserted, not the verdict itself.
        assert gate["token"] is None
        assert gate["design_locked"] is True
        status, _b, _h = call(port, "POST", "/api/design", {"top_k": 3})
        assert status == 409
        return

    token = gate["token"]["token"]
    status, body, headers = call(
        port, "POST", "/api/design", {"top_k": 5, "gate_token": token}
    )
    assert status == 200
    assert len(body["variants"]) == 5

    # Headers the UI displays.
    assert headers["X-Plastivore-Layer"] == "B-only"
    assert float(headers["X-Plastivore-Compute-Ms"]) > 0

    # Caveats are required and non-empty by construction.
    assert body["caveats"]
    assert all(isinstance(c, str) and c.strip() for c in body["caveats"])

    # Coverage is reported, not hidden.
    assert body["coverage"]["esm_positions"] == 290
    assert body["coverage"]["mpnn_positions"] == 262
    assert body["dropped_for_coverage"] == 28 * 19

    # Every objective carries its caveat.
    for v in body["variants"]:
        assert len(v["objectives"]) == 2
        for o in v["objectives"]:
            assert o["caveat"].strip()
        assert v["co2e_per_tonne"]["low"] <= v["co2e_per_tonne"]["high"]
        assert "midpoint" not in v["co2e_per_tonne"]


def test_changing_the_feedstock_over_http_changes_the_ranking(server):
    """The central claim, end to end through the API."""
    _srv, port, state = server
    if state.gate_result is None or state.token is None:
        pytest.skip("gate did not pass; design path is locked by design")
    tok = state.token.token

    _s, a, _h = call(
        port, "POST", "/api/design",
        {"top_k": 10, "gate_token": tok, "feedstock": {"process_temp_c": 50}},
    )
    _s, b, _h = call(
        port, "POST", "/api/design",
        {"top_k": 10, "gate_token": tok, "feedstock": {"process_temp_c": 70}},
    )
    la = [tuple(v["mutations"]) for v in a["variants"]]
    lb = [tuple(v["mutations"]) for v in b["variants"]]
    assert la != lb, "changing the temperature over HTTP left the ranking identical"


# --------------------------------------------------------------------------
# Read-only endpoints
# --------------------------------------------------------------------------


def test_health_reports_the_truth_about_the_machine(server):
    _srv, port, _state = server
    status, body, _h = call(port, "GET", "/api/health")
    assert status == 200
    assert body["offline_enforced"] is True
    assert body["weights"]["esm2_present"] is True
    assert body["device"]["chosen"]["device"] in ("cuda", "cpu", "none")
    assert body["benchmark"]["freeze_proof_holds"] is True
    assert body["layer_a"]["entry_count"] >= 3
    assert "scorer_versions" in body


def test_scaffolds(server):
    _srv, port, _state = server
    status, body, _h = call(port, "GET", "/api/scaffolds")
    assert status == 200
    ids = [s["id"] for s in body["scaffolds"]]
    # Phase 8 grew the library; the reference has to still be in it.
    assert "ispetase_wt" in ids
    assert 6 <= len(ids) <= 8, ids

    status, one, _h = call(port, "GET", "/api/scaffolds/ispetase_wt")
    assert status == 200
    assert one["catalytic_triad"] == {"S": 160, "D": 206, "H": 237}
    assert one["coverage"] == [29, 290]
    assert "never inferred by aligning" in one["uniprot_note"]


def test_structure_is_served_with_its_hash(server):
    _srv, port, _state = server
    status, raw, headers = call(port, "GET", "/api/scaffolds/ispetase_wt/structure")
    assert status == 200
    assert raw.startswith(b"HEADER")
    assert headers["X-Plastivore-Structure-Sha256"].startswith("08f76ad8")


def test_benchmark_exposes_the_freeze_proof_but_not_the_entries(server):
    """Enough to check the freeze; not enough to assemble the result in the page."""
    _srv, port, _state = server
    status, body, _h = call(port, "GET", "/api/benchmark")
    assert status == 200
    assert body["entry_count"] == 29
    assert body["freeze_proof"]["holds"] is True
    assert body["freeze_proof"]["commit_hash_recorded"] is False
    assert "entries" not in body or not isinstance(body.get("entries"), list)


def test_lca_params_flag_assumptions(server):
    _srv, port, _state = server
    status, body, _h = call(port, "GET", "/api/lca/params")
    assert status == 200
    assert body["assumption_count"] == 2
    assert any(p["is_assumption"] for p in body["parameters"])
    assert any(not p["is_assumption"] for p in body["parameters"])
    assert "midpoint" not in body["headline_annual"]
    assert body["headline_annual"]["low"] == pytest.approx(37_400.0)


def test_provenance_lists_layer_a_entries(server):
    _srv, port, _state = server
    status, body, _h = call(port, "GET", "/api/provenance")
    assert status == 200
    assert body["summary"]["tier"] == "A"
    assert body["entries"]
    for e in body["entries"]:
        assert e["value_sha256"]

    status, verify, headers = call(port, "POST", "/api/provenance/verify")
    assert status == 200
    assert verify["ok"] is True
    assert headers["X-Plastivore-Layer"] == "A-cached"


# --------------------------------------------------------------------------
# Sequence ingestion
# --------------------------------------------------------------------------


def test_non_canonical_residue_is_reported_with_position_and_character(server):
    _srv, port, _state = server
    status, body, _h = call(
        port, "POST", "/api/sequence/ingest",
        {"sequence": "MKTAYIAKQRQISFVKSHFSRQLEEXRLGLIAAALGA"},
    )
    assert status == 400
    assert body["accepted"] is False
    joined = " ".join(body["errors"])
    assert "'X'" in joined and "position 26" in joined


def test_nucleotides_are_identified_not_merely_rejected(server):
    _srv, port, _state = server
    dna = "ATGAAAACCGCATATATCGCAAAACAGCGCCAGATTAGCTTTGTGAAAAGCCATTTTAGC"
    status, body, _h = call(port, "POST", "/api/sequence/ingest", {"sequence": dna})
    assert status == 400
    assert body["detected"] == "DNA"
    assert "Translate it first" in " ".join(body["errors"])


def test_the_known_answer_guard_does_not_fake_a_wait(server):
    """Staging a 7-second progress bar over a cache hit would be dishonest."""
    _srv, port, _state = server
    from plastivore.registry import scaffolds

    seq = scaffolds.get("ispetase_wt").esm_sequence
    status, body, headers = call(
        port, "POST", "/api/sequence/ingest", {"sequence": seq}
    )
    assert status == 200
    assert body["known_answer"] is True
    assert body["scaffold_id"] == "ispetase_wt"
    assert headers["X-Plastivore-Layer"] == "A-cached"
    assert "pretending to wait" in body["message"]


def test_fasta_headers_are_accepted(server):
    _srv, port, _state = server
    from plastivore.registry import scaffolds

    seq = scaffolds.get("ispetase_wt").esm_sequence
    status, body, _h = call(
        port, "POST", "/api/sequence/ingest",
        {"sequence": f">sp|A0A0K8P6T7|PETH_IDESA test\n{seq}"},
    )
    assert status == 200
    assert body["header"].startswith("sp|A0A0K8P6T7")


# --------------------------------------------------------------------------
# Jobs and SSE
# --------------------------------------------------------------------------


def test_sse_stream_replays_and_closes(server):
    """A reconnect must be able to replay, so the ring buffer is real."""
    _srv, port, state = server
    job = state.jobs.create("test")
    job.emit("progress", done=1, total=3)
    job.emit("progress", done=2, total=3)

    conn = http.client.HTTPConnection(HOST, port, timeout=20)
    conn.request("GET", f"/api/jobs/{job.id}/events", headers={"Last-Event-ID": "1"})
    r = conn.getresponse()
    assert r.status == 200
    assert r.getheader("Content-Type").startswith("text/event-stream")

    from plastivore.api.jobs import JobState

    def finish():
        time.sleep(0.2)
        job.emit("progress", done=3, total=3)
        job.set_state(JobState.DONE)

    threading.Thread(target=finish, daemon=True).start()

    chunks = b""
    deadline = time.time() + 15
    while time.time() < deadline and b"event: close" not in chunks:
        line = r.fp.readline()
        if not line:
            break
        chunks += line
    conn.close()

    text = chunks.decode("utf-8", errors="replace")
    assert "id: 2" in text, "replay from Last-Event-ID: 1 should include event 2"
    assert "id: 1" not in text.split("id: 2")[0], "event 1 should not be replayed"
    assert "event: close" in text


def test_job_404(server):
    _srv, port, _state = server
    status, _b, _h = call(port, "GET", "/api/jobs/nosuchjob")
    assert status == 404


# --------------------------------------------------------------------------
# Routing basics
# --------------------------------------------------------------------------


def test_unknown_route_is_404_and_wrong_method_is_405(server):
    _srv, port, _state = server
    assert call(port, "GET", "/api/nope")[0] == 404
    assert call(port, "GET", "/api/design")[0] == 405


def test_root_serves_something_useful_before_the_ui_exists(server):
    _srv, port, _state = server
    status, raw, headers = call(port, "GET", "/")
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert b"PLASTIVORE" in raw


def test_static_path_traversal_is_refused(server):
    _srv, port, _state = server
    status, _b, _h = call(port, "GET", "/../pyproject.toml")
    assert status in (403, 404)


# --------------------------------------------------------------------------
# Strict JSON — the browser's parser, not Python's
# --------------------------------------------------------------------------


def raw_call(port, method, path, body=None):
    """Like `call`, but returns the bytes on the wire without parsing them."""
    conn = http.client.HTTPConnection(HOST, port, timeout=300)
    payload = json.dumps(body).encode() if body is not None else None
    conn.request(
        method, path, body=payload, headers={"Content-Type": "application/json"}
    )
    r = conn.getresponse()
    raw = r.read()
    conn.close()
    return r.status, raw


def _reject(token):
    raise AssertionError(
        f"response contains the bare token {token!r}. Python's json accepts it; "
        f"JSON.parse rejects it outright, so the page throws before rendering."
    )


def strict_loads(raw: bytes):
    """Parse the way a browser does: Infinity, -Infinity and NaN are errors."""
    return json.loads(raw, parse_constant=_reject)


def test_every_endpoint_emits_json_a_browser_can_parse(server):
    """`json.dumps` writes `Infinity`; `JSON.parse` refuses to read it.

    A Python-to-Python test suite is blind to this by construction, which is
    why this test parses the bytes with `parse_constant` armed. `/api/design`
    really did ship `"crowding_distance": Infinity` for the boundary points of
    every Pareto front.
    """
    _srv, port, state = server
    probes = [
        ("GET", "/api/health", None),
        ("GET", "/api/scaffolds", None),
        ("GET", "/api/scaffolds/ispetase_wt", None),
        ("GET", "/api/benchmark", None),
        ("GET", "/api/gate", None),
        ("GET", "/api/lca/params", None),
        ("GET", "/api/provenance", None),
        ("POST", "/api/design", {"top_k": 3}),  # the 409 body counts too
    ]
    if state.token is not None:
        probes.append(
            ("POST", "/api/design", {"top_k": 25, "gate_token": state.token.token})
        )
    for method, path, body in probes:
        _status, raw = raw_call(port, method, path, body)
        strict_loads(raw)  # raises with an explanation if it is not strict JSON


def test_boundary_points_are_named_rather_than_infinite(server):
    """The extreme points of a front are still identifiable after sanitising."""
    _srv, port, state = server
    if state.token is None:
        pytest.skip("gate did not pass; design path is locked by design")
    _s, raw = raw_call(
        port, "POST", "/api/design", {"top_k": 25, "gate_token": state.token.token}
    )
    body = strict_loads(raw)
    for v in body["variants"]:
        assert v["crowding_distance"] is None or isinstance(
            v["crowding_distance"], float
        )
        if v["crowding_distance"] is None:
            assert v["boundary_point"] is True
        else:
            assert v["boundary_point"] is False
    assert any(v["boundary_point"] for v in body["variants"]), (
        "a top-25 shortlist should contain at least one front-1 extreme point"
    )


# --------------------------------------------------------------------------
# The stated expectation has to be one the machine can meet
# --------------------------------------------------------------------------


def test_the_scan_estimate_includes_getting_the_model_onto_the_card():
    """It told a judge "about 3 s" for a scan that took 8.5 s.

    The compute really was 1.8 s; the missing 6.8 s was loading ESM-2, which
    the handler paid on every request because it built a fresh scanner each
    time. The demo script says to state the number out loud before it
    finishes - which only helps if the number is right.
    """
    from plastivore.api.validate import MODEL_LOAD_SECONDS, validate_sequence

    # A real sequence: an all-A string is flagged as nucleotides, correctly.
    seq = (
        "KVFGRCELAAAMKRHGLDNYRGYSLGNWVCAAKFESNFNTQATNRNTDGSTDYGILQINSRWWCNDGRTP"
        "GSRNLCNIPCSALLSSDITASVNCAKKIVSDGNGMNAWVAWRNRCKGTDVQAWIRGCRL"
    )
    cold = validate_sequence(seq, model_resident=False)
    warm = validate_sequence(seq, model_resident=True)

    assert cold.estimated_scan_seconds > warm.estimated_scan_seconds
    assert cold.estimated_scan_seconds - warm.estimated_scan_seconds == pytest.approx(
        MODEL_LOAD_SECONDS
    )
    assert cold.estimated_scan_seconds >= 8.0, (
        "a 129-residue scan on a cold model really takes about 8.5 s"
    )
    assert "onto the card" in " ".join(cold.warnings)
    assert "already resident" in " ".join(warm.warnings)
    assert cold.model_resident is False and warm.model_resident is True


def test_one_scanner_is_reused_for_the_whole_process(server):
    """A fresh ESM2Scanner per request pays 3.4-7.9 s of load every time."""
    _srv, _port, state = server
    a = state.live_scanner()
    b = state.live_scanner()
    assert a is b, "the process must hold ONE scanner"
    # Untouched by this test, so it must not claim residency it does not have.
    assert state.esm_model_resident is (getattr(a, "_model", None) is not None)


# --------------------------------------------------------------------------
# Binding
# --------------------------------------------------------------------------


def test_port_zero_really_means_an_ephemeral_port():
    """`port or SERVER.port` turned 0 into 8765, because `0 or 8765` is 8765.

    The consequence was not a crash. With a demo server already running on the
    default port, this suite's server bound the SAME port, Windows delivered
    the connections to the other process, and the tests quietly asserted
    against someone else's state.
    """
    from plastivore.api.server import make_server
    from plastivore.config import SERVER

    srv = make_server(AppState(), host=HOST, port=0)
    try:
        bound = srv.server_address[1]
        assert bound != SERVER.port
        assert bound > 0
    finally:
        srv.server_close()


def test_a_second_server_on_the_same_port_is_refused_loudly():
    """Starting run.ps1 twice must fail, not shadow the first instance."""
    from plastivore.api.server import make_server

    first = make_server(AppState(), host=HOST, port=0)
    port = first.server_address[1]
    try:
        with pytest.raises(OSError):
            second = make_server(AppState(), host=HOST, port=port)
            second.server_close()
    finally:
        first.server_close()


def test_live_endpoints_contain_no_stringified_python_objects(server):
    """The same check, against what the endpoints really return."""
    import re

    _srv, port, state = server
    suspicious = re.compile(r"^(True|False|None|nan|inf|-inf|<[\w.]+ )")

    def walk(node, path):
        bad = []
        if isinstance(node, dict):
            for k, v in node.items():
                bad += walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node[:80]):
                bad += walk(v, f"{path}[{i}]")
        elif isinstance(node, str) and suspicious.match(node):
            bad.append(f"{path} = {node!r}")
        return bad

    probes = [("GET", "/api/health", None), ("GET", "/api/gate", None),
              ("GET", "/api/lca/params", None), ("GET", "/api/benchmark", None)]
    if state.token is not None:
        probes.append(("POST", "/api/design",
                       {"top_k": 8, "gate_token": state.token.token}))
    offenders = []
    for method, path, body in probes:
        _status, raw = raw_call(port, method, path, body)
        offenders += walk(strict_loads(raw), path)
    assert offenders == [], offenders


def test_no_value_in_any_payload_is_a_stringified_python_object():
    """`default=str` turns a numpy scalar into a STRING instead of failing.

    `numpy.bool_(False)` shipped as `"False"`, and `"False"` is truthy in
    JavaScript, so every variant in the shortlist rendered as the knee of the
    Pareto front. Nothing raised, in Python or in the browser.

    The signature is a JSON string whose content is a Python repr, so that is
    what this looks for.
    """
    import re

    from plastivore.api.routes import finite

    suspicious = re.compile(r"^(True|False|None|nan|inf|-inf|<[\w.]+ )")

    def walk(node, path="") -> list[str]:
        bad = []
        if isinstance(node, dict):
            for k, v in node.items():
                bad += walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node[:50]):
                bad += walk(v, f"{path}[{i}]")
        elif isinstance(node, str) and suspicious.match(node):
            bad.append(f"{path} = {node!r}")
        return bad

    import numpy as np

    payload = finite({
        "b": np.bool_(False), "i": np.int64(7), "f": np.float32(1.5),
        "nested": [{"deep": np.bool_(True)}],
    })
    assert payload["b"] is False and isinstance(payload["b"], bool)
    assert payload["i"] == 7 and isinstance(payload["i"], int)
    assert payload["nested"][0]["deep"] is True
    assert walk(payload) == []
