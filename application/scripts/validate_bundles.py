"""Replay 100 archived predictions per selected model, without fitting."""
import argparse
import hashlib
import importlib.metadata
import json
import os
import sys
from pathlib import Path

os.environ.setdefault('TF_NUM_INTRAOP_THREADS', '2')
os.environ.setdefault('TF_NUM_INTEROP_THREADS', '2')
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'application/ai-worker')]
import numpy as np
import pandas as pd
from engine import Engine
from pipeline import validate_data, chronological_samples


def validate(registry, data, experiments):
    engine = Engine(registry)
    reports = []
    for horizon in [3, 7, 14]:
        folder = Path(registry) / f'horizon_{horizon}j'
        m = json.loads((folder / 'manifest.json').read_text())
        cfg = dict(m['config'], data_path=str(data))
        frame, sha = validate_data(cfg)
        assert sha == m['training_data_sha256']
        x, _, meta, _ = chronological_samples(frame, cfg)
        mask = (meta.split == 'test').to_numpy()
        actual = engine.predict_array(horizon, x[mask][:100], meta.loc[mask, 'fao56_forecast'].to_numpy()[:100])
        expected = pd.read_csv(Path(experiments) / f'horizon_{horizon}j/regression/predictions_{m["model"]}_test.csv').predicted.to_numpy()[:100]
        error = float(np.max(np.abs(actual - expected)))
        if error > 1e-4:
            raise AssertionError(f'Inference reproduction failed: {horizon} days: {error}')
        report = {'status': 'INFERENCE_REPRODUCED', 'horizon_days': horizon,
                  'model': m['model'], 'samples': len(actual), 'max_abs_error_mm_day': error,
                  'tolerance': 1e-4, 'field_validated': False,
                  'manifest_sha256': hashlib.sha256((folder / 'manifest.json').read_bytes()).hexdigest(),
                  'runtime_versions': {k: importlib.metadata.version(k) for k in
                                       ['tensorflow', 'numpy', 'scikit-learn', 'xgboost']}}
        (folder / 'validation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        reports.append(report)
    return reports


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--registry', type=Path, default=ROOT / 'application/model-registry')
    p.add_argument('--data', type=Path, default=ROOT / 'data/observations_public_proxy.csv')
    p.add_argument('--experiments', type=Path, default=ROOT / 'results/public_proxy_v1')
    a = p.parse_args()
    print(json.dumps(validate(a.registry, a.data, a.experiments), indent=2))
