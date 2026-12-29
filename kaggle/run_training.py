"""Real GPU training entrypoint; refuses to silently run on CPU."""
import json
import hashlib
import os
import sys
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts'), str(ROOT / 'application/scripts')]
import tensorflow as tf
from multisource_data import prepare
from public_data import proxy_config
from pipeline import run
from export_model_bundle import export


def main():
    if not tf.config.list_physical_devices('GPU'):
        raise RuntimeError('Enable a Kaggle GPU accelerator before running the training.')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    work = Path(os.getenv('OLIVESMART_WORK', '/kaggle/working/olivesmart_runs')) / stamp
    work.mkdir(parents=True, exist_ok=False)
    bundled = ROOT / 'data/observations_multisource.csv'
    if bundled.is_file():
        provenance_path = ROOT / 'data/provenance_multisource.json'
        provenance = json.loads(provenance_path.read_text())
        if hashlib.sha256(bundled.read_bytes()).hexdigest() != provenance['table_sha256']:
            raise ValueError('Bundled data integrity check failed')
        (work / 'data').mkdir()
        data = work / 'data/observations_multisource.csv'
        shutil.copyfile(bundled, data)
        shutil.copyfile(provenance_path, work / 'data/provenance_multisource.json')
        shutil.copytree(ROOT / 'data/nasa', work / 'data/nasa')
        print('Using precollected real data, SHA-256 verified:', len(__import__('pandas').read_csv(data)), flush=True)
    else:
        data = prepare(work / 'data')
    for horizon in (3, 7, 14):
        folder = work / 'results' / f'horizon_{horizon}j'
        cfg = proxy_config(data, folder, horizon)
        cfg['source_urls']['era5_seamless'] = 'https://open-meteo.com/en/docs/historical-weather-api'
        cfg['pooling_justification'] = ('Same 13 input variables and FAO-56 ETc proxy in identical units. '
            'Both providers of each site stay in the same temporal and site partition. '
            'Providers are correlated, not independent parcels. Kc=0.65 is assumed.')
        cfg['independent_parcels'] += ['meteo_essaouira', 'meteo_chefchaouen']
        run(cfg)
        export(folder, work / 'model-registry' / f'horizon_{horizon}j')
    from validate_bundles import validate
    validate(work / 'model-registry', data, work / 'results')
    (work / 'TRAINING_COMPLETED.json').write_text(json.dumps({
        'gpu': [str(x) for x in tf.config.list_physical_devices('GPU')],
        'horizons': [3, 7, 14], 'new_run': True, 'field_validated': False,
        'warning': 'New benchmark; do not substitute archived scores for its measured outputs.'}, indent=2))
    print('New results and selected weights:', work)


if __name__ == '__main__':
    main()
