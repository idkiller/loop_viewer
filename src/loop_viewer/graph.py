from __future__ import annotations

from collections import deque
from copy import deepcopy
from pathlib import Path

from .models import BndData, Component, ConnectType, Connection, Loop, LoopCollection, NodeConnection
from .parser import lookup_connect_type, parse_bnd


def load_loop_collection(path: str | Path) -> LoopCollection:
    return build_loop_collection(parse_bnd(path))


def build_loop_collection(bnd: BndData) -> LoopCollection:
    working = deepcopy(bnd)
    _hydrate_node_connections(working)
    _set_zone_inlets_outlets(working)
    components = _objects_to_components(working)
    _classify_node_connections(working)
    _check_loop_connections(working)
    connections = _node_to_connections(working)
    loops = _extract_loops(working, components, connections)
    assigned = {component_id for loop in loops for component_id in loop.component_ids}
    unassigned = sorted(component_id for component_id in components if component_id not in assigned)
    return LoopCollection(
        components=components,
        connections=connections,
        loops=loops,
        unassigned_component_ids=unassigned,
    )


def _hydrate_node_connections(bnd: BndData) -> None:
    for node_connection in bnd.node_connections:
        node_connection.node_number = bnd.node_name_to_number.get(node_connection.node_name.upper(), 0)
        node_connection.connection_type_num = lookup_connect_type(node_connection.connection_type)


def _set_zone_inlets_outlets(bnd: BndData) -> None:
    next_fluid_stream = max((connection.fluid_stream for connection in bnd.node_connections), default=0)

    original_connections = list(bnd.node_connections)
    for node_connection in original_connections:
        if node_connection.is_parent or node_connection.connection_type_num != ConnectType.ZONE_RETURN:
            continue

        for zone_inlet in bnd.controlled_zone_inlets:
            if zone_inlet.zone_name.upper() != node_connection.object_name.upper():
                continue
            if not zone_inlet.is_defined_sd_sys_cool:
                continue

            zone_inlet_connection = _find_node_connection(
                bnd.node_connections,
                is_parent=False,
                connection_type=ConnectType.ZONE_INLET,
                node_number=zone_inlet.supply_inlet_node_number,
            )
            if zone_inlet_connection is None:
                continue

            next_fluid_stream += 1
            bnd.node_connections.append(
                NodeConnection(
                    is_parent=False,
                    node_name=node_connection.node_name,
                    object_type=node_connection.object_type,
                    object_name=node_connection.object_name,
                    connection_type="Outlet",
                    fluid_stream=next_fluid_stream,
                    node_number=node_connection.node_number,
                    connection_type_num=ConnectType.OUTLET,
                    source="SYNTHETIC_ZONE_AIRLOOP_OUTLET",
                )
            )
            bnd.node_connections.append(
                NodeConnection(
                    is_parent=False,
                    node_name=zone_inlet_connection.node_name,
                    object_type=zone_inlet_connection.object_type,
                    object_name=zone_inlet_connection.object_name,
                    connection_type="Inlet",
                    fluid_stream=next_fluid_stream,
                    node_number=zone_inlet_connection.node_number,
                    connection_type_num=ConnectType.INLET,
                    source="SYNTHETIC_ZONE_AIRLOOP_INLET",
                )
            )

    zone_exhaust_candidates = list(bnd.node_connections)
    for node_connection in zone_exhaust_candidates:
        if node_connection.is_parent or node_connection.connection_type_num != ConnectType.ZONE_EXHAUST:
            continue

        equipment_inlet = _find_node_connection(
            bnd.node_connections,
            is_parent=True,
            connection_type=ConnectType.INLET,
            node_number=node_connection.node_number,
        )
        if equipment_inlet is None:
            node = bnd.nodes.get(node_connection.node_number)
            if node is not None:
                node.may_use_as_origin = False
            continue

        equipment_outlet = _find_matching_parent_outlet(
            bnd.node_connections,
            object_name=equipment_inlet.object_name,
            fluid_stream=equipment_inlet.fluid_stream,
        )
        if equipment_outlet is None:
            continue

        is_unique_inlet = _find_node_connection(
            bnd.node_connections,
            is_parent=False,
            connection_type=ConnectType.INLET,
            node_number=equipment_outlet.node_number,
        ) is None
        if not is_unique_inlet:
            continue

        next_fluid_stream += 1
        bnd.node_connections.append(
            NodeConnection(
                is_parent=False,
                node_name=node_connection.node_name,
                object_type=node_connection.object_type,
                object_name=node_connection.object_name,
                connection_type="Outlet",
                fluid_stream=next_fluid_stream,
                node_number=node_connection.node_number,
                connection_type_num=ConnectType.OUTLET,
                is_outlet=True,
                is_examined=True,
                is_matched_exhaust=True,
                source="SYNTHETIC_ZONE_EQUIPMENT_OUTLET",
            )
        )
        bnd.node_connections.append(
            NodeConnection(
                is_parent=False,
                node_name=equipment_outlet.node_name,
                object_type=node_connection.object_type,
                object_name=node_connection.object_name,
                connection_type="Inlet",
                fluid_stream=next_fluid_stream,
                node_number=equipment_outlet.node_number,
                connection_type_num=ConnectType.INLET,
                is_outlet=False,
                is_examined=True,
                source="SYNTHETIC_ZONE_EQUIPMENT_INLET",
            )
        )


