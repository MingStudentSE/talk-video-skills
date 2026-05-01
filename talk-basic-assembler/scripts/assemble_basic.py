#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SECTION_RE = re.compile(r"^#{2,6}\s*(?:【)?([^】#\n]+)(?:】)?\s*$")
PUNCT_RE = re.compile(r"[\s\u200b\u00a0，。！？、；：,.!?;:：\-—_`'\"“”‘’（）()【】\[\]<>《》/\\|~·*#]+")


@dataclass
class ClipPlan:
    label: str
    path: Path
    reason: str


def run(cmd: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)
    if proc.returncode != 0:
        if proc.stdout:
            print(proc.stdout, file=sys.stderr)
        if proc.stderr:
            print(proc.stderr, file=sys.stderr)
        raise RuntimeError(f"command failed: {' '.join(cmd)}")
    return proc.stdout


def normalize(text: str) -> str:
    return PUNCT_RE.sub("", text).lower()


def output_stem(text: str) -> str:
    text = re.sub(r"[—_-]*B站视频脚本$", "", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"[—_-]*视频脚本$", "", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"[:：/\\?%*|\"<>]+", "_", text)
    return text.strip(" _-—") or "talk_basic"


def find_script(project: Path, explicit: Path | None) -> Path | None:
    if explicit:
        return explicit if explicit.is_absolute() else project / explicit
    scripts = sorted(p for p in project.glob("*.md") if p.is_file())
    return scripts[0] if scripts else None


def parse_script_order(script: Path | None) -> list[str]:
    if not script or not script.exists():
        return []
    labels: list[str] = []
    for line in script.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = SECTION_RE.match(line.strip())
        if not m:
            continue
        label = m.group(1).strip()
        low = label.lower()
        if "开场" in label or "opening" in low or "intro" in low:
            labels.append("开场")
        elif "windows" in low or "window" in low:
            labels.append("Windows")
        elif re.search(r"\bmac\b", low) or "苹果" in label:
            labels.append("Mac")
    out: list[str] = []
    for label in labels:
        if label not in out:
            out.append(label)
    return out


def default_order_from_clips(clips: list[Path]) -> list[str]:
    labels = []
    for label in ["开场", "Windows", "Mac"]:
        if best_clip_for_label(label, clips, set()):
            labels.append(label)
    return labels


def label_keywords(label: str) -> list[str]:
    if label == "开场":
        return ["开场", "黄金开场", "opening", "intro"]
    if label == "Windows":
        return ["windows", "window", "win"]
    if label == "Mac":
        return ["mac", "苹果"]
    return [label]


def best_clip_for_label(label: str, clips: list[Path], used: set[Path]) -> tuple[Path, str] | None:
    keywords = label_keywords(label)
    best: tuple[int, Path, str] | None = None
    for clip in clips:
        if clip in used:
            continue
        hay = normalize(clip.stem)
        score = 0
        reason = ""
        for kw in keywords:
            nkw = normalize(kw)
            if nkw and nkw in hay:
                score = max(score, len(nkw))
                reason = f"filename contains {kw}"
        if score and (best is None or score > best[0]):
            best = (score, clip, reason)
    if best:
        return best[1], best[2]
    return None


def discover_clips(clips_dir: Path) -> list[Path]:
    clips = []
    for p in sorted(clips_dir.glob("*.mp4")):
        stem = p.stem
        if not stem.endswith("_cut"):
            continue
        if "口播合并" in stem or "字幕" in stem:
            continue
        clips.append(p)
    return clips


