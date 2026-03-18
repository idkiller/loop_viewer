from __future__ import annotations

import json
import re
from html import escape

from .models import Loop, LoopCollection


def render_html(loop_collection: LoopCollection, *, title: str = "Loop Viewer") -> str:
    view_model = _build_view_model(loop_collection)
    data_json = (
        json.dumps(view_model, ensure_ascii=False)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )
    sidebar_sections = _render_sidebar_sections(view_model["sidebar_groups"])

    return (
        "<!doctype html>\n"
        "<html lang=\"en\">\n"
        "<head>\n"
        "  <meta charset=\"utf-8\">\n"
        "  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"  <title>{escape(title)}</title>\n"
        f"  <style>{_css()}</style>\n"
        "</head>\n"
        "<body>\n"
        "  <div class=\"app\">\n"
        "    <aside class=\"sidebar\">\n"
        f"      <h1>{escape(title)}</h1>\n"
        "      <p>Select one loop to see its graph above and its components and connections below.</p>\n"
        f"      {sidebar_sections}\n"
        "    </aside>\n"
        "    <main class=\"workspace\">\n"
        "      <section class=\"panel graph-panel\">\n"
        "        <div class=\"panel-header\">\n"
        "          <div>\n"
        "            <div class=\"loop-kind\" id=\"loop-kind\">Loop</div>\n"
        "            <h2 id=\"loop-name\">No loop selected</h2>\n"
        "          </div>\n"
        "          <div class=\"loop-meta\" id=\"loop-meta\"></div>\n"
        "        </div>\n"
        "        <div class=\"legend\">The graph shows all components in the loop. Full names and connection details are shown in the inspector below.</div>\n"
        "        <div class=\"graph-shell\" id=\"graph-shell\"><div class=\"graph-empty\">No loop selected.</div></div>\n"
        "      </section>\n"
        "      <section class=\"panel inspector\">\n"
        "        <div class=\"inspector-toolbar\">\n"
        "          <div class=\"tabs\">\n"
        "            <button class=\"tab-button active\" data-tab=\"legend\" type=\"button\">Legend</button>\n"
        "            <button class=\"tab-button\" data-tab=\"components\" type=\"button\">Components</button>\n"
        "            <button class=\"tab-button\" data-tab=\"connections\" type=\"button\">Connections</button>\n"
        "            <button class=\"tab-button\" data-tab=\"details\" type=\"button\">Details</button>\n"
        "          </div>\n"
        "          <div class=\"panel-copy\" id=\"inspector-copy\">Color legend</div>\n"
        "        </div>\n"
        "        <div class=\"inspector-body\" id=\"inspector-body\"></div>\n"
        "      </section>\n"
        "    </main>\n"
        "  </div>\n"
        f"  <script id=\"loop-data\" type=\"application/json\">{data_json}</script>\n"
        f"  <script>{_script()}</script>\n"
        "</body>\n"
        "</html>\n"
    )


def _build_view_model(loop_collection: LoopCollection) -> dict:
    kind_order = ["air", "plant", "condenser", "zone"]
    label_map = {
        "air": "Air",
        "plant": "Plant",
        "condenser": "Condenser",
        "zone": "Zone",
    }

    loops = sorted(
        loop_collection.loops,
        key=lambda loop: (kind_order.index(loop.kind) if loop.kind in kind_order else len(kind_order), loop.name),
    )

    sidebar_groups: dict[str, dict] = {}
    loop_payloads = []

    for loop in loops:
        component_aliases = _build_component_aliases(loop_collection, loop)
        component_payloads = []

        for component_id in loop.component_ids:
            component = loop_collection.components[component_id]
            alias, short_type = component_aliases[component_id]
            component_payloads.append(
                {
                    "id": component_id,
                    "alias": alias,
                    "shortType": short_type,
                    "colorClass": _component_color_class(component.object_type, component.object_name),
                    "objectName": component.object_name,
                    "objectType": component.object_type,
                    "fluidStream": component.fluid_stream,
                    "incoming": [connection_id for connection_id in component.incoming if connection_id in loop.connection_ids],
                    "outgoing": [connection_id for connection_id in component.outgoing if connection_id in loop.connection_ids],
                }
            )

        component_lookup = {component["id"]: component for component in component_payloads}
        connection_payloads = []
        for connection_id in loop.connection_ids:
            connection = loop_collection.connections[connection_id]
            if connection.from_component_id not in component_lookup or connection.to_component_id not in component_lookup:
                continue
            connection_payloads.append(
                {
                    "id": connection_id,
                    "nodeName": connection.node_name,
                    "nodeNumber": connection.node_number,
                    "fromComponentId": connection.from_component_id,
                    "toComponentId": connection.to_component_id,
                }
            )

        sidebar_groups.setdefault(
            loop.kind,
            {"key": loop.kind, "label": label_map.get(loop.kind, loop.kind.title()), "loops": []},
        )["loops"].append(
            {
                "id": loop.loop_id,
                "name": loop.name,
                "componentCount": len(component_payloads),
                "connectionCount": len(connection_payloads),
            }
        )

        loop_payloads.append(
            {
                "id": loop.loop_id,
                "name": loop.name,
                "kind": loop.kind,
                "kindLabel": label_map.get(loop.kind, loop.kind.title()),
                "originComponentId": loop.origin_component_id,
                "originAlias": component_aliases.get(loop.origin_component_id, ("", ""))[0],
                "components": component_payloads,
                "connections": connection_payloads,
            }
        )

    ordered_groups = []
    for kind in kind_order:
        if kind not in sidebar_groups:
            continue
        group = sidebar_groups[kind]
        group["loops"].sort(key=lambda loop: loop["name"])
        group["count"] = len(group["loops"])
        ordered_groups.append(group)

    return {
        "sidebar_groups": ordered_groups,
        "loops": loop_payloads,
    }


