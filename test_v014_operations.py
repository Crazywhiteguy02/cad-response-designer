"""Operations-specific tests: actual imported CAD data, workflow and widget wiring."""
import pandas as pd
import pytest
from cad_operations_v0141 import (AREA_LABEL, OPS_UNIT_COLUMNS, condition_label, field_unit_frame,
    merge_field_unit_edits, load_supplemental_descriptions, supplemental_options,
    alarm_chain, workflow_dot)
from cad_response_plans_v0141 import (load_response_plan_meta, load_alarm_levels, get_response_plan)
from test_v013_workspaces import WidgetShim, run_app


class OperationsShim(WidgetShim):
    def __init__(self):
        super().__init__()
        self.editors = []
        self.graphs = []
        self.selectors = {}
        self.buttons = {}
        self.inputs = []
        self.conditions = []

    def graphviz_chart(self, graph, **kwargs):
        self.graphs.append(graph)

    def data_editor(self, frame, **kwargs):
        self.editors.append((frame.copy(), kwargs))
        return frame.copy()

    def selectbox(self, label, options, index=0, key=None, **kwargs):
        options = list(options)
        fmt = kwargs.get('format_func', str)
        self.selectors[label] = [fmt(o) for o in options]
        return super().selectbox(label, options, index, key, **kwargs)

    radio = selectbox

    def text_input(self, label, *args, **kwargs):
        self.inputs.append(label)
        return super().text_input(label, *args, **kwargs)

    def segmented_control(self, label, options, *args, **kwargs):
        if label == 'Operational Condition':
            self.conditions = list(options)
        return super().segmented_control(label, options, *args, **kwargs)

    def button(self, label, *args, disabled=False, **kwargs):
        self.buttons[label] = disabled
        return super().button(label, *args, disabled=disabled, **kwargs)

    def rerun(self):
        # Return in the test harness. Streamlit performs an actual script rerun.
        self.clicked.clear()


def start_ops(shim, event):
    shim.session_state['event_type_v070_ops'] = event
    shim.session_state['routing_mode_v070_ops'] = 'Manual Time'
    shim.session_state['show_plan_v013_ops'] = True
    shim.clicked = {'run_initial_dispatch_v010_ops'}


def test_field_editor_does_not_expose_or_modify_static_unit_data():
    original = pd.DataFrame([{'Unit ID': 'BC401', 'Unit Type': 'BC', 'Beat': '404', 'Station': '425',
        'Attributes': ['COUNTY', 'COMMAND BC'], 'Vehicle ID': '12345', 'Typical ALS Equipment': '',
        'Equipment': [], 'M Skills': 0, 'Vehicle Delay (sec)': 0, 'Test Time (min)': 5.0}])
    visible = field_unit_frame(original)
    assert list(visible.columns) == OPS_UNIT_COLUMNS
    assert not {'Attributes', 'Vehicle ID', 'Typical ALS Equipment', 'Beat', 'Station'} & set(visible.columns)
    unchanged, errors = merge_field_unit_edits(original, visible, {'404':'404', '421':'421'})
    assert not errors and unchanged.at[0, 'Station'] == '425'
    visible.at[0, AREA_LABEL] = '421'
    visible.at[0, 'Equipment'] = ['AFR1']
    visible.at[0, 'M Skills'] = 1
    changed, errors = merge_field_unit_edits(original, visible, {'404':'404', '421':'421'})
    assert not errors
    assert changed.at[0, 'Beat'] == changed.at[0, 'Station'] == '421'
    assert changed.at[0, 'Attributes'] == original.at[0, 'Attributes']
    assert changed.at[0, 'Vehicle ID'] == '12345'
    assert changed.at[0, 'Equipment'] == ['AFR1'] and changed.at[0, 'M Skills'] == 1
    visible.at[0, AREA_LABEL] = 'UNKNOWN'
    changed, errors = merge_field_unit_edits(original, visible, {})
    assert errors == ['BC401'] and changed.at[0, 'Station'] == ''


def test_supplemental_labels_are_exactly_curated_and_eligible():
    descriptions = load_supplemental_descriptions()
    plans = supplemental_options(load_response_plan_meta(), descriptions)
    assert len(descriptions) == 82
    assert len(plans) == 82
    assert descriptions['FD-APP_1E'] == 'Add 1 Engine'
    assert 'FD-APP_1BU' in descriptions and 'FD-APP_1BU' in plans
    assert 'PD_1PATROL' not in plans


