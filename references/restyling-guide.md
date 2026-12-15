# 既有企业 PPT 局部美化与母版保护指南

对用户已有的企业 `.pptx` 做二次美化或单页重设计时，严格遵循「**保母版、守边界、清残留、双闭环**」原则。

## 1. 保母版与画布尺寸
- 直接基于原 `.pptx` 压缩包或文档对象加载修改，**完整保留原画布尺寸**（标准 `13.333" × 7.5"` 或企业宽幅 `20" × 11.25"`）、企业母版底纹、主题配置与原生动态页码占位符（`Slide Number Placeholder`）。
- 绝不另起空白模板导致该页在整套企业汇报中格格不入。

## 2. 守边界（原包局部替换与保留区逐字节校验）
- 当用户要求“只改某模块以下，上方标题/导语/页码不动”时，直接使用 `scripts/restyle_slide.py` 加载原 `.pptx`，在指定页内原样保留命名形状，仅替换其余内容区：

```bash
python3 "$SKILL_DIR/scripts/restyle_slide.py" \
  ./original.pptx ./module-spec.json ./restyled.pptx \
  --slide 3 \
  --preserve-names "Title 1,Subtitle 2,Slide Number Placeholder 3"
```

- 完成后运行 `scripts/audit_ppt.py` 附带保留区逐字节校验（`--preserve-from` 与 `--preserve-names` 必须成对传入，任何未命中原稿的名称都会直接触发拦截）：

```bash
python3 "$SKILL_DIR/scripts/audit_ppt.py" \
  ./restyled.pptx \
  --preserve-from ./original.pptx \
  --preserve-names "Title 1,Subtitle 2,Slide Number Placeholder 3" \
  --render ./preview_pngs
```

脚本会直接比对原文件与交付文件中指定形状的完整 XML，并同步核验画布尺寸（精确 EMU）、母版与主题 XML 未被破坏。

## 3. 清残留与 OOXML 避坑
1. **删除画布外残留**：清理负坐标或飘出画布边界的隐形孤立锚点与空框（由 `no-offcanvas-residue` 自动拦截）。
2. **清除默认灰影**：将所有新建/修改形状的 `<p:style><a:effectRef>` 置为 `idx="0"`；无阴影写 `<a:effectLst/>`，有阴影只用 `#1D6EF5` 蓝色 `<a:outerShdw>`（由 `no-theme-shadow` 与 `blue-shadow-hygiene` 自动拦截）。
3. **严守 `<p:spPr>` 顺序**：按 `a:xfrm → a:prstGeom → fill → a:ln → a:effectLst` 排布子节点，避免 PowerPoint 打开弹出“修复内容”警告。
4. **规范中文排版与脚注**：清理多余空格与异常标点间距；多条脚注用独立标签框 + 编号正文框左对齐，并与右下角页码保持清晰间距。
5. **修复贴边与断字**：为窄高卡片留足上下内边距，关键数值与单位（如 `超 4100 万`、`≥ 75%`）避免被跨行拆裂。
