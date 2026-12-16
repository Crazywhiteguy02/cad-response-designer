from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_v090_uses_dashboard_baseline_navigation():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    for label in [
        "Dashboard",
        "Response Plans",
        "Units & Resources",
        "Capabilities",
        "Equipment",
        "Scenarios",
        "Analysis",
        "Reports",
        "Settings",
    ]:
        assert f'"{label}"' in app
    assert 'key="cadence_page_v090"' in app


def test_v090_has_persistent_topbar_and_search():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'key="global_topbar"' in app
    assert "Search plans, units, or requirements..." in app
    assert 'class="top-avatar"' in app


def test_v090_dashboard_matches_brand_board_structure():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'Review the imported production baseline, validate configuration, and test response behavior.' in app
    assert 'class="dashboard-kpis"' in app
    assert 'class="kpi-card"' in app
    assert 'class="panel-shell"' in app
    for label in ["FIRE Event Types", "Response Plans", "Requirements", "Active Stations"]:
        assert label in app


def test_v090_reorganizes_existing_functionality_into_app_sections():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'if page == "Scenarios":' in app
    assert 'if page == "Units & Resources" and not is_operations:' in app
    assert 'if page == "Response Plans" and not is_operations:' in app
    assert 'if page == "Capabilities" and not is_operations:' in app
    assert 'if page == "Equipment" and not is_operations:' in app
    assert 'if page == "Settings" and not is_operations:' in app


def test_v090_preserves_simulator_and_station_controls():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert '"Run Initial Dispatch"' in app
    assert "station_active_overrides" in app
    assert "def _incident_star_polygon" in app
    assert "assignments_in_dispatch_order" in app
