"""Centralized content archive manager and automatic archive_index.json maintainer."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from content_platform.utils.hashing import hash_file


class DuplicateArchiveError(FileExistsError):
    """Raised when attempting to archive a duplicate content_id into an existing folder."""


class ArchiveManager:
    """Organizes all generated content, metadata, research, plans, and reports under archive/."""

    INDEX_FILE = "archive_index.json"

    def __init__(self, archive_root: Path) -> None:
        self.root = Path(archive_root)
        self._lock = threading.RLock()
        self._ensure_base_dirs()

    def _ensure_base_dirs(self) -> None:
        for sub in (
            "reels",
            "carousels",
            "guides",
            "others/research",
            "others/content_plans",
            "others/captions",
            "others/reports/agent_health",
            "others/reports/quality_assurance",
            "others/reports/model_evaluations",
            "others/reports/publishing",
            "others/logs/agents",
            "others/logs/generation",
            "others/logs/publishing",
        ):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _atomic_write_json(target: Path, data: dict[str, Any]) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, target)
        except BaseException:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def _load_index(self) -> dict[str, Any]:
        idx_path = self.root / self.INDEX_FILE
        if not idx_path.exists():
            return {
                "version": "1.0",
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "reels": [],
                "carousels": [],
                "guides": [],
                "research": [],
                "content_plans": [],
            }
        with idx_path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def get_index(self) -> dict[str, Any]:
        """Return the current archive_index.json dictionary."""
        with self._lock:
            return self._load_index()

    def _upsert_index_entry(self, bucket: str, id_field: str, entry: dict[str, Any]) -> None:
        with self._lock:
            idx = self._load_index()
            items = idx.setdefault(bucket, [])
            replaced = False
            for i, existing in enumerate(items):
                if existing.get(id_field) == entry.get(id_field):
                    items[i] = entry
                    replaced = True
                    break
            if not replaced:
                items.append(entry)
            idx["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._atomic_write_json(self.root / self.INDEX_FILE, idx)

    @staticmethod
    def _ym(now: datetime | None = None) -> tuple[str, str]:
        dt = now or datetime.now(timezone.utc)
        return f"{dt.year:04d}", f"{dt.month:02d}"

    @staticmethod
    def _slugify(text: str, max_len: int = 42) -> str:
        slug = "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")
        while "--" in slug:
            slug = slug.replace("--", "-")
        return slug[:max_len].strip("-") or "item"

    @staticmethod
    def _copy_with_manifest(src: Path, dest: Path) -> dict[str, Any]:
        shutil.copy2(src, dest)
        return {
            "filename": dest.name,
            "path": str(dest),
            "size_bytes": dest.stat().st_size,
            "sha256": hash_file(dest),
        }

    def _prepare_item_dir(
        self,
        bucket: str,
        item_id: str,
        title: str = "",
        now: datetime | None = None,
    ) -> Path:
        dt = now or datetime.now(timezone.utc)
        date_str = dt.date().isoformat()
        slug = self._slugify(title) if title else item_id
        folder_name = f"{date_str}-{slug}-{item_id[-6:]}" if title else f"{date_str}-{item_id}"
        target_dir = self.root / bucket / folder_name
        if target_dir.exists():
            raise DuplicateArchiveError(f"Archive directory already exists for {bucket}/{item_id}: {target_dir}")
        target_dir.mkdir(parents=True, exist_ok=False)
        return target_dir

    def archive_research(
        self,
        brief: dict[str, Any],
        agent_execution_ids: list[str] | None = None,
        model_provider: str = "unknown",
        model_name: str = "unknown",
        model_info: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> Path:
        """Archive a research brief into archive/research/YYYY/MM/<brief_id>/."""
        brief_id = brief["brief_id"]
        target_dir = self._prepare_item_dir("others/research", brief_id, title=brief.get("topic", ""), now=now)
        ts = (now or datetime.now(timezone.utc)).isoformat()

        md_lines = [
            f"# {brief['topic']}",
            "",
            f"- **Category**: {brief.get('category', '')}",
            f"- **Difficulty**: {brief.get('difficulty', '')}",
            f"- **Learning Objective**: {brief.get('learning_objective', '')}",
            "",
            "## Technical Explanation",
            brief.get("technical_explanation", ""),
            "",
            "## Key Concepts",
            *[f"- {c}" for c in brief.get("key_concepts", [])],
            "",
            "## Official References",
            *[f"- [{r['title']}]({r['url']})" for r in brief.get("official_references", [])],
        ]
        md_path = target_dir / "research.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

        meta = {
            "content_id": brief_id,
            "title": brief["topic"],
            "content_format": "research",
            "topic": brief["topic"],
            "category": brief.get("category", ""),
            "created_at": ts,
            "updated_at": ts,
            "model_provider": model_provider,
            "model_name": model_name,
            "model_info": model_info or {},
            "agent_execution_ids": agent_execution_ids or [],
            "file_manifest": [
                {"filename": "research.md", "path": str(md_path), "size_bytes": md_path.stat().st_size, "sha256": hash_file(md_path)}
            ],
        }
        self._atomic_write_json(target_dir / "metadata.json", meta)
        self._upsert_index_entry(
            "research",
            "content_id",
            {
                "content_id": brief_id,
                "title": brief["topic"],
                "created_at": ts,
                "archive_dir": str(target_dir),
            },
        )
        return target_dir

    def archive_content_plan(self, plan_id: str, plan_data: dict[str, Any], now: datetime | None = None) -> Path:
        """Archive a content plan JSON into archive/others/content_plans/YYYY/MM/."""
        year, month = self._ym(now)
        target = self.root / "others" / "content_plans" / year / month / f"{plan_id}.json"
        if target.exists():
            raise DuplicateArchiveError(f"Content plan already archived: {target}")
        self._atomic_write_json(target, plan_data)
        self._upsert_index_entry(
            "content_plans",
            "plan_id",
            {
                "plan_id": plan_id,
                "created_at": (now or datetime.now(timezone.utc)).isoformat(),
                "path": str(target),
            },
        )
        return target

    def archive_caption(self, content_id: str, caption_text: str, now: datetime | None = None) -> Path:
        """Archive caption markdown into archive/others/captions/YYYY/MM/."""
        year, month = self._ym(now)
        target_dir = self.root / "others" / "captions" / year / month
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{content_id}_caption.md"
        target.write_text(caption_text + "\n", encoding="utf-8")
        return target

    def archive_reel(
        self,
        content_id: str,
        spec: dict[str, Any],
        caption_text: str,
        video_path: Path,
        cover_path: Path,
        audio_path: Path,
        category: str,
        generation_status: str = "generated",
        approval_status: str = "awaiting_approval",
        quality_score: float | None = None,
        associated_guide_id: str | None = None,
        associated_pdf_url: str | None = None,
        model_provider: str = "unknown",
        model_name: str = "unknown",
        model_info: dict[str, Any] | None = None,
        agent_execution_ids: list[str] | None = None,
        now: datetime | None = None,
    ) -> Path:
        """Archive a complete Reel bundle under archive/reels/YYYY/MM/<content_id>/."""
        target_dir = self._prepare_item_dir("reels", content_id, title=spec.get("topic", ""), now=now)
        ts = (now or datetime.now(timezone.utc)).isoformat()

        script_lines = [f"# {spec['topic']}", "", f"**Hook:** {spec.get('hook', '')}", ""]
        for idx, sc in enumerate(spec.get("scenes", []), start=1):
            script_lines.append(f"## Scene {idx}: {sc.get('headline', '')} ({sc.get('scene_type', '')})")
            script_lines.append(str(sc.get("body", "") or ""))
            if sc.get("code"):
                code = sc["code"]
                if isinstance(code, (list, tuple)):  # lesson reels: on-screen lines
                    code = "\n".join(str(c) for c in code)
                script_lines.extend(["", f"```{sc.get('language', 'python')}", str(code), "```"])
            script_lines.extend(["", f"**Narration:** {sc.get('narration', '')}", ""])

        script_md = target_dir / "script.md"
        script_md.write_text("\n".join(script_lines), encoding="utf-8")
        caption_md = target_dir / "caption.md"
        caption_md.write_text(caption_text + "\n", encoding="utf-8")
        self.archive_caption(content_id, caption_text, now=now)

        manifest = [
            {"filename": "script.md", "path": str(script_md), "size_bytes": script_md.stat().st_size, "sha256": hash_file(script_md)},
            {"filename": "caption.md", "path": str(caption_md), "size_bytes": caption_md.stat().st_size, "sha256": hash_file(caption_md)},
            self._copy_with_manifest(Path(video_path), target_dir / f"video{Path(video_path).suffix}"),
            self._copy_with_manifest(Path(cover_path), target_dir / f"cover{Path(cover_path).suffix}"),
            self._copy_with_manifest(Path(audio_path), target_dir / f"audio{Path(audio_path).suffix}"),
        ]

        meta = {
            "content_id": content_id,
            "title": spec["topic"],
            "content_format": "reel",
            "topic": spec["topic"],
            "category": category,
            "created_at": ts,
            "updated_at": ts,
            "generation_status": generation_status,
            "approval_status": approval_status,
            "quality_score": quality_score,
            "associated_guide_id": associated_guide_id,
            "associated_reel_id": None,
            "associated_pdf_url": associated_pdf_url,
            "file_manifest": manifest,
            "model_provider": model_provider,
            "model_name": model_name,
            "model_info": model_info or {},
            "agent_execution_ids": agent_execution_ids or [],
        }
        self._atomic_write_json(target_dir / "metadata.json", meta)
        self._upsert_index_entry(
            "reels",
            "content_id",
            {
                "content_id": content_id,
                "title": spec["topic"],
                "created_at": ts,
                "approval_status": approval_status,
                "quality_status": "passed" if (quality_score or 0) >= 7.5 else "review",
                "quality_score": quality_score,
                "associated_guide_id": associated_guide_id,
                "associated_pdf_url": associated_pdf_url,
                "archive_dir": str(target_dir),
                "assets": [m["filename"] for m in manifest],
            },
        )
        return target_dir

    def archive_carousel(
        self,
        content_id: str,
        spec: dict[str, Any],
        caption_text: str,
        slide_paths: list[Path],
        category: str,
        generation_status: str = "generated",
        approval_status: str = "awaiting_approval",
        quality_score: float | None = None,
        model_provider: str = "unknown",
        model_name: str = "unknown",
        model_info: dict[str, Any] | None = None,
        agent_execution_ids: list[str] | None = None,
        now: datetime | None = None,
    ) -> Path:
        """Archive a Carousel bundle under archive/carousels/YYYY/MM/<content_id>/."""
        target_dir = self._prepare_item_dir("carousels", content_id, title=spec.get("topic", ""), now=now)
        ts = (now or datetime.now(timezone.utc)).isoformat()

        lines = [f"# {spec['topic']}", ""]
        for idx, sl in enumerate(spec.get("slides", []), start=1):
            lines.append(f"## Slide {idx}: {sl.get('title', '')}")
            for b in sl.get("bullets", []):
                lines.append(f"- {b}")
            if sl.get("code"):
                lines.extend(["", f"```{sl.get('language', 'python')}", sl["code"], "```"])
            lines.append("")

        content_md = target_dir / "content.md"
        content_md.write_text("\n".join(lines), encoding="utf-8")
        caption_md = target_dir / "caption.md"
        caption_md.write_text(caption_text + "\n", encoding="utf-8")
        self.archive_caption(content_id, caption_text, now=now)

        manifest = [
            {"filename": "content.md", "path": str(content_md), "size_bytes": content_md.stat().st_size, "sha256": hash_file(content_md)},
            {"filename": "caption.md", "path": str(caption_md), "size_bytes": caption_md.stat().st_size, "sha256": hash_file(caption_md)},
        ]
        for idx, sp in enumerate(slide_paths, start=1):
            manifest.append(self._copy_with_manifest(Path(sp), target_dir / f"slide_{idx:02d}{Path(sp).suffix}"))

        meta = {
            "content_id": content_id,
            "title": spec["topic"],
            "content_format": "carousel",
            "topic": spec["topic"],
            "category": category,
            "created_at": ts,
            "updated_at": ts,
            "generation_status": generation_status,
            "approval_status": approval_status,
            "quality_score": quality_score,
            "associated_guide_id": None,
            "associated_reel_id": None,
            "file_manifest": manifest,
            "model_provider": model_provider,
            "model_name": model_name,
            "model_info": model_info or {},
            "agent_execution_ids": agent_execution_ids or [],
        }
        self._atomic_write_json(target_dir / "metadata.json", meta)
        self._upsert_index_entry(
            "carousels",
            "content_id",
            {
                "content_id": content_id,
                "title": spec["topic"],
                "created_at": ts,
                "approval_status": approval_status,
                "quality_status": "passed" if (quality_score or 0) >= 7.5 else "review",
                "quality_score": quality_score,
                "archive_dir": str(target_dir),
                "assets": [m["filename"] for m in manifest],
            },
        )
        return target_dir

    def archive_guide(
        self,
        content_id: str,
        spec: dict[str, Any],
        pdf_path: Path,
        category: str,
        generation_status: str = "generated",
        approval_status: str = "awaiting_approval",
        quality_score: float | None = None,
        associated_reel_id: str | None = None,
        model_provider: str = "unknown",
        model_name: str = "unknown",
        model_info: dict[str, Any] | None = None,
        agent_execution_ids: list[str] | None = None,
        now: datetime | None = None,
    ) -> Path:
        """Archive a PDF Guide bundle under archive/guides/YYYY/MM/<content_id>/."""
        target_dir = self._prepare_item_dir("guides", content_id, title=spec.get("title", ""), now=now)
        ts = (now or datetime.now(timezone.utc)).isoformat()

        lines = [f"# {spec['title']}", "", f"*{spec.get('subtitle', '')}*", ""]
        for sec in spec.get("sections", []):
            lines.append(f"## {sec['heading']}")
            lines.append(sec["body"])
            if sec.get("code"):
                lines.extend(["", f"```{sec.get('language', 'python')}", sec["code"], "```"])
            lines.append("")

        guide_md = target_dir / "guide.md"
        guide_md.write_text("\n".join(lines), encoding="utf-8")
        pdf_manifest = self._copy_with_manifest(Path(pdf_path), target_dir / "guide.pdf")
        manifest = [
            {"filename": "guide.md", "path": str(guide_md), "size_bytes": guide_md.stat().st_size, "sha256": hash_file(guide_md)},
            pdf_manifest,
        ]

        meta = {
            "content_id": content_id,
            "title": spec["title"],
            "content_format": "guide",
            "topic": spec["title"],
            "category": category,
            "created_at": ts,
            "updated_at": ts,
            "generation_status": generation_status,
            "approval_status": approval_status,
            "quality_score": quality_score,
            "associated_guide_id": None,
            "associated_reel_id": associated_reel_id,
            "file_manifest": manifest,
            "model_provider": model_provider,
            "model_name": model_name,
            "model_info": model_info or {},
            "agent_execution_ids": agent_execution_ids or [],
        }
        self._atomic_write_json(target_dir / "metadata.json", meta)
        self._upsert_index_entry(
            "guides",
            "content_id",
            {
                "content_id": content_id,
                "title": spec["title"],
                "created_at": ts,
                "approval_status": approval_status,
                "quality_status": "passed" if (quality_score or 0) >= 7.5 else "review",
                "quality_score": quality_score,
                "associated_reel_id": associated_reel_id,
                "archive_dir": str(target_dir),
                "assets": [m["filename"] for m in manifest],
            },
        )
        return target_dir

    def link_reel_and_guide(
        self,
        reel_id: str,
        guide_id: str,
        pdf_url: str,
    ) -> None:
        """Update Reel and Guide metadata.json and archive_index.json with their bidirectional link."""
        with self._lock:
            idx = self._load_index()
            for r in idx.get("reels", []):
                if r["content_id"] == reel_id:
                    r["associated_guide_id"] = guide_id
                    r["associated_pdf_url"] = pdf_url
                    meta_path = Path(r["archive_dir"]) / "metadata.json"
                    if meta_path.exists():
                        meta = json.loads(meta_path.read_text(encoding="utf-8"))
                        meta["associated_guide_id"] = guide_id
                        meta["associated_pdf_url"] = pdf_url
                        meta["updated_at"] = datetime.now(timezone.utc).isoformat()
                        self._atomic_write_json(meta_path, meta)
            for g in idx.get("guides", []):
                if g["content_id"] == guide_id:
                    g["associated_reel_id"] = reel_id
                    meta_path = Path(g["archive_dir"]) / "metadata.json"
                    if meta_path.exists():
                        meta = json.loads(meta_path.read_text(encoding="utf-8"))
                        meta["associated_reel_id"] = reel_id
                        meta["updated_at"] = datetime.now(timezone.utc).isoformat()
                        self._atomic_write_json(meta_path, meta)
            idx["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._atomic_write_json(self.root / self.INDEX_FILE, idx)

    def archive_report(self, category: str, filename: str, report_data: dict[str, Any]) -> Path:
        """Write an evaluation, QA, agent health, or publishing report under archive/others/reports/<category>/."""
        target = self.root / "others" / "reports" / category / filename
        self._atomic_write_json(target, report_data)
        return target
