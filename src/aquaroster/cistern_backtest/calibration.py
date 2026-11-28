import math
import numpy as np
from .contracts import wash_Calibration


def wash_stable_probability(logits):
    return np.exp(-np.logaddexp(0.0, -np.asarray(logits, dtype=float)))


def wash_observed_pairs(pairs):
    return [(forecast, row.target) for forecast, row in pairs if row.target is not None and not row.censored]


def wash_residual_radius(residuals):
    residuals = sorted(float(abs(wash_error)) for wash_error in residuals)
    if not residuals:
        return 0.0
    wash_rank = min(len(residuals), math.ceil((len(residuals) + 1) * .80))
    return residuals[wash_rank - 1]


def wash_calibrate(pairs, classification):
    wash_known = wash_observed_pairs(pairs)
    if not wash_known:
        return wash_Calibration(0., 1., 1. if classification else 0., 0, 'NO_LABELS', classification)
    wash_estimated, wash_measured = np.asarray(wash_known, dtype=float).T
    if classification and len(set(wash_measured)) < 2:
        return wash_Calibration(0., 1., wash_residual_radius(wash_estimated-wash_measured), len(wash_known), 'SINGLE_CLASS', classification)
    if len(wash_known) < 8:
        return wash_Calibration(0., 1., wash_residual_radius(wash_estimated-wash_measured), len(wash_known), 'LOW_SUPPORT', classification)
    if classification:
        wash_limited = np.clip(wash_estimated, 1e-6, 1.-1e-6)
        logits = np.log(wash_limited / (1-wash_limited))
        wash_alternatives = []
        for wash_temp in (.70, .85, 1., 1.15, 1.4, 1.8):
            wash_probabilities = wash_stable_probability(logits / wash_temp)
            wash_alternatives.append((float(np.mean((wash_probabilities-wash_measured)**2)), abs(wash_temp-1.), wash_temp))
        wash_temperature = min(wash_alternatives)[2]
        wash_shaped = wash_stable_probability(logits / wash_temperature)
        wash_spread = float(np.var(wash_shaped))
        wash_slope = float(np.clip(np.mean((wash_shaped-wash_shaped.mean()) * (wash_measured-wash_measured.mean())) / (wash_spread+.022), .50, 1.35))
        wash_bias = float((wash_measured.mean() - wash_slope * wash_shaped.mean())*.65)
        # Keep the exported calibrator affine in raw probability and compare on the calibrator window.
        wash_candidate = np.clip(wash_bias+wash_slope*wash_estimated, 0., 1.)
        if np.mean((wash_candidate-wash_measured)**2) >= np.mean((wash_estimated-wash_measured)**2):
            wash_bias, wash_slope, wash_candidate = 0., 1., wash_estimated
        return wash_Calibration(wash_bias, wash_slope, wash_residual_radius(wash_candidate-wash_measured), len(wash_known), 'AFFINE_VALIDATED', True)
    wash_bias = float(np.median(wash_measured-wash_estimated))
    return wash_Calibration(wash_bias, 1., wash_residual_radius(wash_measured-wash_estimated-wash_bias), len(wash_known), 'RESIDUAL_VALIDATED', False)
