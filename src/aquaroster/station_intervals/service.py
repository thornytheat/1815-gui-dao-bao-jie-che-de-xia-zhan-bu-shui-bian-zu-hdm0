from datetime import timedelta
from .contracts import wash_Replay
from .timeline import wash_make_window, wash_drop_overlaps, wash_outstanding, wash_visible_versions


def wash_for_decision(records, clock):
    records = tuple(records)
    gap = timedelta(hours=clock.embargo_hours)
    wash_fit = wash_make_window(records, '训练', clock.opened, clock.fit_end, gap)
    if wash_fit.count() < 12:
        raise ValueError('已成熟的训练单据少于 12 条')
    wash_cal = wash_make_window(records, '校准', clock.fit_end, clock.calibration_end, gap)
    wash_cal = wash_drop_overlaps(wash_cal, wash_fit.row_keys())
    wash_audit = wash_make_window(records, '留出', clock.calibration_end, clock.scored, gap)
    wash_observed = wash_fit.row_keys() | wash_cal.row_keys()
    wash_audit = wash_drop_overlaps(wash_audit, wash_observed)
    live, wash_carried = wash_outstanding(records, clock.scored, wash_observed | wash_audit.row_keys())
    return wash_Replay(wash_fit, wash_cal, wash_audit, live, wash_carried)


def wash_revision_chain(records, reference, at):
    wash_relevant = tuple(sorted((row for row in records if row.reference == reference), key=lambda row: row.revision))
    wash_visible = wash_visible_versions(wash_relevant, at)
    wash_winner = wash_visible[0].revision if wash_visible else None
    return tuple({**row.public(), 'state': '未到达' if row.received > at else
                  '使用中' if row.revision == wash_winner else '已替代'}
                 for row in wash_relevant)


def wash_embargo_audit(replay):
    wash_groups = [replay.fit, replay.calibration, replay.audit]
    return {'windows': replay.sections(), 'eligible': sum(wash_group.count() for wash_group in wash_groups),
            'pending_delivery': list(replay.carried),
            'label_not_mature': sum(wash_reason == 'LABEL_NOT_MATURE' for wash_group in wash_groups for _, wash_reason in wash_group.excluded)}


def wash_clock_diagnostics(records, replay, clock):
    from collections import Counter
    from .timeline import wash_visible_versions
    wash_active = wash_visible_versions(records, clock.scored)
    wash_by_key = {ticket.reference: ticket for ticket in wash_active}
    wash_transitions = Counter()
    wash_changes = []
    for wash_record in sorted(records, key=lambda wash_item:(wash_item.reference,wash_item.revision)):
        if wash_record.received > clock.scored or wash_record.happened > clock.scored:
            wash_transitions['FUTURE'] += 1
            wash_visible = wash_by_key.get(wash_record.reference)
            if wash_visible:
                wash_changes.append({'reference':wash_visible.reference,'active_version':wash_visible.revision,
                                'excluded_revision':wash_record.revision,'received':wash_record.received.isoformat()})
        elif wash_by_key[wash_record.reference].revision != wash_record.revision:
            wash_transitions['SUPERSEDED'] += 1
        elif wash_record.resolved and wash_record.resolved <= clock.scored:
            wash_transitions['CLOSED'] += 1
        else:
            wash_transitions['OPEN'] += 1
    return {'by_status':dict(wash_transitions),'changes':wash_changes,'total':sum(wash_transitions.values()),
            'queued':len(replay.live),'oldest_live':min((r.happened.isoformat() for r in replay.live),default=None)}
def wash_cutoff_comparison(records,reference,at,other):
    wash_earlier = wash_revision_chain(records,reference,min(at,other))
    wash_later = wash_revision_chain(records,reference,max(at,other))
    wash_selected = lambda values: next((row for row in values if row['state']=='使用中'),None)
    return {'before':wash_selected(wash_earlier),'after':wash_selected(wash_later),'changed':wash_selected(wash_earlier)!=wash_selected(wash_later)}
