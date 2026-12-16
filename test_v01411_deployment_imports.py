from pathlib import Path
import ast
import importlib
import sys
import types
from test_v013_workspaces import WidgetShim, run_app

ROOT = Path(__file__).resolve().parents[1]


def test_release_specific_imports_all_exist():
    names = {'cad_operations_v0141', 'cad_engine_v0141', 'cad_response_plans_v0141'}
    tree = ast.parse((ROOT / 'app.py').read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in names:
            mod = importlib.import_module(node.module)
            for alias in node.names:
                assert hasattr(mod, alias.name), (node.module, alias.name)
            found.add(node.module)
    assert found == names


def test_startup_ignores_legacy_cached_modules(monkeypatch):
    # Simulate an older module left cached by Streamlit's running process.
    for name in ('cad_operations', 'cad_engine', 'cad_response_plans'):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    shim = WidgetShim()
    app = run_app(monkeypatch, shim, 'Operations', 'Dashboard')
    assert not shim.errors
    assert app['OPS_SUPPLEMENTAL_EXCEPTIONS'] == {'FD-APP_1BU'}
    assert app['balance_response_plan'].__module__ == 'cad_engine_v0141'
    assert app['get_response_plan'].__module__ == 'cad_response_plans_v0141'
    assert app['workflow_dot'].__module__ == 'cad_operations_v0141'
