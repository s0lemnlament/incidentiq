"""Local FastAPI review UI and evidence-linked investigation API."""
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .investigate import investigate
from .models import Incident, InputError, parse_snapshot_json

SCENARIOS = Path(__file__).resolve().parents[1] / 'scenarios'
STATIC = Path(__file__).resolve().parent / 'static'
MAX_UPLOAD = 2_000_000
app = FastAPI(title='IncidentIQ', description='Read-only investigation of incident telemetry snapshots', version='0.1.0')
app.mount('/static', StaticFiles(directory=STATIC), name='static')


class EventPayload(BaseModel):
    id: str
    time: str
    service: str
    kind: str
    name: str
    detail: str
    value: Optional[float] = None
    tags: list[str] = Field(default_factory=list)


class IncidentPayload(BaseModel):
    title: str
    service: str
    started_at: str
    events: list[EventPayload]


@app.get('/', include_in_schema=False)
def home():
    return FileResponse(STATIC / 'index.html', media_type='text/html', headers={'X-Content-Type-Options': 'nosniff'})


@app.get('/api/scenarios', response_model=list[str])
def list_scenarios():
    return sorted(p.stem for p in SCENARIOS.glob('*.json'))


@app.get('/api/scenarios/{name}')
def scenario(name: str):
    matches = [p for p in SCENARIOS.glob('*.json') if p.stem == name]
    if not matches:
        return JSONResponse(status_code=404, content={'error': 'Scenario not found'})
    return investigate(Incident.load(matches[0]))


# Inline the single nested schema for OpenAPI; the request body is streamed so
# that the byte limit applies before JSON parsing. Domain validation stays in Incident.parse.
request_schema = IncidentPayload.model_json_schema()
request_schema['properties']['events']['items'] = request_schema.pop('$defs')['EventPayload']


@app.post('/api/investigate', openapi_extra={
    'requestBody': {'required': True, 'content': {'application/json': {'schema': request_schema}}},
    'responses': {'400': {'description': 'Invalid incident'}, '413': {'description': 'Upload too large'}},
})
async def analyze(request: Request):
    """Validate and analyze an uploaded normalized telemetry snapshot."""
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_UPLOAD:
            return JSONResponse(status_code=413, content={'error': 'Upload must be smaller than 2 MB'})
        body.extend(chunk)
    try:
        payload = parse_snapshot_json(body)
        incident = Incident.parse(payload)
    except (InputError, ValueError, UnicodeError) as exc:
        return JSONResponse(status_code=400, content={'error': str(exc)})
    return await run_in_threadpool(investigate, incident)
