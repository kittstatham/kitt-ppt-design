---
name: kitt-ppt-design
description: >-
  完整的 16:9 PPT 设计与原生可编辑 PPTX 工程技能（v3.7）：融合「浅蓝科技地球/冷蓝实景封面与暖金书法结尾」、
  「54 种原生可编辑商业/数据/战略/排期/叙事页型（含折线、分组柱、环形、树图、斜率、仪表盘、热力、日历、雷达、气泡、金字塔、象形、桑基、方块地图、词云、明细表、甘特、综合快报、洞察、流程、组织架构、风险矩阵、画像、旅程、案例、清单、导览、排行竞赛、三档试算及原有 25 种核心页型）」、
  「100% 免费可商用 Alibaba PuHuiTi + Barlow 中英数字分体排版」、「原生 OOXML 页间切换与入场动效」与「既有企业 PPT 母版保护」。
  内置纯 Python 标准库 + Pillow 零第三方依赖 OOXML 富文本/矢量/动效工具链、严格数学比例与数值-图形同源校验、自动化体检门禁与多页 Contact Sheet 视觉节奏总览。
  触发场景：制作整套或单页高审美蓝白/苹果风汇报 PPT、一页纸数据看板/图表/排期/矩阵 PPT、既有企业 PPT 局部美化、宽屏实景封面与书法结尾页。
  不触发场景：仅需 HTML 网页报告（改用 kitt-blue-design）、仅需独立技术拓扑图（改用 kitt-diagram-design）或纯文字大纲。
metadata:
  version: "3.7.0"
---

# Kitt PPT Design · 高审美蓝白与苹果风原生 PPT 技能 (v3.7)

将「**蓝白双风格演示体系（Deep / Light 严格隔离）** + **大场景摄影书法结尾金句页** + **既有企业 PPT 母版局部美化**」融合为一套零第三方依赖（仅 Python 3 标准库 + Pillow，无需 `python-pptx`）的原生 OOXML 工程技能。正文页与文本替代版全部为原生可编辑形状与文本框（书法版结尾页的主标题为独立透明 PNG，可移动/缩放/替换，并同步交付全文本可编辑替代版），经自动化体检与 LibreOffice 实图目视双闭环验收。

> **运行前提与调用约定**：
> - 环境仅需 **Python 3 + Pillow**（零 `python-pptx` / `numpy` 依赖）；自动出图目视验收需本机具备 `soffice` / `libreoffice`。
> - **始终在用户当前工作目录执行命令**，通过本技能目录下 `scripts/*.py` 的绝对路径调用，不把交付产物写进技能目录。

---

## 三大模式与渐进披露导航

| 模式与使用场景 | 必读规范 | 核心脚本与示例 |
|---|---|---|
| **模式 A：蓝白整套汇报 / 单页方案**（`deep` 或 `light`） | [DESIGN.md](./DESIGN.md) · [蓝白页型规范](./references/blue-white-slides.md) | `scripts/build_ppt.py` · [全量 54 页模板 Spec](./examples/full-deck-spec.json) · [54 页全量模板母本](./assets/kitt-ppt-templates-54.pptx) |
| **模式 B：大场景摄影书法结尾金句页**（5 种构图 + 双版本） | [结尾金句规范](./references/design-system.md) · [摄影意象](./references/golden-photography.md) · [生图配方](./references/prompt-recipes.md) | `scripts/extract_calligraphy.py` · `scripts/build_ppt.py --emit-both` · [书法样页](./assets/closing-quote-calligraphy.pptx) |
| **模式 C：既有企业 PPT 局部美化与母版保护** | [既有 PPT 美化指南](./references/restyling-guide.md) | `scripts/restyle_slide.py` · `scripts/audit_ppt.py --preserve-from <orig.pptx> --preserve-names ...` |

---

## 选型规则（先执行）

