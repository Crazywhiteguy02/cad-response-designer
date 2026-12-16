from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _dashboard_source() -> str:
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    start = app.index('if page == "Dashboard" and not is_operations:')
    end = app.index('if page == "Response Plans" and not is_operations:', start)
    return app[start:end]


def test_dashboard_removes_unbounded_response_plan_table():
    dashboard = _dashboard_source()
    assert 'class="app-table"' not in dashboard
    assert "plan_rows =" not in dashboard
    assert "Current modeled configuration" not in dashboard


def test_dashboard_has_action_oriented_entry_points():
    dashboard = _dashboard_source()
    assert '"Run Scenario"' in dashboard
    assert '"Browse Response Plans"' in dashboard
    assert '"Review Units & Resources"' in dashboard
    assert "on_click=_navigate_to" in dashboard


def test_dashboard_surfaces_configuration_readiness():
    dashboard = _dashboard_source()
    for label in [
        "Configuration Readiness",
        "Event Type mappings",
        "Response plan library",
        "Requirement library",
        "Regional station coordinates",
    ]:
        assert label in dashboard


def test_dashboard_search_is_deliberately_bounded():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    dashboard = _dashboard_source()
    assert "def _dashboard_search_results" in app
    assert "_dashboard_search_results(global_search, limit=10)" in dashboard
    assert "Showing up to 10 matches" in dashboard


def test_dashboard_retains_operational_condition_context():
    dashboard = _dashboard_source()
    assert "Normal Operations" in dashboard
    assert "High Call Volume" in dashboard
    assert "&gt;50% Unit Utilization" in dashboard


def test_versioned_routing_module_is_used_consistently():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "from cad_routing import (" in app
    assert "from routing import GeoPoint" not in app
