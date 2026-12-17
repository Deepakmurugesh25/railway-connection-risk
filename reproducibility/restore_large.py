"""Restore only the manifest-approved eleven large files. Never overwrite local inputs."""
import argparse
import csv
import hashlib
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PIN = 'bd20bf5f86ac61aff53190cd2af5cdc6f22b26c3f6838b5edf5bcd05e5ed707c'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def restore(path):
    if digest(path) != PIN:
        raise ValueError('Large data supplement checksum mismatch')
    with (ROOT / 'data/metadata/datasets.csv').open(encoding='utf-8', newline='') as fp:
        rows = [r for r in csv.DictReader(fp) if r['redistribution'].startswith('large data supplement')]
    if len(rows) != 11:
        raise ValueError('Unexpected number of large files')
    with zipfile.ZipFile(path) as archive:
        for r in rows:
            rel = r['logical_path']
            dest = (ROOT / rel).resolve()
            if ROOT not in dest.parents or '.git' in dest.parts or dest.suffix != '.parquet':
                raise ValueError('Unexpected path')
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(rel) as source, dest.open('xb') as out:
                    shutil.copyfileobj(source, out, length=1024**2)
            if dest.stat().st_size != int(r['bytes']) or digest(dest) != r['sha256']:
                raise ValueError(f'File mismatch. No overwrite attempted for {rel}')
            print('Verified', rel)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    restore(parser.parse_args().archive)

