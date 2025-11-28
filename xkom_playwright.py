#!/usr/bin/env python3
"""
Playwright-based scraper for x-kom promotions.

Usage:
  python xkom_playwright.py --url URL --output results.json --max 20

This script launches Playwright Chromium, renders pages, scrolls to load items,
collects product links and visits product pages to extract price before/after,
ratings, and computes discount percentage. It reuses parsing/saving functions
from `xkom.py`.
"""
from __future__ import annotations

import argparse
import time
from typing import List

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
import re
import requests
import time
import json
import csv
from pathlib import Path

# reuse parsers from xkom.py
from xkom import parse_product_page, save_results, extract_links_from_promotions, parse_price


def scroll_to_load(page, timeout: float = 20.0, pause: float = 1.0):
    start = time.time()
    prev_height = None
    while True:
        page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
        time.sleep(pause)
        new_height = page.evaluate('document.body.scrollHeight')
        if new_height == prev_height:
            if time.time() - start > timeout:
                break
        prev_height = new_height
        if time.time() - start > timeout:
            break


def extract_links_from_rendered(html: str, base: str) -> List[str]:
    # reuse logic from xkom.extract_links_from_promotions for compatibility
    return extract_links_from_promotions(html, base)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', required=True)
    parser.add_argument('--output', default='xkom_results_playwright.json')
    parser.add_argument('--max', type=int, default=None)
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--cards-only', action='store_true', default=True, help='Extract data from product tiles without visiting product pages')
    parser.add_argument('--delay', type=float, default=0.8)
    parser.add_argument('--fast', action='store_true', help='Use faster loading (domcontentloaded) and shorter scroll timeout')
    parser.add_argument('--stream', action='store_true', help='Write results incrementally to JSONL and CSV')
    parser.add_argument('--paginate', action='store_true', help='Follow pagination using &strona=N until no more products or max-pages reached')
    parser.add_argument('--max-pages', type=int, default=50, help='Maximum number of pages to fetch when using --paginate (default 50)')
    args = parser.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless)
        try:
            context = browser.new_context(locale='pl-PL')
            page = context.new_page()
            print('Loading promotions page...')
            wait = 'networkidle'
            scroll_timeout = 25.0
            if args.fast:
                wait = 'domcontentloaded'
                scroll_timeout = 8.0
            page.goto(args.url, wait_until=wait, timeout=60000)
            scroll_to_load(page, timeout=scroll_timeout, pause=1.0)
            html = page.content()
            # Prefer extracting data from product tiles on the promotions page (faster).
            results = []
            out_path = Path(args.output)
            jsonl_path = out_path.with_suffix('.jsonl')
            csv_path = out_path.with_suffix('.csv')
            if args.stream:
                # prepare CSV header
                csv_file = open(csv_path, 'w', encoding='utf-8', newline='')
                csv_writer = csv.writer(csv_file)
                keys = ['name', 'url', 'price', 'price_before', 'discount_pct', 'ratingValue', 'reviewCount']
                csv_writer.writerow(keys)
            else:
                csv_file = None
                csv_writer = None
            soup = BeautifulSoup(html, 'lxml')
            seen = set()

            def build_page_url(base_url: str, page_num: int) -> str:
                from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
                p = urlparse(base_url)
                qs = parse_qs(p.query)
                qs['strona'] = [str(page_num)]
                new_q = urlencode(qs, doseq=True)
                return urlunparse((p.scheme, p.netloc, p.path, p.params, new_q, p.fragment))

            def process_anchors(anchors, base_url):
                new_count = 0
                for a in anchors:
                    href = a['href']
                    if not href.startswith('http'):
                        href = requests.compat.urljoin(base_url, href)
                    if href in seen:
                        continue
                    seen.add(href)
                    new_count += 1
                    container = a.find_parent(['article', 'li', 'div']) or a
                    name = a.get_text(' ', strip=True) or None
                    if not name:
                        for h in ('h1', 'h2', 'h3', 'h4'):
                            hh = container.find(h)
                            if hh and hh.get_text(strip=True):
                                name = hh.get_text(strip=True)
                                break

                    price = None
                    price_before = None
                    
                    # Strategy: 
                    # 1. Look for <del> tag (old price)
                    # 2. Collect ALL prices from ALL elements containing 'zł' in container
                    # 3. Sort descending: highest=old price, lowest=current price
                    
                    # Check for <del> tag first (old/strikethrough price)
                    for del_e in container.find_all('del'):
                        txt = del_e.get_text(' ', strip=True)
                        p = parse_price(txt)
                        if p is not None and 5.0 <= p <= 1_000_000.0:
                            price_before = p
                            break
                    
                    # Collect ALL prices from ALL elements with 'zł'
                    all_prices = []
                    for elem in container.find_all(['span', 'div']):
                        # Skip any element that is part of the product anchor (title/description)
                        # to avoid parsing numbers from the title or specs as prices.
                        if a in list(elem.parents):
                            continue
                        elem_text = elem.get_text(strip=True)
                        if 'zł' in elem_text.lower() and len(elem_text) < 100 and not any(c in elem_text for c in '()[]'):
                            for string in elem.stripped_strings:
                                if len(string) < 50 and not any(c in string for c in '()[]'):
                                    p = parse_price(string)
                                    if p is not None and 5.0 <= p <= 1_000_000.0 and p not in all_prices:
                                        all_prices.append(p)
                    
                    # Sort prices descending: highest (old price) to lowest (current price)
                    if all_prices:
                        all_prices.sort(reverse=True)
                        
                        if len(all_prices) >= 2:
                            # Multiple prices: highest=old, lowest=current
                            if price_before is None:
                                price_before = all_prices[0]
                            price = all_prices[-1]
                        else:
                            # Single price: assume it's current
                            price = all_prices[0]

                    ratingValue = None
                    reviewCount = None
                    whole_text = ' '.join(container.stripped_strings)
                    m_rev = re.search(r"\((\d+[\s,]*)\s*opini", whole_text, re.I)
                    if m_rev:
                        try:
                            reviewCount = int(m_rev.group(1).replace(' ', '').replace(',', ''))
                        except Exception:
                            reviewCount = None
                    m_rat = re.search(r"([0-9]+\.?[0-9]*)\s*(/5|gwiazd|★)?", whole_text)
                    if m_rat:
                        try:
                            val = float(m_rat.group(1))
                            if 0 < val <= 5:
                                ratingValue = val
                        except Exception:
                            ratingValue = None

                    if reviewCount and ratingValue is None:
                        full_stars = 0
                        half_stars = 0
                        for img in container.find_all('img'):
                            alt = (img.get('alt') or '').strip()
                            src = (img.get('src') or '').lower()
                            if '★' in alt or ('star' in src and 'half' not in src):
                                full_stars += 1
                            if '✭' in alt or 'half' in src or 'star-half' in src:
                                half_stars += 1
                        if full_stars or half_stars:
                            ratingValue = full_stars + 0.5 * half_stars
                            if ratingValue > 5:
                                ratingValue = 5.0

                    product = {
                        'url': href,
                        'name': name,
                        'price': price,
                        'price_before': price_before,
                        'ratingValue': ratingValue,
                        'reviewCount': reviewCount,
                    }
                    try:
                        if product.get('price_before') and product.get('price') and product['price_before'] > product['price']:
                            product['discount_pct'] = round((product['price_before'] - product['price']) / product['price_before'] * 100.0, 2)
                        else:
                            product['discount_pct'] = None
                    except Exception:
                        product['discount_pct'] = None

                    results.append(product)
                    if args.stream:
                        with open(jsonl_path, 'a', encoding='utf-8') as jf:
                            jf.write(json.dumps(product, ensure_ascii=False) + '\n')
                        if csv_writer:
                            csv_writer.writerow([product.get(k) for k in ['name','url','price','price_before','discount_pct','ratingValue','reviewCount']])
                    if args.max and len(results) >= args.max:
                        return new_count, True
                return new_count, False

            # process first page
            anchors = [a for a in soup.find_all('a', href=True) if '/p/' in a['href']]
            print(f'Found {len(anchors)} product anchors on page 1')
            new_found, reached_limit = process_anchors(anchors, args.url)
            page_num = 1
            # paginate if requested
            while args.paginate and page_num < args.max_pages and not (args.max and len(results) >= args.max):
                page_num += 1
                next_url = build_page_url(args.url, page_num)
                print(f'Loading page {page_num}: {next_url}')
                page.goto(next_url, wait_until=wait, timeout=60000)
                scroll_to_load(page, timeout=scroll_timeout, pause=1.0)
                page_html = page.content()
                soup_page = BeautifulSoup(page_html, 'lxml')
                anchors = [a for a in soup_page.find_all('a', href=True) if '/p/' in a['href']]
                new_found, reached_limit = process_anchors(anchors, next_url)
                if reached_limit:
                    break
                if new_found == 0:
                    print('No new products on page, stopping pagination')
                    break
                time.sleep(max(0.2, args.delay))

            # If streaming, also finalize JSON file from JSONL
            if args.stream:
                if csv_file:
                    csv_file.close()
                # convert jsonl -> json
                objs = []
                with open(jsonl_path, 'r', encoding='utf-8') as jf:
                    for line in jf:
                        try:
                            objs.append(json.loads(line))
                        except Exception:
                            continue
                with open(out_path, 'w', encoding='utf-8') as f:
                    json.dump(objs, f, ensure_ascii=False, indent=2)
                print(f'Streamed results to {jsonl_path} and final JSON to {out_path}')
            else:
                # If user wanted full page visits, optional; default is cards-only for speed
                save_results(results, args.output)
        finally:
            browser.close()


if __name__ == '__main__':
    main()
