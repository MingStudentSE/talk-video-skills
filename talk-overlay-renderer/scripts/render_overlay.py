#!/usr/bin/env python3
"""
Generate and optionally render a Remotion effect track from effects_plan.json.

Idle regions are transparent so one track can span the full video. Active
effect regions are full-screen opaque covers, not floating transparent widgets.
"""
from __future__ import annotations

import argparse
import colorsys
import json
import subprocess
import sys
from pathlib import Path


PACKAGE_JSON = {
    "name": "talk-effect-track-render",
    "private": True,
    "type": "module",
    "scripts": {
        "render": "remotion render src/index.tsx TalkOverlay"
    },
    "dependencies": {
        "@remotion/cli": "^4.0.450",
        "react": "^19.2.5",
        "react-dom": "^19.2.5",
        "remotion": "^4.0.450"
    },
    "devDependencies": {
        "typescript": "^5.0.0"
    }
}


STYLE = {
    "font": "PingFang SC, Microsoft YaHei, Noto Sans CJK SC, sans-serif",
    "primary": "#5B7CFA",
    "accent": "#00C2A8",
    "warning": "#FFCE4A",
    "text": "#FFFFFF",
    "muted": "rgba(255,255,255,0.72)",
    "panel": "rgba(10,14,24,0.78)",
    "stroke": "rgba(255,255,255,0.18)",
    "shadow": "0 18px 48px rgba(0,0,0,0.34)"
}


def infer_style_from_video(video: Path | None) -> dict:
    style = dict(STYLE)
    if not video or not video.exists():
        return style
    try:
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-ss", "1", "-i", f"file:{video}",
            "-vframes", "1", "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
        ])
    except Exception:
        return style
    if not raw:
        return style
    pixels = [raw[i:i + 3] for i in range(0, len(raw), 3) if i + 2 < len(raw)]
    if not pixels:
        return style
    r = sum(p[0] for p in pixels) / (255 * len(pixels))
    g = sum(p[1] for p in pixels) / (255 * len(pixels))
    b = sum(p[2] for p in pixels) / (255 * len(pixels))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    hue = (h + 0.08) % 1.0
    primary = colorsys.hsv_to_rgb(hue, max(0.45, min(0.78, s + 0.18)), max(0.72, min(0.96, v + 0.18)))
    accent = colorsys.hsv_to_rgb((hue + 0.33) % 1.0, 0.62, 0.88)
    to_hex = lambda rgb: "#" + "".join(f"{int(max(0, min(1, c)) * 255):02X}" for c in rgb)
    style["primary"] = to_hex(primary)
    style["accent"] = to_hex(accent)
    if v > 0.62:
        style["panel"] = "rgba(255,255,255,0.82)"
        style["text"] = "#0A0E18"
        style["muted"] = "rgba(10,14,24,0.62)"
        style["stroke"] = "rgba(10,14,24,0.16)"
        style["shadow"] = "0 18px 48px rgba(0,0,0,0.18)"
    style["inferred_from_video"] = str(video)
    style["average_rgb"] = [round(r, 3), round(g, 3), round(b, 3)]
    return style


def probe_video_duration(video: Path | None) -> float | None:
    if not video or not video.exists():
        return None
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=nk=1:nw=1",
            f"file:{video}",
        ], text=True)
        return float(out.strip())
    except Exception:
        return None


