"""Audit archived metrics, data, temporal boundaries and frozen model files; no training."""
from pathlib import Path
import ast
import hashlib
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MODELS = {'Baseline','FAO56-persistance','RandomForest','XGBoost','LightGBM','FAO56-XGBoost','LSTM','GRU','CNN-LSTM'}


def metric_values(actual, predicted):
    actual = np.asarray(actual, dtype=float);predicted = np.asarray(predicted, dtype=float)
    error = predicted - actual
    return {'MAE': float(np.mean(np.abs(error))),
            'RMSE': float(np.sqrt(np.mean(error**2))),
            'R2': float(1 - np.sum(error**2) / np.sum((actual-actual.mean())**2))}


def verify(root=ROOT):
    root = Path(root)
    base = root / 'results/public_proxy_v1'
    digest = hashlib.sha256((root / 'data/observations_public_proxy.csv').read_bytes()).hexdigest()
    model_checks = pd.read_csv(root / 'external_results/public_proxy_v1/inference_reproduction_checks.csv')
    assert len(model_checks) == 27
    assert model_checks[['horizon','model']].drop_duplicates().shape[0] == 27
    assert (model_checks.max_absolute_difference <= model_checks.tolerance_mm_day).all()
    distribution=json.loads((root/'docs/FROZEN_DISTRIBUTION.json').read_text(encoding='utf-8'))
    versioned=set(distribution['versioned_model_paths'])
    verified_weights=0
    recalculated = 0; trials_count = 0
    choices = {}
    for horizon in [3, 7, 14]:
        folder = base / f'horizon_{horizon}j'
        experiment = json.loads((folder / 'experiment_started.json').read_text(encoding='utf-8'))
        assert experiment['data_sha256'] == digest
        completed = json.loads((folder / 'COMPLETED.json').read_text(encoding='utf-8'))
        locked = json.loads((folder / 'selection_locked.json').read_text(encoding='utf-8'))
        choices[horizon] = completed['chosen_on_validation']['regression']
        assert choices[horizon] == locked['chosen_on_validation']['regression']
        candidates = locked['models']['regression']
        assert choices[horizon] == min(candidates, key=lambda x:x['objective'])['name']
        table = pd.read_csv(folder / 'comparaison.csv')
        assert len(table) == 36 and set(table.model) == MODELS
        assert table[['model','split']].drop_duplicates().shape[0] == 36
        assert np.isfinite(table[['MAE','RMSE','R2']]).all().all()
        trials = pd.read_csv(folder / 'validation_trials.csv')
        for model in ['LSTM','GRU','CNN-LSTM']:
            dl = trials[trials.model.eq(model)]
            assert len(dl) == 9 and set(dl.budget) == {50,100,150}
            assert ((dl.epochs > 0) & (dl.epochs <= dl.budget)).all()
            trials_count += len(dl)
        manifests = pd.read_csv(folder / 'partitions.csv')
        for column in ['start','origin','target_date']:
            manifests[column] = pd.to_datetime(manifests[column], utc=True)
        assert manifests[['entity_id','origin']].drop_duplicates().shape[0] == len(manifests)
        assert ((manifests.origin-manifests.start).dt.days == 13).all()
        assert ((manifests.target_date-manifests.origin).dt.days == horizon).all()
        held = set(experiment['config']['independent_parcels'])
        assert not manifests.loc[manifests.split.ne('independent'),'parcel_id'].isin(held).any()
        assert manifests.loc[manifests.split.eq('independent'),'parcel_id'].isin(held).all()
        boundaries = json.loads((folder / 'split_bounds.json').read_text(encoding='utf-8'))
        cut1=pd.Timestamp(boundaries['validation_start']);cut2=pd.Timestamp(boundaries['test_start'])
        assert (manifests.loc[manifests.split.eq('train'),'target_date'] < cut1).all()
        validation=manifests[manifests.split.eq('validation')]
        assert (validation.start >= cut1).all() and (validation.target_date < cut2).all()
        assert (manifests.loc[manifests.split.isin(['test','independent']),'start'] >= cut2).all()
        for model in MODELS:
            suffix = 'keras' if model in {'LSTM','GRU','CNN-LSTM'} else 'joblib'
            weights = folder / 'regression' / f'{model}.{suffix}'
            if weights.relative_to(root).as_posix() in versioned:
                check = model_checks[model_checks.horizon.eq(horizon) & model_checks.model.eq(model)].iloc[0]
                assert hashlib.sha256(weights.read_bytes()).hexdigest() == check.model_sha256
                verified_weights += 1
            for split in ['test','independent']:
                pred = pd.read_csv(folder / 'regression' / f'predictions_{model}_{split}.csv')
                expected=table[table.model.eq(model) & table.split.eq(split)].iloc[0]
                for key,value in metric_values(pred.actual,pred.predicted).items():
                    assert abs(value-expected[key]) < 1e-8,(horizon,model,split,key)
                recalculated += 1
    external = root / 'data/external_2026'
    ext_sha=hashlib.sha256((external/'external_2026.csv').read_bytes()).hexdigest()
    assert json.loads((external/'provenance_external.json').read_text(encoding='utf-8'))['table_sha256'] == ext_sha
    ext=root/'external_results/public_proxy_v1'
    complete=json.loads((ext/'EXTERNAL_COMPLETED.json').read_text(encoding='utf-8'))
    assert complete['no_fitting'] and complete['external_data_sha256'] == ext_sha
    et=pd.read_csv(ext/'external_comparison.csv');assert len(et)==108
    assert np.isfinite(et[['MAE','RMSE','R2']]).all().all()
    for h,model in choices.items():
        for reference in ['era5_fao56','wapor_ret']:
            pred=pd.read_csv(ext/f'predictions_{h}j_{model}_{reference}.csv')
            for cohort in ['all_sites','reserved_sites']:
                subset=pred if cohort=='all_sites' else pred[pred.parcel_id.isin(held)]
                expected=et[et.horizon.eq(h)&et.model.eq(model)&et.reference.eq(reference)&et.cohort.eq(cohort)].iloc[0]
                assert len(subset)==expected.n
                for key,value in metric_values(subset.actual,subset.predicted).items():
                    assert abs(value-expected[key])<1e-8,(h,reference,cohort,key)
    for path in (root/'src').glob('*.py'):
        ast.parse(path.read_text(encoding='utf-8'))
    assert verified_weights==len(versioned)==3
    return {'horizons':3,'models_verified':verified_weights,'archived_model_checks':27,'dl_trials':trials_count,
            'prediction_tables_recalculated':recalculated,'external_metric_rows':108,
            'chosen_on_validation':choices,'data_sha256':digest}


if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
