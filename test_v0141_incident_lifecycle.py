"""Regression tests for explicit additions, removal and manual reclassification."""
from collections import Counter
import shutil
import subprocess
import pytest
from cad_engine_v0141 import (ScenarioUnit, SimulationState, Assignment, simulate_response_plan,
                        balance_response_plan, remove_incident_units, restore_incident_units,
                        requirement_satisfied_by_incident)
from cad_response_plans_v0141 import get_response_plan, load_response_plan_meta
from cad_event_config import load_event_plan_map
from cad_operations_v0141 import workflow_dot, supplemental_options, load_supplemental_descriptions
from test_v014_operations import OperationsShim, start_ops
from test_v013_workspaces import run_app


def unit(uid, typ, time=5, attrs=(), equipment=(), m=0):
    return ScenarioUnit(uid, typ, '421', '421', set(attrs), {e:1 for e in equipment}, m, time)


def test_explicit_paramedic_addition_does_not_credit_existing_afr():
    existing = unit('E421M', 'E', 3, ['HEAVY','ENGINE'], ['AFR1'], 1)
    extra = unit('E426M', 'E', 7, ['HEAVY','ENGINE'], ['AFR1'], 1)
    for name in ('FD-APP_1ALS_PROVIDER', 'FD-APP_1PARAMEDIC'):
        state = SimulationState(assignments=[Assignment(1,'E',existing.unit_id, sequence=1)])
        simulate_response_plan(name,[existing,extra],state=state,source_kind='Ad Hoc')
        assert state.consumed_units == {existing.unit_id,extra.unit_id}
        assert state.assignments[-1].requirement == 'AFR1'
        assert state.assignments[-1].source_kind == 'Ad Hoc'
        assert state.incident_history[-1]['Details'] == 'Added: E426M'
        simulate_response_plan(name,[existing,extra],state=state,source_kind='Ad Hoc')
        assert len(state.assignments) == 2
        assert state.incident_history[-1]['Details'] == 'No new units recommended.'


def test_paramedic_first_group_still_prefers_eligible_chase_car_within_ten_minutes():
    a = unit('ALS401', 'ALS', 8, m=1)
    b = unit('E426M','E',2,equipment=['AFR1'],m=1)
    result = simulate_response_plan('FD-APP_1ALS_PROVIDER',[a,b],source_kind='Ad Hoc')
    assert result.consumed_units == {'ALS401'}
    a.test_time_minutes = 11
    result = simulate_response_plan('FD-APP_1ALS_PROVIDER',[a,b],source_kind='Ad Hoc')
    assert result.consumed_units == {'E426M'}


def test_bariatric_is_available_as_ops_override_not_a_raw_flag_change():
    name = 'FD-APP_1BU'
    assert get_response_plan(name).is_ad_hoc is False
    assert name in supplemental_options(load_response_plan_meta(),load_supplemental_descriptions())
    state = simulate_response_plan(name,[unit('BU421','BU')],source_kind='Ad Hoc')
    assert state.consumed_units == {'BU421'}


def test_removal_revokes_skill_and_excludes_then_restores_candidate():
    med = unit('M421','M',m=1)
    eng = unit('E421M','E',equipment=['AFR1'],m=1)
    state = SimulationState(assignments=[Assignment(1,'M',med.unit_id),Assignment(2,'E',eng.unit_id)])
    assert requirement_satisfied_by_incident('ALS_SKILL',state,[med,eng])[0]
    assert remove_incident_units(state,['M421','NOT_ASSIGNED']) == ['M421']
    assert not requirement_satisfied_by_incident('ALS_SKILL',state,[med,eng])[0]
    assert state.excluded_units == {'M421'}
    simulate_response_plan('FD-APP_1M',[med,eng],state=state,source_kind='Ad Hoc')
    assert state.consumed_units == {'E421M'}
    assert restore_incident_units(state,['M421']) == ['M421']
    simulate_response_plan('FD-APP_1M',[med,eng],state=state,source_kind='Ad Hoc')
    assert state.consumed_units == {'E421M','M421'}
    assert remove_incident_units(state,['M421'],return_to_pool=True) == ['M421']
    assert not state.excluded_units
    simulate_response_plan('FD-APP_1M',[med,eng],state=state,source_kind='Ad Hoc')
    assert state.consumed_units == {'E421M','M421'}


def house_units():
    return [unit(f'E{n}','E',i+2,['ENGINE','HEAVY']) for i,n in enumerate([401,402,403,404,421,426])] + [
        unit('R421','R',5,['RESCUE','HEAVY']), unit('T421','T',6,['TRUCK','HEAVY']), unit('TL425','TL',7,['TRUCK','HEAVY']),
        unit('M421','M',5,['MEDIC','TRANSPORT'],m=1),unit('A421','A',4,['AMBULANCE','TRANSPORT']),
        unit('ALS401','ALS',5,['CHASE CAR'],m=1),unit('BC401','BC',5,['COUNTY','COMMAND BC']),unit('BC402','BC',6,['COUNTY','COMMAND BC']),unit('SAF403','SAF',7)]


