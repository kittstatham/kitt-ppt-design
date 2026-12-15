# DESIGN.md — PPT 结尾金句页设计契约 (v2.0)

## 1. Design Identity
- **Name**: `ppt-end-quote-design`
- **Canvas**: 16:9 Widescreen (`13.333 × 7.500 in` / `12192000 × 6858000 EMU`, `1920 × 1080 px` reference)
- **Visual Principle**: 大场景真实摄影纵深 + 清晰暗部负空间 + 高辨识度书法主视觉 + 克制紧凑的辅助收束句。拒绝满屏贴字、拒绝生硬半透明色块、拒绝封面化栏目标签堆叠。

## 2. Theme Presets (Color Tokens)

| Preset | `title_color` | `subtitle_color` | `accent_color` | `scrim_color` | 适用场景 |
|---|---|---|---|---|---|
| `golden-photo` (默认) | `#F7F4ED` | `#EFECE4` | `#F4C486` | `#091322` | 暖金日出、突破、新征程、年度汇报、Workshop |
| `deep-blue` | `#F5F8FF` | `#DCE8FA` | `#60A5FA` | `#071A42` | 科技发布、架构演进、稳健协同、企业蓝调 |
| `ink-minimal` | `#F5F5F0` | `#E2E8F0` | `#D97706` | `#0F172A` | 极简暗调、人文思考、哲学/管理金句 |
| `ink-light` | `#0F172A` | `#334155` | `#B45309` | `#F8FAFC` | 留白浅色摄影、水墨宣纸、极简亮调品牌 |

> 用户提供明确品牌色时，通过 Spec 的 `title_color` / `subtitle_color` / `accent_color` / `scrim_color` 字段直接覆写。

## 3. Typography & Optical Hierarchy

| 层级 | 字号建议 | 字重 | 行距 | 字体栈（必须同时声明 `<a:ea>` + `<a:latin>`） |
|---|---|---|---|---|
| 书法主标题（透明图） | 等效 64–96 pt 视觉高度 | 手写毛笔 | — | 统一着墨色温（如 `#F7F4ED`），实心率 ≥ 80%，零贴边 |
| 文本主标题（替代版） | 56–72 pt（双行长句 52–58 pt） | Bold | `1.16×` | macOS: `Hiragino Sans GB`；Windows: `Microsoft YaHei`；开源: `Noto Sans SC` |
| 混排续句（`hybrid-inline`） | 30–34 pt | Regular | `1.20×` | 与辅助句同字体、与书法主标题同色温 |
| 辅助收束句 | 20–24 pt（最多 1–2 行） | Regular | `1.35×` | 无衬线易读黑体（禁止过细装饰小字） |

## 4. Layout System (5 Standard Compositions)

| Layout ID | 文本安全区 | 视觉主体区 | 渐变遮罩方向 | 最佳文案长度 |
|---|---|---|---|---|
| `left-stack` | 左侧 `x=0.85"`, `w=5.80"` | 右侧 45% | 左→右 (`0°`) | 4–6 字单行金句 |
| `right-stack` | 右侧 `x=6.95"`, `w=5.55"` | 左侧 45% | 右→左 (`180°`) | 4–6 字单行金句 |
| `left-tall` | 左侧 `x=0.85"`, `h=2.75"` | 右侧 45% | 左→右 (`0°`) | 6–12 字双行金句 |
| `hybrid-inline` | 左中段（书法关键词 + 同行续句） | 右侧 35%–40% | 左→右 (`0°`) | 2–3 字书法词 + 6–12 字续句 |
| `bottom-band` | 底部横幅 `y=4.45"–6.75"` | 中上部 60% | 下→上 (`270°`) | 广角风光/建筑/大合照收尾 |

## 5. Hard Engineering Constraints (Enforced by `audit_quote_pptx.py`)
1. **Safe Margins**: 左右边距 ≥ `6%`（`0.80"`，光学对齐最小容差 `0.74"`），上下边距 ≥ `8%`（`0.60"`）。
2. **WCAG Contrast**: 文本区域与背景（含渐变遮罩合成）平均对比度大标题 ≥ `3.0:1`，辅助句 ≥ `4.5:1`；`scrim: "auto"` 在平均对比度 `< 4.8` 或 10 分位最亮区 `< 3.6` 时自动生效。
3. **Clean OOXML**: 严禁 `type="screen4x3"`、严禁非零 `effectRef` 灰影、严禁 `wrap="none"`、严禁缺失 `<a:ea>`、严禁书法图 `a:srcRect` 补丁裁切。
4. **Asset Weight**: 摄影背景统一转为 1920×1080 高质量 JPEG（Q=90），单页平均体积 ≤ `1.2 MB`（推荐 `0.25–0.5 MB`）。
