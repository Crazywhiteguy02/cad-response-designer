from __future__ import annotations

from pathlib import Path
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / "data"
ATTRIBUTE_FILE = DATA_DIR / "attribute_dictionary.csv"
ZERO_MASK = "0x" + "0" * 64


def load_attribute_dictionary() -> pd.DataFrame:
    return pd.read_csv(ATTRIBUTE_FILE, dtype=str).fillna("")


def _attribute_bits() -> dict[int, str]:
    table = load_attribute_dictionary()
    bits: dict[int, str] = {}
    for _, row in table.iterrows():
        mask = str(row.get("bit_mask", "")).strip()
        name = str(row.get("attribute_name", "")).strip()
        if not mask or not name:
            continue
        bits[int(mask, 16)] = name
    return bits


KNOWN_ATTRIBUTE_BITS: dict[int, str] = _attribute_bits()


def decode_attribute_mask(mask: str) -> tuple[tuple[str, ...], str]:
    """Decode every currently-known CAD unit attribute bit.

    The same decoder is used for unit definitions and DEFINE REQUIREMENT criteria,
    so qualification is based on one shared bit dictionary rather than separate
    hand-maintained capability lists. Unknown bits are preserved for audit/review.
    """
    mask = str(mask or "").strip()
    if not mask or mask == ZERO_MASK:
        return (), ""
    try:
        value = int(mask, 16)
    except ValueError:
        return (), mask

    names: list[str] = []
    remaining = value
    for bit, name in KNOWN_ATTRIBUTE_BITS.items():
        if value & bit:
            names.append(name)
            remaining &= ~bit
    unresolved = "" if remaining == 0 else f"0x{remaining:064X}"
    return tuple(names), unresolved