def test_alarm_to_house_balance_credits_existing_engines_once_and_is_idempotent():
    units = house_units()
    for start in ('ARES','ACOM'):
        state = simulate_response_plan(start,units)
        existing = set(state.consumed_units)
        assert existing
        balance_response_plan('FHOU',units,state)
        assert existing <= state.consumed_units
        assert len(state.assignments) == len(state.consumed_units)
        assert sum(u.unit_type == 'E' and u.unit_id in state.consumed_units for u in units) == 4
        assert sum(u.unit_type in ('T','TL') and u.unit_id in state.consumed_units for u in units) == 2
        assert any('BALANCE retained' in t for t in state.trace)
        assert state.applied_plans[-1] == ('Balance','FHOU')
        before = set(state.consumed_units)
        balance_response_plan('FHOU',units,state)
        assert state.consumed_units == before
    assert get_response_plan('FHOU').is_balance_enabled == 0


def test_workflow_compact_layout_and_complete_edges():
    alpha = get_response_plan('ALPHA')
    compact = workflow_dot(alpha)
    full = workflow_dot(alpha,compact=False)
    assert 'ranksep="0.23"' in compact and 'ranksep="0.45"' in full
    assert 'rankdir=LR' in workflow_dot(get_response_plan('ARES'))
    assert [x for x in compact.splitlines() if ' -> ' in x] == [x for x in full.splitlines() if ' -> ' in x]
    if shutil.which('dot'):
        def dims(d):
            out = subprocess.run(['dot','-Tplain'],input=d,text=True,capture_output=True,check=True).stdout.splitlines()[0].split()
            return float(out[2]),float(out[3])
        cw,ch = dims(compact); fw,fh = dims(full)
        assert cw<fw and ch<fh


def test_operations_reclassifies_releases_and_restores_on_actual_page(monkeypatch):
    shim=OperationsShim()
    start_ops(shim,'ARES')
    shim.session_state['units_in_service_v070_ops']=[u.unit_id for u in house_units() if u.unit_id != 'T421'] + ['TL421','TT425M','E435','RE433','R421','BU421','EMS401','SAF401']
    run_app(monkeypatch,shim,'Operations','Scenarios')
    assert not shim.errors,shim.errors
    incident=shim.session_state['incident_v010_ops']; existing=set(incident['state'].consumed_units)
    assert existing
    shim.session_state['balance_event_v0141_ARES_ops']='FHOU'
    shim.clicked={'apply_balance_v0141_ops'}
    run_app(monkeypatch,shim,'Operations','Scenarios')
    assert not shim.errors,shim.errors
    assert incident['event_type']=='FHOU' and incident['initial_response_plan']=='ARES' and incident['current_response_plan']=='FHOU'
    assert existing < incident['state'].consumed_units
    assert incident['current_alarm_level']==1
    assert 'Retained' in incident['action_notice']
    assert any(x['Action']=='Change Event Type' for x in incident['state'].incident_history)
    shim.clicked.clear()
    run_app(monkeypatch,shim,'Operations','Scenarios')
    assert '2nd Alarm' in shim.selectors['Escalate to']
    assert shim.buttons['Run Initial Dispatch']
    uid=next(iter(existing))
    key=next(k for k in shim.session_state if k.startswith('remove_units_v0141_') and uid in k and all(a.unit_id in k for a in incident['state'].assignments))
    shim.session_state[key]=[uid];shim.clicked={'apply_remove_v0141_ops'}
    run_app(monkeypatch,shim,'Operations','Scenarios')
    assert not shim.errors,shim.errors
    assert uid not in incident['state'].consumed_units and uid in incident['state'].excluded_units
    shim.clicked.clear();run_app(monkeypatch,shim,'Operations','Scenarios')
    shim.session_state[f'restore_units_v0141_{uid}_ops']=[uid];shim.clicked={'apply_restore_v0141_ops'}
    run_app(monkeypatch,shim,'Operations','Scenarios')
    assert not shim.errors,shim.errors
    assert uid not in incident['state'].excluded_units and uid not in incident['state'].consumed_units


def test_operations_paramedic_no_op_has_feedback(monkeypatch):
    shim=OperationsShim(); start_ops(shim,'ARES')
    shim.session_state['units_in_service_v070_ops']=['E421']
    run_app(monkeypatch,shim,'Operations','Scenarios')
    assert not shim.errors
    incident=shim.session_state['incident_v010_ops']
    shim.session_state['supplemental_plan_v014_ops']='FD-APP_1ALS_PROVIDER'
    shim.clicked={'apply_ad_hoc_v010_ops'}
    run_app(monkeypatch,shim,'Operations','Scenarios')
    assert not shim.errors
    assert 'No new eligible unit' in incident['action_notice']
