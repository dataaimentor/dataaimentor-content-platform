"""End-to-end sequential content production pipeline."""

from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path
from typing import Any

from content_platform.agents.content_strategy_agent import ContentStrategyAgent
from content_platform.agents.motion_studio import MotionStudio
from content_platform.agents.reliability_agent import ReliabilityAgent
from content_platform.agents.research_agent import ResearchAgent
from content_platform.agents.technical_qa_agent import TechnicalQAAgent
from content_platform.core.autonomous_loop import ensure_opening_cta, ensure_outro_cta, route_failure, shrink_repair_spec, strict_visual_blockers
from content_platform.core.event_manager import EventManager
from content_platform.core.orchestrator import Orchestrator
from content_platform.core.state_manager import StateManager
from content_platform.core.task_manager import TaskManager
from content_platform.generators.caption_generator import CaptionGenerator
from content_platform.lead_magnet.per_reel import (
    create_per_reel_lead_magnet,
    derive_keyword,
    suggested_keyword_from,
)
from content_platform.intelligence.growth_playbook import apply_curated_hook
from content_platform.reel_studio import ReelStudio
from content_platform.reel_studio.studio import studio_enabled
from content_platform.generators.carousel_generator import CarouselGenerator
from content_platform.generators.guide_generator import GuideGenerator
from content_platform.generators.reel_generator import ReelGenerator
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_health import ModelHealthTracker
from content_platform.models.model_router import ModelRouter
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.quality.quality_gate import QualityGate
from content_platform.renderers.carousel_renderer import CarouselRenderer
from content_platform.renderers.pdf_renderer import PDFRenderer
from content_platform.renderers.reel_renderer import ReelRenderer
from content_platform.quality.topic_specific import sanitize_brief, sanitize_strategy
from content_platform.storage.archive_manager import ArchiveManager
from content_platform.storage.local_storage import LocalStorage
from content_platform.utils.logging import loud_model_warning
from content_platform.utils.config_loader import PlatformConfig

logger = logging.getLogger(__name__)


