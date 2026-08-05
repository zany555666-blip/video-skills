# Artifact Contract

CreativeBrief defines objective, platform, duration, aspect ratio, audience, assets, assumptions, and success criteria.

VideoScript contains scriptRef, logline, duration, and ordered beats with voiceover, overlay text, and audio cue.

CreativeStoryboard contains storyboardRef, duration, aspect ratio, 3-12 shots, and approval.status=draft. Each shot requires:

- ref, start/end/duration.
- visual description, action, camera, composition, garment focus.
- voiceover, overlay text, audio cue, continuity.
- assetIds and requiredImageRoles.

ConfirmedStoryboard normalizes approval to draft, serializes sorted compact JSON, and binds confirmation to its SHA-256. Any shot-content change invalidates confirmation.
