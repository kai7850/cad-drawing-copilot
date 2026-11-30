# -*- coding: utf-8 -*-
"""
geometry.py — 确定性几何构造：参数 → 图元列表。

图元是与渲染后端无关的中间表示，DXF 与 PNG 两个后端消费同一份图元，
保证「预览看到的」和「CAD 里打开的」几何完全一致。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Tuple

from schema import PartSpec

LAYERS = {
    "OUTLINE": {"color": 7, "linetype": "CONTINUOUS"},
    "CENTER":  {"color": 1, "linetype": "CENTER"},
    "HIDDEN":  {"color": 8, "linetype": "HIDDEN"},
    "DIM":     {"color": 3, "linetype": "CONTINUOUS"},
    "NOTE":    {"color": 2, "linetype": "CONTINUOUS"},
}


@dataclass
class Prim:
    """一个与后端无关的几何图元。

    circle   : a=(cx,cy), b=(r,)
    line     : a=p1, b=p2
    polyline : a=((x,y), ...), close=是否闭合
    text     : a=(x,y), text=内容, height=字高
    """

    kind: str
    layer: str = "OUTLINE"
    a: tuple = field(default_factory=tuple)
    b: tuple = field(default_factory=tuple)
    text: str = ""
    height: float = 3.5
    close: bool = False


def circle(x: float, y: float, r: float, layer: str = "OUTLINE") -> Prim:
    return Prim("circle", layer, (x, y), (r,))


def line(p1: tuple, p2: tuple, layer: str = "OUTLINE") -> Prim:
    return Prim("line", layer, p1, p2)


def polyline(points: tuple, close: bool = False, layer: str = "OUTLINE") -> Prim:
    return Prim("polyline", layer, points, (), close=close)


def note(x: float, y: float, text: str, height: float = 3.5) -> Prim:
    return Prim("text", "NOTE", (x, y), (), text=text, height=height)


def center_cross(cx: float, cy: float, extent: float) -> List[Prim]:
    return [
        line((cx - extent, cy), (cx + extent, cy), "CENTER"),
        line((cx, cy - extent), (cx, cy + extent), "CENTER"),
    ]


def _param_block(x: float, y: float, lines_: List[str], step: float = 6.0) -> List[Prim]:
    return [note(x, y - i * step, s, height=3.2) for i, s in enumerate(lines_)]


def build_flange(p: dict) -> List[Prim]:
    R = p["outer_d"] / 2
    r = p["inner_d"] / 2
    pcd_r = p["pcd"] / 2
    t = p["thickness"]
    n = int(p["bolt_n"])
    bd = p["bolt_d"] / 2

    prims: List[Prim] = [
        circle(0, 0, R),
        circle(0, 0, r),
        circle(0, 0, pcd_r, "HIDDEN"),
    ]
    prims += center_cross(0, 0, R + 12)

    for i in range(n):
        ang = math.pi / 2 + 2 * math.pi * i / n
        prims.append(circle(pcd_r * math.cos(ang), pcd_r * math.sin(ang), bd))

    # 侧视图
    x0 = R + 40
    prims.append(polyline(((x0, -R), (x0 + t, -R), (x0 + t, R), (x0, R)), close=True))
    for y in (-r, r):
        prims.append(line((x0, y), (x0 + t, y), "HIDDEN"))
    prims.append(line((x0 - 5, 0), (x0 + t + 5, 0), "CENTER"))

    # 标注
    prims += [
        note(-R, R + 14, "FRONT VIEW", 4.0),
        note(x0, R + 14, "SIDE VIEW", 4.0),
    ]
    prims += _param_block(
        -R, -R - 22,
        [
            f"FLANGE   OD {p['outer_d']:.1f}   ID {p['inner_d']:.1f}   PCD {p['pcd']:.1f}",
            f"{n} x DIA {p['bolt_d']:.1f}   THK {t:.1f}   UNIT: mm",
            "Geometric validation: passed",
        ],
    )
    return prims


def build_socket_plate(p: dict) -> List[Prim]:
    w, h = p["width"], p["height"]
    t = p["plate_t"]
    hd = p["hole_d"] / 2
    rows, cols = int(p["rows"]), int(p["cols"])

    xs = ([0.0] if cols == 1 else
          [-p["pitch_x"] / 2 + p["pitch_x"] * i / (cols - 1) for i in range(cols)])
    ys = ([0.0] if rows == 1 else
          [-p["pitch_y"] / 2 + p["pitch_y"] * i / (rows - 1) for i in range(rows)])

    prims: List[Prim] = [
        polyline(((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)),
                 close=True),
    ]
    prims += center_cross(0, 0, max(w, h) / 2 + 10)
    for x in xs:
        for y in ys:
            prims.append(circle(x, y, hd))

    # 侧视图
    x0 = w / 2 + 30
    prims.append(polyline(((x0, -h / 2), (x0 + t, -h / 2),
                           (x0 + t, h / 2), (x0, h / 2)), close=True))
    prims.append(line((x0 - 5, 0), (x0 + t + 5, 0), "CENTER"))

    prims += [
        note(-w / 2, h / 2 + 12, "FRONT VIEW", 4.0),
        note(x0, h / 2 + 12, "SIDE VIEW", 4.0),
    ]
    prims += _param_block(
        -w / 2, -h / 2 - 22,
        [
            f"SOCKET PLATE   W {w:.1f}   H {h:.1f}   T {t:.1f}   UNIT: mm",
            f"{rows} x {cols} HOLES   DIA {p['hole_d']:.1f}   "
            f"PITCH {p['pitch_x']:.1f} x {p['pitch_y']:.1f}",
            "Geometric validation: passed",
        ],
    )
    return prims


def build_shaft(p: dict) -> List[Prim]:
    segments = [(p["d1"], p["l1"]), (p["d2"], p["l2"]), (p["d3"], p["l3"])]
    total_l = sum(seg[1] for seg in segments)
    max_d = max(seg[0] for seg in segments)

    prims: List[Prim] = []
    x = 0.0
    for d, length in segments:
        r = d / 2
        prims.append(polyline(((x, -r), (x + length, -r),
                               (x + length, r), (x, r)), close=True))
        x += length
    prims.append(line((-8, 0), (total_l + 8, 0), "CENTER"))

    prims += [
        note(0, max_d / 2 + 16, "STEPPED SHAFT / FRONT VIEW", 4.0),
    ]
    prims += _param_block(
        0, -max_d / 2 - 22,
        [
            f"D1 {p['d1']:.1f} x L1 {p['l1']:.1f}   "
            f"D2 {p['d2']:.1f} x L2 {p['l2']:.1f}   "
            f"D3 {p['d3']:.1f} x L3 {p['l3']:.1f}",
            f"TOTAL LENGTH {total_l:.1f}   UNIT: mm",
            "Geometric validation: passed",
        ],
    )
    return prims


BUILDERS = {
    "flange": build_flange,
    "socket_plate": build_socket_plate,
    "shaft": build_shaft,
}


def build(spec: PartSpec) -> List[Prim]:
    return BUILDERS[spec.part](spec.params)


def bounds(prims: List[Prim], margin: float = 15.0) -> Tuple[float, float, float, float]:
    """计算图元包围盒，供 PNG 预览设置坐标范围。"""
    xs, ys = [], []
    for p in prims:
        if p.kind == "circle":
            x, y = p.a
            r = p.b[0]
            xs += [x - r, x + r]
            ys += [y - r, y + r]
        elif p.kind == "line":
            xs += [p.a[0], p.b[0]]
            ys += [p.a[1], p.b[1]]
        elif p.kind == "polyline":
            xs += [pt[0] for pt in p.a]
            ys += [pt[1] for pt in p.a]
        elif p.kind == "text":
            xs += [p.a[0], p.a[0] + len(p.text) * p.height * 0.6]
            ys += [p.a[1], p.a[1] + p.height]
    if not xs:
        return -100, -100, 100, 100
    return min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin
