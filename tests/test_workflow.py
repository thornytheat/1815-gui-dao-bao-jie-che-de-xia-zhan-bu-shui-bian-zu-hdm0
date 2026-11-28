import csv
from io import StringIO
from fastapi.testclient import TestClient
from aquaroster.api import app
from aquaroster.profile import wash_BASE_CAPACITY


def test_api_runs_full_business_document(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    wash_client=TestClient(app)
    assert wash_client.get('/health').json()['status']=='ok'
    before=wash_client.get('/api/plan').json()['report']
    assert before['summary']['used']>0
    assert before['evidence']['validation']['count']>25
    wash_response=wash_client.post('/api/preview',json={'capacity':0})
    assert wash_response.status_code==200
    after=wash_response.json()['report']
    assert after['summary']['used']==0
    assert wash_response.json()['comparison']['changed']
    wash_first=before['queue'][0]['reference']
    assert wash_client.get('/api/records/'+wash_first).json()['reference']==wash_first
    assert wash_client.get('/api/records/'+wash_first).json()['calibration']['applied']==before['queue'][0]['prediction']
    assert wash_client.get('/api/records/not-found').status_code==404
    wash_rejected=wash_client.get('/api/rejections').json()['rows']
    assert len(wash_rejected)==before['evidence']['source']['rejected']
    wash_csv_result=wash_client.get('/api/export?capacity=0')
    rows=list(csv.DictReader(StringIO(wash_csv_result.content.decode('utf-8-sig'))))
    assert len(rows)==after['summary']['total'] and sum(int(row['units']) for row in rows)==0
    payload={'capacity':0,'unavailable':[],'fingerprint':after['fingerprint'],'operator':'验收复核员',
             'key':'check-end-to-end','expected_revision':0}
    wash_issue=wash_client.post('/api/issue',json=payload)
    assert wash_issue.status_code==201 and wash_issue.json()['revision']==1
    assert wash_client.post('/api/issue',json=payload).status_code==200
    assert wash_client.post('/api/issue',json={**payload,'capacity':wash_BASE_CAPACITY}).status_code==409
    assert wash_client.get('/api/issued/1').json()==wash_issue.json()


def test_diagnostics_and_records_cite_same_training_window(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    wash_client=TestClient(app)
    reference=wash_client.get('/api/plan').json()['report']['queue'][0]['reference']
    wash_detail=wash_client.get('/api/records/'+reference).json()
    assert {row['field'] for row in wash_detail['measurement_bounds']}=={row['field'] for row in wash_detail['signals']}
    wash_evidence=wash_client.get('/api/evidence').json()
    assert [row['area'] for row in wash_evidence['area_calibration']['areas']]==['端站组','枢纽组','区间组']
    assert all(row['holdout_samples']>0 for row in wash_evidence['area_calibration']['areas'])
    wash_horizon=wash_client.get('/api/diagnostics').json()
    assert sum(row['observed'] for row in wash_horizon['residuals']['bands'])>25
    assert len(wash_horizon['area_impact'])==3
    assert wash_horizon['capacity_sensitivity'][0]['capacity']==0
    assert wash_horizon['timeline']['queued']==wash_horizon['outlier_reasons']['items']
