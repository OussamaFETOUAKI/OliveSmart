"""Exercise the running gateway, services and actual selected weights."""
import csv
import hashlib
import json
import os
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = os.getenv('APP_URL', 'http://127.0.0.1:8080')
KEY = os.getenv('APP_API_KEY', 'development-only-change-me')
checks = []


def call(path, body=None, expected=200, key=KEY, headers=None, base=BASE):
    h = {'Content-Type': 'application/json'}
    if key is not None:
        h['X-API-Key'] = key
    h.update(headers or {})
    request = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=h)
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    assert status == expected, (path, status, raw[:300])
    return json.loads(raw)


def check(name):
    checks.append(name)
    print('PASS', name, flush=True)


call('/api/ai/models', expected=401, key=None)
check('Gateway rejects unauthenticated requests')
models = call('/api/ai/models')
assert len(models) == 3
active_path = ROOT / 'application/active-run.json'
active = json.loads(active_path.read_text()) if active_path.is_file() else None
for horizon in (3, 7, 14):
    model = next(m for m in models if m['horizon_days'] == horizon)
    if active:
        manifest = Path(active['registry']) / f'horizon_{horizon}j/manifest.json'
        assert model == json.loads(manifest.read_text()), f'Gateway is serving stale weights at {horizon} days'
    rows = call(f'/api/ai/metrics/{horizon}')
    assert len({r['model'] for r in rows}) == 9
    curves = call(f'/api/ai/learning/{horizon}')
    assert {c['model'] for c in curves} == {'GRU', 'LSTM', 'CNN-LSTM'}
    assert all(len(c['history']) > 0 for c in curves)
    predictions = call(f'/api/ai/predictions/{horizon}')
    assert len(predictions['rows']) == 120
    assert all('actual' in r and 'predicted' in r for r in predictions['rows'])
    replay = call(f'/api/ai/demo/replay/{horizon}')
    assert replay['replay'] and replay['etcMmDay'] >= 0
    assert replay['mode'] == 'RESEARCH_PROXY' and replay['fieldValidated'] is False
    assert replay['model'] == model['model']
    assert replay['modelSha256'] == next(sha for name, sha in model['files'].items() if name.startswith('model.'))
    check(f'{horizon}-day actual weights: gateway to worker inference and metrics')
call('/api/ai/metrics/4', expected=422)
check('Unsupported horizon rejected')

origin = models[0]['experiment_origin']
if active:
    data_path = Path(active['data'])
elif origin == 'KAGGLE_GPU':
    data_path = ROOT / 'kaggle/benchmark_gpu_v1/data/observations_multisource.csv'
else:
    data_path = ROOT / 'data/observations_public_proxy.csv'
assert hashlib.sha256(data_path.read_bytes()).hexdigest() == models[0]['training_data_sha256']
with data_path.open(encoding='utf-8', newline='') as stream:
    data = list(csv.DictReader(stream))
last_site = data[-1]['entity_id']
window = [r for r in data if r['entity_id'] == last_site][-14:]
features = models[0]['features']
payload = {'horizonDays': 3, 'dates': [r['date'] for r in window],
           'rows': [{f: float(r[f]) for f in features} for r in window],
           'physicalForecastMm': float(window[-1]['fao56_forecast_mm'])}
call('/api/ai/predict', payload, expected=422)
check('Stale real weather is blocked')
payload['asOf'] = window[-1]['date']
payload['dates'][1] = payload['dates'][0]
call('/api/ai/predict', payload, expected=422)
check('Duplicated dates are blocked')
payload['dates'][1] = window[1]['date']
payload['rows'][0]['RH2M'] = 101
call('/api/ai/predict', payload, expected=422)
check('Incoherent weather values are blocked')

parcel = 'integration_test_' + uuid.uuid4().hex[:10]
request = {'parcelId': parcel, 'horizonDays': 3}
result = call('/api/irrigation/recommendations', request)['data']
assert result['status'] == 'BLOCKED' and result['operationalDoseMm'] is None
check('Missing field data blocks advice, persisted through recommendation service')
profile = {'parcelId': parcel, 'areaHa': 1, 'efficiency': .9, 'kc': .65,
           'maxDoseMm': 20, 'agronomistApproved': False}
call('/api/plots', profile)
now = datetime.now(timezone.utc).isoformat()
# Explicit integration-test fixtures; never counted as scientific field observations.
call('/api/sensors/readings', {'parcelId': parcel, 'measuredAt': now,
    'soilMoisturePercent': 30, 'rootDeficitMm': 10, 'calibrationId': 'TEST_ONLY'})
result = call('/api/irrigation/recommendations', request)['data']
assert result['status'] == 'BLOCKED' and 'not approved' in result['reason']
check('Unapproved agronomic profile blocks advice')

balance = call('/api/balances', {'parcelId': parcel, 'et0Mm': 5, 'kc': .65,
    'rootDeficitMm': 10, 'effectiveRainMm': 2, 'irrigationNetMm': 1})['data']
assert balance['etcMm'] == 3.25 and balance['nextDeficitMm'] == 10.25
check('Physical balance preserves units and mass accounting')

event = {'parcelId': parcel, 'appliedAt': now, 'volumeM3': 3, 'source': 'TEST_ONLY'}
headers = {'Idempotency-Key': uuid.uuid4().hex}
first = call('/api/irrigation/events', event, headers=headers)
second = call('/api/irrigation/events', event, headers=headers)
assert first['id'] == second['id']
call('/api/irrigation/events', dict(event, volumeM3=4), headers=headers, expected=409)
assert len(call('/api/irrigation/events/' + parcel)) == 1
check('Tracking persistence: retries deduplicated and conflicting reuse rejected')

report = {'status': 'PASSED', 'at': now, 'checks': checks,
          'count': len(checks), 'training_performed': False, 'field_validated': False,
          'fixture_parcel': parcel, 'scope': 'Local H2 services, gateway, actual model inference',
          'model_origin': origin}
(ROOT / 'application/verification_report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report, indent=2))
