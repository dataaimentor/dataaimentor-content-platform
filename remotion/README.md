# Motion render agent (Remotion)

Real per-frame motion for @dataaimentor Reels: 1080x1920, 30fps, springs,
typing terminal, dropping table rows, scanning playhead, counters, walking
mascot, acted-out comment->DM CTA, word-by-word captions.

The platform drives it: `ReelRenderer._render_motion` synthesises per-scene
English TTS (Piper preferred, edge-tts fallback), passes scene props to
`src/content_platform/renderers/remotion_renderer.py`, renders silent video
here, muxes the translation-safe voice-only track. Any failure falls back to
the v2 HTML renderer so publishing never blocks.

GitHub Actions `ubuntu-latest` ships Node.js, so no workflow edit is needed;
dependencies install on first render via `npm ci`. Local: `npm install`,
then `npm run studio` or render with `--props=<props.json>`.

Env: `MOTION_RENDERER=remotion|v2`, `REMOTION_TIMEOUT_SEC`, `REMOTION_DIR`.

Note: Remotion is source-available; free for individuals and small teams
(see remotion.dev/license). Fonts are open-source (Poppins, JetBrains Mono).
