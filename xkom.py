#!/usr/bin/env python3
"""
Scraper for x-kom promotions page.

Usage:
  python xkom.py --url URL --output results.json

The script collects product name, url, current price, original price (if available),
rating (value and count) and computes percent discount, then sorts descending by percent.

Notes:
- If x-kom renders content with JavaScript, this script may miss items. In that case consider
  using Selenium with a real browser.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import time
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup


USER_AGENT = (
	"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
	"Chrome/120.0.0.0 Safari/537.36"
)


def build_session() -> requests.Session:
	s = requests.Session()
	s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "pl-PL,pl;q=0.9"})
	return s


def parse_price(text: str) -> Optional[float]:
	if not text:
		return None
	# Normalize common Polish price formats like "1 234,56 zł" or "1 234 zł"
	text = text.strip()
	# Remove currency symbols and non-digit/comma/dot characters (keep space for now)
	cleaned = re.sub(r"[^0-9,\. ]+", "", text)
	if not cleaned:
		return None
	# Replace non-breaking space and regular spaces with nothing
	cleaned = cleaned.replace('\xa0', '')
	cleaned = cleaned.replace(' ', '')
	# If comma present and dot not, replace comma with dot (Polish format uses comma as decimal separator)
	if ',' in cleaned and '.' not in cleaned:
		cleaned = cleaned.replace(',', '.')
	elif ',' in cleaned and '.' in cleaned:
		# Edge case: both present, comma likely decimal separator (rightmost)
		last_comma = cleaned.rfind(',')
		last_dot = cleaned.rfind('.')
		if last_comma > last_dot:
			cleaned = cleaned.replace('.', '').replace(',', '.')
	try:
		return float(cleaned)
	except Exception:
		return None


def extract_links_from_promotions(html: str, base: str) -> List[str]:
	soup = BeautifulSoup(html, 'lxml')
	anchors = soup.find_all('a', href=True)
	links = set()
	for a in anchors:
		href = a['href']
		# common product path on x-kom contains '/p/' or '/product/' or '/produkt'
		if '/p/' in href or '/product/' in href or '/produkt' in href:
			if href.startswith('http'):
				links.add(href)
			else:
				links.add(requests.compat.urljoin(base, href))
	return list(links)


def extract_from_jsonld(soup: BeautifulSoup) -> Dict:
	out: Dict = {}
	scripts = soup.find_all('script', type='application/ld+json')
	for s in scripts:
		try:
			data = json.loads(s.string or '')
		except Exception:
			continue
		if isinstance(data, list):
			items = data
		else:
			items = [data]
		for item in items:
			if not isinstance(item, dict):
				continue
			# Name
			if 'name' in item and 'name' not in out:
				out['name'] = item.get('name')
			# Offers -> price
			offers = item.get('offers')
			if offers:
				if isinstance(offers, list):
					offers = offers[0]
				price = offers.get('price') or offers.get('priceSpecification', {}).get('price')
				if price is not None:
					try:
						out['price'] = float(price)
					except Exception:
						out['price'] = parse_price(str(price))
			# Aggregate rating
			agg = item.get('aggregateRating')
			if agg:
				out['ratingValue'] = float(agg.get('ratingValue')) if agg.get('ratingValue') else None
				out['reviewCount'] = int(agg.get('reviewCount')) if agg.get('reviewCount') else None
	return out


def parse_product_page(html: str, url: str) -> Dict:
	soup = BeautifulSoup(html, 'lxml')
	data: Dict = {'url': url}

	# Try JSON-LD first
	jsonld = extract_from_jsonld(soup)
	data.update(jsonld)

	# Name fallback
	if 'name' not in data or not data['name']:
		h1 = soup.find('h1')
		data['name'] = h1.get_text(strip=True) if h1 else None

	# Price detection fallbacks
	# collect raw price texts and numeric candidates for diagnostics
	data['raw_price_texts'] = []
	data['raw_price_before_texts'] = []
	if 'price' not in data or data['price'] is None:
		price_candidates = []
		# find likely price elements by class names and common tags
		class_patterns = ['price', 'product-price', 'price__value', 'cena', 'product__price', 'amount']
		for cls in class_patterns:
			elems = soup.find_all(class_=re.compile(cls, re.I))
			for e in elems:
				txt = e.get_text(' ', strip=True)
				if txt:
					data['raw_price_texts'].append(txt)
					p = parse_price(txt)
					if p is not None:
						price_candidates.append((p, txt))
		# also consider strong/span/p tags that contain prices
		# First pass: only consider texts that explicitly mention currency (zł)
		for tag in ['strong', 'span', 'p']:
			for e in soup.find_all(tag):
				# Skip if element is part of title/description/specs (avoid parsing '512 GB' etc.)
				if e.find_parent(['h1', 'h2', 'h3', 'h4', 'a', 'ul', 'li']):
					continue
				txt = e.get_text(' ', strip=True)
				if txt and ('zł' in txt or 'zl' in txt):
					# avoid duplicating
					if txt not in data['raw_price_texts']:
						data['raw_price_texts'].append(txt)
					p = parse_price(txt)
					if p is not None:
						price_candidates.append((p, txt))

		# Second pass (fallback): only consider numeric-only strings (no letters)
		# This avoids capturing things like '512 GB' or '3. generacji' as prices.
		if not price_candidates:
			for tag in ['strong', 'span', 'p']:
				for e in soup.find_all(tag):
					# Skip if element is part of title/description/specs
					if e.find_parent(['h1', 'h2', 'h3', 'h4', 'a', 'ul', 'li']):
						continue
					txt = e.get_text(' ', strip=True)
					if not txt:
						continue
					# require at least one digit and no alphabetic letters (including Polish letters)
					if re.search(r'\d', txt) and not re.search(r'[A-Za-zĄąĆćĘęŁłŃńÓóŚśŻżŹź]', txt):
						if txt not in data['raw_price_texts']:
							data['raw_price_texts'].append(txt)
						p = parse_price(txt)
						if p is not None:
							price_candidates.append((p, txt))
		# prefer smallest candidate as current price (sale price usually smaller)
		if price_candidates:
			price_candidates.sort(key=lambda x: x[0])
			data['price'] = price_candidates[0][0]
			data['raw_price_text'] = price_candidates[0][1]

	# Old price (price before promotion) detection: often shown as crossed price
	old_price = None
	# common markup: <del>, <s> or classes with 'old'/'previous'/'crossed'
	old_tags = soup.find_all(['del', 's'])
	for t in old_tags:
		txt = t.get_text(' ', strip=True)
		if txt:
			data['raw_price_before_texts'].append(txt)
			p = parse_price(txt)
			if p:
				old_price = p
				break
	if not old_price:
		old_elems = soup.find_all(class_=re.compile('old|previous|crossed|previous-price|price-old', re.I))
		for e in old_elems:
			txt = e.get_text(' ', strip=True)
			if txt:
				data['raw_price_before_texts'].append(txt)
				p = parse_price(txt)
				if p:
					old_price = p
					break
	# As a last resort, if we have multiple numeric price candidates, take the largest as price_before
	if not old_price and 'raw_price_texts' in data and data['raw_price_texts']:
		numeric_vals = [parse_price(t) for t in data['raw_price_texts']]
		numeric_vals = [v for v in numeric_vals if v is not None]
		if numeric_vals:
			# assume the largest is the original price
			old_price = max(numeric_vals)
			# store the raw text approximate
			data['raw_price_before_texts'].append('inferred_from_page')

	data['price_before'] = old_price

	# If price_before is present but smaller than price, discard it (likely parsing error)
	if data.get('price_before') and data.get('price'):
		try:
			if float(data['price_before']) <= float(data['price']):
				# keep raw info but null the price_before to avoid wrong discounts
				data['price_before_invalid'] = True
				data['price_before'] = None
		except Exception:
			pass

	# Rating fallbacks
	if 'ratingValue' not in data:
		# search for meta itemprop
		meta = soup.find(attrs={'itemprop': 'ratingValue'})
		if meta and meta.get('content'):
			try:
				data['ratingValue'] = float(meta['content'])
			except Exception:
				data['ratingValue'] = None
	if 'reviewCount' not in data:
		meta = soup.find(attrs={'itemprop': 'reviewCount'})
		if meta and meta.get('content'):
			try:
				data['reviewCount'] = int(meta['content'])
			except Exception:
				data['reviewCount'] = None

	# If we have both price and price_before, compute discount (only if before>now)
	data['price'] = data.get('price')
	data['price_before'] = data.get('price_before')
	if data.get('price_before') and data.get('price'):
		try:
			before = float(data['price_before'])
			now = float(data['price'])
			if before > now > 0:
				data['discount_pct'] = round((before - now) / before * 100.0, 2)
			else:
				data['discount_pct'] = None
		except Exception:
			data['discount_pct'] = None
	else:
		data['discount_pct'] = None

	return data


def scrape_promotions(url: str, session: requests.Session, delay: float = 0.6, max_products: Optional[int] = None) -> List[Dict]:
	print(f'Fetching promotions page: {url}')
	r = session.get(url, timeout=30)
	r.raise_for_status()
	links = extract_links_from_promotions(r.text, url)
	print(f'Found {len(links)} potential product links')
	if max_products:
		links = links[:max_products]

	results = []
	for i, link in enumerate(links, start=1):
		try:
			print(f'[{i}/{len(links)}] Fetching {link}')
			pr = session.get(link, timeout=30)
			pr.raise_for_status()
			product = parse_product_page(pr.text, link)
			results.append(product)
		except Exception as e:
			print(f'  Error fetching {link}: {e}', file=sys.stderr)
		time.sleep(delay)

	# Filter entries that have at least name and current price
	filtered = [r for r in results if r.get('name') and r.get('price') is not None]
	# sort by discount percent (highest first), place None at the end
	filtered.sort(key=lambda x: (-(x['discount_pct'] or -9999) if x.get('discount_pct') is not None else math.inf))
	return filtered


def save_results(results: List[Dict], output: str):
	# JSON
	with open(output, 'w', encoding='utf-8') as f:
		json.dump(results, f, ensure_ascii=False, indent=2)
	# CSV
	csv_file = output.rsplit('.', 1)[0] + '.csv'
	keys = ['name', 'url', 'price', 'price_before', 'discount_pct', 'ratingValue', 'reviewCount']
	with open(csv_file, 'w', encoding='utf-8', newline='') as f:
		w = csv.writer(f)
		w.writerow(keys)
		for r in results:
			w.writerow([r.get(k) for k in keys])
	print(f'Saved JSON to {output} and CSV to {csv_file}')


def main():
	parser = argparse.ArgumentParser(description='Scrape x-kom promotions')
	parser.add_argument('--url', required=True, help='Promotions page URL')
	parser.add_argument('--output', default='xkom_results.json', help='Output JSON file')
	parser.add_argument('--delay', type=float, default=0.6, help='Delay between product requests (s)')
	parser.add_argument('--max', type=int, default=None, help='Maximum number of products to fetch')
	args = parser.parse_args()

	session = build_session()
	results = scrape_promotions(args.url, session, delay=args.delay, max_products=args.max)
	save_results(results, args.output)


if __name__ == '__main__':
	main()

