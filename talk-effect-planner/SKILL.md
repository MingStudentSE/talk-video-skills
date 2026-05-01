---
name: talk-effect-planner
description: 从横屏知识类口播脚本中的自然语言特效标记生成可审核、可执行的 effects_plan。用于脚本里已经写好“转场特效、知识概念特效、步骤特效、重点强调特效、关注三连/互动特效”，并需要根据剪后字幕时间轴对齐全屏特效开始、结束和逐项出现时间的场景。
---

# Talk Effect Planner

把“脚本里人工写好的特效意图”编译成 `effects_plan.md`。本 skill 不判断哪里该加特效，不渲染视频，只做三件事：

1. 解析脚本 Markdown 中含 `特效` 的标记。
2. 用同一表格行右栏口播文本或后续第一句口播匹配剪后字幕时间。
3. 输出可人工审核的 `effects_plan.md` 和机器读取的 `effects_plan.json`。

## 输入

- 脚本 Markdown：例如 `Claude Code 国内安装与接模——B站视频脚本.md`
- 剪后字幕 JSON：优先使用 `字幕/subtitles_with_time.json`，也兼容 `subtitles_words.json`

字幕必须来自剪后视频，不使用原片字幕做规划。

## 支持的自然语言标记

第一版只稳定支持 5 类：

| 标记 | type | 模板池 |
|---|---|---|
| `转场特效：xxx` | `transition` | `section_transition` |
| `知识概念特效：xxx` | `concept` | `concept_card` |
| `步骤特效：xxx` | `steps` | `step_reveal` |
| `重点强调特效：xxx` | `emphasis` | `highlight_callout` |
| `关注三连` / `互动特效` | `cta` | `subscribe_cta` |

未知特效不乱猜，标记为 `needs_review`。

## 解析规则

- Markdown 表格左栏含 `特效` 才进入特效清单。
- 表格右栏作为 `anchor_text`，用于匹配剪后字幕时间。
- 独立一行 `🎬【转场特效：xxx】` 绑定到后续第一条非空口播文本。
- 普通录屏提示、画面提示不进入特效清单。
- `步骤特效` 和 `知识概念特效` 中出现“第一步/第二步/第三步/第一项/第二项/第三项”等词时，尽量生成 `sync_items`。

## 使用

```bash
python3 .codex/skills/talk-effect-planner/scripts/plan_effects.py \
  --script "20260430-Claude Code安装/Claude Code 国内安装与接模——B站视频脚本.md" \
  --subtitles "output/.../字幕/subtitles_with_time.json" \
  --out "output/.../特效/effects_plan.md"
```

输出：

- `effects_plan.md`：给人审核
- `effects_plan.json`：给 renderer 执行

审核时重点看：

- `status` 是否为 `ready`
- `start/end` 是否对齐口播
- `sync_items` 是否在正确词出现时弹出
- `template_pool` 是否符合预期
