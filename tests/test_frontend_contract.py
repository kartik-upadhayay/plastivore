"""The frontend rules, made enforceable rather than aspirational.

These are grep-shaped tests on purpose. `docs/architecture/05-frontend.md` says
`fmt.js` is the only number formatter and that "a grep for direct number
formatting elsewhere is a complete audit" - so here is that grep, wired to the
suite, where it fails loudly instead of depending on anyone remembering.

There is no build step (D-010), so there is no bundler to catch a mistyped
import path or a font that was never vendored. A broken relative path is a
blank page at the venue, and these tests are the only thing standing between
that and a live demo.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "web"
JS = sorted(WEB.rglob("*.js"))
OURS = [f for f in JS if "vendor" not in f.parts]
SOURCES = OURS + [WEB / "index.html", WEB / "app.css"]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# fmt.js is the only number formatter
# --------------------------------------------------------------------------

RAW_FORMATTER = re.compile(r"\.(toFixed|toLocaleString|toPrecision|toExponential)\(")


def test_no_unmarked_number_formatting_outside_fmt():
    """Every display number goes through `fmt`.

    A raw formatter is allowed only for SVG coordinates and form-control
    values, and only with a `raw-number:` comment within three lines saying
    which. One module means interval-only rendering is enforceable.
    """
    offenders = []
    for f in OURS:
        if f.name == "fmt.js":
            continue
        lines = read(f).splitlines()
        for i, line in enumerate(lines):
            if not RAW_FORMATTER.search(line):
                continue
            window = lines[max(0, i - 3): i + 1]
            if not any("raw-number:" in w for w in window):
                offenders.append(f"{f.relative_to(WEB)}:{i + 1}: {line.strip()}")
    assert offenders == [], (
        "raw number formatting outside fmt.js without a `raw-number:` "
        "justification:\n  " + "\n  ".join(offenders)
    )


def test_fmt_refuses_to_produce_a_midpoint():
    """The JS mirror of `Interval.__getattr__`."""
    src = read(WEB / "js" / "fmt.js")
    assert "FORBIDDEN" in src
    for word in ("midpoint", "centre", "average", "mean"):
        assert f"'{word}'" in src, f"{word!r} is not in the forbidden set"
    assert "new Proxy" in src, "the guard must intercept access, not merely omit the key"


def test_interval_rendering_has_no_single_number_form():
    """`fmt.interval` takes no option that collapses the range."""
    src = read(WEB / "js" / "fmt.js")
    body = src.split("export function interval(")[1].split("\n}")[0]
    assert "DASH" in body, "an interval must render as low - high"
    assert "p50" not in body, "the Monte Carlo median is not an interval's value"


# --------------------------------------------------------------------------
# Language that must never ship
# --------------------------------------------------------------------------

FORBIDDEN_STRINGS = [
    "kcal/mol",     # ours is not a force field
    "ddG",
    "ΔΔG",
    "Rosetta",      # we do not use it
]


@pytest.mark.parametrize("bad", FORBIDDEN_STRINGS)
def test_forbidden_vocabulary_is_absent(bad):
    hits = [str(f.relative_to(WEB)) for f in SOURCES if bad in read(f)]
    assert hits == [], f"{bad!r} appears in {hits}"


def test_the_stability_axis_is_named_as_a_proxy():
    """`stability proxy`, in arbitrary units. Never a free energy."""
    joined = " ".join(read(f) for f in OURS)
    assert "proxy" in joined.lower()


#: Numbers the mockups invented. Shipping one would make the centrepiece of the
#: demo a fabrication, and `12.4x` is the most dangerous of them: it is a
#: plausible-looking enrichment figure that no run produced.
MOCKUP_FICTIONS = ["12.4×", "12.4x", "1,420", "71,000", "12,481",
                   "#0047", "v2025.08", "5/5 recovered", "3/3 recovered"]


@pytest.mark.parametrize("fiction", MOCKUP_FICTIONS)
def test_no_placeholder_from_the_mockups_survived(fiction):
    hits = [str(f.relative_to(WEB)) for f in SOURCES if fiction in read(f)]
    assert hits == [], f"invented mockup value {fiction!r} appears in {hits}"


def test_no_emoji():
    """A tell, and a rendering risk on a machine that is not this one."""
    ranges = [(0x1F300, 0x1FAFF), (0x2600, 0x27BF), (0xFE0F, 0xFE0F)]
    offenders = []
    for f in SOURCES:
        for ch in read(f):
            if any(lo <= ord(ch) <= hi for lo, hi in ranges):
                offenders.append(f"{f.relative_to(WEB)}: {ch!r}")
                break
    assert offenders == [], offenders


# --------------------------------------------------------------------------
# Nothing may reach the network
# --------------------------------------------------------------------------

def test_no_remote_asset_is_referenced():
    """The shipping path runs with the wifi off.

    The SVG namespace URI is not a fetch and is the one permitted exception.
    """
    allowed = {"http://www.w3.org/2000/svg"}
    pattern = re.compile(r"https?://[^\s'\"()]+")
    offenders = []
    for f in SOURCES:
        for url in pattern.findall(read(f)):
            if url.rstrip(".,;") not in allowed:
                offenders.append(f"{f.relative_to(WEB)}: {url}")
    assert offenders == [], (
        "remote references would fail with the wifi off:\n  " + "\n  ".join(offenders)
    )


# --------------------------------------------------------------------------
# There is no bundler, so nothing else checks these paths
# --------------------------------------------------------------------------

IMPORT = re.compile(r"""(?:^|\s)(?:import|export)[^'"\n]*?from\s+['"]([^'"]+)['"]""",
                    re.MULTILINE)