def build_clip_plan(project: Path, clips_dir: Path, script: Path | None) -> list[ClipPlan]:
    clips = discover_clips(clips_dir)
    if not clips:
        raise FileNotFoundError(f"no *_cut.mp4 clips found in {clips_dir}")

    order = parse_script_order(script)
    if not order:
        order = default_order_from_clips(clips)
    if not order:
        raise RuntimeError("could not infer clip order from script or filenames")

    used: set[Path] = set()
    plan: list[ClipPlan] = []
    for label in order:
        match = best_clip_for_label(label, clips, used)
        if not match:
            print(f"warning: no clip matched section {label}", file=sys.stderr)
            continue
        clip, reason = match
        used.add(clip)
        plan.append(ClipPlan(label=label, path=clip, reason=reason))

    leftovers = [p for p in clips if p not in used]
    if leftovers:
        print("warning: unused cut clips:", file=sys.stderr)
        for p in leftovers:
            print(f"  - {p}", file=sys.stderr)

    if len(plan) < 2:
        raise RuntimeError("need at least two matched clips to assemble")
    return plan


def video_duration(path: Path) -> float:
    out = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ]).strip()
    return float(out)


def assemble(plan: list[ClipPlan], out: Path, width: int, height: int, fps: int, overwrite: bool) -> None:
    if out.exists() and not overwrite:
        raise FileExistsError(f"output exists, use --overwrite: {out}")

    cmd = ["ffmpeg", "-y" if overwrite else "-n"]
    for item in plan:
        cmd += ["-i", str(item.path)]

    parts: list[str] = []
    concat_inputs: list[str] = []
    for i, _item in enumerate(plan):
        parts.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps},setsar=1[v{i}]"
        )
        parts.append(f"[{i}:a]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo[a{i}]")
        concat_inputs.append(f"[v{i}][a{i}]")
    parts.append(f"{''.join(concat_inputs)}concat=n={len(plan)}:v=1:a=1[v][a]")

    cmd += [
        "-filter_complex", ";".join(parts),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out),
    ]
    subprocess.check_call(cmd)


def upload_audio(audio: Path) -> str:
    out = run(["curl", "-s", "-F", f"files[]=@{audio.name}", "https://uguu.se/upload"], cwd=audio.parent)
    data = json.loads(out)
    if not data.get("success") or not data.get("files"):
        raise RuntimeError(f"upload failed: {out}")
    return data["files"][0]["url"].replace("\\/", "/")


def extract_audio(video: Path, out_audio: Path) -> None:
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call([
        "ffmpeg", "-y", "-i", str(video), "-vn", "-acodec", "libmp3lame", str(out_audio)
    ])


def correct_text(text: str) -> str:
    replacements = [
        (r"Cloth Co|Cloth Code", "Claude Code"),
        (r"cloud code|claude code", "Claude Code"),
        (r"克罗克|克洛蔻", "Claude Code"),
        (r"克洛", "Claude"),
        (r"\bCLOUD\b|\bcloud\b", "Claude"),
        (r"c switch|cici switch", "CC Switch"),
        (r"\bcody\b", "Claude Code"),
        (r"\bd dmg\b|DMA DMG", "DMG"),
        (r"tokenplan|token plan", "Token Plan"),
        (r"coding plan", "Coding Plan"),
        (r"APIK|API key", "API Key"),
        (r"\bMIMO\b", "Mimo"),
        (r"win winget", "winget"),
    ]
    out = text
    for pat, repl in replacements:
        out = re.sub(pat, repl, out, flags=re.IGNORECASE)
    out = out.replace("他什么时候封号", "它什么时候封号")
    out = out.replace("给他接", "给它接")
    out = out.replace("API 他", "API，它")
    out = out.replace("Claude Code的", "Claude Code 的")
    return re.sub(r"[。！？!?]+$", "", out.strip())


