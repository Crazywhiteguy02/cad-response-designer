"""Field-facing presentation helpers. Never changes imported CAD plan semantics."""
from __future__ import annotations
import csv
import json
from pathlib import Path
import textwrap
import pandas as pd
from cad_response_plans_v0141 import get_response_plan, alarm_levels_for_event
from cad_requirements import REQUIREMENTS

BASE_DIR = Path(__file__).resolve().parent
AREA_LABEL = "Area (First Due)"
OPS_SUPPLEMENTAL_EXCEPTIONS = {"FD-APP_1BU"}  # Operations-approved supplemental simulation; imported flag remains unchanged.
OPS_UNIT_COLUMNS = ["Unit ID", "Unit Type", AREA_LABEL, "Equipment", "M Skills", "Vehicle Delay (sec)", "Test Time (min)"]

def condition_label(condition_id, name):
    return f"Condition {condition_id} - {name}"


def load_supplemental_descriptions():
    path = BASE_DIR / "operations_supplemental_plans.csv"
    if not path.exists():
        path = BASE_DIR / "data" / path.name
    with path.open(encoding="utf-8", newline="") as file:
        return {r["plan_name"]: r["description"] for r in csv.DictReader(file)}


def supplemental_options(meta, descriptions):
    known = set(meta["resp_plan_name"])
    eligible = set(meta.loc[meta["is_ad_hoc"], "resp_plan_name"]) | (OPS_SUPPLEMENTAL_EXCEPTIONS & known)
    return sorted((p for p in descriptions if p in eligible), key=lambda p: (descriptions[p].casefold(), p))


def ordinal(n):
    n = int(n)
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def alarm_label(level):
    return f"{ordinal(level)} Alarm"


def alarm_chain(event, current, target, alarms, plan_names):
    """Return ordered cumulative levels, never skip a missing/unavailable level."""
    by_level = {int(r["alarm_level"]): r for r in alarm_levels_for_event(event, alarms)}
    if int(target) <= int(current):
        raise ValueError("Select a higher alarm level.")
    chain = []
    for level in range(int(current) + 1, int(target) + 1):
        row = by_level.get(level)
        if row is None:
            raise ValueError(f"{alarm_label(level)} is not configured for this Event Type.")
        if row["response_plan"] not in plan_names:
            raise ValueError(f"{alarm_label(level)} references a response plan missing from the imported library.")
        chain.append(row)
    return chain


def area_station_lookup(catalog, stations):
    """Use actual station ID if available; otherwise accept only unambiguous CAD area-to-station mappings."""
    known = set(stations["cad_station_id"].astype(str))
    mapping = {}
    for area, group in catalog.groupby("beat", dropna=False):
        area = str(area).strip()
        if not area:
            continue
        if area in known:
            mapping[area] = area
        else:
            matches = {str(x).strip() for x in group["station_id"] if str(x).strip()} & known
            if len(matches) == 1:
                mapping[area] = next(iter(matches))
    return mapping


def field_unit_frame(frame):
    visible = frame.rename(columns={"Beat": AREA_LABEL})
    return visible[OPS_UNIT_COLUMNS].copy()


def merge_field_unit_edits(original, visible, area_to_station):
    """Keep hidden CAD attributes and vehicle IDs immutable; retain distinct station when area unchanged."""
    result = original.copy().set_index("Unit ID", drop=False)
    unresolved = []
    editable = ["Equipment", "M Skills", "Vehicle Delay (sec)", "Test Time (min)"]
    for _, row in visible.iterrows():
        uid = row["Unit ID"]
        if uid not in result.index:
            continue
        area = str(row[AREA_LABEL] or "").strip()
        if area != str(result.at[uid, "Beat"]):
            result.at[uid, "Beat"] = area
            result.at[uid, "Station"] = area_to_station.get(area, "")
            if not result.at[uid, "Station"]:
                unresolved.append(uid)
        for col in editable:
            result.at[uid, col] = row[col]
    return result.reset_index(drop=True), unresolved


# Known field-facing terms. Unknown CAD codes remain literal rather than guessed.
NAMES = {"E":"Engine", "T":"Truck", "TL":"Tower", "TT":"Tiller", "R":"Rescue", "M":"Medic unit", "A":"Ambulance", "BC":"Battalion chief", "BCCNTY":"County BC", "BCCITY":"City BC", "EMS":"EMS supervisor", "EMS COUNTY":"County EMS supervisor", "ALS CHASE CAR":"ALS chase car", "CHASE CAR":"Chase car", "SUPPRESSION UNIT":"Suppression unit", "ALS_SKILL":"Paramedic", "AFR1":"AFR1-equipped unit", "AFR2":"AFR2-equipped unit", "K":"Tanker", "SAF":"Safety officer"}


def requirement_label(alt):
    req = REQUIREMENTS.get(alt.requirement)
    label = NAMES.get(alt.requirement, alt.requirement)
    count = alt.quantity
    if req and len(req.lines) == 1:
        line = req.lines[0]
        count *= line.quantity
    # Quantity in the definition and plan multiplier are both used by the engine.
    result = f"{count} × {label}"
    if alt.max_route is not None and alt.max_route > 0:
        result += f" (within {alt.max_route:g} min)"
    return result


