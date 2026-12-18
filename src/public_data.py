"""Real NASA POWER weather, FAO-56 ET0 and explicitly hypothetical ETc proxy.

This file does not generate field observations or optimal irrigation labels.
"""
import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

SITES = [
    ("meteo_fes",34.04,-5.00,400),
    ("meteo_meknes",33.89,-5.55,550),
    ("meteo_settat",33.00,-7.62,370),
    ("meteo_marrakech",31.63,-8.00,470),
    ("meteo_beni_mellal",32.34,-6.36,620),
    ("meteo_taounate",34.54,-4.64,580),
]
PARAMS = ["T2M","T2M_MIN","T2M_MAX","RH2M","WS2M","PS","PRECTOTCORR","ALLSKY_SFC_SW_DWN"]


def nasa_daily(lat, lon, start, end, cache):
    cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
    args=dict(parameters=','.join(PARAMS),community='AG',latitude=lat,longitude=lon,
              start=start,end=end,format='JSON',**{'time-standard':'UTC'})
    url='https://power.larc.nasa.gov/api/temporal/daily/point?'+urllib.parse.urlencode(args)
    key=hashlib.sha256(url.encode()).hexdigest()
    path=cache/f'{key}.json'
    if path.exists():
        payload=json.loads(path.read_text())
    else:
        for attempt in range(3):
            try:
                req=urllib.request.Request(url,headers={'User-Agent':'OliveSmart-academic-benchmark/1.0'})
                with urllib.request.urlopen(req,timeout=120) as response:
                    raw=response.read()
                payload=json.loads(raw)
                if 'properties' not in payload: raise ValueError(str(payload)[:500])
                path.write_bytes(raw)
                break
            except Exception:
                if attempt==2: raise
                time.sleep(2**attempt)
    frame=pd.DataFrame(payload['properties']['parameter']).replace(-999,np.nan)
    frame.index=pd.to_datetime(frame.index,format='%Y%m%d',utc=True)
    frame.index.name='date'
    units=payload['parameters']['ALLSKY_SFC_SW_DWN']['units']
    if 'MJ' in units:
        factor=1.
    elif any(s in units.lower() for s in ['kw-hr','kwh','kw hr']):
        factor=3.6
    else:
        raise ValueError(f'Unité solaire à vérifier : {units}')
    frame['rs_mj_m2_day']=frame.ALLSKY_SFC_SW_DWN*factor
    metadata={'url':url,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
              'parameters':payload['parameters'],'header':payload.get('header',{})}
    return frame.reset_index(),metadata


def fao56_et0(frame, latitude, elevation):
    """Daily Penman-Monteith, FAO-56, G=0; mean-RH vapour-pressure approximation.

    Radiation in MJ/m2/day, PS in kPa, temperature in C, wind at 2m in m/s.
    Elevations are illustrative regional values, not surveyed parcel altitudes.
    """
    t,lo,hi=frame.T2M,frame.T2M_MIN,frame.T2M_MAX
    if ((frame.RH2M<0)|(frame.RH2M>100)|(frame.WS2M<0)|(frame.PS<=0)|(hi<lo)).any():
        raise ValueError('Météo incohérente : vérifier les sources, ne pas corriger arbitrairement.')
    svp=lambda x:.6108*np.exp(17.27*x/(x+237.3))
    es=(svp(lo)+svp(hi))/2
    ea=es*frame.RH2M/100
    delta=4098*svp(t)/(t+237.3)**2
    gamma=.000665*frame.PS
    phi=np.radians(latitude);j=frame.date.dt.dayofyear
    dr=1+.033*np.cos(2*np.pi*j/365)
    decl=.409*np.sin(2*np.pi*j/365-1.39)
    ws=np.arccos(np.clip(-np.tan(phi)*np.tan(decl),-1,1))
    ra=(24*60/np.pi)*.0820*dr*(ws*np.sin(phi)*np.sin(decl)+np.cos(phi)*np.cos(decl)*np.sin(ws))
    rso=(.75+2e-5*elevation)*ra
    rs=frame.rs_mj_m2_day
    cloud_factor=1.35*np.clip(rs/rso,.3,1)-.35
    rnl=4.903e-9*((hi+273.16)**4+(lo+273.16)**4)/2*(.34-.14*np.sqrt(ea))*cloud_factor
    rn=.77*rs-rnl
    et0=(.408*delta*rn+gamma*900/(t+273)*frame.WS2M*(es-ea))/(delta+gamma*(1+.34*frame.WS2M))
    return et0.clip(lower=0)


def prepare(output_dir, start='20200101', end='20251231', kc=.65):
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    records=[];provenance=[]
    for site,lat,lon,z in SITES:
        frame,meta=nasa_daily(lat,lon,start,end,out/'raw_nasa')
        frame['et0_mm']=fao56_et0(frame,lat,z)
        frame['etc_proxy_mm']=kc*frame.et0_mm
        # Persistence forecast of FAO-derived ETc, known at the origin.
        # It is not FAO-56 driven by future archived weather forecasts.
        frame['fao56_forecast_mm']=frame.etc_proxy_mm
        frame['entity_id']=site;frame['parcel_id']=site;frame['source']='nasa_power'
        day=frame.date.dt.dayofyear
        frame['doy_sin']=np.sin(2*np.pi*day/365.25)
        frame['doy_cos']=np.cos(2*np.pi*day/365.25)
        frame['latitude']=lat;frame['longitude']=lon
        records.append(frame)
        provenance.append(dict(site=site,latitude=lat,longitude=lon,assumed_elevation_m=z,**meta))
        print(site,len(frame),'jours météo réels')
    data=pd.concat(records,ignore_index=True)
    path=out/'observations_public_proxy.csv';data.to_csv(path,index=False)
    (out/'provenance.json').write_text(json.dumps({'mode':'public_proxy','kc_assumed':kc,
        'warning':'Weather grid sites, not measured olive parcels; ETc proxy, not optimal irrigation.',
        'sources_used':['NASA POWER'], 'sources_not_integrated':['ERA5-Land','FAO WaPOR','terrain'],
        'sites':provenance},indent=2),encoding='utf-8')
    return path,data


def proxy_config(data_path, output_dir, horizon=7):
    return dict(data_path=str(data_path),output_dir=str(output_dir),seed=42,require_gpu=True,
        data_mode='public_proxy',window=14,horizon_steps=horizon,max_gap_days=1,
        features=['T2M','T2M_MIN','T2M_MAX','RH2M','WS2M','PS','PRECTOTCORR',
                  'rs_mj_m2_day','et0_mm','doy_sin','doy_cos','latitude','longitude'],
        tasks={'regression':'etc_proxy_mm'},
        target_documentation={'regression':'ETc journalière future (mm/j), proxy FAO-56 : ET0 Penman-Monteith depuis NASA POWER, Kc constant supposé 0.65. Ce n’est pas une dose optimale mesurée ni un volume cumulé.'},
        source_urls={'nasa_power':'https://power.larc.nasa.gov/'},pooling_justification='',
        independent_parcels=['meteo_marrakech','meteo_taounate'],
        require_physical_baseline=True,fao56_column='fao56_forecast_mm',
        fao56_documentation='Persistance de ETc(t)=0.65 ET0(t) à horizon h ; mêmes unités mm/j. Pas de bilan hydrique du sol : baseline physique simplifiée, à remplacer par la FAO-56 complète avec données terrain et prévisions météo archivées.',
        epoch_budgets=[50,100,150],dl_trials=3,ml_trials=3,patience=12)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('output_dir');a=p.parse_args()
    path,_=prepare(a.output_dir)
    print(path)