1. **蓝白双风格严格隔离（不混搭）**：
   - **浅蓝白（`light`，默认）**：浅蓝开场、墨蓝正文（`#0F2A52`）、三段式缎面白瓷卡（无左/顶粗装饰条）、五段连续纵向渐变重点列、三方角色矩阵、浅蓝收尾。适合方案汇报、一页纸对照、架构评审与既有 PPT 局部美化。
   - **深蓝白（`deep`）**：深海蓝三段渐变封面与收尾 + 墨蓝保护层反白结论 + 白浮正文卡。适合高管重点汇报、成果总览与季度复盘。
2. **54 种原生页型按需组合（全量纳入 [54 页模板母本](./assets/kitt-ppt-templates-54.pptx)，默认免费可商用 `Alibaba PuHuiTi` + `Barlow` 字体 + 原生 OOXML 动效）**：
   - **商业数据与战略图型（34 种）**：原有 `waterfall` / `funnel` / `bullet` / `stacked-bar` / `quadrant` + v3.6 新增 `line`（折线）· `bars`（分组柱）· `donut`（环形）· `treemap`（树图）· `slope`（斜率）· `gauges`（仪表盘）· `heat`（二维热力）· `calendar`（日历热力）· `radar`（雷达）· `bubble`（气泡）· `pyramid`（金字塔）· `pict`（象形占比）· `sankey`（桑基）· `tilemap`（方块地图）· `wordcloud`（词云）· `table`（明细表）· `gantt`（甘特）· `dash`（综合快报）· `insight`（数据洞察）· `flow`（流程图）· `org`（组织架构）· `risk`（风险矩阵）· `persona`（用户画像）· `journey`（用户旅程）· `cases`（标杆案例）· `checklist`（行动清单）· `guide`（导览）· `race`（排行竞赛动效）· `sim`（三档情景试算）。
   - **苹果风浅蓝白模板（6 种）**：`apple-section-divider`（极简大字章节过渡）· `apple-bar-chart`（开放式严格比例水平对比柱状图）· `apple-bento-6`（真六格全景 Bento + 竖柱趋势卡）· `apple-feature-open`（开放三列核心能力）· `apple-spec-compare`（同维度关键规格对照）· `apple-stage-roadmap`（30/40/30 非对称阶段叙事）。
   - **开闭幕与招牌卡片页型（10 种）**：`cover`（冷蓝大场景实景摄影封面 / 浅蓝白缎面 / 深蓝白瑞士栅格）· `bento-grid`（浅蓝白 Apple Bento 数据展示）· `compare-columns`（浅蓝白五段连续纵向渐变重点列）· `role-matrix`（三方职责矩阵 + 跨列虚线）· `contrast-split`（浅蓝白前后强对比大数字页）· `agenda`（目录）· `kpi-cards`（KPI 总览）· `timeline`（阶段路线图）· `summary`（行动收尾）· `closing-quote`（暖金摄影书法结尾金句页）。
   - **无卡片编辑式页型（4 种）**：`statement`（核心观点宣言）· `hero-metric`（88–108pt 超大数字）· `metric-ledger`（纵向细线指标账单）· `split-statement`（瑞士左右观点分屏）。
3. **推荐旗舰节奏**：采用「冷蓝大场景实景封面 → 浅蓝白 Apple Bento 数据总览 → 五段渐变对照列 → 三方职责矩阵 → 浅蓝白前后强对比 → 暖金摄影书法结尾」的首尾呼应节奏，兼顾蓝白高级卡片质感与现代数据视觉冲击力。

---

## 标准工作流（5 步闭环）

### 第 1 步：确认边界与文案（最少打扰）
- 确认核心输入：**主题与受众、风格（`light` / `deep`）、页数与页型清单、真实文案/数据**；若是既有 PPT 局部美化，先明确**不可改动的保留区**。
- **文案铁律**：用户提供的金句与业务数据逐字保留，严禁虚构统计数字；中英文与全角标点之间不得插入多余空格。

