"""Evaluate frozen models on 2026 ERA5/WaPOR proxies; never fit or select models."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path

os.environ.setdefault('TF_NUM_INTRAOP_THREADS','2')
os.environ.setdefault('TF_NUM_INTEROP_THREADS','2')
import joblib
import numpy as np
import pandas as pd
import pipeline as p

NAMES=['Baseline','RandomForest','XGBoost','LightGBM','FAO56-persistance','FAO56-XGBoost','LSTM','GRU','CNN-LSTM']
DL={'LSTM','GRU','CNN-LSTM'}


def transform(X,physical,folder):
    prep=joblib.load(folder/'preprocessing.joblib')
    n,w,f=X.shape
    seq=prep['scaler'].transform(prep['imputer'].transform(X.reshape(-1,f))).reshape(n,w,-1).astype(np.float32)
    ps=joblib.load(folder/'physical_scaler.joblib')
    pz=ps.transform(np.asarray(physical).reshape(-1,1)).astype(np.float32)
    seq=np.concatenate([seq,np.repeat(pz[:,None,:],w,axis=1)],axis=2)
    flat=np.column_stack([seq.reshape(n,-1),physical])
    return seq,flat


def external_windows(df,cfg):
    X=[];physical=[];records=[];targets={'era5_fao56':[],'wapor_ret':[]}
    w,h=cfg['window'],cfg['horizon_steps']
    for entity,g in df.groupby('entity_id',sort=True):
        g=g.sort_values('date').reset_index(drop=True)
        for origin in range(w-1,len(g)-h):
            j=origin+h;window=g.iloc[origin-w+1:origin+1]
            if (g.date.iloc[origin-w+1:j+1].diff().dt.total_seconds().dropna()!=86400).any():continue
            values=[g.etc_era5_fao56_mm.iloc[j],g.etc_wapor_mm.iloc[j],g.fao56_forecast_mm.iloc[origin]]
            if not np.isfinite(values).all():continue
            X.append(window[cfg['features']].to_numpy(dtype=float));physical.append(values[2])
            records.append(dict(entity_id=entity,parcel_id=g.parcel_id.iloc[0],origin=g.date.iloc[origin],
                target_date=g.date.iloc[j],horizon_days=h))
            targets['era5_fao56'].append(values[0]);targets['wapor_ret'].append(values[1])
    if not X:raise ValueError('No complete external samples; targets must not be imputed.')
    return np.asarray(X),np.asarray(physical),pd.DataFrame(records),{k:np.asarray(v) for k,v in targets.items()}


def evaluate(root,external_csv,output,run_id='public_proxy_v1'):
    import tensorflow as tf
    root=Path(root);out=Path(output);out.mkdir(parents=True,exist_ok=True)
    if (out/'EXTERNAL_COMPLETED.json').exists():raise FileExistsError('External validation already completed.')
    external_sha=hashlib.sha256(Path(external_csv).read_bytes()).hexdigest()
    provenance=json.loads((Path(external_csv).parent/'provenance_external.json').read_text())
    if provenance.get('table_sha256')!=external_sha:raise ValueError('External data digest mismatch')
    df=pd.read_csv(external_csv);df['date']=pd.to_datetime(df.date,utc=True)
    assert df.date.min()>=pd.Timestamp('2026-01-01',tz='UTC')
    metrics=[];checks=[]
    for horizon in [3,7,14]:
        folder=root/'results'/run_id/f'horizon_{horizon}j'
        if not (folder/'COMPLETED.json').exists():raise ValueError(f'Unfinished training horizon {horizon}')
        experiment=json.loads((folder/'experiment_started.json').read_text())
        cfg=experiment['config'].copy();cfg['data_path']=str(root/'data'/'observations_public_proxy.csv')
        original,sha=p.validate_data(cfg)
        if sha!=experiment['data_sha256']:raise ValueError('Training data digest changed')
        nx,_,nm,_=p.chronological_samples(original,cfg)
        checkmask=(nm.split=='test').to_numpy()
        # Independent check that the local inference runtime reproduces the archived GPU/CPU predictions.
        ns,nf=transform(nx[checkmask][:100],nm.loc[checkmask,'fao56_forecast'].to_numpy()[:100],folder)
        x,physical,meta,targets=external_windows(df,cfg)
        seq,flat=transform(x,physical,folder)
        scale=joblib.load(folder/'regression'/'target_scaler.joblib')
        held=meta.parcel_id.isin(cfg['independent_parcels']).to_numpy()
        for name in NAMES:
            path=folder/'regression'/f'{name}.{ "keras" if name in DL else "joblib"}'
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            if name in DL:
                tf.keras.backend.clear_session()
                model=tf.keras.models.load_model(path,compile=False)
            else:
                model=joblib.load(path)
                if name=='XGBoost':model.set_params(device='cpu')
                if name=='FAO56-XGBoost':model.estimator.set_params(device='cpu')
                if name in {'RandomForest','LightGBM'}:model.set_params(n_jobs=2)
            local,_=p.model_predict(model,ns if name in DL else nf,'regression',name in DL,scale)
            saved=pd.read_csv(folder/'regression'/f'predictions_{name}_test.csv').predicted.to_numpy()[:100]
            delta=float(np.max(np.abs(local-saved)))
            if delta>1e-4:raise ValueError(f'Inference reproduction failed: h={horizon} {name}, delta={delta}')
            checks.append(dict(horizon=horizon,model=name,n=100,max_absolute_difference=delta,
                               tolerance_mm_day=1e-4,model_sha256=digest))
            pred,_=p.model_predict(model,seq if name in DL else flat,'regression',name in DL,scale)
            if not np.isfinite(pred).all():raise ValueError('Non-finite external predictions')
            for reference,y in targets.items():
                details=meta.copy();details['actual']=y;details['predicted']=pred
                details['absolute_error']=np.abs(y-pred)
                details.to_csv(out/f'predictions_{horizon}j_{name}_{reference}.csv',index=False)
                for group,mask in {'all_sites':np.ones(len(y),dtype=bool),'reserved_sites':held}.items():
                    metrics.append(dict(horizon=horizon,model=name,reference=reference,cohort=group,n=int(mask.sum()),
                        **p.metrics('regression',y[mask],pred[mask])))
                p.make_plots(out,f'{horizon}j_{name}_{reference}','regression',y,pred,None,meta,[])
            if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('Frozen model file changed')
            print('External validation',horizon,'days',name,'OK; reproduction delta',delta,flush=True)
            pd.DataFrame(metrics).to_csv(out/'external_comparison.csv',index=False)
            pd.DataFrame(checks).to_csv(out/'inference_reproduction_checks.csv',index=False)
            del model
    result=dict(rows=len(metrics),model_checks=len(checks),no_fitting=True,external_data_sha256=external_sha,n_daily_site_records=len(df),period=['2026-01-01','2026-11-30'],
        references=['ERA5-Seamless + own FAO56 ET0','FAO WaPOR daily RET'],
        note='ETc proxies with fixed hypothetical Kc=0.65; not optimal irrigation; no operational publication-latency simulation.',
        inference_hardware=dict(tensorflow=[str(x) for x in tf.config.list_physical_devices('GPU')] or ['CPU'],trees='CPU'),
        reproduction_note='100 archived Colab test predictions per model reproduced within 1e-4 mm/day',
        versions={k:importlib.metadata.version(k) for k in ['tensorflow','numpy','pandas','scikit-learn','xgboost','lightgbm']})
    (out/'EXTERNAL_COMPLETED.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root');a.add_argument('external_csv');a.add_argument('output')
    a.add_argument('--run-id',default='public_proxy_v1')
    args=a.parse_args();print(json.dumps(evaluate(args.root,args.external_csv,args.output,args.run_id),indent=2))
