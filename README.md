# Talk Video Skills

Script-driven skills for horizontal talking-head knowledge videos.

## Skills

- `talk-basic-assembler`: assemble already-cut talk clips, then optionally transcribe and export SRT subtitles.
- `talk-effect-planner`: parse creator-authored script effect markers and match them to post-cut subtitle timing.
- `talk-overlay-renderer`: render a Remotion full-screen effect track from `effects_plan.json`.
- `talk-video-director`: route the full workflow and composite the effect track back onto the talk video.

## Workflow

No effects:

```bash
python3 talk-basic-assembler/scripts/assemble_basic.py --project <project-dir> --with-subtitles
```

With effects:

```bash
python3 talk-effect-planner/scripts/plan_effects.py --script <script.md> --subtitles <subtitles_with_time.json> --out <effects_plan.md>
python3 talk-overlay-renderer/scripts/render_overlay.py --plan <effects_plan.json> --video <merged.mp4> --out <effect_track.mov> --workdir <remotion-workdir>
python3 talk-video-director/scripts/composite_overlay.py --video <merged.mp4> --overlay <effect_track.mov> --out <final.mp4>
```