def _build_component_aliases(loop_collection: LoopCollection, loop: Loop) -> dict[str, tuple[str, str]]:
    counters: dict[str, int] = {}
    aliases: dict[str, tuple[str, str]] = {}

    for component_id in loop.component_ids:
        component = loop_collection.components[component_id]
        alias_code, short_type = _component_kind(component.object_type, component.object_name)
        counters[alias_code] = counters.get(alias_code, 0) + 1
        aliases[component_id] = (f"{alias_code}{counters[alias_code]}", short_type)

    return aliases


def _component_kind(object_type: str, object_name: str) -> tuple[str, str]:
    normalized = object_type.upper()

    keyword_map = [
        ("PUMP", ("P", "Pump")),
        ("FAN", ("F", "Fan")),
        ("CHILLER", ("CH", "Chiller")),
        ("BOILER", ("B", "Boiler")),
        ("TOWER", ("CT", "Tower")),
        ("COOLING:WATER", ("CW", "Cool coil")),
        ("COOLING", ("CC", "Cool coil")),
        ("HEATING:WATER", ("HW", "Heat coil")),
        ("HEATING", ("HC", "Heat coil")),
        ("HEATEXCHANGER", ("HX", "HX")),
        ("MIXER", ("MX", "Mixer")),
        ("SPLITTER", ("SP", "Splitter")),
        ("PLENUM", ("PL", "Plenum")),
        ("UNITARY", ("U", "Unitary")),
        ("TERMINAL", ("TU", "Terminal")),
        ("OUTDOORAIR", ("OA", "OA")),
        ("AIRTERMINAL", ("AT", "Air term")),
    ]
    for keyword, result in keyword_map:
        if keyword in normalized:
            return result

    tokens = [token for token in re.split(r"[^A-Z0-9]+", normalized) if token and token not in {"HVAC", "ZONE"}]
    if not tokens:
        tokens = [token for token in re.split(r"[^A-Za-z0-9]+", object_name.upper()) if token]
    if not tokens:
        return ("C", "Component")

    if len(tokens) == 1:
        code = tokens[0][:3]
        short_type = tokens[0].title()
    else:
        code = "".join(token[0] for token in tokens[:3])[:3]
        short_type = " ".join(token.title() for token in tokens[:2])

    return (code or "C", short_type[:12] or "Component")


def _render_sidebar_sections(sidebar_groups: list[dict]) -> str:
    sections = []
    for group in sidebar_groups:
        items = []
        for loop in group["loops"]:
            items.append(
                f'<li><button class="loop-nav-button" type="button" data-loop-id="{escape(loop["id"])}">{escape(loop["name"])}</button></li>'
            )

        sections.append(
            f"""
            <section class="sidebar-group">
              <h2>
                <span>{escape(group["label"])}</span>
                <span class="sidebar-group-count">{group["count"]}</span>
              </h2>
              <ul>
                {''.join(items)}
              </ul>
            </section>
            """
        )
    return "".join(sections)


def _component_color_class(object_type: str, object_name: str) -> str:
    normalized = f"{object_type} {object_name}".upper()
    keyword_map = [
        ("PUMP", "pump"),
        ("FAN", "fan"),
        ("CHILLER", "chiller"),
        ("BOILER", "boiler"),
        ("TOWER", "tower"),
        ("HEATEXCHANGER", "hx"),
        ("COOLING", "cooling"),
        ("HEATING", "heating"),
        ("MIXER", "mix"),
        ("SPLITTER", "split"),
        ("PLENUM", "plenum"),
        ("UNITARY", "unitary"),
        ("TERMINAL", "terminal"),
        ("OUTDOORAIR", "oa"),
    ]
    for keyword, color_class in keyword_map:
        if keyword in normalized:
            return color_class
    return "generic"


