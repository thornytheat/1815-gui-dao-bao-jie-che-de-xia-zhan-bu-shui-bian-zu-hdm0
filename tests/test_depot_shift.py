import math
from aquaroster.depot_shift.service import wash_fit_breaks,wash_hist_counts,wash_psi,wash_watch,wash_largest_contributors
from aquaroster.track_signals.service import wash_signal_row


def test_constant_baseline_keeps_off_center_buckets():
    reference=[12.]*20
    cuts=wash_fit_breaks(reference)
    assert len(cuts)==2
    assert wash_hist_counts(reference,cuts).tolist()==[0,20,0]
    assert wash_hist_counts([11.,12.,15.],cuts).tolist()==[1,1,1]


def test_psi_empty_live_is_defined():
    assert wash_psi([0,15,5],[0,0,0])==0
    assert wash_psi([0,15,5],[0,15,5])==0


def test_psi_compares_known_distribution():
    expected=(8.5/10-1.5/10)*math.log(8.5/1.5)+(1.5/10-8.5/10)*math.log(1.5/8.5)
    assert math.isclose(wash_psi([1,8],[8,1]),expected)


def test_area_totals_are_reconciled(session):
    report=session.shift.public()
    assert sum(row['current'] for row in report['areas'])==report['live_count']
    assert sum(row['outside'] for row in report['areas'])==report['outside']
    assert all(sum(wash_entry['current_buckets'])==report['live_count'] for wash_entry in report['features'])


def test_missing_live_batch_does_not_raise_alarm(session):
    reference=[wash_signal_row(row) for row in session.replay.fit.booked]
    wash_empty=wash_watch(reference,(),session.geometry)
    assert wash_empty.level=='EMPTY' and wash_empty.reviewed==0
    assert all(value.divergence==0 for value in wash_empty.features)


def test_report_preserves_training_fences(session):
    reference=[wash_signal_row(row) for row in session.replay.fit.booked]
    wash_empty=wash_watch(reference,(),session.geometry)
    wash_full=wash_largest_contributors(session.shift,take=8)
    wash_limits={wash_entry.column:wash_entry.cuts for wash_entry in wash_empty.features}
    assert all(tuple(wash_entry['cuts'])==wash_limits[wash_entry['feature']] for wash_entry in wash_full)


def test_area_drill_down_preserves_only_same_work_area(session):
    from aquaroster.depot_shift.service import wash_conditional_population
    reference=session.training
    live=tuple(session.live_signals.values())
    report=wash_conditional_population(session.shift,reference,live)
    assert sum(row['source'] for row in report)==len(reference)
    assert sum(row['present'] for row in report)==len(live)
    for wash_subset in report:
        assert len(wash_subset['variables'])==8
        for wash_variable in wash_subset['variables']:
            assert wash_variable['excess']==wash_variable['conditional_psi']-wash_variable['global_psi']


def test_composition_variation_has_exact_limit(session):
    from aquaroster.depot_shift.service import wash_isolate_mix
    wash_full=session.training
    wash_left=wash_full[0].area
    wash_first=[wash_part for wash_part in wash_full if wash_part.area==wash_left]
    wash_rest=[wash_part for wash_part in wash_full if wash_part.area!=wash_left]
    assert wash_isolate_mix(wash_first,wash_rest)['balance']>0.999
    assert wash_isolate_mix(wash_first,wash_first)['balance']==0.
    assert wash_isolate_mix(wash_first,[])['focus'] is None


def test_reason_counters_match_ood_gate(session):
    from aquaroster.depot_shift.service import wash_paired_historical_reasons
    live=tuple(session.live_signals.values())
    values=wash_paired_historical_reasons(live,session.geometry,session.training)
    expected=session.shift.abnormal
    assert values['items']==len(live) and values['review']==expected
    assert values['furthest']>1
    assert sum(values['reasons'].values())>=expected
