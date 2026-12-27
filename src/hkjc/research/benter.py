"""Benter (1994) research utilities: strictly pre-race and out-of-sample.

These are mathematical building blocks, NOT a fitted model. No constants from
Benter's historic sample are presumed to hold for modern Hong Kong racing.
No wager execution is provided.

Reference: W. Benter, "Computer Based Horse Race Handicapping and Wagering
Systems: A Report", 1994, pp. 183-198, especially eqs. (1), (3)-(4), (7)-(9).
"""
from __future__ import annotations

from math import exp, isfinite, log
from typing import Sequence


def _positive(values: Sequence[float], label: str) -> list[float]:
    if len(values) < 2:
        raise ValueError(f"{label} must include at least two runners")
    result = [float(v) for v in values]
    if not all(isfinite(v) and v > 0 for v in result):
        raise ValueError(f"{label} requires positive finite values")
    return result


def normalize(values: Sequence[float]) -> list[float]:
    """Normalize positive scores across the runners in ONE race."""
    vals = _positive(values, "scores")
    total = sum(vals)
    return [v / total for v in vals]


def public_from_dividends(
    dividends_per_unit: Sequence[float], *, takeout: float | None = None
) -> list[float]:
    """Infer public WIN probabilities from displayed GROSS dividend multiples.

    Dividend convention: a win pays dividend * stake, INCLUDING return of stake.
    For HKJC tote odds quoted as net odds, convert to gross by adding 1 first.
    Normalize across a complete live field. Takeout cancels on normalization;
    it is accepted only for documenting the convention, not to produce an edge.
    """
    if takeout is not None and (not isfinite(takeout) or not 0 <= takeout < 1):
        raise ValueError("takeout must be in [0,1)")
    divs = _positive(dividends_per_unit, "gross dividends")
    return normalize([1.0 / d for d in divs])


def combined_probs(
    fundamental: Sequence[float],
    public: Sequence[float],
    *,
    alpha: float,
    beta: float,
) -> list[float]:
    """Benter equation (1): proportional to F_i**alpha * P_i**beta.

    alpha and beta MUST be estimated on an earlier training/validation sample
    using honest out-of-sample fundamental predictions, NOT set by guesswork.
    """
    f, p = normalize(fundamental), normalize(public)
    if len(f) != len(p):
        raise ValueError("runner arrays differ in length")
    if not all(isfinite(x) for x in (alpha, beta)):
        raise ValueError("model coefficients must be finite")
    scores = [alpha * log(a) + beta * log(b) for a, b in zip(f, p, strict=True)]
    top = max(scores)
    return normalize([exp(x - top) for x in scores])


def winner_log_loss(probabilities: Sequence[float], winner_index: int) -> float:
    """Negative log-likelihood per race; lower is better."""
    p = normalize(probabilities)
    if not 0 <= winner_index < len(p):
        raise ValueError("winner index out of range")
    return -log(p[winner_index])


def pseudo_r2(
    races: Sequence[tuple[Sequence[float], int]],
) -> float:
    """Benter's likelihood pseudo-R² against equiprobable runners (eq. 3)."""
    if not races:
        raise ValueError("provide at least one race")
    model = 0.0
    random = 0.0
    for probabilities, winner_index in races:
        p = normalize(probabilities)
        model += winner_log_loss(p, winner_index)
        random += log(len(p))
    return 1.0 - model / random


def incremental_r2(
    public_races: Sequence[tuple[Sequence[float], int]],
    combined_races: Sequence[tuple[Sequence[float], int]],
) -> float:
    """Benter equation (4): R²(combined) minus R²(public), same race order."""
    if len(public_races) != len(combined_races) or not public_races:
        raise ValueError("comparisons must contain identical race sets")
    for (p, wi), (c, wj) in zip(public_races, combined_races, strict=True):
        if wi != wj or len(p) != len(c):
            raise ValueError("race/field/winner misalignment")
    return pseudo_r2(combined_races) - pseudo_r2(public_races)


def ordered_top_three(
    probabilities: Sequence[float], *,
    gamma: float, delta: float
) -> dict[tuple[int, int, int], float]:
    """Corrected Harville/Plackett-Luce joint order probability (Benter eqs. 7-9).

    Indexing is zero-based. For first i, second j, third k:
      P(i,j,k) = pi * qj/(1-qi) * rk/(1-ri-rj),
    q = normalized(p**gamma), r = normalized(p**delta).

    Exponents are to be estimated on *prior* racing data. Benter reported
    historical values 0.81 and 0.65, which must not be assumed universal.
    """
    p = normalize(probabilities)
    if len(p) < 3:
        raise ValueError("three finishers require three or more runners")
    if not all(isfinite(x) and x > 0 for x in (gamma, delta)):
        raise ValueError("gamma and delta must be finite and positive")
    q = normalize([x ** gamma for x in p])
    r = normalize([x ** delta for x in p])
    out: dict[tuple[int, int, int], float] = {}
    for i in range(len(p)):
        for j in range(len(p)):
            if j == i:
                continue
            for k in range(len(p)):
                if k in (i, j):
                    continue
                out[(i, j, k)] = (
                    p[i] * q[j] / (1 - q[i]) * r[k] / (1 - r[i] - r[j])
                )
    # floating-point correction and explicit sanity check
    total = sum(out.values())
    if abs(total - 1) > 1e-8:
        raise ArithmeticError("ordered finish probabilities failed normalization")
    return out


def finish_place_probabilities(
    probabilities: Sequence[float], *,
    gamma: float, delta: float
) -> dict[str, list[float]]:
    """Return marginal first/second/third and top-2/top-3 probabilities."""
    p = normalize(probabilities)
    ordered = ordered_top_three(p, gamma=gamma, delta=delta)
    second = [0.0] * len(p)
    third = [0.0] * len(p)
    for (_, j, k), likelihood in ordered.items():
        second[j] += likelihood
        third[k] += likelihood
    return {
        "first": p,
        "second": second,
        "third": third,
        "top_two": [p[i] + second[i] for i in range(len(p))],
        "top_three": [p[i] + second[i] + third[i] for i in range(len(p))],
    }
