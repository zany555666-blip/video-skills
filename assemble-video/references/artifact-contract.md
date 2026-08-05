# Artifact Contract

AssemblyPlan contains planRef, ordered clips, target width/height, frame rate, audio sample rate, expected duration, and status.

Each clip contains shotRef, versioned videoAssetRef, localPath, trimStartSeconds, trimEndSeconds, and expectedDurationSeconds.

RawVideo contains rawVideoRef, assemblyPlanRef, localPath, duration, width, height, videoCodec, audioPresent, audioSampleRate, and validation.status.

Assembly changes never invalidate source ShotResult items. Packaging changes never invalidate AssemblyPlan or RawVideo.
