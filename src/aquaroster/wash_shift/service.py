from collections import defaultdict
from hashlib import sha256
from .contracts import wash_ImportBatch, wash_Rejection
from .parser import wash_InvalidRow, wash_parse_rows, wash_parse_ticket


def wash_reconcile_delivery(payload):
    wash_indexed = defaultdict(list)
    wash_quarantine = []
    wash_delivery_count = 0
    for row, header, values in wash_parse_rows(payload):
        wash_delivery_count += 1
        if tuple(values) == header:
            wash_quarantine.append(wash_Rejection(row, '', 'REPEATED_HEADER', '交付文件分段表头'))
            continue
        wash_candidate = values[header.index('reference')] if len(values) == len(header) else ''
        try:
            wash_record = wash_parse_ticket(row, header, values)
        except wash_InvalidRow as wash_error:
            wash_quarantine.append(wash_Rejection(row, wash_candidate[:48], wash_error.code, str(wash_error)))
        else:
            wash_indexed[wash_record.identity()].append(wash_record)
    wash_accepted = []
    for key, wash_versions in sorted(wash_indexed.items()):
        wash_branches = {wash_item.payload() for wash_item in wash_versions}
        if len(wash_branches) == 1:
            wash_accepted.append(wash_versions[0])
            wash_rejected = wash_versions[1:]
            code = 'REDELIVERY'
        else:
            wash_rejected = wash_versions
            code = 'REVISION_CONFLICT'
        for wash_record in wash_rejected:
            wash_quarantine.append(wash_Rejection(wash_record.row, key[0], code, f'修订 {key[1]}'))
    wash_result = wash_ImportBatch(tuple(wash_accepted), tuple(sorted(wash_quarantine, key=lambda wash_item: wash_item.row)),
                         wash_delivery_count, sha256(payload).hexdigest())
    if not wash_result.reconciles:
        raise ValueError('导入笔数未对平')
    return wash_result
