import numpy as np
from .contracts import wash_Scaling, wash_Support
from .derivations import wash_FEATURE_NAMES, wash_feature_facts, wash_signal_row, wash_scaled_inputs
from ..profile import wash_AREA_NAMES


def wash_as_matrix(rows):
    matrix = np.asarray([row.number for row in rows], dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != len(wash_FEATURE_NAMES):
        raise ValueError('需要非空且列宽一致的特征矩阵')
    if not np.isfinite(matrix).all():
        raise ValueError('报告含非有限特征')
    return matrix


def wash_learn_geometry(rows):
    matrix = wash_as_matrix(rows)
    wash_center = np.median(matrix, axis=0)
    wash_quantiles = np.quantile(matrix, [.15, .85], axis=0)
    wash_width = wash_quantiles[1] - wash_quantiles[0]
    wash_degenerate = wash_width <= 1e-9
    return wash_Scaling(tuple(wash_center), tuple(np.where(wash_degenerate, 1., wash_width)),
                   tuple(name for name, wash_closed in zip(wash_FEATURE_NAMES, wash_degenerate, strict=True) if wash_closed), len(matrix))


def wash_to_standard(matrix, geometry):
    return (np.asarray(matrix, dtype=np.float64) - geometry.centers) / geometry.scales


def wash_support_check(row, geometry, seen_areas):
    wash_standard = wash_to_standard(row.number, geometry)
    wash_raw_positions = wash_scaled_inputs(row.source_values)
    wash_reasons = []
    wash_novel = [wash_FEATURE_NAMES[i] for i, wash_position in enumerate(wash_raw_positions) if not -.18 <= wash_position <= 1.18]
    if wash_novel:
        wash_reasons.append('OUTSIDE_READING_ENVELOPE')
    if row.area not in seen_areas:
        wash_reasons.append('AREA_WITHOUT_HISTORY')
    wash_columns = tuple(wash_FEATURE_NAMES[i] for i in np.argsort(-np.abs(wash_standard), kind='stable')[:3])
    wash_distance = float(np.max(np.abs(wash_standard)))
    if wash_distance > 4.2:
        wash_reasons.append('OUTSIDE_TRAINING_SUPPORT')
    return wash_Support(wash_distance, tuple(wash_reasons), tuple(wash_novel) or wash_columns)


def wash_per_area(rows):
    rows = tuple(rows)
    return {name: sum(row.area == name for row in rows) for name in wash_AREA_NAMES}


def wash_perturbation_paths(ticket, geometry):
    from dataclasses import replace
    from ..profile import wash_FIELDS
    wash_origin = wash_signal_row(ticket)
    raw = wash_origin.source_values
    wash_positive = []
    wash_negative = []
    for wash_position, (field,wash_label,wash_lower,wash_upper) in enumerate(wash_FIELDS):
        wash_span = float(wash_upper)-float(wash_lower)
        wash_step = max(.01, wash_span*.04)
        wash_measure = raw[wash_position]
        wash_upper_perturbation = list(raw)
        wash_lower_perturbation = list(raw)
        wash_upper_perturbation[wash_position] = wash_measure + wash_step
        wash_lower_perturbation[wash_position] = max(0.,wash_measure-wash_step)
        wash_up = wash_signal_row(replace(ticket,readings=tuple(wash_upper_perturbation)))
        wash_down = wash_signal_row(replace(ticket,readings=tuple(wash_lower_perturbation)))
        wash_positive.append((field,wash_label,wash_measure,wash_upper_perturbation[wash_position],wash_up))
        wash_negative.append((field,wash_label,wash_measure,wash_lower_perturbation[wash_position],wash_down))
    wash_findings = []
    baseline = wash_to_standard(wash_origin.number,geometry)
    for wash_up,wash_down in zip(wash_positive,wash_negative,strict=True):
        wash_high_delta = wash_to_standard(wash_up[-1].number,geometry)-baseline
        wash_low_delta = wash_to_standard(wash_down[-1].number,geometry)-baseline
        wash_fields = tuple(wash_FEATURE_NAMES[wash_slot] for wash_slot,value in enumerate(wash_high_delta) if abs(value)>1e-8)
        wash_findings.append({'field':wash_up[0],'label':wash_up[1],'original':wash_up[2],'low':wash_down[3],'high':wash_up[3],
                         'lower_input':wash_down[-1].number,'upper_input':wash_up[-1].number,'affected':wash_fields,
                         'span_movement':float(np.linalg.norm(wash_high_delta-wash_low_delta))})
    return wash_findings


def wash_feature_quality(rows,geometry):
    samples = tuple(rows)
    matrix = wash_to_standard(wash_as_matrix(samples),geometry)
    wash_violations = []
    for wash_slot, name in enumerate(wash_FEATURE_NAMES):
        wash_column = matrix[:,wash_slot]
        wash_center = float(np.median(wash_column))
        wash_deviations = np.abs(wash_column-wash_center)
        wash_violations.append({'feature':name,'max_robust_distance':float(np.max(wash_deviations)),
                           'beyond_training_width':int(np.count_nonzero(wash_deviations>1.)),
                           'same_center':int(np.count_nonzero(wash_deviations<1e-6))})
    return wash_violations
def wash_summarize_feature_flags(rows, geometry, observed_areas):
    items = [wash_support_check(row,geometry,observed_areas) for row in rows]
    wash_counters = {}
    for wash_item in items:
        for wash_column in wash_item.contributing:
            if wash_item.reasons:
                wash_counters[wash_column] = wash_counters.get(wash_column,0) + 1
    return {'review_columns':wash_counters,'observed':len(items),'accepted':sum(wash_item.accepted for wash_item in items),
            'out_of_support':sum(not wash_item.accepted for wash_item in items)}
