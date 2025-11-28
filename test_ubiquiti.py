#!/usr/bin/env python3
"""
Test case: Ubiquiti UniFi Gateway Lite
Expected: price=379.99, price_before=399.00
"""

from bs4 import BeautifulSoup
from xkom import parse_price

html = '''
<div class="soasbf-20 hYLDYF">
    <div class="soasbf-14 iqnfLO">
        <div class="soasbf-13 klMjDZ">
            <div class="soasbf-11 dlDvtr">
                <div class="sc-132mw3r-1 cyrgkb">
                    <div class="sc-132mw3r-3 iefusD">
                        <span class="sc-132mw3r-2 gppGzS sc-132mw3r-0 kqOoTv">399,00 zł</span>
                        <span class="sc-132mw3r-4 fVDxfr">  - najniższa cena</span>
                    </div>
                    <span class="sc-132mw3r-5 jCSbqR sc-132mw3r-0 kqOoTv">379,99 zł</span>
                </div>
            </div>
        </div>
    </div>
</div>
'''

soup = BeautifulSoup(html, 'lxml')
container = soup.find('div', class_='soasbf-20')

price = None
price_before = None

# Check for <del> tag first (old/strikethrough price)
for del_e in container.find_all('del'):
    txt = del_e.get_text(' ', strip=True)
    p = parse_price(txt)
    if p is not None and 5.0 <= p <= 1_000_000.0:
        price_before = p
        break

# Find all price containers with 'zł' and collect ALL prices from entire tile
all_prices = []
for elem in container.find_all(['span', 'div']):
    elem_text = elem.get_text(strip=True)
    if 'zł' in elem_text.lower() and len(elem_text) < 100 and not any(c in elem_text for c in '()[]'):
        for string in elem.stripped_strings:
            if len(string) < 50 and not any(c in string for c in '()[]'):
                p = parse_price(string)
                if p is not None and 5.0 <= p <= 1_000_000.0 and p not in all_prices:
                    all_prices.append(p)

# Sort prices in descending order: old price > new price
all_prices.sort(reverse=True)
print(f"Found {len(all_prices)} unique prices: {all_prices}")

if all_prices:
    # Most recent price (newer display) is typically last in DOM or smallest value
    # Old price (strike-through) is typically larger
    # Since we can have 1 or 2 prices, use heuristic:
    # If 2+ prices: largest = old, smallest = current
    # If 1 price: assume it's current (no discount)
    if len(all_prices) >= 2:
        price_before = all_prices[0]  # highest = old price
        price = all_prices[-1]  # lowest = current price
    else:
        price = all_prices[0]

print(f"\nResult: price={price}, price_before={price_before}")
print(f"Expected: price=379.99, price_before=399.0")
print(f"Match: {price == 379.99 and price_before == 399.0}")

# Test case 2: variant with 429,90 and 379,90
print("\n" + "="*60)
print("TEST CASE 2: 429,90 zł - najniższa cena + 379,90 zł")
print("="*60)

html2 = '''
<div class="price-container">
    <span class="old-price">429,90 zł - najniższa cena</span>
    <span class="new-price">379,90 zł</span>
</div>
'''

soup2 = BeautifulSoup(html2, 'lxml')
container2 = soup2.find('div', class_='price-container')

price2 = None
price_before2 = None

# Check for <del> tag first
for del_e in container2.find_all('del'):
    txt = del_e.get_text(' ', strip=True)
    p = parse_price(txt)
    if p is not None and 5.0 <= p <= 1_000_000.0:
        price_before2 = p
        break

# Find all price containers with 'zł' and collect ALL prices from entire tile
all_prices2 = []
for elem in container2.find_all(['span', 'div']):
    elem_text = elem.get_text(strip=True)
    if 'zł' in elem_text.lower() and len(elem_text) < 100 and not any(c in elem_text for c in '()[]'):
        for string in elem.stripped_strings:
            if len(string) < 50 and not any(c in string for c in '()[]'):
                p = parse_price(string)
                if p is not None and 5.0 <= p <= 1_000_000.0 and p not in all_prices2:
                    all_prices2.append(p)

# Sort prices in descending order: old price > new price
all_prices2.sort(reverse=True)
print(f"Found {len(all_prices2)} unique prices: {all_prices2}")

if all_prices2:
    if len(all_prices2) >= 2:
        price_before2 = all_prices2[0]  # highest = old price
        price2 = all_prices2[-1]  # lowest = current price
    else:
        price2 = all_prices2[0]

print(f"\nResult: price={price2}, price_before={price_before2}")
print(f"Expected: price=379.90, price_before=429.90")
print(f"Match: {price2 == 379.90 and price_before2 == 429.90}")