def nested_plan_names(name, items_df, meta_df):
    known = set(meta_df["resp_plan_name"])
    visited = {name}
    pending = [name]
    output = []
    while pending:
        plan = get_response_plan(pending.pop(0), items_df, meta_df)
        for item in plan.items.values():
            ref = item.plan_ref
            if item.item_type == 3 and ref in known and ref not in visited:
                visited.add(ref)
                output.append(ref)
                pending.append(ref)
    return output


def workflow_dot(plan, *, compact=True):
    """Readable directed graph from the same PlanItem objects the simulator consumes.

    Collapse only connectors with an unambiguous next step, as the engine does.
    Preserve all conditional and group success/failure edges; never flatten OR into AND.
    """
    def q(text):
        return json.dumps(str(text), ensure_ascii=False)
    def target(node):
        seen = set()
        while node and node in plan.items and plan.items[node].item_type == 0 and node not in seen:
            seen.add(node)
            node = plan.items[node].next_item_id
        return "end" if not node else f"n{node}"
    def wrap(text, width=34):
        return "\n".join(textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False))
    direction = "LR" if compact and len(plan.items) <= 4 and all(len(i.alternatives) <= 3 for i in plan.items.values()) else "TB"
    spacing = 'pad="0.06", nodesep="0.19", ranksep="0.23"' if compact else 'pad="0.22", nodesep="0.34", ranksep="0.45"'
    font = 11 if compact else 13
    margins = "0.09,0.06" if compact else "0.18,0.12"
    lines = ['digraph Response {', f'graph [rankdir={direction}, bgcolor="transparent", {spacing}, fontname="Arial", splines=polyline];', f'node [shape=box, style="rounded,filled", fontname="Arial", fontsize={font}, margin="{margins}", color="#A5B8D1", fillcolor="#F2F6FC", fontcolor="#011340"];', f'edge [fontname="Arial", fontsize={font-2}, color="#72839A", fontcolor="#425466", arrowsize=0.6];', 'start [label="Start recommendation", fillcolor="#011340", fontcolor="white", color="#011340"];', 'end [label="Recommendation complete", fillcolor="#011340", fontcolor="white", color="#011340"];']
    lines.append(f'start -> {target(min(plan.items) if plan.items else 0)};')
    for node, item in sorted(plan.items.items()):
        if item.item_type == 0 and target(node) != f"n{node}":
            continue
        labels = [requirement_label(a) for a in item.alternatives]
        if item.item_type == 1:
            # Alternatives are distinct choices, not separate resource requests.
            header = "Recommend one of" if len(labels) > 1 else "Recommend"
            # Keep OR alternatives compact without removing their order or individual limits.
            if len(labels) > 3 and all(a.startswith("1 × ") for a in labels):
                alternatives = " OR ".join(a[4:] for a in labels)
                label = "Recommend 1 of\n" + wrap(alternatives, 42)
            else:
                label = header + "\n" + "\nOR ".join(wrap(a) for a in labels) if labels else "Requirement group (empty)"
            attrs = 'fillcolor="#EDF4FF", color="#0162E8"'
        elif item.item_type == 2:
            label = "Already on incident?\n" + wrap(labels[0] if labels else "Condition not defined")
            if item.cond_type != 1 or item.param_name or item.unit_statuses:
                label += "\nCheck configuration"
            attrs = 'shape=diamond, style=filled, fillcolor="#FFF5DA", color="#BA8A25", margin="0.07,0.04"' if compact else 'shape=diamond, style=filled, fillcolor="#FFF5DA", color="#BA8A25", margin="0.11,0.06"'
        elif item.item_type == 3:
            label = "Run related response plan\n" + wrap(item.plan_ref or "Not specified")
            attrs = 'shape=box, peripheries=2, fillcolor="#E9F7FA", color="#329EB5"'
        elif item.item_type == 0:
            label, attrs = "Continue / no action", 'fillcolor="#F2F4F6"'
        else:
            label, attrs = f"Unsupported step type {item.item_type}", 'fillcolor="#FFF0E6"'
        lines.append(f'n{node} [label={q(label)}, {attrs}];')
        if item.item_type in (0, 3):
            lines.append(f'n{node} -> {target(item.next_item_id)};')
        else:
            yes, no = target(item.success_item_id), target(item.failure_item_id)
            if yes == no:
                lines.append(f'n{node} -> {yes};')
            else:
                positive, negative = ("Yes", "No") if item.item_type == 2 else ("Satisfied", "Not satisfied")
                lines.extend([f'n{node} -> {yes} [label={q(positive)}, color="#237D65"];', f'n{node} -> {no} [label={q(negative)}, color="#B07127"];'])
    for item in plan.items.values():
        for dest in (item.success_item_id, item.failure_item_id):
            if dest and dest not in plan.items:
                lines.append(f'n{dest} [label={q(f"Missing step {dest}")}, fillcolor="#FFF0E6"];')
    lines.append('}')
    return '\n'.join(lines)
