<div align="center">

# kitt-ppt-design

**给 AI 用的完整 PPT 设计 Skill：融合深/浅蓝白汇报、既有母版局部美化与书法结尾金句页，零依赖输出 8 种原生可编辑 PPTX，开箱即用。**

[![Version](https://img.shields.io/badge/version-v3.0.1-1d4ed8?style=flat-square)](./SKILL.md)
[![Runtime](https://img.shields.io/badge/python-%E2%89%A53.9%20%2B%20Pillow-0f2a52?style=flat-square)](./SKILL.md)
[![Dependencies](https://img.shields.io/badge/python--pptx%20dependency-0-059669?style=flat-square)](./scripts/build_ppt.py)
[![License](https://img.shields.io/badge/license-MIT-3b82f6?style=flat-square)](./LICENSE)

</div>

---

直接让 AI 做汇报 PPT，经常出现版式杂乱带默认灰影、圆角变形、中文字体跨设备回退错位，或者把整页渲染成大图无法改字、结尾金句页缺乏情绪收束的问题。

这个 Skill 的做法很简单：**把深/浅蓝白双风格汇报体系、大场景书法结尾金句页、既有母版保护规则，与纯 Python 标准库 + Pillow 的原生 OOXML 工具链收在一起**。无需安装 `python-pptx`，一份 JSON 即可组合全部 8 种页型，并由 12 项自动化体检与 LibreOffice 渲染兜底。

## 效果预览

一套 Skill 同时覆盖「浅蓝白多列对照 / 角色矩阵」「深蓝白重点汇报」与「大场景书法结尾金句页」：

<table>
  <tr>
    <td width="50%" align="center">
      <img src="examples/preview-compare-columns.png" alt="浅蓝白五段连续渐变重点列对照页" />
      <br />
      <sub><strong>浅蓝白 · 五段连续渐变对照页</strong> · 缎面子卡 + 蓝色柔影 · <a href="./assets/kitt-ppt-showcase.pptx">融合样稿</a></sub>
    </td>
    <td width="50%" align="center">
      <img src="examples/preview-role-matrix.png" alt="浅蓝白三方职责矩阵页" />
      <br />
      <sub><strong>浅蓝白 · 三方职责矩阵页</strong> · 白瓷/香槟/灰蓝三色系 + 虚线扫读</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="examples/preview-deep-cover.png" alt="深蓝白重点汇报封面页" />
      <br />
      <sub><strong>深蓝白 · 重点汇报封面页</strong> · 深海蓝渐变 + 墨蓝保护层反白结论</sub>
    </td>
    <td width="50%" align="center">
      <img src="examples/preview-calligraphy.png" alt="大场景摄影书法结尾金句页" />
      <br />
      <sub><strong>结尾金句 · 书法透明图版</strong> · 光学对齐 + 同步可编辑替代版 · <a href="./assets/closing-quote-calligraphy.pptx">书法样页</a></sub>
    </td>
  </tr>
</table>

> 预览图中的指标、模式名称与金句均为虚构示例数据，只展示版式和质感；实际使用时按你的真实汇报内容替换即可。

---

## 能解决什么问题

- **一套规范打通整套汇报**：从深/浅蓝白封面、目录、KPI 总览、五段连续渐变对照列、三方职责矩阵、路线图、行动收尾，到暖金摄影书法结尾金句页，8 种页型自由混排。
- **彻底告别默认灰影与字体翻车**：零第三方 `python-pptx` 依赖，原生 OOXML 严守节点顺序、清零主题默认灰影、只用 `#1D6EF5` 蓝色柔影、等比换算圆角，并为每个中文文本框双声明 `<a:ea>` + `<a:latin>`。
- **既有企业 PPT 局部美化不毁母版**：支持保留原画布尺寸、企业母版底纹、动态页码与用户指定不改区，并通过 `--preserve-from` 对保留区 XML 做逐字节一致性校验。
- **书法抠图饱满对齐 + 12 项体检兜底**：黑底白字书法图一键提取实心饱满 RGBA PNG 并自动光学对齐；交付前跑通 12 项自动化体检与 LibreOffice 逐页渲染复核。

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
    F --> G["12 项体检 + 渲染预览"]
    G -->|"通过"| H["交付原生可编辑 PPTX"]
    G -->|"拦截"| I["定位缺陷并修正"]
```

---

## 8 种原生页型速查

| 页型 ID | 适用场景 | 核心视觉配方 |
|---|---|---|
| `cover` | 汇报封面 | `light` 浅蓝缎面首屏 / `deep` 深海蓝保护层反白首屏 |
| `agenda` | 目录与议程 | 2–4 章卡片，`light` 用 `01 /` 文字号、`deep` 用实心蓝标 |
| `kpi-cards` | 核心成果总览 | 3–4 枚大数字 KPI 缎面卡 + 下方要点拆解（无边线装饰条） |
| `compare-columns` | 多方案/模式对照 | 2–3 列五段连续纵向浅蓝渐变（无深蓝硬切冠头）+ 缎面子卡 |
| `role-matrix` | 多方职责矩阵 | 白瓷蓝核心 / 浅香槟协同 / 冷珠灰蓝兜底 + 图例 + 跨列虚线 |
| `timeline` | 阶段与路线图 | 3–5 阶段水平连线 + 白边圆形节点徽章 + 阶段详情卡 |
| `summary` | 结论与下一步 | `light` 浅蓝柔和底盘 / `deep` 深海蓝保护层 + 3 项行动卡 |
| `closing-quote` | 情绪收束结尾页 | 5 种构图 + 透明书法主标 + WCAG 自动渐变遮罩 + 双版本交付 |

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
暖金摄影书法结尾金句页，跑完 12 项体检。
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
├── SKILL.md                           # Skill 主入口：3 大模式、8 种页型与铁律
├── DESIGN.md                          # 机读设计契约：蓝白双风格与金句 Token
├── README.md
├── LICENSE                            # MIT 许可
├── references/
│   ├── blue-white-slides.md           # 蓝白双风格页型、五段渐变与三方角色规范
│   ├── restyling-guide.md             # 既有企业 PPT 局部美化与母版保护指南
│   ├── design-system.md               # 结尾金句页 5 种构图、光学对齐与遮罩规范
│   ├── golden-photography.md          # 暖金摄影与多主题视觉意象参考
│   └── prompt-recipes.md              # 负空间背景 + 黑底白字书法生图配方
├── scripts/
│   ├── ooxml_core.py                  # 纯标准库 + Pillow 原生 OOXML 底层内核
│   ├── build_ppt.py                   # 8 页型全能 PPTX 构建器（含双版本输出）
│   ├── restyle_slide.py               # 既有企业 PPT 指定页局部美化（保母版与保留区）
│   ├── audit_ppt.py                   # 自动化体检门禁 + 保留区逐字节校验 + 渲染
│   ├── extract_calligraphy.py         # 书法透明图提取、实心化与安全留白修复
│   ├── build_quote_pptx.py            # 兼容入口（默认 closing-quote）
│   └── audit_quote_pptx.py            # 兼容入口（转发至 audit_ppt.py）
├── assets/
│   ├── kitt-ppt-showcase.pptx         # 4 页蓝白 + 书法收尾融合展示样稿
│   ├── closing-quote-calligraphy.pptx # 3 页书法透明图版结尾样页
│   └── closing-quote-samples.pptx     # 3 页全文本可编辑结尾样页
└── examples/
    ├── full-deck-spec.json            # 覆盖全部 8 种页型的完整示例 Spec
    ├── sample-spec.json               # 结尾金句页示例 Spec
    ├── preview-compare-columns.png    # 浅蓝白五段渐变对照预览图
    ├── preview-role-matrix.png        # 浅蓝白三方职责矩阵预览图
    ├── preview-deep-cover.png         # 深蓝白重点汇报封面预览图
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
