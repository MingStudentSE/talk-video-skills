---
name: talk-video-director
description: 脚本驱动口播特效总路由。串联剪口播成片、剪后字幕、talk-effect-planner、talk-overlay-renderer 和最终 ffmpeg 合成；用于“给已剪好的横屏知识类口播按脚本标记加全屏 Remotion 特效”的端到端工作流。
---

# Talk Video Director

总路由 skill。它不替代已有 skill，只负责把产物串起来。

## 固定流程

```text
剪口播成片
  -> 字幕 skill 生成剪后字幕
  -> talk-effect-planner 生成 effects_plan.md/json
  -> 人工审核 effects_plan.md
  -> talk-overlay-renderer 渲染 effect_track.mov
  -> ffmpeg 合成 final_with_effects.mp4
```

## 前置产物

需要这些文件：

- 脚本 Markdown
- 剪后口播视频
- 剪后字幕 JSON，优先 `subtitles_with_time.json`

不要使用原始视频字幕做特效时间线。

## 推荐命令

检查产物：

```bash
python3 .codex/skills/talk-video-director/scripts/check_pipeline.py \
  --script "脚本.md" \
  --video "cut.mp4" \
  --subtitles "subtitles_with_time.json"
```

生成特效执行清单：

```bash
python3 .codex/skills/talk-effect-planner/scripts/plan_effects.py \
  --script "脚本.md" \
  --subtitles "subtitles_with_time.json" \
  --out "特效/effects_plan.md"
```

审核 `effects_plan.md` 后渲染 effect track：

```bash
python3 .codex/skills/talk-overlay-renderer/scripts/render_overlay.py \
  --plan "特效/effects_plan.json" \
  --video "cut.mp4" \
  --out "特效/effect_track.mov" \
  --workdir "特效/remotion_effect_track"
```

合成：

```bash
python3 .codex/skills/talk-video-director/scripts/composite_overlay.py \
  --video "cut.mp4" \
  --overlay "特效/effect_track.mov" \
  --out "final_with_effects.mp4"
```

## 重要规则

- `effects_plan.md` 未审核前，不进入渲染。
- 只合成 `status: ready` 的效果。
- 转场和知识讲解特效都是全屏不透明覆盖画面，不改变底层剪辑时间线。
- 合成后视频时长应与剪后口播视频一致。
