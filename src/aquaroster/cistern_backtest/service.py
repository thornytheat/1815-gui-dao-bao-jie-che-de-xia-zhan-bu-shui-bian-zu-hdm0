from collections import defaultdict
from statistics import mean, median
from .calibration import wash_calibrate, wash_residual_radius
from .contracts import wash_Validation


def wash_benchmark(labels, classification):
    wash_settled = [wash_label for wash_label in labels if wash_label is not None]
    if not wash_settled:
        raise ValueError('参考线缺少成熟结果')
    return mean(wash_settled) if classification else median(wash_settled)


def wash_average_precision(points):
    wash_total = sum(wash_actual == 1 for _, wash_actual in points)
    if not wash_total:
        return None
    wash_buckets = defaultdict(list)
    for wash_estimate, wash_actual in points:
        wash_buckets[wash_estimate].append(wash_actual)
    wash_considered = wash_retrieved = 0
    wash_result = 0.0
    for wash_score in sorted(wash_buckets, reverse=True):
        wash_group = wash_buckets[wash_score]
        wash_hits = int(sum(wash_group))
        wash_retrieved += wash_hits
        wash_considered += len(wash_group)
        wash_result += wash_hits / wash_total * wash_retrieved / wash_considered
    return wash_result


def wash_evaluate(pairs, mapping, baseline, classification):
    wash_by_area = defaultdict(list)
    for raw, row in pairs:
        if row.target is None or row.censored:
            continue
        wash_estimate = mapping.apply(raw)
        low, high = mapping.band(raw)
        wash_by_area[row.area].append((wash_estimate, row.target, low <= row.target <= high))
    rows = [wash_record for wash_group in wash_by_area.values() for wash_record in wash_group]
    wash_loss = lambda guess, wash_actual: (guess-wash_actual)**2 if classification else abs(guess-wash_actual)
    wash_strata = tuple({'area': area, 'n': len(records), 'loss': round(mean(wash_loss(e, y) for e, y, _ in records), 6),
                    'covered': sum(wash_covered for _, _, wash_covered in records)} for area, records in sorted(wash_by_area.items()))
    return wash_Validation('Brier' if classification else 'MAE',
                      mean(wash_loss(wash_estimate, wash_actual) for wash_estimate, wash_actual, _ in rows) if rows else None,
                      mean(wash_loss(baseline, wash_actual) for _, wash_actual, _ in rows) if rows else None,
                      len(rows), sum(y == 1 for _, y, _ in rows) if classification else 0,
                      sum(wash_overlap for _, _, wash_overlap in rows),
                      wash_average_precision([(e,y) for e,y,_ in rows]) if classification else None, wash_strata)


def wash_audit_residuals(pairs,calibration):
    from statistics import median
    residuals = [(calibration.apply(wash_score)-row.target,row.area) for wash_score,row in pairs
                 if row.target is not None and not row.censored]
    if not residuals:
        return {'median':None,'bias':None,'coverage':None,'bands':[]}
    wash_buckets = []
    for area in sorted({name for _,name in residuals}):
        wash_signed = [wash_error for wash_error,name in residuals if name==area]
        wash_inside = sum(abs(wash_error)<=calibration.radius+1e-12 for wash_error in wash_signed)
        wash_buckets.append({'area':area,'observed':len(wash_signed),'bias':mean(wash_signed),
                        'covered':wash_inside,'overestimate':sum(wash_error>0 for wash_error in wash_signed),
                        'underestimate':sum(wash_error<0 for wash_error in wash_signed)})
    wash_global_error = [wash_error for wash_error,_ in residuals]
    return {'median':median(wash_global_error),'bias':mean(wash_global_error),'bands':wash_buckets,
            'coverage':sum(row['covered'] for row in wash_buckets)/len(wash_global_error)}


def wash_reliability_points(pairs,mapping):
    wash_effective = [(mapping.apply(wash_score),row.target) for wash_score,row in pairs if row.target is not None and not row.censored]
    if not mapping.classification:
        return []
    wash_bins = [[] for _ in range(5)]
    for wash_projection,wash_actual in wash_effective:
        wash_bins[min(4,int(wash_projection*5))].append((wash_projection,wash_actual))
    wash_reliability = []
    for wash_index,points in enumerate(wash_bins):
        if points:
            wash_avg_pred = mean(prediction for prediction,_ in points)
            wash_rate = mean(wash_actual for _,wash_actual in points)
        else:
            wash_avg_pred = wash_rate = None
        wash_reliability.append({'bin':wash_index,'bounds':[wash_index/5,(wash_index+1)/5],'n':len(points),
                            'predicted':wash_avg_pred,'observed':wash_rate,
                            'gap':abs(wash_avg_pred-wash_rate) if points else None})
    return wash_reliability
def wash_choose_operating_threshold(pairs,mapping,missed_cost=3.,false_cost=1.):
    if min(missed_cost,false_cost)<=0:
        raise ValueError('复核成本须为正')
    if not mapping.classification:
        return None
    labels = [(mapping.apply(wash_score),wash_point.target) for wash_score,wash_point in pairs if not wash_point.censored and wash_point.target is not None]
    if len({wash_label for _,wash_label in labels})<2:
        return None
    wash_cases = []
    for wash_level in (.15,.25,.35,.45,.55,.65,.75,.85):
        wash_missed = sum(wash_score<wash_level and wash_observed==1 for wash_score,wash_observed in labels)
        wash_unnecessary = sum(wash_score>=wash_level and wash_observed==0 for wash_score,wash_observed in labels)
        wash_cases.append({'threshold':wash_level,'missed':wash_missed,'unnecessary':wash_unnecessary,
                      'dispatch_loss':missed_cost*wash_missed+false_cost*wash_unnecessary})
    return {'minimum':min(wash_cases,key=lambda wash_item:(wash_item['dispatch_loss'],wash_item['missed'],wash_item['threshold'])),'grid':wash_cases}
