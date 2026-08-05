---
name: plan-video-script-storyboard
description: Plan or revise a 15-90-second apparel video into a CreativeBrief, VideoScript, and checksum-confirmable CreativeStoryboard containing shot duration, visuals, actions, camera movement, voiceover, overlay text, audio cues, continuity, and required production assets. Use for original briefs, reference-assisted planning, or existing script/storyboard revision; do not generate images or videos.
---

# Plan Video Script And Storyboard

## Contract

Accept an original brief, ReferenceVideoAnalysis, or an existing script/storyboard draft. Produce CreativeBrief, VideoScript, and CreativeStoryboard. Read references/artifact-contract.md.

## Execute

1. Confirm platform, duration, aspect ratio, objective, product information, and real production assets.
2. Build 3-12 coherent shots. Every shot must include duration, visual, action, camera, composition, garment focus, voiceover, overlay text, audio cue, continuity, and required asset IDs.
3. Run scripts/planning_contract.py validate on the candidate Artifacts.
4. Show the script, shot table, missing assets, assumptions, and current storyboardRef.
5. Confirm only when the immediately preceding message explicitly asks about that ref. Run scripts/planning_contract.py confirm.
6. Return the planning Artifacts and stop unless downstream production is explicitly requested.

## Boundaries

- Do not invoke image or video generation.
- Keep subtitles, Logo, price, CTA, UI, and watermarks out of video-generation prompts.
- Require real asset_id values; descriptions and URLs are not IDs.
- A content change creates a new Storyboard version and closes confirmation.
- Recommend per-shot needs but do not choose or call a provider.

## Done

- Script and Storyboard durations agree.
- Each shot is executable and bound to required assets.
- The Storyboard remains draft until checksum-bound confirmation.
- Output can hand off independently to image generation or the long-video orchestrator.
