---
name: analyze-reference-video
description: Analyze a lawfully accessible public or local reference video into a traceable, time-coded ReferenceVideoAnalysis and Video Markdown. Use when apparel brands, ODMs, or content teams ask to break down a reference video, study its shot structure, pacing, composition, camera language, actions, garment presentation, text, or audio; stop after analysis and do not create scripts, storyboards, images, or videos.
---

# Analyze Reference Video

## Contract

Accept a local video or a lawfully accessible public link. Produce VideoExtractionPackage, ReferenceVideoAnalysis, and user-reviewable Video Markdown. Read references/artifact-contract.md before creating output.

## Execute

1. Confirm that the user may access and analyze the source. Never bypass DRM, login, payment, CAPTCHA, or regional controls.
2. Materialize the source locally. Reuse a valid existing download or extraction package.
3. Extract metadata, shot boundaries, timestamped frames, audio, subtitles, and optional ASR/OCR.
4. Run scripts/analysis_contract.py init to create the analysis draft.
5. Fill observations from evidence. Separate observations from inferences and uncertainty.
6. Run scripts/analysis_contract.py finalize to validate and write the analysis and Video Markdown.
7. Return the analysis and stop. Continue to planning only when the user explicitly requests it.

## Boundaries

- Do not require brand assets or call image/video generation.
- Treat reference frames as reference_only; do not republish competitor identity, people, music, logos, copy, or watermarks.
- Mark missing ASR/OCR as not_applicable or partial; never fabricate completeness.
- Reanalysis invalidates only the analysis version.

## Done

- Every shot maps to a versioned source shot ref and valid time range.
- Required visual, action, camera, composition, and garment-focus observations are present.
- The output distinguishes observation, inference, and uncertainty.
- No planning or generation Artifact is produced.
