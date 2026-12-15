---
name: ppt-end-quote-design
description: >-
  根据演示主题、核心金句和品牌要求设计并确定性构建 16:9 PPT 结尾金句页（.pptx），融合暖金/深蓝摄影场景、透明书法主标题、可编辑渐变遮罩与双版本交付（书法透明图版 + 全文本可编辑替代版）。内置纯 Python 标准库 + Pillow 零第三方依赖工具链（书法抠图修复、原生 OOXML 构建器、10 项自动体检与 LibreOffice 渲染预览）。
  触发场景：制作 PPT 结尾页、金句收尾页、封底致谢页、发布会/年会/复盘/Workshop 情绪收束页、带书法大字的宽屏摄影结尾页。
  不触发场景：普通数据图表页、多页正文内容排版、纯文字大纲或整套演示稿的常规目录/内页制作。
metadata:
  version: "2.0.0"
---

# PPT 结尾金句页设计 · v2.0

以用户的汇报主题、真实金句、品牌规范与交付格式为核心，交付**情绪克制、画面有纵深、文字高可读、跨设备零翻车**的 16:9 演示结尾金句页。本技能内置零第三方依赖（仅 Python 3 标准库 + Pillow）的确定性工程流水线，杜绝手工拼装 PPTX 常见的字体缺失、主题灰影、抠图发虚与文本框溢出问题。

> **运行前提与调用约定**：
> - 环境仅需 **Python 3 + Pillow**（无需安装 `python-pptx` 或 `numpy`）；若需命令行自动渲染实图，需本机存在 `soffice` / `libreoffice`。
> - **始终在用户当前工作目录执行命令**，通过本技能目录下的 `scripts/*.py` 绝对路径调用，不把交付产物写进技能目录。

---

## 选型与渐进披露导航

| 需求环节 | 必读文档 / 资产 | 用途说明 |
|---|---|---|
| 设计契约与机读 Token | [DESIGN.md](./DESIGN.md) | 4 套色板预设、5 种构图、字阶、安全边距与对比度底线 |
| 版式、字体与遮罩细则 | [references/design-system.md](./references/design-system.md) | 构图选型矩阵、跨平台中文字体栈、光学对齐与双版本说明 |
| 摄影意象与视觉方向 | [references/golden-photography.md](./references/golden-photography.md) | 暖金自然光、深海蓝金、水墨极简等场景与情绪映射 |
| 背景与书法生图配方 | [references/prompt-recipes.md](./references/prompt-recipes.md) | 负空间摄影背景 Prompt + 纯黑底白字书法图两步法模板 |
| 示例 JSON Spec | [examples/sample-spec.json](./examples/sample-spec.json) | 覆盖常见构图的输入契约参考 |
| 内置参考样页 | [assets/closing-quote-calligraphy.pptx](./assets/closing-quote-calligraphy.pptx) / [closing-quote-samples.pptx](./assets/closing-quote-samples.pptx) | 通过 10 项体检的书法版 & 全文本替代版参考 |

---

## 标准工作流（5 步闭环）

### 第 1 步：确认需求与文案（最少打扰）
1. 提取或确认 5 个槽位：**演讲主题与受众、主标题金句、辅助句、品牌色/视觉风格、页数与交付格式**。
2. 缺失且不阻塞时采用合理默认：16:9 画幅、1 页、暖金摄影方向（`golden-photo`）、双版本 `.pptx` 交付（书法图版 + 全文本替代版）。
3. **文案铁律**：用户提供的金句逐字保留，严禁擅自增删或改写；中英文与全角标点之间不得插入多余空格（例如应写 `AI，让想法真正发生` 而非 `AI ，让想法真正发生`）。

### 第 2 步：构图与主题选型
按文案长度与情绪从 5 种标准构图中择一（详见 [references/design-system.md](./references/design-system.md)）：
- `left-stack`（左文右景）：4–6 字单行金句 + 右侧群体/山脊/主视觉。
- `right-stack`（右文左景）：4–6 字单行金句 + 左侧人物/雪山/远景。
- `left-tall`（左侧双行长金句）：6–12 字双行金句 + 右侧灯塔/海面/纵深光。
- `hybrid-inline`（书法关键词 + 黑体续句混排）：2–3 字书法大词 + 同行黑体续句 + 下方辅助句。
- `bottom-band`（沉底压景）：大场景建筑/广角风光/合照，底部柔和暗部渐变托底。

