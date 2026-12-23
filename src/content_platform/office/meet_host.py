"""Meet voice host: Playwright guest join + PulseAudio virtual mic/speaker.

Honest limits: Google has no free Meet bot/media API. Live voice needs a
real host machine (user PC / small server) running this service at 16:00 IST,
a Google account signed in OR guest admission by CEO host, PulseAudio
virtual devices, Kokoro/Piper/espeak TTS, Whisper STT. GitHub Actions
cannot hold a live Meet voice session (no audio device, job time limits,
guest admission) -- Actions runs standup generation/channel only.
Dry-run mode exercises queue/script/chat-sync without joining.
"""
from __future__ import annotations
import json, os, shutil, subprocess
from pathlib import Path
from typing import Any
from .voice import InterruptionQueue, synthesize, tts_engine, transcribe

MEET_LINK = os.environ.get("MEET_LINK", "https://meet.google.com/hsx-pwio-jyo")

def healthcheck() -> dict[str, Any]:
    checks = {
        "playwright": shutil.which("playwright") is not None,
        "chromium": any(shutil.which(x) for x in ("chromium", "chromium-browser", "google-chrome")),
        "pulseaudio": shutil.which("pulseaudio") is not None,
        "pactl": shutil.which("pactl") is not None,
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "tts_engine": tts_engine(),
        "whisper": bool(shutil.which("whisper") or shutil.which("whisper-cpp")),
        "meet_link": MEET_LINK,
        "display": os.environ.get("DISPLAY", "(none; use Xvfb)"),
    }
    checks["live_voice_ready"] = bool(checks["chromium"] and checks["pulseaudio"]
                                      and checks["tts_engine"] != "none-labelled-silent")
    checks["missing_for_live_voice"] = [k for k in ("chromium", "pulseaudio", "pactl", "ffmpeg")
                                        if not checks[k]] + (
        ["kokoro/piper/espeak-ng TTS"] if checks["tts_engine"] == "none-labelled-silent" else [])
    return checks

def pulse_setup_commands() -> list[str]:
    """Virtual mic (agents speak) + virtual speaker (hear CEO) via PulseAudio."""
    return [
        "pulseaudio --start --exit-idle-time=-1",
        # null sink = virtual speaker Meet plays into; its monitor = record CEO
        "pactl load-module module-null-sink sink_name=office_speaker sink_properties=device.description=OfficeSpeaker",
        # virtual source = virtual mic Meet captures; feed TTS wav into it
        "pactl load-module module-null-sink sink_name=office_mic_sink sink_properties=device.description=OfficeMicSink",
        "pactl load-module module-remap-source master=office_mic_sink.monitor source_name=office_mic source_properties=device.description=OfficeMic",
        "pactl set-default-source office_mic",
        "pactl set-default-sink office_speaker",
        "# speak: paplay --device=office_mic_sink turn.wav   |   listen: parec --device=office_speaker.monitor ceo.wav",
    ]

def speak_into_meet(wav: str | Path) -> dict[str, Any]:
    if not shutil.which("paplay"):
        return {"ok": False, "error": "paplay/PulseAudio not on host; dry-run wav kept", "wav": str(wav)}
    r = subprocess.run(["paplay", "--device=office_mic_sink", str(wav)],
                       capture_output=True, text=True, timeout=300)
    return {"ok": r.returncode == 0, "wav": str(wav), "stderr": r.stderr[-500:]}

class MeetHost:
    """One facilitator participant speaking as named agents in turn.
    20 separate Meet participants would need 20 browsers/accounts."""
    def __init__(self, meet_link: str = MEET_LINK, dry_run: bool = True,
                 out_dir: str | Path = "data/office/voice") -> None:
        self.meet_link, self.dry_run = meet_link, dry_run
        self.out_dir = Path(out_dir); self.queue = InterruptionQueue()
        self.chat_log: list[str] = []; self.page = None

    def join(self) -> dict[str, Any]:
        if self.dry_run:
            return {"ok": True, "dry_run": True, "meet": self.meet_link,
                    "note": "dry-run: no browser joined; live needs host + CEO admit"}
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return {"ok": False, "error": "playwright not installed: pip install playwright && playwright install chromium"}
        # Live path (host machine only): persistent profile keeps Google sign-in.
        self._pw = sync_playwright().start()
        ctx = self._pw.chromium.launch_persistent_context(
            str(Path("data/office/browser-profile")), headless=False,
            args=["--use-fake-ui-for-media-stream", "--autoplay-policy=no-user-gesture-required"])
        self.page = ctx.pages[0] if ctx.pages else ctx.new_page()
        self.page.goto(self.meet_link, timeout=60000)
        for label in ("Join now", "Ask to join"):
            try:
                self.page.get_by_role("button", name=label).click(timeout=8000); break
            except Exception: continue
        return {"ok": True, "dry_run": False, "meet": self.meet_link,
                "note": "joined/asked; CEO host must admit guest if prompted"}

    def chat_post(self, agent: str, text: str) -> dict[str, Any]:
        line = f"[{agent}] {text}"; self.chat_log.append(line)
        if not self.dry_run and self.page is not None:
            try:  # Meet chat DOM (best-effort; UI changes break selectors, logged)
                self.page.get_by_role("button", name="Chat with everyone").click(timeout=5000)
                box = self.page.get_by_placeholder("Send a message")
                box.fill(line); box.press("Enter")
            except Exception as exc:
                return {"ok": False, "chat": line, "error": f"chat DOM failed: {exc}"}
        return {"ok": True, "chat": line, "dry_run": self.dry_run}

    def speak(self, agent: str, text: str, kind: str = "agent") -> dict[str, Any]:
        self.queue.push(agent, text, kind)
        return {"queued": len(self.queue), "agent": agent}

    def run_turns(self) -> list[dict[str, Any]]:
        results = []
        for i, item in enumerate(self.queue.drain()):
            wav = self.out_dir / f"turn-{i:02d}-{item['agent']}.wav"
            synth = synthesize(item["agent"], item["text"], wav)
            chat = self.chat_post(item["agent"], item["text"])
            played = {"ok": True, "dry_run": True} if self.dry_run else speak_into_meet(wav)
            results.append({**synth, "chat_ok": chat["ok"], "played": played})
        return results

    def listen_ceo(self, wav: str | Path) -> dict[str, Any]:
        return transcribe(wav)

    def present_board(self, board_html: str | Path = "dashboard/office.html") -> dict[str, Any]:
        if self.dry_run:
            return {"ok": True, "dry_run": True, "board": str(board_html)}
        return {"ok": False, "error": "present: use Meet Share screen in host browser, pick office.html window"}

    def leave(self) -> dict[str, Any]:
        if getattr(self, "_pw", None):
            try: self._pw.stop()
            except Exception: pass
        return {"ok": True, "chat_lines": len(self.chat_log)}
