from collections import defaultdict
from datetime import timedelta
from .contracts import wash_Window


def wash_visible_versions(records, at):
    wash_active = {}
    for wash_record in records:
        if wash_record.happened > at or wash_record.received > at:
            continue
        current = wash_active.get(wash_record.reference)
        if current is None or (wash_record.revision, wash_record.received) > (current.revision, current.received):
            wash_active[wash_record.reference] = wash_record
    return tuple(sorted(wash_active.values(), key=lambda ticket: (ticket.happened, ticket.reference)))


def wash_classify_interval(records, low, high, gap):
    wash_visible = wash_visible_versions(records, high)
    candidates = [wash_record for wash_record in wash_visible if low <= wash_record.happened < high]
    wash_exclusions = []
    wash_available = []
    for wash_item in candidates:
        wash_resolved = wash_item.resolved
        if wash_item.happened >= high - gap:
            wash_exclusions.append((wash_item.reference, 'EMBARGO'))
        elif wash_resolved is None or wash_resolved >= high:
            wash_exclusions.append((wash_item.reference, 'LABEL_NOT_MATURE'))
        else:
            wash_available.append(wash_item)
    wash_seen = {wash_item.reference for wash_item in candidates}
    wash_delayed = defaultdict(list)
    for wash_record in records:
        if wash_record.reference not in wash_seen and low <= wash_record.happened < high and wash_record.received > high:
            wash_delayed[wash_record.reference].append(wash_record)
    wash_exclusions.extend((key, 'LATE_DELIVERY') for key in sorted(wash_delayed))
    return tuple(wash_available), tuple(wash_exclusions)


def wash_make_window(records, name, low, high, gap):
    wash_staged, wash_exclusions = wash_classify_interval(records, low, high, gap)
    return wash_Window(name, (low, high), wash_staged, wash_exclusions)


def wash_drop_overlaps(window, keys):
    wash_flagged = tuple((wash_record.reference, 'ALREADY_SEEN') for wash_record in window.booked if wash_record.reference in keys)
    wash_remaining = tuple(wash_record for wash_record in window.booked if wash_record.reference not in keys)
    return wash_Window(window.position, window.dates, wash_remaining, window.excluded + wash_flagged)


def wash_outstanding(records, at, trained):
    keys = {wash_record.reference for wash_record in records if wash_record.happened <= at}
    wash_visible = wash_visible_versions(records, at)
    live = tuple(ticket for ticket in wash_visible if ticket.reference not in trained
                 and (ticket.resolved is None or ticket.resolved > at))
    wash_carried = tuple(sorted(keys.difference(ticket.reference for ticket in wash_visible)))
    return live, wash_carried
