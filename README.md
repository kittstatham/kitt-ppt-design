<div align="center">

# kitt-ppt-design

**给 AI 用的高审美 PPT 设计 Skill：融合浅蓝科技地球封面、54 种原生可编辑商业/数据/战略/动效页型、免费可商用普惠体 + Barlow 分体排版、既有母版美化与暖金书法结尾，零依赖输出原生可编辑 PPTX。**

[![Version](https://img.shields.io/badge/version-v3.6.0-1d4ed8?style=flat-square)](./SKILL.md)
[![Runtime](https://img.shields.io/badge/python-%E2%89%A53.9%20%2B%20Pillow-0f2a52?style=flat-square)](./SKILL.md)
[![Dependencies](https://img.shields.io/badge/python--pptx%20dependency-0-059669?style=flat-square)](./scripts/build_ppt.py)
[![License](https://img.shields.io/badge/license-MIT-3b82f6?style=flat-square)](./LICENSE)

</div>

---

直接让 AI 做汇报 PPT，经常出现版式杂乱带默认灰影、圆角变形、中文字体跨设备回退错位，或者把整页渲染成大图无法改字、结尾金句页缺乏情绪收束的问题。

这个 Skill 的做法很简单：**把浅蓝白科技实景封面、完整商业数据与战略页型（Bento / 开放横柱 / 增长桥瀑布图 / 转化漏斗 / 目标子弹图 / 100% 堆叠占比 / 四象限矩阵 / 规格对照 / 非对称阶段叙事）、五段连续渐变重点列、三方职责矩阵、暖金书法结尾金句页，与纯 Python 标准库 + Pillow 的原生 OOXML 富文本工具链收在一起**。无需安装 `python-pptx` 或 `matplotlib`，一份 JSON 即可组合全部 25 种页型，并由自动化体检、数值-图形同源校验、SHA-256 指纹绑定与多页 Contact Sheet 渲染兜底。

## 效果预览

以下为同一份 **54 页全量模板母本** 的总览（完整覆盖全部 **54 种原生可编辑页型** + 原生 OOXML 页间切换与图表入场动效 + 100% 免费可商用 `Alibaba PuHuiTi` + `Barlow` 字体；P54 书法主标为可移动/替换的透明 PNG，支持 `--emit-both` 同步输出全文本可编辑替代版）：

<p align="center">
  <img src="examples/preview-templates-54-p1-v362.png" alt="kitt-ppt-design 54 页全量模板母本总览（P01-P27）" />
  <br />
  <img src="examples/preview-templates-54-p2-v362.png" alt="kitt-ppt-design 54 页全量模板母本总览（P28-P54）" />
  <br />
  <sub><strong>54 页全量模板母本总览</strong> · 原生可编辑 OOXML + 动效，零 <code>python-pptx</code> 依赖 · <a href="./assets/kitt-ppt-templates-54.pptx">下载 54 页全量模板 (.pptx)</a> · <a href="./assets/closing-quote-calligraphy.pptx">书法结尾样页 (.pptx)</a></sub>
</p>

> 预览图中的指标、模式名称与金句均为虚构示例数据，只展示版式和质感；实际使用时按你的真实汇报内容替换即可。

---

## 能解决什么问题

- **25 种原生页型覆盖全场景**：完整涵盖浅蓝科技地球/冷蓝实景封面、Bento 数据总览、水平柱状图、增长桥瀑布图、转化漏斗、目标子弹图、100% 堆叠占比、四象限战略矩阵、开放三列能力、关键规格对照、五段渐变对照列、三方职责矩阵、前后强对比、非对称阶段路线与暖金书法收尾。
- **单段富文本 + 零灰影原生 OOXML**：零第三方 `python-pptx` 依赖，原生支持单段多样式富文本（超大数字+单位、主句关键词异色高亮）、清零主题默认灰影、只用 `#1D6EF5` 蓝色柔影、等比换算圆角，并为每个中文 run 双声明 `<a:ea>` + `<a:latin>`。
- **既有企业 PPT 局部美化不毁母版**：支持保留原画布尺寸、企业母版底纹、动态页码与用户指定不改区，并通过 `--preserve-from` 对保留区 XML 做逐字节一致性校验。
- **体检门禁 + Contact Sheet 总览兜底**：黑底白字书法图一键提取实心饱满 RGBA PNG 并自动光学对齐；交付前跑通全字段体检、SHA-256 指纹绑定与 `--contact-sheet` 整套多页视觉节奏总览。

---

## 工作流程

```mermaid
flowchart LR
    A["确认主题与页型"] --> B{"选定模式"}
    B -->|"蓝白整套汇报"| C["Deep / Light 双风格隔离"]
    B -->|"书法结尾金句"| D["负空间生图 + 书法抠图"]
    B -->|"既有PPT美化"| E["锁定母版与保留区"]
    C --> F["原生 OOXML 构建器"]
    D --> F
    E --> F
    F --> G["自动化体检 + Contact Sheet 渲染"]
    G -->|"通过"| H["交付原生可编辑 PPTX"]
    G -->|"拦截"| I["定位缺陷并修正"]
```

---

## 25 种原生页型速查

| 页型 ID | 分类 | 适用场景 | 核心视觉配方 |
|---|---|---|---|
| `cover` | 开场与过渡 | 汇报开场 | 浅蓝科技地球/冷蓝大场景实景封面（自动亮/暗适配）/ `light` / `deep` |
| `agenda` | 开场与过渡 | 目录与议程 | 2–4 章卡片，`light` 用 `01 /` 文字号、`deep` 用实心蓝标 |
| `apple-section-divider` | 开场与过渡 | 章节过渡 | 110pt `#1D6EF5` 超大编号 + 42pt 墨蓝章节名 + ≥60% 呼吸留白 |
| `statement` | 开场与过渡 | 核心观点宣言 | 无卡片 40pt 大字宣言 + 单段富文本关键词异色高亮 + 细线收尾 |
| `bento-grid` | 数据与图表 | 核心数据总览 | 非对称便当盒 + 数学比例进度条 + 皇家蓝焦点卡 + 墨蓝结论条 |
| `apple-bar-chart` | 数据与图表 | 水平对比柱图 | 开放画布严格数学比例柱条 + 零网格线 + 单皇家蓝焦柱 |
| `apple-bento-6` | 数据与图表 | 全景 Bento 墙 | 真六格（30/40/30）+ 严格比例竖向增长柱趋势卡，纯浅蓝白 |
| `waterfall` | 数据与图表 | 增长桥/利润桥 | 严格累计和校验 + 阶梯连线 + 增项天蓝/减项克制红/期末皇家蓝 |
| `funnel` | 数据与图表 | 转化漏斗分析 | 严格等比居中渐浅蓝漏斗条 + 独立对齐转化率列 + 右侧洞察卡 |
| `bullet` | 数据与图表 | 目标达成子弹图 | 定性区间带 + 实际条 + 墨蓝目标基准竖线 + 达成率读数 |
| `stacked-bar` | 数据与图表 | 结构占比堆叠条 | 2–4 段同色系蓝阶 100% 堆叠横条，严格加总校验 |
| `hero-metric` | 数据与图表 | 单指标超大字 | 无卡片 88–108pt 主数值 + 单位混排 + 单一语义胶囊 + 45% 留白 |
| `metric-ledger` | 数据与图表 | 多维指标账单 | 3–6 行水平细线秩序 + 右对齐富文本数值 + 语义状态胶囊 |
| `kpi-cards` | 数据与图表 | KPI 与要点总览 | 3–4 枚大数字 KPI 缎面卡 + 下方要点拆解（无边线装饰条） |
| `apple-feature-open` | 方案与对照 | 三大核心能力 | 开放三列排版（44pt 指标在上 + 零冗余边框徽章 + ≥45% 留白） |
| `compare-columns` | 方案与对照 | 多方案/模式对照 | 2–3 列五段连续纵向浅蓝渐变（无深蓝硬切冠头）+ 缎面子卡 |
| `role-matrix` | 方案与对照 | 多方职责矩阵 | 白瓷蓝核心 / 浅香槟协同 / 冷珠灰蓝兜底 + 图例 + 跨列虚线 |
| `apple-spec-compare` | 方案与对照 | 关键规格对照 | 左 35% 选型结论 + 右 65% 同维度规格对照 + 仅推荐列浅蓝渐变 |
| `contrast-split` | 方案与对照 | 改造前后强对比 | 浅蓝白双栏大数字反差（灰蓝旧态 vs 天蓝渐变新态）+ 居中 `→` 徽章 |
| `quadrant` | 方案与对照 | 业务四象限矩阵 | 2×2 十字中轴战略矩阵，仅焦点象限浅蓝连续渐变高亮 |
| `split-statement` | 方案与对照 | 核心原则拆解 | 瑞士 16 列网格左宣言 + 垂直细线 + 右侧 2–4 条编号论点 |
| `apple-stage-roadmap` | 规划与收束 | 阶段叙事路线 | 30/40/30 非对称三阶段，仅当前阶段 40% 皇家蓝反白高亮 |
| `timeline` | 规划与收束 | 阶段与路线图 | 3–5 阶段水平连线 + 白边圆形节点徽章 + 阶段详情卡 |
| `summary` | 规划与收束 | 结论与下一步 | `light` 浅蓝柔和底盘 / `deep` 深海蓝保护层 + 3 项行动卡 |
| `closing-quote` | 规划与收束 | 情绪收束结尾页 | 5 种构图 + 暖金摄影 + 透明书法主标 + WCAG 自动渐变遮罩 + 双版本 |

未明确指定风格时，默认采用 **浅蓝白（`light`）** 展开正文、**暖金自然光（`golden-photo`）** 承接结尾金句页。

---

## 安装与使用

无需手动敲命令，直接复制下面任意一段发给 AI 即可（支持 Antigravity / Claude Code / Codex，本机需有 Python 3 + Pillow）：

**首次安装并生成整套汇报**

```text
请帮我安装 Skill：
https://github.com/kittstatham/kitt-ppt-design
装好后用它帮我做一套 4 页浅蓝白汇报 PPT：
封面 + 双模式对照页 + 三方职责矩阵 +
暖金摄影书法结尾金句页，跑完自动化体检并输出 Contact Sheet。
```

**日常使用：单页既有企业 PPT 局部美化**

```text
用 kitt-ppt-design 美化我这份 PPT 第 3 页，
保留原企业母版、顶部标题和右下角页码不动，
把下方内容重排为浅蓝白连续渐变对照列，
并做保留区 XML 校验和实图渲染核验。
```

**日常使用：单独制作书法结尾金句页**

```text
用 kitt-ppt-design 做一页 AI 分享结尾金句页，
主句「善用 AI，让想法真正发生」，
用 hybrid-inline 混排构图与暖金摄影风，
同时给我书法透明图版和全文本可编辑替代版。
```

---

## 目录结构

```text
kitt-ppt-design/
├── SKILL.md                           # Skill 主入口：3 大模式、25 种页型与铁律
├── DESIGN.md                          # 机读设计契约：蓝白双风格、苹果风模板与金句 Token
├── README.md
├── LICENSE                            # MIT 许可
├── references/
│   ├── blue-white-slides.md           # 蓝白双风格、无卡片编辑式页型与三方角色规范
│   ├── restyling-guide.md             # 既有企业 PPT 局部美化与母版保护指南
│   ├── design-system.md               # 结尾金句页 5 种构图、光学对齐与遮罩规范
│   ├── golden-photography.md          # 暖金摄影与多主题视觉意象参考
│   └── prompt-recipes.md              # 负空间背景 + 黑底白字书法生图配方
├── scripts/
│   ├── ooxml_core.py                  # 纯标准库 + Pillow 原生 OOXML、矢量几何与动效内核
│   ├── build_ppt.py                   # 54 页型全能 PPTX 构建器（含中英数字分体与动效编排）
│   ├── builders_ext.py                # 29 种扩展图表/矩阵/排期/叙事与动效页型构建器
│   ├── icons_ext.py                   # 纯原生 OOXML 矢量图标库与右侧迷你柱图解读卡
│   ├── restyle_slide.py               # 既有企业 PPT 指定页局部美化（保母版与保留区）
│   ├── audit_ppt.py                   # 自动化体检门禁 + 分列归属核验 + SHA-256 + Contact Sheet
│   ├── extract_calligraphy.py         # 书法透明图提取、实心化与安全留白修复
│   ├── build_quote_pptx.py            # 兼容入口（默认 closing-quote）
│   └── audit_quote_pptx.py            # 兼容入口（转发至 audit_ppt.py）
├── assets/
│   ├── kitt-ppt-templates-54.pptx     # 54 页全量可复用模板母本（完整覆盖全部 54 种页型与原生动效）
│   ├── closing-quote-calligraphy.pptx # 3 页书法透明图版结尾样页
│   ├── closing-quote-samples.pptx     # 3 页全文本可编辑结尾样页
│   └── backgrounds/                   # 封面科技地球底图、暖金实景底图与书法透明图（支持离线一键重建）
└── examples/
    ├── full-deck-spec.json            # 全量 54 页可复用模板 Spec
    ├── sample-spec.json               # 结尾金句页示例 Spec
    ├── preview-templates-54-p1-v362.png  # 54 页全量模板母本 Contact Sheet（P01-P27）
    ├── preview-templates-54-p2-v362.png  # 54 页全量模板母本 Contact Sheet（P28-P54）
    ├── preview-photo-cover.png        # 冷蓝大场景实景摄影封面预览图
    ├── preview-bento-grid.png         # 浅蓝白 Apple Bento 数据总览预览图
    ├── preview-contrast-split.png     # 浅蓝白前后强对比预览图
    ├── preview-hero-metric.png        # 无卡片超大数字指标页预览图
    ├── preview-metric-ledger.png      # 无卡片纵向指标账单页预览图
    ├── preview-split-statement.png    # 瑞士网格左右观点分屏页预览图
    ├── preview-compare-columns.png    # 浅蓝白五段渐变对照预览图
    ├── preview-role-matrix.png        # 浅蓝白三方职责矩阵预览图
    ├── preview-deep-cover.png         # 深蓝白瑞士栅格封面预览图
    ├── preview-calligraphy.png        # 书法透明图结尾页预览图
    └── preview-editable.png           # 全文本可编辑结尾页预览图
```

---

## 什么时候不用它

- 只需要单文件可交互 HTML 长文报告或网页看板（请改用 `kitt-blue-design`）。
- 只需要架构图、时序图、数据血缘或状态机等独立技术图谱（请改用 `kitt-diagram-design`）。
- 只需要纯文字演讲逐字稿或 Markdown 大纲，不需要 `.pptx` 视觉交付。

---

## 开源授权

本项目基于 [MIT License](./LICENSE) 开源，可自由使用、修改与商用，保留版权声明即可。
