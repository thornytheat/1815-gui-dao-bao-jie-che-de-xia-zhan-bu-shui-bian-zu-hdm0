from .contracts import wash_Signals

wash_FEATURE_NAMES = ('platform_area', 'clean_passes', 'prior_liters', 'footfall', 'wash_footprint', 'fresh_water_need', 'traffic_exposure', 'tank_turnover')


def wash_derive(values):
    wash_platform_area, wash_clean_passes, wash_prior_liters, wash_footfall = wash_scaled_inputs(values)
    wash_wash_footprint = wash_platform_area*wash_clean_passes
    wash_fresh_water_need = wash_clean_passes*(1-wash_prior_liters)
    wash_traffic_exposure = wash_platform_area*wash_footfall
    wash_tank_turnover = wash_footfall*(1-wash_prior_liters)
    return (wash_platform_area, wash_clean_passes, wash_prior_liters, wash_footfall,
            wash_wash_footprint, wash_fresh_water_need, wash_traffic_exposure, wash_tank_turnover)


def wash_signal_row(ticket):
    wash_derived = wash_derive(ticket.readings)
    return wash_Signals(ticket.reference, ticket.area, wash_derived, ticket.readings, ticket.outcome, ticket.censored)


def wash_scaled_inputs(values):
    wash_platform_area, wash_clean_passes, wash_prior_liters, wash_footfall = values
    wash_platform_area_fraction = (wash_platform_area - 3.) / (34. - 3.)
    wash_clean_passes_fraction = (wash_clean_passes - 1.) / (12. - 1.)
    wash_prior_liters_fraction = (wash_prior_liters - 5.) / (53. - 5.)
    wash_footfall_fraction = (wash_footfall - 2.) / (39. - 2.)
    return wash_platform_area_fraction, wash_clean_passes_fraction, wash_prior_liters_fraction, wash_footfall_fraction


def wash_feature_facts(values):
    wash_normalized = wash_scaled_inputs(values)
    wash_calculated = wash_derive(values)
    return [{'field': name, 'raw': raw, 'position': round(wash_pos, 4), 'derived': round(wash_mix, 5)}
            for name, raw, wash_pos, wash_mix in zip(wash_FEATURE_NAMES[:4], values, wash_normalized, wash_calculated[4:], strict=True)]
