"""The day's post: angle, ideas, keyword and caption, written from checked tools only."""
from __future__ import annotations

import json
import os
import random
import re
import urllib.request
from datetime import date
from typing import Any, Callable

from content_platform.ai_playbook import HISTORY_PATH
from content_platform.ai_playbook.research import load_config

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
# Owner rule (MODEL_STRATEGY.md, 19 Dec 2026): entirely free models only.
FREE_CHAIN = [
    ("openrouter", "google/gemma-4-31b-it:free"),
    ("groq", "openai/gpt-oss-120b"),
    ("openrouter", "z-ai/glm-5.3:free"),
    ("openrouter", "openrouter/free"),
    ("groq", "llama-3.3-70b-versatile"),
]
Chat = Callable[[str, str], str]

# No income promises (owner rule), no invented prices, no get-rich framing.
BANNED = re.compile(
    r"(₹|\$|rs\.?\s?\d|\b\d[\d,]*\s?(k|lakh|lakhs|crore|per month|/month|a month)\b|"
    r"\bearn(s|ing)?\b|\bpassive income\b|\bguarantee|\bget rich\b|\bmillionaire\b|\bsix[- ]figure|"
    r"\bovernight\b|\beasy money\b)", re.I)
KEYWORD_RE = re.compile(r"^[A-Z][A-Z0-9]{2,11}$")


class PostError(ValueError):
    """The draft breaks a rule; the day is skipped rather than posting it."""


def load_history() -> dict[str, Any]:
    if HISTORY_PATH.exists():
        return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    return {"posts": [], "looks": []}


