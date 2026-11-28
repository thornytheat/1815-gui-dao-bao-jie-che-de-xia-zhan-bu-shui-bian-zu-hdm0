from collections import Counter
from .contracts import wash_ShiftReport
from .buckets import wash_column_shift, wash_fit_breaks, wash_hist_counts, wash_psi
from ..track_signals.service import wash_FEATURE_NAMES, wash_support_check
from ..profile import wash_AREA_NAMES


def wash_watch(reference, present, geometry):
    wash_known = {row.area for row in reference}
    wash_outside = Counter(row.area for row in present if not wash_support_check(row, geometry, wash_known).accepted)
    wash_old_areas = Counter(row.area for row in reference)
    wash_new_areas = Counter(row.area for row in present)
    wash_buckets = [wash_column_shift(name, [r.number[i] for r in reference], [r.number[i] for r in present])
               for i, name in enumerate(wash_FEATURE_NAMES)]
    wash_risk = sum(wash_outside.values())
    wash_areas = tuple({'area': name, 'training': wash_old_areas[name], 'current': wash_new_areas[name], 'outside': wash_outside[name],
                   'share_delta': round(wash_new_areas[name]/max(1,len(present))-wash_old_areas[name]/max(1,len(reference)), 5)}
                  for name in wash_AREA_NAMES)
    wash_maximum = max(wash_entry.divergence for wash_entry in wash_buckets)
    if not present:
        wash_level = 'EMPTY'
    elif wash_risk/len(present) > .25:
        wash_level = 'HIGH_OOD'
    elif wash_maximum >= .25:
        wash_level = 'WATCH_SHIFT'
    else:
        wash_level = 'STABLE'
    return wash_ShiftReport(tuple(sorted(wash_buckets,key=lambda row: (-row.divergence, row.column))), wash_areas, wash_level, len(present), wash_risk)


def wash_largest_contributors(report, take=3):
    if take < 1:
        raise ValueError('至少保留一列漂移证据')
    return tuple(wash_feature.public() for wash_feature in report.features[:take])


def wash_conditional_population(report, reference, present):
    # A global mix change can hide a stable process in each work area.
    wash_evidence = []
    for area in wash_AREA_NAMES:
        wash_previous = tuple(row for row in reference if row.area==area)
        current = tuple(row for row in present if row.area==area)
        if not wash_previous or not current:
            wash_evidence.append({'area':area,'state':'NO_PAIR','source':len(wash_previous),'present':len(current),'variables':[]})
            continue
        wash_components = []
        for wash_column, name in enumerate(wash_FEATURE_NAMES):
            source = [row.number[wash_column] for row in wash_previous]
            wash_delivered = [row.number[wash_column] for row in current]
            wash_candidate = wash_column_shift(name,source,wash_delivered)
            wash_overall = next(wash_item for wash_item in report.features if wash_item.column==wash_candidate.column)
            wash_components.append({'feature':name,'conditional_psi':wash_candidate.divergence,
                               'global_psi':wash_overall.divergence,'excess':wash_candidate.divergence-wash_overall.divergence})
        wash_evidence.append({'area':area,'state':'LOW_COUNTS' if min(len(wash_previous),len(current))<8 else 'COMPARABLE',
                         'source':len(wash_previous),'present':len(current),
                         'variables':sorted(wash_components,key=lambda wash_item:(-wash_item['conditional_psi'],wash_item['feature']))})
    return wash_evidence


def wash_isolate_mix(reference,present):
    wash_source_areas = Counter(wash_item.area for wash_item in reference)
    wash_current_areas = Counter(wash_item.area for wash_item in present)
    if not wash_source_areas or not wash_current_areas:
        return {'balance':0.,'focus':None,'rows':[]}
    wash_n_old,wash_n_new = sum(wash_source_areas.values()),sum(wash_current_areas.values())
    wash_entries = []
    for area in wash_AREA_NAMES:
        wash_previous = wash_source_areas[area]/wash_n_old
        current = wash_current_areas[area]/wash_n_new
        wash_entries.append({'area':area,'before':wash_previous,'now':current,'distance':abs(current-wash_previous)})
    wash_dominant = max(wash_entries,key=lambda wash_item:(wash_item['distance'],wash_item['area']))
    return {'balance':sum(wash_item['distance'] for wash_item in wash_entries)/2,'focus':wash_dominant['area'],'rows':wash_entries}


def wash_window_feedback(area, baseline, current, threshold=.25):
    from math import isfinite
    if threshold<=0 or not isfinite(threshold):
        raise ValueError('漂移报警线须为正有限值')
    baseline = [row for row in baseline if row.area==area]
    current = [row for row in current if row.area==area]
    if not baseline or not current:
        return []
    wash_identified = []
    for wash_column, name in enumerate(wash_FEATURE_NAMES):
        wash_score = wash_column_shift(name,[row.number[wash_column] for row in baseline],[row.number[wash_column] for row in current])
        if wash_score.divergence>=threshold:
            wash_identified.append(wash_score.public())
    return sorted(wash_identified,key=lambda wash_item:(-wash_item['psi'],wash_item['feature']))
def wash_paired_historical_reasons(present,geometry,reference):
    wash_known = {wash_record.area for wash_record in reference}
    wash_suspect = [wash_support_check(wash_record,geometry,wash_known) for wash_record in present]
    counts = Counter(code for wash_finding in wash_suspect for code in wash_finding.reasons)
    return {'items':len(wash_suspect),'review':sum(not wash_finding.accepted for wash_finding in wash_suspect),
            'reasons':dict(counts),'furthest':max((wash_item.novelty for wash_item in wash_suspect),default=0.)}

def wash_observable_shift_alerts(present, reference, geometry):
    current = tuple(present)
    wash_training = tuple(reference)
    wash_changes = wash_watch(wash_training,current,geometry)
    return [{'area':area,'alerts':wash_window_feedback(area,wash_training,current)} for area in wash_AREA_NAMES
            if any(wash_part['area']==area and wash_part['current']>=3 for wash_part in wash_changes.areas)]
