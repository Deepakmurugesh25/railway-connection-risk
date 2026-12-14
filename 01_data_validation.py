
from pathlib import Path
import pyarrow.parquet as pq

print("RAILWAY DATASET VALIDATION")
print("=" * 60)

files = sorted(Path("DATASETS").rglob("*.parquet"))

print("Dataset files found:", len(files))

for file in files:
    print("\nDataset:", file.parent.name)
    print("Filename:", file.name)

    data = pq.ParquetFile(file)

    print("Total rows:", data.metadata.num_rows)
    print("Total columns:", len(data.schema_arrow.names))

    print("\nCOLUMN NAMES:")

    for column in data.schema_arrow.names:
        print(column)

    print("\nFIRST 5 RECORDS:")
    sample = next(data.iter_batches(batch_size=5))
    print(sample.to_pandas().to_string())

    print("=" * 60)

print("DATASET VALIDATION COMPLETED")
