---
name: talk-basic-assembler
description: 无特效口播视频基础流水线。用于把已经剪好的多个横屏知识类口播片段按 Markdown 脚本顺序合并，并基于合并后视频转录生成外挂 SRT 字幕；适合“剪口播完成后，先做一个没有特效的最小 demo 成片”。
---

# Talk Basic Assembler

把已剪好的口播片段串成一个无特效基础成片，并为合并后视频生成外挂字幕。

## 使用场景

用户已经完成 `剪口播`，项目目录里有：

```text
项目/
├── 脚本.md
├── 原文件/
└── 剪辑好的文件/
    ├── xxx_cut.mp4
    ├── yyy_cut.mp4
    └── zzz_cut.mp4
```

目标产物：

```text
剪辑好的文件/
├── 脚本名_口播合并.mp4
├── 脚本名_口播合并.srt
└── 字幕/
    ├── 1_转录/
    ├── subtitles_with_time.json
    └── 3_输出/
```

## 固定流程

1. 读取项目目录和脚本 Markdown。
2. 在 `剪辑好的文件/` 中查找 `*_cut.mp4`。
3. 按脚本章节顺序推断片段顺序，第一版支持：
   - `开场` / `黄金开场`
   - `Windows`
   - `Mac`
4. 用 ffmpeg 合并成统一规格视频，默认 `1920x1080`、`30fps`、`AAC 48kHz`。
5. 基于合并后视频转录，生成：
   - `字幕/subtitles_with_time.json`
   - `字幕/3_输出/video.srt`
   - `同名 .srt` 外挂字幕

## 推荐命令

先预览顺序：

```bash
python3 .codex/skills/talk-basic-assembler/scripts/assemble_basic.py \
  --project "项目目录" \
  --dry-run
```

确认无误后合并视频：

```bash
python3 .codex/skills/talk-basic-assembler/scripts/assemble_basic.py \
  --project "项目目录"
```

需要同时生成外挂字幕时：

```bash
python3 .codex/skills/talk-basic-assembler/scripts/assemble_basic.py \
  --project "项目目录" \
  --with-subtitles \
  --volc-script ".codex/skills/videocut-skills/剪口播/scripts/volcengine_transcribe.sh"
```

## 安全边界

- `--with-subtitles` 会把合并视频提取出的音频上传到临时文件托管，再提交给火山引擎识别。执行前必须确认用户同意上传该音频。
- 不覆盖原始素材，不移动 `原文件/`。
- 默认不覆盖已有合并视频；需要覆盖时加 `--overwrite`。
- 不做特效、不烧录硬字幕、不做人脸避让。

## 质量检查

脚本完成后必须检查：

```bash
ffprobe -v error -show_entries format=duration \
  -show_entries stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels \
  -of default=nw=1 "剪辑好的文件/脚本名_口播合并.mp4"
```

如果生成了 SRT，确认同名：

```text
脚本名_口播合并.mp4
脚本名_口播合并.srt
```
