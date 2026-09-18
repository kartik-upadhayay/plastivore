"""ESM-2 650M masked-marginal scanning.

PORTED from docs/science/prior-art/dryrun_score.py, not rewritten. That script
produced the measured numbers this project rests on -- 5,510 single mutants of
IsPETase in 7.1 s at peak 1.36 GiB of 7.9 GiB -- so its inner loop is kept
intact and only the surroundings are new: an offline assertion, a progress
sink, a cancel token, and device selection.

THE PER-POSITION SLICE IS LOad-BEARING. The loop converts logits for ONE
position to fp32, takes the log-softmax there, gathers the 20 canonical amino
acids and moves that row to the CPU -- it never materialises a full
(batch, length, vocab) fp32 tensor. Keep it that way.

The model reads from the local HuggingFace cache with `local_files_only=True`
and raises `ModelWeightsMissing` naming the expected path. It never reaches
the network: venue wifi is not a dependency.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

import numpy as np

from plastivore.config import esm2_cache_path
from plastivore.errors import ModelWeightsMissing
from plastivore.models.device import DeviceChoice, choose_device
from plastivore.version import MODEL_IDS

#: Column order of the returned matrix. Alphabetical, matching the dry run.
CANONICAL_AA: str = "ACDEFGHIKLMNPQRSTVWY"
AA_INDEX: dict[str, int] = {a: i for i, a in enumerate(CANONICAL_AA)}

ProgressSink = Callable[[int, int, str], None]
CancelToken = Callable[[], bool]


@dataclass
class ScanResult:
    """A masked-marginal scan and everything needed to describe its provenance.

    `log_probs` is (L, 20): entry [i, a] is log P(residue a at position i |
    the sequence with position i masked). Rows are sequence positions; columns
    follow CANONICAL_AA.
    """

    log_probs: np.ndarray
    sequence: str
    model_id: str
    device: str
    dtype: str
    batch_size: int
    duration_s: float
    peak_vram_gib: float | None
    degraded: bool
    banner: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def n_positions(self) -> int:
        return int(self.log_probs.shape[0])

    @property
    def n_single_mutants(self) -> int:
        """L x 19. For IsPETase's 290 positions that is 5,510."""
        return self.n_positions * 19

    def score(self, index: int, mutant: str) -> float:
        """log P(mutant) - log P(wild type) at a masked position.

        The quantity the dry run ranked on. All five FAST-PETase scores were
        negative; the RANKING carries the information, not the sign.
        """
        wt = self.sequence[index]
        return float(
            self.log_probs[index, AA_INDEX[mutant]] - self.log_probs[index, AA_INDEX[wt]]
        )

    def all_single_mutant_scores(self) -> list[tuple[int, str, str, float]]:
        """Every (index, wild type, mutant, score). L x 19 of them."""
        out: list[tuple[int, str, str, float]] = []
        for i, wt in enumerate(self.sequence):
            if wt not in AA_INDEX:
                continue
            wt_lp = self.log_probs[i, AA_INDEX[wt]]
            for mt, j in AA_INDEX.items():
                if mt == wt:
                    continue
                out.append((i, wt, mt, float(self.log_probs[i, j] - wt_lp)))
        return out