### 第 2 步：准备可选摄影与书法素材（涉及 `closing-quote` 时）
- 背景图按 [references/prompt-recipes.md](./references/prompt-recipes.md) 预留 40%–48% 暗部负空间，禁文字与水印。
- 书法主标题走两步法：先生成**纯黑底白字**高对比毛笔图并逐字核验，再用 `extract_calligraphy.py` 提取实心饱满、统一暖白色温且零贴边的 RGBA PNG：

```bash
python3 "$SKILL_DIR/scripts/extract_calligraphy.py" \
  ./raw-calligraphy.png ./clean-calligraphy.png \
  --mode auto --tint "#F7F4ED"
```

### 第 3 步：确定性构建原生可编辑 PPTX
编写 JSON Spec 后调用 `scripts/build_ppt.py`（若含书法结尾页，追加 `--emit-both` 同步输出全文本可编辑替代版）：

```bash
python3 "$SKILL_DIR/scripts/build_ppt.py" \
  ./deck-spec.json ./output.pptx \
  --emit-both ./output-editable.pptx
```

### 第 4 步：自动化体检门禁与整套 Contact Sheet 验收
交付前必须运行 `scripts/audit_ppt.py` 并通过全部校验（`error_count == 0`），自动输出 `pptx_sha256` / `spec_sha256` 绑定指纹，并拼合多页 `Contact Sheet` 一次审视整套 PPT 的节奏、留白与明暗变化；局部美化额外附加 `--preserve-from` 与 `--preserve-names` 做保留区 XML 逐字节核验：

```bash
python3 "$SKILL_DIR/scripts/audit_ppt.py" \
  ./output.pptx \
  --spec ./deck-spec.json \
  --render ./preview_pngs \
  --contact-sheet ./contact-sheet.png
```

### 第 5 步：实图目视复核与交付
逐页检查渲染 PNG，核验无灰影、无文字截断/折行错位、渐变过渡自然、留白均衡。交付时清晰列出源 `.pptx`（及替代版）路径、已完成的验证层级与跨端字体说明。

---

## 核心铁律（不可违背）

1. **严禁伪可编辑与样式混搭**：绝不把整页渲染成大图贴入幻灯片；`deep` 与 `light` 的封面、收尾、字色严格隔离。
2. **蓝白质感四原则**：浅蓝白重点列必须使用五段连续纵向渐变（不做深蓝硬切冠头，不用深橙/浅桃悬殊对比）；普通卡片默认不加左/顶粗装饰色条，靠三段缎面渐变 + 精细浅蓝描边 + `#1D6EF5` 蓝色弥散柔影建立层次；严禁灰黑阴影。
3. **OOXML 硬规则**：标准 16:9 画布（无 `screen4x3` 残留）；清零 `<a:effectRef idx="0">` 消除默认灰影；严守 `xfrm → prstGeom → fill → ln → effectLst` 顺序；所有中文文本同时声明 `<a:ea>` + `<a:latin>` + `<a:cs>` 并启用 `wrap="square"`；圆角按短边等比公式 `min(0.5, r / min(w, h))` 换算；清理画布外负坐标残留。
4. **书法与对比度底线**：书法透明图实心率 ≥ 25%（推荐 ≥ 85%）、四边 `border_hits == 0`、基于真实墨迹 `bbox` 自动光学对齐；文字区 WCAG 对比度大标题 ≥ 3.0:1、正文/辅助句 ≥ 4.5:1，偏亮背景自动叠加可编辑定向渐变遮罩。
5. **既有母版保护**：美化既有 `.pptx` 时保留原画布尺寸、母版底纹、动态页码及用户指定不改区，并通过 XML 逐字节比对验收。
6. **去卡片化呼吸留白（v3.1）**：整套汇报不得每页都用圆角卡片包裹；优先用 `statement` / `hero-metric` / `metric-ledger` / `split-statement` 等无卡片编辑式页型维持 35%–45% 呼吸留白，靠超大字号反差、细线（Hairline）与对齐建立秩序。
