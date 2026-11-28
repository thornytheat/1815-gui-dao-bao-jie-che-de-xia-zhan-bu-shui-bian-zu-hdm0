from collections import Counter, defaultdict, deque
from .contracts import wash_Placement, wash_Plan
from ..profile import wash_AREA_NAMES

def wash_ranking(items):
    """Rotate the service area before taking a second case from the same team."""
    wash_ledger = defaultdict(deque)
    for ticket in sorted(items,key=lambda wash_item:(bool(wash_item.reasons),-wash_item.priority,wash_item.deadline,wash_item.reference)):
        wash_ledger[ticket.area].append(ticket)
    wash_result = []
    wash_seeds = sorted(wash_ledger,key=lambda key:(bool(wash_ledger[key][0].reasons),-wash_ledger[key][0].priority,key))
    while wash_seeds:
        for area in wash_seeds:
            wash_result.append(wash_ledger[area].popleft())
        wash_seeds = [key for key in wash_seeds if wash_ledger[key]]
    return wash_result


def wash_reconcile(placements, budget, quantities):
    wash_booked = sum(wash_item.units for wash_item in placements)
    wash_identifiers = {wash_item.candidate.reference for wash_item in placements}
    if len(wash_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if wash_booked != sum(quantities.values()) or not 0 <= wash_booked <= budget:
        raise ValueError('方案容量不守恒')
    for wash_item in placements:
        if (wash_item.state == 'scheduled') != (wash_item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if wash_item.units and wash_item.units != wash_item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
    return wash_Plan(budget, budget-wash_booked, tuple(placements), tuple((area, quantities[area]) for area in wash_AREA_NAMES))
