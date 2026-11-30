# -*- coding: utf-8 -*-
"""preview.py — 把同一份图元列表渲染成 PNG 预览（matplotlib 后端）。"""

from __future__ import annotations

import os
from typing import List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle

from geometry import Prim, bounds

STYLES = {
    "OUTLINE": {"color": "#1a1a1a", "lw": 1.5, "ls": "-"},
    "CENTER":  {"color": "#d62728", "lw": 0.8, "ls": "-."},
    "HIDDEN":  {"color": "#8c8c8c", "lw": 0.9, "ls": "--"},
    "DIM":     {"color": "#2ca02c", "lw": 1.0, "ls": "-"},
    "NOTE":    {"color": "#1f4e9c", "lw": 1.0, "ls": "-"},
}


def render_png(prims: List[Prim], path: str, title: str = "") -> str:
    x0, y0, x1, y1 = bounds(prims)
    fig, ax = plt.subplots(figsize=(13, 8))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    for p in prims:
        st = STYLES.get(p.layer, STYLES["OUTLINE"])
        if p.kind == "circle":
            ax.add_patch(Circle(p.a, p.b[0], fill=False,
                                edgecolor=st["color"], lw=st["lw"], ls=st["ls"]))
        elif p.kind == "line":
            ax.plot([p.a[0], p.b[0]], [p.a[1], p.b[1]],
                    color=st["color"], lw=st["lw"], ls=st["ls"])
        elif p.kind == "polyline":
            pts = list(p.a)
            if p.close and pts:
                pts.append(pts[0])
            ax.plot([q[0] for q in pts], [q[1] for q in pts],
                    color=st["color"], lw=st["lw"], ls=st["ls"])
        elif p.kind == "text":
            ax.text(p.a[0], p.a[1], p.text,
                    fontsize=max(6, p.height * 2.3),
                    color=STYLES["NOTE"]["color"],
                    family="monospace", va="baseline")

    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")
    if title:
        ax.set_title(title, fontsize=11, color="#333333", pad=8)

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path
