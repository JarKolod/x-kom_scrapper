#!/usr/bin/env python3
from xkom import parse_price

tests = [
    "6 099,00 zł",
    "399,00 zł",
    "379,99 zł",
    "1 234,56 zł",
    "45101001000.0 zł",
    "399 zł",
]

for t in tests:
    result = parse_price(t)
    print(f"'{t}' -> {result}")