def _css() -> str:
    return """
    :root {
      --bg: #f5f2ea;
      --panel: #fffdfa;
      --panel-2: #fcfaf6;
      --line: #d9d0c2;
      --ink: #1d1a17;
      --muted: #6b6258;
      --accent: #9d4f2e;
      --accent-soft: #f1dfd4;
      --accent-strong: #7b3d21;
      --graph-edge: #b6ab9a;
      --graph-node: #fffdfa;
      --graph-node-selected: #fff0e6;
      --shadow: 0 18px 40px rgba(49, 35, 19, 0.08);
    }
    * {
      box-sizing: border-box;
    }
    html, body {
      height: 100%;
    }
    body {
      margin: 0;
      overflow: hidden;
      font-family: "Segoe UI", "Noto Sans", sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, #fff8ee 0, transparent 28rem),
        linear-gradient(180deg, #f7f2e8 0%, var(--bg) 100%);
    }
    button, input, select {
      font: inherit;
    }
    .app {
      display: grid;
      grid-template-columns: 20rem minmax(0, 1fr);
      height: 100vh;
      overflow: hidden;
    }
    .sidebar {
      border-right: 1px solid var(--line);
      padding: 1.25rem;
      position: sticky;
      top: 0;
      height: 100vh;
      overflow: auto;
      background: rgba(255, 253, 250, 0.84);
      backdrop-filter: blur(12px);
    }
    .sidebar h1 {
      margin: 0;
      font-size: 1.55rem;
    }
    .sidebar p {
      margin: 0.4rem 0 1.1rem;
      color: var(--muted);
      line-height: 1.45;
    }
    .sidebar-group + .sidebar-group {
      margin-top: 1rem;
    }
    .sidebar-group h2 {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin: 0 0 0.45rem;
      font-size: 0.85rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--accent);
    }
    .sidebar-group-count {
      color: var(--muted);
      font-size: 0.82rem;
      letter-spacing: normal;
      text-transform: none;
    }
    .sidebar-group ul {
      list-style: none;
      padding: 0;
      margin: 0;
      display: grid;
      gap: 0.35rem;
    }
    .loop-nav-button {
      width: 100%;
      text-align: left;
      border: 1px solid transparent;
      background: transparent;
      color: var(--ink);
      padding: 0.55rem 0.7rem;
      border-radius: 0.75rem;
      cursor: pointer;
      transition: background 120ms ease, border-color 120ms ease, color 120ms ease;
    }
    .loop-nav-button:hover {
      background: var(--accent-soft);
    }
    .loop-nav-button.active {
      background: var(--accent-soft);
      border-color: rgba(157, 79, 46, 0.22);
      color: var(--accent-strong);
      font-weight: 700;
    }
    .workspace {
      height: 100vh;
      padding: 1.25rem;
      display: grid;
      grid-template-rows: minmax(0, 1fr) minmax(17rem, 34vh);
      gap: 1rem;
      min-width: 0;
      min-height: 0;
      overflow: hidden;
    }
    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 1rem;
      box-shadow: var(--shadow);
      min-width: 0;
      min-height: 0;
    }
    .graph-panel {
      display: grid;
      grid-template-rows: auto auto minmax(0, 1fr);
      overflow: hidden;
      min-height: 0;
    }
    .panel-header {
      padding: 1rem 1.1rem 0.4rem;
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 1rem;
    }
    .panel-header h2 {
      margin: 0.2rem 0 0;
      font-size: 1.35rem;
    }
    .loop-kind {
      color: var(--accent);
      font-size: 0.8rem;
      letter-spacing: 0.08em;
      font-weight: 700;
      text-transform: uppercase;
    }
    .loop-meta {
      display: flex;
      gap: 0.5rem;
      flex-wrap: wrap;
      color: var(--muted);
      font-size: 0.92rem;
    }
    .loop-meta span {
      padding: 0.35rem 0.6rem;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: var(--panel-2);
    }
    .legend {
      padding: 0 1.1rem 0.85rem;
      color: var(--muted);
      font-size: 0.92rem;
    }
    .graph-shell {
      border-top: 1px solid var(--line);
      min-height: 0;
      width: 100%;
      height: 100%;
      overflow: auto;
      overscroll-behavior: contain;
      background:
        linear-gradient(180deg, rgba(255,255,255,0.62), rgba(255,255,255,0.8)),
        repeating-linear-gradient(
          0deg,
          transparent,
          transparent 39px,
          rgba(217, 208, 194, 0.18) 39px,
          rgba(217, 208, 194, 0.18) 40px
        );
      padding: 1rem;
    }
    .graph-canvas {
      width: max-content;
      min-width: 100%;
      min-height: 100%;
    }
    .graph-empty {
      color: var(--muted);
      padding: 1rem;
    }
    svg.loop-graph {
      display: block;
      overflow: visible;
    }
    .edge-path {
      fill: none;
      stroke: var(--graph-edge);
      stroke-width: 2.2;
      stroke-linecap: round;
      stroke-linejoin: round;
    }
    .edge-path.back-edge {
      stroke-dasharray: 6 5;
      opacity: 0.9;
    }
    .edge-hit {
      fill: none;
      stroke: transparent;
      stroke-width: 12;
      cursor: pointer;
    }
    .graph-node {
      cursor: pointer;
    }
    .graph-node rect {
      fill: var(--graph-node);
      stroke: #bda98f;
      stroke-width: 1.4;
      rx: 12;
      ry: 12;
      transition: fill 120ms ease, stroke 120ms ease;
    }
    .graph-node.kind-pump rect {
      fill: #dff2eb;
      stroke: #4f8f79;
    }
    .graph-node.kind-fan rect {
      fill: #e6eefb;
      stroke: #5a7db8;
    }
    .graph-node.kind-chiller rect {
      fill: #dff4ff;
      stroke: #3b8bb4;
    }
    .graph-node.kind-boiler rect {
      fill: #fde6dd;
      stroke: #bf6a4a;
    }
    .graph-node.kind-tower rect {
      fill: #e9f7f0;
      stroke: #5f9b7d;
    }
    .graph-node.kind-cooling rect {
      fill: #e4f5ff;
      stroke: #5b96c7;
    }
    .graph-node.kind-heating rect {
      fill: #fff0dd;
      stroke: #c2884e;
    }
    .graph-node.kind-hx rect {
      fill: #efe8fb;
      stroke: #7b6ab0;
    }
    .graph-node.kind-mix rect,
    .graph-node.kind-split rect {
      fill: #fff8d8;
      stroke: #b59a35;
    }
    .graph-node.kind-plenum rect,
    .graph-node.kind-unitary rect,
    .graph-node.kind-terminal rect {
      fill: #f1ece6;
      stroke: #8b7b67;
    }
    .graph-node.kind-oa rect {
      fill: #e0f7f7;
      stroke: #4f9d9d;
    }
    .graph-node.kind-generic rect {
      fill: #f6f1ea;
      stroke: #a08f7b;
    }
    .graph-node:hover rect {
      stroke: var(--accent);
    }
    .graph-node.selected rect {
      fill: var(--graph-node-selected);
      stroke: var(--accent-strong);
      stroke-width: 1.8;
    }
    .node-alias {
      font-size: 15px;
      font-weight: 700;
      fill: var(--ink);
    }
    .node-type {
      font-size: 11px;
      fill: var(--muted);
    }
    .inspector {
      display: grid;
      grid-template-rows: auto minmax(0, 1fr);
      overflow: hidden;
    }
    .inspector-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      padding: 0.85rem 1rem;
      border-bottom: 1px solid var(--line);
      background: rgba(255, 250, 244, 0.55);
    }
    .tabs {
      display: flex;
      gap: 0.45rem;
      flex-wrap: wrap;
    }
    .tab-button {
      border: 1px solid var(--line);
      background: #fff;
      color: var(--ink);
      border-radius: 999px;
      padding: 0.38rem 0.7rem;
      cursor: pointer;
    }
    .tab-button.active {
      background: var(--accent-soft);
      border-color: rgba(157, 79, 46, 0.22);
      color: var(--accent-strong);
      font-weight: 700;
    }
    .inspector-body {
      min-height: 0;
      overflow: auto;
      padding: 0.85rem 1rem 1rem;
    }
    .panel-copy {
      color: var(--muted);
      font-size: 0.94rem;
    }
    table.data-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.94rem;
    }
    .data-table th,
    .data-table td {
      padding: 0.58rem 0.45rem;
      text-align: left;
      vertical-align: top;
      border-bottom: 1px solid var(--line);
    }
    .data-table th {
      color: var(--muted);
      font-weight: 700;
      position: sticky;
      top: 0;
      background: var(--panel);
    }
    .data-table tr.selected-row {
      background: #fff3e9;
    }
    .badge {
      display: inline-block;
      padding: 0.2rem 0.45rem;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: var(--panel-2);
      color: var(--muted);
      font-size: 0.82rem;
      white-space: nowrap;
    }
    .details-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(12rem, 1fr));
      gap: 0.8rem;
    }
    .detail-card {
      border: 1px solid var(--line);
      border-radius: 0.85rem;
      background: var(--panel-2);
      padding: 0.85rem 0.95rem;
    }
    .detail-card h3 {
      margin: 0 0 0.45rem;
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent);
    }
    .detail-card p,
    .detail-card li {
      margin: 0;
      line-height: 1.45;
      word-break: break-word;
    }
    .detail-card ul {
      margin: 0;
      padding-left: 1rem;
    }
    .legend-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr));
      gap: 0.8rem;
    }
    .legend-item {
      display: flex;
      align-items: center;
      gap: 0.7rem;
      border: 1px solid var(--line);
      border-radius: 0.85rem;
      background: var(--panel-2);
      padding: 0.8rem 0.9rem;
    }
    .legend-swatch {
      width: 1.3rem;
      height: 1.3rem;
      border-radius: 0.45rem;
      border: 1.5px solid rgba(0, 0, 0, 0.15);
      flex: 0 0 auto;
    }
    .legend-copy strong {
      display: block;
      margin-bottom: 0.12rem;
    }
    .empty-state {
      color: var(--muted);
      padding: 0.6rem 0;
    }
    @media (max-width: 1100px) {
      .app {
        grid-template-columns: 18rem minmax(0, 1fr);
      }
    }
    @media (max-width: 920px) {
      .app {
        grid-template-columns: 1fr;
        height: auto;
      }
      body {
        overflow: auto;
      }
      .sidebar {
        position: static;
        height: auto;
        border-right: 0;
        border-bottom: 1px solid var(--line);
      }
      .workspace {
        height: auto;
        grid-template-rows: minmax(20rem, 56vh) minmax(18rem, auto);
        overflow: visible;
      }
      .details-grid {
        grid-template-columns: 1fr;
      }
    }
    """


