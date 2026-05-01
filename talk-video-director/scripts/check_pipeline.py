#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def duration(path: Path) -> float | None:
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path)
        ], text=True, stderr=subprocess.STDOUT).strip()
        return float(out)
    except Exception:
        try:
            proc = subprocess.run(["ffmpeg", "-i", str(path)], text=True, capture_output=True)
            m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
            if not m:
                return None
            h, mnt, sec = int(m.group(1)), int(m.group(2)), float(m.group(3))
            return h * 3600 + mnt * 60 + sec
        except Exception:
            return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Check talk video director inputs.")
    parser.add_argument("--script", required=True, type=Path)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--subtitles", required=True, type=Path)
    args = parser.parse_args()

    ok = True
    for label, path in [("script", args.script), ("video", args.video), ("subtitles", args.subtitles)]:
        if path.exists():
            print(f"ok {label}: {path}")
        else:
            print(f"missing {label}: {path}", file=sys.stderr)
            ok = False

    if args.subtitles.exists():
        try:
            data = json.loads(args.subtitles.read_text(encoding="utf-8"))
            count = len(data if isinstance(data, list) else data.get("subtitles", []))
            print(f"ok subtitles entries: {count}")
        except Exception as exc:
            print(f"invalid subtitles json: {exc}", file=sys.stderr)
            ok = False

    if args.video.exists():
        dur = duration(args.video)
        if dur is None:
            print("could not read video duration with ffprobe", file=sys.stderr)
            ok = False
        else:
            print(f"ok video duration: {dur:.3f}s")

    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
