# Artifact Contract

Input VideoExtractionPackage requires packageRef, media duration, and 1-30 ordered shots. Every shot uses object_id@version.

ReferenceVideoAnalysis contains analysisRef, sourcePackageRef, summary, audience, narrative, referencePolicy, and ordered shots. Each shot records its source ref, timing, observation fields, inference, uncertainty, and confidence.

Video Markdown presents the same evidence in readable form. It is not a script or storyboard.

States:

- complete: required observations and declared evidence states are present.
- partial: source is usable but optional ASR/OCR/subtitle evidence is absent.
- failed: source or shot timing cannot be validated.
