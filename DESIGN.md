# DESIGN.md — Kitt PPT Design 统一设计契约 (v3.5.0)

## 1. Design Identity
- **Name**: `kitt-ppt-design`
- **Canvas**: 16:9 Widescreen (`13.333 × 7.500 in` / `12192000 × 6858000 EMU`, 亦兼容企业宽屏 `20 × 11.25 in`)
- **Architecture**: 一套契约统筹「**蓝白双风格汇报（Light / Deep）**」与「**大场景摄影书法结尾金句页**」，零第三方 `python-pptx` 依赖，全部输出原生可编辑 OOXML。

## 2. Blue-White Presentation Tokens (Aligned with `blue-white-design` v3.4)

```yaml
colors:
  primary: "#1D6EF5"          # 强调线、节点、蓝色柔影基色（不做浅底小字）
  ink: "#0F2A52"              # 墨蓝主标题与正文（替代纯黑）
  muted: "#3B5B8F"            # 次级说明、脚注、页码
  link: "#1554B0"             # 浅蓝底标签、KPI 数值、子卡主标题（WCAG >= 4.5:1）
  sky-sub: "#1E447A"          # 浅天蓝渐变顶区条件说明（WCAG >= 5.5:1）
  surface: "#FFFFFF"
  tint: "#E8F1FF"
  line: "#DBE7F7"
  border-soft: "#CFE0F7"
  border-accent: "#A5C7FA"
  dash-line: "#B8D3FA"
  deep-hero-start: "#0B3EA8"
  deep-hero-mid: "#1D6EF5"
  deep-hero-end: "#4F9CFF"
  deep-scrim: "rgba(15, 42, 82, 0.52)"
  light-page-edge: "#EEF4FD"
  light-page-mid: "#F7FAFD"
  light-hero-start: "#DEEDFF"
  light-column-sky-a: "#A8CCFF"
  light-column-sky-b: "#9EC6FF"
  role-core-end: "#ECF4FF"
  role-partner-end: "#FFEFD6"
  role-partner-ink: "#895B11"
  role-support-end: "#E2E8F2"
  success: "#146A45"
  success-bg: "#E6F7EE"
  warning: "#895B11"
  warning-bg: "#FFF3E0"
  danger: "#B42335"
  danger-bg: "#FFECEC"
  data-neg: "#C8434E"         # 瀑布图减项柱色（克制珊瑚红，WCAG 达标）
```

- **三段式缎面白瓷卡片**：`165°` 线性渐变 `0% #FFFFFF → 60% #FAFCFF → 100% #EEF5FF` + `1.05–1.15pt #CFE0F7` 描边 + `#1D6EF5` 蓝色柔影（`alpha 7%–12%`, `blur 10–16pt`, `dist 2.5–4pt`）。默认不加左侧/顶部粗装饰色条。
- **五段连续纵向渐变重点列**：列 A `0% #A8CCFF → 15% #C7DFFF → 28% #E1EEFF → 66% #ECF4FF → 100% #E2EEFF`；列 B `0% #9EC6FF → 15% #C0DBFF → 28% #DEECFF → 66% #EAF3FF → 100% #DFECFF`；`1.25pt #A7C8FA` 描边。

## 3. Closing-Quote Theme Presets

| Preset | `title_color` | `subtitle_color` | `accent_color` | `scrim_color` | 适用场景 |
|---|---|---|---|---|---|
| `golden-photo` (默认) | `#F7F4ED` | `#EFECE4` | `#F4C486` | `#091322` | 暖金日出、突破、新征程、Workshop |
| `deep-blue` | `#F5F8FF` | `#DCE8FA` | `#60A5FA` | `#071A42` | 科技发布、架构演进、企业蓝调 |
| `ink-minimal` | `#F5F5F0` | `#E2E8F0` | `#D97706` | `#0F172A` | 极简暗调、人文与管理金句 |
| `ink-light` | `#0F172A` | `#334155` | `#B45309` | `#F8FAFC` | 留白浅色摄影、宣纸水墨品牌 |

## 4. Slide Types & Geometry (25 Native Types)