def _script() -> str:
    return """
    const data = JSON.parse(document.getElementById("loop-data").textContent);
    const loopsById = new Map(data.loops.map((loop) => [loop.id, loop]));

    let currentLoopId = data.loops.length ? data.loops[0].id : null;
    let currentTab = "legend";
    let selectedComponentId = null;
    let selectedConnectionId = null;
    let centeredLoopId = null;

    const graphShell = document.getElementById("graph-shell");
    const loopKind = document.getElementById("loop-kind");
    const loopName = document.getElementById("loop-name");
    const loopMeta = document.getElementById("loop-meta");
    const inspectorBody = document.getElementById("inspector-body");
    const inspectorCopy = document.getElementById("inspector-copy");

    document.querySelectorAll(".loop-nav-button").forEach((button) => {
      button.addEventListener("click", () => {
        currentLoopId = button.dataset.loopId;
        selectedComponentId = null;
        selectedConnectionId = null;
        render();
      });
    });

    document.querySelectorAll(".tab-button").forEach((button) => {
      button.addEventListener("click", () => {
        currentTab = button.dataset.tab;
        renderTabs();
        renderInspector();
      });
    });

    function render() {
      renderSidebarSelection();
      renderHeader();
      renderGraph();
      renderTabs();
      renderInspector();
    }

    function getCurrentLoop() {
      return currentLoopId ? loopsById.get(currentLoopId) : null;
    }

    function renderSidebarSelection() {
      document.querySelectorAll(".loop-nav-button").forEach((button) => {
        button.classList.toggle("active", button.dataset.loopId === currentLoopId);
      });
    }

    function renderHeader() {
      const loop = getCurrentLoop();
      if (!loop) {
        loopKind.textContent = "Loop";
        loopName.textContent = "No loop selected";
        loopMeta.innerHTML = "";
        return;
      }

      loopKind.textContent = loop.kindLabel;
      loopName.textContent = loop.name;
      loopMeta.innerHTML = [
        `<span>${loop.components.length} components</span>`,
        `<span>${loop.connections.length} connections</span>`,
        `<span>Origin: ${escapeHtml(loop.originAlias || "-")}</span>`,
      ].join("");
    }

    function renderGraph() {
      const loop = getCurrentLoop();
      if (!loop) {
        graphShell.innerHTML = '<div class="graph-empty">No loop selected.</div>';
        return;
      }

      const layout = buildLayout(loop);
      const paths = [];
      const nodes = [];

      for (const connection of loop.connections) {
        const from = layout.positions.get(connection.fromComponentId);
        const to = layout.positions.get(connection.toComponentId);
        if (!from || !to) continue;

        const startX = from.x + layout.nodeWidth;
        const startY = from.y + layout.nodeHeight / 2;
        const endX = to.x;
        const endY = to.y + layout.nodeHeight / 2;
        const isBackEdge = to.depth <= from.depth;
        const pathData = buildEdgePath(startX, startY, endX, endY, isBackEdge);
        const edgeClass = isBackEdge ? "edge-path back-edge" : "edge-path";

        paths.push(
          `<path class="${edgeClass}" d="${pathData}"></path>` +
          `<path class="edge-hit" d="${pathData}" data-connection-id="${connection.id}"><title>${escapeHtml(connection.nodeName)}</title></path>`
        );
      }

      for (const component of loop.components) {
        const position = layout.positions.get(component.id);
        if (!position) continue;
        const selectedClass = component.id === selectedComponentId ? "graph-node selected" : "graph-node";
        const className = `${selectedClass} kind-${component.colorClass || "generic"}`;
        nodes.push(
          `<g class="${className}" data-component-id="${component.id}" transform="translate(${position.x}, ${position.y})">` +
          `<title>${escapeHtml(component.objectName)} (${escapeHtml(component.objectType)})</title>` +
          `<rect width="${layout.nodeWidth}" height="${layout.nodeHeight}"></rect>` +
          `<text class="node-alias" x="14" y="28">${escapeHtml(component.alias)}</text>` +
          `<text class="node-type" x="14" y="46">${escapeHtml(component.shortType)}</text>` +
          `</g>`
        );
      }

      graphShell.innerHTML =
        `<div class="graph-canvas">` +
        `<svg class="loop-graph" width="${layout.width}" height="${layout.height}" viewBox="0 0 ${layout.width} ${layout.height}">` +
        `<g class="graph-edges">${paths.join("")}</g>` +
        `<g class="graph-nodes">${nodes.join("")}</g>` +
        `</svg>` +
        `</div>`;

      graphShell.querySelectorAll(".graph-node").forEach((node) => {
        node.addEventListener("click", () => {
          selectedComponentId = node.dataset.componentId;
          selectedConnectionId = null;
          currentTab = "details";
          render();
        });
      });

      graphShell.querySelectorAll(".edge-hit").forEach((edge) => {
        edge.addEventListener("click", () => {
          selectedConnectionId = edge.dataset.connectionId;
          selectedComponentId = null;
          currentTab = "details";
          render();
        });
      });

      if (currentLoopId !== centeredLoopId) {
        centeredLoopId = currentLoopId;
        requestAnimationFrame(() => centerGraphShell());
      }
    }

    function renderTabs() {
      document.querySelectorAll(".tab-button").forEach((button) => {
        button.classList.toggle("active", button.dataset.tab === currentTab);
      });
    }

    function renderInspector() {
      const loop = getCurrentLoop();
      if (!loop) {
        inspectorBody.innerHTML = '<div class="empty-state">No data available.</div>';
        inspectorCopy.textContent = "Color legend";
        return;
      }

      if (currentTab === "legend") {
        inspectorCopy.textContent = "Color legend";
        inspectorBody.innerHTML = renderLegend();
        return;
      }

      if (currentTab === "components") {
        inspectorCopy.textContent = "Components for the selected loop";
        inspectorBody.innerHTML = renderComponentsTable(loop);
        return;
      }

      if (currentTab === "connections") {
        inspectorCopy.textContent = "Connections for the selected loop";
        inspectorBody.innerHTML = renderConnectionsTable(loop);
        return;
      }

      inspectorCopy.textContent = "Details for the selected component or connection";
      inspectorBody.innerHTML = renderDetails(loop);
    }

    function renderLegend() {
      const items = [
        ["Pump", "#dff2eb", "#4f8f79"],
        ["Fan", "#e6eefb", "#5a7db8"],
        ["Chiller", "#dff4ff", "#3b8bb4"],
        ["Boiler", "#fde6dd", "#bf6a4a"],
        ["Tower", "#e9f7f0", "#5f9b7d"],
        ["Cooling", "#e4f5ff", "#5b96c7"],
        ["Heating", "#fff0dd", "#c2884e"],
        ["Heat Exchanger", "#efe8fb", "#7b6ab0"],
        ["Mixer / Splitter", "#fff8d8", "#b59a35"],
        ["Plenum / Unitary / Terminal", "#f1ece6", "#8b7b67"],
        ["Outdoor Air", "#e0f7f7", "#4f9d9d"],
        ["Generic", "#f6f1ea", "#a08f7b"],
      ];

      return (
        `<div class="legend-grid">` +
        items.map(([label, fill, border]) =>
          `<section class="legend-item">` +
          `<span class="legend-swatch" style="background:${fill}; border-color:${border};"></span>` +
          `<div class="legend-copy"><strong>${escapeHtml(label)}</strong><span class="panel-copy">Node color group</span></div>` +
          `</section>`
        ).join("") +
        `</div>`
      );
    }

    function renderComponentsTable(loop) {
      const rows = loop.components.map((component) => {
        const selected = component.id === selectedComponentId ? ' class="selected-row"' : "";
        return (
          `<tr${selected} data-component-id="${component.id}">` +
          `<td><strong>${escapeHtml(component.alias)}</strong></td>` +
          `<td>${escapeHtml(component.objectName)}</td>` +
          `<td><span class="badge">${escapeHtml(component.objectType)}</span></td>` +
          `<td>${component.fluidStream}</td>` +
          `<td>${component.incoming.length}</td>` +
          `<td>${component.outgoing.length}</td>` +
          `</tr>`
        );
      }).join("");

      window.setTimeout(() => {
        inspectorBody.querySelectorAll("[data-component-id]").forEach((row) => {
          row.addEventListener("click", () => {
            selectedComponentId = row.dataset.componentId;
            selectedConnectionId = null;
            currentTab = "details";
            render();
          });
        });
      }, 0);

      return (
        `<table class="data-table">` +
        `<thead><tr><th>Alias</th><th>Name</th><th>Type</th><th>Stream</th><th>In</th><th>Out</th></tr></thead>` +
        `<tbody>${rows}</tbody>` +
        `</table>`
      );
    }

    function renderConnectionsTable(loop) {
      const componentMap = new Map(loop.components.map((component) => [component.id, component]));
      const rows = loop.connections.map((connection) => {
        const selected = connection.id === selectedConnectionId ? ' class="selected-row"' : "";
        const from = componentMap.get(connection.fromComponentId);
        const to = componentMap.get(connection.toComponentId);
        return (
          `<tr${selected} data-connection-id="${connection.id}">` +
          `<td>${escapeHtml(connection.nodeName)}</td>` +
          `<td><strong>${escapeHtml(from ? from.alias : connection.fromComponentId)}</strong> ` +
          `<span class="panel-copy">${escapeHtml(from ? from.objectName : "")}</span></td>` +
          `<td><strong>${escapeHtml(to ? to.alias : connection.toComponentId)}</strong> ` +
          `<span class="panel-copy">${escapeHtml(to ? to.objectName : "")}</span></td>` +
          `</tr>`
        );
      }).join("");

      window.setTimeout(() => {
        inspectorBody.querySelectorAll("[data-connection-id]").forEach((row) => {
          row.addEventListener("click", () => {
            selectedConnectionId = row.dataset.connectionId;
            selectedComponentId = null;
            currentTab = "details";
            render();
          });
        });
      }, 0);

      return (
        `<table class="data-table">` +
        `<thead><tr><th>Node</th><th>From</th><th>To</th></tr></thead>` +
        `<tbody>${rows}</tbody>` +
        `</table>`
      );
    }

    function renderDetails(loop) {
      const componentMap = new Map(loop.components.map((component) => [component.id, component]));
      const connectionMap = new Map(loop.connections.map((connection) => [connection.id, connection]));

      if (selectedComponentId) {
        const component = componentMap.get(selectedComponentId);
        if (!component) {
          return '<div class="empty-state">The selected component could not be found.</div>';
        }
        const incoming = component.incoming.map((connectionId) => {
          const connection = connectionMap.get(connectionId);
          if (!connection) return "";
          const from = componentMap.get(connection.fromComponentId);
          return `<li><strong>${escapeHtml(from ? from.alias : connection.fromComponentId)}</strong> via ${escapeHtml(connection.nodeName)}</li>`;
        }).join("");
        const outgoing = component.outgoing.map((connectionId) => {
          const connection = connectionMap.get(connectionId);
          if (!connection) return "";
          const to = componentMap.get(connection.toComponentId);
          return `<li><strong>${escapeHtml(to ? to.alias : connection.toComponentId)}</strong> via ${escapeHtml(connection.nodeName)}</li>`;
        }).join("");

        return (
          `<div class="details-grid">` +
          `<section class="detail-card"><h3>Component</h3><p><strong>${escapeHtml(component.alias)}</strong></p><p>${escapeHtml(component.objectName)}</p></section>` +
          `<section class="detail-card"><h3>Type</h3><p>${escapeHtml(component.objectType)}</p><p>Fluid stream: ${component.fluidStream}</p></section>` +
          `<section class="detail-card"><h3>Incoming</h3>${incoming ? `<ul>${incoming}</ul>` : '<p>No incoming connections</p>'}</section>` +
          `<section class="detail-card"><h3>Outgoing</h3>${outgoing ? `<ul>${outgoing}</ul>` : '<p>No outgoing connections</p>'}</section>` +
          `</div>`
        );
      }

      if (selectedConnectionId) {
        const connection = connectionMap.get(selectedConnectionId);
        if (!connection) {
          return '<div class="empty-state">The selected connection could not be found.</div>';
        }
        const from = componentMap.get(connection.fromComponentId);
        const to = componentMap.get(connection.toComponentId);
        return (
          `<div class="details-grid">` +
          `<section class="detail-card"><h3>Connection</h3><p>${escapeHtml(connection.nodeName)}</p></section>` +
          `<section class="detail-card"><h3>From</h3><p><strong>${escapeHtml(from ? from.alias : connection.fromComponentId)}</strong></p><p>${escapeHtml(from ? from.objectName : "")}</p></section>` +
          `<section class="detail-card"><h3>To</h3><p><strong>${escapeHtml(to ? to.alias : connection.toComponentId)}</strong></p><p>${escapeHtml(to ? to.objectName : "")}</p></section>` +
          `<section class="detail-card"><h3>Node</h3><p>${escapeHtml(connection.nodeName)}</p><p>Node number: ${connection.nodeNumber}</p></section>` +
          `</div>`
        );
      }

      return '<div class="empty-state">Click a node or edge in the graph to inspect it here.</div>';
    }

    function buildLayout(loop) {
      const nodeWidth = 156;
      const nodeHeight = 62;
      const paddingX = 28;
      const paddingY = 24;
      const colGap = 226;
      const rowGap = 108;

      const components = new Map(loop.components.map((component) => [component.id, component]));
      const outgoing = new Map(loop.components.map((component) => [component.id, []]));

      for (const connection of loop.connections) {
        outgoing.get(connection.fromComponentId)?.push(connection.toComponentId);
      }

      const depth = new Map();
      const queue = [];
      if (loop.originComponentId && components.has(loop.originComponentId)) {
        depth.set(loop.originComponentId, 0);
        queue.push(loop.originComponentId);
      }

      while (queue.length) {
        const current = queue.shift();
        const currentDepth = depth.get(current) ?? 0;
        for (const next of outgoing.get(current) || []) {
          if (!depth.has(next)) {
            depth.set(next, currentDepth + 1);
            queue.push(next);
          }
        }
      }

      let maxDepth = 0;
      for (const component of loop.components) {
        if (!depth.has(component.id)) {
          depth.set(component.id, maxDepth + 1);
        }
        maxDepth = Math.max(maxDepth, depth.get(component.id) || 0);
      }

      const columns = new Map();
      for (const component of loop.components) {
        const d = depth.get(component.id) || 0;
        if (!columns.has(d)) {
          columns.set(d, []);
        }
        columns.get(d).push(component);
      }

      const orderedDepths = [...columns.keys()].sort((a, b) => a - b);
      let maxColumnSize = 1;
      for (const d of orderedDepths) {
        columns.get(d).sort((left, right) => left.alias.localeCompare(right.alias));
        maxColumnSize = Math.max(maxColumnSize, columns.get(d).length);
      }

      const graphInnerHeight = nodeHeight + Math.max(0, maxColumnSize - 1) * rowGap;
      const height = paddingY * 2 + graphInnerHeight;
      const width = paddingX * 2 + nodeWidth + Math.max(0, orderedDepths.length - 1) * colGap;

      const positions = new Map();
      for (const d of orderedDepths) {
        const column = columns.get(d);
        const columnHeight = nodeHeight + Math.max(0, column.length - 1) * rowGap;
        const startY = paddingY + (graphInnerHeight - columnHeight) / 2;
        column.forEach((component, index) => {
          positions.set(component.id, {
            x: paddingX + d * colGap,
            y: startY + index * rowGap,
            depth: d,
          });
        });
      }

      return { positions, width, height, nodeWidth, nodeHeight };
    }

    function buildEdgePath(startX, startY, endX, endY, isBackEdge) {
      if (!isBackEdge) {
        const delta = Math.max(40, (endX - startX) / 2);
        return `M ${startX} ${startY} C ${startX + delta} ${startY}, ${endX - delta} ${endY}, ${endX} ${endY}`;
      }

      const controlX1 = startX + 54;
      const controlX2 = endX - 54;
      const arcLift = Math.min(startY, endY) - 42;
      return `M ${startX} ${startY} C ${controlX1} ${startY}, ${controlX1} ${arcLift}, ${startX + 12} ${arcLift} S ${controlX2} ${arcLift}, ${endX} ${endY}`;
    }

    function centerGraphShell() {
      const scrollLeft = 0;
      const scrollTop = Math.max(0, (graphShell.scrollHeight - graphShell.clientHeight) / 2);
      graphShell.scrollLeft = scrollLeft;
      graphShell.scrollTop = scrollTop;
    }

    function escapeHtml(value) {
      return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
    }

    render();
    """
