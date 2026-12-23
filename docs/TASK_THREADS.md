# Agent task threads
Every task/CEO directive creates a thread in the common channel.
Dependent agents auto-join via dependency graph + keyword specialists +
department manager (`agent_channel/threads.py`). Agents talk/block/
resolve/verify inside the thread; manager routes blockers, CEO only
critical/>24h. Channel UI: 🧵 thread filter. Standup minutes include
open thread summary. Seed pending: `python3 scripts/seed_task_threads.py`
(idempotent, also syncs `dashboard/channel.jsonl` Pages fallback).
Channel fetch: raw GitHub (no custom headers = no CORS preflight),
retry x3, same-origin `channel.jsonl` fallback, error detail shown.
