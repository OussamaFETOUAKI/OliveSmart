"""Export validation-selected weights; never select using test scores."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def export(folder, destination):
    folder, destination = Path(folder), Path(destination)
    if destination.exists():
        raise FileExistsError(f'Bundle already exists: {destination}')
    completed = json.loads((folder / 'COMPLETED.json').read_text())
    lock = json.loads((folder / 'selection_locked.json').read_text())
    name = lock['chosen_on_validation']['regression']
    assert name == completed['chosen_on_validation']['regression']
    experiment = json.loads((folder / 'experiment_started.json').read_text())
    cfg = experiment['config']
    model_info = next(m for m in lock['models']['regression'] if m['name'] == name)
    extension = 'keras' if model_info['dl'] else 'joblib'
    files = {
        'model.' + extension: folder / 'regression' / f'{name}.{extension}',
        'preprocessing.joblib': folder / 'preprocessing.joblib',
        'physical_scaler.joblib': folder / 'physical_scaler.joblib',
        'target_scaler.joblib': folder / 'regression' / 'target_scaler.joblib',
        'metrics.csv': folder / 'comparaison.csv',
    }
    for path in files.values():
        if not path.is_file():
            raise FileNotFoundError(path)
    destination.mkdir(parents=True)
    for filename, path in files.items():
        shutil.copyfile(path, destination / filename)
    manifest = {
        'schema_version': 1, 'model': name, 'deep_learning': model_info['dl'],
        'horizon_days': cfg['horizon_steps'], 'window': cfg['window'],
        'features': cfg['features'], 'target': 'etc_proxy_mm', 'units': 'mm/day',
        'mode': 'RESEARCH_PROXY', 'field_validated': False,
        'experiment_origin': 'KAGGLE_GPU' if str(cfg['output_dir']).startswith('/kaggle/') else 'ARCHIVED_COLAB',
        'selection_rule': 'minimum validation MAE, locked before test',
        'training_data_sha256': experiment['data_sha256'],
        'training_versions': experiment['versions'], 'hyperparameters': model_info['hp'],
        'files': {name: digest(destination / name) for name in files},
        'config': cfg,
    }
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment', type=Path)
    p.add_argument('destination', type=Path)
    args = p.parse_args()
    manifest = export(args.experiment, args.destination)
    print(json.dumps({'exported': str(args.destination), 'model': manifest['model']}))
