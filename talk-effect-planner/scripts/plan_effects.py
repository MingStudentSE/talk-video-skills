#!/usr/bin/env python3
"""
Script-marked talk effect planner.

Reads a creator-authored Markdown script and a post-cut subtitle JSON, then
generates:
  - effects_plan.md   human review artifact
  - effects_plan.json machine artifact for effect-track rendering

No third-party dependencies.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any


PUNCT_RE = re.compile(r"[\s\u200b\u00a0，。！？、；：,.!?;:：\-—_`'\"“”‘’（）()【】\[\]<>《》/\\|~·*#]+")
HTML_TAG_RE = re.compile(r"<[^>]+>")

STEP_PATTERNS = [
    "第一步", "第二步", "第三步", "第四步", "第五步", "第六步",
    "第一项", "第二项", "第三项", "第四项", "第五项", "第六项",
    "第一件事", "第二件事", "第三件事",
]


@dataclass
class SubtitleChar:
    char: str
    norm_index: int
    start: float
    end: float


@dataclass
class Effect:
    id: str
    type: str
    status: str
    source_marker: str
    source_line: int
    anchor_text: str
    start: float | None
    end: float | None
    template_pool: str
    text: str
    sync_items: list[dict[str, Any]]
    style_profile: str = "inferred_video_style"
    match_strategy: str = "unmatched"
    notes: str = ""


def clean_text(text: str) -> str:
    text = html.unescape(text)
    text = HTML_TAG_RE.sub("", text)
    text = text.replace("&nbsp;", " ")
    return text.strip()


def normalize(text: str) -> str:
    return PUNCT_RE.sub("", clean_text(text)).lower()


def split_markdown_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if not stripped.startswith("|") or "|" not in stripped[1:]:
        return None
    cells: list[str] = []
    current: list[str] = []
    escaped = False
    body = stripped[1:-1] if stripped.endswith("|") else stripped[1:]
    for ch in body:
        if escaped:
            current.append(ch)
            escaped = False
        elif ch == "\\":
            current.append(ch)
            escaped = True
        elif ch == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    cells.append("".join(current).strip())
    return cells


def is_separator_row(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{3,}:?", c.strip()) for c in cells if c.strip())


def is_header_row(cells: list[str]) -> bool:
    if len(cells) < 2:
        return False
    left = clean_text(cells[0])
    right = clean_text(cells[1])
    return left in {"画面/操作提示", "画面", "操作提示"} and right in {"口播旁白", "旁白", "口播"}


def extract_marker_text(text: str) -> list[str]:
    clean = clean_text(text)
    markers: list[str] = []
    # Prefer bracketed markers, but also accept "特效：xxx".
    for m in re.finditer(r"[🎬💡⭐🔥✅📌]?\s*【([^】]*特效[^】]*)】", clean):
        markers.append(m.group(0).strip())
    if not markers and "特效" in clean:
        markers.append(clean)
    return markers


def classify_marker(marker: str) -> tuple[str, str, str, str]:
    inner = marker
    m = re.search(r"【([^】]+)】", marker)
    if m:
        inner = m.group(1)
    inner = clean_text(inner)

    if "转场特效" in inner:
        return "transition", "section_transition", extract_after_colon(inner), ""
    if "知识概念特效" in inner:
        return "concept", "concept_card", extract_after_colon(inner), ""
    if "步骤特效" in inner:
        return "steps", "step_reveal", extract_after_colon(inner), ""
    if "重点强调特效" in inner:
        return "emphasis", "highlight_callout", extract_after_colon(inner), ""
    if "关注" in inner or "三连" in inner or "互动特效" in inner:
        return "cta", "subscribe_cta", extract_after_colon(inner) or inner, ""
    return "custom", "custom_effect", extract_after_colon(inner) or inner, "unsupported marker type"


def extract_after_colon(text: str) -> str:
    parts = re.split(r"[:：]", text, maxsplit=1)
    return parts[1].strip() if len(parts) == 2 else ""


def load_subtitle_chars(path: Path) -> tuple[list[SubtitleChar], float]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        if "subtitles" in data:
            data = data["subtitles"]
        elif "items" in data:
            data = data["items"]
    if not isinstance(data, list):
        raise ValueError(f"Unsupported subtitle format: {path}")

    chars: list[SubtitleChar] = []
    norm_index = 0
    duration = 0.0

    for item in data:
        if not isinstance(item, dict):
            continue
        if item.get("isGap"):
            duration = max(duration, float(item.get("end", item.get("start", 0)) or 0))
            continue
        text = clean_text(str(item.get("text", "")))
        if not text:
            continue
        start = float(item.get("start", item.get("start_time", 0)) or 0)
        end = float(item.get("end", item.get("end_time", start)) or start)
        if start > 1000 or end > 1000:
            start /= 1000.0
            end /= 1000.0
        duration = max(duration, end)
        raw_chars = list(text)
        visible_chars = [c for c in raw_chars if normalize(c)]
        if not visible_chars:
            continue
        step = max((end - start) / len(visible_chars), 0.01)
        visible_i = 0
        for c in raw_chars:
            nc = normalize(c)
            if not nc:
                continue
            c_start = start + visible_i * step
            c_end = min(end, c_start + step)
            chars.append(SubtitleChar(nc[-1], norm_index, c_start, c_end))
            norm_index += 1
            visible_i += 1

    return chars, duration


def build_norm_transcript(chars: list[SubtitleChar]) -> str:
    return "".join(c.char for c in chars)


def find_best_match(anchor: str, norm_transcript: str, start_at: int = 0) -> tuple[int, int, str]:
    norm_anchor = normalize(anchor)
    if not norm_anchor:
        return -1, -1, "empty_anchor"

    start_at = max(0, min(start_at, len(norm_transcript)))
    pos = norm_transcript.find(norm_anchor, start_at)
    if pos >= 0:
        return pos, pos + len(norm_anchor), "full"

    # Try progressively shorter windows, favoring longer and earlier anchor spans.
    min_len = 8 if len(norm_anchor) >= 12 else max(3, len(norm_anchor) // 2)
    best: tuple[int, int, str] = (-1, -1, "unmatched")
    for size in range(len(norm_anchor) - 1, min_len - 1, -1):
        for start in range(0, len(norm_anchor) - size + 1):
            piece = norm_anchor[start:start + size]
            pos = norm_transcript.find(piece, start_at)
            if pos >= 0:
                return pos, pos + len(piece), f"partial:{size}/{len(norm_anchor)}"
    return best


def find_keyword_fallback(
    effect_type: str,
    marker: str,
    anchor: str,
    norm_transcript: str,
    start_at: int = 0,
) -> tuple[int, int, str]:
    candidates: list[str] = []
    combined = f"{marker} {anchor}"
    if effect_type == "cta":
        candidates.extend(["一键三连", "三连", "关注", "评论区", "私信", "谢谢大家"])
    for pattern in STEP_PATTERNS:
        if pattern in combined:
            candidates.append(pattern)

    seen: set[str] = set()
    for candidate in candidates:
        norm_candidate = normalize(candidate)
        if not norm_candidate or norm_candidate in seen:
            continue
        seen.add(norm_candidate)
        pos = norm_transcript.find(norm_candidate, max(0, start_at))
        if pos >= 0:
            return pos, pos + len(norm_candidate), f"keyword:{candidate}"
    return -1, -1, "unmatched"


def time_for_range(chars: list[SubtitleChar], start_idx: int, end_idx: int) -> tuple[float | None, float | None]:
    if start_idx < 0 or end_idx <= start_idx or start_idx >= len(chars):
        return None, None
    end_lookup = min(end_idx - 1, len(chars) - 1)
    return round(chars[start_idx].start, 3), round(chars[end_lookup].end, 3)


def find_phrase_time(phrase: str, norm_transcript: str, chars: list[SubtitleChar], within: tuple[int, int] | None = None) -> float | None:
    norm_phrase = normalize(phrase)
    if not norm_phrase:
        return None
    search_space = norm_transcript
    offset = 0
    if within:
        offset = max(within[0], 0)
        search_space = norm_transcript[offset:max(within[1], offset)]
    pos = search_space.find(norm_phrase)
    if pos < 0:
        return None
    idx = offset + pos
    if idx >= len(chars):
        return None
    return round(chars[idx].start, 3)


def make_sync_items(effect_type: str, text: str, anchor: str, match_range: tuple[int, int], norm_transcript: str, chars: list[SubtitleChar]) -> list[dict[str, Any]]:
    if effect_type not in {"concept", "steps", "emphasis"}:
        return []
    candidates: list[str] = []
    combined = f"{text} {anchor}"
    for pattern in STEP_PATTERNS:
        if pattern in combined:
            candidates.append(pattern)
    # Concept markers often use "A = B + C"; sync the visible terms.
    if effect_type == "concept" and not candidates:
        for part in re.split(r"[=＝+＋、,，/／]", text):
            part = part.strip()
            if len(normalize(part)) >= 2:
                candidates.append(part)

    seen = set()
    items: list[dict[str, Any]] = []
    for item in candidates:
        if item in seen:
            continue
        seen.add(item)
        t = find_phrase_time(item, norm_transcript, chars, match_range)
        if t is not None:
            items.append({"text": item, "start": t})
    return items


def parse_script(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    effects: list[dict[str, Any]] = []
    pending_transitions: list[dict[str, Any]] = []

    for line_no, line in enumerate(lines, 1):
        cells = split_markdown_row(line)
        if cells and len(cells) >= 2 and not is_separator_row(cells):
            if is_header_row(cells):
                continue
            left = clean_text(cells[0])
            right = clean_text(cells[1])
            if pending_transitions and right:
                for pending in pending_transitions:
                    pending["anchor_text"] = right
                    effects.append(pending)
                pending_transitions = []
            if "特效" in left:
                for marker in extract_marker_text(left):
                    effects.append({
                        "source_marker": marker,
                        "source_line": line_no,
                        "anchor_text": right,
                    })
            continue

        stripped = clean_text(line)
        if "特效" in stripped:
            for marker in extract_marker_text(stripped):
                marker_type, _, _, _ = classify_marker(marker)
                item = {
                    "source_marker": marker,
                    "source_line": line_no,
                    "anchor_text": "",
                }
                if marker_type == "transition":
                    pending_transitions.append(item)
                else:
                    effects.append(item)

    # Keep unbound transitions visible for review instead of dropping them.
    effects.extend(pending_transitions)
    return effects


def build_effects(script_items: list[dict[str, Any]], chars: list[SubtitleChar], duration: float) -> list[Effect]:
    norm_transcript = build_norm_transcript(chars)
    effects: list[Effect] = []
    chronological_cursor = 0
    match_cache: dict[str, tuple[int, int, str]] = {}
    transition_end_by_anchor: dict[str, float] = {}
    for idx, item in enumerate(script_items, 1):
        marker = item["source_marker"]
        effect_type, template_pool, text, note = classify_marker(marker)
        anchor = item.get("anchor_text", "")
        norm_anchor = normalize(anchor)
        if norm_anchor and norm_anchor in match_cache:
            start_idx, end_idx, strategy = match_cache[norm_anchor]
        else:
            start_idx, end_idx, strategy = find_best_match(anchor, norm_transcript, chronological_cursor)
            if start_idx < 0:
                start_idx, end_idx, strategy = find_keyword_fallback(
                    effect_type,
                    marker,
                    anchor,
                    norm_transcript,
                    chronological_cursor,
                )
            if norm_anchor and start_idx >= 0:
                match_cache[norm_anchor] = (start_idx, end_idx, strategy)
        start, end = time_for_range(chars, start_idx, end_idx)

        status = "ready"
        notes = note
        if effect_type == "custom":
            status = "needs_review"
        if start is None or end is None:
            status = "needs_review"
            notes = (notes + "; " if notes else "") + "anchor text did not match post-cut subtitles"
        else:
            if effect_type == "transition":
                start = max(0.0, round(start - 0.4, 3))
                end = min(duration, round(start + 1.6, 3))
            elif effect_type == "cta":
                end = min(duration, round(max(end, start + 3.0), 3))
            if effect_type != "transition" and norm_anchor in transition_end_by_anchor:
                shifted_start = transition_end_by_anchor[norm_anchor]
                if start < shifted_start < end:
                    start = round(shifted_start, 3)

        match_range = (start_idx, end_idx) if start_idx >= 0 else (0, 0)
        sync_items = make_sync_items(effect_type, text, anchor, match_range, norm_transcript, chars)
        if start_idx >= 0 and end_idx > start_idx:
            chronological_cursor = max(chronological_cursor, end_idx)
        if effect_type == "transition" and norm_anchor and end is not None:
            transition_end_by_anchor[norm_anchor] = end

        effects.append(Effect(
            id=f"effect_{idx:03d}",
            type=effect_type,
            status=status,
            source_marker=marker,
            source_line=int(item["source_line"]),
            anchor_text=anchor,
            start=start,
            end=end,
            template_pool=template_pool,
            text=text,
            sync_items=sync_items,
            match_strategy=strategy,
            notes=notes,
        ))
    return effects


def yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False)


def write_markdown(path: Path, script: Path, subtitles: Path, effects: list[Effect], duration: float) -> None:
    ready = sum(1 for e in effects if e.status == "ready")
    lines = [
        "# Effects Plan",
        "",
        "> 人工审核通过后，再交给 talk-overlay-renderer 渲染全屏特效轨。",
        "",
        "## Meta",
        "",
        f"- script: `{script}`",
        f"- subtitles: `{subtitles}`",
        f"- timeline: post-cut subtitles",
        f"- duration: `{duration:.3f}`",
        f"- ready: `{ready}/{len(effects)}`",
        "",
        "## Effects",
        "",
    ]
    for e in effects:
        data = asdict(e)
        lines.append(f"### {e.id} - {e.type} - {e.status}")
        lines.append("")
        lines.append("```yaml")
        for key in ["id", "type", "status", "source_marker", "source_line", "anchor_text", "start", "end", "template_pool", "text", "style_profile", "match_strategy", "notes"]:
            lines.append(f"{key}: {yaml_scalar(data[key])}")
        lines.append("sync_items:")
        if e.sync_items:
            for item in e.sync_items:
                lines.append(f"  - text: {yaml_scalar(item.get('text'))}")
                lines.append(f"    start: {yaml_scalar(item.get('start'))}")
        else:
            lines.append("  []")
        lines.append("```")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def write_json(path: Path, script: Path, subtitles: Path, effects: list[Effect], duration: float) -> None:
    payload = {
        "version": 1,
        "timeline": "post_cut_subtitles",
        "script": str(script),
        "subtitles": str(subtitles),
        "duration": round(duration, 3),
        "style_profile": "inferred_video_style",
        "effects": [asdict(e) for e in effects],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate effects_plan from script markers and post-cut subtitles.")
    parser.add_argument("--script", required=True, type=Path)
    parser.add_argument("--subtitles", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="effects_plan.md output path")
    parser.add_argument("--json-out", type=Path, help="effects_plan.json output path; defaults next to --out")
    args = parser.parse_args()

    if not args.script.exists():
        print(f"Script not found: {args.script}", file=sys.stderr)
        return 2
    if not args.subtitles.exists():
        print(f"Subtitles not found: {args.subtitles}", file=sys.stderr)
        return 2

    script_items = parse_script(args.script)
    chars, duration = load_subtitle_chars(args.subtitles)
    effects = build_effects(script_items, chars, duration)

    json_out = args.json_out or args.out.with_suffix(".json")
    write_markdown(args.out, args.script, args.subtitles, effects, duration)
    write_json(json_out, args.script, args.subtitles, effects, duration)

    ready = sum(1 for e in effects if e.status == "ready")
    print(f"effects: {len(effects)} total, {ready} ready, {len(effects) - ready} needs_review")
    print(f"wrote: {args.out}")
    print(f"wrote: {json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
