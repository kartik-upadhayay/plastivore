"""The Layer A / Layer B boundary, enforced.

THIS TEST MAY NOT BE SKIPPED OR MARKED XFAIL TO MAKE A BUILD PASS.

It protects the project's central claim to judges: that the software is live,
not hardcoded. Caching a model's forward pass over a fixed sequence is
engineering; caching an answer to a judge's question is fraud. If this test
goes red, that claim is no longer true.

See docs/architecture/03-live-cached-boundary.md and D-003.
"""

from __future__ import annotations

from dataclasses import fields

import pytest

from plastivore import hashing, version
from plastivore.cache.store import CacheStore, cached, detect_pollution
from plastivore.errors import CachePollutionError
from plastivore.types import FeedstockSpec, Polymer


@pytest.fixture()
def store(tmp_path):
    s = CacheStore(db_path=tmp_path / "cache.db", blob_dir=tmp_path / "blobs")
    yield s
    s.close()


# --------------------------------------------------------------------------
# 1. A FeedstockSpec must never reach the cache
# --------------------------------------------------------------------------


def test_cached_function_taking_a_feedstockspec_is_refused(store):
    @cached("geometry", store=store)
    def scorer(sequence: str, feedstock: FeedstockSpec) -> bytes:
        return b"x"

    with pytest.raises(CachePollutionError) as exc:
        scorer("MKT", FeedstockSpec())

    assert "FeedstockSpec" in str(exc.value)
    # The message has to teach, because the person reading it does not code.
    assert "fraud" in str(exc.value)


def test_feedstockspec_nested_inside_a_container_is_still_found(store):
    @cached("geometry", store=store)
    def scorer(sequence: str, opts: dict) -> bytes:
        return b"x"

    with pytest.raises(CachePollutionError):
        scorer("MKT", {"spec": FeedstockSpec()})

    with pytest.raises(CachePollutionError):
        scorer("MKT", {"nested": [1, [FeedstockSpec()]]})


# --------------------------------------------------------------------------
# 2. Feedstock FIELD NAMES are refused, derived from the class itself
# --------------------------------------------------------------------------


@pytest.mark.parametrize("field_name", sorted(f.name for f in fields(FeedstockSpec)))
def test_every_feedstock_field_name_is_refused_as_a_parameter(field_name, store):
    """Parametrised over the ACTUAL fields of FeedstockSpec.

    This is what makes the check extend automatically: add a field to
    FeedstockSpec and this test covers it on the next run, with no edit here
    and no edit in the cache. A hand-maintained list would drift silently.
    """
    ns: dict = {}
    exec(  # noqa: S102 - building a function with a dynamic parameter name
        f"def scorer(sequence, {field_name}):\n    return b'x'\n", ns
    )
    decorated = cached("geometry", store=store)(ns["scorer"])

    with pytest.raises(CachePollutionError) as exc:
        decorated("MKT", 42)

    assert field_name in str(exc.value)


def test_pollution_check_reads_field_names_off_the_class():
    """The detector must derive names, not carry a copy of them."""
    assert FeedstockSpec.field_names() == frozenset(
        f.name for f in fields(FeedstockSpec)
    )
    # Non-empty, or the check would pass everything.
    assert len(FeedstockSpec.field_names()) >= 9


def test_dict_key_named_after_a_feedstock_field_is_refused():
    offenders = detect_pollution({"opts": {"crystallinity_pct": 30.0}})
    assert offenders
    assert any("crystallinity_pct" in o for o in offenders)


def test_clean_arguments_are_not_flagged():
    """The check must not be so eager that legitimate Layer A work is blocked."""
    assert detect_pollution(
        {
            "sequence_sha256": "abc123",
            "structure_sha256": "def456",
            "chain": "A",
            "augment_eps": 0.0,
            "k_neighbors": 48,
        }
    ) == []


# --------------------------------------------------------------------------
# 3. put() refuses directly -- the decorator is not the only guard
# --------------------------------------------------------------------------


def test_put_refuses_polluted_key_parts_when_called_directly(store):
    with pytest.raises(CachePollutionError):
        store.put(
            "k1",
            b"value",
            scorer="geometry",
            key_parts={"process_temp_c": 50.0},
        )


def test_put_refuses_a_feedstockspec_in_key_parts(store):
    with pytest.raises(CachePollutionError):
        store.put("k2", b"v", scorer="geometry", key_parts={"spec": FeedstockSpec()})


