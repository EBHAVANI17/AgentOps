"""Confidence scores from option distributions (decision-model article formulas)."""

from __future__ import annotations


def choice_confidence(probabilities: list[float]) -> float:
    """(max_p - 1/k) / (1 - 1/k); 1 when one-hot, 0 when uniform."""
    k = len(probabilities)
    if k <= 1:
        return 1.0
    max_p = max(probabilities) if probabilities else 0.0
    uniform = 1.0 / k
    denom = 1.0 - uniform
    if denom <= 0:
        return 0.0
    return max(0.0, min(1.0, (max_p - uniform) / denom))


def noul_confidence(p_true: float) -> float:
    """|2·P(True) - 1|; 0 at 0.5, 1 at extremes."""
    return max(0.0, min(1.0, abs(2.0 * float(p_true) - 1.0)))


def score_weighted_average(levels: list[float], probabilities: list[float]) -> float:
    if not levels or not probabilities or len(levels) != len(probabilities):
        return 0.0
    return sum(float(l) * float(p) for l, p in zip(levels, probabilities))


def score_confidence(levels: list[float], probabilities: list[float]) -> float:
    """1 - (weighted |i-m| / uniform weighted |i-mid|), capped to [0, 1]."""
    k = len(levels)
    if k <= 1 or len(probabilities) != k:
        return 1.0
    # Use indices 0..k-1 as ordinal positions for distance (article uses level index).
    idxs = list(range(k))
    m = max(range(k), key=lambda i: probabilities[i])
    weighted_dist = sum(probabilities[i] * abs(i - m) for i in idxs)
    mid = (k - 1) / 2.0
    uniform = 1.0 / k
    uniform_dist = sum(uniform * abs(i - mid) for i in idxs)
    if uniform_dist <= 0:
        return 1.0
    return max(0.0, min(1.0, 1.0 - (weighted_dist / uniform_dist)))


def apply_temperature(logits_or_probs: list[float], temperature: float) -> list[float]:
    """Temperature-scale a probability vector (or positive weights) and renormalize."""
    import math

    t = max(1e-6, float(temperature))
    # Treat inputs as probs; convert to log-space safely.
    clipped = [max(1e-12, float(p)) for p in logits_or_probs]
    logs = [math.log(p) / t for p in clipped]
    m = max(logs)
    exps = [math.exp(x - m) for x in logs]
    s = sum(exps) or 1.0
    return [e / s for e in exps]


def renormalize(weights: list[float]) -> list[float]:
    s = sum(max(0.0, float(w)) for w in weights)
    if s <= 0:
        n = len(weights)
        return [1.0 / n] * n if n else []
    return [max(0.0, float(w)) / s for w in weights]
