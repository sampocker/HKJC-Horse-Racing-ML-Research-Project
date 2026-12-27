"""Bolton & Chapman (1986): chronological race-level multinomial-logit baseline.

Implements winner-only and top-two/top-three rank-order explosion.
Coefficients from the original US study are not transferred to Hong Kong.
Input features must be strictly pre-race and standardized on TRAIN data only.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from math import exp, isfinite, log
from typing import Sequence

@dataclass(frozen=True)
class RaceObservation:
    race_date: date
    features: tuple[tuple[float, ...], ...]
    finish_order: tuple[int, ...]
    race_id: str = ""

    def __post_init__(self):
        if len(self.features) < 2 or not self.features[0]:
            raise ValueError("Race requires >=2 runners and >=1 feature")
        dim = len(self.features[0])
        if any(len(r) != dim or not all(isfinite(x) for x in r) for r in self.features):
            raise ValueError("Invalid feature matrix")
        if not self.finish_order or len(set(self.finish_order)) != len(self.finish_order):
            raise ValueError("Invalid finishing order")
        if any(x < 0 or x >= len(self.features) for x in self.finish_order):
            raise ValueError("Finishing index invalid")


def softmax(scores: Sequence[float]) -> list[float]:
    if not scores or not all(isfinite(x) for x in scores):
        raise ValueError("Invalid scores")
    maximum = max(scores)
    exps = [exp(x - maximum) for x in scores]
    return [x / sum(exps) for x in exps]


def predict_probabilities(features: Sequence[Sequence[float]],
                          coefficients: Sequence[float]) -> list[float]:
    if len(features) < 2 or not coefficients:
        raise ValueError("Complete field and coefficient vector required")
    if any(len(r) != len(coefficients) for r in features):
        raise ValueError("Feature dimension mismatch")
    return softmax([sum(a*b for a,b in zip(row, coefficients)) for row in features])


def exploded_choices(race: RaceObservation, depth: int = 1):
    """Top E remaining-runner choice sets; never explode unreliable tail order."""
    if depth not in (1,2,3):
        raise ValueError("Depth must be 1, 2 or 3")
    remaining = list(range(len(race.features)))
    result = []
    for winner in race.finish_order[:min(depth,len(remaining)-1)]:
        result.append((winner, tuple(remaining)))
        remaining.remove(winner)
    return result


def rank_log_likelihood(races: Sequence[RaceObservation],
                        coefficients: Sequence[float],
                        depth: int = 1, l2: float = 0.0):
    """Penalized conditional log likelihood and exact gradient."""
    if not races or not coefficients or l2 < 0:
        raise ValueError("Invalid parameters")
    ll = -0.5*l2*sum(b*b for b in coefficients)
    grad = [-l2*b for b in coefficients]
    for race in races:
        for winner, remaining in exploded_choices(race, depth):
            rows = [race.features[i] for i in remaining]
            probs = predict_probabilities(rows, coefficients)
            ll += log(probs[remaining.index(winner)])
            for k in range(len(coefficients)):
                grad[k] += race.features[winner][k] - sum(
                    p*row[k] for p,row in zip(probs,rows))
    return ll,grad


def fit_rank_logit(races: Sequence[RaceObservation], *,
                   depth: int = 1, l2: float = 1.0,
                   max_iter: int = 1500, learning_rate: float = 0.05,
                   tolerance: float = 1e-7) -> tuple[float,...]:
    """Deterministic basic optimizer for research prototyping (not production ML)."""
    if not races or max_iter < 1 or learning_rate <= 0:
        raise ValueError("Invalid training configuration")
    dim = len(races[0].features[0])
    if any(len(r.features[0]) != dim for r in races):
        raise ValueError("Inconsistent features")
    beta = [0.0]*dim
    for _ in range(max_iter):
        ll,grad = rank_log_likelihood(races,beta,depth,l2)
        step = [g/len(races) for g in grad]
        if sum(g*g for g in step)**0.5 < tolerance:
            break
        rate = learning_rate
        for _ in range(24):
            candidate = [b + rate*g for b,g in zip(beta,step)]
            if rank_log_likelihood(races,candidate,depth,l2)[0] >= ll:
                beta = candidate
                break
            rate *= 0.5
        else:
            break
    return tuple(beta)


def chronological_split(races: Sequence[RaceObservation], cutoff: date):
    """Strict history/future split to prevent look-ahead in model validation."""
    train = sorted([r for r in races if r.race_date < cutoff],key=lambda r:r.race_date)
    test = sorted([r for r in races if r.race_date >= cutoff],key=lambda r:r.race_date)
    if not train or not test:
        raise ValueError("Need races on both sides of cutoff")
    ids = {r.race_id for r in train if r.race_id}
    if any(r.race_id in ids for r in test if r.race_id):
        raise ValueError("Train/test race overlap")
    return train,test
