# 生图与书法制作 Prompt 配方

适配本机任意图像生成工具（`image-generator` / `gemini-api-cli` / `dreamina-canvas-cli` 等）。核心原则：**背景图保负空间、书法图用黑底白字再程序抠图**，不要指望生图模型一次输出完美透明 PNG 或无错字图文混排。

---

## 1. 16:9 摄影背景图 Prompt 模板

### 模板 A：左文右景（适配 `left-stack` / `left-tall` / `hybrid-inline`）
```text
Wide-angle 16:9 cinematic real-life photography, [SCENE: e.g., a lone hiker standing on a rocky mountain ridge looking toward golden sunrise over a sea of clouds].
Composition: Place the main subject and bright warm golden sunlight strictly on the RIGHT 40% of the frame. Keep the LEFT 48% of the frame as clean, uncluttered, dark deep navy-blue shadow/sky negative space suitable for white text overlay.
Lighting & Color: Natural golden-hour rim lighting, rich dark blue-grey shadows, realistic atmospheric depth, shot on 35mm full-frame camera, crisp natural grain, no artificial blue color wash.
Strict constraints: ZERO text, ZERO letters, ZERO calligraphy, ZERO logos, ZERO watermarks, ZERO borders.
```

### 模板 B：右文左景（适配 `right-stack`）
```text
Wide-angle 16:9 cinematic real-life photography, [SCENE: e.g., a mountaineer walking up a snowy ridge toward a golden sunlit summit].
Composition: Place the main subject and bright highlights strictly on the LEFT 42% of the frame. Keep the RIGHT 48% of the frame as clean, uncluttered, dark deep blue-slate shadow negative space suitable for white text overlay.
Lighting & Color: Crisp golden sunrise light contrasting with cool deep shadows, natural depth of field, authentic documentary photography look.
Strict constraints: ZERO text, ZERO letters, ZERO logos, ZERO watermarks.
```

### 模板 C：沉底压景（适配 `bottom-band`）
```text
Wide-angle 16:9 cinematic photography, [SCENE: e.g., twilight architectural skyline with warm golden reflections on calm water].
Composition: Main horizon and warm light focal point in the upper-middle 55% of the frame; keep the BOTTOM 35% dark, calm, low-detail shadow water/foreground suitable for centered white typography.
Strict constraints: ZERO text, ZERO logos, ZERO watermarks.
```

---

## 2. 纯黑底白字书法图 Prompt 模板（配合 `extract_calligraphy.py`）

> **为什么不直接生成透明背景？** 大多数图像生成模型生成“透明背景”时会画出棋盘格假透明、灰边脏雾或半透明发虚笔画。改为生成**纯黑底纯白字**，再用 `scripts/extract_calligraphy.py` 精确提取，可得实心率 >90%、零灰边、零贴边断笔的专业级 RGBA 透明 PNG。

### 单行 2–6 字书法模板
```text
Chinese brush calligraphy of the exact characters 「[你的汉字，例如：善用 或 同行致远]」 written in a single horizontal line.
Style: Expressive modern semi-cursive Chinese calligraphy (行楷/行书), confident dynamic brushwork, authentic dry-brush flying-white (飞白) texture, clear legibility with every stroke structurally accurate.
Color & Background: Pure crisp white ink (#FFFFFF) centered on a completely flat, solid pure black background (#000000). Generous pure black margin (at least 15%) around all four sides so no brush stroke touches the edge.
Strict constraints: ONLY the exact specified Chinese characters. NO red seal/stamp, NO English letters, NO extra small text, NO paper texture, NO grey gradient background, NO frame or border.
```

### 双行 6–12 字书法模板（适配 `left-tall`）
```text
Chinese brush calligraphy of the exact two-line quote:
Line 1: 「[第一行，例如：心有所向]」
Line 2: 「[第二行，例如：行而不辍]」
Left-aligned horizontal layout, balanced vertical rhythm between the two lines.
Style: Expressive modern semi-cursive Chinese calligraphy (行楷), bold ink strokes with natural flying-white texture, highly legible and accurate character forms.
Color & Background: Pure white ink (#FFFFFF) on completely solid pure black background (#000000), generous 15% black margin on all sides.
Strict constraints: ONLY these exact characters. NO red seal, NO extra decoration, NO paper grain, NO watermark.
```

---

## 3. 生成后处理与逐字核验

1. **逐字肉眼复核**：检查生成的黑底白字图是否有错字、少笔、多笔、粘连或多余红印；若有缺陷，直接重生，不要带病入稿。
2. **一键提取透明 PNG**：
```bash
python3 "$SKILL_DIR/scripts/extract_calligraphy.py" \
  ./raw-calligraphy.png ./calligraphy.png \
  --mode dark-bg --tint "#F7F4ED"
```
3. 核对输出的 JSON：`solid_stroke_ratio` 应 `>= 0.70` 且 `border_hits == 0`。
