"""Execute app page branches with real CAD datasets and a widget shim.

This catches Python/runtime errors and callback/state wiring errors. It is not
an actual Streamlit browser test; install the app dependencies for that.
"""
from pathlib import Path
import runpy
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class Context:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class WidgetShim(types.ModuleType):
    def __init__(self):
        super().__init__("streamlit")
        self.session_state = {}
        self.sidebar = Context()
        self.column_config = types.SimpleNamespace(**{
            name: lambda *args, **kwargs: None for name in (
                "NumberColumn", "TextColumn", "CheckboxColumn", "SelectboxColumn", "MultiselectColumn"
            )
        })
        self.callbacks = {}
        self.errors = []
        self.clicked = set()
        self.rendered = []

    def cache_data(self, **kwargs):
        return lambda fn: fn

    def __getattr__(self, name):
        if name in ("container", "expander", "spinner"):
            return lambda *args, **kwargs: Context()
        if name in ("columns", "tabs"):
            return lambda specs, **kwargs: [Context() for _ in range(specs if isinstance(specs, int) else len(specs))]
        if name == "error":
            return lambda *args, **kwargs: self.errors.append(args)
        if name in ("markdown", "write", "caption", "subheader", "info", "warning"):
            return lambda *args, **kwargs: self.rendered.extend(str(a) for a in args)
        if name in ("set_page_config", "dataframe", "divider", "code", "pydeck_chart", "graphviz_chart"):
            return lambda *args, **kwargs: None
        if name == "data_editor":
            return lambda frame, **kwargs: frame.copy()
        raise AttributeError(name)

    def _value(self, key, default):
        return self.session_state.setdefault(key, default) if key else default

    def selectbox(self, label, options, index=0, key=None, **kwargs):
        options = list(options)
        result = self._value(key, options[index] if index is not None and options else None)
        assert result is None or result in options, (label, result, options[:5])
        if result is not None and kwargs.get("format_func"):
            kwargs["format_func"](result)
        return result

    radio = selectbox

    def segmented_control(self, label, options, default=None, key=None, **kwargs):
        result = self._value(key, default)
        assert result is None or result in options
        return result

    def text_input(self, label, value="", key=None, **kwargs):
        return self._value(key, value)

    def number_input(self, label, value=0, key=None, **kwargs):
        return self._value(key, value)

    def multiselect(self, label, options, default=None, key=None, **kwargs):
        return self._value(key, default or [])

    def checkbox(self, label, value=False, key=None, **kwargs):
        return self._value(key, value)

    def button(self, label, key=None, on_click=None, args=(), disabled=False, **kwargs):
        if on_click and not disabled:
            self.callbacks[key] = (on_click, args)
        return not disabled and key in self.clicked

    def click_callback(self, key):
        callback, args = self.callbacks[key]
        callback(*args)


def run_app(monkeypatch, shim, workspace, page):
    shim.session_state["cadence_workspace_v013"] = workspace
    shim.session_state["cadence_page_v090"] = page
    shim.errors.clear()
    shim.callbacks.clear()
    shim.rendered.clear()
    monkeypatch.setitem(sys.modules, "streamlit", shim)
    monkeypatch.setitem(sys.modules, "pydeck", types.ModuleType("pydeck"))
    return runpy.run_path(str(ROOT / "app.py"))


def test_all_workspace_pages_execute_with_imported_data(monkeypatch):
    shim = WidgetShim()
    app = run_app(monkeypatch, shim, "Operations", "Dashboard")
    assert app["page_options"] == ("Dashboard", "Event Type Lookup", "Scenarios")
    assert not any("Configuration Readiness" in row for row in shim.rendered)
    for workspace, pages in app["WORKSPACE_PAGES"].items():
        for page in pages:
            app = run_app(monkeypatch, shim, workspace, page)
            assert app["page"] == page
            assert not shim.errors, (workspace, page, shim.errors)


def test_ops_lookup_launches_matching_scenario_and_keeps_admin_state_separate(monkeypatch):
    shim = WidgetShim()
    shim.session_state["ops_lookup_event_v013"] = "ALPHA"
    shim.session_state["ops_lookup_condition_v013"] = "2"
    run_app(monkeypatch, shim, "Operations", "Event Type Lookup")
    shim.click_callback("ops_lookup_run_v013")
    assert shim.session_state["cadence_page_v090"] == "Scenarios"
    shim.session_state["routing_mode_v070_ops"] = "Manual Time"
    shim.clicked = {"run_initial_dispatch_v010_ops"}
    app = run_app(monkeypatch, shim, "Operations", "Scenarios")
    assert app["response_plan_id"] == "ALPHA"
    assert app["condition_id"] == "2"
    assert not shim.errors, shim.errors
    incident = shim.session_state["incident_v010_ops"]
    assert incident["initial_response_plan"] == "ALPHA"
    assert incident["state"].assignments
    shim.clicked.clear()
    admin = run_app(monkeypatch, shim, "Admin Studio", "Scenarios")
    assert admin["incident_key"] == "incident_v010_admin"
    assert "incident_v010_admin" not in shim.session_state
    assert shim.session_state["incident_v010_ops"] is incident
    assert shim.session_state["scenario_overrides_ops"] is not shim.session_state["scenario_overrides_admin"]


def test_ops_cannot_navigate_to_admin_page_via_stale_navigation(monkeypatch):
    shim = WidgetShim()
    app = run_app(monkeypatch, shim, "Operations", "Response Plans")
    assert app["page"] == "Dashboard"
    app["_navigate_to"]("Units & Resources")
    assert shim.session_state["cadence_page_v090"] == "Dashboard"