| Type ID | 模式 | 核心用途 |
|---|---|---|
| `cover` | `photo` / `light` / `deep` | 封面页（冷蓝大场景实景摄影首屏 / 浅蓝白缎面 / 深蓝白瑞士栅格） |
| `apple-section-divider` | `light` | 苹果极简大字章节过渡页（110pt `#1D6EF5` 编号 + ≥60% 负空间） |
| `apple-bar-chart` | `light` | 苹果开放式水平对比柱状图（严格数学比例、零网格线、单皇家蓝焦柱） |
| `apple-bento-6` | `light` | 真六格纯浅蓝白 Bento 全景墙（30/40/30 + 严格比例竖向趋势柱） |
| `apple-feature-open` | `light` | 苹果开放式三列能力页（44pt 量化指标在上 + 零多余边框 + ≥45% 留白） |
| `apple-spec-compare` | `light` | 苹果关键规格对照页（左 35% 结论 + 右 65% 同维度规格 + 仅推荐列浅蓝渐变） |
| `apple-stage-roadmap` | `light` | 非对称 30/40/30 阶段叙事路线图（仅当前阶段 40% 皇家蓝反白高亮） |
| `waterfall` | `light` | 增长桥/利润桥瀑布图（累计和严格校验 + 阶梯连线 + 皇家蓝期末柱） |
| `funnel` | `light` | 转化漏斗页（严格比例居中漏斗条 + 独立对齐数值/转化率列 + 可选洞察卡） |
| `bullet` | `light` | 目标达成子弹图（定性区间带 + 实际条 + 墨蓝目标基准竖线 + 达成率） |
| `stacked-bar` | `light` | 100% 结构占比堆叠横条（2–4 段同色系蓝阶，严格校验加总 100%） |
| `quadrant` | `light` | 2×2 业务战略四象限矩阵（十字中轴 + 焦点象限深蓝策略标签高亮） |
| `bento-grid` | `light` | 浅蓝白 Apple Bento 非对称数据总览（白瓷卡 + 数学比例进度条 + 皇家蓝焦点卡） |
| `compare-columns` | `light` | 2–3 列同级重点列五段连续渐变对照 + 缎面子卡 |
| `role-matrix` | `light` | 三方角色职责矩阵 + 图例 + 跨列浅蓝虚线扫读 |
| `contrast-split` | `light` | 浅蓝白前后强对比页（灰蓝旧态 vs 天蓝渐变新态 + 居中 `→` 徽章） |
| `agenda` | `light` / `deep` | 2–4 章目录议程（`01 /` 文字编号或深蓝实心编号块） |
| `kpi-cards` | `light` / `deep` | 3–4 枚大数字 KPI 卡 + 下方要点拆解卡 |
| `timeline` | `light` / `deep` | 3–5 阶段横向路线图 + 白边圆形节点徽章 |
| `summary` | `light` / `deep` | 行动收尾页（浅蓝底盘 / 深海蓝保护层 + 3 项下一步） |
| `statement` | `light` / `deep` | 无卡片核心观点宣言页（40pt 大字 + 单段富文本关键词高亮） |
| `hero-metric` | `light` / `deep` | 无卡片超大数字页（88–108pt 富文本主数值 + 单位 + 45% 留白） |
| `metric-ledger` | `light` | 无卡片纵向指标账单（3–6 行细线秩序 + 右对齐数值 + 状态胶囊） |
| `split-statement` | `light` | 瑞士 16 列网格左右观点分屏（左主宣言 + 垂直细线 + 右 2–4 条论点） |
| `closing-quote` | 5 种构图 | 大场景暖金摄影 + 透明书法主标题 + 自适应渐变遮罩 |

## 5. Hard Engineering Gate (Enforced by `scripts/audit_ppt.py`)
1. 标准 16:9 比例，无 `type="screen4x3"` 残留；标准 OOXML 关系 URI 与命名空间校验。
2. 所有中文 run（含 `xml_rich_textbox` 单段多样式富文本）均声明 `<a:ea>` + `<a:latin>` + `<a:cs>`；严禁 `wrap="none"`。
3. 零非零 `effectRef` 默认灰影；所有 `<a:outerShdw>` 必须为蓝色系（严禁灰黑影）。
4. 零画布外负坐标残留元素；所有内容在安全边距内；圆角按 `min(0.5, r / min(w, h))` 等比换算。
5. 书法图实心率 ≥ 25% 且四边 `border_hits == 0`；文字区 WCAG 对比度达标；单页平均体积 ≤ 1.2 MB。
6. 全业务字段精确文本匹配（覆盖 12 种页型）+ `pptx_sha256` / `spec_sha256` 报告指纹绑定 + 多页 Contact Sheet（`--contact-sheet`）。
7. 局部美化模式支持 `--preserve-from` 对保留区 XML 逐字节一致性核验。