def _objects_to_components(bnd: BndData) -> dict[str, Component]:
    components: dict[str, Component] = {}
    component_keys: dict[tuple[str, str, int], str] = {}
    counter = 0

    for node_connection in bnd.node_connections:
        if node_connection.is_parent:
            continue

        key = (
            node_connection.object_name.upper(),
            node_connection.object_type.upper(),
            node_connection.fluid_stream,
        )
        component_id = component_keys.get(key)
        if component_id is None:
            counter += 1
            component_id = f"component-{counter}"
            component_keys[key] = component_id
            components[component_id] = Component(
                component_id=component_id,
                object_name=node_connection.object_name,
                object_type=node_connection.object_type,
                fluid_stream=node_connection.fluid_stream,
            )
        node_connection.component_id = component_id

    return components


def _classify_node_connections(bnd: BndData) -> None:
    for node_connection in bnd.node_connections:
        if node_connection.is_parent:
            node_connection.is_examined = False
            continue

        if node_connection.connection_type_num in {ConnectType.OUTLET, ConnectType.RELIEF_AIR, ConnectType.OUTSIDE_AIR}:
            node_connection.is_outlet = True
            node_connection.is_examined = True
        elif node_connection.connection_type_num == ConnectType.INLET:
            node_connection.is_outlet = False
            node_connection.is_examined = True
        else:
            node_connection.is_examined = False


def _check_loop_connections(bnd: BndData) -> None:
    for air_loop_connection in bnd.air_loop_connections:
        _alias_node(
            bnd,
            eliminate_node_number=air_loop_connection.zone_equipment_node_number,
            replacement_node_number=air_loop_connection.air_loop_node_number,
        )

    for loop_connection in bnd.loop_connections:
        _alias_node(
            bnd,
            eliminate_node_number=loop_connection.inlet_node_number,
            replacement_node_number=loop_connection.outlet_node_number,
        )


def _node_to_connections(bnd: BndData) -> dict[str, Connection]:
    deduped: dict[tuple[str, str, int], Connection] = {}

    for outlet_connection in bnd.node_connections:
        if not outlet_connection.is_examined or not outlet_connection.is_outlet:
            continue
        if outlet_connection.component_id is None:
            continue

        current_node_number = outlet_connection.node_number
        current_node_name = _node_name(bnd, current_node_number, fallback=outlet_connection.node_name)

        for inlet_connection in bnd.node_connections:
            if not inlet_connection.is_examined or inlet_connection.is_outlet:
                continue
            if inlet_connection.component_id is None:
                continue
            if inlet_connection.node_number != current_node_number:
                continue
            if outlet_connection.component_id == inlet_connection.component_id:
                continue

            deduped[(outlet_connection.component_id, inlet_connection.component_id, current_node_number)] = Connection(
                connection_id="",
                node_number=current_node_number,
                node_name=current_node_name,
                from_component_id=outlet_connection.component_id,
                to_component_id=inlet_connection.component_id,
            )

    final_connections: dict[str, Connection] = {}
    for index, connection in enumerate(deduped.values(), start=1):
        connection.connection_id = f"connection-{index}"
        final_connections[connection.connection_id] = connection

    return final_connections


def _extract_loops(
    bnd: BndData,
    components: dict[str, Component],
    connections: dict[str, Connection],
) -> list[Loop]:
    outgoing: dict[str, list[str]] = {component_id: [] for component_id in components}
    for connection_id, connection in connections.items():
        outgoing[connection.from_component_id].append(connection_id)
        components[connection.from_component_id].outgoing.append(connection_id)
        components[connection.to_component_id].incoming.append(connection_id)

    loops: list[Loop] = []
    used_signatures: set[tuple[str, str, str]] = set()

    for loop_name, origin_component_id in _air_loop_origins(bnd):
        signature = ("air", loop_name, origin_component_id)
        if signature not in used_signatures:
            used_signatures.add(signature)
            loops.append(_build_loop("air", loop_name, origin_component_id, outgoing, connections))

    for loop_name, kind, origin_component_id in _water_loop_origins(bnd):
        signature = (kind, loop_name, origin_component_id)
        if signature not in used_signatures:
            used_signatures.add(signature)
            loops.append(_build_loop(kind, loop_name, origin_component_id, outgoing, connections))

    for zone_name, origin_component_id in _zone_loop_origins(bnd):
        signature = ("zone", zone_name, origin_component_id)
        if signature not in used_signatures:
            used_signatures.add(signature)
            loops.append(_build_loop("zone", zone_name, origin_component_id, outgoing, connections))

    return loops


