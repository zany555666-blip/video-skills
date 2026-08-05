---
name: assemble-video
description: Normalize, order, concatenate, and validate existing local video clips into an assembled RawVideo without generating new media or adding subtitles, branding, narration, or music. Use when users already have shot clips and want video stitching, clip reuse, timeline assembly, aspect-ratio normalization, or a clean intermediate long video for later packaging.
---

# Assemble Video

## Contract

Accept completed ShotResult items or equivalent authorized local clips plus target duration, aspect ratio, and order. Produce AssemblyPlan and RawVideo. Read references/artifact-contract.md.

## Execute

1. Validate every clip is local, playable, authorized, and uniquely bound to a shot.
2. Build AssemblyPlan with scripts/video_assembly.py plan.
3. Show order, trims, target format, clips that will be reused, and blocking mismatches.
4. Run scripts/video_assembly.py assemble. Normalize to H.264, 30 fps, target dimensions, and 48 kHz stereo AAC before concatenation.
5. Validate dimensions, duration, codec, playability, and audio presence. Register RawVideo only after validation passes.

## Boundaries

- Never create image/video generation jobs.
- Do not add subtitles, Logo, CTA, voiceover, or BGM.
- Add silence when a source has no audio so concatenation remains stable.
- Preserve every source clip and normalized intermediate on failure.
- Reassemble only when clip content, order, trim, or target canvas changes.

## Done

- RawVideo follows the approved order with no missing shot.
- Validation records duration, dimensions, codec, audio presence, and status.
- Output can be independently delivered or passed to audio/subtitle packaging.
