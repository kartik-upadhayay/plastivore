"""Fetch experimentally solved PDB structures for the scaffold library.

    .venv\\Scripts\\python.exe scripts\\fetch_structures.py

RUN THIS WHILE INTERNET IS AVAILABLE. Venue wifi is not a dependency.

PDB coordinate data is public domain (CC0 1.0). No structure prediction is
performed anywhere in this project: experimentally solved structures only.

For every structure it writes the RAW BYTES to data/structures/<id>.pdb and
records the sha256. It does NOT normalise, renumber or clean the file --
the bytes that were hashed are the bytes that are used. Any cleaning belongs
in the parser, in memory, where it is visible in code. A structure silently
rewritten on ingest breaks its hash, and a hash that does not match its file
is indistinguishable from tampering.

It then REPORTS what it actually downloaded: title, method, resolution,
chains, resolved CA per chain, and the author numbering range. That report is
the point. A PDB ID taken from a paper can be wrong, and an unverified
numbering map produces plausible garbage rather than an error (D-005), so the
script tells you what arrived instead of assuming.

Nothing here writes data/scaffolds/library.json. Admission to the library
needs a VERIFIED numbering map and at least one citation, per
docs/science/scaffold-curation.md. An entry that cannot be verified is
dropped, not shipped with verified: false.

Safe to re-run. Existing files are hash-checked, never silently overwritten.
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
DEST = ROOT / "data" / "structures"
MANIFEST = DEST / "MANIFEST.json"

URL = "https://files.rcsb.org/download/{pdb_id}.pdb"
TIMEOUT = 60
UA = "PLASTIVORE-structure-fetch/1.0 (offline demo build)"

# Every ID below was read from a source, not recalled. `expect` is a substring
# the TITLE or COMPND should contain; a mismatch is REPORTED, not fatal, because
# the report is how a wrong ID gets caught.
WANTED = [
    {"id": "6EQE", "expect": "petase",   "why": "IsPETase. The primary scaffold. Already in the repo; re-fetched only to confirm the bytes match.", "priority": "have"},
    {"id": "4EB0", "expect": "cutinase", "why": "Leaf-branch compost cutinase (LCC) wild type. The second scaffold: the benchmark's LCC entries stay INELIGIBLE until this has a verified numbering map. ID from recall, so the report below is the check.", "priority": "wanted"},
    {"id": "7SH6", "expect": "petase",   "why": "FAST-PETase. ID stated in the review 10.3389/fbioe.2023.1263996.", "priority": "optional"},
    {"id": "7QVH", "expect": "petase",   "why": "HotPETase. ID stated in the review 10.3389/fbioe.2023.1263996.", "priority": "optional"},
    {"id": "6IJ6", "expect": "petase",   "why": "IsPETase variant. ID stated in the review 10.3389/fbioe.2023.1263996.", "priority": "optional"},
    {"id": "8GU5", "expect": "petase",   "why": "IsPETase. ID stated in the review 10.3389/fbioe.2023.1263996.", "priority": "optional"},
]

THREE_TO_ONE = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C",
    "GLN": "Q", "GLU": "E", "GLY": "G", "HIS": "H", "ILE": "I",
    "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F", "PRO": "P",
    "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}

problems: list[str] = []


def get(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(
            req, timeout=TIMEOUT, context=ssl.create_default_context()
        ) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            problems.append(
                f"{url} -> HTTP 404. That PDB ID does not exist. Do NOT guess a "
                f"replacement: a wrong structure yields plausible garbage."
            )
        else:
            problems.append(f"HTTP {e.code} for {url}")
    except urllib.error.URLError as e:
        problems.append(f"cannot reach {url}: {e.reason}. Are you online?")
    except (OSError, ssl.SSLError) as e:
        problems.append(f"network error for {url}: {e}")
    return None


def describe(raw: bytes) -> dict:
    """What actually arrived. stdlib parsing of the records we rely on."""
    text = raw.decode("utf-8", errors="replace")
    title, compnd, method, resolution = [], [], None, None
    chains: dict[str, list[int]] = {}
    seqs: dict[str, list[str]] = {}
    hetnames: set[str] = set()

    for line in text.splitlines():
        rec = line[:6]
        if rec == "TITLE ":
            title.append(line[10:].strip())
        elif rec == "COMPND":
            compnd.append(line[10:].strip())
        elif rec == "EXPDTA":
            method = line[10:].strip()
        elif line.startswith("REMARK   2 RESOLUTION"):
            resolution = line[22:].strip()
        elif rec == "HETNAM":
            hetnames.add(line[11:14].strip())
        elif rec == "ATOM  ":
            if line[12:16].strip() != "CA" or line[16] not in (" ", "A"):
                continue
            ch = line[21]
            try:
                num = int(line[22:26])
            except ValueError:
                continue
            lst = chains.setdefault(ch, [])
            if num in lst:
                continue
            lst.append(num)
            seqs.setdefault(ch, []).append(
                THREE_TO_ONE.get(line[17:20].strip(), "X"))

    per_chain = {}
    for ch, nums in sorted(chains.items()):
        lo, hi = min(nums), max(nums)
        gaps = [n for n in range(lo, hi + 1) if n not in set(nums)]
        per_chain[ch] = {
            "resolved_ca": len(nums),
            "author_numbering": [lo, hi],
            "internal_gaps": gaps,
            "sequence": "".join(seqs[ch]),
        }

    return {
        "title": " ".join(title).strip() or None,
        "compnd": " ".join(compnd).strip() or None,
        "method": method,
        "resolution": resolution,
        "het_groups": sorted(hetnames),
        "chains": per_chain,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", nargs="*", metavar="PDBID",
                    help="fetch only these IDs")
    args = ap.parse_args()

    DEST.mkdir(parents=True, exist_ok=True)
    manifest: dict = {}
    if MANIFEST.exists():
        try:
            manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {}
    entries: dict = dict(manifest.get("structures", {}))

    wanted = WANTED
    if args.only:
        keep = {i.upper() for i in args.only}
        wanted = [w for w in WANTED if w["id"].upper() in keep]

    print("Fetching experimentally solved structures from RCSB.")
    print("PDB coordinate data is public domain (CC0 1.0).\n")

    for w in wanted:
        pdb_id = w["id"]
        path = DEST / f"{pdb_id.lower()}.pdb"
        print(f"=== {pdb_id}  [{w['priority']}] ===")
        print(f"    {w['why']}")

        raw = get(URL.format(pdb_id=pdb_id))
        if raw is None:
            print("    NOT FETCHED\n")
            continue

        digest = hashlib.sha256(raw).hexdigest()

        if path.exists():
            existing = hashlib.sha256(path.read_bytes()).hexdigest()
            if existing == digest:
                print("    on disk already, bytes identical")
            else:
                problems.append(
                    f"{path.relative_to(ROOT).as_posix()} exists with a DIFFERENT "
                    f"hash ({existing[:16]}... on disk, {digest[:16]}... downloaded). "
                    f"Not overwritten. A scaffold's pdb_sha256 is part of its cache "
                    f"key, so this must be resolved deliberately, not silently."
                )
                print("    DIFFERS from disk -- not overwritten")
                print()
                continue
        else:
            path.write_bytes(raw)
            print(f"    wrote {path.relative_to(ROOT).as_posix()}")

        info = describe(raw)
        print(f"    sha256      {digest}")
        print(f"    bytes       {len(raw):,}")
        print(f"    title       {(info['title'] or '?')[:90]}")
        print(f"    method      {info['method']}   resolution {info['resolution']}")

        hay = f"{info['title'] or ''} {info['compnd'] or ''}".lower()
        if w["expect"] and w["expect"] not in hay:
            problems.append(
                f"{pdb_id}: expected {w['expect']!r} in the title or COMPND but it "
                f"is absent. Title: {(info['title'] or '?')[:120]!r}. This may be "
                f"the wrong structure -- do not admit it to the scaffold library "
                f"until checked by hand."
            )
            print(f"    !! expected {w['expect']!r} in title/COMPND -- NOT FOUND")
        else:
            print(f"    match       {w['expect']!r} present in title/COMPND")

        for ch, c in info["chains"].items():
            lo, hi = c["author_numbering"]
            gaps = c["internal_gaps"]
            gap_s = "none" if not gaps else (
                f"{len(gaps)} ({gaps[:8]}{'...' if len(gaps) > 8 else ''})")
            print(f"    chain {ch}     {c['resolved_ca']:>4} resolved CA, "
                  f"author {lo}-{hi}, internal gaps: {gap_s}")

        entries[pdb_id] = {
            "path": path.relative_to(ROOT).as_posix(),
            "sha256": digest,
            "bytes": len(raw),
            "source": URL.format(pdb_id=pdb_id),
            "terms": "PDB coordinate data, public domain (CC0 1.0)",
            "why": w["why"],
            "verified_numbering_map": False,
            "admitted_to_library": False,
            **{k: v for k, v in info.items() if k != "chains"},
            "chains": {
                ch: {k: v for k, v in c.items() if k != "sequence"}
                for ch, c in info["chains"].items()
            },
        }
        print()

    if entries:
        MANIFEST.write_bytes((json.dumps(
            {
                "note": (
                    "Structures fetched from RCSB, raw bytes, never normalised. "
                    "verified_numbering_map and admitted_to_library are both false "
                    "until registry/structures.py asserts the map per "
                    "docs/science/scaffold-curation.md. An entry that cannot be "
                    "verified is dropped, not shipped with verified: false."
                ),
                "structures": entries,
            },
            indent=2, sort_keys=True) + "\n").encode("utf-8"))
        print(f"wrote {MANIFEST.relative_to(ROOT).as_posix()}  "
              f"({len(entries)} structures)")

    if problems:
        print(f"\n{len(problems)} PROBLEM(S):", file=sys.stderr)
        for i, p in enumerate(problems, 1):
            print(f"  {i}. {p}", file=sys.stderr)
        print("\nOnly 6EQE is required for a green spine and for the gate. "
              "Everything else is upside. Report the list; do not guess "
              "replacement IDs.", file=sys.stderr)
        raise SystemExit(1)

    print("\nALL STRUCTURES FETCHED")


if __name__ == "__main__":
    main()
