import json
import os
import sys
import secrets
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from engine import Engine

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'src'))
pointer = ROOT / 'application/active-run.json'
active = json.loads(pointer.read_text()) if pointer.is_file() else {}
PUBLISHED = ROOT / 'kaggle/benchmark_gpu_v1'
REGISTRY = PUBLISHED / 'model-registry' if PUBLISHED.is_dir() else ROOT / 'application/model-registry'
DEFAULT_RESULTS = PUBLISHED / 'results' if PUBLISHED.is_dir() else ROOT / 'results/public_proxy_v1'
DEFAULT_DATA = (PUBLISHED / 'data/observations_multisource.csv' if PUBLISHED.is_dir()
                else ROOT / 'data/observations_public_proxy.csv')
engine = Engine(os.getenv('MODEL_REGISTRY', active.get('registry', str(REGISTRY))), require_validation=True)
RESULTS = Path(os.getenv('BENCHMARK_RESULTS', active.get('results', str(DEFAULT_RESULTS))))
app = FastAPI(title='OliveSmart inference', version='1.0.0')
REQUESTS = Counter('olivesmart_worker_http_requests', 'Worker HTTP requests', ['method', 'route', 'status'])
LATENCY = Histogram('olivesmart_worker_http_request_duration_seconds', 'Worker HTTP duration', ['method', 'route'])


@app.middleware('http')
async def api_key(request: Request, call_next):
    if request.url.path not in {'/health', '/docs', '/openapi.json', '/metrics'}:
        if not secrets.compare_digest(request.headers.get('X-API-Key', ''),
                                      os.getenv('APP_API_KEY', 'development-only-change-me')):
            return JSONResponse({'error': 'API key required'}, status_code=401)
    return await call_next(request)


@app.middleware('http')
async def observe(request: Request, call_next):
    if request.url.path == '/metrics':
        return await call_next(request)
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get('route'), 'path', 'unmatched')
        REQUESTS.labels(request.method, route, str(status)).inc()
        LATENCY.labels(request.method, route).observe(perf_counter() - started)


@app.get('/metrics', include_in_schema=False)
def prometheus_metrics():
    return Response(generate_latest(), headers={'Content-Type': CONTENT_TYPE_LATEST})


class PredictRequest(BaseModel):
    horizonDays: Literal[3, 7, 14]
    dates: list[str] = Field(min_length=14, max_length=14)
    rows: list[dict[str, float]] = Field(min_length=14, max_length=14)
    physicalForecastMm: float = Field(ge=0, le=100, allow_inf_nan=False)
    asOf: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


@app.get('/health')
def health():
    return {'status': 'UP', 'mode': 'RESEARCH_PROXY', 'fieldValidated': False}


@app.get('/models')
def models():
    return [json.loads(p.read_text()) for p in sorted(engine.registry.glob('*/manifest.json'))]


class CollectRequest(BaseModel):
    parcelId: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevationM: float = Field(ge=-400, le=9000)


@app.post('/collect/weather')
def collect_weather(body: CollectRequest):
    import numpy as np
    sys.path.insert(0, str(ROOT / 'src'))
    from public_data import nasa_daily, fao56_et0
    end = pd.Timestamp.now(tz='UTC').normalize() - pd.Timedelta(days=1)
    start = end - pd.Timedelta(days=30)
    try:
        frame, provenance = nasa_daily(body.latitude, body.longitude,
            start.strftime('%Y%m%d'), end.strftime('%Y%m%d'),
            Path(os.getenv('WEATHER_CACHE', str(ROOT / 'application/runtime/weather-cache'))))
        # Missing rows are dropped, never interpolated. predict() checks continuity/freshness.
        frame = frame.dropna(subset=['T2M', 'T2M_MIN', 'T2M_MAX', 'RH2M', 'WS2M',
                                    'PS', 'PRECTOTCORR', 'rs_mj_m2_day']).copy()
        if len(frame) < 14:
            raise ValueError('Less than 14 complete observations')
        frame['et0_mm'] = fao56_et0(frame, body.latitude, body.elevationM)
        frame['latitude'], frame['longitude'] = body.latitude, body.longitude
        frame['doy_sin'] = np.sin(2*np.pi*frame.date.dt.dayofyear/365.25)
        frame['doy_cos'] = np.cos(2*np.pi*frame.date.dt.dayofyear/365.25)
        frame = frame.tail(14)
        features = engine.load(3)[0]['features']
        return {'parcelId': body.parcelId, 'source': 'NASA POWER',
                'dates': frame.date.dt.strftime('%Y-%m-%dT00:00:00Z').tolist(),
                'rows': json.loads(frame[features].to_json(orient='records')),
                'physicalForecastMm': float(.65*frame.et0_mm.iloc[-1]),
                'provenance': provenance, 'kcAssumed': .65}
    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(503, 'Weather source unavailable or incomplete') from exc


