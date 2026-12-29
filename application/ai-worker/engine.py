"""Strict inference contract using the identical training preprocessing."""
import hashlib
import json
from pathlib import Path
from threading import RLock

import joblib
import numpy as np
import pandas as pd


class Engine:
    def __init__(self, registry, require_validation=False):
        self.registry = Path(registry)
        self.models = {}
        self.lock = RLock()
        self.require_validation = require_validation

    def load(self, horizon):
        with self.lock:
            if horizon in self.models:
                return self.models[horizon]
            folder = self.registry / f'horizon_{horizon}j'
            manifest = json.loads((folder / 'manifest.json').read_text())
            if self.require_validation:
                proof = json.loads((folder / 'validation.json').read_text())
                if (proof['status'] != 'INFERENCE_REPRODUCED' or
                    proof['manifest_sha256'] != hashlib.sha256((folder / 'manifest.json').read_bytes()).hexdigest()):
                    raise RuntimeError('Model bundle has not passed inference reproduction')
            for name, sha in manifest['files'].items():
                if hashlib.sha256((folder / name).read_bytes()).hexdigest() != sha:
                    raise RuntimeError('Model artifact integrity check failed')
            if manifest['horizon_days'] != horizon:
                raise RuntimeError('Horizon mismatch')
            prep = joblib.load(folder / 'preprocessing.joblib')
            if list(prep['features']) != manifest['features']:
                raise RuntimeError('Feature contract mismatch')
            if manifest['deep_learning']:
                import tensorflow as tf
                model = tf.keras.models.load_model(folder / 'model.keras', compile=False)
            else:
                model = joblib.load(folder / 'model.joblib')
                if manifest['model'] == 'XGBoost':
                    model.set_params(device='cpu')
            item = (manifest, prep, joblib.load(folder / 'physical_scaler.joblib'),
                    joblib.load(folder / 'target_scaler.joblib'), model)
            self.models[horizon] = item
            return item

    def predict_array(self, horizon, x, physical):
        with self.lock:
            manifest, prep, physical_scaler, target_scaler, model = self.load(horizon)
            x = np.asarray(x, dtype=float)
            physical = np.asarray(physical, dtype=float)
            if x.ndim != 3 or x.shape[1:] != (manifest['window'], len(manifest['features'])):
                raise ValueError('Wrong window or feature shape')
            if not np.isfinite(x).all() or not np.isfinite(physical).all():
                raise ValueError('Missing or non-finite critical input')
            n, w, f = x.shape
            seq = prep['scaler'].transform(prep['imputer'].transform(x.reshape(-1, f)))
            seq = seq.reshape(n, w, -1).astype(np.float32)
            pz = physical_scaler.transform(physical.reshape(-1, 1)).astype(np.float32)
            seq = np.concatenate([seq, np.repeat(pz[:, None, :], w, axis=1)], axis=2)
            if manifest['deep_learning']:
                raw = np.asarray(model(seq, training=False))
                result = target_scaler.inverse_transform(raw).ravel()
            else:
                flat = np.column_stack([seq.reshape(n, -1), physical])
                result = model.predict(flat).ravel()
            if not np.isfinite(result).all():
                raise RuntimeError('Non-finite model output')
            return result

    def predict(self, horizon, dates, rows, physical, as_of):
        manifest = self.load(horizon)[0]
        index = pd.to_datetime(dates, utc=True, errors='raise')
        now = pd.Timestamp(as_of)
        if now.tzinfo is None:
            raise ValueError('as_of requires a timezone')
        now = now.tz_convert('UTC')
        if len(index) != manifest['window'] or len(rows) != len(index):
            raise ValueError('Exactly 14 consecutive daily observations are required')
        if any((index[1:] - index[:-1]).total_seconds() != 86400):
            raise ValueError('Dates must be consecutive and ordered without duplicates')
        age = (now - index[-1]).total_seconds() / 86400
        if age < 0 or age > 2:
            raise ValueError('Weather data are future-dated or older than 48 hours')
        x = [[row[name] for name in manifest['features']] for row in rows]
        for row in rows:
            if not (0 <= row['RH2M'] <= 100 and row['WS2M'] >= 0 and 30 <= row['PS'] <= 110
                    and -60 <= row['T2M_MIN'] <= row['T2M'] <= row['T2M_MAX'] <= 65
                    and row['PRECTOTCORR'] >= 0 and row['et0_mm'] >= 0
                    and row['rs_mj_m2_day'] >= 0 and -90 <= row['latitude'] <= 90
                    and -180 <= row['longitude'] <= 180):
                raise ValueError('Incoherent weather values or units')
        value = float(self.predict_array(horizon, [x], [physical])[0])
        if value < 0:
            raise ValueError('Negative ETc forecast: recommendation blocked')
        return {'model': manifest['model'], 'horizonDays': horizon,
                'origin': index[-1].isoformat(),
                'targetDate': (index[-1] + pd.Timedelta(days=horizon)).isoformat(),
                'etcMmDay': value, 'mode': 'RESEARCH_PROXY', 'fieldValidated': False,
                'modelSha256': next(v for k, v in manifest['files'].items() if k.startswith('model.')),
                'warning': 'Daily ETc proxy forecast; not a cumulative horizon or approved irrigation dose.'}
