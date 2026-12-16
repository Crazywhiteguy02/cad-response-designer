from pathlib import Path
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cad_catalog
import cad_routing


def test_root_catalog_is_authoritative_for_v012_release():
    assert cad_catalog.CATALOG_PATH == ROOT / "unit_catalog.csv"
    catalog = cad_catalog.load_catalog()
    for column in ["vehicle_id", "vehicle_delay_seconds", "unresolved_attribute_mask"]:
        assert column in catalog.columns


def test_root_station_crosswalk_is_authoritative_and_complete():
    assert cad_routing.STATION_FILE == ROOT / "station_crosswalk.csv"
    stations = cad_routing.load_station_crosswalk()
    active = stations[stations["active"]]
    assert len(active) == 196
    assert active["latitude"].astype(str).str.strip().ne("").all()
    assert active["longitude"].astype(str).str.strip().ne("").all()
    review = active["coordinate_status"].astype(str).str.contains("Needs Review", case=False, na=False)
    assert int(review.sum()) == 1


def test_units_page_defensively_fills_new_display_columns():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "unit_display_defaults = {" in app
    assert '"vehicle_id": ""' in app
    assert '"vehicle_delay_seconds": 0' in app
    assert '"unresolved_attribute_mask": ""' in app


def test_dashboard_reports_loaded_coordinates_with_review_separate():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'coordinate_status = "Ready" if review_station_count == 0 else f"Ready · {review_station_count} review"' in app
    assert "active stations have permanent CAD-derived coordinates" in app


def test_all_data_resolvers_prefer_root_over_nested_data():
    for module_name in [
        "cad_attributes.py",
        "cad_catalog.py",
        "cad_event_config.py",
        "cad_requirements.py",
        "cad_response_plans_v0141.py",
        "cad_routing.py",
    ]:
        text = (ROOT / module_name).read_text(encoding="utf-8")
        root_pos = text.index("primary = BASE_DIR / name")
        nested_pos = text.index("fallback = DATA_DIR / name")
        assert root_pos < nested_pos
