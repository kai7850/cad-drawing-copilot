# 参数化工程图生成

`cad-drawing-copilot` · 中文描述 / JSON 尺寸表 → DXF + PNG · Python 3.9+ · MIT 许可

一句中文描述或一份 JSON 尺寸表，自动产出可在 CAD 中打开的 DXF 工程图和 PNG 预览，
支持法兰盘、插座安装板、阶梯轴三类常见零件。离线可用，不需要 API Key。

---

## 思路：把 AI 关在可控边界里

让大模型直接「画图纸」是有风险的——它可能编出不存在的尺寸、破坏几何约束，而且结果不可复现。
这里反过来设计：

```
中文描述 / 尺寸表 / 大模型
        ↓
   参数解析        ← 大模型只在这里工作，且只输出结构化数值
        ↓
   统一参数校验     ← 类型转换 + 工程约束，离谱尺寸在这里被拦下
        ↓
   确定性几何构造   ← 纯代码，无随机性，可复现
        ↓
   图元中间表示
     ├─ DXF 后端 (ezdxf)      → CAD 中直接打开、继续编辑
     └─ PNG 后端 (matplotlib) → 快速预览
```

三条输入路径汇入同一套校验，几何由确定性代码生成，所以「预览看到的」和「CAD 打开的」
完全一致；模型换不换、换哪家，都不影响出图结果。

## 效果预览

**法兰盘**（输入：`法兰盘 外径120 内径40 分布圆90 6个M10孔 厚12`）

![法兰盘工程图](examples/preview/flange.png)

**插座安装板**（`宽160 高100 孔径6.5 横向孔距140 纵向孔距80 2行2列 板厚3`）

![插座安装板工程图](examples/preview/socket_plate.png)

**阶梯轴**（`d1=20 l1=30 d2=30 l2=50 d3=20 l3=25`）

![阶梯轴工程图](examples/preview/shaft.png)

每张图含主视图与侧视图、中心线、隐藏线，按 `OUTLINE / CENTER / HIDDEN / NOTE` 分层，
单位为 mm，附参数说明块。生成的 6 份 DXF 已用 ezdxf 读回校验，audit 0 错误。

## 支持的零件

| 零件 | 参数 | 工程约束 |
| --- | --- | --- |
| 法兰盘 `flange` | 外径、内径、分布圆、孔数、孔径、厚度 | 中心孔 < 分布圆 < 外径；螺栓孔不得超出外圆；孔数 3–24 |
| 插座安装板 `socket_plate` | 板宽、板高、孔径、横/纵孔距、行列数、板厚 | 孔距 + 孔径 ≤ 板宽/板高；行列 1–10；孔距过小给出提醒 |
| 阶梯轴 `shaft` | 三段直径与长度 `d1 l1 d2 l2 d3 l3` | 各段为正；中间段小于端部时给出提醒 |

校验是硬约束，不满足直接拒绝出图，不会给出一张看着正常却没法加工的图：

```bash
$ python main.py "法兰盘 外径100 内径80 分布圆95 6个M10孔 厚5"
[失败] 螺栓孔超出法兰外圆，请减小分布圆或孔径
```

## 跑起来

```bash
git clone https://github.com/kai7850/cad-drawing-copilot.git
cd cad-drawing-copilot
pip install -r requirements.txt

python main.py --demo                        # 一次生成三个内置示例
python main.py "法兰盘 外径120 内径40 分布圆90 6个M10孔 厚12"
python main.py --json examples/flange.json   # 尺寸表驱动，工程上最常用
```

输出到 `output/`：同名 `.dxf`（AutoCAD / LibreCAD / DraftSight 可直接打开）和 `.png`。

**可选：启用大模型解析**

```bash
set OPENAI_API_KEY=______
set OPENAI_BASE_URL=https://api.openai.com/v1   # 兼容接口均可
python main.py --llm "帮我画一个外径150、中心孔55、8个M12螺栓孔、厚16的法兰"
```

未设置密钥时自动回退到离线规则解析，功能不受影响；模型输出同样要经过参数校验，
编造的尺寸会被拦下。

**作为库调用**

```python
from parser import parse
from geometry import build
from dxf_writer import write_dxf
from preview import render_png

spec = parse("flange OD=140 ID=50 PCD=110 bolt count 8 bolt diameter 12 thickness 16")
prims = build(spec)
write_dxf(prims, "output/flange.dxf")
render_png(prims, "output/flange.png")
```

## 代码结构

| 文件 | 职责 |
| --- | --- |
| `schema.py` | 参数模式、类型转换、默认值与工程约束校验 |
| `parser.py` | 三条输入路径（JSON / 规则 / 大模型）统一输出 `PartSpec` |
| `geometry.py` | 确定性几何构造，产出与后端无关的图元列表 |
| `dxf_writer.py` | ezdxf 后端：图层、线型、单位、实体写出 |
| `preview.py` | matplotlib 后端：同一份图元渲染成 PNG |
| `main.py` | 命令行入口与示例 |

图元中间表示是关键：以后要加 SVG、PDF 或 Web 预览，只需新增一个后端，几何逻辑不用改。

## 局限与后续

- 目前三类零件、二维主/侧视图，未做剖面线、形位公差、表面粗糙度标注和三维模型。
- 规则解析覆盖常见中英文写法；复杂长句建议直接用 JSON 尺寸表，或开启大模型解析。
- 尺寸以参数说明块呈现，未使用 AutoCAD 关联式 DIMENSION 实体。
- 后续可扩展：更多零件族（轴承座、联轴器、键槽）、从 Excel 尺寸表批量出图、图框模板。

## 实现过程

- 最早让大模型直接输出图形，尺寸会飘。后来改成「大模型只做语义解析 → 统一 schema 校验 → 确定性代码生成几何」，AI 解析错了也进不了几何层。
- 工程约束放在 schema 里拦：分布圆大于外径、孔压到边界这类输入直接报错，不生成废图。
- 规则解析第一版漏了「2 行 2 列」这种写法；PNG 标题用中文时字体缺字，改成英文标题；法兰图多余的辐射中心线、过远的侧视图，也是看图之后才删掉和拉近的。
- DXF 写完用 ezdxf 读回做 audit，6 份图 0 错误、单位 mm，才把预览图放进仓库。

## 许可

MIT
