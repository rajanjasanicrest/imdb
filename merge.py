import os
import pandas as pd

input_folder = "data/VHS_chunks"
output_folder = "output_data"
output_file = os.path.join(output_folder, "VHS.csv")

# Collect all CSV file paths
csv_files = [os.path.join(input_folder, f) for f in os.listdir(input_folder) if f.endswith(".csv")]

# Merge all CSVs
df_list = []
for file in csv_files:
    try:
        df = pd.read_csv(file)
        df_list.append(df)
    except Exception as e:
        print(f"Error reading {file}: {e}")

# Concatenate and write to output
merged_df = pd.concat(df_list, ignore_index=True)
merged_df.to_csv(output_file, index=False)

print(f"Merged {len(csv_files)} CSV files into {output_file}")
