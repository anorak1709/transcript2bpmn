"""Diagram layout with ELK (Eclipse Layout Kernel, elkjs 0.13.0, vendored), run in-process with
mini-racer (an embedded V8): no browser, no Node. ~50 ms for a 40-step map.

ELK has no swimlanes, so lanes are enforced around it:
1. ELK lays out the flat flow left to right (layering + crossing minimisation), told to keep each
   lane's nodes above the next lane's in every column.
2. Each lane becomes a horizontal band. Inside its band a node gets the lowest free row at its
   x position, so the bands stay clean stripes.
3. ELK runs again with those positions held, only to route the sequence flows orthogonally around
   the nodes. Any flow it can't route cleanly falls back to the simple router in convert.py.
"""

import json
import threading
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

from py_mini_racer import MiniRacer

ELK_JS = Path(__file__).parent / "vendor" / "elk.bundled.js"
_LOCK = threading.Lock()  # one V8 isolate; layouts are fast, so serialising them is fine

NODE_GAP = 50.0  # horizontal space between consecutive steps
ROW_H = 130.0  # one row of a lane band
LANE_PAD = 25.0


@lru_cache(maxsize=1)
def _ctx() -> MiniRacer:
    ctx = MiniRacer()
    # elkjs runs its "worker" in-process when there is no Worker; it only needs these globals.
    ctx.eval(
        "var global = this; var self = this; var setTimeout = function (f) { Promise.resolve().then(f); return 0 };"
    )
    ctx.eval(ELK_JS.read_text())
    ctx.eval("var __elk = new ELK();")
    return ctx


def _elk(graph: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        promise = _ctx().eval("__elk.layout(" + json.dumps(graph) + ").then(function (r) { return JSON.stringify(r) })")
        out: str = promise.get(timeout=20)
    result: dict[str, Any] = json.loads(out)
    return result


def arrange(
    lanes: list[str],
    nodes: list[tuple[str, str, float, float]],
    flows: list[tuple[str, str, str]],
) -> tuple[dict[str, tuple[float, float]], dict[str, float], dict[str, list[tuple[float, float]]]]:
    """lanes: lane ids top to bottom. nodes: (id, lane_id, width, height). flows: (id, source, target).

    Returns node top-left positions (relative: x from 0, y from the top of the pool), each lane's
    height (in `lanes` order), and orthogonal waypoints per flow it could route.
    """
    lane_index = {lid: i for i, lid in enumerate(lanes)}
    size = {nid: (w, h) for nid, _, w, h in nodes}
    lane_of = {nid: lid for nid, lid, _, _ in nodes}
    edges = [{"id": fid, "sources": [s], "targets": [t]} for fid, s, t in flows]

    # Pass 1: order and columns. Seeding y by lane makes crossing minimisation keep lanes in order.
    first = _elk({
        "id": "root",
        "layoutOptions": {
            "elk.algorithm": "layered",
            "elk.direction": "RIGHT",
            "elk.layered.crossingMinimization.strategy": "INTERACTIVE",
            "elk.layered.layering.strategy": "NETWORK_SIMPLEX",
            "elk.layered.spacing.nodeNodeBetweenLayers": str(NODE_GAP),
            "elk.spacing.nodeNode": "40",
            "elk.layered.cycleBreaking.strategy": "DEPTH_FIRST",
        },
        "children": [
            {"id": nid, "width": w, "height": h, "x": 0, "y": lane_index[lid] * 10_000 + i}
            for i, (nid, lid, w, h) in enumerate(nodes)
        ],
        "edges": edges,
    })  # fmt: skip
    pos1 = {c["id"]: (float(c["x"]), float(c["y"])) for c in first["children"]}

    # Lane bands: within a lane, the lowest row whose occupants don't overlap this node's x span.
    rows: dict[str, list[list[tuple[float, float]]]] = defaultdict(list)
    row_of: dict[str, int] = {}
    for nid in sorted(pos1, key=lambda n: (lane_index[lane_of[n]], pos1[n][1], pos1[n][0])):
        x0, x1 = pos1[nid][0], pos1[nid][0] + size[nid][0]
        lane_rows = rows[lane_of[nid]]
        for r, spans in enumerate(lane_rows):
            if all(x1 + 20 <= a or x0 >= b + 20 for a, b in spans):
                spans.append((x0, x1))
                row_of[nid] = r
                break
        else:
            lane_rows.append([(x0, x1)])
            row_of[nid] = len(lane_rows) - 1
    heights = {lid: max(len(rows[lid]), 1) * ROW_H + 2 * LANE_PAD for lid in lanes}
    tops, y = {}, 0.0
    for lid in lanes:
        tops[lid] = y
        y += heights[lid]
    placed = {
        nid: (pos1[nid][0], tops[lane_of[nid]] + LANE_PAD + row_of[nid] * ROW_H + (ROW_H - size[nid][1]) / 2)
        for nid in pos1
    }

    # Pass 2: route the flows around nodes held where they are.
    second = _elk(
        {
            "id": "root",
            "layoutOptions": {
                "elk.algorithm": "layered",
                "elk.direction": "RIGHT",
                "elk.edgeRouting": "ORTHOGONAL",
                "elk.layered.layering.strategy": "INTERACTIVE",
                "elk.layered.crossingMinimization.strategy": "INTERACTIVE",
                "elk.layered.nodePlacement.strategy": "INTERACTIVE",
                "elk.layered.spacing.nodeNodeBetweenLayers": str(NODE_GAP),
                "elk.layered.spacing.edgeEdgeBetweenLayers": "12",
                "elk.layered.cycleBreaking.strategy": "INTERACTIVE",
                "elk.padding": "[top=0,left=0,bottom=0,right=0]",
            },
            "children": [
                {"id": nid, "width": size[nid][0], "height": size[nid][1], "x": x, "y": yy}
                for nid, (x, yy) in placed.items()
            ],  # fmt: skip
            "edges": edges,
        }
    )
    # ELK moves the whole drawing to start at (0, 0); undo that shift (the most common offset).
    out = {c["id"]: (float(c["x"]), float(c["y"])) for c in second["children"]}
    offsets = sorted((placed[n][0] - out[n][0], placed[n][1] - out[n][1]) for n in out)
    ox, oy = offsets[len(offsets) // 2]
    final = {n: (x + ox, y + oy) for n, (x, y) in out.items()}

    def in_band(nid: str) -> bool:
        top = tops[lane_of[nid]]
        return top + 5 <= final[nid][1] and final[nid][1] + size[nid][1] <= top + heights[lane_of[nid]] - 5

    routes: dict[str, list[tuple[float, float]]] = {}
    if all(in_band(n) for n in final):  # ELK may nudge a node within its band; its routes then fit
        positions = final
        for e in second.get("edges", []):
            sec = (e.get("sections") or [None])[0]
            if sec:
                pts = [sec["startPoint"], *sec.get("bendPoints", []), sec["endPoint"]]
                routes[e["id"]] = [(float(p["x"]) + ox, float(p["y"]) + oy) for p in pts]
    else:  # a node would leave its lane: keep the band positions, convert.py routes the flows
        positions = placed
    return positions, heights, routes
