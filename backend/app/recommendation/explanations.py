from __future__ import annotations

from typing import Dict, List


def build_explanation(
    breakdown: Dict[str, float],
    is_cold_start: bool,
    category_name: str = "",
    matches_preference: bool = False,
) -> str:
    """Generate grounded, factual explanations strictly from active score contributors."""
    if is_cold_start:
        if matches_preference and category_name:
            return f"Matches your selected interest in {category_name}"
        if breakdown.get("recency", 0.0) >= 0.75:
            return "Trending among shoppers right now"
        if category_name:
            return f"Popular choice in {category_name}"
        return "Popular across our catalog"

    dominant = max(
        ("content_similarity", "cooccurrence", "popularity", "recency"),
        key=lambda k: breakdown.get(k, 0.0),
    )
    val = breakdown.get(dominant, 0.0)
    if matches_preference and category_name:
        return f"Matches your interest in {category_name} and browsing activity"
    if dominant == "content_similarity" and val > 0:
        return "Similar to products you recently viewed"
    if dominant == "cooccurrence" and val > 0:
        return "Frequently viewed or purchased with your recent items"
    if dominant == "recency" and val > 0:
        return "Trending right now with recent shopper interest"
    if category_name:
        return f"Popular in {category_name}"
    return "Based on your browsing interests and catalog popularity"
