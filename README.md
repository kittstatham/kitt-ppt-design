# PPT 结尾金句页设计 Skill

一个面向演示文稿结尾页的设计 skill。输入主题、金句或品牌要求，生成以摄影场景、书法关键词和简洁文案为核心的 PPT 结尾页。

![AI 工具推广结尾页示例](examples/ai-workshop-closing.png)

## 能做什么

- 围绕主题选择画面意象、配色、文字层级与版式，让结尾页有明确的收束感。
- 优先探索暖金自然光、深色暗部与大场景纵深，也可根据品牌要求调整风格。
- 使用独立的透明书法字图片和可编辑辅助文案，并提供文字可编辑的替代方案。
- 提供三页示例 PPT、视觉设计规范和暖金摄影方向，方便参考与复用。

## 使用

在支持 `SKILL.md` 格式的 Agent 中，将本仓库作为 `ppt-end-quote-design` 技能目录使用。例如在 Codex 中，可将仓库克隆到 `~/.codex/skills/ppt-end-quote-design`：

```bash
git clone https://github.com/kittstatham/ppt-end-quote-design.git ~/.codex/skills/ppt-end-quote-design
```

然后提出任务，例如：

> 用 ppt-end-quote-design 制作一页 AI 工具推广 Workshop 的结尾金句页，暖金摄影风格，交付可编辑 PPT。

建议提供演讲主题、受众、已有金句、品牌色、画幅和交付格式。未指定画幅时，技能默认按 16:9 处理。

WorkBuddy 的技能目录和文件结构与本技能相近，但尚未完成 WorkBuddy 端的实际调用与生成验证。不同环境的图片生成、PPT 制作和渲染能力可能不同。

## 文件说明

- `SKILL.md`：触发范围与制作、验收流程。
- `references/design-system.md`：版式、文字、配色与验收建议。
- `references/golden-photography.md`：暖金摄影意象与构图方法。
- `assets/closing-quote-calligraphy.pptx`：三页书法图片版示例。
- `assets/closing-quote-samples.pptx`：三页文字可编辑版示例。
- `examples/`：生成效果预览。

## 使用边界

书法图片可移动、缩放和替换，字形不能直接编辑；文本替代版便于改字。更换设备后请检查字体替换、换行和页面效果。示例和预览是生成内容；实际项目应确认所用素材和字体的使用权限，并按目标演示软件进行最终验收。
