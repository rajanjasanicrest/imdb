import pandas as pd
import os
import json

# === CONFIG ===
base_csv_path = "RAJ - VHS Scrap 09-05-2025.csv"
merged_csv_path = "output_data/VHS.csv"
output_jsonl_path = "VHS-pending.jsonl"

# You can switch between 'blu_ray_url' and 'salient_id' here
compare_using = "SALIENT ID"  # or "salient_id"

# === LOAD DATA ===
base_df = pd.read_csv(base_csv_path)
merged_df = pd.read_csv(merged_csv_path)

# === VALIDATION ===
if compare_using not in base_df.columns or compare_using not in merged_df.columns:
    raise ValueError(f"Column '{compare_using}' not found in one of the CSVs!")

# === IDENTIFY MISSING ROWS ===
merged_keys = set(merged_df[compare_using].dropna().astype(str))
missing_rows = base_df[~base_df[compare_using].astype(str).isin(merged_keys)]

print(f"Found {len(missing_rows)} missing rows based on {compare_using}")

# === SAVE AS JSONL ===
# os.makedirs(os.path.dirname(output_jsonl_path), exist_ok=True)
with open(output_jsonl_path, "w", encoding="utf-8") as f:
    for _, row in missing_rows.iterrows():
        f.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")

print(f"✅ Missing rows saved to {output_jsonl_path}")