@app.get('/demo/replay/{horizon}')
def replay(horizon: int):
    if horizon not in (3, 7, 14):
        raise HTTPException(422, 'Supported horizons: 3, 7, 14')
    data = Path(os.getenv('BENCHMARK_DATA', active.get('data', str(DEFAULT_DATA))))
    folder = RESULTS / f'horizon_{horizon}j'
    meta = pd.read_csv(folder / 'partitions.csv')
    sample = meta[meta.split == 'test'].iloc[0]
    table = pd.read_csv(data)
    table['date'] = pd.to_datetime(table.date, utc=True)
    rows = table[(table.entity_id == sample.entity_id) &
                 (table.date >= pd.Timestamp(sample.start)) &
                 (table.date <= pd.Timestamp(sample.origin))].sort_values('date')
    m = engine.load(horizon)[0]
    payload = rows[m['features']].to_dict(orient='records')
    result = engine.predict(horizon, rows.date.astype(str).tolist(), payload,
                            float(sample.fao56_forecast), sample.origin)
    result['replay'] = True
    result['warning'] = 'Archived historical replay, not a live irrigation recommendation.'
    return result


@app.get('/metrics/{horizon}')
def metrics(horizon: int):
    if horizon not in (3, 7, 14):
        raise HTTPException(422, 'Supported horizons: 3, 7, 14')
    path = RESULTS / f'horizon_{horizon}j/comparaison.csv'
    if not path.exists():
        raise HTTPException(404, 'Benchmark not available')
    frame = pd.read_csv(path)
    return json.loads(frame.to_json(orient='records'))


@app.post('/predict')
def predict(body: PredictRequest):
    try:
        return engine.predict(body.horizonDays, body.dates, body.rows,
                              body.physicalForecastMm, body.asOf.isoformat())
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, RuntimeError) as exc:
        raise HTTPException(503, 'Validated model bundle unavailable') from exc


@app.get('/learning/{horizon}')
def learning(horizon: int):
    if horizon not in (3, 7, 14):
        raise HTTPException(422, 'Supported horizons: 3, 7, 14')
    folder = RESULTS / f'horizon_{horizon}j'
    lock = json.loads((folder / 'selection_locked.json').read_text())
    curves = []
    for item in lock['models']['regression']:
        if item.get('dl') and item.get('history'):
            path = folder / 'regression' / (item['history'] + '_history.csv')
            history = json.loads(pd.read_csv(path).to_json(orient='records'))
            curves.append({'model': item['name'], 'history': history,
                           'units': 'MSE and MAE on standardized target, not mm/day'})
    return curves


@app.get('/predictions/{horizon}')
def predictions(horizon: int):
    if horizon not in (3, 7, 14):
        raise HTTPException(422, 'Supported horizons: 3, 7, 14')
    manifest = json.loads((engine.registry / f'horizon_{horizon}j/manifest.json').read_text())
    path = RESULTS / f'horizon_{horizon}j/regression/predictions_{manifest["model"]}_test.csv'
    return {'model': manifest['model'], 'split': 'test',
            'rows': json.loads(pd.read_csv(path).head(120).to_json(orient='records'))}