class ContentPipeline:
    """Wires all platform subsystems into a deterministic, auditable pipeline."""

    def __init__(self, config: PlatformConfig, gateway: InferenceGateway | None = None) -> None:
        self.config = config
        self.state = StateManager(
            data_dir=config.resolve_path("data_dir"),
            schemas_dir=config.resolve_path("schemas_dir"),
        )
        self.tasks = TaskManager(self.state)
        self.events = EventManager(self.state)
        self.health = ModelHealthTracker(self.state)
        self.gateway = gateway or InferenceGateway(ModelRouter(config.models), self.health)

        self.research_agent = ResearchAgent(self.gateway, self.state, config.agents)
        self.strategy_agent = ContentStrategyAgent(self.gateway, self.state, config.agents)
        self.qa_agent = TechnicalQAAgent(self.gateway, self.state, config.agents)
        self.reliability_agent = ReliabilityAgent(self.gateway, self.state, config.agents)

        self.orchestrator = Orchestrator(
            self.tasks,
            self.events,
            {
                "research_agent": self.research_agent,
                "content_strategy_agent": self.strategy_agent,
                "technical_qa_agent": self.qa_agent,
                "reliability_agent": self.reliability_agent,
            },
        )
        self.registry = ContentRegistry(self.state)
        self.quality_gate = QualityGate(self.qa_agent, config.quality_rules)
        self.storage = LocalStorage(config.resolve_path("storage_dir"), self.state)
        archive_path = (
            Path(config.settings["paths"]["archive_dir"])
            if "archive_dir" in config.settings.get("paths", {})
            else config.root_dir / "archive"
        )
        self.archive = ArchiveManager(archive_path)
        self.pub_queue = PublishingQueue(self.state)

        self.reel_gen = ReelGenerator(self.state)
        self.motion_studio = MotionStudio(data_dir=self.state.data_dir)
        self.carousel_gen = CarouselGenerator(self.state)
        self.guide_gen = GuideGenerator(self.state)
        self.caption_gen = CaptionGenerator()
        self.reel_studio = ReelStudio(
            data_dir=self.state.data_dir,
            forbidden_phrases=list(
                config.quality_rules.get("factual_integrity", {}).get("forbidden_unverified_phrases", [])
            ),
        )

        templates_dir = config.resolve_path("templates_dir")
        reel_cfg = config.settings["rendering"]["reel"]
        self.reel_renderer = ReelRenderer(
            templates_dir / "reels" / "reel_template.html",
            fps=int(reel_cfg["fps"]),
            tts_voice=reel_cfg["tts_voice"],
            tts_rate=reel_cfg["tts_rate"],
        )
        self.carousel_renderer = CarouselRenderer(config.root_dir / "fonts")
        self.pdf_renderer = PDFRenderer(templates_dir / "guides" / "guide_template.html")

    def _announce_model(self) -> dict[str, Any]:
        """Print resolved provider/model at run start; warn loudly on mock/missing key."""
        info = self.gateway.describe()
        aliases = info.get("aliases", {})
        summary = "; ".join(
            f"{alias}={cfg.get('provider')}/{cfg.get('model_id')}"
            for alias, cfg in sorted(aliases.items()) if isinstance(cfg, dict)
        )
        print(f"MODEL: CONTENT_MODEL={info.get('content_model_override') or 'unset'} "
              f"resolved: {summary}", flush=True)
        logger.info("Resolved models: %s", summary)
        for warning in info.get("warnings", []):
            loud_model_warning(warning)
        return info

    @staticmethod
    def _agent_model_info(result: Any) -> dict[str, Any]:
        return {
            "provider": result.model_provider,
            "model_id": result.model_name,
            "requested_provider": result.requested_provider,
            "requested_model_id": result.requested_model_name,
            "used_mock": result.used_mock,
            "used_model_fallback": result.used_model_fallback,
            "used_deterministic_fallback": result.used_fallback,
            "fallback_reason": result.fallback_reason,
        }

    def _motion_mode(self, strategy: dict[str, Any], deep_reel: bool) -> bool:
        """ALL reels (standard, deep, every archetype) use the motion
        pipeline by default (18 Dec 2026: ShotCraft recipes + uniqueness
        for every reel from this repo). MOTION_TUTORIAL=0 is the only
        opt-out, for emergencies."""
        import os
        return os.environ.get("MOTION_TUTORIAL", "").strip() != "0"

    def _edit_reel(self, spec: dict[str, Any], brief: dict[str, Any], strategy: dict[str, Any]) -> dict[str, Any]:
        """Let the studio agents tighten the spec; keep the original if anything goes wrong.

        Motion specs also run the MotionStudio chain (topic scout, scriptwriter,
        visual director, voice/caption/PDF agents, QA critics) which attaches
        an audit report and a per-scene motion plan for the Remotion renderer.
        """
        try:
            spec = self.motion_studio.run(spec, brief)
            ms = spec.get("motion_studio", {})
            # 20-agent audit trail rides in spec["motion_studio"]["agent_audit"].
            # Warn-not-block: only catastrophic fact-check blockers surface
            # here, and QualityGate is the final enforcer.
            if ms.get("warnings"):
                logger.warning("MotionStudio agent warnings (publishing): %s",
                               "; ".join(ms["warnings"]))
            if ms.get("blockers"):
                logger.warning("MotionStudio catastrophic blockers (QualityGate decides): %s",
                               "; ".join(ms["blockers"]))
        except Exception as exc:  # noqa: BLE001 - never block the daily reel
            logger.warning("MotionStudio skipped (%s).", exc)
        if not studio_enabled(self.config.settings):
            return spec
        try:
            edited, report = self.reel_studio.run(spec, brief, strategy)
            from content_platform.song_reel import sanitize_scene_bodies
            sanitize_scene_bodies(edited, str(edited.get("topic") or ""))
            self.reel_gen.state.validate(edited, self.reel_gen.SCHEMA_FILE)
        except Exception as exc:  # noqa: BLE001 - never block the daily reel on the studio
            logger.warning("Reel studio skipped (%s); rendering the generator's reel.", exc)
            from content_platform.song_reel import sanitize_scene_bodies
            sanitize_scene_bodies(spec, str(spec.get("topic") or ""))
            return spec
        logger.info("Reel studio: %s", "; ".join(report.as_dict()["notes"]))
        return edited

    def run_for_topic(
        self,
        topic: str,
        category: str,
        pillar: str,
        formats: list[str] | None = None,
        guide_target_pages: int = 3,
        deep_reel: bool = False,
        song_reel: bool = False,
    ) -> dict[str, Any]:
        """Run research -> strategy -> generate -> render -> QA -> store -> queue (awaiting approval)."""
        self._announce_model()
        started = time.monotonic()
        # Generate-step budget: workflow timeout is 15 min and publish +
        # commits need ~2-3 min of it. Past the budget, QA rework (another
        # research+strategy+render cycle) is skipped instead of letting
        # the runner cancel mid-render with nothing archived/published.
        budget = float(os.environ.get("PIPELINE_BUDGET_SECONDS", "540"))
        def _elapsed() -> float:
            return time.monotonic() - started
        formats = formats or ["reel"]
        t_res, research_res = self.orchestrator.execute_task(
            "research_agent",
            "research_topic",
            {"topic": topic, "category": category},
        )
        if not research_res.success:
            raise RuntimeError(f"Research failed; refusing to generate publishable content: {research_res.error}")
        model_warnings: list[str] = []
        if research_res.used_fallback or research_res.used_mock or research_res.used_model_fallback:
            # Warn-not-block (publish-by-default): the brief is rebuilt
            # topic-specifically below, and the fallback is recorded in the
            # result file + archive metadata instead of passing as real.
            warning = (
                f"Research brief is NOT from the requested real model: "
                f"actual={research_res.model_provider}/{research_res.model_name} "
                f"requested={research_res.requested_provider}/"
                f"{research_res.requested_model_name} "
                f"reason={research_res.fallback_reason or research_res.error}")
            loud_model_warning(warning)
            model_warnings.append(warning)
        print(f"TIMING research {_elapsed():.0f}s", flush=True)
        brief, brief_changed = sanitize_brief(research_res.data)
        if brief_changed:
            warning = (f"Sanitized stock/filler brief fields {brief_changed} "
                       f"into topic-specific content for {topic!r}")
            loud_model_warning(warning)
            model_warnings.append(warning)
        if str(brief.get("topic", "")).strip().casefold() != topic.strip().casefold():
            raise RuntimeError("Research topic does not match the requested topic; publishing blocked.")
        if str(brief.get("category", "")).strip().casefold() != category.strip().casefold():
            raise RuntimeError("Research category does not match the requested category; publishing blocked.")

        t_strat, strategy_res = self.orchestrator.execute_task(
            "content_strategy_agent",
            "plan_content",
            {"brief": brief},
        )
        if strategy_res.used_fallback or strategy_res.used_mock or strategy_res.used_model_fallback:
            warning = (
                f"Content strategy is NOT from the requested real model: "
                f"actual={strategy_res.model_provider}/{strategy_res.model_name} "
                f"reason={strategy_res.fallback_reason or strategy_res.error}")
            loud_model_warning(warning)
            model_warnings.append(warning)
        strategy, strategy_changed = sanitize_strategy(
            strategy_res.data, brief,
            force_cards=bool(strategy_res.used_fallback or strategy_res.used_mock
                             or strategy_res.used_model_fallback))
        if strategy_changed:
            model_warnings.append(
                f"Sanitized stock/filler strategy fields {strategy_changed} for {topic!r}")
        # Open the reel on the playbook's problem-first hook when the topic has one
        # (growth_playbook.py explains the Instagram numbers behind this).
        strategy = apply_curated_hook(topic, strategy)
        print(f"TIMING strategy {_elapsed():.0f}s", flush=True)
        agent_exec_ids = [t_res["task_id"], t_strat["task_id"]]

        # Archive research brief and strategy plan
        try:
            self.archive.archive_research(
                brief, agent_execution_ids=[t_res["task_id"]],
                model_provider=research_res.model_provider or "unknown",
                model_name=research_res.model_name or "unknown",
                model_info=self._agent_model_info(research_res))
        except FileExistsError:
            pass
        plan_id = f"plan_{brief['brief_id']}_{t_strat['task_id'][-6:]}"
        self.archive.archive_content_plan(
            plan_id,
            {"plan_id": plan_id, "topic": topic, "brief_id": brief["brief_id"],
             "strategy": strategy, "formats": formats,
             "model_info": {"research": self._agent_model_info(research_res),
                            "strategy": self._agent_model_info(strategy_res)},
             "model_warnings": model_warnings},
        )

        output_root = self.config.resolve_path("output_dir")
        results: dict[str, Any] = {
            "brief": brief, "strategy": strategy, "items": [],
            "model_info": self.gateway.describe(),
            "model_warnings": model_warnings,
        }

        for fmt in formats:
            reg_item = self.registry.register_item(
                topic=brief["topic"],
                category=category,
                pillar=pillar,
                content_format=fmt,
                difficulty=brief["difficulty"],
                learning_objective=brief["learning_objective"],
                sources=brief["official_references"],
                status="researched",
            )
            cid = reg_item["content_id"]

            # Per-post keyword decided up front so CTA scene/slide, caption and PDF agree.
            _trap_kw = None
            try:  # SQL Trap series: each trap has its own keyword (SQLTRAP3)
                from content_platform import trap_series as _traps_kw
                if _traps_kw.enabled():
                    _trap_kw = (_traps_kw.by_title(topic) or {}).get("keyword")
            except Exception:  # noqa: BLE001 - never blocks the slot
                _trap_kw = None
            if not _trap_kw:
                try:  # Simple explainers (25 Dec): each has its own keyword
                    from content_platform import explainer as _expl_kw
                    if _expl_kw.enabled():
                        _trap_kw = (_expl_kw.by_title(topic) or {}).get("keyword")
                except Exception:  # noqa: BLE001 - never blocks the slot
                    pass
            reel_keyword = (
                derive_keyword(topic, str(strategy.get("hook") or ""),
                               _trap_kw or suggested_keyword_from(strategy, brief))
                if fmt in ("reel", "carousel") else None
            )
            qa_history: list[dict[str, Any]] = []
            # Loop-until-QA-passes: minimum 3 rework cycles (visual/design
            # loop-back needs room), bounded by LOOP_QA_MAX_ATTEMPTS.
            max_qa_attempts = max(
                3, 1 + int(self.config.settings.get("qa_rework", {}).get("max_retries", 3)))
            max_qa_attempts = min(
                max_qa_attempts,
                max(1, int(os.environ.get("LOOP_QA_MAX_ATTEMPTS", "3"))))
            gate = None
            spec: dict[str, Any] = {}
            media_paths: list[str] = []
            media_assets: dict[str, Any] = {}
            for qa_attempt in range(1, max_qa_attempts + 1):
                attempt_dir = output_root / fmt / cid / f"attempt_{qa_attempt}"
                if fmt == "reel":
                    spec = self.reel_gen.generate(
                        cid, brief, strategy, deep_mode=deep_reel, keyword=reel_keyword,
                        motion_mode=self._motion_mode(strategy, deep_reel),
                    )
                    spec = self._edit_reel(spec, brief, strategy)
                    if song_reel:
                        # Song disabled (weakest format, 95-100% skip):
                        # 17:00 slot renders guides-lesson, no singing.
                        print("song disabled: guides-lesson slot, no singing", flush=True)
                        model_warnings.append("song disabled: guides-lesson slot")
                    spec = shrink_repair_spec(spec, qa_attempt)
                    # PRIMARY renderer: guides-framework lesson (PR #85).
                    from content_platform.guides_lesson.adapter import build_lesson
                    from content_platform.guides_lesson.qa import qa_video
                    from content_platform.guides_lesson.renderer import render as _gl_render
                    # Live wiring (CEO 2026-12-24): analytics weights +
                    # research-scout briefs consumed, not just built.
                    from content_platform.guides_lesson import live_wiring as _lw
                    _root = self.config.root_dir
                    _channel = _lw.open_channel(_root)
                    _analytics = _lw.analytics_choice(
                        _lw.load_analytics_records(_root), _root)
                    _match = _lw.research_match(
                        _lw.channel_briefs(_channel), brief.get("topic", topic))
                    if _match is None and os.environ.get("LIVE_RESEARCH", "on") != "off":
                        # 25 Dec 2026: research had run once by hand; now each
                        # reel researches its own topic when no brief matches.
                        try:
                            from content_platform.research.scout import ResearchScout
                            _scout = ResearchScout()
                            _q = re.sub(r"^(SQL|Data) Trap #\d+:\s*", "", str(topic))
                            _match = _scout.research(_q, limit=6, fetch_top=2)
                            if _channel is not None and _match.get("findings"):
                                _scout.share_to_channel(_channel, _match)
                        except Exception as _rexc:  # noqa: BLE001 - never blocks
                            model_warnings.append(f"live research skipped: {_rexc}")
                            _match = None
                    _research = _lw.enrich_brief(brief, _match)
                    lesson = build_lesson(
                        spec, brief, reel_keyword or "GUIDE",
                        hook_pattern=_analytics.get("hook_pattern"),
                        cover_style=_analytics.get("cover_style"))
                    # Numbered SQL Trap series (25 Dec): when today's topic
                    # is a trap title, use its hand-checked scenes with
                    # numbers computed by running the bug and the fix.
                    try:
                        from content_platform import trap_series as _traps
                        _trap_lesson = _traps.lesson_for_topic(
                            topic, reel_keyword or "SQL")
                    except Exception as _trap_exc:  # never blocks the slot
                        _trap_lesson = None
                        model_warnings.append(f"trap series skipped: {_trap_exc}")
                    if _trap_lesson is not None:
                        lesson = _trap_lesson
                        spec["trap_series"] = True
                    else:
                        # Simple explainer (25 Dec, owner): everyday-picture
                        # reel for the 17:00 slot, own scene renderer.
                        try:
                            from content_platform import explainer as _expl
                            _ex_lesson = _expl.lesson_for_topic(topic, reel_keyword)
                        except Exception as _ex_exc:  # never blocks the slot
                            _ex_lesson = None
                            model_warnings.append(f"explainer skipped: {_ex_exc}")
                        if _ex_lesson is not None:
                            lesson = _ex_lesson
                            spec["trap_series"] = True  # hand-written: skip mock-content check
                            spec["simple_explainer"] = True
                    # 25 Dec 2026: hand-written trap/explainer reels get a
                    # caption line from their own content; the generic brief
                    # line read "Predict what Data Trap #2 and round is 2...".
                    if spec.get("trap_series"):
                        _stat = next((s.stat for s in lesson.scenes if s.type == "stat" and s.stat), "")
                        _rule = (getattr(lesson.scenes[-1], "visual", {}) or {}).get("rule", "")
                        if spec.get("simple_explainer") and _rule:
                            spec["learning_objective"] = f"In one line: {_rule}"
                        elif _stat:
                            spec["learning_objective"] = (
                                f"Pause and guess before the answer. We ran both versions: {_stat}.")
                    spec["guides_lesson"] = lesson.tags()
                    spec["format"] = "guides_lesson"
                    spec["renderer"] = lesson.renderer
                    spec["hook"] = lesson.hook
                    spec["keyword"] = lesson.keyword
                    spec["poster"] = {"headline": lesson.hook,
                                      "keyword": lesson.keyword, "duration_sec": 1.0}
                    spec["scenes"] = [
                        {"scene_type": s.type, "headline": s.headline,
                         "body": s.body, "narration": s.narration,
                         "items": s.items, "code": s.code,
                         "keyword": lesson.keyword if s.type == "recap" else None,
                         "duration_sec": 5.0}
                        for s in lesson.scenes]
                    spec = ensure_opening_cta(spec, reel_keyword)
                    spec = ensure_outro_cta(spec, reel_keyword)
                    attempt_dir.mkdir(parents=True, exist_ok=True)
                    # Poster maker/critic chooses the actual cover; its
                    # palette drives content+outro (unique, contrast>=4.5).
                    _poster = _lw.choose_poster(lesson, attempt_dir / "poster.png")
                    lesson.palette = _poster.get("palette") or {}
                    spec["guides_lesson"] = lesson.tags()
                    spec["poster"] = {**spec["poster"], "score": _poster["score"],
                                      "accepted": _poster["accepted"],
                                      "style": _poster.get("style"),
                                      "palette": _poster.get("palette"),
                                      "source": "poster_maker_critic"}
                    script = (" ".join(s.narration for s in lesson.scenes)
                              + f" Follow @dataaimentor. Comment {lesson.keyword} for the free PDF.")
                    # Copyright rectify loop BEFORE render/publish.
                    _copyright = _lw.copyright_preflight(
                        lesson, script,
                        f"Comment {lesson.keyword} for the free PDF. {lesson.hook}",
                        channel=_channel,
                        sources=brief.get("official_references") or [])
                    if _copyright.get("rectified_script"):
                        script = _copyright["rectified_script"]
                        model_warnings.append(
                            "copyright rectified script before render")
                    if _copyright["status"] == "escalated":
                        model_warnings.append(
                            "copyright unresolved after rectify loop; "
                            "escalated to CEO via channel (reel not killed)")
                    spec["live_wiring"] = {
                        "analytics": _analytics, "research": _research,
                        "poster": {k: v for k, v in _poster.items() if k != "path"},
                        "copyright": {k: v for k, v in _copyright.items()
                                      if k != "rectified_script"}}
                    _lw.post_wiring_summary(_channel, lesson.topic,
                                            spec["live_wiring"])
                    # 25 Dec 2026 (owner): sound like a person explaining:
                    # small pauses/fillers in the spoken text only.
                    spoken_script = script
                    _tail = f"Follow @dataaimentor. Comment {lesson.keyword} for the free PDF."
                    _plan = None
                    self.reel_renderer.voice_plan = None
                    if os.environ.get("VOICE_HUMANIZE", "on") != "off":
                        from content_platform.renderers.humanize import humanize_scenes
                        spoken_script = humanize_scenes(lesson.scenes) + " " + _tail
                        # 25 Dec 2026 (owner): a mood and a pause for every line.
                        if os.environ.get("VOICE_EXPRESSIVE", "on") != "off":
                            from content_platform.renderers.expressive import plan_from_scenes
                            _plan = plan_from_scenes(lesson.scenes, tail=_tail)
                            self.reel_renderer.voice_plan = _plan
                            spec["voice_plan"] = [{"emotion": p["emotion"], "pause": p["pause"]}
                                                  for p in _plan]
                    self.reel_renderer.last_voice_engine = None
                    audio = self.reel_renderer._synthesize_audio(
                        spoken_script, attempt_dir / "voice.mp3",
                        fallback_duration=max(30.0, len(lesson.scenes) * 5.0))
                    if not audio.exists() or audio.stat().st_size < 10_000:
                        raise RuntimeError("guides-lesson voice audio missing/small (fail-closed)")
                    spec["voice_engine"] = (getattr(self.reel_renderer, "last_voice_engine", None)
                                            or self.reel_renderer.tts_backend)
                    try:  # owner: never robotic; clone engines that come out flat are already skipped
                        from content_platform.renderers.prosody import pitch_spread
                        from content_platform.utils.ffmpeg_bin import ffmpeg as _ffp
                        spec["voice_pitch_spread"] = pitch_spread(audio, _ffp())
                        if spec["voice_pitch_spread"] is not None and spec["voice_pitch_spread"] < 1.0:
                            model_warnings.append(
                                f"voice sounds flat (pitch spread {spec['voice_pitch_spread']} semitones)")
                    except Exception:  # noqa: BLE001
                        pass
                    # 25 Dec 2026 (owner: "the BGM sounds are bad"): music is off on
                    # live reels until he picks a new bed by ear (BGM=on or BGM=pad).
                    if os.environ.get("BGM", "off") not in ("off", ""):
                        # Our own synthesised music bed, ducked under the voice.
                        try:
                            from content_platform.renderers.bgm import mix_under
                            from content_platform.utils.ffmpeg_bin import ffmpeg as _ff
                            audio = mix_under(audio, attempt_dir / "voice_bgm.wav",
                                              key=f"{lesson.keyword}|{lesson.topic}", ffmpeg=_ff(),
                                              style="lofi" if os.environ.get("BGM") == "lofi" else "pad")
                        except Exception as _bexc:  # noqa: BLE001 - voice alone is fine
                            model_warnings.append(f"background music skipped: {_bexc}")
                    dur = self.reel_renderer._probe_duration(audio) or len(lesson.scenes) * 5.0
                    scene_seconds = max(3.5, (dur - 2.0) / max(1, len(lesson.scenes)))  # minus 1s poster + 1s outro
                    # Sound cues off on live reels too, until he picks (SFX=on).
                    if _plan and os.environ.get("SFX", "off") not in ("off", ""):
                        # Whoosh on scene changes, pop on key lines, one reaction
                        # sound at the reveal, a chime on the fix: all CC0 or
                        # synthesised by us (sfx_library.py), quiet under the voice.
                        try:
                            from content_platform.renderers import sfx_library as _sfx
                            from content_platform.renderers.audio_mixer import mix_audio
                            from content_platform.utils.ffmpeg_bin import ffmpeg as _ff
                            _secs = [scene_seconds] * len(lesson.scenes)
                            _cues = _sfx.cues_for(_plan[:len(lesson.scenes)], _secs, lead=1.0,
                                                  reaction="dun_dun" if spec.get("simple_explainer") else "boom")
                            _dir = _sfx.materialise([c.name for c in _cues], attempt_dir / "sfx")
                            _mixed = mix_audio(_ff(), audio, _cues, _dir, attempt_dir / "voice_sfx.m4a",
                                               total_duration=dur)
                            if Path(_mixed) != Path(audio):
                                audio = Path(_mixed)
                                spec["sfx_cues"] = [(round(c.time_sec, 2), c.name) for c in _cues]
                        except Exception as _sexc:  # noqa: BLE001 - voice + music is fine
                            model_warnings.append(f"sound effects skipped: {_sexc}")
                    meta = None
                    # 25 Dec 2026 (owner): guides' look for every reel here:
                    # its template, fonts, layouts, palettes, mascot, captions,
                    # scenes timed to their lines. GUIDES_LOOK=off goes back.
                    from content_platform import guides_engine as _ge
                    if _ge.enabled():
                        try:
                            from content_platform.guides_engine.render import qa as _ge_qa
                            from content_platform.guides_engine.render import render as _ge_render
                            meta = _ge_render(lesson, attempt_dir / "guides_look", audio,
                                              scene_seconds=scene_seconds,
                                              explainer=bool(spec.get("simple_explainer")))
                            qa = _ge_qa(meta, attempt_dir / "qa")
                            spec["renderer"] = meta["renderer"]
                            spec["design"] = meta.get("design")
                        except Exception as _ge_exc:  # noqa: BLE001
                            # He called the old look "worst editing": no
                            # silent fall back to it; this attempt fails.
                            model_warnings.append(f"guides look render failed: {_ge_exc}")
                            raise
                    if meta is None:
                        if spec.get("simple_explainer"):
                            from content_platform.explainer.render import render as _gl_render  # noqa: F811
                        meta = _gl_render(lesson, attempt_dir, audio,
                                          scene_seconds=scene_seconds,
                                          poster_path=_poster["path"])
                        qa = qa_video(Path(meta["video"]), attempt_dir / "qa",
                                      duration=2.0 + scene_seconds * len(lesson.scenes))
                    spec["guides_qa"] = qa
                    if qa.get("blockers"):
                        model_warnings.append(f"guides frame QA: {qa['blockers']}")
                    rendered = {"video": Path(meta["video"]),
                                "cover": Path(meta["cover"]), "audio": audio, **meta}
                    media_assets = {"video": str(rendered["video"]),
                                    "cover": str(rendered["cover"])}
                    media_paths = [str(rendered["video"]), str(rendered["cover"])]
                elif fmt == "carousel":
                    slide_paths = self.carousel_renderer.render(spec := self.carousel_gen.generate(cid, brief, keyword=reel_keyword), attempt_dir)
                    media_assets = {"slides": [str(p) for p in slide_paths]}
                    media_paths = [str(p) for p in slide_paths]
                elif fmt == "guide":
                    spec = self.guide_gen.generate(cid, brief, target_pages=guide_target_pages)
                    slug = "".join(c if c.isalnum() else "-" for c in topic.lower()).strip("-")[:48]
                    pdf_filename = f"{slug}-{cid}-attempt-{qa_attempt}.pdf"
                    pdf_path = self.pdf_renderer.render(spec, output_root / "guides" / pdf_filename)
                    media_assets = {"pdf": str(pdf_path)}
                    media_paths = [str(pdf_path)]
                else:
                    raise ValueError(f"Unsupported format: {fmt}")

                gate = self.quality_gate.evaluate(fmt, spec, media_assets=media_assets)
                # QA_STRICT (25 Dec 2026, owner: checks block, not warn): a
                # reel with rendered-frame or visual defects, or a script
                # written by the offline mock model, is not posted, even on
                # the last attempt. QA_STRICT=off restores warn-and-publish.
                strict_qa = os.environ.get("QA_STRICT", "on").strip().lower() != "off"
                if fmt == "reel" and (spec.get("guides_qa") or {}).get("blockers"):
                    # Rendered-frame QA defects loop back.
                    if qa_attempt < max_qa_attempts or strict_qa:
                        gate.blockers.extend(
                            f"frame QA: {b}" for b in spec["guides_qa"]["blockers"])
                        gate.approved = False
                if (fmt == "reel" and strict_qa and not spec.get("trap_series")
                        and self.gateway.describe().get("used_mock")):
                    gate.blockers.append(
                        "mock model content: the script came from the offline mock "
                        "model, not a real model (add a model key)")
                    gate.approved = False
                # Strict visual QA loop-back (owner 19 Dec: loop until QA
                # passes): fill/overlap/safe/hook/outro defects loop to the
                # design+editing managers with exact blockers. Only on the
                # final attempt do non-catastrophic visual defects downgrade
                # to loud warnings so the slot never empties.
                if fmt == "reel":
                    visual = strict_visual_blockers(
                        {**spec, "keyword": reel_keyword or spec.get("keyword")})
                    if visual and qa_attempt < max_qa_attempts:
                        route = route_failure("qa", "; ".join(visual))
                        print(f"::warning title=Visual QA loop-back::attempt "
                              f"{qa_attempt} route={route['department']}/"
                              f"{route['manager']} repair={route['repair_ladder'][0]}"
                              f" :: {'; '.join(visual)[:300]}", flush=True)
                        gate.blockers.extend(visual)
                        gate.approved = False
                    elif visual and strict_qa:
                        gate.blockers.extend(f"visual QA: {v}" for v in visual)
                        gate.approved = False
                    elif visual:
                        warning = ("Strict visual QA defects on final attempt "
                                   "(publishing, never empty slot): "
                                   + "; ".join(visual))
                        loud_model_warning(warning)
                        gate.warnings.extend(visual)
                qa_history.append({
                    "attempt": qa_attempt,
                    "approved": gate.approved,
                    "overall_score": gate.overall_score,
                    "blockers": gate.blockers,
                    "qa_report": gate.qa_report,
                })
                print(f"TIMING {fmt} attempt {qa_attempt} render+qa "
                      f"{_elapsed():.0f}s approved={gate.approved}", flush=True)
                # Final attempt (or budget exhausted): warn-publish.
                # Non-catastrophic QA blockers (layout estimate, factual
                # flags, duplicate-body class already repaired upstream)
                # downgrade to loud warnings — slot never empties.
                # Only broken media / exact duplicate still blocks.
                _catastrophic = ("missing reel video", "no audio",
                                 "audio stream", "mean volume",
                                 "missing carousel slide", "missing pdf",
                                 "valid %pdf", "could not probe",
                                 "exact duplicate reel")
                if not gate.approved and media_paths and (
                        qa_attempt >= max_qa_attempts or (qa_attempt >= 2 and _elapsed() > budget)):
                    hard = [b for b in gate.blockers
                            if any(m in b.lower() for m in _catastrophic)
                            or (strict_qa and b.startswith(("frame QA:", "visual QA:",
                                                            "mock model content")))]
                    soft = [b for b in gate.blockers if b not in hard]
                    if soft and not hard:
                        warning = ("QA blockers on final attempt downgraded "
                                   "to warnings (publishing, never empty "
                                   "slot): " + "; ".join(soft))
                        loud_model_warning(warning)
                        model_warnings.append(warning)
                        gate.warnings.extend(soft)
                        gate.blockers = []
                        gate.approved = True
                if gate.approved:
                    break
                if qa_attempt >= 2 and qa_attempt < max_qa_attempts and _elapsed() > budget:
                    logger.warning(
                        "Pipeline budget %.0fs exceeded (%.0fs); skipping QA "
                        "rework instead of timing out unpublished", budget, _elapsed())
                    break
                if qa_attempt < max_qa_attempts:
                    feedback = {
                        "format": fmt,
                        "attempt": qa_attempt,
                        "overall_score": gate.overall_score,
                        "required_minimum_exclusive": 7.5,
                        "blockers": gate.blockers,
                        "technical_qa_report": gate.qa_report,
                    }
                    t_research, revised_research = self.orchestrator.execute_task(
                        "research_agent",
                        "rework_research_after_qa",
                        {
                            "topic": brief.get("topic", topic),
                            "category": category,
                            "current_brief": brief,
                            "revision_feedback": feedback,
                        },
                    )
                    if (revised_research.used_fallback or revised_research.used_mock
                            or revised_research.used_model_fallback):
                        warning = (
                            "Research rework fell back "
                            f"({revised_research.model_provider}/"
                            f"{revised_research.model_name}: "
                            f"{revised_research.fallback_reason}); keeping "
                            "topic-specific brief and publishing with warning")
                        loud_model_warning(warning)
                        model_warnings.append(warning)
                    if revised_research.success and revised_research.data:
                        brief = {**brief, **revised_research.data}
                        brief, _changed = sanitize_brief(brief)
                        research_res = revised_research
                        if str(brief.get("topic", "")).strip().casefold() != topic.strip().casefold():
                            raise RuntimeError("Research rework changed the requested topic; publishing blocked.")
                        agent_exec_ids.append(t_research["task_id"])
                    t_rework, revised_strategy = self.orchestrator.execute_task(
                        "content_strategy_agent",
                        "rework_content_after_qa",
                        {"brief": brief, "format": fmt, "qa_feedback": feedback},
                    )
                    if revised_strategy.success and revised_strategy.data:
                        strategy = {**strategy, **revised_strategy.data}
                        strategy, _changed = sanitize_strategy(
                            strategy, brief,
                            force_cards=bool(revised_strategy.used_mock
                                             or revised_strategy.used_fallback))
                        strategy_res = revised_strategy
                        agent_exec_ids.append(t_rework["task_id"])

            if gate is None or not gate.approved:
                final_score = gate.overall_score if gate else 0.0
                final_blockers = gate.blockers if gate else ["QA did not return a result."]
                self.registry.update_item(
                    cid,
                    status="qa_blocked",
                    qa_score=final_score,
                    qa_history=qa_history,
                )
                self.archive.archive_report(
                    "quality_assurance",
                    f"{cid}_qa.json",
                    {"content_id": cid, "format": fmt, "approved": False, "attempts": qa_history},
                )
                results["items"].append({
                    "content_id": cid,
                    "format": fmt,
                    "approved": False,
                    "qa_score": final_score,
                    "qa_attempts": len(qa_history),
                    "blockers": final_blockers,
                })
                continue

            if fmt == "reel" and spec.get("studio"):
                try:
                    self.reel_studio.remember_hook(cid, brief["topic"], spec["hook"], spec["studio"]["hook_pattern"])
                except OSError as exc:
                    logger.warning("Could not save hook history (%s).", exc)

            stored_records = []
            for idx, mpath in enumerate(media_paths):
                stored_records.append(self.storage.store_asset(cid, f"{fmt}_{idx}", Path(mpath)))

            per_reel_offer = None
            if fmt in ("reel", "carousel"):
                # Build this Reel's own PDF + registry entry now (post-QA). Both live
                # under data/lead_magnet/, so the workflow's git add -A persist step
                # commits them before publishing and the DM link is live in time.
                try:
                    per_reel_offer = create_per_reel_lead_magnet(
                        spec, brief, content_id=cid, keyword=reel_keyword,
                        root=self.config.root_dir,
                    )
                    if per_reel_offer["keyword"] != reel_keyword:
                        logger.warning(
                            "Per-Reel keyword %s was taken; caption offers %s instead.",
                            reel_keyword, per_reel_offer["keyword"],
                        )
                except Exception as exc:  # noqa: BLE001 - auto-generate fallback, never block
                    logger.warning("Per-Reel PDF failed (%s); generating fallback PDF.", exc)
                    try:
                        from content_platform.lead_magnet.per_reel import (
                            create_fallback_lead_magnet)
                        per_reel_offer = create_fallback_lead_magnet(
                            spec, content_id=cid, keyword=reel_keyword,
                            root=self.config.root_dir)
                    except Exception as exc2:  # noqa: BLE001
                        logger.warning("Fallback PDF failed (%s); catalog guide.", exc2)
            caption_info = self.caption_gen.generate(
                spec, category=category, pillar=pillar, per_reel=per_reel_offer
            )
            # Every post (27 Dec 2026): keyword PDF CTA line 1, hook
            # line 2, save/follow line 3. Auto-fix prepends the CTA if
            # line 1 is not already the keyword line.
            kw = (per_reel_offer or {}).get("keyword") or reel_keyword
            _cap_lines = caption_info["caption"].splitlines()
            if kw and not (_cap_lines and kw.upper() in _cap_lines[0].upper()
                           and _cap_lines[0].startswith("📘 Comment")):
                _cap_lines = [ln for ln in _cap_lines
                              if not ln.startswith("📘 Comment")]
                _cap_lines[0:0] = [f"📘 Comment {kw} and I'll DM you the free PDF."]
                caption_info["caption"] = "\n".join(_cap_lines)
                logger.warning("Caption keyword line auto-fixed for %s", kw)
            if fmt == "reel" and spec.get("uniqueness"):
                try:
                    from content_platform.agents.uniqueness import (
                        fingerprint, record_history)
                    record_history({**fingerprint(spec["uniqueness"]),
                                    "combo_id": spec["uniqueness"]["combo_id"],
                                    "position": spec["uniqueness"]["position"],
                                    "content_id": cid})
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Uniqueness history record failed (%s).", exc)
            queue_entry = None
            if fmt in ("reel", "carousel"):
                queue_entry = self.pub_queue.enqueue(
                    content_id=cid,
                    content_format=fmt,
                    caption=caption_info["caption"],
                    hashtags=caption_info["hashtags"],
                    media_paths=[r["path"] for r in stored_records],
                    qa_score=gate.overall_score,
                    max_retries=3,
                    priority=80 if deep_reel else (60 if fmt == "carousel" else 50),
                )
                if fmt == "reel" and queue_entry is not None:
                    try:
                        self.pub_queue.update_item(
                            cid, publish_tags=spec.get("guides_lesson") or {},
                            guides_lesson=spec.get("guides_lesson") or {},
                            keyword=reel_keyword, thumb_offset_ms=250)
                    except Exception:
                        pass
            self.registry.update_item(
                cid,
                status="approved" if queue_entry else "qa_passed",
                qa_score=gate.overall_score,
                qa_history=qa_history,
                assets={"stored": [r["path"] for r in stored_records]},
            )
            self.archive.archive_report(
                "quality_assurance",
                f"{cid}_qa.json",
                {"content_id": cid, "format": fmt, "approved": gate.approved, "score": gate.overall_score, "report": gate.qa_report},
            )

            if fmt == "reel":
                archive_dir = self.archive.archive_reel(
                    content_id=cid,
                    spec=spec,
                    caption_text=caption_info["caption"],
                    video_path=rendered["video"],
                    cover_path=rendered["cover"],
                    audio_path=rendered["audio"],
                    category=category,
                    quality_score=gate.overall_score,
                    agent_execution_ids=agent_exec_ids,
                    model_provider=research_res.model_provider or "unknown",
                    model_name=research_res.model_name or "unknown",
                    model_info={**self.gateway.describe(),
                                "research": self._agent_model_info(research_res),
                                "strategy": self._agent_model_info(strategy_res),
                                "warnings": model_warnings},
                )
            elif fmt == "carousel":
                archive_dir = self.archive.archive_carousel(
                    content_id=cid,
                    spec=spec,
                    caption_text=caption_info["caption"],
                    slide_paths=slide_paths,
                    category=category,
                    quality_score=gate.overall_score,
                    agent_execution_ids=agent_exec_ids,
                    model_provider=research_res.model_provider or "unknown",
                    model_name=research_res.model_name or "unknown",
                    model_info={**self.gateway.describe(),
                                "research": self._agent_model_info(research_res),
                                "strategy": self._agent_model_info(strategy_res),
                                "warnings": model_warnings},
                )
            else:
                archive_dir = self.archive.archive_guide(
                    content_id=cid,
                    spec=spec,
                    pdf_path=pdf_path,
                    category=category,
                    quality_score=gate.overall_score,
                    agent_execution_ids=agent_exec_ids,
                    model_provider=research_res.model_provider or "unknown",
                    model_name=research_res.model_name or "unknown",
                    model_info={**self.gateway.describe(),
                                "research": self._agent_model_info(research_res),
                                "strategy": self._agent_model_info(strategy_res),
                                "warnings": model_warnings},
                )

            results["items"].append(
                {
                    "content_id": cid,
                    "format": fmt,
                    "approved": True,
                    "qa_score": gate.overall_score,
                    "qa_attempts": len(qa_history),
                    "queue_status": queue_entry["approval_status"] if queue_entry else "not_applicable",
                    "media_paths": [r["path"] for r in stored_records],
                    "archive_dir": str(archive_dir),
                    "lead_magnet": caption_info.get("lead_magnet"),
                }
            )

        # Explicitly associate generated Guide PDF with generated Reel (if both succeeded)
        approved_reel = next((i for i in results["items"] if i["format"] == "reel" and i.get("approved")), None)
        approved_guide = next((i for i in results["items"] if i["format"] == "guide" and i.get("approved")), None)
        if approved_reel and approved_guide:
            guide_path = Path(approved_guide["media_paths"][0])
            pdf_filename = guide_path.name
            base_url = (
                self.config.settings.get("lead_magnet", {})
                .get("github_pages_guides_base_url", "https://dataaimentor.github.io/guides")
                .rstrip("/")
            )
            direct_url = f"{base_url}/{pdf_filename}"
            self.registry.associate_pdf(
                reel_content_id=approved_reel["content_id"],
                guide_id=approved_guide["content_id"],
                pdf_filename=pdf_filename,
                pdf_path=str(guide_path),
                pdf_url=direct_url,
                lead_magnet_enabled=True,
                comment_trigger_enabled=True,
            )
            self.archive.link_reel_and_guide(
                reel_id=approved_reel["content_id"],
                guide_id=approved_guide["content_id"],
                pdf_url=direct_url,
            )
            approved_reel["associated_guide_id"] = approved_guide["content_id"]
            approved_reel["associated_pdf_url"] = direct_url

        # Step 5: Model Reliability Agent evaluation of pipeline telemetry
        t_rel, rel_res = self.orchestrator.execute_task(
            "reliability_agent",
            "evaluate_pipeline_health",
            {"health_summary": self.health.get_summary()},
        )
        self.archive.archive_report(
            "model_evaluations",
            f"eval_{t_rel['task_id']}.json",
            {"task_id": t_rel["task_id"], "health_summary": self.health.get_summary(), "evaluation": rel_res.data},
        )
        results["reliability"] = rel_res.data
        results["model_info"] = self.gateway.describe()
        results["model_warnings"] = model_warnings + [
            str(e.get("message")) for e in self.gateway.events if e.get("message")
        ]
        if results["model_info"].get("used_mock") or results["model_info"].get("used_fallback"):
            loud_model_warning(
                "Run finished with MOCK/FALLBACK model content: "
                f"actual={results['model_info'].get('actual')} "
                f"events={len(self.gateway.events)} (see result file model_info)")
        return results
