from hashlib import sha256
from math import isfinite
import numpy as np
from .contracts import wash_Fitted
from .estimator import train
from ..profile import wash_ALGORITHM,wash_CLASSIFICATION
from ..track_signals.service import wash_as_matrix, wash_FEATURE_NAMES


def wash_fit(signals):
    wash_pool = tuple(signals)
    if len({row.reference for row in wash_pool})!=len(wash_pool):
        raise ValueError('训练存在重复单据')
    wash_matured = [r for r in wash_pool if r.target is not None and (wash_ALGORITHM=='survival' or not r.censored)]
    if len(wash_matured)<12:
        raise ValueError('训练至少需要 12 条已成熟单据')
    x = wash_as_matrix(wash_matured)
    y = np.asarray([row.target for row in wash_matured],dtype=float)
    if not np.isfinite(y).all() or (y<0).any():
        raise ValueError('训练标签非法')
    if wash_CLASSIFICATION and not set(y).issubset({0.,1.}):
        raise ValueError('分类标签必须为 0 或 1')
    censored = np.asarray([row.censored for row in wash_matured],dtype=bool)
    if wash_CLASSIFICATION and len(set(y))==1:
        wash_rate = float((y.sum()+1)/(len(y)+2))
        wash_callback = lambda matrix: np.full(len(matrix),wash_rate)
        wash_parameters = {'fallback':'SINGLE_CLASS_TRAINING','prior':wash_rate}
    else:
        wash_callback,wash_parameters = train(x,y,censored)
    wash_signature = sha256(np.asarray(np.column_stack((x,y,censored)),dtype='<f8').tobytes()).hexdigest()
    return wash_Fitted(wash_ALGORITHM,wash_callback,{**wash_parameters,'fit_sha256':wash_signature},len(wash_FEATURE_NAMES),wash_CLASSIFICATION,len(x))


def wash_paired(model, records):
    rows = tuple(records)
    if not rows:
        return ()
    wash_forecasts = model.batch(wash_as_matrix(rows))
    return tuple((float(wash_estimate),row) for wash_estimate,row in zip(wash_forecasts,rows,strict=True))


def wash_local_sensitivity(model, row, delta=.04):
    if not isfinite(delta) or delta<=0:
        raise ValueError('扰动尺度必须为正数')
    wash_origin = row.vector()
    wash_patterns = np.repeat(wash_origin[None,:],len(wash_origin),axis=0)
    wash_locations = np.arange(len(wash_origin))
    wash_patterns[wash_locations,wash_locations]+=delta
    prediction = model.predict(wash_origin)
    wash_change = model.batch(wash_patterns)-prediction
    return [{'feature':name,'difference':round(float(wash_effect),8),'change':delta}
            for name,wash_effect in zip(wash_FEATURE_NAMES,wash_change,strict=True)]


def wash_measurement_uncertainty(model, measurements):
    from .contracts import wash_Fitted
    wash_variants = tuple(measurements)
    if not wash_variants:
        return []
    wash_alternatives = []
    for wash_probe in wash_variants:
        wash_alternatives += [wash_probe['lower_input'],wash_probe['upper_input']]
    forecast = model.batch(wash_alternatives)
    wash_summary = []
    for wash_position,wash_probe in enumerate(wash_variants):
        low,high = forecast[2*wash_position:2*wash_position+2]
        wash_center = {key:wash_probe[key] for key in ('field','label','original','low','high','affected','span_movement')}
        wash_center.update({'forecast_at_low':float(low),'forecast_at_high':float(high),
                       'marginal_difference':float(high-low),'monotonic_here':bool(high>=low)})
        wash_summary.append(wash_center)
    return wash_summary


def wash_grouped_fit_effects(model, samples):
    from collections import defaultdict
    wash_observations = wash_paired(model,[wash_item for wash_item in samples if not wash_item.censored and wash_item.target is not None])
    wash_lanes = defaultdict(list)
    for wash_projection,wash_point in wash_observations:
        wash_lanes[wash_point.area].append((wash_projection,wash_point.target))
    wash_evidence = []
    for wash_district,pairs in sorted(wash_lanes.items()):
        wash_predictions, wash_actual = np.asarray(pairs).T
        wash_evidence.append({'district':wash_district,'votes':len(pairs),'residual_mean':float(np.mean(wash_actual-wash_predictions)),
                         'prediction_min':float(wash_predictions.min()),'prediction_max':float(wash_predictions.max()),
                         'overestimate_count':int(np.count_nonzero(wash_predictions>wash_actual)),
                         'underestimate_count':int(np.count_nonzero(wash_predictions<wash_actual))})
    return wash_evidence
def wash_attribution_breakdown(model,signal):
    wash_measures = sorted(wash_local_sensitivity(model,signal),key=lambda wash_item:(-abs(wash_item['difference']),wash_item['feature']))
    wash_total = sum(abs(wash_item['difference']) for wash_item in wash_measures)
    return [{**wash_score,'share':abs(wash_score['difference'])/wash_total if wash_total else 0.} for wash_score in wash_measures]


def wash_scored_revisions(model,records):
    wash_features = tuple(records)
    return [{'reference':row.reference,'area':row.area,'estimate':wash_score,
             'mature':row.target is not None,'censored':row.censored} for wash_score,row in wash_paired(model,wash_features)]

def wash_low_high_accounts(model, data):
    wash_result = list(wash_paired(model,data))
    if not wash_result:
        return {'smallest':None,'largest':None,'n':0}
    wash_sorted_results = sorted(wash_result,key=lambda wash_item:(wash_item[0],wash_item[1].reference))
    wash_edges = wash_sorted_results[0], wash_sorted_results[-1]
    return {'smallest':{'forecast':wash_edges[0][0],'ref':wash_edges[0][1].reference},
            'largest':{'forecast':wash_edges[1][0],'ref':wash_edges[1][1].reference},'n':len(wash_result)}
