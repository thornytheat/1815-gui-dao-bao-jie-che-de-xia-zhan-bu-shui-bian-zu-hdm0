from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from csv import DictReader
from io import StringIO
import pytest
from aquaroster.tank_log.service import wash_ReceiptStore,wash_export_plan,wash_fingerprint
from aquaroster.tank_log.contracts import wash_StalePlan,wash_ReplayConflict


def test_delivery_csv_has_exact_count_and_capacity(session):
    key,plan,_=session.preview()
    wash_result=wash_export_plan(plan,key)
    rows=list(DictReader(StringIO(wash_result.contents.decode('utf-8-sig'))))
    assert len(rows)==wash_result.row_count==len(plan.queue)
    assert sum(int(row['units']) for row in rows)==plan.summary()['used']
    assert sha256(wash_result.contents).hexdigest()==wash_result.sha256


def test_issue_is_idempotent_and_versioned(tmp_path):
    store=wash_ReceiptStore(tmp_path/'book.db')
    wash_first,wash_fresh=store.publish('same-key','测试复核员',0,{'slots':9})
    wash_again,wash_replayed=store.publish('same-key','测试复核员',0,{'slots':9})
    assert wash_first==wash_again and wash_fresh and not wash_replayed
    wash_next_row,_=store.publish('different-key','测试复核员',1,{'slots':10})
    assert wash_next_row.revision==2 and wash_next_row.supersedes==wash_first.fingerprint
    assert store.revision(1)==wash_first


def test_changed_input_rejects_old_preview(session):
    # TRAP-54
    before,_,_=session.preview()
    wash_different,_,_=session.preview(0)
    assert before!=wash_different
    assert before==session.preview()[0]
    assert wash_fingerprint({'b':2,'a':1})==wash_fingerprint({'a':1,'b':2})


def test_changed_replay_payload_reports_conflict(tmp_path):
    store=wash_ReceiptStore(tmp_path/'book.db')
    store.publish('same-key','测试复核员',0,{'slots':9})
    with pytest.raises(wash_ReplayConflict):
        store.publish('same-key','测试复核员',1,{'slots':15})
    assert len(store.timeline())==1


def test_concurrent_version_collision_never_double_signs(tmp_path):
    store=wash_ReceiptStore(tmp_path/'book.db')
    def perform(j):
        try:
            return store.publish(f'key-{j}','测试复核员',0,{'candidate':j})[0].revision
        except wash_StalePlan:
            return None
    with ThreadPoolExecutor(max_workers=3) as wash_workers:
        wash_results=list(wash_workers.map(perform,range(3)))
    assert wash_results.count(1)==1
    assert len(store.timeline())==1


def test_sql_parameters_keep_operator_text(tmp_path):
    store=wash_ReceiptStore(tmp_path/'book.db')
    operator="O'Liu / 晚班"
    wash_result,_=store.publish('safe-idempotency',operator,0,{'sheet':'完整'})
    assert wash_result.operator==operator
    assert store.latest().payload=={'sheet':'完整'}


def test_signoff_verification_detects_changed_payload(tmp_path):
    from aquaroster.tank_log.service import wash_verify_receipt_chain
    store=wash_ReceiptStore(tmp_path/'book.db')
    wash_original,_=store.publish('version-one','测试复核员',0,{'slots':9})
    store.publish('version-two','测试复核员',1,{'slots':10})
    assert wash_verify_receipt_chain(store)['healthy']
    from contextlib import closing
    with closing(store.connect()) as wash_conn:
        wash_conn.execute('UPDATE runbook SET document=? WHERE revision=?',('{"slots":11}',wash_original.revision))
    wash_audit=wash_verify_receipt_chain(store)
    assert not wash_audit['healthy']
    assert wash_audit['violations']==['PAYLOAD_MISMATCH:1']


def test_signed_report_totals_can_be_replayed(session,tmp_path):
    from aquaroster.tank_log.service import wash_signed_batch_totals,wash_signed_review_queue
    store=wash_ReceiptStore(tmp_path/'book.db')
    wash_signed=session.document()
    wash_entry,_=store.publish('docket-check','测试复核员',0,wash_signed)
    report=wash_signed_batch_totals(store,wash_entry.revision)
    assert report['cleared'] and report['total']==wash_signed['summary']['total']
    assert sum(report['by_area'].values())==wash_signed['summary']['used']
    wash_jobs=wash_signed_review_queue(store,wash_entry.revision)
    assert all(row['state']=='manual' for row in wash_jobs)
    assert len(wash_jobs)==wash_signed['summary']['states']['manual']
    assert wash_signed_batch_totals(store,77) is None
    assert wash_signed_review_queue(store,77) is None
