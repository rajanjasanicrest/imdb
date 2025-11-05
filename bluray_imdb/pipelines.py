# Define your item pipelines here
#
# Don't forget to add your pipeline to the ITEM_PIPELINES setting
# See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html


# useful for handling different item types with a single interface
from itemadapter import ItemAdapter
import pandas as pd
from pathlib import Path
import uuid
from urllib.parse import urlparse

import time
import os
import io
import boto3
import logging
from scrapy import Request
from scrapy.pipelines.images import ImagesPipeline
from scrapy.exceptions import DropItem
from botocore.exceptions import BotoCoreError, NoCredentialsError, ClientError
from scrapy.pipelines.media import MediaPipeline

from dotenv import load_dotenv
load_dotenv()

logger = logging.getLogger(__name__)

class BlurayImdbPipeline:
    def process_item(self, item, spider):
        return item


class ExcelMergePipeline:
    def open_spider(self, spider):
        self.records = []

    def process_item(self, item, spider):
        self.records.append(item)
        return item

    def close_spider(self, spider):
        df = pd.DataFrame(self.records)
        output_path = Path("data/output.xlsx")
        df.to_excel(output_path, index=False)
        spider.logger.info(f"✅ Updated Excel written to {output_path}")

# blu_imdb_scraper/pipelines.py

import csv
from pathlib import Path

class ChunkCSVPipeline:
    def __init__(self, output_dir=Path("data/BR-chunks")):
        self.output_dir = output_dir
        self.output_dir.mkdir(exist_ok=True)
        self.items = []

    def process_item(self, item, spider):
        self.items.append(item)
        return item

    def close_spider(self, spider):
        if not self.items:
            return
        chunk_index = getattr(spider, "chunk_index", 0)
        chunk_file = self.output_dir / f"chunk_{chunk_index}.csv"
        write_header = not chunk_file.exists()

        with open(chunk_file, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=self.items[0].keys())
            if write_header:
                writer.writeheader()
            writer.writerows(self.items)

        spider.logger.info(f"Wrote {len(self.items)} items to {chunk_file}")
        self.items.clear()



class ScreenshotsToS3Pipeline(ImagesPipeline):
    s3_client = boto3.client('s3', region_name='us-east-2')
    bucket_name = os.getenv('AWS_BUCKET_NAME')

    def get_media_requests(self, item, info):
        screenshots = item.get('screenshots', [])
        if not screenshots:
            return

        imdb_id = item['IMDB URL'].split('/')[-2]
        for idx, url in enumerate(screenshots):
            path = urlparse(url).path
            ext = path.split('.')[-1] if '.' in path else 'jpg'
            filename = f"imdb/{imdb_id}_screenshot_{idx}.{ext}"

            # Check if already in S3
            try:
                self.s3_client.head_object(Bucket=self.bucket_name, Key=filename)
                logger.info(f"File already exists in S3: {filename}")
                # assign URL directly
                item.setdefault("screenshots_s3_urls", []).append(
                    f"https://{self.bucket_name}.s3.amazonaws.com/{filename}"
                )
            except ClientError as e:
                if e.response['Error']['Code'] == '404':
                    yield Request(
                        url,
                        meta={"filename": filename}
                    )
                else:
                    raise

    def file_path(self, request, response=None, info=None, *, item=None):
        return request.meta.get("filename")

    def store_file(self, path, buf, info, meta=None, headers=None):
        # Upload buffer directly to S3
        retries = 3
        for attempt in range(1, retries + 1):
            try:
                self.s3_client.upload_fileobj(
                    buf,
                    self.bucket_name,
                    path,
                    ExtraArgs={"ACL": "public-read"}
                )
                return path
            except (BotoCoreError, ClientError) as e:
                logger.warning(f"S3 upload failed (attempt {attempt}) for file: {path}. Error: {e}")
                time.sleep(2 ** attempt)

        raise DropItem(f"Failed to upload image to S3 after {retries} attempts: {path}")

    def item_completed(self, results, item, info):
        # Append uploaded S3 URLs
        uploaded_urls = []
        for success, result in results:
            if success:
                path = result["path"]
                uploaded_urls.append(f"https://{self.bucket_name}.s3.amazonaws.com/{path}")
        item["screenshots_s3_urls"] = uploaded_urls + item.get("screenshots_s3_urls", [])
        item.pop('screenshots', None)
        screenshots = item.pop("screenshots_s3_urls", None)
        item['Screen Shots'] = ', '.join(screenshots)
        return item

