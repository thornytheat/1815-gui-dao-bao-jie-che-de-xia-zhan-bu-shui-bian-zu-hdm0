from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from .contracts import wash_Receipt, wash_ReplayConflict, wash_StalePlan
from .wire import wash_canonical_json, wash_fingerprint, wash_export_plan


class wash_ReceiptStore:
    def __init__(self,path):
        self.path = str(path)
        with closing(self.connect()) as connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS runbook(
                revision INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
                operator TEXT NOT NULL, issued_at TEXT NOT NULL, document TEXT NOT NULL, supersedes TEXT)''')

    def connect(self):
        connection = sqlite3.connect(self.path,timeout=12,isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def hydrate(row):
        if row is None:
            return None
        return wash_Receipt(row['revision'],row['fingerprint'],row['operator'],row['issued_at'],
                       json.loads(row['document']),row['supersedes'])

    def latest(self):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())

    def revision(self, number):
        with closing(self.connect()) as connection:
            return self.hydrate(connection.execute('SELECT * FROM runbook WHERE revision=?',(number,)).fetchone())

    def timeline(self):
        with closing(self.connect()) as connection:
            return [dict(row) for row in connection.execute(
                'SELECT revision, fingerprint,operator,issued_at,supersedes FROM runbook ORDER BY revision DESC')]

    def publish(self,key,operator,expected,content):
        operator = operator.strip()
        if not 4 <= len(key) <= 96 or not 1 <= len(operator) <= 64:
            raise ValueError('签发人或重放标识格式错误')
        identity = wash_fingerprint(content)
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            existing = self.hydrate(connection.execute('SELECT * FROM runbook WHERE key=?',(key,)).fetchone())
            if existing:
                if existing.fingerprint != identity or existing.operator != operator:
                    raise wash_ReplayConflict('重放标识已绑定其他内容')
                return existing, False
            current = self.hydrate(connection.execute('SELECT * FROM runbook ORDER BY revision DESC LIMIT 1').fetchone())
            version = current.revision if current else 0
            if expected != version:
                raise wash_StalePlan(f'当前签发版本为 {version}')
            issued = datetime.now(timezone.utc).isoformat()
            supersedes = current.fingerprint if current else None
            receipt = wash_Receipt(version+1,identity,operator,issued,content,supersedes)
            connection.execute('INSERT INTO runbook VALUES (?,?,?,?,?,?,?)',
                               (receipt.revision,key,identity,operator,issued,wash_canonical_json(content),supersedes))
            return receipt, True


def wash_verify_receipt_chain(store):
    wash_index = list(reversed(store.timeline()))
    wash_previous = None
    wash_issues = []
    for wash_counter, wash_descriptor in enumerate(wash_index,1):
        row = store.revision(wash_descriptor['revision'])
        if row.revision!=wash_counter:
            wash_issues.append(f'REVISION_GAP:{row.revision}')
        if row.supersedes!=wash_previous:
            wash_issues.append(f'SUPERSEDES_MISMATCH:{row.revision}')
        if row.fingerprint!=wash_fingerprint(row.payload):
            wash_issues.append(f'PAYLOAD_MISMATCH:{row.revision}')
        wash_previous = row.fingerprint
    return {'healthy':len(wash_issues)==0,'versions':len(wash_index),'last':wash_previous,'violations':wash_issues}


def wash_signed_batch_totals(store,revision):
    from collections import defaultdict
    row = store.revision(revision)
    if row is None:
        return None
    if not {'queue','summary'} <= row.payload.keys():
        raise ValueError('签发回执没有方案清单')
    wash_numbers = defaultdict(int)
    wash_state_count = defaultdict(int)
    wash_references = set()
    for wash_item in row.payload['queue']:
        if wash_item['reference'] in wash_references:
            raise ValueError('签发快照含同号单据')
        wash_references.add(wash_item['reference'])
        wash_numbers[wash_item['area']] += wash_item['units']
        wash_state_count[wash_item['state']] += 1
    source = row.payload['summary']
    wash_cons = source['used']==sum(wash_numbers.values()) and len(wash_references)==source['total']
    return {'revision':revision,'fingerprint':row.fingerprint,'cleared':wash_cons,
            'by_area':dict(wash_numbers),'states':dict(wash_state_count),'total':len(wash_references),
            'capacity':source['capacity'],'remaining':source['remaining']}


def wash_signed_review_queue(store,revision):
    wash_signed = store.revision(revision)
    if wash_signed is None:
        return None
    return sorted((wash_entry for wash_entry in wash_signed.payload['queue'] if wash_entry['state']=='manual'),
                  key=lambda wash_item:(wash_item['deadline'],wash_item['area'],wash_item['reference']))
