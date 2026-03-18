from __future__ import annotations

import csv
from pathlib import Path

from .models import (
    AirLoopConnection,
    BndData,
    ConnectType,
    ControlledZoneExhaust,
    ControlledZoneInlet,
    LoopConnection,
    NodeConnection,
    NodeRecord,
)


def parse_bnd(path: str | Path) -> BndData:
    bnd = BndData()
    path = Path(path)

    with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("!"):
                continue

            fields = _parse_csv_line(raw_line)
            if not fields:
                continue

            record_type = _normalize(fields[0])

            if record_type == "#NODES":
                continue
            if record_type == "NODE":
                _parse_node(bnd, fields)
                continue
            if record_type == "NON-PARENT NODE CONNECTION":
                bnd.node_connections.append(_parse_node_connection(fields, is_parent=False))
                continue
            if record_type == "PARENT NODE CONNECTION":
                bnd.node_connections.append(_parse_node_connection(fields, is_parent=True))
                continue
            if record_type == "AIRLOOP RETURN CONNECTIONS":
                bnd.air_loop_connections.append(_parse_air_loop_connection(bnd, fields, is_supply=False))
                continue
            if record_type == "AIRLOOP SUPPLY CONNECTIONS":
                bnd.air_loop_connections.append(_parse_air_loop_connection(bnd, fields, is_supply=True))
                continue
            if record_type == "PLANT LOOP SUPPLY CONNECTION":
                bnd.loop_connections.append(_parse_loop_connection(bnd, fields, is_plant=True, is_supply=True))
                continue
            if record_type == "PLANT LOOP RETURN CONNECTION":
                bnd.loop_connections.append(_parse_loop_connection(bnd, fields, is_plant=True, is_supply=False))
                continue
            if record_type == "CONDENSER LOOP SUPPLY CONNECTION":
                bnd.loop_connections.append(_parse_loop_connection(bnd, fields, is_plant=False, is_supply=True))
                continue
            if record_type == "CONDENSER LOOP RETURN CONNECTION":
                bnd.loop_connections.append(_parse_loop_connection(bnd, fields, is_plant=False, is_supply=False))
                continue
            if record_type == "CONTROLLED ZONE INLET":
                bnd.controlled_zone_inlets.append(_parse_controlled_zone_inlet(bnd, fields))
                continue
            if record_type == "CONTROLLED ZONE EXHAUST":
                bnd.controlled_zone_exhausts.append(_parse_controlled_zone_exhaust(bnd, fields))
                continue

    return bnd


def lookup_connect_type(connection_type: str) -> ConnectType:
    value = _normalize(connection_type)
    mapping = {
        "INLET": ConnectType.INLET,
        "OUTLET": ConnectType.OUTLET,
        "INTERNAL": ConnectType.INTERNAL,
        "ZONENODE": ConnectType.ZONE_NODE,
        "SENSOR": ConnectType.SENSOR,
        "ACTUATOR": ConnectType.ACTUATOR,
        "OUTDOORAIR": ConnectType.OUTSIDE_AIR,
        "RELIEFAIR": ConnectType.RELIEF_AIR,
        "ZONEINLET": ConnectType.ZONE_INLET,
        "ZONERETURN": ConnectType.ZONE_RETURN,
        "ZONEEXHAUST": ConnectType.ZONE_EXHAUST,
        "SETPOINT": ConnectType.SETPOINT,
        "ELECTRIC": ConnectType.ELECTRIC,
        "OUTDOORAIRREFERENCE": ConnectType.OUTSIDE_AIR_REFERENCE,
    }
    return mapping.get(value, ConnectType.UNKNOWN)


def lookup_node_number(bnd: BndData, node_name: str) -> int:
    return bnd.node_name_to_number.get(_normalize(node_name), 0)


def _parse_csv_line(raw_line: str) -> list[str]:
    reader = csv.reader([raw_line], skipinitialspace=True)
    try:
        return [field.strip() for field in next(reader)]
    except StopIteration:
        return []


def _parse_node(bnd: BndData, fields: list[str]) -> None:
    number = _to_int(fields, 1)
    name = _get(fields, 2)
    fluid_type = _get(fields, 3)
    reference_count = _to_int(fields, 4)
    bnd.nodes[number] = NodeRecord(
        number=number,
        name=name,
        fluid_type=fluid_type,
        reference_count=reference_count,
    )
    bnd.node_name_to_number[_normalize(name)] = number


def _parse_node_connection(fields: list[str], *, is_parent: bool) -> NodeConnection:
    connection_type = _get(fields, 4)
    return NodeConnection(
        is_parent=is_parent,
        node_name=_get(fields, 1),
        object_type=_get(fields, 2),
        object_name=_get(fields, 3),
        connection_type=connection_type,
        fluid_stream=_to_int(fields, 5),
        source=_normalize(_get(fields, 0)),
    )


def _parse_air_loop_connection(bnd: BndData, fields: list[str], *, is_supply: bool) -> AirLoopConnection:
    zone_equipment_node_name = _get(fields, 4)
    air_loop_node_name = _get(fields, 6)
    return AirLoopConnection(
        is_supply=is_supply,
        loop_name=_get(fields, 2),
        zone_equipment_node_name=zone_equipment_node_name,
        air_loop_node_name=air_loop_node_name,
        zone_equipment_node_number=lookup_node_number(bnd, zone_equipment_node_name),
        air_loop_node_number=lookup_node_number(bnd, air_loop_node_name),
    )


def _parse_loop_connection(
    bnd: BndData,
    fields: list[str],
    *,
    is_plant: bool,
    is_supply: bool,
) -> LoopConnection:
    outlet_node_name = _get(fields, 2)
    inlet_node_name = _get(fields, 3)
    return LoopConnection(
        is_plant=is_plant,
        is_supply=is_supply,
        loop_name=_get(fields, 1),
        outlet_node_name=outlet_node_name,
        inlet_node_name=inlet_node_name,
        outlet_node_number=lookup_node_number(bnd, outlet_node_name),
        inlet_node_number=lookup_node_number(bnd, inlet_node_name),
    )


def _parse_controlled_zone_inlet(bnd: BndData, fields: list[str]) -> ControlledZoneInlet:
    supply_inlet_node_name = _get(fields, 3)
    sd_sys_cool_node_name = _get(fields, 4)
    sd_sys_cool_node_number = lookup_node_number(bnd, sd_sys_cool_node_name)
    return ControlledZoneInlet(
        zone_name=_get(fields, 2),
        supply_inlet_node_name=supply_inlet_node_name,
        sd_sys_cool_node_name=sd_sys_cool_node_name,
        supply_inlet_node_number=lookup_node_number(bnd, supply_inlet_node_name),
        sd_sys_cool_node_number=sd_sys_cool_node_number,
        is_defined_sd_sys_cool=sd_sys_cool_node_number > 0,
    )


def _parse_controlled_zone_exhaust(bnd: BndData, fields: list[str]) -> ControlledZoneExhaust:
    exhaust_node_name = _get(fields, 3)
    return ControlledZoneExhaust(
        zone_name=_get(fields, 2),
        exhaust_node_name=exhaust_node_name,
        exhaust_node_number=lookup_node_number(bnd, exhaust_node_name),
    )


def _normalize(value: str) -> str:
    return value.strip().upper()


def _get(fields: list[str], index: int) -> str:
    if index >= len(fields):
        return ""
    return fields[index].strip()


def _to_int(fields: list[str], index: int) -> int:
    try:
        return int(_get(fields, index))
    except ValueError:
        return 0
