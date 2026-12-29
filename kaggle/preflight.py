"""Fast split/quality inventory without fitting or materializing every window."""
import json
import sys
from pathlib import Path
from collections import Counter

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from public_data import proxy_config
from pipeline import validate_data


def inspect(data):
    cfg = proxy_config(data, 'unused_preflight', 3)
    cfg['source_urls']['era5_seamless'] = 'https://open-meteo.com/en/docs/historical-weather-api'
    cfg['pooling_justification'] = 'Same FAO-56 target definition and shared site/date partitions; providers correlated.'
    cfg['independent_parcels'] += ['meteo_essaouira', 'meteo_chefchaouen']
    frame, sha = validate_data(cfg)
    assert frame.duplicated(['entity_id', 'date']).sum() == 0
    held = set(cfg['independent_parcels'])
    dates = np.sort(frame.loc[~frame.parcel_id.isin(held), 'date'].unique())
    cuts = [pd.Timestamp(dates[int(len(dates)*p)]).value for p in [.70, .85]]
    report = {'rows': len(frame), 'sites': int(frame.parcel_id.nunique()),
              'provider_series': int(frame.entity_id.nunique()), 'sources': sorted(frame.source.unique()),
              'data_sha256': sha, 'missing_targets': int(frame.etc_proxy_mm.isna().sum()),
              'independent_sites': sorted(held), 'partitions': {}}
    for horizon in (3, 7, 14):
        counts = Counter()
        for _, group in frame.groupby('entity_id', sort=True):
            group = group.sort_values('date')
            t = group.date.astype('int64').to_numpy()
            origin = np.arange(13, len(group)-horizon)
            first, last = origin-13, origin+horizon
            blocks = np.searchsorted(cuts, t, side='right')
            gaps = np.r_[0, np.cumsum(np.diff(t) > 86400*10**9)]
            valid = (blocks[first] == blocks[last]) & (gaps[first] == gaps[last])
            valid &= np.isfinite(group.etc_proxy_mm.to_numpy()[last])
            independent = group.parcel_id.iloc[0] in held
            if independent:
                counts['independent'] += int(np.sum(valid & (blocks[last] == 2)))
            else:
                for i, name in enumerate(['train', 'validation', 'test']):
                    counts[name] += int(np.sum(valid & (blocks[last] == i)))
        report['partitions'][str(horizon)] = dict(counts)
    assert report['partitions']['3'] == {'train': 24288, 'validation': 5008, 'test': 5008, 'independent': 2504}
    return report


if __name__ == '__main__':
    report = inspect(ROOT / 'data/multisource/observations_multisource.csv')
    (ROOT / 'kaggle/data_preflight.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
