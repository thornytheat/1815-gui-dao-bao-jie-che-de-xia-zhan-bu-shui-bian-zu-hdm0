import csv
import io
import math
import unicodedata
from datetime import datetime, timezone
from .contracts import wash_Record
from ..profile import wash_FIELDS, wash_AREA_NAMES, wash_CLASSIFICATION

wash_BASE_COLUMNS = ('reference', 'area', 'happened', 'received', 'revision', 'resolved', 'outcome', 'censored')
wash_SCHEMA = wash_BASE_COLUMNS + tuple(field[0] for field in wash_FIELDS)

class wash_InvalidRow(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def wash_timestamp(value, field):
    try:
        wash_result = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if wash_result.utcoffset() is None:
            raise ValueError('offset missing')
    except ValueError as wash_error:
        raise wash_InvalidRow('BAD_TIMESTAMP', field) from wash_error
    return wash_result.astimezone(timezone.utc)


def number(value, field):
    wash_normalized = unicodedata.normalize('NFKC', value).strip()
    if ',' in wash_normalized:
        wash_groups = wash_normalized.partition('.')[0].split(',')
        if not (1 <= len(wash_groups[0].lstrip('-+')) <= 3 and all(len(g) == 3 for g in wash_groups[1:])):
            raise wash_InvalidRow('BAD_NUMBER', field)
    try:
        wash_result = float(wash_normalized.replace(',', ''))
    except ValueError as wash_error:
        raise wash_InvalidRow('BAD_NUMBER', field) from wash_error
    if not math.isfinite(wash_result):
        raise wash_InvalidRow('NONFINITE_READING', field)
    return wash_result


def wash_decode(payload):
    for wash_encoding in ('utf-8-sig', 'gb18030'):
        try:
            return payload.decode(wash_encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError('无法读取交付文件编码')


def wash_parse_rows(payload):
    rows = csv.reader(io.StringIO(wash_decode(payload), newline=''), strict=True)
    try:
        header = tuple(next(rows, ()))
        if len(set(header)) != len(header) or set(header) != set(wash_SCHEMA):
            raise ValueError('交付文件列缺失、重复或未知')
        for row, values in enumerate(rows, 2):
            yield row, header, values
    except csv.Error as wash_error:
        raise ValueError(f'CSV 格式错误，物理行 {rows.line_num}') from wash_error


def wash_parse_ticket(row, header, values):
    if len(values) != len(header):
        raise wash_InvalidRow('COLUMN_COUNT', str(len(values)))
    raw = dict(zip(header, values, strict=True))
    reference = raw['reference'].strip()
    if not reference or len(reference) > 48 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in reference):
        raise wash_InvalidRow('BAD_REFERENCE', reference[:48])
    area = raw['area'].strip()
    if area not in wash_AREA_NAMES:
        raise wash_InvalidRow('UNKNOWN_AREA', area)
    wash_happened = wash_timestamp(raw['happened'], 'happened')
    wash_received = wash_timestamp(raw['received'], 'received')
    if wash_received < wash_happened:
        raise wash_InvalidRow('RECEIVED_BEFORE_EVENT', reference)
    wash_rev = raw['revision'].strip()
    if not wash_rev.isascii() or not wash_rev.isdecimal() or not 1 <= int(wash_rev) <= 9999:
        raise wash_InvalidRow('BAD_REVISION', reference)
    wash_resolved = wash_timestamp(raw['resolved'], 'resolved') if raw['resolved'].strip() else None
    wash_outcome = number(raw['outcome'], 'outcome') if raw['outcome'].strip() else None
    if wash_resolved is not None and wash_resolved < wash_happened:
        raise wash_InvalidRow('OUTCOME_BEFORE_EVENT', reference)
    if (wash_resolved is None) != (wash_outcome is None):
        raise wash_InvalidRow('UNPAIRED_OUTCOME', reference)
    if raw['censored'] not in ('0', '1') or (raw['censored'] == '1' and (wash_CLASSIFICATION or wash_outcome is None)):
        raise wash_InvalidRow('BAD_CENSORING', reference)
    if wash_outcome is not None and (wash_outcome < 0 or (wash_CLASSIFICATION and wash_outcome not in (0., 1.))):
        raise wash_InvalidRow('OUTCOME_RANGE', reference)
    readings = wash_parse_readings(raw)
    return wash_Record(reference, area, wash_happened, wash_received, int(wash_rev), wash_resolved, wash_outcome, readings, row, raw['censored']=='1')


def wash_parse_readings(raw):
    wash_platform_area = number(raw['platform_area'], 'platform_area')
    if not 0 <= wash_platform_area <= 272:
        raise wash_InvalidRow("READING_RANGE", '站台开放面积档')
    wash_clean_passes = number(raw['clean_passes'], 'clean_passes')
    if not 0 <= wash_clean_passes <= 132:
        raise wash_InvalidRow("READING_RANGE", '预计往返次数')
    wash_prior_liters = number(raw['prior_liters'], 'prior_liters')
    if not 0 <= wash_prior_liters <= 424:
        raise wash_InvalidRow("READING_RANGE", '上次剩水')
    wash_footfall = number(raw['footfall'], 'footfall')
    if not 0 <= wash_footfall <= 312:
        raise wash_InvalidRow("READING_RANGE", '客流峰级')
    return wash_platform_area, wash_clean_passes, wash_prior_liters, wash_footfall
