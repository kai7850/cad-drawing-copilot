# -*- coding: utf-8 -*-
"""
parser.py — 把自然语言 / 尺寸表映射到统一的参数 schema。

三条输入路径，输出同一个 PartSpec：
    1. JSON 尺寸表（最可靠，工程实际也最常用）
    2. 规则解析器（零依赖、无密钥，离线可跑）
    3. 大模型（可选，OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL）

关键点：LLM 的输出同样要经过 schema.coerce_and_validate() 的类型转换
和工程约束校验，模型给出离谱尺寸会被直接拦下，不会流到出图环节。
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Dict, Optional, Tuple

import requests

from schema import (
    PARTS,
    PartSpec,
    coerce_and_validate,
    detect_part,
    schema_for_prompt,
)

_SEP = r"[=:：\s为约]{0,4}"
_NUM = r"(\d+(?:\.\d+)?)"

FIELD_PATTERNS: Dict[str, Dict[str, list]] = {
    "flange": {
        "outer_d":   [rf"(?:外径|外圆直径|外圆|OD|outer\s*(?:d|dia|diameter)){_SEP}{_NUM}"],
        "inner_d":   [rf"(?:内径|中心孔直径|中心孔|中心孔径|ID|inner\s*(?:d|dia|diameter)|bore){_SEP}{_NUM}"],
        "pcd":       [rf"(?:分布圆|节圆|螺栓分布圆|PCD|pitch\s*circle){_SEP}{_NUM}"],
        "bolt_n":    [rf"(?:孔数|孔数量|螺栓数|螺栓孔数|bolt\s*count|number\s*of\s*holes?){_SEP}{_NUM}"],
        "bolt_d":    [rf"(?:孔径|螺栓孔径|孔直径|螺栓孔直径|bolt\s*(?:hole\s*)?(?:d|dia|diameter)){_SEP}{_NUM}"],
        "thickness": [rf"(?:厚度|板厚|厚|t\s*=|thickness){_SEP}{_NUM}"],
    },
    "socket_plate": {
        "width":   [rf"(?:板宽|宽度|宽|W\s*=|width){_SEP}{_NUM}"],
        "height":  [rf"(?:板高|高度|高|H\s*=|height){_SEP}{_NUM}"],
        "hole_d":  [rf"(?:孔径|安装孔径|孔直径|hole\s*(?:d|dia|diameter)){_SEP}{_NUM}"],
        "pitch_x": [rf"(?:横向孔距|孔距X|孔距x|X向孔距|pitch\s*X|pitch_x){_SEP}{_NUM}"],
        "pitch_y": [rf"(?:纵向孔距|孔距Y|孔距y|Y向孔距|pitch\s*Y|pitch_y){_SEP}{_NUM}"],
        "rows":    [r"(\d+)\s*行", rf"(?:行数|rows?){_SEP}{_NUM}"],
        "cols":    [r"(\d+)\s*列", rf"(?:列数|cols?|columns?){_SEP}{_NUM}"],
        "plate_t": [rf"(?:板厚|厚度|厚|t\s*=|thickness){_SEP}{_NUM}"],
    },
    "shaft": {
        "d1": [rf"(?:d1|第1段直径|第一段直径|首段直径){_SEP}{_NUM}"],
        "l1": [rf"(?:l1|第1段长度|第一段长度|首段长度){_SEP}{_NUM}"],
        "d2": [rf"(?:d2|第2段直径|第二段直径|中段直径){_SEP}{_NUM}"],
        "l2": [rf"(?:l2|第2段长度|第二段长度|中段长度){_SEP}{_NUM}"],
        "d3": [rf"(?:d3|第3段直径|第三段直径|末段直径){_SEP}{_NUM}"],
        "l3": [rf"(?:l3|第3段长度|第三段长度|末段长度){_SEP}{_NUM}"],
    },
}

# 「6个M10孔」「6-Ø10孔」「螺栓孔 6 个 Ø10」等组合写法
BOLT_PATTERNS = [
    r"(\d+)\s*(?:个|只|枚)?\s*M\s*(\d+(?:\.\d+)?)\s*(?:的?孔|螺孔|holes?)?",
    r"(\d+)\s*[-×x*]\s*(?:Ø|φ|M)?\s*(\d+(?:\.\d+)?)\s*(?:的?孔|holes?)?",
    r"(?:螺栓孔|bolt\s*holes?)\D{0,8}(\d+)\s*(?:个|只)?\D{0,4}(?:Ø|φ|M)?\s*(\d+(?:\.\d+)?)",
]


def _parse_rule(text: str, part: Optional[str]) -> Tuple[str, Dict]:
    selected = part or detect_part(text)
    params: Dict[str, float] = {}
    for key, patterns in FIELD_PATTERNS[selected].items():
        for pattern in patterns:
            m = re.search(pattern, text, flags=re.IGNORECASE)
            if m:
                params[key] = float(m.group(1))
                break

    if selected == "flange":
        for pattern in BOLT_PATTERNS:
            m = re.search(pattern, text, flags=re.IGNORECASE)
            if m:
                params["bolt_n"] = int(m.group(1))
                params["bolt_d"] = float(m.group(2))
                break

    # 未明确给出字段时补默认值，避免必填项报错
    return selected, params


def _load_json_payload(text: str) -> dict:
    if os.path.isfile(text):
        with open(text, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.IGNORECASE).strip()
    return json.loads(s)


def _parse_json(text: str, part: Optional[str]) -> Tuple[str, Dict, str]:
    data = _load_json_payload(text)
    selected = part or data.get("part") or detect_part(text)
    params = data.get("params", data)
    params = {k: v for k, v in params.items() if k in PARTS[selected]["fields"]}
    return selected, params, "json"


def _parse_llm(text: str, part: Optional[str]) -> Optional[Tuple[str, Dict, str]]:
    """可选：调用 OpenAI 兼容接口把自由文本转成结构化参数。"""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("[提示] 未设置 OPENAI_API_KEY，使用离线规则解析。", file=sys.stderr)
        return None

    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    system = (
        "你是机械设计参数提取器。把用户描述转成严格的 JSON，只输出 JSON，不要解释。\n"
        "格式：{\"part\": \"<零件类型>\", \"params\": {<字段名>: <数值>}}\n"
        "字段只能是下列之一，单位统一为 mm，缺失的字段不要编造：\n"
        + schema_for_prompt()
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    try:
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}",
                     "Content-Type": "application/json"},
            json=payload,
            timeout=40,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        data = _load_json_payload(content)
        selected = part or data.get("part") or detect_part(text)
        if selected not in PARTS:
            raise ValueError(f"模型返回了未知零件类型 {selected!r}")
        params = data.get("params", data)
        params = {k: v for k, v in params.items() if k in PARTS[selected]["fields"]}
        return selected, params, "llm"
    except Exception as exc:                       # noqa: BLE001
        print(f"[LLM 解析失败，回退规则解析] {exc}", file=sys.stderr)
        return None


def parse(text: str, part: Optional[str] = None,
          use_llm: bool = False, json_mode: bool = False) -> PartSpec:
    """统一解析入口，返回经过校验的 PartSpec。"""
    if json_mode or text.strip().startswith("{") or (
        text.strip().lower().endswith(".json") and os.path.isfile(text.strip())
    ):
        selected, params, source = _parse_json(text, part)
    else:
        result = _parse_llm(text, part) if use_llm else None
        if result:
            selected, params, source = result
        else:
            selected, params = _parse_rule(text, part)
            source = "rule"

    normalized, warnings = coerce_and_validate(selected, params)
    return PartSpec(
        part=selected,
        params=normalized,
        source=source,
        raw_text=text if source != "json" else text.strip(),
        warnings=warnings,
    )


if __name__ == "__main__":
    samples = [
        "法兰盘 外径120 内径40 分布圆90 6个M10孔 厚12",
        "flange OD=140 ID=50 PCD=110 bolt count 8 bolt diameter 12 thickness 16",
        "插座安装板 宽160 高100 孔径6.5 横向孔距140 纵向孔距80 2行2列 板厚3",
        "阶梯轴 d1=20 l1=30 d2=30 l2=50 d3=20 l3=25",
    ]
    for s in samples:
        print("-" * 60)
        print("输入:", s)
        try:
            print(parse(s).summary())
        except ValueError as exc:
            print(f"[校验失败] {exc}")