def test_workflow_preserves_alpha_decisions_and_quantities():
    dot = workflow_dot(get_response_plan('ALPHA'))
    assert '1 × Medic unit (within 10 min)' in dot
    assert '2 × Paramedic' in dot
    assert '1 × Suppression unit' in dot
    assert 'shape=diamond' in dot
    assert 'label="Yes"' in dot and 'label="No"' in dot
    assert 'n1 -> n2' in dot and 'n1 -> n3' in dot
    assert 'n9 -> n10' in dot and 'n9 -> n12' in dot
    assert 'OR' in dot


def test_alarm_chain_is_cumulative_and_preserves_event_limits():
    alarms = load_alarm_levels()
    names = set(load_response_plan_meta()['resp_plan_name'])
    chain = alarm_chain('FHOU', 1, 4, alarms, names)
    assert [r['response_plan'] for r in chain] == ['2ND_ALARM_FHOU', '3RD_ALARM_FHOU', '4TH_ALARM_PLUS']
    assert [r['alarm_level'] for r in alarm_chain('FHOU', 4, 6, alarms, names)] == [5, 6]
    with pytest.raises(ValueError, match='not configured'):
        alarm_chain('EXPLOF', 4, 5, alarms, names)
    with pytest.raises(ValueError, match='missing'):
        alarm_chain('FBULK', 1, 3, alarms, names)
    with pytest.raises(ValueError, match='higher'):
        alarm_chain('FHOU', 2, 2, alarms, names)


def test_operations_alpha_flow_and_supplemental_dispatch(monkeypatch):
    shim = OperationsShim()
    start_ops(shim, 'ALPHA')
    shim.session_state['units_in_service_v070_ops'] = ['M421','A421','E421','E426','EMS401','BC401','E435','ALS401']
    run_app(monkeypatch, shim, 'Operations', 'Scenarios')
    assert not shim.errors, shim.errors
    assert shim.conditions == ['Condition 1 - Normal Operations', 'Condition 2 - High Call Volume', 'Condition 3 - >50% Unit Utilization']
    assert AREA_LABEL in shim.inputs and 'Incident Beat (optional)' not in shim.inputs
    assert list(shim.editors[-1][0].columns) == OPS_UNIT_COLUMNS
    assert len(shim.graphs) >= 2  # initial view + technical details
    assert 'Add 1 Engine' in shim.selectors['Additional units, equipment, taskforce, or strike team']
    assert not any(v.startswith('FD-') for v in shim.selectors['Additional units, equipment, taskforce, or strike team'])
    incident = shim.session_state['incident_v010_ops']
    before = {a.unit_id for a in incident['state'].assignments}
    shim.session_state['supplemental_plan_v014_ops'] = 'FD-APP_1E'
    shim.clicked = {'apply_ad_hoc_v010_ops'}
    run_app(monkeypatch, shim, 'Operations', 'Scenarios')
    assert not shim.errors, shim.errors
    after = {a.unit_id for a in incident['state'].assignments}
    assert before < after
    assert ('Ad Hoc', 'FD-APP_1E') in incident['state'].applied_plans
    assert incident['current_alarm_level'] == 1


def test_operations_alarm_selector_applies_intervening_levels(monkeypatch):
    shim = OperationsShim()
    start_ops(shim, 'FHOU')
    shim.session_state['units_in_service_v070_ops'] = ['E401','E402','E403','E404','E421','E426','E429','E435','RE433','R421','TL425','TT425M','M421','A421','EMS401','ALS401','BC401','BC402','BC403','BC404','BC443']
    run_app(monkeypatch, shim, 'Operations', 'Scenarios')
    assert not shim.errors, shim.errors
    assert shim.selectors['Escalate to'] == [f'{n}{"nd" if n==2 else "rd" if n==3 else "th"} Alarm' for n in range(2,11)]
    incident = shim.session_state['incident_v010_ops']
    original_assignments = {a.unit_id for a in incident['state'].assignments}
    shim.session_state['alarm_target_v014_FHOU_1_ops'] = 4
    shim.clicked = {'add_alarm_target_v014_FHOU_1_ops'}
    run_app(monkeypatch, shim, 'Operations', 'Scenarios')
    assert not shim.errors, shim.errors
    assert incident['current_alarm_level'] == 4
    assert ('Alarm 2','2ND_ALARM_FHOU') in incident['state'].applied_plans
    assert ('Alarm 3','3RD_ALARM_FHOU') in incident['state'].applied_plans
    assert ('Alarm 4','4TH_ALARM_PLUS') in incident['state'].applied_plans
    assert original_assignments <= {a.unit_id for a in incident['state'].assignments}
    assert len(incident['state'].assignments) == len({a.unit_id for a in incident['state'].assignments})
    shim.clicked.clear()
    run_app(monkeypatch, shim, 'Operations', 'Scenarios')
    assert shim.selectors['Escalate to'][0] == '5th Alarm'
