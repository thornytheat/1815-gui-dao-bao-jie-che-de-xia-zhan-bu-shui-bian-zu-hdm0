import numpy as np


def wash_design(matrix, anchors):
    wash_footprint, wash_passes, wash_old_water, wash_riders = matrix[:,:4].T
    wash_hinges = [np.maximum(wash_passes-wash_change,0.)*wash_footprint for wash_change in anchors]
    return np.column_stack((np.ones(len(matrix)),wash_footprint,wash_passes,wash_old_water,wash_riders,wash_footprint*wash_riders,*wash_hinges))


def train(x,y,censored):
    wash_knots = np.quantile(x[:,1],[.25,.53,.78])
    wash_factors = wash_design(x,wash_knots)
    wash_center = np.linalg.lstsq(wash_factors,y,rcond=1e-8)[0]
    wash_weights = np.ones(len(x))
    wash_penalty = np.diag([0.]+[.24]*5+[.54]*len(wash_knots))
    for _ in range(14):
        wash_residual = y-wash_factors@wash_center
        # Shift capacity targets above the center to absorb consecutive wash passes.
        wash_weights = np.where(wash_residual>0,1.35,.85)
        wash_center = np.linalg.solve((wash_factors.T*wash_weights)@wash_factors+wash_penalty,wash_factors.T@(wash_weights*y))
    def forecast(matrix):
        return wash_design(matrix,wash_knots)@wash_center
    return forecast, {'spline_knots':wash_knots.tolist(),'passes_water_coefficient':float(wash_center[2]),
                      'high_residual_weight':1.35,'underfill_count':int(sum(wash_weights>1))}
