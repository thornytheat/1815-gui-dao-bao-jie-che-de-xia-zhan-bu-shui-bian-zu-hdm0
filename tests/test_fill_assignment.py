from dataclasses import replace
import pytest
from aquaroster.fill_assignment.service import wash_build_plan,wash_affected,wash_demand_and_limits
from aquaroster.profile import wash_BASE_CAPACITY,wash_AREA_NAMES


def test_default_reservation_reconciles(session):
    # TRAP-24
    plan=wash_build_plan(session.candidates,wash_BASE_CAPACITY)
    wash_used=sum(wash_entry.units for wash_entry in plan.queue)
    assert wash_used>0
    assert wash_used+plan.remaining==wash_BASE_CAPACITY
    assert wash_used==sum(value for _,value in plan.area_usage)
    assert all(wash_entry.units in (0,wash_entry.candidate.request) for wash_entry in plan.queue)


def test_zero_capacity_has_no_phantom_reservations(session):
    wash_result=wash_build_plan(session.candidates,0)
    assert wash_result.remaining==0 and wash_result.summary()['used']==0
    assert 'scheduled' not in wash_result.summary()['states']
    assert wash_result.summary()['total']==len(session.candidates)


def test_rule_order_is_explicit_when_failures_overlap(session):
    # TRAP-19
    wash_force=replace(session.candidates[0],reasons=('HARD_REVIEW','SECOND_REASON'),prediction=0.)
    wash_item=wash_build_plan([wash_force],0,[wash_force.area]).queue[0]
    assert wash_item.state=='manual'
    assert wash_item.resolution==('HARD_REVIEW','SECOND_REASON')


def test_scope_changes_preserve_other_singletons(session):
    area=wash_AREA_NAMES[0]
    wash_narrow=wash_build_plan(session.candidates,wash_BASE_CAPACITY,[area])
    assert 'held' in wash_narrow.summary()['states']
    assert all(wash_entry.candidate.area!=area for wash_entry in wash_narrow.queue if wash_entry.state=='scheduled')


def test_reordering_does_not_reassign_capacity(session):
    wash_standard=wash_build_plan(session.candidates,wash_BASE_CAPACITY)
    wash_reversed_result=wash_build_plan(reversed(session.candidates),wash_BASE_CAPACITY)
    assert wash_standard==wash_reversed_result
    assert wash_affected(wash_standard,wash_reversed_result)==[]


def test_invalid_capacity_or_zone_fails_closed(session):
    for wash_bad in (-1,True,5001,3.5):
        with pytest.raises(ValueError,match='容量'):
            wash_build_plan(session.candidates,wash_bad)
    with pytest.raises(ValueError,match='分区'):
        wash_build_plan(session.candidates,0,['不存在'])


def test_domain_fixture_crosses_hold_rule(session):
    wash_checked=[wash_demand_and_limits(wash_item.readings,10.,(3.,18.)) for wash_item in session.replay.live]
    assert all(request>0 and wash_deadline>0 for request,wash_deadline,_,_,_ in wash_checked)
    assert any(wash_reasons for _,_,_,_,wash_reasons in wash_checked)


def test_capacity_sensitivity_matches_exact_counterfactual(session):
    from aquaroster.fill_assignment.service import wash_reserve_sensitivity
    wash_checkpoints=wash_reserve_sensitivity(session.candidates,wash_BASE_CAPACITY,())
    assert wash_checkpoints[0]['capacity']==0 and wash_checkpoints[0]['routed']==[]
    for before,after in zip(wash_checkpoints,wash_checkpoints[1:]):
        assert before['capacity']<after['capacity']
        assert after['used']+after['remaining']==after['capacity']
        assert len(set(after['routed']))==len(after['routed'])
        assert set(after['gained'])==set(after['routed'])-set(before['routed'])
        assert set(after['lost'])==set(before['routed'])-set(after['routed'])


def test_area_impact_accounts_for_reallocation(session):
    from aquaroster.fill_assignment.service import wash_availability_impact
    wash_default=wash_build_plan(session.candidates,wash_BASE_CAPACITY)
    for wash_result in wash_availability_impact(session.candidates,wash_BASE_CAPACITY):
        assert wash_result['released_from_area']==dict(wash_default.area_usage)[wash_result['area']]
        after=wash_build_plan(session.candidates,wash_BASE_CAPACITY,[wash_result['area']])
        assert wash_result['released']==wash_default.remaining-after.remaining
        assert wash_result['affected']==len(wash_affected(wash_default,after))
