from functools import lru_cache
from pathlib import Path
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .workflow import Session,wash_DEFAULT_INPUT,wash_DEFAULT_CLOCK
from .profile import wash_TITLE,wash_ROLE,wash_DOCUMENT,wash_OUTCOME,wash_UNIT,wash_ACTION,wash_HOLD,wash_BASE_CAPACITY,wash_CAPACITY_LABEL,wash_AREA_NAMES,wash_BRIEF
from .tank_log.service import wash_ReceiptStore, wash_export_plan, wash_verify_receipt_chain, wash_signed_batch_totals, wash_signed_review_queue
from .tank_log.contracts import wash_ReplayConflict, wash_StalePlan

app = FastAPI(title=wash_TITLE,description=wash_BRIEF,version='1.0.0')
wash_WEB = Path(__file__).with_name('web')
app.mount('/assets',StaticFiles(directory=wash_WEB),name='assets')

class wash_Scenario(BaseModel):
    capacity: int = Field(default=wash_BASE_CAPACITY, strict=True, ge=0, le=5000)
    unavailable: list[str] = Field(default_factory=list, max_length=3)

class wash_Issue(wash_Scenario):
    fingerprint: str = Field(min_length=64,max_length=64)
    key: str = Field(min_length=4,max_length=96)
    operator: str = Field(min_length=1,max_length=64)
    expected_revision: int = Field(ge=0)

@lru_cache(maxsize=3)
def wash_from_disk(source,clock,source_mtime,clock_mtime):
    return Session(source,clock)


def current():
    try:
        source = Path(os.environ.get('BATCH_SOURCE',wash_DEFAULT_INPUT))
        clock = Path(os.environ.get('BATCH_CLOCK',wash_DEFAULT_CLOCK))
        return wash_from_disk(source,clock,source.stat().st_mtime_ns,clock.stat().st_mtime_ns)
    except (OSError,ValueError) as wash_error:
        raise HTTPException(status_code=422,detail=str(wash_error)) from wash_error


def wash_storage():
    wash_destination = Path(os.environ.get('DECISION_LOG','state/receipts.db'))
    wash_destination.parent.mkdir(parents=True,exist_ok=True)
    return wash_ReceiptStore(wash_destination)


def wash_preview(session,scenario):
    try:
        return session.document(scenario.capacity,scenario.unavailable)
    except ValueError as wash_error:
        raise HTTPException(status_code=422,detail=str(wash_error)) from wash_error

@app.get('/',response_class=HTMLResponse,include_in_schema=False)
def wash_workbench():
    return (wash_WEB/'index.html').read_text(encoding='utf-8')

@app.get('/health')
def wash_health():
    return {'status':'ok','project':'aquaroster'}

@app.get('/api/catalog')
def wash_catalog():
    return {'title':wash_TITLE,'role':wash_ROLE,'document':wash_DOCUMENT,'outcome':wash_OUTCOME,'unit':wash_UNIT,'action':wash_ACTION,
            'hold':wash_HOLD,'capacity':wash_BASE_CAPACITY,'capacity_label':wash_CAPACITY_LABEL,'areas':wash_AREA_NAMES,'brief':wash_BRIEF}

@app.get('/api/plan')
def wash_active_plan():
    report = current().document()
    wash_latest = wash_storage().latest()
    return {'report':report,'revision':wash_latest.revision if wash_latest else 0}

@app.post('/api/preview')
def scenario(request:wash_Scenario):
    session = current()
    return {'report':wash_preview(session,request),'comparison':session.difference(request.capacity,request.unavailable)}

@app.get('/api/records/{reference}')
def wash_record(reference:str):
    try:
        return current().explain(reference)
    except KeyError as wash_error:
        raise HTTPException(status_code=404,detail='本批没有该单据') from wash_error

@app.get('/api/evidence')
def wash_evidence():
    return current().evidence()

@app.get('/api/diagnostics')
def wash_diagnostics():
    return current().diagnostics()

@app.get('/api/rejections')
def wash_rejections():
    return {'rows':current().rejection_manifest()}

@app.get('/api/export')
def wash_file_export(capacity:Annotated[int,Query(ge=0,le=5000)]=wash_BASE_CAPACITY,
                unavailable:Annotated[list[str] | None,Query()]=None):
    try:
        key,plan,_ = current().preview(capacity,unavailable or ())
    except ValueError as wash_error:
        raise HTTPException(status_code=422,detail=str(wash_error)) from wash_error
    wash_file = wash_export_plan(plan,key)
    return Response(wash_file.contents,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="{wash_file.filename}"','X-Content-SHA256':wash_file.sha256})

@app.post('/api/issue')
def wash_issue(request:wash_Issue):
    report = wash_preview(current(),request)
    if report['fingerprint']!=request.fingerprint:
        raise HTTPException(status_code=409,detail='预览已变更，请重算后签发')
    try:
        wash_entry,wash_created = wash_storage().publish(request.key,request.operator,request.expected_revision,report)
    except (wash_StalePlan,wash_ReplayConflict) as wash_error:
        raise HTTPException(status_code=409,detail=str(wash_error)) from wash_error
    except ValueError as wash_error:
        raise HTTPException(status_code=422,detail=str(wash_error)) from wash_error
    return JSONResponse(wash_entry.public(),status_code=201 if wash_created else 200)

@app.get('/api/issued')
def wash_signed_index():
    wash_book = wash_storage()
    return {'history':wash_book.timeline(),'integrity':wash_verify_receipt_chain(wash_book)}

@app.get('/api/issued/{revision}/review')
def wash_signed_review(revision:int):
    wash_tasks=wash_signed_review_queue(wash_storage(),revision)
    if wash_tasks is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return {'review':wash_tasks}

@app.get('/api/issued/{revision}/totals')
def wash_signed_totals(revision:int):
    wash_result=wash_signed_batch_totals(wash_storage(),revision)
    if wash_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return wash_result

@app.get('/api/issued/{revision}')
def wash_signed_revision(revision:int):
    wash_result=wash_storage().revision(revision)
    if wash_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return wash_result.public()
