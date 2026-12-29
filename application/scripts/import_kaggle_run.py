"""Verify new inference locally before atomically selecting an imported run."""
import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from validate_bundles import validate

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, help='Extracted Kaggle run directory, not a ZIP or arbitrary executable')
    args = parser.parse_args()
    run = args.run.resolve()
    completion = json.loads((run / 'TRAINING_COMPLETED.json').read_text())
    if not completion.get('new_run') or completion.get('horizons') != [3, 7, 14]:
        raise ValueError('Incomplete or unexpected training run')
    data = run / 'data/observations_multisource.csv'
    # Only import artifacts from your own trusted Kaggle run: joblib is executable serialization.
    reports = validate(run / 'model-registry', data, run / 'results')
    target = ROOT / 'application/runtime/imported' / datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    shutil.copytree(run, target)
    pointer = {'registry': str(target / 'model-registry'), 'results': str(target / 'results'),
               'data': str(target / 'data/observations_multisource.csv'),
               'origin': 'KAGGLE_GPU', 'field_validated': False, 'local_reproduction': reports}
    temp = ROOT / 'application/active-run.json.tmp'
    temp.write_text(json.dumps(pointer, indent=2), encoding='utf-8')
    temp.replace(ROOT / 'application/active-run.json')
    print('Verified run activated. Restart the AI worker to reload weights and metrics.')


if __name__ == '__main__':
    main()
