import pandas as pd

df = pd.read_parquet("data/output_chunks/output_chunk_0001.parquet", engine='pyarrow')  # or engine='fastparquet'
df.to_csv("output_file.csv", index=False)
