"""NASA POWER + ERA5-Seamless retrospective weather, same explicit ETc proxy.

Two providers at a site are correlated observations, not additional physical parcels.
ERA5-Seamless includes ERA5-Land temperature/humidity, not a pure ERA5-Land export.
WaPOR is kept external; soil properties are not invented if SoilGrids is unavailable.
"""
import hashlib
import json
import urllib.parse
import urllib.request
import urllib.error
import time
from pathlib import Path

import numpy as np
import pandas as pd
import public_data as nasa

SITES = nasa.SITES + [
    ('meteo_oujda', 34.68, -1.91, 550),
    ('meteo_taza', 34.21, -4.01, 510),
    ('meteo_essaouira', 31.51, -9.77, 20),
    ('meteo_agadir', 30.42, -9.60, 30),
    ('meteo_errachidia', 31.93, -4.42, 1030),
    ('meteo_chefchaouen', 35.17, -5.27, 560),
]


def prepare(out, start='20200101', end='20251231'):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    previous = nasa.SITES
    try:
        nasa.SITES = SITES
        _, primary = nasa.prepare(out / 'nasa', start, end)
    finally:
        nasa.SITES = previous
    primary['entity_id'] = primary.entity_id + '__nasa'
    variables = ['temperature_2m_mean', 'temperature_2m_min', 'temperature_2m_max',
                 'relative_humidity_2m_mean', 'surface_pressure_mean',
                 'wind_speed_10m_mean', 'precipitation_sum', 'shortwave_radiation_sum']
    sources, frames = [], [primary]
    for site, lat, lon, z in SITES:
        url = 'https://archive-api.open-meteo.com/v1/archive?' + urllib.parse.urlencode({
            'latitude': lat, 'longitude': lon, 'start_date': pd.Timestamp(start).strftime('%Y-%m-%d'),
            'end_date': pd.Timestamp(end).strftime('%Y-%m-%d'), 'daily': ','.join(variables),
            'models': 'era5_seamless', 'wind_speed_unit': 'ms', 'timezone': 'GMT'})
        cache = out / 'era5_raw' / (site + '.json')
        cache.parent.mkdir(exist_ok=True)
        if cache.exists():
            old = json.loads(cache.read_bytes())
            if (old.get('daily', {}).get('time', [None])[0] != pd.Timestamp(start).strftime('%Y-%m-%d') or
                old.get('daily', {}).get('time', [None])[-1] != pd.Timestamp(end).strftime('%Y-%m-%d')):
                raise ValueError('Cached ERA5 period differs; use a new output directory')
        if not cache.exists():
            for attempt in range(6):
                try:
                    request = urllib.request.Request(url, headers={'User-Agent': 'OliveSmart-academic/1.0'})
                    with urllib.request.urlopen(request, timeout=120) as response:
                        cache.write_bytes(response.read())
                    break
                except urllib.error.HTTPError as exc:
                    if exc.code not in (429, 500, 502, 503, 504) or attempt == 5:
                        raise
                    delay = min(180, max(30, int(exc.headers.get('Retry-After', 30*(attempt+1)))))
                    print('Provider rate limit; retaining cache and waiting', delay, 'seconds', flush=True)
                    for offset in range(0, delay, 30):
                        time.sleep(min(30, delay-offset))
            time.sleep(5)  # sequential collection; avoid a burst of expensive multi-year queries
        raw = cache.read_bytes()
        payload = json.loads(raw)
        units = payload['daily_units']
        assert units['surface_pressure_mean'] == 'hPa'
        assert units['wind_speed_10m_mean'] == 'm/s'
        assert units['shortwave_radiation_sum'] == 'MJ/m²'
        g = pd.DataFrame(payload['daily']).rename(columns={
            'time': 'date', 'temperature_2m_mean': 'T2M', 'temperature_2m_min': 'T2M_MIN',
            'temperature_2m_max': 'T2M_MAX', 'relative_humidity_2m_mean': 'RH2M',
            'precipitation_sum': 'PRECTOTCORR', 'shortwave_radiation_sum': 'rs_mj_m2_day'})
        g['date'] = pd.to_datetime(g.date, utc=True)
        g['PS'] = g.surface_pressure_mean * .1
        g['WS2M'] = g.wind_speed_10m_mean * 4.87 / np.log(67.8 * 10 - 5.42)
        g['et0_mm'] = nasa.fao56_et0(g, lat, z)
        g['etc_proxy_mm'] = .65 * g.et0_mm
        g['fao56_forecast_mm'] = g.etc_proxy_mm
        g['entity_id'] = site + '__era5'
        g['parcel_id'] = site
        g['source'] = 'era5_seamless'
        g['latitude'], g['longitude'] = lat, lon
        g['doy_sin'] = np.sin(2*np.pi*g.date.dt.dayofyear/365.25)
        g['doy_cos'] = np.cos(2*np.pi*g.date.dt.dayofyear/365.25)
        frames.append(g)
        sources.append({'site': site, 'url': url, 'sha256': hashlib.sha256(raw).hexdigest(),
                        'grid_latitude': payload['latitude'], 'grid_longitude': payload['longitude'],
                        'assumed_elevation_m': z, 'units': units})
        print('ERA5-Seamless', site, len(g), flush=True)
    table = pd.concat(frames, ignore_index=True)
    path = out / 'observations_multisource.csv'
    table.to_csv(path, index=False)
    provenance = {'sites': len(SITES), 'rows': len(table), 'start': start, 'end': end,
                  'table_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                  'sources': ['NASA POWER', 'ERA5-Seamless via Open-Meteo'],
                  'era5': sources, 'nasa_provenance': 'nasa/provenance.json',
                  'target': 'ETc proxy = 0.65 * FAO-56 ET0, not irrigation ground truth',
                  'pooling': 'Same site IDs held out across both sources; providers are correlated. Never randomly split provider rows.',
                  'soilgrids': 'Not collected: REST service paused; no invented soil measurements',
                  'wapor': '2026 reference kept for external descriptive evaluation only; not a soil/irrigation label'}
    (out / 'provenance_multisource.json').write_text(json.dumps(provenance, indent=2), encoding='utf-8')
    return path