def save_history(hist: dict[str, Any]) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_PATH.write_text(json.dumps(hist, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pick_angle(hist: dict[str, Any], day: date, seed: str = "") -> str:
    cfg = load_config()
    used = {p["angle"] for p in hist.get("posts", [])}
    free = [a for a in cfg["angles"] if a not in used]
    if not free:  # every angle used once: reuse the oldest, tools and ideas still differ
        order = [p["angle"] for p in hist["posts"]]
        free = sorted(cfg["angles"], key=lambda a: order.index(a) if a in order else -1)[:5]
    return random.Random(day.isoformat() + seed).choice(free)


def model_chain() -> list[tuple[str, str]]:
    override = os.environ.get("AI_PLAYBOOK_MODEL", "").strip()
    if override and (override.endswith(":free") or override == "openrouter/free"):
        return [("openrouter", override)] + FREE_CHAIN
    return list(FREE_CHAIN)


def _call(provider: str, model: str, system: str, user: str) -> str:
    key = os.environ.get("OPENROUTER_API_KEY" if provider == "openrouter" else "GROQ_API_KEY", "").strip()
    if not key:
        raise PostError(f"no {provider} key")
    body = {"model": model, "temperature": 0.8,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if provider == "groq":
        body["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(OPENROUTER_URL if provider == "openrouter" else GROQ_URL,
                                 data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=150) as resp:
        data = json.loads(resp.read())
    text = data["choices"][0]["message"]["content"] or ""
    if not text.strip():
        raise PostError(f"{model} returned nothing")
    return text


def free_chat(system: str, user: str) -> str:
    """First free model that answers. Which one wrote the post is printed for the run log."""
    errors = []
    for provider, model in model_chain():
        try:
            text = _call(provider, model, system, user)
            print(f"ai_playbook: written by {provider}:{model}", flush=True)
            return text
        except Exception as exc:  # noqa: BLE001 - try the next free model
            errors.append(f"{provider}:{model}: {exc}")
    raise PostError("every free model failed: " + " | ".join(errors))


SYSTEM = """You write one Instagram post for @dataaimentor, an Indian Data & AI education account.
Format: "N AI businesses you can start" with the exact tools to use. Readers are Indian students,
job seekers and working people. Plain, friendly English. Return JSON only.
Rules:
- Use ONLY tools from the TOOLS list, spelled exactly as given. Each idea names 1 to 3 tools.
- If any NEW tools are listed, use at least one of them where it genuinely fits.
- Practical first steps anyone can take this week. Who pays, and one honest catch.
- Never promise income. No amounts of money, no prices, no "earn", no dates or statistics.
- No brand logos, no tagging accounts, no made-up facts about any tool."""


def build_prompt(angle: str, tools: list[dict[str, Any]], hist: dict[str, Any], n: int) -> str:
    recent = hist.get("posts", [])[-20:]
    used_ideas = sorted({i for p in recent for i in p.get("ideas", [])})[:80]
    used_kw = [p["keyword"] for p in hist.get("posts", [])]
    lines = []
    for t in tools:
        tag = "NEW" if t.get("fresh") else "tool"
        what = f" - {t['what']}" if t.get("what") else ""
        lines.append(f"- [{tag}] {t['name']} ({t['domain']}){what} tags: {', '.join(t.get('tags', []))}")
    return f"""ANGLE: {angle}
IDEAS: exactly {n}
TOOLS (checked today):
{chr(10).join(lines)}

Do not repeat these recent ideas: {json.dumps(used_ideas)}
Keyword must not be any of: {json.dumps(used_kw)}

JSON shape:
{{"title": "short cover promise, max 5 words, e.g. 'you can start this year'",
 "highlight": "one word from title to highlight",
 "keyword": "3-12 uppercase letters, the comment word, fits the angle, e.g. VOICEBIZ",
 "ideas": [{{"name": "idea in max 7 words", "short": "max 5 words", "tag": "one sentence why people need it",
   "who": "who pays, max 8 words", "steps": ["3 steps, each max 12 words"],
   "tools": ["exact tool names"], "watch": "one honest catch, one sentence"}}],
 "hook": "caption first line after the CTA, max 14 words",
 "guide_week": ["7 short day-by-day actions for a first week, each max 14 words"],
 "first_message": "a short polite first message to a possible client, max 45 words",
 "question": "one question to ask followers in the caption"}}"""


def validate(post: dict[str, Any], tools: list[dict[str, Any]], n: int, hist: dict[str, Any]) -> dict[str, Any]:
    names = {t["name"]: t for t in tools}
    lower = {k.lower(): k for k in names}
    ideas = post.get("ideas") or []
    if len(ideas) != n:
        raise PostError(f"wanted {n} ideas, got {len(ideas)}")
    kw = str(post.get("keyword", "")).upper().strip()
    if not KEYWORD_RE.match(kw) or kw in {p["keyword"] for p in hist.get("posts", [])}:
        raise PostError(f"bad or reused keyword {kw!r}")
    post["keyword"] = kw
    texts = [post.get("title", ""), post.get("hook", ""), post.get("first_message", ""),
             post.get("question", ""), *post.get("guide_week", [])]
    for idea in ideas:
        fixed = []
        for name in idea.get("tools") or []:
            key = lower.get(str(name).lower().strip())
            if not key:
                raise PostError(f"tool not on today's checked list: {name!r}")
            fixed.append(key)
        if not 1 <= len(fixed) <= 3:
            raise PostError(f"idea {idea.get('name')!r} names {len(fixed)} tools")
        idea["tools"] = fixed
        idea["steps"] = [str(s) for s in (idea.get("steps") or [])][:3]
        if len(idea["steps"]) != 3:
            raise PostError(f"idea {idea.get('name')!r} needs 3 steps")
        texts += [idea.get("name", ""), idea.get("tag", ""), idea.get("who", ""), idea.get("watch", ""),
                  *idea["steps"]]
    for t in texts:
        if BANNED.search(str(t)):
            raise PostError(f"income/price/date claim not allowed: {t!r}")
    if len(post.get("guide_week") or []) < 5:
        raise PostError("guide needs a first-week plan")
    if str(post.get("highlight", "")).lower() not in str(post.get("title", "")).lower():
        post["highlight"] = str(post.get("title", "")).split()[-1] if post.get("title") else ""
    order = list(dict.fromkeys(x for i in ideas for x in i["tools"]))  # first appearance, no repeats
    post["tools_used"] = [names[x] for x in order]
    return post


def write_post(day: date, tools: list[dict[str, Any]], hist: dict[str, Any],
               chat: Chat = free_chat, seed: str = "") -> dict[str, Any]:
    """seed keeps the reel and the every-other-day carousel on the same date apart."""
    cfg = load_config()
    lo, hi = cfg["ideas_per_post"]
    n = random.Random("n" + day.isoformat() + seed).randint(lo, hi)
    angle = pick_angle(hist, day, seed)
    prompt = build_prompt(angle, tools, hist, n)
    err = None
    for _ in range(3):
        raw = chat(SYSTEM, prompt + (f"\n\nYour last draft was rejected: {err}. Fix it." if err else ""))
        try:
            m = re.search(r"\{.*\}", raw, re.S)
            post = json.loads(m.group(0) if m else raw)
            post = validate(post, tools, n, hist)
            post.update(angle=angle, n=n, year=day.year, date=day.isoformat())
            return post
        except (PostError, json.JSONDecodeError, TypeError, AttributeError) as exc:
            err = str(exc)
    raise PostError(f"no valid draft after 3 tries: {err}")


def caption(post: dict[str, Any], carousel: bool = False) -> str:
    n, kw = post["n"], post["keyword"]
    swipe = "Swipe through all of them, then save this post. " if carousel else ""
    tools = ", ".join(t["name"] for t in post["tools_used"][:5])
    return (f"📘 Comment {kw} and I'll DM you the free starter guide PDF for all {n} ideas.\n\n"
            f"{post['hook']}\n\n"
            f"{n} AI businesses you can start in {post['year']}, with the exact tools: {tools}.\n"
            "No big budget and no get-rich-quick promises. Each idea has a first step you can take "
            "this week, who pays, and one thing to watch out for.\n\n"
            f"{post['question']} 👇\n\n"
            f"{swipe}Save this for later and follow @dataaimentor for more ways to build with Data & AI.\n\n"
            "#aibusiness #aitools #sidehustleindia #dataaimentor #buildwithai")
