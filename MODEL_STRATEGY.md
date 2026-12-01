# Model & Provider Strategy

## Production inference: local open-weight models only

All four production agents run inference locally inside the GitHub-hosted Actions runner through Ollama. No hosted inference endpoint, API key, OpenRouter, GitHub Models, Groq, Gemini, or paid model fallback is used.

| Agent | Primary model | License | Dedicated fallback |
|---|---|---|---|
| Research & Content Intelligence | Qwen3 1.7B (Q4_K_M) | Apache-2.0 | Qwen2.5 1.5B (Apache-2.0) |
| Content Strategy & Planning | Qwen3 1.7B (Q4_K_M) | Apache-2.0 | Qwen2.5 1.5B (Apache-2.0) |
| Technical QA | DeepSeek-R1-Distill-Qwen 1.5B | MIT | Qwen3 1.7B (Apache-2.0) |
| Model Reliability | Qwen2.5 1.5B (Q4_K_M) | Apache-2.0 | Qwen3 1.7B (Apache-2.0) |

The agents have independent prompts, responsibilities, aliases, timeouts, and fallback chains. Model weights are deliberately shared across roles to fit the disk, memory, and CPU budget of standard GitHub-hosted runners; they are not four separately hosted services.

Official model cards and license details:
- [Qwen3 1.7B on Ollama](https://ollama.com/library/qwen3:1.7b) — Apache-2.0.
- [Qwen2.5 1.5B on Ollama](https://ollama.com/library/qwen2.5:1.5b) — Apache-2.0.
- [DeepSeek-R1 1.5B on Ollama](https://ollama.com/library/deepseek-r1:1.5b) — MIT.

## GitHub Actions runtime

Each daily workflow:
1. Restores the Ollama model cache when available.
2. Installs the Ollama runtime on its ephemeral Ubuntu runner.
3. Starts the local Ollama server on loopback only.
4. Pulls and verifies the three pinned model tags.
5. Runs the existing pipeline against `http://127.0.0.1:11434`.

No Ollama service is exposed publicly. No API credential is required. The public-repository standard Ubuntu runner currently provides 4 CPUs and 16 GB RAM; CPU inference is therefore expected and generation can be slower than hosted GPU inference. The model cache is an optimization only: a cache miss downloads weights again.

## Safety and fallback policy

- `allow_paid_fallback` is `false`; every production model is local and marked `is_paid: false`.
- Every configured model has an Apache-2.0 or MIT license.
- Fallbacks are agent-specific. A fallback response remains marked `NEEDS_REVIEW`; it cannot silently pass the independent QA gate or authorize publishing.
- If Ollama or a required model is unavailable, the setup step fails before content generation. There is no production mock or hosted-provider fallback.
- The mock adapter remains disabled in production and exists only for isolated unit-test fixtures.

## Scope

The three existing daily workflows, their schedules, archive behavior, QA policy, publishing kill switch, and Meta publishing integration remain unchanged. This change replaces only model inference and its runtime bootstrap.
