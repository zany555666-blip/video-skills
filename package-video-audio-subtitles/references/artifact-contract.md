# Artifact Contract

PackagingPlan binds a versioned RawVideo ref to timed textTracks, brand/logo/CTA layers, safe area, renderer, and optional AudioMixPlan ref.

AudioMixPlan binds source audio, local voiceover/TTS Artifacts, licensed BGM, mix policy, ducking, loudness, fades, AAC output, and synchronization tolerance.

HyperFramesProject records the PackagingPlan ref, local sources, project manifest, renderer, intermediate output, and render logs.

FinalVideo records packaging/audio refs, raw/text/final paths, duration, dimensions, codec, audio presence, sample rate, channels, audioVideoDeltaSeconds, and validation.

Changes:

- Text, logo, CTA, or subtitle changes invalidate PackagingPlan, HyperFramesProject, and FinalVideo.
- Voiceover, source-audio policy, or BGM changes invalidate AudioMixPlan and FinalVideo.
- Neither category invalidates ShotResult or RawVideo.
