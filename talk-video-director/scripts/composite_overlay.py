#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path


def probe_duration(path: Path) -> float:
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path)
        ], text=True, stderr=subprocess.STDOUT).strip()
        return float(out)
    except Exception:
        proc = subprocess.run(["ffmpeg", "-i", str(path)], text=True, capture_output=True)
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
        if not m:
            raise RuntimeError(f"Could not probe duration: {path}")
        h, mnt, sec = int(m.group(1)), int(m.group(2)), float(m.group(3))
        return h * 3600 + mnt * 60 + sec


def probe_size(path: Path) -> tuple[int, int]:
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "csv=s=x:p=0", str(path)
        ], text=True, stderr=subprocess.STDOUT).strip()
        w, h = out.split("x", 1)
        return int(w), int(h)
    except Exception:
        proc = subprocess.run(["ffmpeg", "-i", str(path)], text=True, capture_output=True)
        m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", proc.stderr)
        if not m:
            raise RuntimeError(f"Could not probe video size: {path}")
        return int(m.group(1)), int(m.group(2))


def main() -> int:
    parser = argparse.ArgumentParser(description="Composite a Remotion effect track onto a cut talk video.")
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--overlay", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--crf", default="18")
    args = parser.parse_args()

    if not args.video.exists():
        print(f"Video not found: {args.video}", file=sys.stderr)
        return 2
    if not args.overlay.exists():
        print(f"Overlay not found: {args.overlay}", file=sys.stderr)
        return 2

    args.out.parent.mkdir(parents=True, exist_ok=True)
    width, height = probe_size(args.video)
    filter_complex = (
        f"[1:v]scale={width}:{height}:flags=lanczos,format=yuva444p10le[ov];"
        "[0:v][ov]overlay=0:0:format=auto[v]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", f"file:{args.video}",
        "-i", f"file:{args.overlay}",
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-crf", str(args.crf),
        "-preset", "medium",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-shortest",
        f"file:{args.out}",
    ]
    subprocess.run(cmd, check=True)

    base_dur = probe_duration(args.video)
    out_dur = probe_duration(args.out)
    delta = abs(base_dur - out_dur)
    print(f"base duration: {base_dur:.3f}s")
    print(f"out duration:  {out_dur:.3f}s")
    if delta > 0.15:
        print(f"warning: duration changed by {delta:.3f}s", file=sys.stderr)
    print(f"wrote: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
