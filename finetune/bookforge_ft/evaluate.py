"""Old-versus-new evaluation of a retrained adapter (M22), without ML libraries.

`retrain.py` computes per-passage losses and style deltas on the GPU; everything that
decides the swap lives here so it is deterministic and testable without a GPU.
"""

import hashlib
import random

MIN_HELD_OUT = 30
MIN_IMPROVEMENT = 0.01
MAX_AUC_DROP = 0.02
BOOTSTRAP_ROUNDS = 2000
BOOTSTRAP_SEED = 42


def is_held_out(text: str) -> bool:
    """Stable membership in the held-out set; must match `backend/app/retrain/export.py`."""
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest(), 16) % 10 == 0


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def auc(positives: list[float], negatives: list[float]) -> float | None:
    """Probability that a positive scores higher than a negative (ties count half)."""
    if not positives or not negatives:
        return None
    wins = 0.0
    for p in positives:
        for n in negatives:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return wins / (len(positives) * len(negatives))


def bootstrap_interval(
    diffs: list[float],
    rounds: int = BOOTSTRAP_ROUNDS,
    seed: int = BOOTSTRAP_SEED,
    level: float = 0.95,
) -> tuple[float, float]:
    """Percentile interval of the mean of paired differences (fixed seed: reproducible)."""
    if not diffs:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(mean([diffs[rng.randrange(n)] for _ in range(n)]) for _ in range(rounds))
    tail = (1 - level) / 2
    low = means[int(tail * rounds)]
    high = means[min(rounds - 1, int((1 - tail) * rounds))]
    return (low, high)


def decide(
    old_losses: list[float],
    new_losses: list[float],
    old_auc: float | None,
    new_auc: float | None,
) -> dict:
    """Swap only if the loss improves by >= 1 % with the interval's lower bound > 0, the AUC
    drops by at most 0.02 and there are >= 30 held-out passages.

    `old_losses` are those of the active adapter (or of the base model on a first training).
    Improvements are old minus new, so positive means the new adapter is better.
    """
    if len(old_losses) != len(new_losses):
        raise ValueError("Paired losses need the same length")
    diffs = [o - n for o, n in zip(old_losses, new_losses, strict=True)]
    loss_old, loss_new = mean(old_losses), mean(new_losses)
    improvement = (loss_old - loss_new) / loss_old if loss_old > 0 else 0.0
    low, high = bootstrap_interval(diffs)
    result = {
        "held_out": len(diffs),
        "loss_old": round(loss_old, 4),
        "loss_new": round(loss_new, 4),
        "improvement": round(improvement, 4),
        "ci_low": round(low, 4),
        "ci_high": round(high, 4),
        "auc_old": None if old_auc is None else round(old_auc, 4),
        "auc_new": None if new_auc is None else round(new_auc, 4),
    }
    if len(diffs) < MIN_HELD_OUT:
        reason = "too_few_held_out"
    elif improvement < MIN_IMPROVEMENT:
        reason = "loss_not_better"
    elif low <= 0:
        reason = "not_significant"
    elif old_auc is not None and (new_auc is None or old_auc - new_auc > MAX_AUC_DROP):
        reason = "auc_dropped"
    else:
        reason = "passed"
    return {**result, "swap": reason == "passed", "reason": reason}
