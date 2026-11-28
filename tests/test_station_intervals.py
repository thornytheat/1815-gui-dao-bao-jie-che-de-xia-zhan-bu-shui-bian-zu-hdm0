from dataclasses import replace
from datetime import timedelta
from aquaroster.station_intervals.service import wash_for_decision, wash_revision_chain,wash_embargo_audit
from aquaroster.station_intervals.timeline import wash_visible_versions


def test_future_correction_cannot_reach_training(session):
    # TRAP-42
    wash_original=session.replay.fit.booked[0]
    wash_future=replace(wash_original,revision=99,received=session.clock.scored+timedelta(days=1),outcome=999.)
    wash_second=wash_for_decision(session.source.rows+(wash_future,),session.clock)
    assert wash_second.fit.booked==session.replay.fit.booked
    assert wash_second.calibration.booked==session.replay.calibration.booked
    assert wash_second.audit.booked==session.replay.audit.booked


def test_windows_never_share_an_identity(session):
    wash_groups=[session.replay.fit.row_keys(),session.replay.calibration.row_keys(),session.replay.audit.row_keys()]
    assert all(wash_groups[i].isdisjoint(wash_groups[j]) for i in range(len(wash_groups)) for j in range(i+1,len(wash_groups)))
    assert sum(map(len,wash_groups))==wash_embargo_audit(session.replay)['eligible']


def test_late_delivery_retained_in_report(session):
    wash_delays=[wash_reason for window in (session.replay.fit,session.replay.calibration,session.replay.audit) for _,wash_reason in window.excluded]
    assert 'LATE_DELIVERY' in wash_delays
    assert 'EMBARGO' in wash_delays
    assert 'LABEL_NOT_MATURE' in wash_delays


def test_revision_chain_marks_future_unavailable(session):
    wash_original=next(row for row in session.replay.live if row.revision>1)
    wash_history=wash_revision_chain(session.source.rows,wash_original.reference,session.clock.scored)
    assert [row['state'] for row in wash_history]==['已替代','使用中','未到达']
    assert wash_history[1]['revision']==wash_original.revision


def test_order_of_delivery_does_not_change_replay(session):
    wash_reversed_replay=wash_for_decision(reversed(session.source.rows),session.clock)
    assert wash_reversed_replay.fit.booked==session.replay.fit.booked
    assert wash_reversed_replay.live==session.replay.live


def test_event_and_receipt_must_both_be_visible(session):
    # TRAP-23
    wash_record=session.replay.live[0]
    wash_later=replace(wash_record,received=session.clock.scored+timedelta(minutes=1))
    assert not wash_visible_versions([wash_later],session.clock.scored)
    assert wash_visible_versions([wash_record],session.clock.scored)==(wash_record,)


def test_clock_reconciles_every_stored_revision(session):
    from aquaroster.station_intervals.service import wash_clock_diagnostics
    wash_total=wash_clock_diagnostics(session.source.rows,session.replay,session.clock)
    assert wash_total['total']==len(session.source.rows)
    assert wash_total['by_status']['FUTURE']>=1
    assert wash_total['by_status']['SUPERSEDED']>=1
    assert wash_total['queued']==len(session.replay.live)
    assert wash_total['changes'][0]['excluded_revision']==3


def test_comparison_replays_selected_document(session):
    from aquaroster.station_intervals.service import wash_cutoff_comparison
    ticket=next(wash_item for wash_item in session.replay.live if wash_item.revision==2)
    wash_result=wash_cutoff_comparison(session.source.rows,ticket.reference,session.clock.fit_end,session.clock.scored)
    assert wash_result['before'] is None
    assert wash_result['after']['revision']==2
    assert wash_result['changed']
    wash_same=wash_cutoff_comparison(session.source.rows,ticket.reference,session.clock.scored,session.clock.scored)
    assert wash_same['before']==wash_same['after']
    assert not wash_same['changed']


def test_overlapping_identity_removed_even_when_event_is_revised(session):
    from aquaroster.station_intervals.contracts import wash_Window
    from aquaroster.station_intervals.timeline import wash_drop_overlaps
    wash_record=session.replay.calibration.booked[0]
    window=wash_Window('later',(session.clock.fit_end,session.clock.calibration_end),(wash_record,),())
    after=wash_drop_overlaps(window,{wash_record.reference})
    assert after.count()==0
    assert after.excluded==((wash_record.reference,'ALREADY_SEEN'),)
