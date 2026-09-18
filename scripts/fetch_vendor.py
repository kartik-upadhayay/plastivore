"""Fetch the web assets that must be on disk before the venue.

    .venv\\Scripts\\python.exe scripts\\fetch_vendor.py

RUN THIS WHILE INTERNET IS AVAILABLE. Nothing on the shipping path may touch
the network, so every one of these files has to be local before the demo.
scripts/preflight.py asserts they are present.

Fetches:
    web/vendor/3Dmol-min.js         the 3D viewer, vendored not CDN-loaded
    web/vendor/fonts/*.woff2        three self-hosted faces
    web/vendor/fonts/OFL-*.txt      the licence text for each family
    web/vendor/MANIFEST.json        resolved versions, sha256 and byte length

Versions are RESOLVED from the registry at run time and then recorded in
MANIFEST.json, rather than hardcoded here. A hardcoded version that 404s is
worse than no pin, because the person running this cannot debug it. After the
first successful run, MANIFEST.json is the pin: re-running verifies against it
and refuses to silently swap a file for a different one.

Safe to re-run. Exits 0, or prints a numbered problem list and exits 1.
stdlib only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "web" / "vendor"
FONTS = VENDOR / "fonts"
MANIFEST = VENDOR / "MANIFEST.json"

TIMEOUT = 60
UA = "PLASTIVORE-asset-fetch/1.0 (offline demo build)"

# Three faces, each with a job. Deliberately NOT one generic sans everywhere:
# that is the single strongest tell that a UI was machine-generated.
#
#   editorial serif  Source Serif 4   headings
#   workhorse sans   IBM Plex Sans    UI  (deliberately not Inter or Geist)
#   true mono        IBM Plex Mono    sequences and hashes; tabular figures
#
# All three are SIL Open Font License 1.1, so they are redistributable with
# the licence file alongside. Served from jsDelivr's @fontsource packages,
# which repackage the upstream fonts with predictable paths.
FONT_FAMILIES = {
    "source-serif-4": {
        "display": "Source Serif 4",
        "role": "editorial serif, headings",
        "weights": [400, 600],
        "licence": "OFL-1.1",
    },
    "ibm-plex-sans": {
        "display": "IBM Plex Sans",
        "role": "workhorse sans, UI",
        "weights": [400, 500, 600],
        "licence": "OFL-1.1",
    },
    "ibm-plex-mono": {
        "display": "IBM Plex Mono",
        "role": "true mono, sequences and hashes",
        "weights": [400, 500],
        "licence": "OFL-1.1",
    },
}

NPM_LATEST = "https://registry.npmjs.org/{pkg}/latest"
JSDELIVR = "https://cdn.jsdelivr.net/npm/{pkg}@{ver}/{path}"

problems: list[str] = []


def ctx() -> ssl.SSLContext:
    return ssl.create_default_context()


def get(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx()) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        problems.append(f"HTTP {e.code} for {url}")
    except urllib.error.URLError as e:
        problems.append(f"cannot reach {url}: {e.reason}. Are you online?")
    except (OSError, ssl.SSLError) as e:
        problems.append(f"network error for {url}: {e}")
    return None


def resolve_version(pkg: str) -> str | None:
    raw = get(NPM_LATEST.format(pkg=pkg))
    if raw is None:
        return None
    try:
        return json.loads(raw)["version"]
    except (json.JSONDecodeError, KeyError) as e:
        problems.append(f"cannot read version for {pkg}: {e}")
        return None


def save(dest: Path, raw: bytes, entries: dict, key: str, source: str,
         extra: dict | None = None) -> None:
    """Write, unless a manifest entry already records different bytes."""
    digest = hashlib.sha256(raw).hexdigest()
    prior = (load_manifest() or {}).get("assets", {}).get(key)
    if prior and prior.get("sha256") not in (None, digest) and dest.exists():
        problems.append(
            f"{key}: on-disk file is pinned to sha256 {prior['sha256'][:16]}... "
            f"but the download is {digest[:16]}.... Refusing to swap it silently. "
            f"Delete web/vendor/MANIFEST.json to re-pin deliberately."
        )
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    entries[key] = {
        "path": dest.relative_to(ROOT).as_posix(),
        "sha256": digest,
        "bytes": len(raw),
        "source": source,
        **(extra or {}),
    }
    print(f"  ok  {len(raw):>9,} B  {dest.relative_to(ROOT).as_posix()}")


def load_manifest() -> dict | None:
    if not MANIFEST.exists():
        return None
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def fetch_3dmol(entries: dict) -> None:
    print("\n3Dmol.js  (BSD-3-Clause) -- vendored, never CDN-loaded")
    ver = resolve_version("3dmol")
    if ver is None:
        return
    print(f"  resolved version {ver}")
    got = False
    for path in ("build/3Dmol-min.js", "build/3Dmol.min.js"):
        raw = get(JSDELIVR.format(pkg="3dmol", ver=ver, path=path))
        if raw:
            save(VENDOR / "3Dmol-min.js", raw, entries, "3dmol",
                 JSDELIVR.format(pkg="3dmol", ver=ver, path=path),
                 {"version": ver, "licence": "BSD-3-Clause"})
            got = True
            break
    if not got:
        problems.append(
            "could not fetch a 3Dmol build. The 3D viewer is on the CUT LIST, so "
            "this is not fatal: the SVG sequence track is the fallback and is built "
            "first for exactly this reason."
        )
        return

    # We ship nothing we do not own, and that applies to the viewer as much as
    # to the fonts. A bundled library without its licence text does not ship.
    for lic in ("LICENSE", "LICENSE.txt", "LICENSE.md", "LICENCE"):
        raw = get(JSDELIVR.format(pkg="3dmol", ver=ver, path=lic))
        if raw:
            save(VENDOR / "LICENSE-3Dmol.txt", raw, entries, "licence-3dmol",
                 JSDELIVR.format(pkg="3dmol", ver=ver, path=lic),
                 {"licence": "BSD-3-Clause"})
            break
    else:
        problems.append(
            "3Dmol: could not fetch the licence text. Fetch it by hand from "
            "https://github.com/3dmol/3Dmol.js and save it as "
            "web/vendor/LICENSE-3Dmol.txt, or drop the viewer -- the SVG "
            "sequence track already covers the fallback."
        )


def fetch_fonts(entries: dict) -> None:
    print("\nFonts  (SIL OFL 1.1) -- self-hosted, no web-font fetch at run time")
    for fam, meta in FONT_FAMILIES.items():
        pkg = f"@fontsource/{fam}"
        ver = resolve_version(pkg)
        if ver is None:
            continue
        print(f"  {meta['display']}  v{ver}  -- {meta['role']}")
        for w in meta["weights"]:
            rel = f"files/{fam}-latin-{w}-normal.woff2"
            url = JSDELIVR.format(pkg=pkg, ver=ver, path=rel)
            raw = get(url)
            if raw:
                save(FONTS / f"{fam}-{w}.woff2", raw, entries, f"{fam}-{w}", url,
                     {"version": ver, "weight": w, "family": meta["display"],
                      "licence": meta["licence"], "role": meta["role"]})
        for lic in ("LICENSE", "LICENSE.txt", "LICENSE.md"):
            raw = get(JSDELIVR.format(pkg=pkg, ver=ver, path=lic))
            if raw:
                save(FONTS / f"OFL-{fam}.txt", raw, entries, f"licence-{fam}",
                     JSDELIVR.format(pkg=pkg, ver=ver, path=lic),
                     {"licence": meta["licence"]})
                break
        else:
            problems.append(
                f"{meta['display']}: could not fetch the licence text. We ship "
                "nothing we do not own -- a face whose licence file is not "
                "bundled must not ship. Fetch it by hand or drop the face."
            )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true",
                    help="check what is on disk against MANIFEST.json; no download")
    args = ap.parse_args()

    if args.verify:
        man = load_manifest()
        if not man:
            print("REFUSED: no web/vendor/MANIFEST.json; nothing has been fetched yet",
                  file=sys.stderr)
            raise SystemExit(1)
        bad = 0
        for key, a in sorted(man.get("assets", {}).items()):
            p = ROOT / a["path"]
            if not p.exists():
                print(f"  MISSING   {a['path']}")
                bad += 1
                continue
            d = hashlib.sha256(p.read_bytes()).hexdigest()
            ok = d == a["sha256"]
            print(f"  {'ok      ' if ok else 'CHANGED '}  {a['path']}")
            bad += 0 if ok else 1
        print(f"\n{'VERIFY OK' if not bad else f'{bad} problem(s)'}")
        raise SystemExit(0 if not bad else 1)

    print("Fetching offline web assets. Run this while you have internet.")
    entries: dict = dict((load_manifest() or {}).get("assets", {}))

    fetch_3dmol(entries)
    fetch_fonts(entries)

    if entries:
        VENDOR.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_bytes((json.dumps(
            {
                "note": (
                    "Resolved versions and hashes for vendored web assets. This "
                    "file is the pin: re-running fetch_vendor.py verifies against "
                    "it and refuses to swap a file for different bytes."
                ),
                "assets": entries,
            },
            indent=2, sort_keys=True) + "\n").encode("utf-8"))
        print(f"\nwrote  {MANIFEST.relative_to(ROOT).as_posix()}  "
              f"({len(entries)} assets)")

    if problems:
        print(f"\n{len(problems)} PROBLEM(S):", file=sys.stderr)
        for i, p in enumerate(problems, 1):
            print(f"  {i}. {p}", file=sys.stderr)
        print("\nNothing here is fatal on its own. Report the list; do not "
              "retry blindly.", file=sys.stderr)
        raise SystemExit(1)

    print("\nALL ASSETS PRESENT")


if __name__ == "__main__":
    main()
