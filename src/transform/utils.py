"""Transformation helper utilities for text/city normalization."""

from __future__ import annotations

import pandas as pd
from rapidfuzz import process
from unidecode import unidecode


def safe_mode(series: pd.Series, default: str = "") -> str:
    """Return the first modal value of a Series, or `default` if empty."""
    cleaned = series.dropna()
    if cleaned.empty:
        return default
    modes = cleaned.mode()
    if modes.empty:
        return str(cleaned.iloc[0])
    return str(modes.iloc[0])


def _clean_city_string(value: str) -> str:
    if not value:
        return ""
    return (
        unidecode(str(value))
        .lower()
        .replace("-", " ")
        .replace("'", "")
        .strip()
    )


def normalize_cities(df: pd.DataFrame, city_col: str, state_col: str) -> pd.Series:
    """Normalize and canonicalize Brazilian city names per state without mutating `df`."""
    raw_cities = df[city_col].fillna("").astype(str)
    unique_raw = raw_cities.unique()
    raw_to_clean = {val: _clean_city_string(val) for val in unique_raw}
    city_clean = raw_cities.map(raw_to_clean)

    # Compute frequency and dominant state per cleaned city using vectorized value_counts
    pair_df = pd.DataFrame(
        {
            "city_clean": city_clean,
            "state": df[state_col].fillna("").astype(str),
        }
    )
    pair_df = pair_df[pair_df["city_clean"] != ""]
    if pair_df.empty:
        return city_clean

    city_freq = pair_df["city_clean"].value_counts().to_dict()
    city_state = (
        pair_df.groupby(["city_clean", "state"], sort=False)
        .size()
        .reset_index(name="cnt")
        .sort_values("cnt", ascending=False)
        .drop_duplicates(subset=["city_clean"])
        .set_index("city_clean")["state"]
        .to_dict()
    )

    unique_clean = pd.Series(list(city_freq.keys()), dtype="object")
    mapping: dict[str, str] = {}

    # Blocking strategy by first character to reduce pairwise fuzzy matching complexity
    for _, group in unique_clean.groupby(unique_clean.str[0]):
        group_list = group.tolist()
        if len(group_list) < 2:
            continue
        for city in group_list:
            matches = process.extract(city, group_list, limit=4)
            similars = [m for m in matches if m[1] > 90 and m[0] != city]
            for match_city, _score, _ in similars:
                state_c = city_state.get(city)
                state_s = city_state.get(match_city)
                if not state_c or not state_s or state_c != state_s:
                    continue
                freq_c = city_freq.get(city, 0)
                freq_s = city_freq.get(match_city, 0)
                canonical = city if freq_c >= freq_s else match_city
                # Resolve transitivity toward existing canonical if already mapped
                canonical = mapping.get(canonical, canonical)
                mapping[city] = canonical
                mapping[match_city] = canonical

    return city_clean.replace(mapping)
