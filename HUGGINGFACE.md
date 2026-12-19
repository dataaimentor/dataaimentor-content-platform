# Hugging Face open models — setup (19 Dec 2026)

Hugging Face Inference Providers is integrated into the fallback chain.
Two one-time steps need the repo owner (token values never go in chat):

## 1. Create a Hugging Face token (Inference Providers permission)

https://huggingface.co/settings/tokens/new?ownUserPermissions=inference.serverless.write&tokenType=fineGrained

Fine-grained token with "Make calls to Inference Providers" permission.
Billing is HF credits (pay-as-you-go / included monthly credits), not
unlimited free — the gateway's fair per-candidate budget slice caps spend.

## 2. Add it as a GitHub repo secret named `HF_TOKEN`

https://github.com/dataaimentor/dataaimentor-content-platform/settings/secrets/actions/new

Name: `HF_TOKEN` — paste the token value there only.

## 3. Pass it in workflow env (Muse GitHub App cannot edit workflows)

Add one line next to the existing `GROQ_API_KEY` env line in each of
`daily_reels.yml`, `daily_deep_reels.yml`, `daily_carousels.yml`,
`content_generation.yml`, `youtube_publish.yml`:

```yaml
          HF_TOKEN: ${{ secrets.HF_TOKEN }}
```

Until step 3 lands, runs emit a loud `missing_api_key_skip` warning for
the HF candidates instead of silently omitting them — that warning is the
reminder, and the rest of the chain keeps working.

## What it powers

- Text/script/QA (rotated per agent): `hf-gpt-oss-120b`
  (openai/gpt-oss-120b), `hf-deepseek-v3` (deepseek-ai/DeepSeek-V3-0324),
  `hf-gpt-oss-20b` in the legacy chain.
- More open models, no code change: repo variable/env
  `HF_MODELS="org/model,org/model2"` (cap 8), or
  `CONTENT_MODEL=hf:org/model` for a single-model run.
- Voice: Kokoro-82M (`HF_TTS_MODEL` / `HF_TTS_VOICE` overrides),
  `TTS_BACKEND=auto` uses it when `HF_TOKEN` is set, edge-tts fallback.
- Image: FLUX.1-schnell client (`HF_IMAGE_MODEL`), opt-in only — reel
  heroes stay real visuals/receipts.
