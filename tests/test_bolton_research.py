"""Offline tests of Bolton-Chapman 1986 research math and chronology."""
from datetime import date
import math
import pytest
from hkjc.research.bolton import (
    RaceObservation, softmax, predict_probabilities, exploded_choices,
    rank_log_likelihood, fit_rank_logit, chronological_split,
)

def race(day, order=(0,1,2), race_id=""):
    return RaceObservation(date.fromisoformat(day),
        ((1.,0.),(0.,1.),(-1.,-1.)),order,race_id)

def test_winner_probabilities():
    assert predict_probabilities([[1,0],[0,1]], [0,0]) == pytest.approx([.5,.5])
    p=predict_probabilities([[1,0],[0,1]], [2.,-2.])
    assert p[0] > .95
    assert sum(p)==pytest.approx(1)

def test_rank_explosion_top_three():
    r=race("2026-01-01",(2,0,1))
    assert exploded_choices(r,3)==[(2,(0,1,2)),(0,(0,1))]
    assert exploded_choices(r,1)==[(2,(0,1,2))]
    with pytest.raises(ValueError):
        exploded_choices(r,4)

def test_analytic_gradient():
    r=race("2026-01-01")
    coefs=[.3,-.2]
    _,g=rank_log_likelihood([r],coefs,depth=2,l2=.1)
    step=1e-6
    for k in range(len(coefs)):
        more=coefs.copy()
        less=coefs.copy()
        more[k]+=step
        less[k]-=step
        plus=rank_log_likelihood([r],more,2,.1)[0]
        minus=rank_log_likelihood([r],less,2,.1)[0]
        assert g[k]==pytest.approx((plus-minus)/(2*step),abs=1e-6)

def test_training_improves_likelihood():
    samples=[race("2026-01-01") for _ in range(8)]
    beta=fit_rank_logit(samples,depth=2,max_iter=120)
    assert rank_log_likelihood(samples,beta,2)[0] > rank_log_likelihood(samples,(0.,0.),2)[0]

def test_chronological_split():
    r1=race("2026-01-01",race_id="old")
    r2=race("2026-02-01",race_id="future")
    assert chronological_split([r2,r1],date(2026,2,1))==([r1],[r2])
    with pytest.raises(ValueError):
        chronological_split([r1,r2],date(2027,1,1))
    with pytest.raises(ValueError):
        chronological_split([r1,race("2026-03-01",race_id="old")],date(2026,2,1))

def test_bad_inputs():
    with pytest.raises(ValueError):
        RaceObservation(date(2026,1,1),((1.,),(2.,)),(0,0))
    with pytest.raises(ValueError):
        predict_probabilities([[1],[2]], [1,2])