class ESM2Scanner:
    """Lazily loaded, offline, reusable across requests."""

    def __init__(self, model_id: str | None = None) -> None:
        self.model_id = model_id or MODEL_IDS["esm2"]
        self._model: Any = None
        self._tok: Any = None
        self._loaded_dtype: str | None = None
        self._loaded_device: str | None = None

    # -- loading -----------------------------------------------------------

    def _assert_weights_present(self) -> None:
        path = esm2_cache_path()
        if not path.exists():
            raise ModelWeightsMissing(
                model_id=self.model_id, expected_path=str(path)
            )

    def load(self, choice: DeviceChoice | None = None) -> DeviceChoice:
        """Load from the local cache, once per instance.

        Measured on this machine: 7.89 s on a cold page cache, 3.44 s on a warm
        one, 0.000 s when this instance already holds the model. The scanner is
        documented as reusable across requests for exactly that reason - a
        handler that constructs a fresh one per request pays the load every
        time and then tells the user an estimate that excludes it.
        """
        choice = choice or choose_device()
        if (
            self._model is not None
            and self._loaded_dtype == choice.dtype
            and self._loaded_device == choice.device
        ):
            return choice

        self._assert_weights_present()

        import torch
        from transformers import AutoModelForMaskedLM, AutoTokenizer

        dtype = {"float16": torch.float16, "float32": torch.float32}[choice.dtype]
        try:
            self._tok = AutoTokenizer.from_pretrained(
                self.model_id, local_files_only=True
            )
            model = AutoModelForMaskedLM.from_pretrained(
                self.model_id, dtype=dtype, local_files_only=True
            )
        except OSError as exc:
            # transformers raises OSError when it cannot find weights offline.
            # Name the path rather than letting it look like a network failure.
            raise ModelWeightsMissing(
                model_id=self.model_id, expected_path=str(esm2_cache_path())
            ) from exc

        self._model = model.to(choice.device).eval()
        self._loaded_dtype = choice.dtype
        self._loaded_device = choice.device
        return choice

    @property
    def n_parameters(self) -> int:
        if self._model is None:
            return 0
        return sum(p.numel() for p in self._model.parameters())

    # -- scanning ----------------------------------------------------------

    def scan(
        self,
        sequence: str,
        *,
        choice: DeviceChoice | None = None,
        progress: ProgressSink | None = None,
        cancel: CancelToken | None = None,
    ) -> ScanResult:
        """Masked-marginal scan over every position. Returns (L, 20) log-probs."""
        import torch

        choice = self.load(choice)
        tok, model = self._tok, self._model

        seq = sequence.strip().upper()
        L = len(seq)
        if L == 0:
            raise ValueError("empty sequence")

        enc = tok(seq, return_tensors="pt")
        ids = enc["input_ids"].to(choice.device)  # [1, L+2], BOS ... EOS
        mask_id = tok.mask_token_id
        aa_ids = torch.tensor(
            [tok.convert_tokens_to_ids(a) for a in CANONICAL_AA],
            device=choice.device,
        )

        log_probs = torch.zeros(L, len(CANONICAL_AA), dtype=torch.float32)

        if choice.device == "cuda":
            torch.cuda.reset_peak_memory_stats()

        batch = max(1, choice.batch_size)
        t0 = time.perf_counter()

        with torch.no_grad():
            for start in range(0, L, batch):
                if cancel is not None and cancel():
                    raise KeyboardInterrupt("scan cancelled")

                idx = list(range(start, min(start + batch, L)))
                batch_ids = ids.repeat(len(idx), 1)
                for row, pos in enumerate(idx):
                    batch_ids[row, pos + 1] = mask_id  # +1 for BOS

                out = model(input_ids=batch_ids).logits

                # THE PER-POSITION SLICE. One position at a time, cast to fp32
                # only at that position, gathered to 20 columns, moved to CPU.
                # Never a full (batch, length, vocab) fp32 tensor.
                for row, pos in enumerate(idx):
                    lp = torch.log_softmax(out[row, pos + 1].float(), dim=-1)
                    log_probs[pos] = lp[aa_ids].cpu()

                del out
                if progress is not None:
                    done = min(start + batch, L)
                    progress(done, L, f"masked-marginal scan {done}/{L}")

        if choice.device == "cuda":
            torch.cuda.synchronize()
            peak = torch.cuda.max_memory_allocated() / 1024 ** 3
        else:
            peak = None

        elapsed = time.perf_counter() - t0

        return ScanResult(
            log_probs=log_probs.numpy(),
            sequence=seq,
            model_id=self.model_id,
            device=choice.device,
            dtype=choice.dtype,
            batch_size=batch,
            duration_s=elapsed,
            peak_vram_gib=peak,
            degraded=choice.degraded,
            banner=choice.banner,
            meta={
                "rung": choice.rung,
                "n_positions": L,
                "n_single_mutants": L * 19,
                "column_order": CANONICAL_AA,
            },
        )


def percentile_of(scores: Sequence[float], value: float) -> float:
    """Percentile of `value` within `scores`, 0-100, higher is better.

    The dry run's convention: 100 x (1 - rank/n) with rank 0-based over a
    descending sort. Reported alongside raw scores because raw scales are not
    comparable between methods; percentiles are.
    """
    arr = np.asarray(scores, dtype=np.float64)
    n = arr.size
    if n == 0:
        return float("nan")
    rank = int((arr > value).sum())
    return 100.0 * (1.0 - rank / n)