def test_every_relative_import_resolves():
    broken = []
    for f in OURS:
        for spec in IMPORT.findall(read(f)):
            if not spec.startswith("."):
                broken.append(f"{f.relative_to(WEB)}: bare specifier {spec!r} "
                              f"(there is no import map and no bundler)")
                continue
            target = (f.parent / spec).resolve()
            if not target.is_file():
                broken.append(f"{f.relative_to(WEB)}: {spec} -> missing")
    assert broken == [], "\n  ".join([""] + broken)


def test_every_asset_referenced_by_the_page_exists():
    html = read(WEB / "index.html")
    css = read(WEB / "app.css")
    refs = set(re.findall(r'(?:src|href)="([^"#?]+)"', html))
    refs |= set(re.findall(r"url\(['\"]?([^'\"()]+)['\"]?\)", css))
    # No whitespace in the capture: a path, not a sentence containing one.
    refs |= set(re.findall(r"""['"]((?:vendor|js)/[^'"\s]+)['"]""", " ".join(
        read(f) for f in OURS)))
    missing = [r for r in sorted(refs)
               if not r.startswith(("data:", "http", "/api/", "#"))
               and not (WEB / r).is_file()]
    assert missing == [], f"referenced but not on disk: {missing}"


def test_the_three_faces_are_vendored():
    """Self-hosted, or the typographic signal is lost the moment wifi is off."""
    for name in ("source-serif-4-400", "source-serif-4-600",
                 "ibm-plex-sans-400", "ibm-plex-sans-500", "ibm-plex-sans-600",
                 "ibm-plex-mono-400", "ibm-plex-mono-500"):
        assert (WEB / "vendor" / "fonts" / f"{name}.woff2").is_file(), name
    css = read(WEB / "app.css")
    assert css.count("@font-face") == 7


# --------------------------------------------------------------------------
# The rules the panels themselves must keep
# --------------------------------------------------------------------------

def test_the_results_renderer_refuses_without_caveats():
    """Not "hides the block" - refuses, and says why."""
    src = read(WEB / "js" / "panels" / "results.js")
    assert "caveats.length === 0" in src
    assert "Refusing to render" in src


def test_the_header_strip_is_in_the_static_markup():
    """It must not depend on a panel having rendered to appear."""
    html = read(WEB / "index.html")
    assert 'id="chip-a"' in html and 'id="chip-b"' in html
    assert "LAYER A" in html and "LAYER B" in html


def test_the_design_tokens_match_the_submitted_concept_note():
    """Drift away from the document already in the judges' hands is the risk."""
    note = (Path(__file__).resolve().parents[1]
            / "docs" / "product" / "concept-note.html").read_text(encoding="utf-8")
    css = read(WEB / "app.css")
    for token in ("--ink:#14201c", "--ink-soft:#4a5b55", "--ink-faint:#7b8a85",
                  "--accent:#0d5c4a", "--accent-soft:#e6f2ee",
                  "--accent-line:#bcd9d0", "--amber:#8a5a12",
                  "--amber-soft:#fdf4e3", "--rule:#dfe6e3", "--paper:#ffffff"):
        name, value = token.split(":")
        assert token in note.replace(" ", ""), f"{token} is not in the concept note"
        assert f"{name}: {value}" in css, f"{token} is not carried into app.css"


def test_no_shadows_or_gradients():
    css = read(WEB / "app.css")
    for tell in ("box-shadow", "text-shadow", "linear-gradient",
                 "radial-gradient", "backdrop-filter"):
        assert tell not in css, f"{tell} is a generated-dashboard tell"