def srt_time(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h = ms // 3_600_000
    m = (ms % 3_600_000) // 60_000
    s = (ms % 60_000) // 1000
    n = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{n:03d}"


def generate_subtitles(transcript_json: Path, subtitles_dir: Path, merged_video: Path) -> None:
    data = json.loads(transcript_json.read_text(encoding="utf-8"))
    subtitles: list[dict[str, Any]] = []
    for i, u in enumerate(data.get("utterances", []), 1):
        start = float(u["start_time"]) / 1000.0
        end = float(u["end_time"]) / 1000.0
        subtitles.append({
            "id": i,
            "text": correct_text(str(u.get("text", ""))),
            "start": round(start, 3),
            "end": round(end, 3),
            "raw_text": str(u.get("text", "")),
        })

    output_dir = subtitles_dir / "3_输出"
    output_dir.mkdir(parents=True, exist_ok=True)
    (subtitles_dir / "subtitles_with_time.json").write_text(
        json.dumps(subtitles, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    srt = "\n".join(
        f"{s['id']}\n{srt_time(s['start'])} --> {srt_time(s['end'])}\n{s['text']}\n"
        for s in subtitles
    )
    (output_dir / "video.srt").write_text(srt, encoding="utf-8")
    merged_video.with_suffix(".srt").write_text(srt, encoding="utf-8")

    md = [
        f"# {merged_video.stem} - 字幕稿",
        "",
        f"- 来源视频: {merged_video.name}",
        f"- 字幕条数: {len(subtitles)}",
        "",
        "| # | 时间 | 字幕 |",
        "|---:|---|---|",
    ]
    for s in subtitles:
        md.append(
            f"| {s['id']} | {srt_time(s['start']).replace(',', '.')} - "
            f"{srt_time(s['end']).replace(',', '.')} | {str(s['text']).replace('|', '/')} |"
        )
    (output_dir / f"{merged_video.stem}_字幕稿.md").write_text("\n".join(md), encoding="utf-8")


def transcribe_and_write(video: Path, subtitles_dir: Path, volc_script: Path) -> None:
    if not volc_script.exists():
        raise FileNotFoundError(f"volcengine script not found: {volc_script}")
    trans_dir = subtitles_dir / "1_转录"
    trans_dir.mkdir(parents=True, exist_ok=True)
    audio = trans_dir / "audio.mp3"
    extract_audio(video, audio)
    url = upload_audio(audio)
    subprocess.check_call(["bash", str(volc_script), url], cwd=trans_dir)
    generate_subtitles(trans_dir / "volcengine_result.json", subtitles_dir, video)


def main() -> int:
    parser = argparse.ArgumentParser(description="Assemble cut talk clips and optionally generate external SRT.")
    parser.add_argument("--project", required=True, type=Path, help="Project folder containing script and 剪辑好的文件/")
    parser.add_argument("--script", type=Path, help="Markdown script path. Defaults to first *.md in project.")
    parser.add_argument("--clips-dir", type=Path, help="Directory containing *_cut.mp4. Defaults to project/剪辑好的文件.")
    parser.add_argument("--out", type=Path, help="Output merged mp4 path.")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--with-subtitles", action="store_true", help="Upload audio and generate subtitles/SRT.")
    parser.add_argument("--volc-script", type=Path, help="Path to volcengine_transcribe.sh, required with --with-subtitles.")
    args = parser.parse_args()

    project = args.project.resolve()
    clips_dir = (args.clips_dir if args.clips_dir else project / "剪辑好的文件").resolve()
    script = find_script(project, args.script)
    plan = build_clip_plan(project, clips_dir, script)

    stem = output_stem(script.stem if script else project.name)
    out = (args.out if args.out else clips_dir / f"{stem}_口播合并.mp4").resolve()

    print("script:", script or "(none)")
    print("clips_dir:", clips_dir)
    print("output:", out)
    print("order:")
    total = 0.0
    for i, item in enumerate(plan, 1):
        dur = video_duration(item.path)
        total += dur
        print(f"  {i}. {item.label}: {item.path.name} ({dur:.2f}s, {item.reason})")
    print(f"estimated_duration: {total:.2f}s")

    if args.dry_run:
        return 0

    assemble(plan, out, args.width, args.height, args.fps, args.overwrite)
    print(f"merged: {out}")

    if args.with_subtitles:
        if not args.volc_script:
            raise SystemExit("--volc-script is required with --with-subtitles")
        transcribe_and_write(out, clips_dir / "字幕", args.volc_script.resolve())
        print(f"srt: {out.with_suffix('.srt')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
