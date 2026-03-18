from __future__ import annotations

import argparse
import json
from pathlib import Path

from .graph import load_loop_collection
from .html import render_html


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse EnergyPlus BND files and extract loop information.")
    parser.add_argument("bnd_path", help="Path to the input .bnd file")
    parser.add_argument(
        "--format",
        choices=("summary", "json", "html"),
        default="summary",
        help="Output format",
    )
    parser.add_argument(
        "--output",
        help="Optional output file path.",
    )
    parser.add_argument(
        "--title",
        default="Loop Viewer",
        help="HTML title used with --format html",
    )
    args = parser.parse_args()

    loop_collection = load_loop_collection(args.bnd_path)

    if args.format == "summary":
        text = _render_summary(loop_collection, Path(args.bnd_path))
        _write_output(text, args.output)
        return 0

    if args.format == "json":
        payload = _to_dict(loop_collection)
        text = json.dumps(payload, indent=2, ensure_ascii=False)
        _write_output(text, args.output)
        return 0

    html = render_html(loop_collection, title=args.title)
    _write_output(html, args.output)
    return 0


def _render_summary(loop_collection, bnd_path: Path) -> str:
    lines = [
        f"BND: {bnd_path}",
        f"Loops: {len(loop_collection.loops)}",
        f"Components: {len(loop_collection.components)}",
        f"Connections: {len(loop_collection.connections)}",
        f"Unassigned: {len(loop_collection.unassigned_component_ids)}",
        "",
    ]
    for loop in loop_collection.loops:
        lines.append(
            f"- [{loop.kind}] {loop.name}: "
            f"{len(loop.component_ids)} components, {len(loop.connection_ids)} connections"
        )
    return "\n".join(lines)


def _to_dict(loop_collection) -> dict:
    return {
        "summary": {
            "loop_count": len(loop_collection.loops),
            "component_count": len(loop_collection.components),
            "connection_count": len(loop_collection.connections),
            "unassigned_component_count": len(loop_collection.unassigned_component_ids),
        },
        "loops": [
            {
                "id": loop.loop_id,
                "name": loop.name,
                "kind": loop.kind,
                "origin_component_id": loop.origin_component_id,
                "component_ids": loop.component_ids,
                "connection_ids": loop.connection_ids,
            }
            for loop in loop_collection.loops
        ],
        "components": {
            component_id: {
                "object_name": component.object_name,
                "object_type": component.object_type,
                "fluid_stream": component.fluid_stream,
                "incoming": component.incoming,
                "outgoing": component.outgoing,
            }
            for component_id, component in loop_collection.components.items()
        },
        "connections": {
            connection_id: {
                "node_number": connection.node_number,
                "node_name": connection.node_name,
                "from_component_id": connection.from_component_id,
                "to_component_id": connection.to_component_id,
            }
            for connection_id, connection in loop_collection.connections.items()
        },
        "unassigned_component_ids": loop_collection.unassigned_component_ids,
    }


def _write_output(text: str, output_path: str | None) -> None:
    if output_path:
        Path(output_path).write_text(text, encoding="utf-8")
        return
    print(text)


if __name__ == "__main__":
    raise SystemExit(main())
