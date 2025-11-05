import pandas as pd
from pathlib import Path

out_dir = Path("data/output_chunks")
files = sorted(out_dir.glob("output_chunk_*.parquet"))
dfs = [pd.read_parquet(f) for f in files]
big = pd.concat(dfs, ignore_index=True)
big.to_parquet("data/all_results.parquet", index=False)
# If you desperately need Excel (large Excel might be slow):
big.to_excel("data/all_results.xlsx", index=False)
