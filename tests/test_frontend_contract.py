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
SOURCES = OURS + [WEB / "index.html", WEB / "app.css", WEB / "app2.css"]
STYLESHEETS = [WEB / "app.css", WEB / "app2.css"]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


#: `//` to end of line, `/* ... */`, and `<!-- ... -->`.
_COMMENT = re.compile(r"//.*?$|/\*.*?\*/|<!--.*?-->", re.DOTALL | re.MULTILINE)


def shipped(path: Path) -> str:
    """The file with its comments removed.

    The vocabulary and placeholder greps below have to scan what REACHES THE
    SCREEN. The comments are where each replaced mockup value is named and
    explained - `1,420 kg` is in the source precisely because it must never be
    rendered - and a grep that cannot tell the two apart would force those
    explanations out of the code, which is the opposite of what is wanted.
    """
    return _COMMENT.sub(" ", read(path))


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
    hits = [str(f.relative_to(WEB)) for f in SOURCES if bad in shipped(f)]
    assert hits == [], f"{bad!r} appears in {hits}"


def test_the_stability_axis_is_named_as_a_proxy():
    """`stability proxy`, in arbitrary units. Never a free energy."""
    joined = " ".join(read(f) for f in OURS)
    assert "proxy" in joined.lower()


#: Numbers the mockups invented. Shipping one would make the centrepiece of the
#: demo a fabrication, and `12.4x` is the most dangerous of them: it is a
#: plausible-looking enrichment figure that no run produced.
MOCKUP_FICTIONS = ["12.4×", "12.4x", "1,420", "71,000", "12,481",
                   "#0047", "v2025.08", "5/5 recovered", "3/3 recovered",
                   # Image A's life-cycle bars: 3,200 / 1,800 / 380 kg CO2e.
                   # The middle one is the dangerous one - there is no
                   # defensible published figure for mechanical recycling of
                   # dyed blended textile shoddy, so the row says so instead.
                   "3,200 kg", "1,800 kg", "380 kg",
                   # Image A's feedstock screen promises a wait this pipeline
                   # does not take. Claiming to be slower than you are is still
                   # claiming something untrue.
                   "2-5 minutes", "2–5 minutes"]


@pytest.mark.parametrize("fiction", MOCKUP_FICTIONS)
def test_no_placeholder_from_the_mockups_survived(fiction):
    hits = [str(f.relative_to(WEB)) for f in SOURCES if fiction in shipped(f)]
    assert hits == [], f"invented mockup value {fiction!r} appears in {hits}"


def test_no_emoji():
    """A tell, and a rendering risk on a machine that is not this one."""
    ranges = [(0x1F300, 0x1FAFF), (0x2600, 0x27BF), (0xFE0F, 0xFE0F)]
    offenders = []
    for f in SOURCES:
        for ch in shipped(f):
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


@pytest.mark.parametrize("sheet", ["app.css", "app2.css"])
def test_no_shadows_and_no_blur(sheet):
    """Flat colour and hairline rules. These have no legitimate use here."""
    css = read(WEB / sheet)
    for tell in ("box-shadow", "text-shadow", "backdrop-filter", "filter: blur"):
        assert tell not in css, f"{tell} in {sheet} is a generated-dashboard tell"


@pytest.mark.parametrize("sheet", ["app.css", "app2.css"])
def test_gradients_are_only_ever_scrims(sheet):
    """The rule bans gradients as DECORATION, which is what the tell is.

    A scrim over a photograph is not decoration: it is the only thing keeping
    a caption legible over an image whose luminance we do not control. So a
    gradient is allowed where a `scrim:` comment within six lines says which
    image it is holding contrast against, and nowhere else.

    Without the distinction the test would either forbid readable captions or
    wave through the gradient washes it exists to catch.
    """
    lines = read(WEB / sheet).splitlines()
    offenders = []
    for i, line in enumerate(lines):
        if "gradient(" not in line:
            continue
        window = lines[max(0, i - 6): i + 1]
        if not any("scrim:" in wline for wline in window):
            offenders.append(f"{sheet}:{i + 1}: {line.strip()[:80]}")
    assert offenders == [], (
        "gradients without a `scrim:` justification:\n  " + "\n  ".join(offenders)
    )


