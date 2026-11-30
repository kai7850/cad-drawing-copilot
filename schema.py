# -*- coding: utf-8 -*-
"""
schema.py — 零件参数模式定义、类型转换与工程约束校验。

设计要点：无论参数来自尺寸表、规则解析器还是大模型，都必须先通过
同一套 schema 校验，再交给确定性几何代码出图。AI 只负责语义解析，
不参与尺寸计算与几何构造。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

PARTS: Dict[str, Dict[str, Any]] = {
    "flange": {
        "label": "法兰盘 / Flange",
        "keywords": ["法兰盘", "法兰", "flange"],
        "fields": {
            "outer_d":   {"type": float, "unit": "mm", "desc": "外径", "default": 120.0},
            "inner_d":   {"type": float, "unit": "mm", "desc": "中心孔直径", "default": 40.0},
            "pcd":       {"type": float, "unit": "mm", "desc": "螺栓分布圆直径", "default": 90.0},
            "bolt_n":    {"type": int,   "unit": "-",  "desc": "螺栓孔数量", "default": 6},
            "bolt_d":    {"type": float, "unit": "mm", "desc": "螺栓孔直径", "default": 10.0},
            "thickness": {"type": float, "unit": "mm", "desc": "厚度", "default": 12.0},
        },
        "required": ["outer_d", "inner_d", "pcd", "bolt_n", "bolt_d", "thickness"],
    },
    "socket_plate": {
        "label": "插座安装板 / Socket mounting plate",
        "keywords": ["插座安装板", "插座板", "安装板", "面板", "socket plate", "plate", "socket"],
        "fields": {
            "width":   {"type": float, "unit": "mm", "desc": "板宽", "default": 160.0},
            "height":  {"type": float, "unit": "mm", "desc": "板高", "default": 100.0},
            "hole_d":  {"type": float, "unit": "mm", "desc": "安装孔直径", "default": 6.5},
            "pitch_x": {"type": float, "unit": "mm", "desc": "孔列横向中心距", "default": 140.0},
            "pitch_y": {"type": float, "unit": "mm", "desc": "孔行纵向中心距", "default": 80.0},
            "rows":    {"type": int,   "unit": "-",  "desc": "行数", "default": 2},
            "cols":    {"type": int,   "unit": "-",  "desc": "列数", "default": 2},
            "plate_t": {"type": float, "unit": "mm", "desc": "板厚", "default": 3.0},
        },
        "required": ["width", "height", "hole_d", "pitch_x", "pitch_y", "rows", "cols", "plate_t"],
    },
    "shaft": {
        "label": "阶梯轴 / Stepped shaft",
        "keywords": ["阶梯轴", "shaft", "轴"],
        "fields": {
            "d1": {"type": float, "unit": "mm", "desc": "第 1 段直径", "default": 20.0},
            "l1": {"type": float, "unit": "mm", "desc": "第 1 段长度", "default": 30.0},
            "d2": {"type": float, "unit": "mm", "desc": "第 2 段直径", "default": 30.0},
            "l2": {"type": float, "unit": "mm", "desc": "第 2 段长度", "default": 50.0},
            "d3": {"type": float, "unit": "mm", "desc": "第 3 段直径", "default": 20.0},
            "l3": {"type": float, "unit": "mm", "desc": "第 3 段长度", "default": 25.0},
        },
        "required": ["d1", "l1", "d2", "l2", "d3", "l3"],
    },
}


@dataclass
class PartSpec:
    """解析结果：零件类型 + 规范化参数 + 参数来源。"""

    part: str
    params: Dict[str, Any]
    source: str                      # "rule" | "llm" | "json"
    raw_text: str = ""
    warnings: List[str] = None       # type: ignore[assignment]

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []

    @property
    def label(self) -> str:
        return PARTS[self.part]["label"]

    def summary(self) -> str:
        lines = [f"{self.label}  [参数来源: {self.source}]"]
        for k, v in self.params.items():
            meta = PARTS[self.part]["fields"][k]
            lines.append(f"  {k:<10} = {v:<10} {meta['unit']:<3}  {meta['desc']}")
        for w in self.warnings:
            lines.append(f"  [提醒] {w}")
        return "\n".join(lines)


def detect_part(text: str) -> str:
    """按关键词长度优先匹配零件类型（长词优先，避免「轴」误命中「轴承」）。"""
    best, best_len = None, -1
    for name, meta in PARTS.items():
        for kw in meta["keywords"]:
            if kw.lower() in text.lower() and len(kw) > best_len:
                best, best_len = name, len(kw)
    return best or "flange"


def _check_geometry(part: str, p: Dict[str, Any]) -> List[str]:
    """工程合理性校验：硬约束抛异常，软约束给出提醒。"""
    warnings: List[str] = []
    if part == "flange":
        if not (0 < p["inner_d"] < p["pcd"] < p["outer_d"]):
            raise ValueError(
                f"法兰尺寸不合理：需满足 中心孔 < 分布圆 < 外径，"
                f"当前 {p['inner_d']} / {p['pcd']} / {p['outer_d']}"
            )
        if p["pcd"] / 2 + p["bolt_d"] / 2 >= p["outer_d"] / 2:
            raise ValueError("螺栓孔超出法兰外圆，请减小分布圆或孔径")
        if not (3 <= p["bolt_n"] <= 24):
            raise ValueError(f"螺栓孔数量 {p['bolt_n']} 超出 3–24 的合理范围")
        if p["thickness"] <= 0:
            raise ValueError("厚度必须为正")
        if p["pcd"] / 2 - p["bolt_d"] / 2 <= p["inner_d"] / 2:
            warnings.append("螺栓孔与中心孔距离较近，注意壁厚")
    elif part == "socket_plate":
        if p["pitch_x"] + p["hole_d"] > p["width"]:
            raise ValueError("横向孔距 + 孔径 超过板宽")
        if p["pitch_y"] + p["hole_d"] > p["height"]:
            raise ValueError("纵向孔距 + 孔径 超过板高")
        if not (1 <= p["rows"] <= 10 and 1 <= p["cols"] <= 10):
            raise ValueError("行数 / 列数需在 1–10 之间")
        if min(p["rows"], p["cols"]) > 1:
            if p["pitch_x"] / max(p["cols"] - 1, 1) < p["hole_d"] * 1.5:
                warnings.append("横向孔间距偏小")
            if p["pitch_y"] / max(p["rows"] - 1, 1) < p["hole_d"] * 1.5:
                warnings.append("纵向孔间距偏小")
        if p["plate_t"] <= 0:
            raise ValueError("板厚必须为正")
    elif part == "shaft":
        for k in ("d1", "l1", "d2", "l2", "d3", "l3"):
            if p[k] <= 0:
                raise ValueError(f"{k} 必须为正")
        if p["d2"] < max(p["d1"], p["d3"]):
            warnings.append("中间段直径小于端部，非常规阶梯轴结构")
    return warnings


def coerce_and_validate(part: str, params: Dict[str, Any],
                        strict: bool = True) -> Tuple[Dict[str, Any], List[str]]:
    """类型转换 + 补默认值 + 工程约束校验，返回 (规范化参数, 提醒列表)。"""
    if part not in PARTS:
        raise ValueError(f"未知零件类型 {part!r}，可用: {', '.join(PARTS)}")
    meta = PARTS[part]
    out: Dict[str, Any] = {}
    for key, spec in meta["fields"].items():
        if key in params and params[key] not in (None, ""):
            out[key] = spec["type"](params[key])
        elif strict and key in meta["required"]:
            raise ValueError(f"缺少必填参数 {key}（{spec['desc']}）")
        else:
            out[key] = spec["default"]
    warnings = _check_geometry(part, out)
    return out, warnings


def schema_for_prompt() -> str:
    """生成给大模型的字段说明（LLM 输出必须映射到的目标 schema）。"""
    blocks = []
    for name, meta in PARTS.items():
        fields = ", ".join(
            f"{k}({v['type'].__name__}, {v['desc']}, {v['unit']})"
            for k, v in meta["fields"].items()
        )
        blocks.append(f"- part='{name}': {fields}")
    return "\n".join(blocks)
