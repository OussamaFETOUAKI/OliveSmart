"""Run a new benchmark without overwriting the archived experiments."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from public_data import proxy_config
from pipeline import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--horizons', nargs='+', type=int, choices=[3, 7, 14], default=[3, 7, 14])
    parser.add_argument('--data', type=Path, default=ROOT / 'data/observations_public_proxy.csv')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    output = args.output or ROOT / 'results' / ('new_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S'))
    if output.exists():
        raise FileExistsError('Choose a new output directory; archived experiments must remain unchanged.')
    for horizon in dict.fromkeys(args.horizons):
        cfg = proxy_config(args.data.resolve(), output / f'horizon_{horizon}j', horizon=horizon)
        run(cfg)
    print('Completed:', output)


if __name__ == '__main__':
    main()
