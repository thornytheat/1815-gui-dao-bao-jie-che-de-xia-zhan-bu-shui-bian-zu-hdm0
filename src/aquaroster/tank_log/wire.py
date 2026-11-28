import csv
import io
import json
from hashlib import sha256
from .contracts import wash_Export


def wash_canonical_json(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def wash_fingerprint(payload):
    return sha256(wash_canonical_json(payload).encode()).hexdigest()


def wash_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'"+value
    return value


def wash_export_plan(plan, reference):
    wash_buffer = io.StringIO(newline='')
    wash_writer = csv.writer(wash_buffer,lineterminator='\r\n')
    wash_writer.writerow(['reference','area','prediction','lower','upper','revision','state','units','resolution'])
    for wash_entry in plan.queue:
        wash_item = wash_entry.candidate
        wash_writer.writerow([wash_cell(wash_item.reference),wash_cell(wash_item.area),wash_item.prediction,*wash_item.band,wash_item.source_revision,
                         wash_entry.state,wash_entry.units,'|'.join(wash_entry.resolution)])
    wash_contents = wash_buffer.getvalue().encode('utf-8-sig')
    return wash_Export(wash_contents,'aquaroster-'+reference[:12]+'.csv',sha256(wash_contents).hexdigest(),len(plan.queue))
