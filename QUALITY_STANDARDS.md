# Quality Standards

Quality rules are configured in `config/quality_rules.json` and enforced by `QualityGate`:

1. **Deterministic Checks (`deterministic_checks.py`)**:
   - Python code blocks parsed with `ast.parse()`.
   - SQL blocks checked for balanced parentheses and recognized SQL statements.
   - Required fields (`learning_objective`, `references`, non-empty narrations/titles/sections).
2. **Factual Integrity (`factual_checks.py`)**:
   - Requires non-empty `references`.
   - Blocks unverified superlatives (`10x faster`, `99.9% accurate`, etc.) and unsupported percentage/multiplier performance claims.
3. **Media Validation (`media_checks.py`)**:
   - **Reels**: 1080×1920 resolution, 24 or 30 FPS, 12–90s duration, audio stream present.
   - **Carousels**: 1080×1350 dimensions, 4–10 slides, empty-slide detection via uniform pixel ratio (`<= 0.88`).
   - **Guides**: Valid `%PDF-` header and minimum file size (`>= 5000` bytes).
4. **AI Technical QA (`TechnicalQAAgent`)**:
   - Independent review scoring overall (`>= 7.5`), technical correctness, clarity, and evidence quality.
