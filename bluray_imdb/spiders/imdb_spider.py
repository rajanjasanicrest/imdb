import json
from pathlib import Path
import scrapy

class ImdbSpider(scrapy.Spider):
    name = "blu_imdb"

    custom_settings = {
        'DUPEFILTER_CLASS': 'scrapy.dupefilters.BaseDupeFilter'
    }


    # start_urls = ['https://www.blu-ray.com/dvd/Borderlands-DVD/304180/']

    def __init__(self, chunk_path=None, chunk_index=None, output_dir=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not chunk_path:
            raise ValueError("chunk_path is required")
        self.chunk_path = Path(chunk_path)
        self.chunk_index = int(chunk_index)
        
        # new
        # self.chunk_index = 114
        # self.chunk_path = 'data/BR-chunks'
        # self.output_dir = Path(output_dir) if output_dir else Path("data/output_chunks")
        # self.logger.info(f"Spider initiated for chunk {self.chunk_index}: {self.chunk_path}")

    def start_requests(self):
        with self.chunk_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except Exception:
                    self.logger.exception("Failed to parse JSON line, skipping.")
                    continue
                blu_url = row.get("Item URL")
                if not blu_url:
                    # Yield the original row with an error so it is preserved
                    row.update({"imdb_url": None, "imdb_error": "no_blu_ray_url"})
                    yield row
                    continue
                # attach entire original row as meta so we can merge later
                yield scrapy.Request(
                    dont_filter=True, url=blu_url, callback=self.parse_blu, meta={"row_data": row}
                )
        
        # new
        # with open('UHD-pending.jsonl', 'r', encoding='utf-8') as f:
        #     count = 0
        #     for line in f:
        #         count += 1
        #         if not line.strip():
        #             continue  # skip empty lines

        #         item = json.loads(line)
        #         blu_url = item.get('Item URL')

        #         if not blu_url:
        #             # no URL — yield the item itself for further handling
                    
        #             yield item
        #             continue

        #         yield scrapy.Request(
        #             url=blu_url,
        #             callback=self.parse_blu,
        #             dont_filter=True,
        #             meta={"row_data": item, "count": count},
        #         )

    def parse_blu(self, response):
        row_data = response.meta["row_data"]
        # count = response.meta['count']
        imdb_link = response.css('a[href*="imdb.com/title/"]::attr(href)').get()
        if imdb_link:
            yield scrapy.Request(
                imdb_link,
                dont_filter=True,
                callback=self.parse_imdb,
                meta={"row_data": row_data, "imdb_link": imdb_link}
            )
        else:
            row_data['IMDB URL'] = 'None'
            print('No IMDB URL FOUND')
            # print('*****')
            # print(count)
            # print('*****')
            yield row_data


    def parse_imdb(self, response):
        row_data = response.meta["row_data"]
        imdb_link = response.meta["imdb_link"]

        imdb_id = imdb_link.split('/')[-2]

        title = response.css('h1 span::text').get()

        original_title = ''
        original_title = response.xpath(
            "//h1/following-sibling::div[contains(text(), 'Original title:')]/text()"
        ).get()

        # clean the prefix
        if original_title:
            original_title = original_title.replace("Original title:", "").strip()
        
        year = response.xpath("//li//a[contains(@href, '/releaseinfo') and not(@aria-label)]/text()").get()
        before_year = ''
        if '-' in year:
            years = year.split('-')
            year = years[1]
            before_year = years[0]

        rating = response.xpath("//a[contains(@href, '/parentalguide')]/text()").get()
        duration = response.css('ul.ipc-inline-list--show-dividers > li:last-child::text').get()
        genres = response.css('div.ipc-chip-list__scroller a span::text').getall()

        screenshots = ['https://m.media-amazon.com/images/M/MV5BMTQ5ODI3MDIzN15BMl5BanBnXkFtZTYwOTAzMDg3._V1_FMjpg_UX485_.jpg', 'https://m.media-amazon.com/images/M/MV5BMTIyNTk0MzY5NF5BMl5BanBnXkFtZTYwODkyMDg3._V1_FMjpg_UX485_.jpg']

        row_data.update({
            "IMDB URL": response.url,
            "IMDB - Title": title,
            "IMDB - Original title": original_title,
            "IMDB - Before Year": before_year,
            "IMDB - Year": year,
            "IMDB - Rating": rating,
            "IMDB - Duration": duration,
            "IMDB - Genres": ', '.join(genres),

            'screenshots':screenshots
        })

        media_url = response.urljoin('mediaindex')


        yield response.follow(
            media_url,
            callback=self.parse_screenshots,
            meta={'row_data': row_data, 'imdb_link': imdb_link, 'imdb_id':imdb_id }
        )

    def parse_screenshots(self, response):
        row_data = response.meta['row_data']
        imdb_link = response.meta['imdb_link']
        imdb_id = response.meta['imdb_id']

        # extract all image URLs starting with m.media-amazon.com
        image_urls = response.css('img::attr(src)').getall()
        image_urls = [url for url in image_urls if url.startswith("https://m.media-amazon.com/images/M/")]

        # clean URLs by removing the ._V1_... pattern before .jpg
        cleaned_urls = []
        for url in image_urls:
            parts = url.split('.jpg')
            if len(parts) > 1:
                cleaned_url = parts[0].split('._')[0] + '.jpg'
                cleaned_urls.append(cleaned_url)

        # deduplicate and limit to 15
        screenshots = list(set(cleaned_urls))[:15]

        row_data['screenshots'] = screenshots

        # After screenshots, go to fullcredits page
        full_credits_url = imdb_link + 'fullcredits'
        yield response.follow(
            full_credits_url,
            callback=self.parse_full_credits,
            meta={'row_data': row_data, 'imdb_id': imdb_id}
        )

    def parse_full_credits(self, response):
        row_data = response.meta['row_data']
        imdb_id = response.meta['imdb_id']
        # Initialize lists
        directors = []
        writers = []
        producers = []
        cast = []

        # Loop over all sections
        sections = response.css('section.ipc-page-section')
        for sec in sections:
            # Get the h3 text to identify the section
            section_name = sec.css('h3.ipc-title__text span::text').get()
            if not section_name:
                continue

            section_name = section_name.strip().lower()
            
            # Extract all names inside this section
            names = sec.css('a.name-credits--title-text-big::text').getall()

            # Clean names: remove empty strings and duplicates
            names = list({name.strip() for name in names if name.strip()})

            if 'director' == section_name:
                directors.extend(names)
            elif 'writers' in section_name:
                writers.extend(names)
            elif 'producers' in section_name:
                producers.extend(names)
            elif 'cast' in section_name:
                cast.extend(names)

        row_data.update({
            'IMDB - Director': ', '.join(directors),
            'IMDB - Writers': ', '.join(writers),
            'IMDB - Producers': ', '.join(producers),
            'IMDB - Cast': ', '.join(cast)
        })

        # Make GraphQL requests for storyline, description, and keywords
        graphql_url = 'https://caching.graphql.imdb.com/'
        
        graphql_payload = {
            "operationName": "Title_Storyline",
            "variables": {
                "locale": "en-US",
                "titleId": imdb_id
            },
            "extensions": {
                "persistedQuery": {
                    "sha256Hash": "52cfcf87aedb3000797db549273aeac204032f772b53619e5a6e50deae00584c",
                    "version": 1
                }
            }
        }

        headers = {
            'accept': 'application/graphql+json, application/json',
            'content-type': 'application/json',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        }

        yield scrapy.Request(
            url=graphql_url,
            dont_filter=True,
            method='POST',
            headers=headers,
            body=json.dumps(graphql_payload),
            callback=self.parse_api_response,
            meta={'row_data': row_data, 'imdb_id': imdb_id},
        )


    def parse_api_response(self, response):
        """Parse GraphQL API response for storyline, description, and keywords"""
        row_data = response.meta['row_data']
        imdb_id = response.meta['imdb_id']
        
        try:
            data = json.loads(response.text)
            
            if 'data' not in data or not data['data']:
                self.logger.error("No data in GraphQL response")
                yield row_data
                return
            
            title_data = data.get('data', {}).get('title', {})
            
            # Extract storyline (from summaries)
            summaries = title_data.get('summaries', {}).get('edges', [])
            if summaries:
                storyline = summaries[0].get('node', {}).get('plotText', {}).get('plaidHtml', 'N/A')
                row_data['IMDB - Storyline'] = storyline.strip() if storyline else 'N/A'
            else:
                row_data['IMDB - Storyline'] = 'N/A'

            # Extract description (from outlines)
            outlines = title_data.get('outlines', {}).get('edges', [])
            if outlines:
                description = outlines[0].get('node', {}).get('plotText', {}).get('plaidHtml', 'N/A')
                row_data['IMDB - Description'] = description.strip() if description else 'N/A'
            else:
                row_data['IMDB - Description'] = 'N/A'

            self.logger.info(f"Successfully extracted: storyline, description tags")

        except (KeyError, IndexError, json.JSONDecodeError) as e:
            self.logger.error(f"Error parsing GraphQL response: {e}")
            row_data['storyline'] = 'N/A'
            row_data['description'] = 'N/A'

        # Now fetch keywords with pagination
        graphql_url = 'https://caching.graphql.imdb.com/'
        
        graphql_payload = {
            "operationName": "TitleKeywordsPagination",
            "variables": {
                "first": 50,
                "const": imdb_id,
                "locale": "en-US"
            },
            "extensions": {
                "persistedQuery": {
                    "sha256Hash": "04628cd376a392eba1e6fc0aad7070fe78e10018dc59b159924bf0026a1450de",
                    "version": 1
                }
            }
        }

        headers = {
            'accept': 'application/graphql+json, application/json',
            'content-type': 'application/json',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        }

        yield scrapy.Request(
            url=graphql_url,
            method='POST',
            headers=headers,
            body=json.dumps(graphql_payload),
            callback=self.parse_keywords_paginated,
            meta={'row_data': row_data, 'imdb_id': imdb_id},
            dont_filter=True,
        )


    def parse_keywords_paginated(self, response):
        """Parse paginated keywords response"""
        row_data = response.meta['row_data']
        imdb_id = response.meta['imdb_id']
        all_keywords = response.meta.get('all_keywords', [])
        
        try:
            data = json.loads(response.text)
            
            if 'errors' in data:
                self.logger.error(f"API Error: {data['errors']}")
                row_data['IMDB - Tags'] = all_keywords
                yield row_data
                return
            
            keywords_data = data.get('data', {}).get('title', {}).get('keywords', {})
            edges = keywords_data.get('edges', [])
            
            # Extract keyword text
            for edge in edges:
                node = edge.get('node', {})
                text = node.get('keyword', {}).get('text', {}).get('text')
                if text:
                    all_keywords.append(text)
            
            self.logger.info(f"Extracted {len(edges)} keywords from this page. Total so far: {len(all_keywords)}")
            
            # Check if there are more pages
            page_info = keywords_data.get('pageInfo', {})
            has_next_page = page_info.get('hasNextPage', False)
            
            if has_next_page:
                after_cursor = page_info.get('endCursor')
                if after_cursor:
                    self.logger.info(f"Fetching next page with cursor: {after_cursor}")
                    
                    graphql_payload = {
                        "operationName": "TitleKeywordsPagination",
                        "variables": {
                            "first": 50,
                            "const": imdb_id,
                            "locale": "en-US",
                            "after": after_cursor
                        },
                        "extensions": {
                            "persistedQuery": {
                                "sha256Hash": "04628cd376a392eba1e6fc0aad7070fe78e10018dc59b159924bf0026a1450de",
                                "version": 1
                            }
                        }
                    }

                    headers = {
                        'accept': 'application/graphql+json, application/json',
                        'content-type': 'application/json',
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                    }

                    yield scrapy.Request(
                        url='https://caching.graphql.imdb.com/',
                        method='POST',
                        headers=headers,
                        body=json.dumps(graphql_payload),
                        callback=self.parse_keywords_paginated,
                        meta={'row_data': row_data, 'imdb_id': imdb_id, 'all_keywords': all_keywords},
                        dont_filter=True,
                    )
                    return
            
            # No more pages, finalize the item
            row_data['IMDB - Tags'] = ', '.join(all_keywords)
            self.logger.info(f"Keywords pagination complete. Total keywords: {len(all_keywords)}")
            yield row_data

        except (KeyError, IndexError, json.JSONDecodeError) as e:
            self.logger.error(f"Error parsing keywords response: {e}")
            row_data['IMDB - Tags'] = all_keywords
            yield row_data