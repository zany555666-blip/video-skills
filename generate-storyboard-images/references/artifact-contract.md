# Artifact Contract

StoryboardImagePlan binds planRef to one checksum-valid storyboardRef. It includes status, task list, total calls, total estimated cost, retry limit, and cost confirmation.

ImageTask contains taskRef, shotRef, role (first_frame or tail_frame), assetIds, prompt, aspect ratio, estimated cost, retry limit, and idempotency key.

StoryboardImageResult contains taskRef, shotRef, role, terminal status, providerJobId, imageAssetRef, and materialized localPath.

The generation gate is open only when the Storyboard checksum is valid and the current image plan has confirmed cost and status ready_for_generation.
