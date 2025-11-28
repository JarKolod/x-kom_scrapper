#!/usr/bin/env python3
"""
Selenium-based scraper for x-kom promotions.

This script renders the promotions page with Chrome, scrolls to load content,
collects product links and visits product pages (also rendered) to extract
price before/after, ratings, and computes discount percentage.

Usage:
  python xkom_selenium.py --url URL --output results.json --max 20

Requires Chrome/Chromium installed. Uses `webdriver-manager` to download driver.
"""
from __future__ import annotations

import argparse
import math
import time
from typing import List

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import subprocess
import sys
import os
import tempfile
import zipfile
import requests

import requests

# Reuse parsing and saving from xkom.py
from xkom import parse_product_page, save_results


def start_driver(headless: bool = True, chrome_path: str | None = None) -> webdriver.Chrome:
    options = Options()
    if headless:
        # modern headless
        options.add_argument('--headless=new')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--lang=pl-PL')
    # If user provided binary path, use it; otherwise try common Windows locations for Chrome
    if chrome_path:
        options.binary_location = chrome_path
    else:
        # common Chrome locations on Windows
        common = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Users\%USERNAME%\AppData\Local\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files\Chromium\Application\chrome.exe",
            r"C:\Users\%USERNAME%\AppData\Local\Chromium\Application\chrome.exe",
        ]
        import os

        for p in common:
            p_eval = os.path.expandvars(p)
            if os.path.exists(p_eval):
                options.binary_location = p_eval
                break

    # Determine chromedriver version to download. If we have a browser binary path,
    # attempt to read its file version on Windows via PowerShell and request the
    # matching chromedriver version.
    driver_path = None
    if chrome_path:
        # Try to read FileVersion via PowerShell (Windows)
        try:
            cmd = [
                "powershell",
                "-NoProfile",
                "-Command",
                f"(Get-Item '{chrome_path}').VersionInfo.FileVersion",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            ver = proc.stdout.strip() or None
        except Exception:
            ver = None

        # If we detected a version, try to download matching "Chrome for Testing" build
        if ver:
            # Try full version download first
            urls = [
                f"https://edgedl.me.gvt1.com/edgedl/chrome/chrome-for-testing/{ver}/win64/chromedriver-win64.zip",
            ]
            # also try major.minor build folder fallback
            major = ver.split('.', 1)[0]
            urls.append(
                f"https://edgedl.me.gvt1.com/edgedl/chrome/chrome-for-testing/{major}/win64/chromedriver-win64.zip"
            )
            downloaded = False
            for url in urls:
                try:
                    resp = requests.get(url, stream=True, timeout=30)
                    if resp.status_code == 200:
                        tmpdir = tempfile.mkdtemp(prefix='chromedriver_')
                        zpath = os.path.join(tmpdir, 'driver.zip')
                        with open(zpath, 'wb') as f:
                            for chunk in resp.iter_content(1024 * 64):
                                f.write(chunk)
                        with zipfile.ZipFile(zpath, 'r') as z:
                            # extract chromedriver executable
                            for name in z.namelist():
                                if name.endswith('chromedriver.exe') or name.endswith('chromedriver'):
                                    z.extract(name, tmpdir)
                                    extracted = os.path.join(tmpdir, name)
                                    # ensure path is chromedriver.exe
                                    if not extracted.lower().endswith('.exe'):
                                        # sometimes inside folder, find the exe
                                        for root, dirs, files in os.walk(tmpdir):
                                            for fn in files:
                                                if fn.lower() == 'chromedriver.exe':
                                                    extracted = os.path.join(root, fn)
                                                    break
                                    driver_path = extracted
                                    downloaded = True
                                    break
                        if downloaded:
                            break
                except Exception:
                    continue
            if not downloaded:
                # fallback to webdriver-manager attempts
                try:
                    driver_path = ChromeDriverManager(version=ver).install()
                except Exception:
                    try:
                        driver_path = ChromeDriverManager(version=major).install()
                    except Exception:
                        driver_path = ChromeDriverManager().install()
        else:
            driver_path = ChromeDriverManager().install()
    else:
        driver_path = ChromeDriverManager().install()

    service = Service(driver_path)
    try:
        driver = webdriver.Chrome(service=service, options=options)
    except Exception as e:
        raise RuntimeError(
            "Unable to start Chrome/Chromium. Check binary path and that chromedriver matches browser. "
            f"Original error: {e}"
        ) from e
    return driver


def scroll_to_load(driver: webdriver.Chrome, timeout: float = 15.0, pause: float = 1.2):
    start = time.time()
    last_height = driver.execute_script('return document.body.scrollHeight')
    while True:
        driver.execute_script('window.scrollTo(0, document.body.scrollHeight);')
        time.sleep(pause)
        new_height = driver.execute_script('return document.body.scrollHeight')
        if new_height == last_height:
            # maybe try one more time until timeout
            if time.time() - start > timeout:
                break
            else:
                time.sleep(pause)
                new_height = driver.execute_script('return document.body.scrollHeight')
                if new_height == last_height:
                    break
        last_height = new_height
        if time.time() - start > timeout:
            break


def extract_links_from_rendered(html: str, base: str) -> List[str]:
    soup = BeautifulSoup(html, 'lxml')
    anchors = soup.find_all('a', href=True)
    links = set()
    for a in anchors:
        href = a['href']
        if '/p/' in href or '/product/' in href or '/produkt' in href:
            if href.startswith('http'):
                links.add(href)
            else:
                links.add(requests.compat.urljoin(base, href))
    return list(links)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', required=True)
    parser.add_argument('--output', default='xkom_results_selenium.json')
    parser.add_argument('--max', type=int, default=None)
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--chrome-path', default=None, help='Path to Chrome/Chromium/Thorium binary')
    parser.add_argument('--delay', type=float, default=0.8)
    args = parser.parse_args()

    driver = start_driver(headless=args.headless, chrome_path=args.chrome_path)
    try:
        print('Loading promotions page...')
        driver.get(args.url)
        scroll_to_load(driver, timeout=20, pause=1.3)
        html = driver.page_source
        links = extract_links_from_rendered(html, args.url)
        print(f'Found {len(links)} product links (rendered)')
        if args.max:
            links = links[: args.max]

        results = []
        for i, link in enumerate(links, start=1):
            try:
                print(f'[{i}/{len(links)}] Visiting {link}')
                driver.get(link)
                time.sleep(args.delay)
                page_html = driver.page_source
                product = parse_product_page(page_html, link)
                results.append(product)
            except Exception as e:
                print('Error visiting', link, e)

        save_results(results, args.output)
    finally:
        driver.quit()


if __name__ == '__main__':
    main()
