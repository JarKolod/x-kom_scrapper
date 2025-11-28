# x-kom Black Friday Scraper

This repository contains a Playwright-based scraper and helper parsers for collecting Black Friday promotional product data from x-kom (Poland). The scraper extracts product tiles, prices (before and after promotion), ratings, and computes discount percentage. It includes heuristics to avoid parsing spurious numeric values from product descriptions.

## Contents

- `scrape/xkom_playwright.py` — Main Playwright scraper (tile-based, supports pagination and streaming to JSONL/CSV).
- `scrape/xkom.py` — Parsing helpers and fallback parsers (for product pages / JSON-LD extraction).
- `scrape/sort_results.py` — Utility to sort a CSV by discount percentage.
- `scrape/test_*.py` — Small test scripts for parsing edge cases.
- `requirements.txt` — Python dependencies (Playwright, BeautifulSoup4, requests, etc.).

## Requirements

- Python 3.8+
- Pip

Install dependencies (from repository root):

```powershell
cd g:\projects\python\testing
python -m pip install -r scrape\requirements.txt
python -m playwright install
```

## Usage (Playwright scraper)

Basic run (headless, single page):

```powershell
cd g:\projects\python\testing\scrape
python xkom_playwright.py --url "https://promocje.x-kom.pl/black-friday?strona=1" --output results.json --headless --cards-only
```

Full paginated run (streaming):

```powershell
python xkom_playwright.py --url "<PROMO_URL>&strona=1" --output results_fixed.json --paginate --max-pages 200 --stream --headless --fast --delay 0.3
```

Outputs when using `--stream`:
- `results_fixed.jsonl` — line-delimited JSON (each product per line)
- `results_fixed.csv` — CSV with selected columns

## Price parsing heuristics

- Prefer strings that explicitly contain `zł`/`zl` when extracting prices.
- Collect all price-like values from the product tile, filter by plausible range (>= 5.0 and <= 1_000_000.0 PLN), dedupe and sort. The highest value is treated as `price_before` (old), the lowest as `price` (current) when multiple values exist.
- Avoid parsing strings that contain alphabetic characters (like `512 GB`) unless they explicitly include `zł`.

These heuristics reduce false positives (e.g., `512` from `512 GB`) and handle tiles with multiple price mentions like `399,00 zł - najniższa cena` and `379,99 zł`.

## Running tests

Run the included small tests:

```powershell
cd g:\projects\python\testing\scrape
python test_ubiquiti.py
python test_apple_page.py
```

## Post-processing

Sort results by discount (example):

```powershell
cd g:\projects\python\testing\scrape
python sort_results.py results_fixed_v2.csv
```

This will create `results_fixed_v2_sorted.csv` and print the top discounts.

## Notes

- If you want to run the scraper with visible browser, omit `--headless`.
- Playwright auto-manages browser binaries; ensure `python -m playwright install` has been run.
- If pushing to GitHub fails, it's usually due to missing remote or authentication; I'll report the exact error and next steps.

## License

Add whichever license you prefer.


temp:
python xkom_playwright.py --url "https://promocje.x-kom.pl/black-friday?j=2039614&l=772_HTML&u=40650400&mid=515009049&jb=7030&sfmck=bae91fcf3ed0440098aa3532bad3116a03e6a0df13f84e8f8d0d02a4e035a64a&strona=1" --output results_fixed_v2.json --paginate --max-pages 200 --stream --headless --fast --delay 0.3

sorting:
python sort_results.py results_fixed_v2.csv