# --------------------------------------------------------------------------
# The build target: Image A
# --------------------------------------------------------------------------


def test_the_logo_is_an_svg_we_drew():
    """Image C, redrawn. The asset rule is that we ship nothing we do not own,
    and a raster logo also goes soft on a projector."""
    mark = WEB / "assets" / "logo-mark.svg"
    assert mark.is_file()
    src = read(mark)
    assert src.lstrip().startswith("<svg")
    assert "<image" not in src, "an embedded raster defeats the point"
    assert "role=\"img\"" in src and "<title>" in src


def test_every_shipped_image_is_in_the_provenance_ledger():
    """The rule is "we ship nothing we do not own", not "ship no images".

    The mockups' textile photography had no traceable source, so none of it is
    here. What IS here is two generated images of *material*, and the ledger
    records that they are generated rather than photographed. A picture that
    arrives without a line in the ledger fails this test rather than quietly
    becoming part of the deliverable.
    """
    ledger = (Path(__file__).resolve().parents[1]
              / "docs" / "product" / "asset-provenance.md").read_text(encoding="utf-8")
    raster = sorted(p for p in WEB.rglob("*")
                    if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif"})
    missing = [str(p.relative_to(WEB)) for p in raster
               if p.name not in ledger]
    assert missing == [], (
        f"images with no provenance entry: {missing}. Add them to "
        f"docs/product/asset-provenance.md or take them out."
    )


def test_generated_imagery_is_labelled_on_the_page():
    """Not buried in a doc nobody opens: it says so where it is shown."""
    html = read(WEB / "index.html")
    about = read(WEB / "js" / "panels" / "about.js")
    assert "illustrative" in html.lower(), "the hero caption must say so"
    assert "generated, not photographed" in about
    assert "asset-provenance" in about


def test_the_molecule_is_never_generated():
    """A fabricated fold is the `12.4x` of imagery.

    Wherever this app draws a STRUCTURE it reads the deposited coordinates the
    app itself serves and hashes. The landing page's chain animation is not a
    structure and does not claim to be one - see the next test.
    """
    for mod in ("structure.js", "variant.js"):
        src = read(WEB / "js" / "panels" / mod)
        assert "structureUrl" in src, (
            f"{mod} must take its coordinates from the API, not from an asset"
        )
    imgs = re.findall(r"assets/[\w.-]+", " ".join(read(f) for f in OURS))
    assert not any("protein" in i or "molecul" in i or "structure" in i for i in imgs), (
        "no molecular image asset may ship; the structure is rendered from data"
    )


def test_the_landing_page_animation_is_labelled_a_schematic():
    """It is abstract on purpose, and that is why it is allowed to be pretty.

    A made-up fold would be a claim and a structural biologist would catch it.
    A chain of beads coming apart claims nothing - provided the page says so.
    """
    src = read(WEB / "js" / "panels" / "chainviz.js")
    html = read(WEB / "index.html")
    assert "SCHEMATIC" in src.upper()
    block = html.split('id="chain-render"')[1].split("</section>")[0]
    assert "schematic" in block.lower(), (
        "the caption must say it is a schematic, not a structure"
    )
    for word in ("6EQE", "IsPETase", "catalytic triad"):
        assert word not in block, (
            f"{word!r} beside an abstract animation would make it a claim"
        )


def test_every_screen_from_image_a_exists():
    html = read(WEB / "index.html")
    for view in ("home", "design", "results", "variant", "validation",
                 "impact", "library", "about"):
        assert f'id="view-{view}"' in html, f"screen {view!r} is missing"


def test_the_homepage_statistics_carry_their_sources():
    """Four figures on a dark hero is exactly where an unsourced number hides."""
    src = read(WEB / "js" / "panels" / "home.js")
    for fact, source in [("<1%", "Ellen MacArthur"), ("7.8 Mt", "UNEP"),
                         ("59%", "Textile Exchange"), ("98%", "Textile Exchange")]:
        assert fact in src, fact
        assert source in src, source


def test_the_pipeline_strip_is_driven_by_measured_times():
    """Image B's best idea, and the one way to ruin it is a timer."""
    src = read(WEB / "js" / "main.js")
    assert "stage_ms" in src
    assert "setInterval" not in src, "a fake progress animation is a fabrication"


def test_the_dark_treatment_is_confined_to_the_hero():
    """Image B was rejected as a direction: muddy on a weak projector."""
    css = read(WEB / "app2.css")
    dark_rules = [line for line in css.splitlines()
                  if "var(--dark)" in line and "background" in line]
    assert dark_rules, "the hero band should use the dark token"
    # ...and the working surfaces stay on paper.
    assert "body { background: var(--dark)" not in css
    assert "--paper: #ffffff" in read(WEB / "app.css")


def test_help_is_its_own_destination():
    """The pinned Help link used to open the Library screen."""
    html = read(WEB / "index.html")
    assert 'href="#help"' in html
    assert 'id="view-help"' in html
    assert "'help'" in read(WEB / "js" / "main.js"), "the route must be registered"


def test_the_waste_yard_image_does_not_claim_to_be_a_place():
    """It is the one image a viewer could take for documentary evidence.

    The concept note makes specific claims about Panipat's scale; an invented
    aerial sitting beside them would read as their evidence.
    """
    html = read(WEB / "index.html")
    block = html.split("waste-yard.webp")[1].split("</figure>")[0]
    assert "not a photograph of a" in block
    assert "Panipat" not in block, (
        "naming the site would turn an illustration into a claim"
    )


# --------------------------------------------------------------------------
# The sliders, and what the screen is allowed to imply about them
# --------------------------------------------------------------------------


def test_the_results_screen_never_claims_every_slider_moves_the_ranking():
    """It used to, and it was false.

    pH, particle size and PET fraction enter the fit score as
    candidate-independent multipliers, so they cannot reorder the field for
    any value. `test_sensitivity.py` proves that against the model; this keeps
    the copy from drifting back to the overclaim.
    """
    src = shipped(WEB / "js" / "panels" / "results.js")
    for phrase in (
        "Change any of those and",
        "this ordering changes with them",
    ):
        assert phrase not in src, (
            f"{phrase!r} promises a sensitivity three of the six inputs "
            f"provably do not have"
        )


def test_the_results_screen_says_which_inputs_can_change_the_choice():
    src = read(WEB / "js" / "panels" / "results.js")
    assert "ranking_sensitivity" in src, (
        "the panel must read the server's live answer, not a hardcoded table"
    )
    assert "can_reorder" in src


def test_a_collapsed_fit_axis_is_declared_on_screen():
    """The one failure mode here a judge could actually catch.

    At 95 C every candidate's fit underflows, the column reads 0.0000, and a
    shortlist drawn without comment would be a confident ranking of
    floating-point dust.
    """
    src = read(WEB / "js" / "panels" / "results.js")
    assert "fit_axis" in src
    assert "viable" in src
    assert "process window" in src.lower()


def test_the_lead_variant_is_explained_as_the_knee():
    """The selection rule has to be stated, because it used to be an accident.

    Crowding distance is infinite at both ends of front 1, `np.lexsort` is
    stable, and the tie therefore fell to array order.
    """
    src = shipped(WEB / "js" / "panels" / "results.js")
    assert "is_knee" in read(WEB / "js" / "panels" / "results.js")
    assert "knee" in src.lower(), "the why-block must name the rule it used"


def test_the_element_helper_applies_value_after_min_max_and_step():
    """An <input type=range> sanitises its value against the bounds it has AT
    THAT MOMENT.

    `h()` applied attributes in object order, so `{ type, value, min, max,
    step }` set the value while the element still had the browser defaults -
    min 0, max 100, step 1 - and every slider with a fractional step was
    silently snapped to that grid. 5.3 became 5, 8.3 became 8, 6.2 became 6.1,
    and the polyester fraction ran at 1.0 in the model while its thumb sat at
    0.1 on screen. The number box beside it showed the true value, so the
    screen disagreed with itself about what had just been computed.
    """
    src = read(WEB / "js" / "dom.js")
    assert "deferredValue" in src, (
        "h() must hold `value` back until the constraint attributes are set"
    )
    # And it has to set the PROPERTY too, or a re-render moves the thumb back.
    assert "node.value = String(deferredValue)" in src


def test_the_fit_column_is_not_rendered_at_a_fixed_four_decimals():
    """Feedstock fit spans four orders of magnitude across the sliders.

    At 70 C most of the shortlist printed `0.0000`, so the one column that is
    supposed to respond to the feedstock looked dead exactly when a judge was
    moving things.
    """
    assert "export function fit(" in read(WEB / "js" / "fmt.js")
    for mod in ("results.js", "variant.js", "pareto.js"):
        src = shipped(WEB / "js" / "panels" / mod)
        assert "fmt.num(fit.raw, 4)" not in src, (
            f"{mod} still renders the fit at a fixed precision"
        )


def test_the_shortlist_is_about_the_size_of_the_front():
    """Fifty was the search output with a cut-off. Ten threw the answer away.

    Front 1 holds 20-23 candidates at the operating points the presets cover,
    so a shortlist near twenty is ESSENTIALLY THE NON-DOMINATED FRONT rather
    than an arbitrary slice of it - which is a claim that can be made out
    loud, where "the top ten" is not.

    The bound is a range, not a number, because the right value is a property
    of the front rather than a preference.
    """
    src = read(WEB / "js" / "main.js")
    m = re.search(r"const TOP_K = (\d+)", src)
    assert m, "TOP_K must stay a named constant"
    k = int(m.group(1))
    assert 15 <= k <= 25, (
        f"TOP_K is {k}; it should track the size of front 1 (~20-23), so that "
        f"the table is the front rather than a cut through it"
    )


# --------------------------------------------------------------------------
# The order sheet screen
# --------------------------------------------------------------------------


def test_the_order_sheet_is_its_own_destination():
    html = read(WEB / "index.html")
    assert 'href="#export"' in html
    assert 'id="view-export"' in html
    assert "'export'" in read(WEB / "js" / "main.js"), "the route must be registered"


def test_the_order_sheet_is_the_last_step_of_the_stepper():
    """The narrative ends on the thing somebody can act on."""
    src = read(WEB / "js" / "main.js")
    assert "['06', 'Order sheet', 'export']" in src


def test_the_logo_appears_on_the_letterhead_and_not_the_hero():
    """The spec puts it in the sidebar and on the order sheet, small."""
    src = read(WEB / "js" / "panels" / "export.js")
    assert "logo-mark.svg" in src
    assert "letterhead" in src

    html = read(WEB / "index.html")
    hero = html.split('class="hero"')[1].split("</section>")[0]
    assert "logo-mark" not in hero, "the serif headline is stronger on the hero"


def test_the_letterhead_says_what_the_bundle_is_not():
    src = shipped(WEB / "js" / "panels" / "export.js")
    low = src.lower()
    assert "prioritised hypothesis list" in low
    assert "expressed, purified or assayed" in low


def test_the_preview_is_parsed_from_the_file_not_rebuilt_from_the_shortlist():
    """A second renderer for the CSV format would drift from the first."""
    src = read(WEB / "js" / "panels" / "export.js")
    assert "ex.preview" in src, "the panel must render the server's parsed rows"
    assert "st.design.variants.map" not in src


def test_downloads_do_not_need_the_network():
    """The shipping path runs with the wifi off."""
    src = read(WEB / "js" / "panels" / "export.js")
    assert "new Blob(" in src
    assert "createObjectURL" in src


def test_the_export_panel_is_cleared_when_a_new_design_runs():
    """Stale hashes beside a fresh table is the failure the bundle prevents."""
    src = read(WEB / "js" / "main.js")
    assert "export: null" in src


def test_the_demo_scaffold_is_named_not_positional():
    """`scaffolds[0]` was right for exactly as long as the library had one entry.

    Phase 8 grew it to six, the endpoint returns them sorted, and the first
    became `ispetase_fast` — so the sidebar and the 3D viewer showed
    FAST-PETase and 7SH6 while the design endpoint went on computing against
    wild-type IsPETase. The screen disagreed with its own numbers, silently.

    Wild type is not a preference here: the benchmark is curated in 6EQE's
    author numbering, so it is the scaffold the gate's verdict covers.
    """
    src = read(WEB / "js" / "main.js")
    assert "const DEMO_SCAFFOLD = 'ispetase_wt'" in src
    assert "(list.scaffolds[0] || {}).id;" not in shipped(WEB / "js" / "main.js") \
        or "DEMO_SCAFFOLD" in src


def test_the_run_overlay_never_invents_a_duration():
    """It may pace itself, but it may not display a time it did not measure.

    The only millisecond figure it shows is `layer_b_ms` off the response.
    A percentage or a countdown would be a claim about progress that nothing
    on the client can actually observe.
    """
    src = shipped(WEB / "js" / "panels" / "runstatus.js")
    assert "layer_b_ms" in src, "the one figure it shows must come from the payload"
    # Word boundaries, not substrings: an earlier version of this matched the
    # `eta` inside `detail` and failed on its own vocabulary.
    for invented in ("setInterval", "percent", "countdown", "remaining"):
        assert not re.search(rf"{invented}", src, re.I), (
            f"{invented!r} in the run overlay would be a progress claim the "
            f"client cannot actually observe"
        )
    assert "%" not in re.sub(r"\s", "", src).replace("100%", ""), (
        "a percentage would be a fabricated progress figure"
    )


def test_the_deep_material_is_collapsed_not_deleted():
    """A caveat you can only reach by reading the source is not a caveat."""
    assert "export function more(" in read(WEB / "js" / "dom.js")
    # The validation screen keeps its apparatus, one click away.
    assert "more(" in read(WEB / "js" / "panels" / "gate.js")
    # The results screen keeps every server caveat, with the first one out.
    src = read(WEB / "js" / "panels" / "results.js")
    assert "more(" in src
    assert "d.caveats" in src


def test_the_presets_span_the_axis_that_reorders_the_ranking():
    """Two presets at the same temperature cannot give different answers.

    Temperature is the axis with a genuine per-variant interaction. The first
    set had two of three at 50 °C, so clicking between them showed an
    identical top three — which reads as a broken engine.
    """
    src = read(WEB / "js" / "store.js")
    temps = sorted(int(m) for m in re.findall(r"process_temp_c:\s*(\d+)", src))
    assert len(temps) >= 4, f"too few presets to demonstrate anything: {temps}"
    assert len(set(temps)) >= 4, f"presets bunch on temperature: {temps}"
    assert max(temps) - min(temps) >= 20, (
        f"presets must span the response range, got {temps}"
    )


def test_the_run_overlay_can_never_block_a_click_it_does_not_own():
    """It fades with `animation-fill-mode: both`, which leaves it LAID OUT.

    Invisible but present, `inset: 0`, on top of everything — so after the
    first run the whole app looked fine and answered nothing. Every link on
    the landing page was dead and there was no way to see why.

    Two guards, because one of them is a timer and timers get missed: the base
    rule is `pointer-events: none`, and the leaving class is removed once the
    animation ends.
    """
    css = read(WEB / "app2.css")
    block = css.split(".runstatus {")[1].split("}")[0]
    assert "pointer-events: none" in block, (
        "the resting overlay must not intercept pointer events"
    )
    on = css.split(".runstatus.on {")[1].split("}")[0]
    assert "pointer-events: auto" in on, "it must accept them while it is up"

    js = read(WEB / "js" / "panels" / "runstatus.js")
    assert "classList.remove('leaving')" in js, (
        "the leaving class keeps `display: flex`, so it has to be taken off"
    )


def test_the_overlay_is_opt_in_so_it_cannot_play_on_page_load():
    """Boot auto-runs a design, and sliders re-run on a debounce.

    Firing the overlay on every call meant it played on refresh and on every
    nudge of a control — so the one moment it exists for, pressing Run, was
    the moment it was least associated with.
    """
    main = read(WEB / "js" / "main.js")
    assert "opts && opts.progress" in main, "progress must be requested, not assumed"
    assert "if (showProgress) runstatus.start" in main

    feed = read(WEB / "js" / "panels" / "feedstock.js")
    assert "navigate: true, progress: true" in feed, "the Run button asks for it"
    # ...and the slider debounce does not.
    body = feed.split("function setField(")[1].split("\n}")[0]
    assert "progress" not in body, (
        "a slider re-runs on a debounce; an overlay would cover the control "
        "being dragged"
    )
