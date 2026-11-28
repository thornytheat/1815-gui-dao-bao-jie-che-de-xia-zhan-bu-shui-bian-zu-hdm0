from aquaroster.track_signals.derivations import wash_derive,wash_scaled_inputs
from aquaroster.fill_assignment.service import wash_demand_and_limits

import pytest

wash_READINGS = (18.5, 6.5, 29.0, 20.5)


def test_wash_footprint_at_working_midpoint():
    wash_actual = wash_derive(wash_READINGS)[4]
    assert wash_actual == pytest.approx(0.25)
    assert wash_scaled_inputs(wash_READINGS)[0] == pytest.approx(0.5)
    assert wash_derive(wash_READINGS)[0] == pytest.approx(0.5)

def test_fresh_water_need_at_working_midpoint():
    wash_actual = wash_derive(wash_READINGS)[5]
    assert wash_actual == pytest.approx(0.25)
    assert wash_scaled_inputs(wash_READINGS)[1] == pytest.approx(0.5)
    assert wash_derive(wash_READINGS)[1] == pytest.approx(0.5)

def test_traffic_exposure_at_working_midpoint():
    wash_actual = wash_derive(wash_READINGS)[6]
    assert wash_actual == pytest.approx(0.25)
    assert wash_scaled_inputs(wash_READINGS)[2] == pytest.approx(0.5)
    assert wash_derive(wash_READINGS)[2] == pytest.approx(0.5)

def test_tank_turnover_at_working_midpoint():
    wash_actual = wash_derive(wash_READINGS)[7]
    assert wash_actual == pytest.approx(0.25)
    assert wash_scaled_inputs(wash_READINGS)[3] == pytest.approx(0.5)
    assert wash_derive(wash_READINGS)[3] == pytest.approx(0.5)


def test_fill_assignment_independent_dimension_capacity():
    wash_required, wash_minutes, threshold, wash_rank, wash_flags = wash_demand_and_limits(wash_READINGS,11.,(4.,16.))
    assert wash_required == pytest.approx(10.05)
    assert wash_minutes == 44
    assert wash_required > 0 and wash_minutes > 0
    assert not wash_flags and wash_rank > 0

def test_track_signals_source_boundaries():
    wash_floor, wash_ceiling = (3.0, 1.0, 5.0, 2.0), (34.0, 12.0, 53.0, 39.0)
    assert wash_scaled_inputs(wash_floor) == (0.,0.,0.,0.)
    assert wash_scaled_inputs(wash_ceiling) == (1.,1.,1.,1.)
    assert len(wash_derive(wash_floor)) == len(wash_derive(wash_ceiling)) == 8
