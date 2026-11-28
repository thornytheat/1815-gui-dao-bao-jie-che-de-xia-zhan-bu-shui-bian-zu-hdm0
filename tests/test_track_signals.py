from dataclasses import replace
import numpy as np
import pytest
from aquaroster.track_signals.service import wash_signal_row,wash_learn_geometry,wash_as_matrix,wash_support_check,wash_feature_facts,wash_FEATURE_NAMES,wash_to_standard


def test_zero_spread_is_well_defined(session):
    # TRAP-32
    wash_position=wash_signal_row(session.replay.fit.booked[0])
    wash_shape=wash_learn_geometry([wash_position]*15)
    assert tuple(wash_shape.scales)==(1.,)*8
    assert set(wash_shape.constant)==set(wash_FEATURE_NAMES)
    assert np.array_equal(wash_to_standard(wash_position.number,wash_shape), np.zeros(8))


def test_domain_signals_attach_numeric_evidence(session):
    ticket=session.replay.live[0]
    signal=wash_signal_row(ticket)
    wash_facts=wash_feature_facts(ticket.readings)
    assert len(signal.number)==8 and len(wash_facts)==4
    assert [wash_fact['raw'] for wash_fact in wash_facts]==list(ticket.readings)
    assert wash_facts[0]['derived']==round(signal.number[4],5)


def test_ood_can_veto_a_high_point_forecast(session):
    # TRAP-44
    signal=wash_signal_row(replace(session.replay.live[0],readings=(1e3,)*4))
    report=wash_support_check(signal,session.geometry,{signal.area})
    assert 'OUTSIDE_READING_ENVELOPE' in report.reasons
    assert report.novelty>4.2
    assert wash_FEATURE_NAMES[0] in report.contributing


def test_no_training_peek_into_candidates(session):
    wash_fit=[wash_signal_row(row) for row in session.replay.fit.booked]
    assert wash_learn_geometry(wash_fit)==session.geometry
    wash_extended=wash_learn_geometry(wash_fit+[replace(wash_fit[0],number=(9000.,)*8)]*len(wash_fit))
    assert wash_extended.centers!=session.geometry.centers


def test_unknown_area_requires_review(session):
    row=wash_signal_row(session.replay.live[0])
    wash_result=wash_support_check(row,session.geometry,set())
    assert not wash_result.accepted and 'AREA_WITHOUT_HISTORY' in wash_result.reasons


def test_empty_and_nonfinite_matrix_rejected(session):
    with pytest.raises(ValueError,match='非空'):
        wash_as_matrix([])
    row=wash_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='非有限'):
        wash_as_matrix([replace(row,number=(float('nan'),)*8)])


def test_physical_probe_updates_dependent_features(session):
    from aquaroster.track_signals.service import wash_perturbation_paths
    ticket=session.replay.live[0]
    wash_details=wash_perturbation_paths(ticket,session.geometry)
    assert len(wash_details)==4
    assert tuple(row['original'] for row in wash_details)==ticket.readings
    for wash_index,wash_check in enumerate(wash_details):
        assert wash_check['upper_input'][wash_index]>wash_check['lower_input'][wash_index]
        assert wash_check['field'] in wash_check['affected']
        assert wash_check['span_movement']>0
    assert any(len(row['affected'])>1 for row in wash_details)


def test_perturbation_reads_physical_lower_bound(session):
    from aquaroster.track_signals.service import wash_perturbation_paths
    wash_original=session.replay.live[0]
    wash_at_zero=replace(wash_original,readings=(0.,*wash_original.readings[1:]))
    wash_first=wash_perturbation_paths(wash_at_zero,session.geometry)[0]
    assert wash_first['low']==0.
    assert wash_first['low']==wash_first['original']<wash_first['high']
    assert wash_first['lower_input']==wash_signal_row(wash_at_zero).number


def test_quality_flags_shift_without_refitting(session):
    from aquaroster.track_signals.service import wash_feature_quality
    wash_roster=list(session.training)
    wash_standard=wash_feature_quality(wash_roster,session.geometry)
    wash_addition=replace(wash_roster[0],number=(1000.,)*8)
    wash_modified=wash_feature_quality(wash_roster+[wash_addition],session.geometry)
    assert all(wash_new['max_robust_distance']>wash_prior['max_robust_distance'] for wash_new,wash_prior in zip(wash_modified,wash_standard,strict=True))
    assert [row['feature'] for row in wash_standard]==list(wash_FEATURE_NAMES)
