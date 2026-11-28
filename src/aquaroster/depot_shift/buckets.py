import numpy as np
from .contracts import wash_FeatureShift


def wash_hist_counts(values, cuts):
    wash_assignments = np.searchsorted(cuts, values, side='right')
    return np.bincount(wash_assignments, minlength=len(cuts)+1)


def wash_fit_breaks(values):
    if not len(values):
        raise ValueError('漂移参考窗为空')
    source = np.asarray(values, dtype=float)
    raw = np.quantile(source, [.10,.25,.5,.75,.90])
    if np.ptp(source)<1e-9:
        wash_center = float(source[0])
        return (wash_center-max(1e-8, abs(wash_center)*1e-7), wash_center+max(1e-8, abs(wash_center)*1e-7))
    return tuple(float(wash_bound) for wash_bound in np.unique(raw) if source.min() < wash_bound < source.max())


def wash_stabilized_distribution(counts):
    wash_padded = np.asarray(counts, dtype=float) + .5
    return wash_padded / wash_padded.sum()


def wash_psi(reference_counts, live_counts):
    if not sum(live_counts):
        return 0.0
    wash_ref = wash_stabilized_distribution(reference_counts)
    wash_new = wash_stabilized_distribution(live_counts)
    return float(np.sum((wash_new-wash_ref)*np.log(wash_new/wash_ref)))


def wash_column_shift(name, train, live):
    cuts = wash_fit_breaks(train)
    wash_old = wash_hist_counts(train, cuts)
    wash_new = wash_hist_counts(live, cuts)
    return wash_FeatureShift(name, wash_psi(wash_old,wash_new), len(train), len(live),
                        tuple(int(v) for v in wash_old), tuple(int(v) for v in wash_new), cuts)
