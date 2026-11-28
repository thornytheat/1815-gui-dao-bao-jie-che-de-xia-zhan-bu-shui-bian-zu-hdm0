from statistics import median

import numpy as np

from .calibration import wash_calibrate
from .contracts import wash_AreaCalibration, wash_CalibrationPolicy
from ..profile import wash_AREA_NAMES

wash_MIN_FIT = 8
wash_MIN_HOLDOUT = 8
wash_LOSS_TOLERANCE = 1e-9
wash_COMPOSITION_THRESHOLD = .05
wash_WITHIN_DRIFT_TOLERANCE = .15


def wash_settled(pairs):
    return [(forecast, row) for forecast, row in pairs if row.target is not None and not row.censored]


def wash_area_shares(areas):
    wash_counts = {}
    for wash_area in areas:
        wash_counts[wash_area] = wash_counts.get(wash_area, 0) + 1
    wash_total = len(areas)
    if not wash_total:
        return {}
    return {wash_area: wash_count/wash_total for wash_area, wash_count in wash_counts.items()}


def wash_composition_balance(reference_areas, present_areas):
    """Total-variation distance between the two area mixes."""
    wash_reference = wash_area_shares(reference_areas)
    wash_present = wash_area_shares(present_areas)
    if not wash_reference or not wash_present:
        return 0.
    wash_names = set(wash_reference) | set(wash_present)
    return sum(abs(wash_present.get(name, 0.)-wash_reference.get(name, 0.)) for name in wash_names)/2


def wash_median_residual(rows, mapping):
    wash_values = [mapping.apply(forecast)-row.target for forecast, row in rows]
    if not wash_values:
        return None
    return float(median(wash_values))


def wash_within_area_drift(reference_rows, holdout_rows, mapping):
    """Per-area location shift of residuals, measured on settled rows only."""
    wash_before = wash_median_residual(reference_rows, mapping)
    wash_after = wash_median_residual(holdout_rows, mapping)
    if wash_before is None or wash_after is None:
        return None
    return abs(wash_after-wash_before)


def wash_holdout_loss(rows, mapping, classification):
    if not rows:
        return None, None
    wash_metric = (lambda guess, actual: (guess-actual)**2) if classification else (lambda guess, actual: abs(guess-actual))
    wash_loss = [wash_metric(mapping.apply(forecast), row.target) for forecast, row in rows]
    wash_under = sum(mapping.apply(forecast) < row.target for forecast, row in rows)
    return float(np.mean(wash_loss)), int(wash_under)


def wash_candidate_order(source):
    return {'ORIGINAL': 0, 'LOCAL': 1, 'BORROWED': 2}[source]


def wash_composition_only(reference_rows, holdout_rows, present, original, *, areas=wash_AREA_NAMES,
                          drift_tolerance=wash_WITHIN_DRIFT_TOLERANCE, threshold=wash_COMPOSITION_THRESHOLD):
    """Whole-site mix change with unchanged within-area residuals keeps the original."""
    wash_reference_areas = [row.area for _, row in reference_rows]
    wash_mixing = [row.area for row in present] or [row.area for _, row in holdout_rows]
    if not wash_reference_areas or not wash_mixing:
        return False, 0.
    wash_shift = wash_composition_balance(wash_reference_areas, wash_mixing)
    wash_drifts = [wash_within_area_drift([pair for pair in reference_rows if pair[1].area == area],
                                          [pair for pair in holdout_rows if pair[1].area == area], original)
                   for area in areas]
    wash_drifts = [value for value in wash_drifts if value is not None]
    return (wash_shift >= threshold and bool(wash_drifts) and max(wash_drifts) <= drift_tolerance), wash_shift


