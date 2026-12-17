"""Read-only inventory of original local research directory. Does not deserialize models."""
import argparse, json, hashlib
from pathlib import Path
ap=argparse.ArgumentParser(); ap.add_argument('research_root',type=Path); a=ap.parse_args()
root=a.research_root; reg=root/'RESULTS/ml_model_registry.json'
needed=[reg,root/'RESULTS/final_ml_feature_configuration.json',root/'RESULTS/ml_test_predictions.parquet',root/'PROCESSED_DATASETS/final_ml_test.parquet']
if reg.is_file():
    obj=json.loads(reg.read_text(encoding='utf-8-sig')); name='C_upstream_schedule__Random_Forest'; spec=obj['models'][name]; needed.append(root/spec['model_file']); print('Frozen specification:',json.dumps(spec,indent=2)); print('Selected model:',obj.get('best_validation_model'))
else: print('Registry missing: model path and exact threshold cannot be authenticated.')
missing=[]
for f in needed:
    if f.is_file():
        with f.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
        print('PRESENT',f,digest)
    else: print('MISSING',f); missing.append(f)
raise SystemExit(1 if missing else 0)
