#!/usr/bin/env python3
from xkom import parse_price

# Test case: should NOT parse "3." from "3. generacji"
tests = [
    "3.",           # Should NOT match (too small, incomplete)
    "3.0",          # Parsed as 3.0 (but will be filtered by range check 1-1M)
    "599,00 zł",    # Valid price
    "6 099,00 zł",  # Valid price with space
    "1.0",          # Edge: might be parsed, but 1.0 PLN is suspiciously small
]

for t in tests:
    result = parse_price(t)
    # Apply range check (1-1M)
    if result and 1.0 <= result <= 1_000_000.0:
        print(f"'{t}' -> {result} (VALID)")
    else:
        print(f"'{t}' -> {result} (FILTERED: outside range 1-1000000)")
