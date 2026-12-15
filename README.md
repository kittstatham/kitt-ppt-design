<div align="center">

# ppt-end-quote-design

**给 AI 用的 PPT 结尾金句页设计 Skill：内置 5 种构图与零依赖 OOXML 工具链，输出书法透明图版与全文本可编辑 PPTX，开箱即用。**

[![Version](https://img.shields.io/badge/version-v2.0.0-1d4ed8?style=flat-square)](./SKILL.md)
[![Runtime](https://img.shields.io/badge/python-%E2%89%A53.9%20%2B%20Pillow-0f2a52?style=flat-square)](./SKILL.md)
[![Dependencies](https://img.shields.io/badge/python--pptx%20dependency-0-059669?style=flat-square)](./scripts/build_quote_pptx.py)
[![License](https://img.shields.io/badge/license-MIT-3b82f6?style=flat-square)](./LICENSE)

</div>

---

直接让 AI 做演示文稿的结尾金句页，经常出现把整页字烧死在背景图里无法编辑、跨设备打开中文字体回退错位、书法透明图边缘发灰断笔或文字压住画面主体的问题。

这个 Skill 的做法很简单：**把 5 种构图规范、生图配方与纯 Python 标准库 + Pillow 的原生 OOXML 工具链收在一起**。无需安装 `python-pptx`，一份配置同时产出「书法透明图版」与「全文本可编辑替代版」，并由 10 项体检门禁与 LibreOffice 渲染兜底。

## 效果预览

双版本同源输出（左侧保留毛笔飞白张力，右侧支持任意改字）：

<table>
  <tr>
    <td width="50%" align="center">
      <img src="examples/preview-calligraphy.png" alt="书法透明图版结尾金句页效果" />
      <br />
      <sub><strong>书法透明图版</strong> · 光学左对齐 + 饱满实心透明 PNG · <a href="./assets/closing-quote-calligraphy.pptx">样页 PPTX</a></sub>
    </td>
    <td width="50%" align="center">
      <img src="examples/preview-editable.png" alt="全文本可编辑替代版结尾金句页效果" />
      <br />
      <sub><strong>全文本可编辑替代版</strong> · 原生双声明中文字体 · <a href="./assets/closing-quote-samples.pptx">样页 PPTX</a></sub>
    </td>
  </tr>
</table>

> 预览图中的金句与配图均为示例素材，只展示版式和效果；实际使用时按你的汇报主题与文案替换即可。

---

## 能解决什么问题

- **告别伪可编辑与跨端翻车**：背景图、渐变遮罩、强调线、书法图与辅助句全部分层独立；每个中文文本框强制同时声明 `<a:ea>` 与 `<a:latin>`，清零默认灰影与不换行溢出。
- **书法抠图饱满不发虚、不切边**：先按内置配方生成纯黑底白字书法图，再经提取脚本自动色阶拉伸、统一着墨色温并补齐安全留白，且按真实墨迹边缘自动光学对齐。
- **开箱即用、零重依赖**：构建器与体检脚本仅用 Python 标准库 + Pillow，不依赖 `python-pptx`；自动压缩 16:9 摄影背景并按 WCAG 对比度按需叠加可编辑定向渐变遮罩。
- **双版本交付 + 10 项体检兜底**：一次同步产出书法版与全文本替代版，自动核验画布、字体、灰影、边距、标点空格、对比度与体积，并支持调用 LibreOffice 出图复核。

---

## 工作流程

```mermaid
flowchart LR
    A["确认主题与金句"] --> B{"选构图与色板"}
    B -->|"背景 + 黑底书法"| C["抠图修复与光学对齐"]
    B -->|"纯文本模式"| D["编写 JSON Spec"]
    C --> D
    D --> E["原生 OOXML 双版构建"]
    E --> F["10 项体检 + 渲染预览"]
    F -->|"通过"| G["交付双版 PPTX"]
    F -->|"拦截"| H["打印缺陷并修正"]
```

---

## 5 种构图怎么选

| 构图 ID | 适用文案长度 | 画面分配 | 典型场景 |
|---|---|---|---|
| `left-stack` | 4–6 字单行金句 | 左文右景（左 45% 暗部） | 协作、致谢、共同目标 |
| `right-stack` | 4–6 字单行金句 | 右文左景（右 45% 暗部） | 坚持、成长、长期主义 |
| `left-tall` | 6–12 字双行金句 | 左双行大字 + 右侧纵深 | 方向、愿景、年度展望 |
| `hybrid-inline` | 2–3 字书法词 + 续句 | 书法关键词与黑体续句同行混排 | 科技发布、AI Workshop |
| `bottom-band` | 居中或左对齐收束句 | 底部暗部渐变托底 + 广角主景 | 建筑、城市夜景、团队合照 |

未明确指定构图与风格时，默认采用 16:9 画幅、暖金自然光（`golden-photo`）与 `left-stack` 构图，并同步输出双版本 `.pptx`。

---

## 安装与使用

无需手动敲命令，直接复制下面任意一段发给 AI 即可（支持 Antigravity / Claude Code / Codex，本机需有 Python 3 + Pillow）：

**首次安装并生成**

```text
请帮我安装 Skill：
https://github.com/kittstatham/ppt-end-quote-design
装好后用它帮我做一页 AI 实战分享的
结尾金句页，主句「善用 AI，让想法真正发生」，
暖金摄影风，交付双版本可编辑 PPTX。
```

**日常使用：按汇报主题定制结尾页**

```text
用 ppt-end-quote-design 帮我做一页
年度复盘的 PPT 结尾金句页，
金句是「心有所向，行而不辍」，
辅助句「向着更远的光，继续出发」，
深蓝品牌基调，给我书法版和文本替代版。
```

**日常使用：替换已有背景图并自动压暗保可读**

```text
用 ppt-end-quote-design 把我提供的
这张团队合照做成 16:9 结尾致谢页，
用 bottom-band 沉底构图，
背景偏亮时自动加可编辑渐变遮罩，
跑完 10 项体检并出预览图给我确认。
```

---

## 目录结构

```text
ppt-end-quote-design/
├── SKILL.md                           # Skill 主入口：工作流、硬规则与体检门禁
├── DESIGN.md                          # 机读设计契约：色板、字阶、构图与底线
├── README.md
├── LICENSE                            # MIT 许可
├── references/
│   ├── design-system.md               # 5 种构图、字体栈、光学对齐与遮罩规范
│   ├── golden-photography.md          # 暖金摄影与多主题意象参考
│   └── prompt-recipes.md              # 负空间背景 + 黑底白字书法生图配方
├── scripts/
│   ├── extract_calligraphy.py         # 书法透明图提取、色阶实心化与留白修复
│   ├── build_quote_pptx.py            # 纯标准库 + Pillow 原生 OOXML 双版构建器
│   └── audit_quote_pptx.py            # 10 项自动化体检门禁 + LibreOffice 渲染
├── assets/
│   ├── closing-quote-calligraphy.pptx # 3 页书法透明图版样页
│   └── closing-quote-samples.pptx     # 3 页全文本可编辑替代版样页
└── examples/
    ├── sample-spec.json               # 覆盖 4 种构图的示例 Spec
    ├── preview-calligraphy.png        # 书法版渲染预览图
    └── preview-editable.png           # 全文本可编辑版渲染预览图
```

---

## 什么时候不用它

- 需要排版普通数据图表页、多栏对比表、业务架构图或密排正文页。
- 需要一次性生成包含封面、目录、过渡页与数十页内页的整套演示稿。
- 只需要纯文字金句文案或 Markdown 大纲，不需要视觉排版与 `.pptx` 交付。

---

## 开源授权

本项目基于 [MIT License](./LICENSE) 开源，可自由使用、修改与商用，保留版权声明即可。
