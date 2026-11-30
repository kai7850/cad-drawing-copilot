# -*- coding: utf-8 -*-
"""dxf_writer.py — 把图元列表写成 DXF 工程图（ezdxf 后端）。"""

from __future__ import annotations

import os
from typing import List

import ezdxf

from geometry import LAYERS, Prim


def write_dxf(prims: List[Prim], path: str, title: str = "") -> str:
    """输出 R2010 格式 DXF，单位 mm，图层按 OUTLINE/CENTER/HIDDEN/NOTE 分开。"""
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4        # 4 = millimeters
    if title:
        doc.header["$DWGCODEPAGE"] = "ANSI_1252"

    for name, style in LAYERS.items():
        try:
            doc.layers.add(name, color=style["color"], linetype=style["linetype"])
        except Exception:              # noqa: BLE001 — 线型不存在时退回默认
            try:
                doc.layers.add(name, color=style["color"])
            except Exception:
                pass

    msp = doc.modelspace()
    for p in prims:
        attribs = {"layer": p.layer}
        if p.kind == "circle":
            msp.add_circle(p.a, p.b[0], dxfattribs=attribs)
        elif p.kind == "line":
            msp.add_line(p.a, p.b, dxfattribs=attribs)
        elif p.kind == "polyline":
            msp.add_lwpolyline(list(p.a), close=p.close, dxfattribs=attribs)
        elif p.kind == "text":
            msp.add_text(
                p.text,
                dxfattribs={**attribs, "height": p.height, "insert": p.a},
            )
        else:
            raise ValueError(f"未知图元类型 {p.kind!r}")

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    doc.saveas(path)
    return path
