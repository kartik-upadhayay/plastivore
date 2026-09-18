"""
PLASTIVORE dry run — end-to-end spine test.

Fetches IsPETase from UniProt, runs a full masked-marginal single-mutant scan
with ESM-2 650M on the local GPU, and reports where the five known FAST-PETase
substitutions land in the ranking.

This is a miniature of the real enrichment test. It proves the pipeline computes
real numbers on real hardware. It does NOT prove the scoring is any good --
that is the open scientific question, and this script is how we find out.
"""

import time
import urllib.request

import torch
from transformers import AutoTokenizer, AutoModelForMaskedLM

UNIPROT_ID = "A0A0K8P6T7"          # IsPETase, Ideonella sakaiensis 201-F6
MODEL_ID = "facebook/esm2_t33_650M_UR50D"
BATCH = 8

# FAST-PETase (Lu et al., Nature 2022), numbering as in the paper (290 aa, incl. signal peptide)
FAST_PETASE = ["S121E", "D186H", "R224Q", "N233K", "R280A"]

AAS = list("ACDEFGHIKLMNPQRSTVWY")


def fetch_sequence(acc: str) -> str:
    url = f"https://rest.uniprot.org/uniprotkb/{acc}.fasta"
    with urllib.request.urlopen(url, timeout=60) as r:
        fasta = r.read().decode()
    seq = "".join(l.strip() for l in fasta.splitlines() if not l.startswith(">"))
    return seq


def main() -> None:
    print("=" * 66)
    print("PLASTIVORE dry run")
    print("=" * 66)

    if not torch.cuda.is_available():
        raise SystemExit("FAIL: CUDA not available -- GPU path is broken.")

    name = torch.cuda.get_device_name(0)
    cap = torch.cuda.get_device_capability(0)
    total = torch.cuda.get_device_properties(0).total_memory / 1024**3
    print(f"torch        : {torch.__version__}  (CUDA {torch.version.cuda})")
    print(f"GPU          : {name}")
    print(f"compute cap  : sm_{cap[0]}{cap[1]}")
    print(f"VRAM         : {total:.1f} GiB")

    # Real kernel launch -- this is what fails on a wrong-arch build.
    t = torch.randn(2048, 2048, device="cuda", dtype=torch.float16)
    torch.cuda.synchronize()
    _ = (t @ t).sum().item()
    torch.cuda.synchronize()
    print("kernel check : OK (fp16 matmul executed on device)")

    print(f"\nFetching {UNIPROT_ID} from UniProt ...")
    seq = fetch_sequence(UNIPROT_ID)
    print(f"  length     : {len(seq)} aa")
    print(f"  N-term     : {seq[:40]}...")

    print(f"\nLoading {MODEL_ID} (first run downloads ~2.6 GB) ...")
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    model = AutoModelForMaskedLM.from_pretrained(MODEL_ID, dtype=torch.float16).cuda().eval()
    print(f"  loaded in  : {time.time() - t0:.1f}s")

    enc = tok(seq, return_tensors="pt")
    ids = enc["input_ids"].cuda()          # [1, L+2] with BOS/EOS
    L = len(seq)
    mask_id = tok.mask_token_id

    print(f"\nMasked-marginal scan over {L} positions ({L * 19} single mutants) ...")
    t0 = time.time()
    logprobs = torch.zeros(L, len(AAS))
    aa_ids = torch.tensor([tok.convert_tokens_to_ids(a) for a in AAS])

    with torch.no_grad():
        for start in range(0, L, BATCH):
            idx = list(range(start, min(start + BATCH, L)))
            batch = ids.repeat(len(idx), 1)
            for row, pos in enumerate(idx):
                batch[row, pos + 1] = mask_id      # +1 for BOS
            out = model(input_ids=batch).logits
            for row, pos in enumerate(idx):
                lp = torch.log_softmax(out[row, pos + 1].float(), dim=-1)
                logprobs[pos] = lp[aa_ids].cpu()

    torch.cuda.synchronize()
    dt = time.time() - t0
    peak = torch.cuda.max_memory_allocated() / 1024**3
    print(f"  done in    : {dt:.1f}s  ({L / dt:.1f} positions/s)")
    print(f"  peak VRAM  : {peak:.2f} GiB of {total:.1f} GiB")

    # score(mut) = log P(mut) - log P(wt) at the masked position
    scored = []
    for pos in range(L):
        wt = seq[pos]
        if wt not in AAS:
            continue
        wt_lp = logprobs[pos, AAS.index(wt)].item()
        for j, mt in enumerate(AAS):
            if mt == wt:
                continue
            scored.append((f"{wt}{pos + 1}{mt}", logprobs[pos, j].item() - wt_lp))

    scored.sort(key=lambda x: -x[1])
    rank_of = {m: i for i, (m, _) in enumerate(scored)}
    n = len(scored)

    print(f"\nRanked {n} single mutants.")
    print("\nTop 10 by ESM-2 masked-marginal score:")
    for i, (m, s) in enumerate(scored[:10]):
        print(f"  {i + 1:>3}. {m:<8} {s:+.3f}")

    print("\nWhere the known FAST-PETase substitutions land:")
    print(f"  {'mutation':<10}{'rank':>8}{'percentile':>13}{'score':>10}")
    pcts = []
    for m in FAST_PETASE:
        if m in rank_of:
            r = rank_of[m]
            pct = 100.0 * (1 - r / n)
            pcts.append(pct)
            print(f"  {m:<10}{r + 1:>8}{pct:>12.1f}%{dict(scored)[m]:>10.3f}")
        else:
            print(f"  {m:<10}{'NOT FOUND -- numbering mismatch':>40}")

    if pcts:
        mean_pct = sum(pcts) / len(pcts)
        print(f"\n  mean percentile: {mean_pct:.1f}%  (50% = no better than chance)")
        print("\n  READ THIS HONESTLY: a mean well above 50% means evolutionary")
        print("  likelihood carries real signal for engineered function. Near or")
        print("  below 50% means it does not, and the real pipeline must lean on")
        print("  structure-conditioned scoring instead. Either answer is useful;")
        print("  finding out now is the entire point of this dry run.")

    print("\n" + "=" * 66)
    print("SPINE OK: GPU + UniProt + ESM-2 + full mutational scan all working.")
    print("=" * 66)


if __name__ == "__main__":
    main()
