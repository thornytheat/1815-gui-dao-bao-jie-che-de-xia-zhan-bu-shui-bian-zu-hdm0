from aquaroster.cistern_backtest.contracts import wash_Calibration
import pytest
from aquaroster.cistern_backtest.policy import (
    wash_composition_balance,wash_select_area_calibrations,wash_settled,wash_within_area_drift)
from aquaroster.track_signals.contracts import wash_Signals


def reference_calibration(bias=0.):
    return wash_Calibration(bias,1.,1.,0,'RESIDUAL_VALIDATED',False)


def pairs(area,residuals,forecast=10.):
    return [(forecast,wash_Signals(f'{area}-{index}',area,(0.,)*8,(0.,)*8,forecast+wash_error))
            for index,wash_error in enumerate(residuals)]


def entry(policy,area):
    return next(item for item in policy.areas if item.area==area)


def test_unsettled_actuals_never_enter_the_fit_or_the_score():
    # TRAP-42/TRAP-23：未收件或未结清的实耗既不拟合也不评分
    wash_reference = pairs('端站组',[.4]*10)+[(10.,wash_Signals('late','端站组',(0.,)*8,(0.,)*8,None))]
    wash_reference += [(10.,wash_Signals('censored','端站组',(0.,)*8,(0.,)*8,90.,censored=True))]
    wash_after = pairs('端站组',[.4]*8)
    assert len(wash_settled(wash_reference))==10
    assert next(row for _,row in wash_reference if row.reference=='late').target is None
    policy = wash_select_area_calibrations(wash_reference,wash_after,
                                           [wash_Signals('live','端站组',(0.,)*8,(0.,)*8,None)],
                                           reference_calibration(),False)
    row=entry(policy,'端站组')
    assert row.calibration.bias==pytest.approx(.4) and row.reference_samples==10
    assert row.holdout_samples==8 and row.drift==0.


def test_composition_only_shift_keeps_every_area_on_the_original():
    wash_before = pairs('端站组',[.5]*15)+pairs('枢纽组',[.5]*10)+pairs('区间组',[.5]*5)
    wash_after = pairs('端站组',[.5]*5)+pairs('枢纽组',[.5]*10)+pairs('区间组',[.5]*15)
    wash_live = [wash_Signals(f'live-{index}',area,(0.,)*8,(0.,)*8,None)
                 for index,area in enumerate(['区间组']*15+['枢纽组']*10+['端站组']*5)]
    policy = wash_select_area_calibrations(wash_before,wash_after,wash_live,reference_calibration(),False)
    assert wash_composition_balance([row.area for _,row in wash_settled(wash_before)],
                                    [row.area for _,row in wash_settled(wash_after)])>.05
    assert policy.composition_only
    for area in ('端站组','枢纽组','区间组'):
        assert entry(policy,area).source=='ORIGINAL'
        assert 'COMPOSITION_ONLY_SHIFT' in entry(policy,area).rejected


def test_within_area_bias_must_be_stable_for_the_composition_rule():
    wash_before = pairs('端站组',[.5]*15)+pairs('枢纽组',[.5]*10)+pairs('区间组',[.5]*5)
    wash_after = pairs('端站组',[.5]*5)+pairs('枢纽组',[5.]*10)+pairs('区间组',[.5]*15)
    wash_drift = wash_within_area_drift(wash_before[:15],pairs('端站组',[5.]*5),reference_calibration())
    assert wash_drift>.15
    wash_live=[wash_Signals(f'live-{index}',area,(0.,)*8,(0.,)*8,None) for index,area in enumerate(['区间组']*15)]
    policy = wash_select_area_calibrations(wash_before,wash_after,wash_live,reference_calibration(),False)
    assert not policy.composition_only


def test_candidate_with_fewer_underestimates_but_worse_mae_keeps_original():
    # 少低估不等于更准：留出窗平均绝对误差变大就退回原校准
    wash_before = pairs('端站组',[2.1]*10)
    wash_after = pairs('端站组',[2.,2.,-3.,-3.,-3.,-3.,-3.,-3.])
    policy = wash_select_area_calibrations(wash_before,wash_after,[],reference_calibration(),False)
    row = entry(policy,'端站组')
    assert row.source=='ORIGINAL'
    assert 'LOCAL_WORSE_HOLDOUT_MAE' in row.rejected
    assert row.selected_loss==row.incumbent_loss
    assert row.incumbent_underestimates>0


