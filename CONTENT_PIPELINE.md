# Content Pipeline

1. Research agent creates a validated research brief.
2. Strategy agent selects the content approach.
3. Content registry assigns a stable content ID.
4. Reel, Carousel, or Guide generators create schema-validated specs.
5. Renderers create MP4, PNG, and PDF deliverables.
6. QualityGate runs deterministic, factual, media, and AI QA. Blocked items are never queued.
7. Assets are stored locally with content hashes. If `PUBLIC_MEDIA_BASE_URL` maps those paths to publicly downloadable HTTPS files, QA-approved social content can enter the publishing queue. Otherwise it is safely blocked while generation and archiving continue. No R2 or cloud storage credentials are needed.