### 第 3 步：准备背景图与书法透明图
1. **背景图**：按 [references/prompt-recipes.md](./references/prompt-recipes.md) 要求，优先使用用户自有/获授权素材或调用当前环境可用的图像生成工具生成 16:9 摄影背景；**务必在文字侧预留 40%–48% 干净暗部负空间，禁止生成任何文字或水印**。
2. **书法主标题图（推荐两步法，勿直接让生图模型输出透明 PNG）**：
   - 先生成**纯黑底（`#000000`）纯白字（`#FFFFFF`）**高对比毛笔书法图，逐字目视核验无错字、无缺笔、无多余印章杂点。
   - 再调用 `scripts/extract_calligraphy.py` 自动完成底噪清理、色阶实心拉伸（确保核心笔画 `alpha=255` 饱满不发虚）、统一着墨色温（默认暖白 `#F7F4ED`）与四周安全留白（杜绝贴边断笔）：

```bash
python3 "$SKILL_DIR/scripts/extract_calligraphy.py" \
  ./raw-calligraphy.png ./clean-calligraphy.png \
  --mode auto --tint "#F7F4ED"
```

### 第 4 步：确定性构建双版本 PPTX
编写 JSON Spec 后调用 `scripts/build_quote_pptx.py`，一次同步产出**书法透明图版**与**全文本可编辑替代版**：

```bash
python3 "$SKILL_DIR/scripts/build_quote_pptx.py" \
  ./quote-spec.json ./closing-calligraphy.pptx \
  --emit-both ./closing-editable.pptx
```

构建器自动强制执行全部 OOXML 与视觉硬规则：
- 标准 16:9 画布（`12192000 × 6858000` EMU），无 `screen4x3` 残留。
- 所有文本同时声明 `<a:latin>` + `<a:ea>` + `<a:cs>` 字体，且启用 `wrap="square"` 防溢出。
- 零主题灰影（不写非零 `effectRef`）。
- 书法图基于真实墨迹 `alpha.getbbox()` 与强调线、辅助句执行**光学对齐**。
- 自动将背景图 Cover 裁切并优化为 1920×1080 高质量 JPEG；实测文字区 WCAG 对比度不足时，自动插入可编辑原生定向渐变遮罩（`<a:gradFill>`）。

### 第 5 步：10 项体检门禁与目视渲染验收
交付前必须运行 `scripts/audit_quote_pptx.py`（通过全部 10 项体检，`error_count == 0`），并在有 `soffice` 时渲染 PNG 逐页目视复核：

```bash
python3 "$SKILL_DIR/scripts/audit_quote_pptx.py" \
  ./closing-calligraphy.pptx \
  --spec ./quote-spec.json \
  --render ./preview_pngs
```

交付时清晰说明：
1. 书法版（可移动/缩放/替换，字形不可直接改）与文本替代版（可直接改字）的文件路径及差异；
2. 已完成的验证层级（10 项 OOXML/对比度结构体检、LibreOffice 渲染实图核验，以及是否经过目标软件如 PowerPoint/Keynote 实测）；如跨平台打开，提醒检查目标设备字体匹配情况。

---

## 核心铁律（不可违背）

1. **严禁伪可编辑与盗用参考图**：不得将整页文字烧录进背景大图冒充可编辑 PPT；不得直接裁用带水印或带字的参考图。
2. **严禁漏写 `<a:ea>` 与 `wrap="none"`**：所有中文文本块必须完整声明东亚字体并允许安全换行。
3. **严禁发虚/断笔书法图**：书法透明图核心实心比例须 ≥ 25%（推荐 ≥ 80%），四周 1px 边界 `border_hits` 必须为 `0`，不得在 PPTX XML 中用 `a:srcRect` 打裁切补丁。
4. **对比度底线**：文字区实测（含渐变遮罩合成后）大标题 ≥ 3.0:1、辅助句 ≥ 4.5:1；若背景过亮，必须通过可编辑渐变遮罩压暗而非降低文字辨识度。
5. **不覆盖模板**：`assets/` 中样页仅供对照或复制参考，禁止直接覆盖原模板文件。
