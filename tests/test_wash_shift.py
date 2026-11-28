from io import StringIO
import csv
import pytest
from aquaroster.workflow import wash_DEFAULT_INPUT
from aquaroster.wash_shift.service import wash_reconcile_delivery
from aquaroster.wash_shift.parser import number,wash_timestamp,wash_InvalidRow


def test_delivery_conservation():
    wash_result = wash_reconcile_delivery(wash_DEFAULT_INPUT.read_bytes())
    assert wash_result.reconciles
    assert wash_result.delivery_count > 220
    assert len(wash_result.digest) == 64
    assert len({wash_entry.identity() for wash_entry in wash_result.rows}) == len(wash_result.rows)


def test_revision_collision_quarantines_both():
    # TRAP-14
    wash_batch = wash_reconcile_delivery(wash_DEFAULT_INPUT.read_bytes())
    wash_conflicts = [row for row in wash_batch.rejected if row.reason=='REVISION_CONFLICT']
    assert len(wash_conflicts)==2
    assert wash_conflicts[0].reference==wash_conflicts[1].reference
    assert all(wash_entry.reference!=wash_conflicts[0].reference for wash_entry in wash_batch.rows)


def test_duplicate_is_not_a_conflict():
    wash_batch = wash_reconcile_delivery(wash_DEFAULT_INPUT.read_bytes())
    wash_duplicate = next(row for row in wash_batch.rejected if row.reason=='REDELIVERY')
    wash_winning = [row for row in wash_batch.rows if row.reference==wash_duplicate.reference]
    assert len(wash_winning)==1 and wash_winning[0].row<wash_duplicate.row


def test_flexible_number_with_strict_groups():
    assert number('１,２３０.５','reading')==1230.5
    with pytest.raises(wash_InvalidRow,match='reading'):
        number('1,2','reading')
    with pytest.raises(wash_InvalidRow) as wash_error:
        number('NaN','outcome')
    assert wash_error.value.code=='NONFINITE_READING'


def test_explicit_offset_and_clock_order():
    assert wash_timestamp('2025-04-08T08:00+08:00','received')==wash_timestamp('2025-04-08T00:00Z','received')
    with pytest.raises(wash_InvalidRow) as wash_error:
        wash_timestamp('2025-04-08T08:00','received')
    assert wash_error.value.code=='BAD_TIMESTAMP'


def test_empty_schema_is_a_delivery_error():
    with pytest.raises(ValueError,match='列缺失'):
        wash_reconcile_delivery(b'unknown\n')


def test_reordered_header_preserves_payloads():
    source=list(csv.reader(StringIO(wash_DEFAULT_INPUT.read_text(encoding='utf-8-sig'))))[:9]
    wash_stream=StringIO(newline='')
    csv.writer(wash_stream).writerows([wash_entry[::-1] for wash_entry in source])
    wash_reversed_batch=wash_reconcile_delivery(wash_stream.getvalue().encode())
    wash_compare=StringIO(newline='')
    csv.writer(wash_compare).writerows(source)
    wash_original=wash_reconcile_delivery(wash_compare.getvalue().encode())
    assert [wash_entry.payload() for wash_entry in wash_reversed_batch.rows]==[wash_entry.payload() for wash_entry in wash_original.rows]


def test_utf8_bom_repeated_header_has_own_reason():
    wash_delivery = wash_reconcile_delivery(wash_DEFAULT_INPUT.read_bytes())
    wash_repeated = [wash_entry for wash_entry in wash_delivery.rejected if wash_entry.reason=='REPEATED_HEADER']
    assert len(wash_repeated)==1
    assert wash_repeated[0].row==wash_delivery.delivery_count+1
    assert wash_repeated[0].reference==''


def test_legacy_export_is_readable():
    wash_original = wash_DEFAULT_INPUT.read_text(encoding='utf-8-sig')
    expected = wash_reconcile_delivery(wash_original.encode('utf-8'))
    wash_legacy = wash_reconcile_delivery(wash_original.encode('gb18030'))
    assert wash_legacy.rows==expected.rows
    assert wash_legacy.rejected==expected.rejected
    assert wash_legacy.digest!=expected.digest


def test_event_receipt_protection():
    with wash_DEFAULT_INPUT.open(encoding='utf-8-sig',newline='') as source:
        wash_cols,wash_entry = [next(wash_feed) for wash_feed in [csv.reader(source),csv.reader(source)]]
    wash_entry[3]='2020-04-08T00:00Z'
    wash_output=StringIO(newline='')
    csv.writer(wash_output).writerows([wash_cols,wash_entry])
    wash_result=wash_reconcile_delivery(wash_output.getvalue().encode())
    assert wash_result.rejected[0].reason=='RECEIVED_BEFORE_EVENT'
    assert wash_result.reconciles and not wash_result.rows