def test_put_refuses_a_non_layer_a_scorer(store):
    """Only pure functions of sequence/structure/weights may be cached."""
    with pytest.raises(CachePollutionError) as exc:
        store.put("k3", b"v", scorer="feedstock_fit", key_parts={})
    assert "not a Layer A scorer" in str(exc.value)


def test_layer_a_and_layer_b_scorers_are_disjoint_and_declared():
    for name in version.LAYER_A_SCORERS:
        assert name in version.SCORER_VERSIONS
    assert "feedstock_fit" not in version.LAYER_A_SCORERS
    assert "lca_monte_carlo" not in version.LAYER_A_SCORERS
    assert "pareto" not in version.LAYER_A_SCORERS


# --------------------------------------------------------------------------
# 4. The cache key must change when the scorer version changes
# --------------------------------------------------------------------------


def test_cache_key_changes_with_scorer_version():
    """Forgetting to bump a version is the one way to make the cache lie."""
    a = hashing.cache_key("geometry", "1.0.0", sequence_sha256="abc")
    b = hashing.cache_key("geometry", "1.0.1", sequence_sha256="abc")
    assert a != b


def test_cache_key_changes_with_every_input():
    base = dict(sequence_sha256="abc", chain="A", augment_eps=0.0)
    k0 = hashing.cache_key("geometry", "1.0.0", **base)
    for changed in (
        {"sequence_sha256": "abd"},
        {"chain": "B"},
        {"augment_eps": 0.05},  # the ProteinMPNN default; must change the key
    ):
        assert hashing.cache_key("geometry", "1.0.0", **{**base, **changed}) != k0


def test_cache_key_is_stable_across_argument_order():
    a = hashing.cache_key("geometry", "1.0.0", x=1, y=2)
    b = hashing.cache_key("geometry", "1.0.0", y=2, x=1)
    assert a == b


def test_scorer_version_raises_rather_than_defaulting():
    """A silent default would be a key that does not change when the code does."""
    with pytest.raises(KeyError):
        version.scorer_version("no_such_scorer")


def test_cached_rejects_a_non_layer_a_scorer_at_decoration_time():
    with pytest.raises(ValueError):
        cached("lca_monte_carlo")


# --------------------------------------------------------------------------
# 5. The cache must actually work, and must tell the truth
# --------------------------------------------------------------------------


def test_round_trip_and_hit_avoids_recomputation(store):
    calls = {"n": 0}

    @cached("geometry", store=store)
    def scorer(sequence_sha256: str) -> bytes:
        calls["n"] += 1
        return b"computed"

    assert scorer("abc") == b"computed"
    assert calls["n"] == 1
    assert scorer("abc") == b"computed"
    assert calls["n"] == 1, "second call should have hit the cache"
    assert scorer("different") == b"computed"
    assert calls["n"] == 2, "a different input must miss"


def test_numpy_round_trip(store):
    np = pytest.importorskip("numpy")

    @cached("mpnn_unconditional", store=store)
    def scorer(structure_sha256: str):
        return np.arange(12, dtype="float32").reshape(3, 4)

    first = scorer("s1")
    second = scorer("s1")
    assert np.array_equal(first, second)
    assert second.shape == (3, 4)
    assert second.dtype == np.float32


def test_purge_removes_the_entry(store):
    key = store.put("k", b"v", scorer="geometry", key_parts={})
    assert key
    assert store.count() == 1
    assert store.purge("k") is True
    assert store.count() == 0
    assert store.get("k") is None


def test_integrity_check_detects_a_blob_changed_underneath_its_key(store):
    store.put("k", b"original", scorer="geometry", key_parts={})
    assert store.verify_integrity() == []

    # Tamper with the blob on disk, leaving the metadata untouched.
    blob = next(store.blob_dir.glob("*.bin"))
    blob.write_bytes(b"tampered")

    problems = store.verify_integrity()
    assert len(problems) == 1
    assert "changed underneath its key" in problems[0]["problem"]
    # A tampered blob must read as a MISS, never as a value.
    assert store.get("k") is None


# --------------------------------------------------------------------------
# 6. The boundary is documented where it is enforced
# --------------------------------------------------------------------------


def test_feedstock_spec_validates_its_own_ranges():
    with pytest.raises(ValueError):
        FeedstockSpec(crystallinity_pct=150.0)
    with pytest.raises(ValueError):
        FeedstockSpec(blend_pet_fraction=1.5)
    # A legitimate spec still constructs.
    assert FeedstockSpec(polymer=Polymer.PET, crystallinity_pct=42.0)
