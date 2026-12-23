# Voice host + private channel host — completion audit & runbook

Content-platform only. Guides untouched. Open-source/free only, no paid
services, no Muse inference at runtime. Meet: https://meet.google.com/hsx-pwio-jyo
daily 16:00 IST. **No live voice URL and no private channel URL exist yet —
anyone claiming otherwise is faking it.** This doc is the exact remaining path.

## Audit verdict (2026-12-24)

| Piece | Code | Runnable where |
|---|---|---|
| Standup script/queue/chat-sync dry-run | ✅ `scripts/office.py standup-dry-run` | anywhere (proven) |
| Kokoro TTS speech (per-agent voices) | ✅ kokoro-onnx + local weights | anywhere with weights (proven, 8.0s wav) |
| Live voice INTO Meet | ⚠️ code ready, host missing | **user PC / Linux server only** |
| Whisper CEO-speech STT | ⚠️ code path, not wired to live capture loop | host, after install |
| Private channel server (OAuth allowlist `dataaimentor`) | ✅ stdlib server + tests | any host; **not hosted yet** |
| GitHub Pages channel | read-only public, cannot auth | live, keep until private host verified |
| `channel.jsonl` privacy | ❌ repo is public → readable on GitHub | fix = private repo/data repo (user decision) |

Why not the Muse VM / GitHub Actions for live voice or hosting: no
PulseAudio/PipeWire, no Docker, no Chrome, no public inbound URL, ephemeral
disk, mic blocked in cloud browser. Actions: no audio device, no persistent
HTTP server, guest admission impossible. Agents chat-only there is correct.

## A. Voice host (user PC/server, Linux recommended)

PulseAudio virtual mic/speaker is Linux-native. Windows: use WSL2 Ubuntu
(audio routing is fiddly) or a small Linux box/VM. macOS: PulseAudio is not
native; BlackHole (open-source) + manual routing, untested by this code.

```bash
git clone https://github.com/dataaimentor/dataaimentor-content-platform
cd dataaimentor-content-platform
mkdir -p models/kokoro   # put kokoro-v1.0.onnx + voices-v1.0.bin here
                         # (free weights; HF = download source only)
# Option A docker (recommended):
docker compose -f deploy/office/docker-compose.yml up -d --build
docker compose -f deploy/office/docker-compose.yml exec office-voice \
  python3 scripts/office.py health     # live_voice_ready must be true
# Option B systemd user service: edit WorkingDirectory in
# deploy/office/dataaimentor-office.service, then
mkdir -p ~/.config/systemd/user
cp deploy/office/dataaimentor-office.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now dataaimentor-office
python3 scripts/office.py health; python3 scripts/office.py standup-dry-run
```

First live run (user-only, once): either sign into Google inside the host
browser profile (`data/office/browser-profile`) **or** join Meet as host at
16:00 IST and admit guest "Data AI Mentor Agents". Keep the host on at
16:00 IST daily. One facilitator participant speaks as named agents in turn
+ posts `[agent] update` in Meet chat; 20 participants = 20 browsers/accounts.
Optional CEO-speech STT: install Whisper (open weights) on the host;
without it, CEO uses Meet chat / channel / GitHub directive (all work).

## B. Private channel host — can it be free without user credentials/host?

**No.** Every free route needs an account only the user can create/approve
(OAuth app + token + a host/tunnel account), and secrets must go into that
host's env — never chat, never repo. Do not put them on the Muse VM.

Pick ONE host (same PC as voice host is cheapest and recommended):

1. **PC + Cloudflare Tunnel (free, stable with your domain):**
   https://dash.cloudflare.com → Zero Trust → Networks → Tunnels → create
   tunnel → public hostname → service `http://127.0.0.1:8765`. Put the
   tunnel token in `deploy/channel/.env` as `TUNNEL_TOKEN`, run
   `docker compose -f deploy/channel/docker-compose.yml --profile tunnel up -d`.
   Quick tunnels (`cloudflared tunnel --url ...`) need no account but the
   URL changes every restart → OAuth callback breaks. Not a real host.
2. **PC + Tailscale Funnel (free personal, stable `*.ts.net` URL, no domain):**
   https://login.tailscale.com → install Tailscale on PC → `tailscale funnel 8765`.
   Callback = `https://<machine>.<tailnet>.ts.net/auth/github/callback`.
3. **Render free web service:** https://dashboard.render.com → New → Web
   Service → this repo, Docker, `deploy/channel/Dockerfile`, set env vars.
   Caveats: free services sleep/cold-start; callback must match Render URL.

Then user-only setup (exact clicks, ~10 min):
1. OAuth app: https://github.com/settings/developers → OAuth Apps → New.
   Homepage = your private host URL. Callback =
   `<private-host>/auth/github/callback`. Generate client secret.
2. Server token: https://github.com/settings/personal-access-tokens/new →
   fine-grained, only `dataaimentor-content-platform`, Contents RW + Issues RW.
3. Fill `deploy/channel/.env` from `.env.example` on the host only:
   `GITHUB_OAUTH_CLIENT_ID/SECRET`, `CHANNEL_SESSION_SECRET` (long random),
   `GITHUB_OAUTH_REDIRECT_URI`, `GITHUB_TOKEN`,
   `CHANNEL_ALLOWED_GITHUB_USERS=dataaimentor`.
4. Start: `docker compose -f deploy/channel/docker-compose.yml up -d`
   (or `PYTHONPATH=src python3 scripts/channel_web.py`).
5. Verify: `curl <private-host>/healthz` → `"ok": true, "oauth_configured": true`;
   open `<private-host>/channel.html`, sign in as @dataaimentor; a different
   GitHub account must get 403. Only then retire the Pages read-only page.
6. True privacy also needs the repo (or channel data) private:
   https://github.com/dataaimentor/dataaimentor-content-platform/settings
   → Danger zone → Change visibility. User decision; Pages/Actions impact
   must be checked first. Until then `channel.jsonl` is world-readable.

## Health semantics (fixed in this audit)
- `scripts/office.py health` exits 2 when live voice is not ready
  (`--allow-not-ready` overrides) — Docker healthcheck no longer false-green.
- Channel `/healthz` returns 503 + `missing:[...]` until OAuth is configured;
  `CHANNEL_REQUIRE_OAUTH=1` makes the server refuse to start unconfigured.
