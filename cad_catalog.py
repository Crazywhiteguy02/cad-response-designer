from __future__ import annotations
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"


def _data_file(name: str) -> Path:
    """Resolve packaged data from repository root first, then /data.

    The root fallback makes Streamlit/GitHub deployments resilient when a web
    upload preserves top-level files but misses a nested data folder.
    """
    # v0.12 deployment data is duplicated at repository root. Prefer the
    # root copy so a stale nested data/ file from an older GitHub upload
    # cannot override the current release dataset.
    primary = BASE_DIR / name
    if primary.exists():
        return primary
    fallback = DATA_DIR / name
    if fallback.exists():
        return fallback
    raise FileNotFoundError(
        f"CADence data file '{name}' is missing. Upload the complete deployment "
        "package, including the data folder or the root fallback copy."
    )

CATALOG_PATH = _data_file("unit_catalog.csv")


def load_catalog() -> pd.DataFrame:
    df = pd.read_csv(CATALOG_PATH, dtype=str).fillna("")
    df["default_m_skill"] = pd.to_numeric(df["default_m_skill"], errors="coerce").fillna(0).astype(int)
    if "default_equipment" not in df.columns:
        df["default_equipment"] = ""
    if "vehicle_id" not in df.columns:
        df["vehicle_id"] = ""
    if "vehicle_delay_seconds" not in df.columns:
        df["vehicle_delay_seconds"] = "0"
    df["vehicle_delay_seconds"] = pd.to_numeric(
        df["vehicle_delay_seconds"], errors="coerce"
    ).fillna(0).astype(int)
    for col in ("vehicle_delay_source", "raw_attribute_mask", "unresolved_attribute_mask"):
        if col not in df.columns:
            df[col] = ""
    return df


def attributes_from_text(text: str) -> set[str]:
    if not text:
        return set()
    return {x.strip() for x in text.replace(",", ";").split(";") if x.strip()}


def equipment_from_text(text: str) -> dict[str, int]:
    """Parse a simple comma/semicolon list such as 'AFR1, VENT'.

    v0.4 treats each listed equipment code as quantity 1. Quantity editing can be
    added later without changing the recommendation model.
    """
    if not text:
        return {}
    result = {}
    for raw in text.replace(";", ",").split(","):
        code = raw.strip()
        if code:
            result[code] = result.get(code, 0) + 1
    return result