def test_local_correction_wins_when_it_beats_incumbent_on_the_same_window():
    wash_before = pairs('端站组',[.5]*10)
    wash_after = pairs('端站组',[.5]*10)
    policy = wash_select_area_calibrations(wash_before,wash_after,[],reference_calibration(),False)
    row = entry(policy,'端站组')
    assert row.source=='LOCAL'
    assert row.calibration.bias==.5
    assert row.selected_loss<row.incumbent_loss


def test_borrowing_other_areas_needs_local_support_and_a_holdout_win():
    wash_before = pairs('端站组',[0.]*4)+pairs('枢纽组',[1.]*12)
    wash_after = pairs('端站组',[1.]*8)
    policy = wash_select_area_calibrations(wash_before,wash_after,[],reference_calibration(),False)
    row = entry(policy,'端站组')
    assert 'LOCAL_LOW_SUPPORT' in row.rejected
    assert row.source=='BORROWED' and row.calibration.bias==1.
    assert row.borrowed_samples==12


def test_thin_holdout_cannot_promote_a_new_calibration():
    wash_before = pairs('端站组',[1.]*10)
    wash_after = pairs('端站组',[1.]*4)
    policy = wash_select_area_calibrations(wash_before,wash_after,[],reference_calibration(),False)
    row = entry(policy,'端站组')
    assert row.source=='ORIGINAL' and 'HOLDOUT_WITHOUT_SUPPORT' in row.rejected


def test_live_present_rows_are_not_scored_without_outcomes():
    wash_before = pairs('端站组',[1.]*10)+pairs('枢纽组',[1.]*10)
    wash_after = pairs('端站组',[1.]*8)
    wash_live = [wash_Signals(f'live-{index}',area,(0.,)*8,(0.,)*8,None) for index,area in enumerate(['区间组']*20)]
    policy = wash_select_area_calibrations(wash_before,wash_after,wash_live,reference_calibration(),False)
    row = entry(policy,'端站组')
    assert row.holdout_samples==8
    assert entry(policy,'区间组').holdout_samples==0


def test_policy_hands_each_area_its_own_mapping():
    wash_before = pairs('端站组',[1.]*10)+pairs('枢纽组',[1.]*10)+pairs('区间组',[.5]*4)
    wash_after = pairs('端站组',[1.]*8)+pairs('枢纽组',[1.]*8)+pairs('区间组',[1.]*8)
    original = reference_calibration()
    policy = wash_select_area_calibrations(wash_before,wash_after,[],original,False)
    assert entry(policy,'端站组').source=='LOCAL'
    assert entry(policy,'枢纽组').source=='LOCAL'
    assert entry(policy,'区间组').source=='BORROWED'
    wash_local = policy.calibration_for('端站组',original)
    wash_borrowed = policy.calibration_for('区间组',original)
    assert wash_local is not wash_borrowed and wash_local.bias==pytest.approx(1.)
    assert policy.calibration_for('不存在',original) is original


def test_session_estimates_tonights_orders_with_the_selected_calibration(session):
    wash_policy = session.calibration_policy
    for wash_candidate, wash_ticket in zip(session.candidates,session.replay.live,strict=True):
        wash_mapping = wash_policy.calibration_for(wash_ticket.area,session.calibration)
        wash_raw = session.model.predict(session.live_signals[wash_ticket.reference].number)
        assert wash_candidate.prediction==round(wash_mapping.apply(wash_raw),6)
        assert wash_candidate.band==tuple(round(v,6) for v in wash_mapping.band(wash_raw))
    assert {row['area'] for row in wash_policy.public()['areas']}=={'端站组','枢纽组','区间组'}
    assert all(row['source'] in {'ORIGINAL','LOCAL','BORROWED'} for row in wash_policy.public()['areas'])