def wash_select_area_calibrations(reference_pairs, holdout_pairs, present, original, classification, *,
                                  areas=wash_AREA_NAMES, min_fit=wash_MIN_FIT,
                                  min_holdout=wash_MIN_HOLDOUT, tolerance=wash_LOSS_TOLERANCE,
                                  composition_threshold=wash_COMPOSITION_THRESHOLD,
                                  drift_tolerance=wash_WITHIN_DRIFT_TOLERANCE):
    """Choose one calibration per area without letting future outcomes into the fit.

    ``reference_pairs`` only contains rows that were both received and settled
    before the calibration window closed.  Candidates are fitted on that window
    and compared with the incumbent on the same holdout window; live rows are
    never scored against unknown outcomes.
    """
    settled_reference = wash_settled(reference_pairs)
    settled_holdout = wash_settled(holdout_pairs)
    composition_only, composition_shift = wash_composition_only(
        settled_reference, settled_holdout, present, original,
        drift_tolerance=drift_tolerance, threshold=composition_threshold)
    wash_drifts = {area: wash_within_area_drift([pair for pair in settled_reference if pair[1].area == area],
                                                 [pair for pair in settled_holdout if pair[1].area == area],
                                                 original)
                   for area in areas}

    wash_entries = []
    for area in areas:
        wash_own = [pair for pair in settled_reference if pair[1].area == area]
        wash_others = [pair for pair in settled_reference if pair[1].area != area]
        wash_holdout = [pair for pair in settled_holdout if pair[1].area == area]
        wash_incumbent_loss, wash_incumbent_under = wash_holdout_loss(wash_holdout, original, classification)
        wash_rejected = []
        wash_candidates = [('ORIGINAL', original)]
        if len(wash_own) < min_fit:
            wash_rejected.append('LOCAL_LOW_SUPPORT')
        else:
            wash_candidates.append(('LOCAL', wash_calibrate(wash_own, classification)))
        if len(wash_others) < min_fit:
            wash_rejected.append('BORROWED_LOW_SUPPORT')
        else:
            wash_candidates.append(('BORROWED', wash_calibrate(wash_others, classification)))

        if composition_only:
            wash_selected = 'ORIGINAL'
            wash_mapping = original
            wash_selected_loss, wash_selected_under = wash_incumbent_loss, wash_incumbent_under
            wash_rejected.append('COMPOSITION_ONLY_SHIFT')
        elif len(wash_holdout) < min_holdout:
            wash_selected = 'ORIGINAL'
            wash_mapping = original
            wash_selected_loss, wash_selected_under = wash_incumbent_loss, wash_incumbent_under
            wash_rejected.append('HOLDOUT_WITHOUT_SUPPORT')
        else:
            wash_scored = [('ORIGINAL', original, wash_incumbent_loss, wash_incumbent_under)]
            for source, wash_mapping in wash_candidates:
                if source == 'ORIGINAL':
                    continue
                if wash_mapping.status in {'NO_LABELS', 'SINGLE_CLASS', 'LOW_SUPPORT'}:
                    wash_rejected.append(f'{source}_UNUSABLE_CALIBRATION')
                    continue
                wash_loss, wash_under = wash_holdout_loss(wash_holdout, wash_mapping, classification)
                if wash_incumbent_loss is not None and wash_loss > wash_incumbent_loss+tolerance:
                    wash_rejected.append(f'{source}_WORSE_HOLDOUT_MAE')
                    continue
                wash_gain = wash_under < wash_incumbent_under or wash_loss < wash_incumbent_loss-tolerance
                if not wash_gain:
                    wash_rejected.append(f'{source}_NOT_BETTER')
                    continue
                wash_scored.append((source, wash_mapping, wash_loss, wash_under))
            wash_best = min(wash_scored, key=lambda item: (item[3], item[2], wash_candidate_order(item[0])))
            wash_selected, wash_mapping, wash_selected_loss, wash_selected_under = wash_best
        wash_entries.append(wash_AreaCalibration(
            area, wash_mapping, wash_selected, len(wash_own), len(wash_others), len(wash_holdout),
            wash_drifts[area], tolerance, wash_selected_loss, wash_incumbent_loss,
            wash_selected_under, wash_incumbent_under,
            tuple(wash_rejected)))
    return wash_CalibrationPolicy(tuple(wash_entries), tolerance, composition_shift, composition_only)
