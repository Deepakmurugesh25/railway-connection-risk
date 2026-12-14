"""Download public source data into the original paths, verifying recorded hashes."""
import hashlib,json,urllib.request,shutil,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parent
m=json.loads((ROOT/'dataset_manifest.json').read_text())
parser=argparse.ArgumentParser(description='Download and verify the source files for one month')
parser.add_argument('--month', choices=['2025-01','2025-02'],required=True)
args=parser.parse_args()
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
for a in m['files']:
    if a['month'] != args.month: continue
    p=ROOT/a['path']; p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        if digest(p)!=a['sha256']: raise SystemExit(f'Existing file differs: {p}; not overwritten')
        print('VERIFIED',p); continue
    url=f"{m['source']}/resolve/main/monthly_processed_data_{a['kind']}/data-{a['month']}.parquet"
    tmp=p.with_suffix('.part')
    try:
        with urllib.request.urlopen(url,timeout=120) as r,tmp.open('wb') as w: shutil.copyfileobj(r,w)
        if digest(tmp)!=a['sha256']: raise ValueError(f'Published bytes differ: {p}; investigate source revision')
        tmp.replace(p); print('VERIFIED',p)
    finally:
        if tmp.exists(): tmp.unlink()
