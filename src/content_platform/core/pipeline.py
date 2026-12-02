"""End-to-end sequential content production pipeline."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from content_platform.agents.content_strategy_agent import ContentStrategyAgent
from content_platform.agents.reliability_agent import ReliabilityAgent
from content_platform.agents.research_agent import ResearchAgent
from content_platform.agents.technical_qa_agent import TechnicalQAAgent
from content_platform.core.event_manager import EventManager
from content_platform.core.orchestrator import Orchestrator
from content_platform.core.state_manager import StateManager
from content_platform.core.task_manager import TaskManager
from content_platform.generators.caption_generator import CaptionGenerator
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
from content_platform.storage.archive_manager import ArchiveManager
from content_platform.storage.local_storage import LocalStorage
from content_platform.storage.media_url_resolver import MediaURLResolver, MediaURLUnavailableError
from content_platform.utils.config_loader import PlatformConfig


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
        self.carousel_gen = CarouselGenerator(self.state)
        self.guide_gen = GuideGenerator(self.state)
        self.caption_gen = CaptionGenerator()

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

    def run_for_topic(
        self,
        topic: str,
        category: str,
        pillar: str,
        formats: list[str] | None = None,
        guide_target_pages: int = 3,
        deep_reel: bool = False,
    ) -> dict[str, Any]:
        """Run research -> strategy -> generate -> render -> QA -> store -> queue (awaiting approval)."""
        formats = formats or ["reel"]
        t_res, research_res = self.orchestrator.execute_task(
            "research_agent",
            "research_topic",
            {"topic": topic, "category": category},
        )
        brief = research_res.data

        t_strat, strategy_res = self.orchestrator.execute_task(
            "content_strategy_agent",
            "plan_content",
            {"brief": brief},
        )
        strategy = strategy_res.data
        agent_exec_ids = [t_res["task_id"], t_strat["task_id"]]

        # Archive research brief and strategy plan
        try:
            self.archive.archive_research(brief, agent_execution_ids=[t_res["task_id"]])
        except FileExistsError:
            pass
        plan_id = f"plan_{brief['brief_id']}_{t_strat['task_id'][-6:]}"
        self.archive.archive_content_plan(
            plan_id,
            {"plan_id": plan_id, "topic": topic, "brief_id": brief["brief_id"], "strategy": strategy, "formats": formats},
        )

        output_root = self.config.resolve_path("output_dir")
        results: dict[str, Any] = {"brief": brief, "strategy": strategy, "items": []}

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

            if fmt == "reel":
                spec = self.reel_gen.generate(cid, brief, strategy, deep_mode=deep_reel)
                rendered = self.reel_renderer.render(spec, output_root / "reels" / cid)
                media_assets = {
                    "video": str(rendered["video"]),
                    "cover": str(rendered["cover"]),
                    "audio_fallback": bool(rendered.get("audio_fallback", False)),
                }
                media_paths = [str(rendered["video"]), str(rendered["cover"])]
            elif fmt == "carousel":
                spec = self.carousel_gen.generate(cid, brief)
                slide_paths = self.carousel_renderer.render(spec, output_root / "carousels" / cid)
                media_assets = {"slides": [str(p) for p in slide_paths]}
                media_paths = [str(p) for p in slide_paths]
            elif fmt == "guide":
                spec = self.guide_gen.generate(cid, brief, target_pages=guide_target_pages)
                slug = "".join(c if c.isalnum() else "-" for c in topic.lower()).strip("-")[:48]
                pdf_filename = f"{slug}-{cid}.pdf"
                pdf_path = self.pdf_renderer.render(spec, output_root / "guides" / pdf_filename)
                media_assets = {"pdf": str(pdf_path)}
                media_paths = [str(pdf_path)]
            else:
                raise ValueError(f"Unsupported format: {fmt}")

            gate = self.quality_gate.evaluate(fmt, spec, media_assets=media_assets)
            qa_approved = gate.approved
            # A failed or unavailable QA review must not erase generated work.
            # Keep the artifact in the archive as qa_blocked, but never enqueue it.
            if not qa_approved:
                self.registry.update_item(
                    cid,
                    status="qa_blocked",
                    qa_score=gate.overall_score,
                    qa_history=[{"approved": False, "blockers": gate.blockers}],
                )

            # Meta carousel child containers require JPEG images. Keep PNG archives,
            # but create RGB JPEG copies for the publishing package.
            if fmt == "carousel":
                from PIL import Image

                jpeg_paths: list[str] = []
                for idx, slide_path in enumerate(media_paths):
                    jpeg_path = Path(slide_path).with_name(f"slide-{idx + 1:02d}.jpg")
                    with Image.open(slide_path) as image:
                        image.convert("RGB").save(jpeg_path, format="JPEG", quality=92, optimize=True)
                    jpeg_paths.append(str(jpeg_path))
                media_paths = jpeg_paths

            stored_records = []
            for idx, mpath in enumerate(media_paths):
                stored_records.append(self.storage.store_asset(cid, f"{fmt}_{idx}", Path(mpath)))

            queue_entry = {"approval_status": "not_applicable"}
            public_media_urls: list[str] = []
            storage_error: str | None = None
            # Local storage is the default. Public URLs are optional and supplied by
            # an external HTTPS origin; no object-storage vendor or credentials are required.
            media_url_resolver = MediaURLResolver(self.config.resolve_path("storage_dir"))
            public_media_urls: list[str] = []
            storage_error: str | None = None
            if media_url_resolver.public_base_url:
                try:
                    public_media_urls = [
                        media_url_resolver.resolve(record["path"])
                        for record in stored_records
                    ]
                except (MediaURLUnavailableError, FileNotFoundError) as exc:
                    storage_error = str(exc)
                    public_media_urls = []

            caption_info = self.caption_gen.generate(spec, category=category)
            if fmt in ("reel", "carousel"):
                # Only QA-approved content with verified public URLs may enter the
                # publishing queue. Drafts remain archived when QA or storage blocks.
                if not qa_approved:
                    queue_entry = {"approval_status": "blocked_qa", "blockers": gate.blockers}
                elif bool(public_media_urls) and len(public_media_urls) == len(stored_records):
                    queue_entry = self.pub_queue.enqueue(
                        content_id=cid,
                        content_format=fmt,
                        caption=caption_info["caption"],
                        hashtags=caption_info["hashtags"],
                        media_paths=[r["path"] for r in stored_records],
                        media_urls=public_media_urls,
                        qa_score=gate.overall_score,
                        provider=os.environ.get("PUBLISH_PROVIDER", self.config.settings.get("publishing", {}).get("default_provider", "meta")),
                    )
                else:
                    queue_entry = {
                        "approval_status": "blocked_storage",
                        "storage_error": storage_error or "PUBLIC_MEDIA_BASE_URL is not configured; local generation and archiving completed, but publishing requires public HTTPS media URLs.",
                    }
            elif fmt == "guide" and public_media_urls:
                # The guide's direct URL is captured and associated only after the
                # upload has passed the public HEAD reachability check.
                guide_public_url = public_media_urls[0]
            else:
                guide_public_url = None
            self.registry.update_item(
                cid,
                status="approved" if qa_approved else "qa_blocked",
                qa_score=gate.overall_score,
                qa_history=[{
                    "approved": qa_approved,
                    "score": gate.overall_score,
                    "blockers": gate.blockers,
                }],
                assets={
                    "stored": [r["path"] for r in stored_records],
                    "public_urls": public_media_urls,
                },
            )
            self.archive.archive_report(
                "quality_assurance",
                f"{cid}_qa.json",
                {"content_id": cid, "format": fmt, "approved": qa_approved, "score": gate.overall_score, "blockers": gate.blockers, "report": gate.qa_report},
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
                    approval_status="approved" if qa_approved else "qa_blocked",
                    quality_score=gate.overall_score,
                    agent_execution_ids=agent_exec_ids,
                )
            elif fmt == "carousel":
                archive_dir = self.archive.archive_carousel(
                    content_id=cid,
                    spec=spec,
                    caption_text=caption_info["caption"],
                    slide_paths=slide_paths,
                    category=category,
                    approval_status="approved" if qa_approved else "qa_blocked",
                    quality_score=gate.overall_score,
                    agent_execution_ids=agent_exec_ids,
                )
            else:
                archive_dir = self.archive.archive_guide(
                    content_id=cid,
                    spec=spec,
                    pdf_path=pdf_path,
                    category=category,
                    approval_status="approved" if qa_approved else "qa_blocked",
                    quality_score=gate.overall_score,
                    agent_execution_ids=agent_exec_ids,
                )

            results["items"].append(
                {
                    "content_id": cid,
                    "format": fmt,
                    "approved": qa_approved,
                    "qa_blockers": gate.blockers,
                    "qa_score": gate.overall_score,
                    "queue_status": queue_entry["approval_status"],
                    "media_paths": [r["path"] for r in stored_records],
                    "archive_dir": str(archive_dir),
                    "public_url": public_media_urls[0] if fmt == "guide" and public_media_urls else None,
                }
            )

        # Associate a lead magnet only when its PDF has a verified public URL.
        approved_reel = next((i for i in results["items"] if i["format"] == "reel" and i.get("approved")), None)
        approved_guide = next((i for i in results["items"] if i["format"] == "guide" and i.get("approved") and i.get("public_url")), None)
        if approved_reel and approved_guide:
            guide_path = Path(approved_guide["media_paths"][0])
            pdf_filename = guide_path.name
            direct_url = approved_guide["public_url"]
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

        return results
