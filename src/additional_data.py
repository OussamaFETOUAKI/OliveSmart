"""2026 external validation data: ERA5-Seamless weather and FAO WaPOR RET.

ERA5-Seamless uses ERA5-Land temperature/humidity and ERA5 forcing for wind/radiation.
These are retrospective reanalyses, not archived operational weather forecasts.
"""
import base64
import concurrent.futures
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from public_data import SITES, fao56_et0

BUCKET='fao-gismgr-wapor-3-data'
PREFIX='DATA/WAPOR-3/MAPSET/L1-RET-E/WAPOR-3.L1-RET-E.2026-'


def cached(url,path,md5=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raw=path.read_bytes()
    else:
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url,timeout=90) as response:raw=response.read()
                break
            except Exception:
                if attempt==2:raise
                time.sleep(2**attempt)
        path.write_bytes(raw)
    if md5 and base64.b64encode(hashlib.md5(raw).digest()).decode()!=md5:
        raise ValueError(f'Integrity mismatch: {path}')
    return raw


def prepare_external(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    start,end='2026-01-01','2026-11-30'
    frames=[];weather_provenance=[]
    variables=['temperature_2m_mean','temperature_2m_min','temperature_2m_max',
        'relative_humidity_2m_mean','surface_pressure_mean','wind_speed_10m_mean',
        'precipitation_sum','shortwave_radiation_sum','et0_fao_evapotranspiration']
    for site,lat,lon,z in SITES:
        url='https://archive-api.open-meteo.com/v1/archive?'+urllib.parse.urlencode(dict(
            latitude=lat,longitude=lon,start_date=start,end_date=end,daily=','.join(variables),
            models='era5_seamless',wind_speed_unit='ms',timezone='GMT'))
        raw=cached(url,out/'era5_raw'/f'{site}_2026.json');payload=json.loads(raw)
        units=payload['daily_units']
        assert units['surface_pressure_mean']=='hPa' and units['wind_speed_10m_mean']=='m/s'
        assert units['shortwave_radiation_sum']=='MJ/m²'
        g=pd.DataFrame(payload['daily']).rename(columns={'time':'date','temperature_2m_mean':'T2M',
            'temperature_2m_min':'T2M_MIN','temperature_2m_max':'T2M_MAX',
            'relative_humidity_2m_mean':'RH2M','precipitation_sum':'PRECTOTCORR',
            'shortwave_radiation_sum':'rs_mj_m2_day'})
        g['date']=pd.to_datetime(g.date,utc=True)
        g['PS']=g.surface_pressure_mean*.1
        g['WS2M']=g.wind_speed_10m_mean*4.87/np.log(67.8*10-5.42)
        g['et0_mm']=fao56_et0(g,lat,z)
        g['fao56_forecast_mm']=.65*g.et0_mm
        g['etc_era5_fao56_mm']=.65*g.et0_mm
        g['etc_openmeteo_mm']=.65*g.et0_fao_evapotranspiration
        g['entity_id']=site;g['parcel_id']=site;g['source']='era5_seamless'
        g['latitude']=lat;g['longitude']=lon
        day=g.date.dt.dayofyear;g['doy_sin']=np.sin(2*np.pi*day/365.25);g['doy_cos']=np.cos(2*np.pi*day/365.25)
        frames.append(g);weather_provenance.append(dict(site=site,url=url,
            sha256=hashlib.sha256(raw).hexdigest(),units=units,grid_lat=payload['latitude'],grid_lon=payload['longitude']))
    weather=pd.concat(frames,ignore_index=True)
    list_url='https://storage.googleapis.com/storage/v1/b/'+BUCKET+'/o?'+urllib.parse.urlencode(
        dict(prefix=PREFIX,maxResults=1000))
    listing=json.loads(cached(list_url,out/'wapor_listing_2026.json'))
    if listing.get('nextPageToken'):raise ValueError('Pagination must be completed before extracting WaPOR.')
    objects=[]
    for item in listing.get('items',[]):
        match=re.search(r'\.(2026-\d\d-\d\d)\.tif$',item['name'])
        if match and start<=match[1]<=end:objects.append((match[1],item))
    if len(objects)!=334:raise ValueError(f'Expected 334 daily rasters, received {len(objects)}; no synthetic filling.')
    coords=[(lon,lat) for _,lat,lon,_ in SITES]
    def extract(entry):
        date,item=entry;filename=Path(item['name']).name
        path=out/'wapor_raw'/filename
        raw=cached(item['mediaLink'],path,item.get('md5Hash'))
        with rasterio.open(path) as ds:
            if str(ds.crs)!='EPSG:4326':raise ValueError('Unexpected WaPOR CRS')
            values=list(ds.sample(coords,masked=True));scale=ds.scales[0];offset=ds.offsets[0]
            if abs(scale-.1)>1e-12:raise ValueError('Unexpected WaPOR RET scale')
            rows=[dict(date=date,parcel_id=site,wapor_ret_mm=(None if np.ma.is_masked(v[0]) else float(v[0])*scale+offset))
                  for (site,_,_,_),v in zip(SITES,values)]
        return rows,dict(date=date,object=item['name'],url=item['mediaLink'],generation=item['generation'],
            sha256=hashlib.sha256(raw).hexdigest(),md5=item['md5Hash'],scale=scale,offset=offset,units='mm/day')
    rows=[];raster_provenance=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for i,(r,meta) in enumerate(pool.map(extract,objects),1):
            rows.extend(r);raster_provenance.append(meta)
            if i%50==0 or i==len(objects):print('WaPOR rasters',i,'/',len(objects),flush=True)
    wapor=pd.DataFrame(rows);wapor['date']=pd.to_datetime(wapor.date,utc=True)
    data=weather.merge(wapor,on=['date','parcel_id'],how='left',validate='one_to_one')
    data['etc_wapor_mm']=.65*data.wapor_ret_mm
    path=out/'external_2026.csv';data.to_csv(path,index=False)
    provenance=dict(period=[start,end],rows=len(data),table_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),source_usage='external validation only; no model fitting',
        weather_model='era5_seamless (ERA5-Land T/RH + ERA5 forcing)',weather=weather_provenance,
        wapor_dataset='WAPOR-3/L1-RET-E',wapor_list_url=list_url,wapor_rasters=raster_provenance,
        target_note='Two ETc proxies: 0.65 * own FAO56 ET0 on ERA5 weather, and 0.65 * WaPOR RET. Neither is measured optimal irrigation.',
        timing_note='Nominal retrospective observation dates; publication latency is not modelled. This is not an operational forecast backtest.',
        units_reference='https://developers.google.com/earth-engine/datasets/catalog/FAO_WAPOR_3_L1_RET_E')
    (out/'provenance_external.json').write_text(json.dumps(provenance,indent=2,ensure_ascii=False),encoding='utf-8')
    print(path,len(data),'rows; missing WaPOR',int(data.wapor_ret_mm.isna().sum()),flush=True)
    return path


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('output_dir');a=p.parse_args()
    prepare_external(a.output_dir)
