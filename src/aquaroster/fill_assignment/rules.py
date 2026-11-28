from math import ceil, isfinite
from .contracts import wash_Candidate
from ..track_signals.service import wash_feature_facts, wash_scaled_inputs


def wash_demand_and_limits(readings, prediction, band):
    wash_platform_area, wash_clean_passes, wash_prior_liters, wash_footfall = wash_scaled_inputs(readings)
    wash_expected_aquaroster = prediction
    wash_requested_aquaroster = max(4,wash_expected_aquaroster*.55+8*wash_clean_passes)
    wash_deadline_aquaroster = ceil(20+27*wash_clean_passes+21*wash_footfall)
    wash_cutoff_aquaroster = 17.00 + .06 * wash_prior_liters
    wash_priority_aquaroster = wash_expected_aquaroster * (1 + .25*wash_clean_passes)

    wash_reasons = []
    if wash_clean_passes>.83 and wash_footfall>.71:
        wash_reasons.append('SANITATION_ACTIVE')
    if wash_prior_liters<.15 and wash_clean_passes>.72:
        wash_reasons.append('VERIFY_DRY_TANK')
    if wash_platform_area>.85 and wash_footfall>.78:
        wash_reasons.append('CROWD_WINDOW_CONFLICT')

    return (wash_requested_aquaroster, wash_deadline_aquaroster, wash_cutoff_aquaroster,
            wash_priority_aquaroster, tuple(wash_reasons))


def wash_judge(ticket, signal, mapping, support, model):
    raw = model.predict(signal.number)
    prediction = mapping.apply(raw)
    band = mapping.band(raw)
    if not isfinite(prediction):
        raise ValueError('预测应为有限值')
    request, wash_deadline, threshold, wash_priority, wash_errors = wash_demand_and_limits(ticket.readings, prediction, band)
    wash_reasons = wash_errors + support.reasons
    if mapping.status in {'NO_LABELS', 'SINGLE_CLASS', 'LOW_SUPPORT'}:
        wash_reasons += ('CALIBRATION_REVIEW',)
    return wash_Candidate(ticket.reference, ticket.area, round(prediction,6), tuple(round(v,6) for v in band),
                     max(1,ceil(request)), round(wash_priority,8), wash_reasons, threshold,
                     tuple(wash_feature_facts(ticket.readings)), wash_deadline, ticket.revision)
