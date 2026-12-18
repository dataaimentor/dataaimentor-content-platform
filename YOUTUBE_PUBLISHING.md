# YouTube Publishing Setup

The platform generates a vertical Reel MP4 and uploads it to YouTube (public by default; unlisted or private for a test) after an explicit workflow confirmation. The same rendered video is uploaded; no second video-generation pass is performed. Carousel PNGs and PDF guides are not directly uploaded in this version.

## 1. Google Cloud and OAuth

1. Create/select a Google Cloud project and enable **YouTube Data API v3**.
2. Configure the OAuth consent screen and add the channel-owning Google account as a test user while the app is in Testing.
3. Create a **Web application** OAuth client.
4. Add this exact Authorized redirect URI: `https://developers.google.com/oauthplayground`.
5. Open [Google OAuth Playground](https://developers.google.com/oauthplayground/), enable **Use your own OAuth credentials**, and enter the Web client ID and secret.
6. Set access type to **Offline** and force a consent prompt.
7. Authorize the scope `https://www.googleapis.com/auth/youtube.upload`, then exchange the authorization code for tokens.

Build the GitHub secret JSON using the access token (as `token`), refresh token, Web client ID and Web client secret:

```json
{
  "token": "ACCESS_TOKEN",
  "refresh_token": "REFRESH_TOKEN",
  "token_uri": "https://oauth2.googleapis.com/token",
  "client_id": "WEB_CLIENT_ID",
  "client_secret": "WEB_CLIENT_SECRET",
  "scopes": ["https://www.googleapis.com/auth/youtube.upload"]
}
```

OAuth Playground may call the access token `access_token` and the scope `scope`; the uploader normalizes those field names. Never commit OAuth client files or tokens to Git.

## 2. Configure GitHub Actions secrets

In **Settings → Secrets and variables → Actions**, create these repository secrets:

- `YOUTUBE_OAUTH_TOKEN_JSON`: the complete authorized-user JSON shown above.
- `GROQ_API_KEY`: a free API key from console.groq.com (API Keys → Create API Key). The YouTube workflow uses OpenAI's open-weight GPT-OSS 120B (Apache-2.0) on Groq's free tier.
- `OPENROUTER_API_KEY`: only needed if you set `YOUTUBE_CONTENT_MODEL` or `INSTAGRAM_CONTENT_MODEL` to `openrouter-qwen-2.5-free`.

## Which model each workflow uses

The registry's default aliases stay on the offline `mock` adapters, so CI and the scheduled Instagram workflows behave exactly as they did before YouTube was added. A run picks another model with the `CONTENT_MODEL` environment variable, which routes every alias to one model key from `config/model_registry.json`:

| Workflow | Model | How to change it |
|---|---|---|
| Generate and Publish YouTube Reel, Manual Content Generation | `groq-gpt-oss-120b` (falls back to `groq-gpt-oss-20b`) | repository variable `YOUTUBE_CONTENT_MODEL` |
| Daily Carousels, Daily Standard Reels, Daily Deep Reels (Instagram) | registry default (`mock`) | repository variable `INSTAGRAM_CONTENT_MODEL`, for example `openrouter-qwen-2.5-free` |

An unknown model key fails the run at start-up instead of silently falling back.

On 12 Dec 2026 the YouTube workflows moved from OpenRouter's free router to Groq: the free router picked a different, often weak model on each call, runs took about 20 minutes, and the QA reviewer stopped the upload over factual errors. Groq's free tier allows GPT-OSS 120B about 8,000 tokens a minute and 200,000 a day. When Groq answers 429, the gateway waits for the time Groq asks (at most 65 s, up to 6 times per model) before retrying, then falls back to GPT-OSS 20B, which has its own quota. Groq retired `llama-3.3-70b-versatile` for free accounts on 16 Aug 2026, so it is no longer in the registry.

The key `openrouter-qwen-2.5-free` keeps its old name so existing repository variables still work, but it now points at `openrouter/free`, OpenRouter's Free Models Router, which picks a currently free model for each request and never a paid one. On 12 Dec 2026 OpenRouter answered 404 "unavailable for free" for `qwen/qwen-2.5-72b-instruct:free`, `qwen/qwen3.8-27b:free` and `qwen/qwen3-30b-a3b:free`, so fixed `:free` ids are not reliable. If a run fails with an OpenRouter 404, the log shows OpenRouter's own message.

The workflow validates that the OAuth JSON includes `refresh_token`, `client_id`, and `client_secret` before spending time generating a Reel. Credential values are never printed in the workflow log.

## 3. Run publishing

Open **Actions → Generate and Publish YouTube Reel → Run workflow**. Enter the topic, category and pillar, pick the visibility (choose `unlisted` or `private` for a first test), then enable the confirmation checkbox.

The workflow:
1. Validates the OAuth JSON and refreshes the access token before spending time on generation.
2. Uses the configured model (GPT-OSS 120B on Groq by default) for research, strategy and QA.
3. Blocks generation if research is a deterministic fallback or does not match the requested topic/category.
4. Generates one Reel with Instagram auto-publishing disabled.
5. Uploads the QA-approved Reel from that run (read from the pipeline's result file) with the chosen visibility.
6. Preserves generated media as a run artifact for 14 days.

YouTube may still impose its own restrictions on API projects that have not passed the required compliance audit; complete Google's required audit if public uploads are rejected. Do not attempt to bypass platform restrictions.

## Important notes

- OAuth consent apps left in Testing can have refresh tokens that expire after seven days for these scopes. Move the app through Google's applicable production/verification process before relying on long-running unattended publishing.
- If a token or client secret is exposed, revoke it and generate fresh credentials before updating the GitHub secret.
- YouTube Shorts classification is determined by YouTube; the workflow does not force a Short classification.
- This workflow uploads the generated Reel only. Carousel slides and PDF guides need a separate video-rendering workflow.
- Publishing is manual and requires an explicit confirmation checkbox. No automatic YouTube publishing schedule is enabled.

## Keyword / PDF offer in the description

The uploader prepends the Reel's dynamic keyword line ("📘 Comment KEYWORD on
our Instagram @dataaimentor and we'll DM you the free … PDF") from the pipeline
result. It deliberately does **not** include a direct PDF URL: delivery is
follow-gated via Instagram DM. Known gap: this workflow runs with
`contents: read` and does not commit the per-Reel registry/PDF, so a keyword
created only by a YouTube run will not resolve in the comment poller until the
same Reel is produced by an Instagram workflow (which persists the registry).
Fixing that needs a persist step + `contents: write` in `youtube_publish.yml`.
