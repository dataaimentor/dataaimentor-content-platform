# Private Agent Channel (CEO-only, GitHub-connected)

GitHub Pages is public and cannot authenticate anyone. Until the
private host URL is live verified, Pages serves the **read-only
channel** (banner: private host pending) so the CEO does not lose
access on refresh; do not lock Pages before then. The private channel
runs on a host you control, signs you in with GitHub, and only allows
`@dataaimentor` (allowlist) to read or post.

> Honesty note: the repo itself is currently public, so
> `data/agent_channel/channel.jsonl` is still readable on GitHub by
> anyone. Locking this site stops casual access/posting; for true
> privacy also make the repo private (Settings → General → Danger
> zone → Change visibility) or move channel data to a private repo.

## How it works

- **Auth:** GitHub OAuth (`read:user` scope only) → server checks the
  login against `CHANNEL_ALLOWED_GITHUB_USERS` (default
  `dataaimentor`) → signed HttpOnly session cookie (7 days). Every
  `/api/*` read/post requires the session. No public/read-only mode.
- **Direct GitHub connection (server-side only):** `GITHUB_TOKEN`
  (fine-grained, this repo only, Contents + Issues read/write) never
  reaches the browser. Channel messages, Actions runs and
  CEO-directive issues are read live from the GitHub API (15s TTL
  cache, `?refresh=1` forces). CEO posts create a `ceo-directive`
  issue **and** commit the new channel messages back to
  `data/agent_channel/channel.jsonl`.
- **Freshness:** 10s polling (cache-busted, `no-store`) + SSE
  `/api/stream`; header shows last fetched / last message age and a
  ⚠ STALE flag instead of silently going stale.

## One-time setup (exact clicks)

1. Create the OAuth app: <https://github.com/settings/developers> →
   **OAuth Apps → New OAuth App**
   - Application name: `Data AI Mentor Agent Channel`
   - Homepage URL: your private host URL (below)
   - Authorization callback URL: `<private-host>/auth/github/callback`
   - Register → **Generate a new client secret**. Copy Client ID +
     secret into the host env (never chat/repo).
2. Create the server token: <https://github.com/settings/personal-access-tokens/new>
   → fine-grained, repository access = only
   `dataaimentor-content-platform`, permissions Contents: Read and
   write, Issues: Read and write. Copy into host env `GITHUB_TOKEN`.
3. Set env on the host (see `.env` example in
   `deploy/channel/docker-compose.yml`):
   `GITHUB_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_SECRET`,
   `CHANNEL_SESSION_SECRET` (long random string),
   `GITHUB_OAUTH_REDIRECT_URI=<private-host>/auth/github/callback`,
   `CHANNEL_ALLOWED_GITHUB_USERS=dataaimentor`, `GITHUB_TOKEN`,
   `CHANNEL_COOKIE_SECURE=1` (behind HTTPS).

## Deploy options (free / open-source)

- **Your PC + Cloudflare Tunnel (recommended, free):** run the server
  locally, expose with `cloudflared tunnel --url http://127.0.0.1:8765`
  (quick tunnel URL changes; a named tunnel + your domain is stable).
  Optionally put Cloudflare Access in front as a second gate. PC must
  stay on while you use it — same host can run the Meet voice bot.
- **Docker anywhere:** `docker compose -f deploy/channel/docker-compose.yml up -d`
  (env file `deploy/channel/.env`, gitignored).
- **Render / Fly.io free tiers:** workable but caveats — free web
  services sleep/cold-start, filesystem is ephemeral (fine: GitHub is
  the store), and you must set every env var in their dashboard.
  Callback URL must match the deployed HTTPS URL exactly.
- **Local only:** `PYTHONPATH=src python3 scripts/channel_web.py` →
  `http://127.0.0.1:8765/channel.html` (OAuth callback
  `http://127.0.0.1:8765/auth/github/callback`).

Legacy `CEO_CHANNEL_TOKEN` bearer auth still works for local/automation
use; it is not needed for normal CEO sign-in.
