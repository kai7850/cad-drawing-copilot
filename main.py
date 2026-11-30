# -*- coding: utf-8 -*-
"""
main.py — 自然语言 / 尺寸表 → 参数化工程图 (DXF + PNG)。

用法
----
    python main.py --demo
    python main.py "法兰盘 外径120 内径40 分布圆90 6个M10孔 厚12"
    python main.py --json examples/flange.json
    python main.py --llm "帮我画一个外径150、中心孔50、8个M12孔的法兰"
    python main.py "宽200 高120 孔径8 孔距X170 孔距Y90 2行3列" --part socket_plate
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Tuple

from dxf_writer import write_dxf
from geometry import build
from parser import parse
from preview import render_png
from schema import PARTS, PartSpec

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE, "output")

DEMOS = [
    ("flange_demo", "法兰盘 外径120 内径40 分布圆90 6个M10孔 厚12"),
    ("socket_plate_demo", "插座安装板 宽160 高100 孔径6.5 横向孔距140 纵向孔距80 2行2列 板厚3"),
    ("shaft_demo", "阶梯轴 d1=20 l1=30 d2=30 l2=50 d3=20 l3=25"),
]


def generate(text: str, part: str = None, use_llm: bool = False,
             json_mode: bool = False, name: str = None,
             out_dir: str = OUT_DIR) -> Tuple[PartSpec, str, str]:
    """解析 → 校验 → 几何 → 双后端渲染。"""
    spec = parse(text, part=part, use_llm=use_llm, json_mode=json_mode)
    prims = build(spec)

    stem = name or spec.part
    dxf_path = os.path.join(out_dir, f"{stem}.dxf")
    png_path = os.path.join(out_dir, f"{stem}.png")
    # 图内文字统一用英文，避免 CAD / matplotlib 中文字体缺失
    title_en = f"{spec.part.replace('_', ' ').upper()}  |  source: {spec.source}"
    write_dxf(prims, dxf_path, title=title_en)
    render_png(prims, png_path, title=title_en)

    print(spec.summary())
    print(f"  DXF -> {dxf_path}")
    print(f"  PNG -> {png_path}")
    return spec, dxf_path, png_path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="自然语言 / 尺寸表驱动的参数化工程图生成",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("text", nargs="?", help="零件描述文本，或 JSON 尺寸表文件路径")
    ap.add_argument("--part", choices=list(PARTS), help="手工指定零件类型")
    ap.add_argument("--json", action="store_true", help="按 JSON 尺寸表解析")
    ap.add_argument("--llm", action="store_true", help="启用大模型语义解析（需 OPENAI_API_KEY）")
    ap.add_argument("--name", help="输出文件名前缀")
    ap.add_argument("--out", default=OUT_DIR, help="输出目录")
    ap.add_argument("--demo", action="store_true", help="生成全部内置示例")
    args = ap.parse_args(argv)

    try:
        if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    os.makedirs(args.out, exist_ok=True)

    if args.demo:
        for name, text in DEMOS:
            print("-" * 64)
            print("输入:", text)
            try:
                generate(text, name=name, out_dir=args.out)
            except ValueError as exc:
                print(f"[失败] {exc}", file=sys.stderr)
                return 1
        return 0

    if not args.text:
        ap.print_help()
        return 2

    try:
        generate(args.text, part=args.part, use_llm=args.llm,
                 json_mode=args.json, name=args.name, out_dir=args.out)
    except (ValueError, FileNotFoundError) as exc:
        print(f"[失败] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