def write_project(plan: dict, workdir: Path, width: int, height: int, fps: int, style_profile: dict) -> None:
    src = workdir / "src"
    src.mkdir(parents=True, exist_ok=True)
    (workdir / "package.json").write_text(json.dumps(PACKAGE_JSON, indent=2), encoding="utf-8")
    (workdir / "tsconfig.json").write_text(json.dumps({
        "compilerOptions": {
            "jsx": "react-jsx",
            "strict": False,
            "target": "ES2020",
            "module": "ESNext",
            "moduleResolution": "Node",
            "resolveJsonModule": True,
            "allowSyntheticDefaultImports": True,
            "esModuleInterop": True,
            "skipLibCheck": True
        }
    }, indent=2), encoding="utf-8")
    (src / "effects.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    (src / "style.json").write_text(json.dumps(style_profile, ensure_ascii=False, indent=2), encoding="utf-8")
    (src / "index.tsx").write_text(make_index_tsx(width, height, fps), encoding="utf-8")


def make_index_tsx(width: int, height: int, fps: int) -> str:
    return f"""import React from 'react';
import {{AbsoluteFill, Composition, Sequence, interpolate, registerRoot, spring, useCurrentFrame, useVideoConfig}} from 'remotion';
import plan from './effects.json';
import style from './style.json';

type Effect = {{
  id: string;
  type: string;
  status: string;
  start: number | null;
  end: number | null;
  text: string;
  anchor_text: string;
  template_pool: string;
  sync_items?: Array<{{text: string; start: number}}>;
}};

const S = style as Record<string, string>;
const FPS = {fps};
const WIDTH = {width};
const HEIGHT = {height};

const fit = (text: string, max = 34) => text.length > max ? text.slice(0, max - 1) + '…' : text;
const relFrame = (seconds: number, frame: number) => frame - Math.round(seconds * FPS);

const Panel: React.FC<{{children: React.ReactNode; style?: React.CSSProperties}}> = (props) => (
  <div style={{{{
    background: S.panel,
    border: `1px solid ${{S.stroke}}`,
    boxShadow: S.shadow,
    borderRadius: 18,
    backdropFilter: 'blur(16px)',
    color: S.text,
    fontFamily: S.font,
    ...props.style,
  }}}}>
    {{props.children}}
  </div>
);

const FullscreenBackdrop: React.FC<{{children: React.ReactNode; intensity?: number}}> = (props) => (
  <AbsoluteFill style={{{{
    fontFamily: S.font,
    background: `radial-gradient(circle at 18% 18%, ${{S.primary}}4F, #030712 35%),
      radial-gradient(circle at 82% 28%, ${{S.accent}}42, #030712 34%),
      linear-gradient(135deg, #030712, #08111F 48%, #030712)`,
    color: S.text,
    overflow: 'hidden',
  }}}}>
    <div style={{{{position: 'absolute', inset: 0, background: 'linear-gradient(135deg, rgba(255,255,255,0.08), transparent 34%, rgba(255,255,255,0.05))'}}}} />
    <div style={{{{position: 'absolute', left: 90, right: 90, top: 86, bottom: 86, border: `1px solid ${{S.stroke}}`, borderRadius: 28}}}} />
    {{props.children}}
  </AbsoluteFill>
);

const Kicker: React.FC<{{children: React.ReactNode}}> = (props) => (
  <div style={{{{fontSize: 18, color: S.accent, fontWeight: 800, letterSpacing: 0, marginBottom: 16}}}}>
    {{props.children}}
  </div>
);

const SectionTransition: React.FC<{{effect: Effect}}> = ({{effect}}) => {{
  const frame = useCurrentFrame();
  const {{fps}} = useVideoConfig();
  const progress = spring({{frame, fps, config: {{damping: 18, stiffness: 120}}}});
  const out = interpolate(frame, [54, 72], [1, 0], {{extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}});
  const y = interpolate(progress, [0, 1], [70, 0]);
  const sweep = interpolate(frame, [0, 42], [-WIDTH, WIDTH], {{extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}});
  return (
    <FullscreenBackdrop intensity={{0.82}}>
      <div style={{{{
        position: 'absolute', inset: 0,
        transform: `translateX(${{sweep}}px) skewX(-12deg)`,
        background: `linear-gradient(90deg, transparent, ${{S.primary}}88, ${{S.accent}}88, transparent)`,
        width: WIDTH * 0.55,
      }}}} />
      <div style={{{{
        position: 'absolute', left: 150, right: 150, top: 250,
        transform: `translateY(${{y}}px)`,
        opacity: out,
      }}}}>
        <Kicker>接下来</Kicker>
        <div style={{{{fontSize: 92, lineHeight: 1.05, fontWeight: 950, letterSpacing: 0, textShadow: '0 20px 70px rgba(0,0,0,0.45)'}}}}>
          {{fit(effect.text, 20)}}
        </div>
        <div style={{{{height: 10, width: 520, marginTop: 34, borderRadius: 99, background: `linear-gradient(90deg, ${{S.primary}}, ${{S.accent}})`}}}} />
      </div>
    </FullscreenBackdrop>
  );
}};

const ConceptCard: React.FC<{{effect: Effect}}> = ({{effect}}) => {{
  const frame = useCurrentFrame();
  const {{fps}} = useVideoConfig();
  const p = spring({{frame, fps, config: {{damping: 20, stiffness: 130}}}});
  const y = interpolate(p, [0, 1], [46, 0]);
  const parts = effect.text.split(/[=＝+＋]/).map((x) => x.trim()).filter(Boolean).slice(0, 3);
  return (
    <FullscreenBackdrop intensity={{0.7}}>
      <div style={{{{
        position: 'absolute', left: 150, right: 150, top: 150,
        transform: `translateY(${{y}}px)`, opacity: interpolate(p, [0, 0.3], [0, 1], {{extrapolateRight: 'clamp'}}),
      }}}}>
        <Kicker>核心概念</Kicker>
        <div style={{{{fontSize: 70, lineHeight: 1.08, fontWeight: 950, marginBottom: 46, letterSpacing: 0}}}}>
          {{fit(effect.text, 28)}}
        </div>
        <div style={{{{display: 'grid', gridTemplateColumns: `repeat(${{Math.max(parts.length, 1)}}, 1fr)`, gap: 24}}}}>
          {{parts.map((part, i) => {{
            const itemFrame = frame - i * 12;
            const ip = spring({{frame: itemFrame, fps, config: {{damping: 16, stiffness: 160}}}});
            return <Panel key={{part}} style={{{{
              minHeight: 170, padding: '30px 28px', display: 'grid', placeItems: 'center',
              background: i === 0 ? `${{S.primary}}CC` : S.panel,
              transform: `scale(${{interpolate(ip, [0, 1], [0.86, 1])}})`,
              opacity: interpolate(ip, [0, 0.3], [0, 1], {{extrapolateRight: 'clamp'}}),
            }}}}>
              <div style={{{{fontSize: 40, fontWeight: 900, textAlign: 'center', lineHeight: 1.12}}}}>{{part}}</div>
            </Panel>;
          }})}}
        </div>
      </div>
    </FullscreenBackdrop>
  );
}};

const StepReveal: React.FC<{{effect: Effect}}> = ({{effect}}) => {{
  const frame = useCurrentFrame();
  const items = (effect.sync_items && effect.sync_items.length ? effect.sync_items : [
    {{text: effect.text || '第一步', start: effect.start || 0}},
  ]);
  return (
    <FullscreenBackdrop intensity={{0.72}}>
      <div style={{{{position: 'absolute', left: 150, right: 150, top: 130}}}}>
        <Kicker>步骤拆解</Kicker>
        <div style={{{{fontSize: 64, fontWeight: 950, marginBottom: 38}}}}>{{fit(effect.text || '关键步骤', 26)}}</div>
        <div style={{{{display: 'grid', gridTemplateColumns: `repeat(${{Math.min(items.length, 3)}}, 1fr)`, gap: 22}}}}>
        {{items.map((item, i) => {{
          const rf = relFrame(item.start, frame);
          const show = spring({{frame: rf, fps: FPS, config: {{damping: 18, stiffness: 150}}}});
          return (
            <Panel key={{i}} style={{{{
              minHeight: 230, padding: 28, display: 'flex', flexDirection: 'column', justifyContent: 'center',
              opacity: interpolate(show, [0, 0.25], [0, 1], {{extrapolateRight: 'clamp'}}),
              transform: `translateY(${{interpolate(show, [0, 1], [46, 0])}}px)`,
            }}}}>
              <div style={{{{fontSize: 22, color: S.accent, fontWeight: 900, marginBottom: 18}}}}>0{{i + 1}}</div>
              <div style={{{{fontSize: 42, fontWeight: 920, lineHeight: 1.12}}}}>{{fit(item.text, 18)}}</div>
            </Panel>
          );
        }})}}
        </div>
      </div>
    </FullscreenBackdrop>
  );
}};

const Emphasis: React.FC<{{effect: Effect}}> = ({{effect}}) => {{
  const frame = useCurrentFrame();
  const {{fps}} = useVideoConfig();
  const p = spring({{frame, fps, config: {{damping: 13, stiffness: 180}}}});
  return (
    <FullscreenBackdrop intensity={{0.78}}>
      <div style={{{{
        position: 'absolute', left: 130, right: 130, top: 265,
        textAlign: 'center', color: S.text,
        transform: `scale(${{interpolate(p, [0, 1], [0.86, 1])}})`,
        opacity: interpolate(p, [0, 0.25], [0, 1], {{extrapolateRight: 'clamp'}}),
        textShadow: '0 8px 32px rgba(0,0,0,0.55)',
      }}}}>
        <div style={{{{fontSize: 86, fontWeight: 950, lineHeight: 1.08}}}}>{{fit(effect.text || effect.anchor_text, 30)}}</div>
        <div style={{{{height: 12, width: 430, margin: '34px auto 0', borderRadius: 99, background: `linear-gradient(90deg, ${{S.primary}}, ${{S.accent}})`}}}} />
      </div>
    </FullscreenBackdrop>
  );
}};

const Cta: React.FC<{{effect: Effect}}> = ({{effect}}) => {{
  const frame = useCurrentFrame();
  const {{fps}} = useVideoConfig();
  const p = spring({{frame, fps, config: {{damping: 18, stiffness: 130}}}});
  const labels = ['点赞', '投币', '收藏'];
  return (
    <FullscreenBackdrop intensity={{0.74}}>
      <div style={{{{position: 'absolute', left: 150, right: 150, top: 210, textAlign: 'center'}}}}>
        <div style={{{{fontSize: 76, fontWeight: 950, marginBottom: 42}}}}>一键三连支持一下</div>
        <div style={{{{display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 24}}}}>
          {{labels.map((label, i) => {{
            const ip = spring({{frame: frame - i * 8, fps, config: {{damping: 14, stiffness: 180}}}});
            return <Panel key={{label}} style={{{{
              padding: '38px 20px', background: i === 0 ? `${{S.primary}}CC` : S.panel,
              fontSize: 40, fontWeight: 900, transform: `translateY(${{interpolate(ip, [0, 1], [44, 0])}}px)`,
              opacity: interpolate(ip, [0, 0.35], [0, 1], {{extrapolateRight: 'clamp'}}),
            }}}}>{{label}}</Panel>;
          }})}}
        </div>
      </div>
    </FullscreenBackdrop>
  );
}};

const EffectView: React.FC<{{effect: Effect}}> = ({{effect}}) => {{
  if (effect.type === 'transition') return <SectionTransition effect={{effect}} />;
  if (effect.type === 'concept') return <ConceptCard effect={{effect}} />;
  if (effect.type === 'steps') return <StepReveal effect={{effect}} />;
  if (effect.type === 'emphasis') return <Emphasis effect={{effect}} />;
  if (effect.type === 'cta') return <Cta effect={{effect}} />;
  return null;
}};

export const TalkOverlay: React.FC = () => {{
  const effects = ((plan as any).effects || []).filter((e: Effect) => e.status === 'ready' && e.start !== null && e.end !== null);
  return (
    <AbsoluteFill style={{{{background: 'transparent'}}}}>
      {{effects.map((effect: Effect) => {{
        const startFrame = Math.max(0, Math.round((effect.start || 0) * FPS));
        const endFrame = Math.max(startFrame + 1, Math.round((effect.end || 0) * FPS));
        return (
          <Sequence key={{effect.id}} from={{startFrame}} durationInFrames={{endFrame - startFrame}}>
            <EffectView effect={{effect}} />
          </Sequence>
        );
      }})}}
    </AbsoluteFill>
  );
}};

const Root: React.FC = () => (
  <Composition
    id="TalkOverlay"
    component={{TalkOverlay}}
    width={{WIDTH}}
    height={{HEIGHT}}
    fps={{FPS}}
    durationInFrames={{Math.max(1, Math.ceil(((plan as any).duration || 1) * FPS))}}
    defaultProps={{{{}}}}
  />
);

registerRoot(Root);
"""


def render(workdir: Path, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "npx", "remotion", "render", "src/index.tsx", "TalkOverlay", str(output.resolve()),
        "--codec=prores",
        "--prores-profile=4444",
        "--pixel-format=yuva444p10le",
        "--image-format=png",
        "--concurrency=4"
    ]
    subprocess.run(cmd, cwd=workdir, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a full-screen talk effect track from effects_plan.json.")
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--video", type=Path, help="Optional cut talk video for lightweight style inference.")
    parser.add_argument("--prepare-only", action="store_true", help="Only generate the Remotion project; do not render.")
    args = parser.parse_args()

    if not args.plan.exists():
        print(f"Plan not found: {args.plan}", file=sys.stderr)
        return 2

    args.plan = args.plan.resolve()
    args.out = args.out.resolve()
    args.workdir = args.workdir.resolve()
    if args.video:
        args.video = args.video.resolve()

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    ready = [e for e in plan.get("effects", []) if e.get("status") == "ready"]
    plan["effects"] = ready
    video_duration = probe_video_duration(args.video)
    if video_duration:
        plan["duration"] = round(max(float(plan.get("duration", 0) or 0), video_duration), 3)
    style_profile = infer_style_from_video(args.video)
    write_project(plan, args.workdir, args.width, args.height, args.fps, style_profile)
    print(f"prepared Remotion project: {args.workdir}")
    print(f"ready effects: {len(ready)}")
    if args.video:
        print(f"style source: {args.video}")

    if args.prepare_only:
        return 0

    try:
        render(args.workdir, args.out)
    except subprocess.CalledProcessError as exc:
        print("Render failed. If dependencies are missing, run `npm install` in the workdir and retry.", file=sys.stderr)
        return exc.returncode
    print(f"effect_track: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
