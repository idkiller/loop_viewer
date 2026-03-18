from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class ConnectType(IntEnum):
    UNKNOWN = 0
    INLET = 1
    OUTLET = 2
    INTERNAL = 3
    ZONE_NODE = 4
    SENSOR = 5
    ACTUATOR = 6
    OUTSIDE_AIR = 7
    RELIEF_AIR = 8
    ZONE_INLET = 9
    ZONE_RETURN = 10
    ZONE_EXHAUST = 11
    SETPOINT = 12
    ELECTRIC = 13
    OUTSIDE_AIR_REFERENCE = 14


@dataclass(slots=True)
class NodeRecord:
    number: int
    name: str
    fluid_type: str = ""
    reference_count: int = 0
    is_eliminated: bool = False
    may_use_as_origin: bool = True


@dataclass(slots=True)
class NodeConnection:
    is_parent: bool
    node_name: str
    object_type: str
    object_name: str
    connection_type: str
    fluid_stream: int
    node_number: int = 0
    connection_type_num: ConnectType = ConnectType.UNKNOWN
    used_in_connect: bool = False
    is_outlet: bool = False
    is_examined: bool = False
    component_id: str | None = None
    is_matched_exhaust: bool = False
    source: str = ""


@dataclass(slots=True)
class AirLoopConnection:
    is_supply: bool
    loop_name: str
    zone_equipment_node_name: str
    air_loop_node_name: str
    zone_equipment_node_number: int = 0
    air_loop_node_number: int = 0


@dataclass(slots=True)
class LoopConnection:
    is_plant: bool
    is_supply: bool
    loop_name: str
    outlet_node_name: str
    inlet_node_name: str
    inlet_node_number: int = 0
    outlet_node_number: int = 0


@dataclass(slots=True)
class ControlledZoneInlet:
    zone_name: str
    supply_inlet_node_name: str
    sd_sys_cool_node_name: str
    supply_inlet_node_number: int = 0
    sd_sys_cool_node_number: int = 0
    is_defined_sd_sys_cool: bool = False


@dataclass(slots=True)
class ControlledZoneExhaust:
    zone_name: str
    exhaust_node_name: str
    exhaust_node_number: int = 0


@dataclass(slots=True)
class BndData:
    nodes: dict[int, NodeRecord] = field(default_factory=dict)
    node_name_to_number: dict[str, int] = field(default_factory=dict)
    node_connections: list[NodeConnection] = field(default_factory=list)
    air_loop_connections: list[AirLoopConnection] = field(default_factory=list)
    loop_connections: list[LoopConnection] = field(default_factory=list)
    controlled_zone_inlets: list[ControlledZoneInlet] = field(default_factory=list)
    controlled_zone_exhausts: list[ControlledZoneExhaust] = field(default_factory=list)


@dataclass(slots=True)
class Component:
    component_id: str
    object_name: str
    object_type: str
    fluid_stream: int
    incoming: list[str] = field(default_factory=list)
    outgoing: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Connection:
    connection_id: str
    node_number: int
    node_name: str
    from_component_id: str
    to_component_id: str


@dataclass(slots=True)
class Loop:
    loop_id: str
    name: str
    kind: str
    origin_component_id: str
    component_ids: list[str]
    connection_ids: list[str]


@dataclass(slots=True)
class LoopCollection:
    components: dict[str, Component]
    connections: dict[str, Connection]
    loops: list[Loop]
    unassigned_component_ids: list[str]
