"""Open-source self-hosted Meet facilitator prototype (dry-run default).

One bot participant -- display name ``Data AI Mentor Agents`` -- speaks
for all 20 named agents in turn and posts their updates to Meet chat
as ``[AgentName] update: ...``. Twenty real participants would mean
twenty browsers and twenty Google accounts, which is not feasible or
desirable; one facilitator bot with distinct Kokoro voices per agent
is the honest design.

Modes:

* **Dry-run (default):** generate the standup audio script (one turn
  per agent, distinct Kokoro voice names) + chat script, exercise the
  turn-taking queue, and report. Nothing joins a call, nothing speaks.
* **Live (``--live`` only):** Playwright Chromium guest-joins the Meet
  link, sets the bot name, keeps mic/camera off, waits for the host to
  admit it, then posts chat lines via DOM selectors with fallbacks.
  Spoken audio goes through a virtual microphone (PulseAudio null
  sink + FFmpeg); see ``virtual_mic_commands`` and
  ``docs/AUTONOMOUS_COMPANY.md``. Every step fails gracefully with a
  structured report -- Meet's DOM changes often, and a guest bot can
  always be left in the lobby by the host.

Speech hooks are free/open-source only and graceful when absent:
Kokoro (kokoro-onnx, local model files) for TTS and faster-whisper /
openai-whisper (local weights) for STT. No Muse inference, no paid
or prepaid API, no downloads are triggered by this module.

Daily standup: 16:00-16:30 IST from 2026-12-24, default link
https://meet.google.com/hsx-pwio-jyo (override with MEET_LINK env or
the ``meet_link`` argument).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import date as _date
from pathlib import Path
from typing import Any, Callable, Iterable

DEFAULT_MEET_LINK = "https://meet.google.com/hsx-pwio-jyo"
BOT_NAME = "Data AI Mentor Agents"
STANDUP_SCHEDULE = "daily 16:00-16:30 IST from 2026-12-24"
FACILITATOR = "facilitator"
CEO = "ceo"

# 20 agents, 20 distinct Kokoro voice names (one voice identity each).
AGENT_VOICES: tuple[tuple[str, str, str], ...] = (
    ("topic_scout", "TopicScout", "am_michael"),
    ("opportunity_scout", "OpportunityScout", "af_heart"),
    ("hook_agent", "HookAgent", "am_adam"),
    ("scriptwriter", "Scriptwriter", "af_bella"),
    ("fact_check", "FactCheckAgent", "am_eric"),
    ("visual_director", "VisualDirector", "af_nicole"),
    ("storyboard_agent", "StoryboardAgent", "am_liam"),
    ("uniqueness_agent", "UniquenessAgent", "af_sarah"),
    ("typography_agent", "TypographyAgent", "af_aoede"),
    ("palette_agent", "PaletteAgent", "af_kore"),
    ("motion_agent", "MotionAgent", "am_fenrir"),
    ("voice_agent", "VoiceAgent", "am_puck"),
    ("caption_cta", "CaptionCtaAgent", "bf_emma"),
    ("pdf_agent", "PdfAgent", "bm_george"),
    ("qa_critic", "QaCritic", "bf_isabella"),
    ("frame_qa_critic", "FrameQaCritic", "bm_lewis"),
    ("analytics_feedback", "AnalyticsFeedbackAgent", "af_alloy"),
    ("community_agent", "CommunityAgent", "af_jessica"),
    ("publisher_agent", "PublisherAgent", "am_onyx"),
    ("archivist_agent", "ArchivistAgent", "af_river"),
)
AGENT_IDS = tuple(a for a, _, _ in AGENT_VOICES)
VOICE_BY_AGENT = {a: v for a, _, v in AGENT_VOICES}
NAME_BY_AGENT = {a: n for a, n, _ in AGENT_VOICES}
FACILITATOR_VOICE = "am_michael"

PRIORITY_NORMAL = 0
PRIORITY_BLOCKER = 50
PRIORITY_CEO = 100


def meet_link(explicit: str | None = None) -> str:
    return explicit or os.environ.get("MEET_LINK") or DEFAULT_MEET_LINK


# ------------------------------------------------------------- turn queue
@dataclass
class Turn:
    agent: str
    text: str
    voice: str = FACILITATOR_VOICE
    kind: str = "update"  # update | blocker | ceo_interrupt | facilitator
    priority: int = PRIORITY_NORMAL
    chat: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"agent": self.agent,
                "name": NAME_BY_AGENT.get(self.agent, self.agent),
                "voice": self.voice, "kind": self.kind,
                "priority": self.priority, "text": self.text,
                "chat": self.chat or chat_line(self.agent, self.text)}


def chat_line(agent: str, text: str) -> str:
    name = NAME_BY_AGENT.get(agent, agent)
    label = "update" if agent in NAME_BY_AGENT else "note"
    return f"[{name}] {label}: {text}".strip()


class TurnQueue:
    """Turn-taking with interruption handling.

    * Normal agent turns speak in enqueue order.
    * A blocker turn jumps ahead of queued normal turns (priority).
    * A CEO interrupt pauses the queue: the CEO turn is next, and the
      queue stays ``paused`` until that turn is taken, so agents do
      not talk over the CEO. ``resume()`` also clears the pause.
    """

    def __init__(self, turns: Iterable[Turn] | None = None) -> None:
        self._turns: list[Turn] = []
        self._seq = 0
        self.paused = False
        self.current: Turn | None = None
        for turn in turns or []:
            self.enqueue_turn(turn)

    def enqueue(self, agent: str, text: str, *, kind: str = "update",
                voice: str | None = None,
                priority: int | None = None) -> Turn:
        if priority is None:
            priority = (PRIORITY_BLOCKER if kind == "blocker"
                        else PRIORITY_CEO if kind == "ceo_interrupt"
                        else PRIORITY_NORMAL)
        turn = Turn(agent=agent, text=text, kind=kind, priority=priority,
                    voice=voice or VOICE_BY_AGENT.get(agent, FACILITATOR_VOICE))
        return self.enqueue_turn(turn)

    def enqueue_turn(self, turn: Turn) -> Turn:
        self._seq += 1
        turn._seq = self._seq  # type: ignore[attr-defined]
        self._turns.append(turn)
        self._turns.sort(key=lambda t: (-t.priority,
                                        getattr(t, "_seq", 0)))
        return turn

    def blocker(self, agent: str, text: str) -> Turn:
        """Blocker jumps the queue (ahead of normal turns)."""
        return self.enqueue(agent, text, kind="blocker")

    def ceo_interrupt(self, text: str) -> Turn:
        """CEO interrupt: pause the queue, CEO speaks next."""
        self.paused = True
        return self.enqueue(CEO, text, kind="ceo_interrupt")

    def resume(self) -> None:
        self.paused = False

    def peek(self) -> Turn | None:
        return self._turns[0] if self._turns else None

    def next_turn(self) -> Turn | None:
        if not self._turns:
            self.current = None
            return None
        turn = self._turns.pop(0)
        self.current = turn
        if turn.kind == "ceo_interrupt":
            self.paused = False  # CEO has the floor; queue resumes after
        return turn

    # pop is the natural alias for callers/tests.
    pop = next_turn

    def drain(self) -> list[Turn]:
        out = []
        while True:
            turn = self.next_turn()
            if turn is None:
                return out
            out.append(turn)

    def __len__(self) -> int:
        return len(self._turns)

    def as_list(self) -> list[dict[str, Any]]:
        return [t.as_dict() for t in self._turns]


# ------------------------------------------------------------ script build
def _short(text: Any, limit: int = 320) -> str:
    cleaned = " ".join(str(text or "").split())
    return cleaned if len(cleaned) <= limit else cleaned[:limit - 1].rstrip() + "…"


def _standup_agent_rows(standup: Any) -> dict[str, dict[str, Any]]:
    """Agent rows from a standup dict / JSON path, keyed by agent id.

    Defensive: the standup module is a sibling build; if its shape
    changes or it is absent, agents report honestly with no update.
    """
    if standup is None:
        # Try the sibling generator defensively; never required.
        try:
            from content_platform.agent_channel import generate_standup
            standup = generate_standup(meet_link=meet_link())
        except Exception:
            return {}
    if isinstance(standup, (str, Path)):
        try:
            standup = json.loads(Path(standup).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    rows: dict[str, dict[str, Any]] = {}
    if isinstance(standup, dict):
        for row in standup.get("agents") or []:
            if isinstance(row, dict):
                agent_id = row.get("id") or row.get("agent")
                if agent_id:
                    rows[str(agent_id)] = row
    return rows


def build_standup_script(standup: Any = None, *, date: Any = None,
                         link: str | None = None) -> dict[str, Any]:
    """Audio turns + chat lines for the 20 agents (dry-run artefact)."""
    day = str(date)[:10] if date else _date.today().isoformat()
    if isinstance(standup, dict) and standup.get("date") and not date:
        day = str(standup["date"])[:10]
    rows = _standup_agent_rows(standup)
    action_items = []
    ceo_decisions = []
    if isinstance(standup, dict):
        action_items = [a for a in standup.get("action_items") or []
                        if isinstance(a, dict)]
        ceo_decisions = [c for c in standup.get("ceo_decisions") or []
                         if isinstance(c, dict)]

    queue = TurnQueue()
    queue.enqueue(
        FACILITATOR,
        f"Daily standup for {day}, four P M India time. "
        f"Twenty agents reporting through one facilitator bot. "
        f"Meet: {meet_link(link)}. {len(action_items)} action item(s), "
        f"{len(ceo_decisions)} critical CEO decision(s).",
        kind="facilitator")
    agents: list[dict[str, Any]] = []
    for agent_id, name, voice in AGENT_VOICES:
        row = rows.get(agent_id, {})
        today = _short(row.get("today") or row.get("update")
                       or "No channel update recorded; running today's "
                          "pipeline stage.", 200)
        blockers = row.get("blockers") or []
        blocker_text = _short(blockers[0], 140) if blockers else "No blockers."
        needs = row.get("needs") or []
        need_text = _short(needs[0], 120) if needs else "No needs."
        spoken = _short(f"{name}. Today: {today} Blocker: {blocker_text} "
                        f"Need: {need_text}", 420)
        chat = chat_line(agent_id, _short(
            f"{today} Blocker: {blocker_text} Need: {need_text}", 300))
        kind = "blocker" if blockers else "update"
        # Agent order is preserved: blockers inside the script keep
        # roster order; live interruptions use TurnQueue.blocker().
        turn = Turn(agent=agent_id, text=spoken, voice=voice,
                    kind=kind, priority=PRIORITY_NORMAL, chat=chat)
        queue.enqueue_turn(turn)
        agents.append({"agent": agent_id, "name": name, "voice": voice,
                       "today": today, "blockers": list(blockers),
                       "needs": list(needs)})
    for item in action_items:
        owner = str(item.get("owner") or "analytics_feedback")
        queue.enqueue(
            FACILITATOR,
            f"Action for {NAME_BY_AGENT.get(owner, owner)}: "
            f"{_short(item.get('action'), 200)} "
            f"Deadline {item.get('deadline') or 'next standup'}.",
            kind="facilitator")
    queue.enqueue(
        FACILITATOR,
        "Standup complete. Action items are created and claimed in the "
        "agent channel and verified at tomorrow's standup. "
        "Only critical blockers go to the CEO.",
        kind="facilitator")

    turns = [t.as_dict() for t in queue.drain()]
    return {
        "dry_run": True,
        "date": day,
        "schedule": STANDUP_SCHEDULE,
        "meet_link": meet_link(link),
        "bot_name": BOT_NAME,
        "agents": agents,
        "agent_count": len(agents),
        "turns": turns,
        "audio_script": [{"agent": t["agent"], "voice": t["voice"],
                          "text": t["text"]} for t in turns],
        "chat_messages": [t["chat"] for t in turns],
        "action_items": action_items,
        "ceo_decisions": ceo_decisions,
        "notes": [
            "One bot participant speaks as the 20 named agents in turn; "
            "20 participants would need 20 browsers/accounts (not feasible).",
            "Dry-run: nothing joined the Meet call and nothing was spoken.",
            "Live join needs the host to admit the guest bot.",
        ],
    }


def generate_dry_run(standup: Any = None, **kwargs: Any) -> dict[str, Any]:
    return build_standup_script(standup, **kwargs)


# --------------------------------------------------------------- STT / TTS
def transcribe_audio(audio_path: str | Path | None, *,
                     backend: str = "auto",
                     model_size: str = "tiny") -> dict[str, Any]:
    """Whisper STT hook (faster-whisper, then openai-whisper).

    Local open-source weights only; graceful ``unavailable`` when the
    package, the weights, or the audio file are missing. Never raises,
    never downloads on its own behalf beyond the library's own cache
    behaviour when the operator installed it.
    """
    if backend == "none":
        return {"status": "unavailable", "backend": None, "text": "",
                "reason": "STT disabled (backend=none)"}
    if not audio_path or not Path(audio_path).exists():
        return {"status": "unavailable", "backend": None, "text": "",
                "reason": f"audio file not found: {audio_path}"}
    if backend in {"auto", "faster-whisper"}:
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except Exception as exc:
            if backend == "faster-whisper":
                return {"status": "unavailable", "backend": "faster-whisper",
                        "text": "", "reason": f"faster-whisper not installed "
                                              f"({exc.__class__.__name__})"}
        else:
            try:
                model = WhisperModel(model_size, device="cpu",
                                     compute_type="int8")
                segments, _info = model.transcribe(str(audio_path))
                text = " ".join(s.text.strip() for s in segments).strip()
                return {"status": "ok", "backend": "faster-whisper",
                        "text": text, "reason": "local faster-whisper"}
            except Exception as exc:
                return {"status": "unavailable", "backend": "faster-whisper",
                        "text": "", "reason": f"faster-whisper failed: {exc}"}
    if backend in {"auto", "openai-whisper", "whisper"}:
        try:
            import whisper  # type: ignore
        except Exception as exc:
            return {"status": "unavailable", "backend": "openai-whisper",
                    "text": "", "reason": f"openai-whisper not installed "
                                          f"({exc.__class__.__name__}); "
                                          "install faster-whisper or "
                                          "openai-whisper locally"}
        try:
            model = whisper.load_model(model_size)
            result = model.transcribe(str(audio_path))
            return {"status": "ok", "backend": "openai-whisper",
                    "text": str(result.get("text") or "").strip(),
                    "reason": "local openai-whisper"}
        except Exception as exc:
            return {"status": "unavailable", "backend": "openai-whisper",
                    "text": "", "reason": f"openai-whisper failed: {exc}"}
    return {"status": "unavailable", "backend": backend, "text": "",
            "reason": f"unknown STT backend {backend!r}"}


def synthesize_turn(text: str, voice: str, out_path: str | Path) -> dict[str, Any]:
    """Kokoro TTS for one turn; graceful when Kokoro is unavailable."""
    try:
        from kokoro_onnx import Kokoro  # type: ignore
    except Exception as exc:
        return {"status": "unavailable", "file": None,
                "reason": f"kokoro-onnx not installed "
                          f"({exc.__class__.__name__}); script is ready "
                          "for a free local Kokoro run"}
    model = os.environ.get("KOKORO_MODEL", "kokoro-v1.0.onnx")
    voices = os.environ.get("KOKORO_VOICES", "voices-v1.0.bin")
    if not Path(model).exists() or not Path(voices).exists():
        return {"status": "unavailable", "file": None,
                "reason": "Kokoro model/voices files not found locally "
                          "(set KOKORO_MODEL/KOKORO_VOICES); not downloading"}
    try:
        import soundfile as sf  # type: ignore
    except Exception:
        return {"status": "unavailable", "file": None,
                "reason": "soundfile not installed; cannot write WAV"}
    try:
        kokoro = Kokoro(model, voices)
        samples, sample_rate = kokoro.create(text, voice=voice, speed=1.0,
                                             lang="en-us")
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), samples, sample_rate)
        return {"status": "ok", "file": str(out), "voice": voice,
                "reason": "local kokoro-onnx"}
    except Exception as exc:
        return {"status": "unavailable", "file": None,
                "reason": f"Kokoro synthesis failed: {exc}"}


def synthesize_script(script: dict[str, Any],
                      out_dir: str | Path) -> dict[str, Any]:
    """Render every turn to WAV when Kokoro is present, else report."""
    out = Path(out_dir)
    files: list[str] = []
    for i, turn in enumerate(script.get("audio_script") or []):
        result = synthesize_turn(turn["text"], turn.get("voice",
                                                        FACILITATOR_VOICE),
                                 out / f"{i:02d}-{turn['agent']}.wav")
        if result["status"] != "ok":
            return {"status": "unavailable", "files": files,
                    "reason": result["reason"]}
        files.append(result["file"])
    return {"status": "ok", "files": files, "reason": "local kokoro-onnx"}


# ------------------------------------------------------------ virtual mic
def virtual_mic_commands(wav_path: str | Path | None = None, *,
                         sink_name: str = "meet_agents") -> list[list[str]]:
    """PulseAudio null-sink + FFmpeg virtual-microphone commands.

    Create a null sink, point Chromium's microphone at its monitor
    source (``<sink>.monitor``), and play each Kokoro WAV into the
    sink with FFmpeg so Meet hears the agent voices. Commands are
    returned, not executed, unless the live facilitator is asked to.
    """
    commands = [
        ["pactl", "load-module", "module-null-sink",
         f"sink_name={sink_name}",
         "sink_properties=device.description=MeetAgents"],
        ["pactl", "set-default-source", f"{sink_name}.monitor"],
    ]
    if wav_path:
        commands.append(
            ["ffmpeg", "-re", "-i", str(wav_path),
             "-f", "pulse", "-device", sink_name, "MeetAgents"])
    commands.append(["pactl", "unload-module", "module-null-sink"])
    return commands


# --------------------------------------------------------- live Meet join
# DOM selectors with fallbacks. Meet's markup changes often and varies
# by locale/account; every lookup tries several shapes and the whole
# live path reports the step it reached instead of raising.
NAME_INPUT_SELECTORS = (
    "input[aria-label='Your name']",
    "input[placeholder='Your name']",
    "input[type='text']",
)
MUTE_SELECTORS = (
    "button[aria-label*='Turn off microphone' i]",
    "button[aria-label*='Mute' i]",
    "[data-is-muted='false'][aria-label*='microphone' i]",
)
CAMERA_SELECTORS = (
    "button[aria-label*='Turn off camera' i]",
    "button[aria-label*='camera' i]",
)
JOIN_SELECTORS = (
    "button:has-text('Ask to join')",
    "button:has-text('Join now')",
    "button:has-text('Join')",
)
CHAT_BUTTON_SELECTORS = (
    "button[aria-label*='Chat with everyone' i]",
    "button[aria-label*='chat' i]",
)
CHAT_INPUT_SELECTORS = (
    "textarea[aria-label*='Send a message' i]",
    "textarea[placeholder*='Send a message' i]",
    "div[contenteditable='true'][aria-label*='message' i]",
    "textarea",
)


def _first_visible(page: Any, selectors: Iterable[str],
                   timeout_ms: int = 3000) -> Any | None:
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            locator.wait_for(state="visible", timeout=timeout_ms)
            return locator
        except Exception:
            continue
    return None


@dataclass
class MeetFacilitator:
    """Dry-run by default; ``live=True`` is the only way it joins."""

    link: str | None = None
    bot_name: str = BOT_NAME
    live: bool = False
    headless: bool = False
    admit_timeout_seconds: int = 300
    sink_name: str = "meet_agents"
    _queue: TurnQueue = field(default_factory=TurnQueue)

    @property
    def meet_url(self) -> str:
        return meet_link(self.link)

    def run(self, script: dict[str, Any] | None = None, *,
            standup: Any = None,
            audio_dir: str | Path | None = None) -> dict[str, Any]:
        script = script or build_standup_script(standup, link=self.meet_url)
        if not self.live:
            return {"status": "dry_run", "live": False,
                    "meet_link": self.meet_url, "bot_name": self.bot_name,
                    "schedule": STANDUP_SCHEDULE,
                    "agent_count": script["agent_count"],
                    "chat_messages": script["chat_messages"],
                    "audio_script": script["audio_script"],
                    "script": script,
                    "reason": "dry-run default: nothing joined the call; "
                              "pass live=True / --live to guest-join"}
        return self._run_live(script, audio_dir=audio_dir)

    def _run_live(self, script: dict[str, Any], *,
                  audio_dir: str | Path | None = None) -> dict[str, Any]:
        report: dict[str, Any] = {
            "status": "error", "live": True, "meet_link": self.meet_url,
            "bot_name": self.bot_name, "step": "import_playwright",
            "posted_chat": [], "spoken": [],
            "host_admit_note": "A guest bot waits in the lobby until the "
                               "host admits it; if nobody admits "
                               f"'{self.bot_name}', nothing is posted.",
        }
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except Exception as exc:
            report["reason"] = (f"playwright not installed "
                                f"({exc.__class__.__name__}); run "
                                "`pip install playwright && "
                                "playwright install chromium`")
            return report
        try:
            with sync_playwright() as pw:
                report["step"] = "launch_chromium"
                browser = pw.chromium.launch(
                    headless=self.headless,
                    args=["--use-fake-ui-for-media-stream",
                          "--use-fake-device-for-media-stream",
                          "--autoplay-policy=no-user-gesture-required"])
                context = browser.new_context(
                    permissions=["microphone", "camera"])
                page = context.new_page()
                report["step"] = "open_meet_link"
                page.goto(self.meet_url, wait_until="domcontentloaded",
                          timeout=60_000)
                page.wait_for_timeout(3000)

                report["step"] = "set_name"
                name_input = _first_visible(page, NAME_INPUT_SELECTORS)
                if name_input is not None:
                    name_input.fill(self.bot_name)

                report["step"] = "mute_and_camera_off"
                for selectors in (MUTE_SELECTORS, CAMERA_SELECTORS):
                    button = _first_visible(page, selectors, timeout_ms=2000)
                    if button is not None:
                        try:
                            button.click(timeout=2000)
                        except Exception:
                            pass

                report["step"] = "ask_to_join"
                join = _first_visible(page, JOIN_SELECTORS, timeout_ms=5000)
                if join is None:
                    report["reason"] = ("join button not found; Meet DOM "
                                        "may have changed or sign-in is "
                                        "required")
                    browser.close()
                    return report
                join.click(timeout=5000)

                report["step"] = "wait_host_admit"
                chat_button = _first_visible(
                    page, CHAT_BUTTON_SELECTORS,
                    timeout_ms=self.admit_timeout_seconds * 1000)
                if chat_button is None:
                    report["status"] = "not_admitted"
                    report["reason"] = ("host did not admit the bot within "
                                        f"{self.admit_timeout_seconds}s")
                    browser.close()
                    return report
                chat_button.click(timeout=5000)
                page.wait_for_timeout(1000)

                report["step"] = "post_chat_and_speak"
                for turn in script.get("turns") or []:
                    chat_input = _first_visible(page, CHAT_INPUT_SELECTORS,
                                                timeout_ms=5000)
                    if chat_input is None:
                        report["reason"] = "chat input not found"
                        break
                    chat_input.click(timeout=3000)
                    chat_input.fill(turn["chat"])
                    page.keyboard.press("Enter")
                    report["posted_chat"].append(turn["chat"])
                    if audio_dir:
                        wav = Path(audio_dir) / f"{turn['agent']}.wav"
                        if wav.exists():
                            spoken = self._speak_wav(wav)
                            report["spoken"].append(
                                {"agent": turn["agent"], **spoken})
                    page.wait_for_timeout(800)
                report["status"] = "ok" if report["posted_chat"] else "error"
                report["step"] = "done"
                browser.close()
                return report
        except Exception as exc:  # live path never raises into the loop
            report["reason"] = f"{report['step']} failed: {exc}"
            return report

    def _speak_wav(self, wav_path: Path) -> dict[str, Any]:
        """Play one WAV into the PulseAudio null sink (virtual mic)."""
        command = virtual_mic_commands(wav_path, sink_name=self.sink_name)[2]
        try:
            proc = subprocess.run(command, capture_output=True, text=True,
                                  timeout=120)
            return {"status": "ok" if proc.returncode == 0 else "error",
                    "command": command,
                    "reason": (proc.stderr or "")[-500:]}
        except Exception as exc:
            return {"status": "unavailable", "command": command,
                    "reason": f"ffmpeg/PulseAudio unavailable: {exc}"}


def facilitator_from_env(live: bool = False) -> MeetFacilitator:
    return MeetFacilitator(link=os.environ.get("MEET_LINK"), live=live)


# ------------------------------------------------------------ MCP tools
# The facilitator as MCP-callable tools, so agents (via the repo's
# Python MCP server or any MCP client) can drive the meeting:
# meet_join, meet_speak, meet_chat_post, meet_chat_read,
# meet_listen_transcript, meet_present, meet_leave (+ meet_events).
# Dry-run is the default session mode; live guest mode reuses the
# Playwright join above and keeps the page handle for chat/present.
# Every tool returns a structured dict and never raises into the MCP
# transport. Participant/speaker activity is kept in an events log,
# and minutes/action items extracted from the transcript are posted
# into the common agent channel when it is importable.

PRESENT_SELECTORS = (
    "button[aria-label*='Present now' i]",
    "button[aria-label*='present' i]",
    "button:has-text('Present now')",
)
LEAVE_SELECTORS = (
    "button[aria-label*='Leave call' i]",
    "button[aria-label*='leave' i]",
)
_LABEL_AHEAD = r"(?=\s+(?:action(?: item)?|todo|to-do|decision|blocker)\s*[:\-]|$)"
_ACTION_RE = re.compile(
    r"(?:action(?: item)?|todo|to-do)\s*[:\-]\s*"
    r"(?:@?([A-Za-z][A-Za-z0-9_]*)\s*[:\-]?\s*)?(.*?)" + _LABEL_AHEAD, re.I)
_DECISION_RE = re.compile(
    r"decision\s*[:\-]\s*(.*?)" + _LABEL_AHEAD, re.I)
_BLOCKER_RE = re.compile(
    r"blocker\s*[:\-]\s*(.*?)" + _LABEL_AHEAD, re.I)
_SPEAKER_RE = re.compile(r"^\[?([A-Za-z][A-Za-z0-9_ ]*?)\]?\s*"
                         r"(?:update|note)?\s*[:\-]\s*(.*)$")


def _resolve_agent(name: str | None) -> str:
    """Agent id from an id, display name, or @mention; else facilitator."""
    if not name:
        return FACILITATOR
    cleaned = str(name).strip().lstrip("@")
    if cleaned in NAME_BY_AGENT or cleaned in {FACILITATOR, CEO}:
        return cleaned
    for agent_id, display in NAME_BY_AGENT.items():
        if cleaned.lower() in {display.lower(), agent_id.replace("_", " ")}:
            return agent_id
    return cleaned


class MeetSession:
    """Stateful meeting session behind the MCP tools.

    Dry-run: join/speak/chat/present/leave are simulated and logged,
    nothing touches a real call. Live: Playwright guest-join (host
    must admit), then chat/present/leave act on the kept page handle;
    speak synthesises Kokoro WAVs into the virtual mic when audio is
    configured. All failures are structured results, never raises.
    """

    def __init__(self, *, live: bool = False, link: str | None = None,
                 bot_name: str = BOT_NAME, headless: bool = False,
                 admit_timeout_seconds: int = 300,
                 audio_dir: str | Path | None = None) -> None:
        self.facilitator = MeetFacilitator(
            link=link, bot_name=bot_name, live=live, headless=headless,
            admit_timeout_seconds=admit_timeout_seconds)
        self.live = live
        self.audio_dir = Path(audio_dir) if audio_dir else None
        self.joined = False
        self.host_admission = "not_joined"
        self.chat_log: list[dict[str, Any]] = []
        self.transcript: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.participants: list[str] = []
        self.presented: list[dict[str, Any]] = []
        self.queue = TurnQueue()
        self._pw: Any = None
        self._browser: Any = None
        self._page: Any = None

    # -- events ------------------------------------------------------
    def _event(self, kind: str, **fields: Any) -> dict[str, Any]:
        from datetime import datetime, timezone
        event = {"ts": datetime.now(timezone.utc).isoformat()
                 .replace("+00:00", "Z"), "event": kind, **fields}
        self.events.append(event)
        return event

    # -- tools -------------------------------------------------------
    def meet_join(self, *, standup: Any = None) -> dict[str, Any]:
        if self.joined:
            return {"status": "already_joined", "dry_run": not self.live,
                    "meet_link": self.facilitator.meet_url,
                    "bot_name": self.facilitator.bot_name,
                    "host_admission": self.host_admission}
        if not self.live:
            self.joined = True
            self.host_admission = "simulated_dry_run"
            self.participants = [self.facilitator.bot_name]
            self._event("participant_joined",
                        participant=self.facilitator.bot_name, dry_run=True)
            self._event("host_admission", status=self.host_admission)
            script = build_standup_script(
                standup, link=self.facilitator.meet_url)
            return {"status": "joined", "dry_run": True,
                    "meet_link": self.facilitator.meet_url,
                    "bot_name": self.facilitator.bot_name,
                    "schedule": STANDUP_SCHEDULE,
                    "host_admission": self.host_admission,
                    "agent_count": script["agent_count"],
                    "reason": "dry-run: simulated join; live mode "
                              "guest-joins and waits for host admission"}
        return self._live_join()

    def _live_join(self) -> dict[str, Any]:
        report: dict[str, Any] = {
            "status": "error", "dry_run": False,
            "meet_link": self.facilitator.meet_url,
            "bot_name": self.facilitator.bot_name,
            "host_admission": "pending",
            "host_admit_note": "Guest bot waits in the lobby until the "
                               "host admits it."}
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except Exception as exc:
            report["reason"] = (f"playwright not installed "
                                f"({exc.__class__.__name__}); pip install "
                                "playwright && playwright install chromium")
            self._event("join_failed", reason=report["reason"])
            return report
        try:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(
                headless=self.facilitator.headless,
                args=["--use-fake-ui-for-media-stream",
                      "--use-fake-device-for-media-stream",
                      "--autoplay-policy=no-user-gesture-required"])
            context = self._browser.new_context(
                permissions=["microphone", "camera"])
            self._page = context.new_page()
            self._page.goto(self.facilitator.meet_url,
                            wait_until="domcontentloaded", timeout=60_000)
            self._page.wait_for_timeout(3000)
            name_input = _first_visible(self._page, NAME_INPUT_SELECTORS)
            if name_input is not None:
                name_input.fill(self.facilitator.bot_name)
            for selectors in (MUTE_SELECTORS, CAMERA_SELECTORS):
                button = _first_visible(self._page, selectors,
                                        timeout_ms=2000)
                if button is not None:
                    try:
                        button.click(timeout=2000)
                    except Exception:
                        pass
            join = _first_visible(self._page, JOIN_SELECTORS,
                                  timeout_ms=5000)
            if join is None:
                report["reason"] = ("join button not found; Meet DOM may "
                                    "have changed or sign-in is required")
                self._event("join_failed", reason=report["reason"])
                self.meet_leave()
                return report
            join.click(timeout=5000)
            self._event("host_admission", status="pending",
                        participant=self.facilitator.bot_name)
            chat_button = _first_visible(
                self._page, CHAT_BUTTON_SELECTORS,
                timeout_ms=self.facilitator.admit_timeout_seconds * 1000)
            if chat_button is None:
                self.host_admission = "not_admitted"
                report.update(status="not_admitted",
                              host_admission="not_admitted",
                              reason="host did not admit the bot within "
                                     f"{self.facilitator.admit_timeout_seconds}s")
                self._event("host_admission", status="not_admitted")
                self.meet_leave()
                return report
            chat_button.click(timeout=5000)
            self._page.wait_for_timeout(1000)
            self.joined = True
            self.host_admission = "admitted"
            self.participants = [self.facilitator.bot_name]
            self._event("participant_joined",
                        participant=self.facilitator.bot_name, dry_run=False)
            self._event("host_admission", status="admitted")
            return {**report, "status": "joined",
                    "host_admission": "admitted"}
        except Exception as exc:
            report["reason"] = f"live join failed: {exc}"
            self._event("join_failed", reason=report["reason"])
            self.meet_leave()
            return report

    def meet_speak(self, agent: str, text: str, *,
                   post_chat: bool = True) -> dict[str, Any]:
        agent_id = _resolve_agent(agent)
        voice = VOICE_BY_AGENT.get(agent_id, FACILITATOR_VOICE)
        turn = self.queue.enqueue(agent_id, text)
        self._event("speaker_started", agent=agent_id, voice=voice)
        result: dict[str, Any] = {
            "status": "ok", "dry_run": not self.live, "agent": agent_id,
            "name": NAME_BY_AGENT.get(agent_id, agent_id), "voice": voice,
            "text": text, "chat": chat_line(agent_id, text),
            "queued": len(self.queue)}
        self.transcript.append({"speaker": agent_id, "text": text,
                                "source": "meet_speak"})
        if self.live and self.audio_dir is not None:
            wav = self.audio_dir / f"{agent_id}.wav"
            synth = synthesize_turn(text, voice, wav)
            result["tts"] = synth
            if synth["status"] == "ok" and self.joined:
                result["spoken"] = self.facilitator._speak_wav(wav)
            elif synth["status"] != "ok":
                result["status"] = "chat_only"
                result["reason"] = synth["reason"]
        if post_chat:
            result["chat_post"] = self.meet_chat_post(
                message=result["chat"], agent=agent_id)
        self._event("speaker_finished", agent=agent_id, voice=voice)
        return result

    def meet_chat_post(self, message: str | None = None, *,
                       agent: str | None = None,
                       text: str | None = None) -> dict[str, Any]:
        body = message or (chat_line(_resolve_agent(agent), text or "")
                           if text else "")
        if not body.strip():
            return {"status": "error", "reason": "empty chat message"}
        entry = {"agent": _resolve_agent(agent) if agent else FACILITATOR,
                 "message": body}
        posted_live = False
        reason = None
        if self.live and self._page is not None and self.joined:
            try:
                chat_input = _first_visible(self._page,
                                            CHAT_INPUT_SELECTORS,
                                            timeout_ms=5000)
                if chat_input is None:
                    reason = "chat input not found (Meet DOM changed?)"
                else:
                    chat_input.click(timeout=3000)
                    chat_input.fill(body)
                    self._page.keyboard.press("Enter")
                    posted_live = True
            except Exception as exc:
                reason = f"live chat post failed: {exc}"
        self.chat_log.append(entry)
        self._event("chat_posted", **entry, live=posted_live)
        return {"status": "ok" if (posted_live or not self.live)
                else "error",
                "dry_run": not self.live, "posted_live": posted_live,
                **entry, **({"reason": reason} if reason else {})}

    def meet_chat_read(self, *, since: int = 0,
                       limit: int | None = None) -> dict[str, Any]:
        messages = self.chat_log[max(0, since):]
        if limit is not None:
            messages = messages[-limit:] if limit > 0 else []
        self._event("chat_read", count=len(messages))
        return {"status": "ok", "dry_run": not self.live,
                "messages": messages, "total": len(self.chat_log),
                "note": "live Meet chat DOM scraping is best-effort; "
                        "this returns the session chat log"}

    def meet_listen_transcript(self, *, audio_path: str | None = None,
                               text: str | None = None,
                               speaker: str | None = None,
                               backend: str = "auto") -> dict[str, Any]:
        """Append heard speech (STT or supplied caption) + return log."""
        added: dict[str, Any] | None = None
        stt: dict[str, Any] | None = None
        if text:
            added = {"speaker": _resolve_agent(speaker), "text": text,
                     "source": "caption"}
            self.transcript.append(added)
        elif audio_path:
            stt = transcribe_audio(audio_path, backend=backend)
            if stt["status"] == "ok" and stt["text"]:
                added = {"speaker": _resolve_agent(speaker),
                         "text": stt["text"], "source": stt["backend"]}
                self.transcript.append(added)
        if added:
            self._event("transcript_segment", **added)
        return {"status": "ok" if (added or not audio_path)
                else "unavailable",
                "dry_run": not self.live, "added": added, "stt": stt,
                "transcript": list(self.transcript),
                "text": "\n".join(
                    f"[{NAME_BY_AGENT.get(t['speaker'], t['speaker'])}] "
                    f"{t['text']}" for t in self.transcript)}

    def meet_present(self, *, board_html: str | None = None,
                     board_file: str | None = None,
                     title: str = "Standup board") -> dict[str, Any]:
        """Share the standup board. Dry-run records it; live clicks
        Present and tries the tab/file picker, else graceful."""
        board: dict[str, Any] = {"title": title}
        if board_file:
            path = Path(board_file)
            board["file"] = str(path)
            board["exists"] = path.exists()
            if path.exists() and board_html is None:
                try:
                    board_html = path.read_text(encoding="utf-8",
                                                errors="replace")[:200_000]
                except OSError:
                    board_html = None
        if board_html:
            match = re.search(r"<title>(.*?)</title>", board_html,
                              re.I | re.S)
            if match:
                board["title"] = " ".join(match.group(1).split()) or title
            board["html_bytes"] = len(board_html.encode("utf-8"))
        if not board_html and not board_file:
            return {"status": "error",
                    "reason": "meet_present needs board_html or board_file"}
        if not self.live:
            self.presented.append(board)
            self._event("presented", **board, dry_run=True)
            return {"status": "presented", "dry_run": True, **board,
                    "reason": "dry-run: board recorded, not shared; live "
                              "mode clicks Present now and shares the tab"}
        if not self.joined or self._page is None:
            return {"status": "error", "dry_run": False, **board,
                    "reason": "not joined/admitted; cannot present"}
        try:
            button = _first_visible(self._page, PRESENT_SELECTORS,
                                    timeout_ms=5000)
            if button is None:
                return {"status": "unavailable", "dry_run": False, **board,
                        "reason": "Present button not found (Meet DOM "
                                  "changed or presenting disabled)"}
            button.click(timeout=5000)
            self._page.wait_for_timeout(1500)
            # Tab/file picker is OS-level in Chromium; a headless guest
            # usually cannot complete it. Report honestly.
            self.presented.append(board)
            self._event("presented", **board, dry_run=False)
            return {"status": "present_clicked", "dry_run": False, **board,
                    "reason": "Present now clicked; completing the "
                              "tab/file picker needs a headed Chromium "
                              "with the board tab open (see docs)"}
        except Exception as exc:
            return {"status": "error", "dry_run": False, **board,
                    "reason": f"present failed: {exc}"}

    def meet_leave(self) -> dict[str, Any]:
        was_joined = self.joined
        if self.live and self._page is not None:
            try:
                button = _first_visible(self._page, LEAVE_SELECTORS,
                                        timeout_ms=2000)
                if button is not None:
                    button.click(timeout=2000)
            except Exception:
                pass
        for handle, closer in ((self._browser, "close"),
                               (self._pw, "stop")):
            if handle is not None:
                try:
                    getattr(handle, closer)()
                except Exception:
                    pass
        self._page = self._browser = self._pw = None
        self.joined = False
        self.host_admission = "left" if was_joined else self.host_admission
        self._event("participant_left",
                    participant=self.facilitator.bot_name, dry_run=not self.live)
        return {"status": "left", "dry_run": not self.live,
                "was_joined": was_joined,
                "events": len(self.events),
                "chat_messages": len(self.chat_log),
                "transcript_segments": len(self.transcript)}

    def meet_events(self, *, limit: int | None = None) -> dict[str, Any]:
        events = self.events[-limit:] if limit else list(self.events)
        return {"status": "ok", "events": events,
                "participants": list(self.participants),
                "host_admission": self.host_admission}


def extract_minutes(transcript: Any) -> dict[str, Any]:
    """Minutes + action items from transcript segments or raw text.

    Recognises ``[Agent] update: ...``, ``Action: @owner ...``,
    ``TODO owner: ...``, ``Decision: ...`` and ``Blocker: ...``.
    Pure parsing -- no model call, nothing invented.
    """
    segments: list[dict[str, Any]] = []
    if isinstance(transcript, MeetSession):
        segments = list(transcript.transcript)
    elif isinstance(transcript, list):
        segments = [s for s in transcript if isinstance(s, dict)]
    elif isinstance(transcript, str):
        segments = [{"speaker": FACILITATOR, "text": line}
                    for line in transcript.splitlines() if line.strip()]
    speakers: list[str] = []
    updates: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    decisions: list[str] = []
    blockers: list[dict[str, Any]] = []
    for segment in segments:
        speaker = _resolve_agent(str(segment.get("speaker") or FACILITATOR))
        text = str(segment.get("text") or "").strip()
        if not text:
            continue
        match = _SPEAKER_RE.match(text)
        if match and _resolve_agent(match.group(1)) in NAME_BY_AGENT:
            speaker = _resolve_agent(match.group(1))
            text = match.group(2).strip()
        if speaker not in speakers:
            speakers.append(speaker)
        updates.append({"speaker": speaker, "text": text})
        for line in dict.fromkeys([text] + [ln.strip() for ln in text.splitlines()]):
            action = _ACTION_RE.search(line)
            if action and action.group(2).strip():
                owner = _resolve_agent(action.group(1)) \
                    if action.group(1) else speaker
                if owner not in NAME_BY_AGENT:
                    owner = speaker if speaker in NAME_BY_AGENT \
                        else "analytics_feedback"
                item = {"owner": owner,
                        "action": action.group(2).strip(),
                        "raised_by": speaker}
                if item not in actions:
                    actions.append(item)
            decision = _DECISION_RE.search(line)
            if decision and decision.group(1).strip() \
                    and decision.group(1).strip() not in decisions:
                decisions.append(decision.group(1).strip())
            blocker = _BLOCKER_RE.search(line)
            if blocker and blocker.group(1).strip() \
                    and blocker.group(1).strip().lower() not in {
                        "no blockers.", "none", "none."}:
                blockers.append({"speaker": speaker,
                                 "blocker": blocker.group(1).strip()})
    return {"speakers": speakers, "updates": updates,
            "action_items": actions, "decisions": decisions,
            "blockers": blockers}


def post_minutes_to_channel(minutes: dict[str, Any],
                            channel: Any = None) -> dict[str, Any]:
    """Post minutes + owned action tasks into the common channel.

    Uses ``agent_channel.AgentChannel`` when importable (via the
    autonomy loop's defensive ``open_channel``), else reports that
    the channel is unavailable instead of pretending it posted.
    """
    if channel is None:
        try:
            from content_platform.autonomy.loop import open_channel
            channel = open_channel()
        except Exception as exc:
            return {"status": "unavailable", "posted": False,
                    "reason": f"agent channel unavailable: {exc}",
                    "minutes": minutes}
    try:
        lines = [f"Standup minutes: {len(minutes['updates'])} update(s), "
                 f"{len(minutes['action_items'])} action item(s), "
                 f"{len(minutes['decisions'])} decision(s), "
                 f"{len(minutes['blockers'])} blocker(s)."]
        lines += [f"Decision: {d}" for d in minutes["decisions"]]
        lines += [f"Blocker ({b['speaker']}): {b['blocker']}"
                  for b in minutes["blockers"]]
        message = channel.post_message(
            "management_monitor", "\n".join(lines), type="standup",
            meta={"event": "meet_minutes",
                  "speakers": minutes["speakers"]})
        task_ids = []
        for item in minutes["action_items"]:
            task = channel.create_task(
                item["owner"], f"[standup] {item['action']}"[:180],
                author="management_monitor",
                body=(f"@{item['owner']} standup action from Meet "
                      f"minutes: {item['action']} "
                      f"(raised by {item['raised_by']}). Verified at "
                      "tomorrow's standup."),
                meta={"source": "meet_minutes",
                      "raised_by": item["raised_by"]})
            task_ids.append(task["id"])
            try:
                channel.claim_task(task["id"], item["owner"])
            except Exception:
                pass
        return {"status": "ok", "posted": True,
                "message_id": message.get("id"), "task_ids": task_ids,
                "minutes": minutes}
    except Exception as exc:
        return {"status": "error", "posted": False,
                "reason": f"channel post failed: {exc}",
                "minutes": minutes}


def extract_and_post_minutes(session_or_transcript: Any,
                             channel: Any = None) -> dict[str, Any]:
    return post_minutes_to_channel(
        extract_minutes(session_or_transcript), channel=channel)


# Tool registry: name -> description + JSON-schema-ish input + handler.
TOOLS: dict[str, dict[str, Any]] = {
    "meet_join": {
        "description": "Join the standup Meet as the facilitator bot "
                       "(dry-run default; live guest-join waits for "
                       "host admission).",
        "input_schema": {"type": "object", "properties": {
            "live": {"type": "boolean"},
            "meet_link": {"type": "string"}}},
        "handler": "meet_join"},
    "meet_speak": {
        "description": "Speak one turn as a named agent (distinct "
                       "Kokoro voice) and post its chat line.",
        "input_schema": {"type": "object", "required": ["agent", "text"],
                         "properties": {
                             "agent": {"type": "string"},
                             "text": {"type": "string"},
                             "post_chat": {"type": "boolean"}}},
        "handler": "meet_speak"},
    "meet_chat_post": {
        "description": "Post a message to Meet chat "
                       "('[AgentName] update: ...' when agent+text given).",
        "input_schema": {"type": "object", "properties": {
            "message": {"type": "string"}, "agent": {"type": "string"},
            "text": {"type": "string"}}},
        "handler": "meet_chat_post"},
    "meet_chat_read": {
        "description": "Read the session chat log.",
        "input_schema": {"type": "object", "properties": {
            "since": {"type": "integer"}, "limit": {"type": "integer"}}},
        "handler": "meet_chat_read"},
    "meet_listen_transcript": {
        "description": "Transcribe audio (local Whisper) or append a "
                       "caption segment; returns the transcript.",
        "input_schema": {"type": "object", "properties": {
            "audio_path": {"type": "string"}, "text": {"type": "string"},
            "speaker": {"type": "string"},
            "backend": {"type": "string"}}},
        "handler": "meet_listen_transcript"},
    "meet_present": {
        "description": "Share the standup board HTML/file "
                       "(dry-run records; live clicks Present now).",
        "input_schema": {"type": "object", "properties": {
            "board_html": {"type": "string"},
            "board_file": {"type": "string"},
            "title": {"type": "string"}}},
        "handler": "meet_present"},
    "meet_leave": {
        "description": "Leave the call and close the browser.",
        "input_schema": {"type": "object", "properties": {}},
        "handler": "meet_leave"},
    "meet_events": {
        "description": "Participant/speaker/chat event log + host "
                       "admission state.",
        "input_schema": {"type": "object", "properties": {
            "limit": {"type": "integer"}}},
        "handler": "meet_events"},
    "meet_minutes": {
        "description": "Extract minutes/action items from the "
                       "transcript and post them to the agent channel.",
        "input_schema": {"type": "object", "properties": {
            "post_to_channel": {"type": "boolean"}}},
        "handler": "meet_minutes"},
}


def list_tools() -> list[dict[str, Any]]:
    """MCP ``tools/list`` shape."""
    return [{"name": name, "description": spec["description"],
             "inputSchema": spec["input_schema"]}
            for name, spec in TOOLS.items()]


_default_session: MeetSession | None = None


def default_session(live: bool = False,
                    link: str | None = None) -> MeetSession:
    global _default_session
    if _default_session is None or _default_session.live != live:
        _default_session = MeetSession(live=live, link=link)
    return _default_session


def call_tool(name: str, arguments: dict[str, Any] | None = None, *,
              session: MeetSession | None = None) -> dict[str, Any]:
    """MCP tool dispatcher. Unknown tools / bad args: structured error."""
    args = dict(arguments or {})
    spec = TOOLS.get(name)
    if spec is None:
        return {"status": "error", "tool": name,
                "reason": f"unknown tool {name!r}; available: "
                          f"{sorted(TOOLS)}"}
    if session is None:
        session = default_session(live=bool(args.pop("live", False)),
                                  link=args.pop("meet_link", None))
    else:
        args.pop("live", None)
        args.pop("meet_link", None)
    try:
        if name == "meet_minutes":
            minutes = extract_minutes(session)
            if args.get("post_to_channel", True):
                return {"tool": name, **post_minutes_to_channel(minutes)}
            return {"tool": name, "status": "ok", "posted": False,
                    "minutes": minutes}
        handler: Callable[..., dict[str, Any]] = getattr(
            session, spec["handler"])
        return {"tool": name, **handler(**args)}
    except TypeError as exc:
        return {"status": "error", "tool": name,
                "reason": f"bad arguments for {name}: {exc}",
                "input_schema": spec["input_schema"]}
    except Exception as exc:  # dispatcher never raises into transport
        return {"status": "error", "tool": name, "reason": str(exc)}


# Module-level tool functions (default session; pass session= to isolate).
def meet_join(*, session: MeetSession | None = None,
              live: bool = False, meet_link: str | None = None,
              **kwargs: Any) -> dict[str, Any]:
    return call_tool("meet_join", {"live": live, "meet_link": meet_link,
                                   **kwargs}, session=session)


def meet_speak(agent: str, text: str, *,
               session: MeetSession | None = None,
               **kwargs: Any) -> dict[str, Any]:
    return call_tool("meet_speak", {"agent": agent, "text": text, **kwargs},
                     session=session)


def meet_chat_post(message: str | None = None, *,
                   session: MeetSession | None = None,
                   **kwargs: Any) -> dict[str, Any]:
    return call_tool("meet_chat_post", {"message": message, **kwargs},
                     session=session)


def meet_chat_read(*, session: MeetSession | None = None,
                   **kwargs: Any) -> dict[str, Any]:
    return call_tool("meet_chat_read", kwargs, session=session)


def meet_listen_transcript(*, session: MeetSession | None = None,
                           **kwargs: Any) -> dict[str, Any]:
    return call_tool("meet_listen_transcript", kwargs, session=session)


def meet_present(*, session: MeetSession | None = None,
                 **kwargs: Any) -> dict[str, Any]:
    return call_tool("meet_present", kwargs, session=session)


def meet_leave(*, session: MeetSession | None = None) -> dict[str, Any]:
    return call_tool("meet_leave", {}, session=session)


__all__ = [
    "DEFAULT_MEET_LINK", "BOT_NAME", "STANDUP_SCHEDULE", "AGENT_VOICES",
    "AGENT_IDS", "VOICE_BY_AGENT", "NAME_BY_AGENT", "Turn", "TurnQueue",
    "chat_line", "meet_link", "build_standup_script", "generate_dry_run",
    "transcribe_audio", "synthesize_turn", "synthesize_script",
    "virtual_mic_commands", "MeetFacilitator", "facilitator_from_env",
    "MeetSession", "TOOLS", "list_tools", "call_tool", "default_session",
    "meet_join", "meet_speak", "meet_chat_post", "meet_chat_read",
    "meet_listen_transcript", "meet_present", "meet_leave",
    "extract_minutes", "post_minutes_to_channel",
    "extract_and_post_minutes",
]
