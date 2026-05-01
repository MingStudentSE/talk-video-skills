---
name: talk-overlay-renderer
description: 根据 talk-effect-planner 生成的 effects_plan.json 渲染覆盖整条口播视频时间线的单个 Remotion effect track。用于横屏 16:9 知识类口播视频包装：无特效时透明通过，有特效时全屏不透明直接覆盖口播画面，支持全屏转场、全屏概念讲解、步骤逐项出现、重点强调、关注三连等脚本驱动特效。
---

# Talk Overlay Renderer

读取已审核的 `effects_plan.json`，生成并渲染单个全屏 effect track，再交给合成环节叠回剪后口播视频。

工程上这个 track 在“没有特效的时间段”保持透明，方便一次性合成整条时间线；但每个转场、知识概念、步骤、重点强调、CTA 的特效画面本身必须是全屏不透明覆盖，视觉上直接盖住口播画面，而不是透明小挂件。

## 约束

- 输入必须是剪后时间线的 `effects_plan.json`。
- 只渲染 `status: ready` 的 effect。
- 第一版目标横屏 `16:9`。
- 不做人脸避让；默认把转场、讲解、步骤和强调都做成全屏知识类包装画面。
- 特效时间段默认不透明覆盖底片；不要依赖底层口播画面作为主要视觉背景。
- 转场只做包装 overlay，不改变底层剪辑。

## Remotion Lab 白名单

第一版只使用这些模板类别作为选型参考：

- `02_文字特效`
- `03_字卡`
- `04_数据可视化`
- `08_转场`
- `09_字幕CC`
- 结尾互动模板来自 `07_片头片尾`

白名单入口见 `templates/whitelist.json`。需要更复杂视觉时，先读 `remotionlab_templates/llm-doc/index.md`，再进入对应类别文档和源码。

## 使用

```bash
python3 .codex/skills/talk-overlay-renderer/scripts/render_overlay.py \
  --plan "output/.../特效/effects_plan.json" \
  --video "output/.../cut.mp4" \
  --out "output/.../特效/effect_track.mov" \
  --workdir "output/.../特效/remotion_effect_track"
```

脚本会：

1. 生成一个临时 Remotion 项目。
2. 从 `--video` 抽帧推断基础明暗和主色，并写入统一 `style_profile`。
3. 使用 ProRes 4444 渲染 `.mov` effect track：空闲时间透明，特效时间全屏不透明。

如果当前环境没有 Remotion 依赖，先在生成的 workdir 执行：

```bash
npm install
```

再重新运行渲染命令。
