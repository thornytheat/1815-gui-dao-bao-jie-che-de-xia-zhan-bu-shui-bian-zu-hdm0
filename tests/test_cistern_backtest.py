from dataclasses import replace
import numpy as np
import pytest
from aquaroster.cistern_backtest.service import wash_calibrate,wash_evaluate,wash_average_precision,wash_benchmark,wash_residual_radius
from aquaroster.cistern_backtest.calibration import wash_stable_probability


def test_empty_calibration_signals_manual_review(session):
    wash_rule=wash_calibrate([],session.model.classification)
    assert wash_rule.status=='NO_LABELS' and wash_rule.count==0
    wash_result=wash_evaluate([],wash_rule,0.,session.model.classification)
    assert wash_result.model is None and wash_result.baseline is None and wash_result.count==0


def test_class_prior_never_explodes():
    # TRAP-43
    assert wash_average_precision([(.9,0),(.2,0)]) is None
    assert wash_average_precision([(.9,1),(.2,0)])==1.
    assert wash_average_precision([(.9,1),(.9,0)])==.5


def test_probability_extremes_against_reference():
    values=wash_stable_probability([-500.,0.,500.])
    assert np.isfinite(values).all()
    assert values[0]==pytest.approx(7.124576406741286e-218,rel=1e-12,abs=0.)
    assert values[1:].tolist()==[.5,1.]


def test_quantile_rank_preserves_ties():
    assert wash_residual_radius([3,1,7,2,2])==7.
    assert wash_residual_radius([.5])==.5
    assert wash_residual_radius([])==0.


def test_benchmark_uses_median_or_probability():
    assert wash_benchmark([1,1,100],False)==1
    assert wash_benchmark([0,1,1],True)==pytest.approx(2/3)
    with pytest.raises(ValueError,match='成熟'):
        wash_benchmark([],False)


def test_audit_compares_same_eligible_people(session):
    row=session.validation.public()
    assert row['count']>25
    assert row['model']>=0 and row['baseline']>0
    assert sum(wash_group['n'] for wash_group in row['strata'])==row['count']
    assert sum(wash_group['covered'] for wash_group in row['strata'])==row['covered']


def test_censoring_excludes_truth_from_audit(session):
    wash_anchor=next(iter(session.live_signals.values()))
    wash_pair=[(.9,replace(wash_anchor,target=1.,censored=True))]
    assert wash_evaluate(wash_pair,session.calibration,.5,session.model.classification).count==0


def test_residual_bias_respects_cutoff_and_censor(session):
    from aquaroster.cistern_backtest.service import wash_audit_residuals
    wash_anchor=next(iter(session.live_signals.values()))
    wash_known=replace(wash_anchor,target=.8,censored=False)
    pairs=[(.5,wash_known),(.9,replace(wash_known,censored=True))]
    report=wash_audit_residuals(pairs,session.calibration)
    assert report['bias']==session.calibration.apply(.5)-.8
    assert report['bands'][0]['observed']==1
    assert report['coverage'] in (0.,1.)


def test_reliability_bins_preserve_octet_counts(session):
    from aquaroster.cistern_backtest.service import wash_reliability_points
    wash_anchor=next(iter(session.live_signals.values()))
    wash_given=[(p,replace(wash_anchor,target=float(i%2))) for i,p in enumerate([0.,.08,.19,.2,.5,.73,.95,1.])]
    wash_output=wash_reliability_points(wash_given,session.calibration)
    if session.model.classification:
        assert sum(x['n'] for x in wash_output)==len(wash_given)
        assert wash_output[-1]['bounds']==[.8,1.]
        assert all(wash_item['predicted'] is None for wash_item in wash_output if wash_item['n']==0)
    else:
        assert wash_output==[]


def test_threshold_grid_scores_instead_of_guessing(session):
    from aquaroster.cistern_backtest.service import wash_choose_operating_threshold
    wash_anchor=next(iter(session.live_signals.values()))
    wash_measured=[(.1,replace(wash_anchor,target=0.)),(.7,replace(wash_anchor,target=1.))]
    with pytest.raises(ValueError,match='正'):
        wash_choose_operating_threshold(wash_measured,session.calibration,missed_cost=0)
    wash_result=wash_choose_operating_threshold(wash_measured,session.calibration)
    if session.model.classification:
        wash_best=wash_result['minimum']
        assert wash_best['dispatch_loss']==min(wash_item['dispatch_loss'] for wash_item in wash_result['grid'])
    else:
        assert wash_result is None
