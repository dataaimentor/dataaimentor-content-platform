# Content Pipeline

`ContentPipeline.run_for_topic()` executes the following sequential stages:

1. **Research**: `research_agent` produces a validated `ResearchBrief`.
2. **Strategy**: `content_strategy_agent` selects archetype, hook, and companion formats.
3. **Registration**: `ContentRegistry.register_item()` assigns a stable `content_id` and `concept_fingerprint` in `data/registry/content_registry.json` and `topic_history.json`.
4. **Generation**: `ReelGenerator`, `CarouselGenerator`, or `GuideGenerator` builds a schema-validated spec (`reel.schema.json`, `carousel.schema.json`, `guide.schema.json`).
5. **Rendering**:
   - **Reels**: `ReelRenderer` renders `templates/reels/reel_template.html` via Playwright (1080×1920), synthesizes voiceover via `edge-tts` (with deterministic WAV fallback offline), and encodes 24 FPS MP4 + `cover.jpg` via `imageio-ffmpeg`.
   - **Carousels**: `CarouselRenderer` renders 1080×1350 PNG slides via Pillow with `Poppins` and `JetBrainsMono` fonts.
   - **Guides**: `PDFRenderer` renders `templates/guides/guide_template.html` to A4 PDF via Playwright Chromium.
6. **Quality Gate**: `QualityGate.evaluate()` runs deterministic, factual, media, and AI QA checks. Blocked items are marked `qa_blocked` and cannot enter the publishing queue.
7. **Storage & Queue**: QA-approved assets are hashed locally, carousel slides are converted to RGB JPEG, media remains in local content-hashed storage. If `PUBLIC_MEDIA_BASE_URL` maps those paths to publicly downloadable HTTPS files, approved items enter the publishing queue; otherwise publishing is safely blocked while generation and archiving continue.
