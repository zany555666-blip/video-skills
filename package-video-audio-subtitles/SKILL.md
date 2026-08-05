---
name: package-video-audio-subtitles
description: Add or revise subtitles, selling-point text, brand/logo/CTA layers, source-audio policy, materialized voiceover or TTS, licensed BGM, ducking, and final audio mixing on an existing validated RawVideo. Use for subtitle-only, audio-only, branding-only, or complete post-production packaging; never regenerate shots or overwrite the RawVideo when packaging fails.
---

# Package Video Audio And Subtitles

## Contract

Accept RawVideo, its ordered shot timeline, packaging configuration, and audio configuration. Produce PackagingPlan, AudioMixPlan, HyperFramesProject, TextPackagedVideo, and FinalVideo as required by the requested mode. Read references/artifact-contract.md.

## Modes

- subtitle_only: plain or dynamic subtitles.
- audio_only: source audio, voiceover/TTS, BGM, ducking, and final muxing.
- branding_only: selling points, brand bar, Logo, and CTA.
- full: text packaging plus audio mixing and final validation.

## Execute

1. Validate RawVideo and timeline refs.
2. Materialize voiceover, TTS, BGM, and Logo files locally. Require versioned refs and BGM rights confirmation.
3. Build AudioMixPlan with scripts/audio_mix_plan.py.
4. Build PackagingPlan with scripts/hyperframes_packager.py, binding the AudioMixPlan ref when present.
5. Show modes, text/audio sources, rights state, renderer, and blocked items.
6. Render dynamic text with HyperFrames. Only plain static subtitles may explicitly fall back to FFmpeg SRT.
7. Mix audio to AAC, apply loudness normalization and ducking, mux, then validate FinalVideo.

## Hard Rules

- System TTS must be a backend-materialized local audio Artifact with object_id@version.
- Narration may not exceed its shot; return to planning instead of abnormal speed-up.
- BGM requires rightsConfirmed=true.
- Subtitle/audio/brand changes invalidate only their post-production plans and FinalVideo.
- Preserve RawVideo, plans, project, intermediate video, and render logs on failure.
- Never create image or video generation jobs.

## Done

- Requested text and audio modes are complete.
- FinalVideo validation records duration, canvas, codec, audio presence, sample rate, channels, and audio/video delta.
- Failed post-production reports retryScope=post_production_only and preserves RawVideo.
