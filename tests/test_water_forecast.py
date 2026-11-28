from dataclasses import replace
import numpy as np
import pytest
from aquaroster.water_forecast.service import wash_fit,wash_paired,wash_local_sensitivity
from aquaroster.water_forecast.diagnosis import wash_stable_slice,wash_error_band
from aquaroster.track_signals.service import wash_signal_row


def test_batch_and_singleton_agree(session):
    # TRAP-53
    wash_result=wash_stable_slice(session.model,list(session.live_signals.values())[::2])
    assert wash_result['passed'] and wash_result['samples']>=10


def test_shape_validation_rejects_ragged_projection(session):
    with pytest.raises(ValueError,match='列数'):
        session.model.batch(np.ones((7,4)))
    with pytest.raises(ValueError,match='非有限'):
        session.model.batch(np.full((7,8), np.inf))
    assert session.model.batch(np.empty((0,8))).shape==(0,)


def test_model_parameter_signature_has_no_holdout(session):
    wash_matured=tuple(wash_signal_row(row) for row in session.replay.fit.booked)
    assert wash_fit(wash_matured).describe()==session.model.describe()
    wash_modified=replace(wash_matured[0],target=1.-wash_matured[0].target if session.model.classification else wash_matured[0].target+4)
    assert wash_fit((wash_modified,)+wash_matured[1:]).parameters['fit_sha256']!=session.model.parameters['fit_sha256']


def test_duplicate_fit_cannot_silently_change_weight(session):
    row=wash_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='重复'):
        wash_fit([row]*13)


def test_sensitivity_matches_independent_probe(session):
    ticket=next(iter(session.live_signals.values()))
    wash_base=session.model.predict(ticket.number)
    wash_facts=wash_local_sensitivity(session.model,ticket)
    wash_revised=list(ticket.number)
    wash_revised[0]+=.04
    assert wash_facts[0]['difference']==pytest.approx(session.model.predict(wash_revised)-wash_base,abs=1e-8)
    assert len(wash_facts)==8


def test_training_error_summary_matches_paired_projection(session):
    rows=tuple(wash_signal_row(row) for row in session.replay.fit.booked)
    wash_actual=wash_error_band(session.model,rows)
    wash_comparison=[abs(wash_estimate-row.target) for wash_estimate,row in wash_paired(session.model,rows) if not row.censored]
    assert wash_actual['count']==len(wash_comparison)
    assert wash_actual['maximum']==max(wash_comparison)


def test_grouped_effects_match_raw_training(session):
    from aquaroster.water_forecast.service import wash_grouped_fit_effects
    wash_groups=wash_grouped_fit_effects(session.model,session.training)
    expected=sum(not wash_record.censored for wash_record in session.training)
    assert sum(wash_group['votes'] for wash_group in wash_groups)==expected
    for wash_group in wash_groups:
        assert wash_group['prediction_min']<=wash_group['prediction_max']
        assert wash_group['underestimate_count']+wash_group['overestimate_count']<=wash_group['votes']


def test_physical_bounds_equal_direct_scoring(session):
    from aquaroster.water_forecast.service import wash_measurement_uncertainty
    from aquaroster.track_signals.service import wash_perturbation_paths
    wash_paths=wash_perturbation_paths(session.replay.live[0],session.geometry)
    wash_reported=wash_measurement_uncertainty(session.model,wash_paths)
    for wash_item,expected in zip(wash_reported,wash_paths,strict=True):
        wash_estimate=session.model.predict(expected['upper_input'])
        assert wash_item['forecast_at_high']==pytest.approx(wash_estimate,abs=1e-8)
        assert wash_item['forecast_at_high']-wash_item['forecast_at_low']==wash_item['marginal_difference']
    assert not wash_measurement_uncertainty(session.model,[])


def test_attribution_shares_reconcile(session):
    from aquaroster.water_forecast.service import wash_attribution_breakdown
    row=next(iter(session.live_signals.values()))
    wash_facts=wash_attribution_breakdown(session.model,row)
    wash_magnitudes=[abs(wash_item['difference']) for wash_item in wash_facts]
    assert wash_magnitudes==sorted(wash_magnitudes,reverse=True)
    expected=1 if any(wash_magnitudes) else 0
    assert sum(row['share'] for row in wash_facts)==pytest.approx(expected)