def _build_loop(
    kind: str,
    name: str,
    origin_component_id: str,
    outgoing: dict[str, list[str]],
    connections: dict[str, Connection],
) -> Loop:
    queue = deque([origin_component_id])
    visited_components: set[str] = set()
    visited_connections: set[str] = set()

    while queue:
        component_id = queue.popleft()
        if component_id in visited_components:
            continue
        visited_components.add(component_id)

        for connection_id in outgoing.get(component_id, []):
            visited_connections.add(connection_id)
            next_component = connections[connection_id].to_component_id
            if next_component not in visited_components:
                queue.append(next_component)

    return Loop(
        loop_id=f"{kind}:{name}",
        name=name,
        kind=kind,
        origin_component_id=origin_component_id,
        component_ids=sorted(visited_components),
        connection_ids=sorted(visited_connections),
    )


def _air_loop_origins(bnd: BndData) -> list[tuple[str, str]]:
    origins: list[tuple[str, str]] = []
    for air_loop_connection in bnd.air_loop_connections:
        if air_loop_connection.is_supply:
            continue
        component_id = _find_origin_component_id(bnd, air_loop_connection.air_loop_node_number)
        if component_id is not None:
            origins.append((air_loop_connection.loop_name, component_id))
    return origins


def _water_loop_origins(bnd: BndData) -> list[tuple[str, str, str]]:
    origins: list[tuple[str, str, str]] = []
    for loop_connection in bnd.loop_connections:
        if loop_connection.is_supply:
            continue
        component_id = _find_origin_component_id(bnd, loop_connection.outlet_node_number)
        if component_id is None:
            continue
        kind = "plant" if loop_connection.is_plant else "condenser"
        origins.append((loop_connection.loop_name, kind, component_id))
    return origins


def _zone_loop_origins(bnd: BndData) -> list[tuple[str, str]]:
    origins: list[tuple[str, str]] = []
    for zone_exhaust in bnd.controlled_zone_exhausts:
        if zone_exhaust.exhaust_node_number == 0:
            continue
        node = bnd.nodes.get(zone_exhaust.exhaust_node_number)
        if node is not None and not node.may_use_as_origin:
            continue
        component_id = _find_origin_component_id(bnd, zone_exhaust.exhaust_node_number)
        if component_id is not None:
            origins.append((zone_exhaust.zone_name, component_id))
    return origins


def _find_origin_component_id(bnd: BndData, node_number: int) -> str | None:
    for node_connection in bnd.node_connections:
        if node_connection.is_examined and not node_connection.is_outlet and node_connection.node_number == node_number:
            return node_connection.component_id
    return None


def _find_node_connection(
    node_connections: list[NodeConnection],
    *,
    is_parent: bool,
    connection_type: ConnectType,
    node_number: int,
) -> NodeConnection | None:
    for node_connection in node_connections:
        if node_connection.is_parent != is_parent:
            continue
        if node_connection.connection_type_num != connection_type:
            continue
        if node_connection.node_number != node_number:
            continue
        return node_connection
    return None


def _find_matching_parent_outlet(
    node_connections: list[NodeConnection],
    *,
    object_name: str,
    fluid_stream: int,
) -> NodeConnection | None:
    for node_connection in node_connections:
        if not node_connection.is_parent:
            continue
        if node_connection.connection_type_num != ConnectType.OUTLET:
            continue
        if node_connection.object_name.upper() != object_name.upper():
            continue
        if node_connection.fluid_stream != fluid_stream:
            continue
        return node_connection
    return None


def _alias_node(bnd: BndData, *, eliminate_node_number: int, replacement_node_number: int) -> None:
    if eliminate_node_number == 0 or replacement_node_number == 0:
        return
    if eliminate_node_number == replacement_node_number:
        return

    eliminate_node = bnd.nodes.get(eliminate_node_number)
    replacement_node = bnd.nodes.get(replacement_node_number)
    if eliminate_node is None or replacement_node is None:
        return

    eliminate_node.is_eliminated = True
    replacement_node.name = f"{replacement_node.name}/{eliminate_node.name}"

    for node_connection in bnd.node_connections:
        if node_connection.node_number == eliminate_node_number:
            node_connection.node_number = replacement_node_number


def _node_name(bnd: BndData, node_number: int, *, fallback: str = "") -> str:
    node = bnd.nodes.get(node_number)
    if node is None:
        return fallback
    return node.name
