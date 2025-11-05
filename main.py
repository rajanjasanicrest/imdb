# main.py
import os
import json
import math
import pandas as pd
from pathlib import Path
from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

from bluray_imdb.spiders.imdb_spider import ImdbSpider
# Adjust these
# INPUT_CSV = Path("data/RAJ - Blu-ray Scrap 09-05-2025.csv")
INPUT_CSV = Path("RAJ - Blu-ray Scrap 09-05-2025.csv")
CHUNK_SIZE = 2000 # tune (1k-5k recommended)
TEMP_DIR = Path("data/BR-input-chunks")
OUTPUT_DIR = Path("data/BR-chunks")
TEMP_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# spider module path
SPIDER_PATH = "bluray_imdb.spiders.imdb_spider.ImdbSpider"

def csv_to_chunks(input_csv: Path, chunk_size: int):
    """Write CSV chunks to JSONL files for streaming into Scrapy."""
    reader = pd.read_csv(input_csv, chunksize=chunk_size, dtype=str)  # read all as str to avoid dtype surprises
    for i, chunk in enumerate(reader):
        chunk_index = i + 1
        chunk_file = TEMP_DIR / f"chunk_{chunk_index:04d}.jsonl"
        if chunk_file.exists():
            print(f"Chunk {chunk_index} already exists — skipping writing.")
            continue
        # Fill NaNs as None for JSON clarity
        chunk = chunk.where(pd.notna(chunk), None)
        with open(chunk_file, "w", encoding="utf-8") as fh:
            for record in chunk.to_dict(orient="records"):
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"Wrote chunk file: {chunk_file}")
        yield chunk_index, chunk_file

def processed_chunks():
    """Return set of chunk indices already processed (based on output files)."""
    processed = set()
    for p in OUTPUT_DIR.glob("output_chunk_*.csv"):
        stem = p.stem  # output_chunk_0001
        try:
            idx = int(stem.split("_")[-1])
            processed.add(idx)
        except Exception:
            continue
    return processed

def run():
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"Input CSV not found: {INPUT_CSV}. Convert your Excel to CSV first.")
    processed = processed_chunks()
    print(f"Already processed chunks: {sorted(list(processed))}")   

    chunk_generator = csv_to_chunks(INPUT_CSV, CHUNK_SIZE)

    for chunk_index, chunk_file in chunk_generator:
        process = CrawlerProcess(get_project_settings())  # uses settings.py in package
        if chunk_index in processed:
            print(f"Chunk {chunk_index} already processed — skipping.")
            continue
        print(f"Scheduling chunk {chunk_index} -> {chunk_file}")
        process.crawl(ImdbSpider, chunk_path=str(chunk_file), chunk_index=chunk_index,
                      output_dir=str(OUTPUT_DIR))
        # run the crawl synchronously per chunk (keeps memory & checkpoints clean)
        process.start()  # will stop reactor after crawl finishes
        # After the first start(), subsequent crawls must create a new CrawlerProcess in some environments.
        process = CrawlerProcess(get_project_settings())  # uses settings.py in package
        # To be safe, recreate process for next chunk:
        # process = CrawlerProcess()

if __name__ == "__main__":
    run()
