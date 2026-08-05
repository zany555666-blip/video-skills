---
name: generate-storyboard-images
description: Plan, confirm, generate, and record per-shot first-frame or optional tail-frame images from a checksum-valid ConfirmedStoryboard and real apparel asset IDs. Use when users want storyboard images, shot previews, or image inputs for downstream first/last-frame video generation; never generate video, and never create paid image jobs before the current image cost plan is explicitly confirmed.
---

# Generate Storyboard Images

## Contract

Accept ConfirmedStoryboard plus materialized production assets and current image costs. Produce StoryboardImagePlan, ImageTask items, and StoryboardImageResult items. Read references/artifact-contract.md.

## Execute

1. Recompute the Storyboard checksum. Reject draft, stale, or unverifiable Storyboards.
2. Build one task for every required image role by running scripts/storyboard_image_plan.py plan.
3. Show planRef, shot/role, required assets, calls, retries, estimated wait, and total cost.
4. Confirm only the displayed current planRef by running the confirm command.
5. Create external image jobs only when status is ready_for_generation.
6. Record each materialized local image with record-result. Preserve successful results when one task fails.
7. Return images and stop. Do not call either video Skill automatically.

## Hard Rules

- Prompts contain subject, pose/action, composition, camera, lighting, garment details, and continuity only.
- Do not render subtitles, Logo, price, CTA, UI, or watermark into images.
- Never use a filename, URL, or description as an asset ID.
- Any increased call count, budget, tier, or retry limit closes cost confirmation.
- Regenerate only failed or explicitly changed shot-role tasks.

## Done

- Every requested role has a completed result or explicit failure.
- Each result records taskRef, shotRef, role, provider job ID, versioned asset ref, and local path.
- The result can be independently delivered or passed to the long-video orchestrator.
