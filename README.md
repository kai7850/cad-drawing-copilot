# cad-drawing-copilot · 自然语言驱动的参数化工程图生成

![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![ezdxf](https://img.shields.io/badge/DXF-ezdxf-green)
![Offline](https://img.shields.io/badge/offline-capable-brightgreen)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

一句中文描述或一个 JSON 尺寸表 → 自动产出 **DXF 工程图 + PNG 预览**，支持法兰盘、插座安装板、阶梯轴三类典型零件。

离线可用，不需要 API Key；可选接入大模型做语义解析。

---

## 核心思路：把 AI 关在可控边界里

让大模型直接「画图纸」是危险的——它可能编出不存在的尺寸、破坏几何约束，而且结果不可复现。本项目反过来设计：

```
自然语言 / 尺寸表
      │
      ▼
 参数解析（规则解析器 或 可选 LLM）   ← AI 只在这里工作，且只输出结构化数值
      │
      ▼
 统一 Schema：类型转换 + 工程约束校验  ← 离谱尺寸在这里被拦下
      │
      ▼
 确定性几何构造 → 图元中间表示        ← 纯代码，无随机性，可复现
      │
      ├──▶ DXF 后端 (ezdxf)   → 可在 CAD 中直接打开、继续编辑
      └──▶ PNG 后端 (matplotlib) → 快速预览
```

三条输入路径（JSON 尺寸表 / 规则解析 / LLM）**汇入同一套 schema 校验**，几何由确定性代码生成。因此「预览看到的」和「CAD 打开的」完全一致，模型换不换、换哪家，出图结果不受影响。

## 效果预览

**法兰盘**（自然语言输入：`法兰盘 外径120 内径40 分布圆90 6个M10孔 厚12`）

![法兰盘工程图](examples/preview/flange.png)

**插座安装板**（`宽160 高100 孔径6.5 横向孔距140 纵向孔距80 2行2列 板厚3`）

![插座安装板工程图](examples/preview/socket_plate.png)

**阶梯轴**（`d1=20 l1=30 d2=30 l2=50 d3=20 l3=25`）

![阶梯轴工程图](examples/preview/shaft.png)

主视图 + 侧视图、中心线、隐藏线、分层（OUTLINE / CENTER / HIDDEN / NOTE）、单位 mm、参数说明块，DXF 读回 audit 0 错误。

## 支持的零件与参数

| 零件 | 参数 | 工程约束校验 |
| --- | --- | --- |
| `flange` 法兰盘 | `outer_d` `inner_d` `pcd` `bolt_n` `bolt_d` `thickness` | 中心孔 < 分布圆 < 外径；螺栓孔不得超出外圆；孔数 3–24 |
| `socket_plate` 插座安装板 | `width` `height` `hole_d` `pitch_x` `pitch_y` `rows` `cols` `plate_t` | 孔距 + 孔径 ≤ 板宽/板高；行列 1–10；孔间距过小给出提醒 |
| `shaft` 阶梯轴 | `d1` `l1` `d2` `l2` `d3` `l3` | 各段直径/长度为正；中间段小于端部时给出提醒 |

校验是**硬约束**：不满足直接拒绝出图，不会生成一张看似正常实则没法加工的图。

```bash
$ python main.py "法兰盘 外径100 内径80 分布圆95 6个M10孔 厚5"
[失败] 螺栓孔超出法兰外圆，请减小分布圆或孔径
```

## 快速开始

```bash
git clone https://github.com/kai7850/cad-drawing-copilot.git
cd cad-drawing-copilot
pip install -r requirements.txt

python main.py --demo                       # 一次生成三个内置示例
python main.py "法兰盘 外径120 内径40 分布圆90 6个M10孔 厚12"
python main.py --json examples/flange.json  # 尺寸表驱动（工程实际最常用）
python main.py --part socket_plate "宽200 高120 孔径8 孔距X170 孔距Y90 2行3列 板厚4"
```

输出到 `output/`：同名 `.dxf`（可用 AutoCAD / LibreCAD / DraftSight 打开）与 `.png`。

**可选：启用大模型解析**

```bash
set OPENAI_API_KEY=______
set OPENAI_BASE_URL=https://api.openai.com/v1   # 兼容接口均可
set OPENAI_MODEL=gpt-4o-mini
python main.py --llm "帮我画一个外径150、中心孔55、8个M12螺栓孔、厚16的法兰"
```

未设置密钥时自动回退到离线规则解析，功能不受影响。模型输出同样要经过 schema 校验，编造的尺寸会被拦下。

**作为库调用**

```python
from parser import parse
from geometry import build
from dxf_writer import write_dxf
from preview import render_png

spec = parse("flange OD=140 ID=50 PCD=110 bolt count 8 bolt diameter 12 thickness 16")
print(spec.summary())
prims = build(spec)
write_dxf(prims, "output/flange.dxf")
render_png(prims, "output/flange.png")
```

## 架构

| 文件 | 职责 |
| --- | --- |
| `schema.py` | 零件参数模式、类型转换、默认值、工程约束校验 |
| `parser.py` | 三条输入路径解析（JSON / 规则 / LLM），统一输出 `PartSpec` |
| `geometry.py` | 确定性几何构造，产出与后端无关的图元列表 `Prim` |
| `dxf_writer.py` | ezdxf 后端：图层、线型、单位、实体写出 |
| `preview.py` | matplotlib 后端：同一份图元渲染成 PNG |
| `main.py` | CLI 与批量示例 |

图元中间表示是关键：新增一种输出格式（SVG、PDF、Web 预览）只需加一个后端，几何逻辑不用改。

## 项目结构

```
cad-drawing-copilot/
├── main.py                 # CLI 入口
├── schema.py  parser.py  geometry.py
├── dxf_writer.py  preview.py
├── examples/
│   ├── flange.json  socket_plate.json  shaft.json   # 尺寸表示例
│   └── preview/                                     # 预览图
├── output/                 # 运行时生成（不入库）
├── requirements.txt
├── LICENSE
└── README.md
```

## 局限与后续

- 目前三类零件、二维主/侧视图，未做剖面线、形位公差、表面粗糙度标注与三维模型。
- 规则解析器覆盖常见中文 / 英文写法，复杂长句建议直接用 JSON 尺寸表或开启 LLM。
- 尺寸标注以参数说明块呈现，未使用 AutoCAD 关联式 DIMENSION 实体。
- 后续可扩展：更多零件族（轴承座、联轴器、键槽）、从 Excel 尺寸表批量出图、GD&T 标注、DXF 模板与图框。

## License

MIT
