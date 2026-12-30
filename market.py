"""Simulated market price database in rials (read-only helper for Session 01).

This module simulates a time-series price database for Iranian market assets.
Your agent should read supported asset names dynamically from `list_assets()`
rather than hardcoding them.
"""
from __future__ import annotations

import operator

TIMESTAMPS: list[str] = [
    "09:00",
    "09:15",
    "09:30",
    "09:45",
    "10:00",
    "10:15",
    "10:30",
    "10:45",
    "11:00",
    "11:15",
]

# Simulated historical prices in rials (1 toman = 10 rials).
PRICE_DB: dict[str, list[int]] = {
    "دلار": [842_000, 848_000, 850_000, 854_000, 851_000, 849_000, 856_000, 861_000, 859_000, 865_000],
    "طلا": [
        64_400_000,
        64_800_000,
        65_000_000,
        65_300_000,
        65_100_000,
        64_900_000,
        65_600_000,
        66_000_000,
        65_800_000,
        66_200_000,
    ],
    "سکه": [
        746_000_000,
        749_000_000,
        750_000_000,
        753_000_000,
        751_000_000,
        748_000_000,
        755_000_000,
        758_000_000,
        757_000_000,
        761_000_000,
    ],
    "خودرو": [5_050, 5_020, 5_000, 4_960, 4_980, 5_040, 5_120, 5_180, 5_150, 5_210],
    "فولاد": [6_120, 6_050, 6_000, 5_940, 5_980, 6_030, 6_100, 6_180, 6_150, 6_220],
    "تتر": [846_000, 849_000, 850_000, 855_000, 852_000, 848_000, 858_000, 862_000, 860_000, 866_000],
}

COMPARE = {
    "gt": operator.gt,
    "gte": operator.ge,
    "lt": operator.lt,
    "lte": operator.le,
}


def list_assets() -> list[str]:
    """Return the list of asset names currently available in the market database."""
    return list(PRICE_DB.keys())


def get_price_history(asset: str) -> list[dict[str, int | str]]:
    """Return timestamped price records (in rials) for a given asset."""
    prices = PRICE_DB[asset]
    return [
        {
            "step": idx,
            "time": TIMESTAMPS[idx - 1] if idx - 1 < len(TIMESTAMPS) else f"T+{idx}",
            "price_rial": price,
        }
        for idx, price in enumerate(prices, start=1)
    ]


def find_first_match(asset: str, op: str, threshold_rial: int) -> dict[str, int | str] | None:
    """Find the first price record matching `price <op> threshold_rial`, or None.

    Args:
        asset: Asset name from `list_assets()`.
        op: One of "gt", "gte", "lt", "lte".
        threshold_rial: Comparison threshold in rials.

    Returns:
        A dict {"step": int, "time": str, "price_rial": int} for the first match,
        or None if no record matches.
    """
    if asset not in PRICE_DB:
        raise KeyError(f"Unknown asset: {asset}")
    if op not in COMPARE:
        raise ValueError(f"Unsupported operator: {op}")

    comparator = COMPARE[op]
    for record in get_price_history(asset):
        if comparator(int(record["price_rial"]), threshold_rial):
            return record
    return None
