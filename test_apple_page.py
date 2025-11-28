#!/usr/bin/env python3
from xkom import parse_product_page, build_session

url = 'https://www.x-kom.pl/p/1362350-smartfon-telefon-apple-iphone-air-512gb-jasne-zloto.html'

s = build_session()
print('Fetching', url)
r = s.get(url, timeout=30)
r.raise_for_status()

data = parse_product_page(r.text, url)
print('Parsed result:')
print('  name:', data.get('name'))
print('  price:', data.get('price'))
print('  price_before:', data.get('price_before'))
print('  discount_pct:', data.get('discount_pct'))
print('  raw_price_texts (sample):', data.get('raw_price_texts')[:10])
print('  raw_price_before_texts (sample):', data.get('raw_price_before_texts')[:10])
