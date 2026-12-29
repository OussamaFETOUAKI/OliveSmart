"""Collect the two specified weather sources independently of GPU training."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from multisource_data import prepare

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, default=Path('data/multisource'))
    a = p.parse_args()
    print(prepare(a.output))
