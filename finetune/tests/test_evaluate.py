import hashlib
import random

import pytest

from bookforge_ft import evaluate


def test_held_out_membership_is_the_sha1_rule():
    texts = [f"Absatz {i}" for i in range(200)]
    held = [t for t in texts if evaluate.is_held_out(t)]
    assert held == [t for t in texts if int(hashlib.sha1(t.encode()).hexdigest(), 16) % 10 == 0]
    assert 5 < len(held) < 40


def test_auc():
    assert evaluate.auc([3, 4], [1, 2]) == 1.0
    assert evaluate.auc([1, 2], [3, 4]) == 0.0
    assert evaluate.auc([1], [1]) == 0.5
    assert evaluate.auc([], [1]) is None


def test_bootstrap_is_reproducible_and_brackets_the_mean():
    rng = random.Random(1)
    diffs = [0.1 + rng.uniform(-0.05, 0.05) for _ in range(50)]
    low, high = evaluate.bootstrap_interval(diffs)
    assert (low, high) == evaluate.bootstrap_interval(diffs)
    assert low < evaluate.mean(diffs) < high
    assert low > 0


def losses(n: int, old: float, new: float, noise: float = 0.01) -> tuple[list, list]:
    rng = random.Random(7)
    olds = [old + rng.uniform(-noise, noise) for _ in range(n)]
    return olds, [o - (old - new) + rng.uniform(-noise, noise) for o in olds]


def test_clear_improvement_swaps():
    old, new = losses(40, 2.0, 1.8)
    result = evaluate.decide(old, new, 0.80, 0.81)
    assert result["swap"] is True and result["reason"] == "passed"
    assert result["held_out"] == 40 and result["improvement"] == pytest.approx(0.1, abs=0.01)


def test_first_training_has_no_old_auc():
    old, new = losses(40, 2.0, 1.8)
    assert evaluate.decide(old, new, None, 0.7)["swap"] is True


@pytest.mark.parametrize(
    ("n", "old_loss", "new_loss", "auc_new", "reason"),
    [
        (29, 2.0, 1.8, 0.81, "too_few_held_out"),
        (40, 2.0, 1.99, 0.81, "loss_not_better"),
        (40, 2.0, 2.1, 0.81, "loss_not_better"),
        (40, 2.0, 1.8, 0.77, "auc_dropped"),
    ],
)
def test_no_swap(n, old_loss, new_loss, auc_new, reason):
    old, new = losses(n, old_loss, new_loss)
    result = evaluate.decide(old, new, 0.80, auc_new)
    assert result["swap"] is False and result["reason"] == reason


def test_noisy_improvement_is_not_significant():
    rng = random.Random(3)
    old = [2.0] * 40
    # Mean improvement is about 2 %, but half the passages get much worse.
    new = [2.0 - 0.9 if i % 2 else 2.0 + 0.82 for i in range(40)]
    rng.shuffle(new)
    assert evaluate.decide(old, new, 0.8, 0.8)["reason"] == "not_significant"


def test_unpaired_losses_are_rejected():
    with pytest.raises(ValueError):
        evaluate.decide([1.0], [1.0, 2.0], None, None)
