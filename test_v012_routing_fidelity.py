from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd

from cad_attributes import decode_attribute_mask, load_attribute_dictionary
from cad_catalog import load_catalog
from cad_engine_v0141 import ScenarioUnit, SimulationState, choose_for_requirement
from cad_requirements import REQUIREMENTS
from cad_routing import load_station_crosswalk


def _unit(uid, network, vehicle=0, driveway=0):
    return ScenarioUnit(
        unit_id=uid,
        unit_type="E",
        beat="",
        station_id="101",
        attributes={"ENGINE", "HEAVY"},
        equipment={},
        m_skill_count=0,
        test_time_minutes=99,
        routing_mode="osm",
        route_distance_miles=5.0,
        route_time_seconds=float(network),
        vehicle_delay_seconds=float(vehicle),
        driveway_delay_seconds=float(driveway),
        effective_route_time_seconds=float(network + vehicle + driveway),
    )


def test_all_active_regional_stations_have_permanent_coordinates():
    stations = load_station_crosswalk()
    active = stations[stations["active"]]
    assert len(active) == 196
    assert active["latitude"].astype(str).str.strip().ne("").all()
    assert active["longitude"].astype(str).str.strip().ne("").all()
    assert active["coordinate_source"].str.contains("EPSG:2283").all()


def test_driveway_delay_rule_matches_cad_gis_rule():
    stations = load_station_crosswalk().set_index("cad_station_id")
    assert int(stations.loc["421", "driveway_delay_seconds"]) == 0
    assert int(stations.loc["403", "driveway_delay_seconds"]) == 0
    assert int(stations.loc["101", "driveway_delay_seconds"]) == 30
    assert int(stations.loc["201", "driveway_delay_seconds"]) == 30
    assert int(stations.loc["506", "driveway_delay_seconds"]) == 30


def test_coordinate_review_flag_is_preserved_for_outlier_station():
    stations = load_station_crosswalk().set_index("cad_station_id")
    assert "Needs Review" in stations.loc["627", "coordinate_status"]
    assert stations.loc["627", "latitude"] != ""


def test_vehicle_delay_from_current_cad2cad_lineup():
    catalog = load_catalog().set_index("unit_id")
    assert catalog.loc["E101", "vehicle_id"] == "E101"
    assert int(catalog.loc["E101", "vehicle_delay_seconds"]) == 15
    assert int(catalog.loc["E201", "vehicle_delay_seconds"]) == 60
    assert catalog.loc["E517", "vehicle_id"] == "E517"
    assert int(catalog.loc["E517", "vehicle_delay_seconds"]) == 240


def test_fairfax_numeric_vehicle_delay_default_is_zero():
    catalog = load_catalog().set_index("unit_id")
    assert int(catalog.loc["E421", "vehicle_delay_seconds"]) == 0
    assert "numeric Def_Veh vehicle delays are 0 seconds" in catalog.loc["E421", "vehicle_delay_source"]


def test_vehicle_ids_normalized_uppercase_in_import_layer():
    vehicles = pd.read_csv(ROOT / "data" / "cad_vehicle_definitions.csv", dtype=str).fillna("")
    lookup = vehicles.set_index("vehicle_id_raw")["vehicle_id"].to_dict()
    assert lookup["e517"] == "E517"
    assert lookup["r501"] == "R501"
    assert lookup["r504"] == "R504"


def test_shared_attribute_decoder_covers_all_requirement_masks():
    assert len(load_attribute_dictionary()) >= 22
    assert all(req.executable for req in REQUIREMENTS.values())
    assert REQUIREMENTS["FE"].attributes == ("FOAM",)
    assert REQUIREMENTS["RT"].attributes == ("TROT",)
    assert REQUIREMENTS["F"].attributes == ("AR-FOAM",)


def test_raw_unit_mask_drives_static_capabilities():
    catalog = load_catalog().set_index("unit_id")
    assert set(catalog.loc["TT425M", "default_attributes"].split("; ")) >= {
        "TRUCK", "HEAVY", "BALLISTIC", "EXTRICATION", "ALS FIRST RESP"
    }
    assert set(catalog.loc["HM401M", "default_attributes"].split("; ")) >= {
        "RESCUE", "HAZMAT", "HEAVY", "EXTRICATION", "ALS FIRST RESP"
    }


def test_candidate_order_uses_effective_recommendation_time():
    # E-A is closer on the road but a 240-second vehicle delay makes E-B
    # the effective closest resource.
    a = _unit("E-A", network=300, vehicle=240, driveway=30)  # 570 sec
    b = _unit("E-B", network=500, vehicle=0, driveway=30)    # 530 sec
    selected, _ = choose_for_requirement("E", [a, b], SimulationState())
    assert selected is not None
    assert selected.unit_id == "E-B"


def test_max_time_threshold_uses_effective_time_not_network_time():
    # Raw network time is nine minutes, but penalties put the unit over ALPHA's
    # 10-minute threshold.
    over = _unit("E-OVER", network=540, vehicle=60, driveway=30)  # 10:30
    selected, _ = choose_for_requirement(
        "E", [over], SimulationState(), max_time_minutes=10
    )
    assert selected is None


def test_app_no_longer_geocodes_station_origins_at_runtime():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    start = app.index("def _routing_dataframe")
    end = app.index("def _map_view_state", start)
    block = app[start:end]
    assert "_cached_geocode(query)" not in block
    assert "No permanent CAD-derived station coordinate" in block
    assert "Effective Route Time Seconds" in block


def test_deployed_lineup_does_not_include_personnel_identifiers():
    lineup = pd.read_csv(ROOT / "data" / "cad2cad_current_lineup.csv", dtype=str).fillna("")
    assert "personnel_id" not in lineup.columns
    assert "cpers" not in lineup.columns
