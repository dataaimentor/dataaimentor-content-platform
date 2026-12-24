"""CLI entry point to run the full end-to-end content pipeline."""

from __future__ import annotations

import argparse
import json
import sys as _sys
from os import environ as _environ
from pathlib import Path as _Path
_SRC = str(_Path(__file__).resolve().parents[1] / "src")
if _SRC not in _sys.path:
    _sys.path.insert(0, _SRC)

from content_platform.core.pipeline import ContentPipeline
from content_platform.core.state_manager import StateManager
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.intelligence.topic_discovery import TopicDiscovery
from content_platform.utils.config_loader import load_platform_config


SONG_SLOT_PAUSED_UNTIL_DEFAULT = "2026-12-31"


def song_slot_paused(until: str | None, today=None) -> bool:
    """True while the 17:00 song slot is paused (IST date, inclusive)."""
    import datetime as _dt
    value = (until if until is not None else SONG_SLOT_PAUSED_UNTIL_DEFAULT).strip()
    if not value or value.lower() in ("none", "off", "false", "0"):
        return False
    try:
        end = _dt.date.fromisoformat(value)
    except ValueError:
        return False
    if today is None:
        today = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=5, minutes=30))).date()
    return today <= end


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Data AI Mentor content pipeline")
    parser.add_argument("--topic", default="", help="Technical topic to produce")
    parser.add_argument("--auto-topic", action="store_true", help="Pick next non-duplicate topic automatically")
    parser.add_argument("--category", default="Data Engineering", help="Topic category")
    parser.add_argument("--pillar", default="Data Engineering", choices=["Data Engineering", "AI Engineering"])
    parser.add_argument(
        "--formats",
        nargs="+",
        default=["reel", "carousel", "guide"],
        choices=["reel", "carousel", "guide"],
    )
    parser.add_argument("--target-pages", type=int, default=20, help="Target page count for PDF guide")
    parser.add_argument("--deep-reel", action="store_true", help="Generate >30s deep explainer Reel")
    parser.add_argument("--song-reel", action="store_true", help="Song Reel: topic explained as a song (17:00 IST slot)")
    parser.add_argument("--explainer", action="store_true",
                        help="Simple explainer (17:00 IST slot): next everyday-picture explainer")
    parser.add_argument("--topic-offset", type=int, default=None,
                        help="Fresh-topic candidate index (default: 1 for song slot, 0 otherwise; "
                             "parallel runs must use different offsets)")
    parser.add_argument("--result-file", default="", help="Write the complete pipeline result JSON to this path")
    args = parser.parse_args()

    # 24 Dec 2026 review (user approved): two reels a day for a week so each
    # post can earn its reach. The 17:00 IST song slot exits without
    # generating or publishing until SONG_SLOT_PAUSED_UNTIL (IST date,
    # inclusive). Set SONG_SLOT_PAUSED_UNTIL=none to run it again early.
    # 25 Dec 2026 (owner): the 17:00 slot becomes one simple explainer a day.
    # If every explainer is used or EXPLAINERS=off, it falls back to the
    # paused song slot below (which exits without posting).
    explainer_topic = None
    if args.explainer and not args.topic.strip():
        try:
            from content_platform import explainer as _explainer
            if _explainer.enabled():
                from content_platform.core.state_manager import StateManager as _SM
                from content_platform.intelligence.content_registry import ContentRegistry as _CR
                _cfg = load_platform_config()
                _items = _CR(_SM(_cfg.resolve_path("data_dir"), _cfg.resolve_path("schemas_dir"))).list_items()
                _e = _explainer.next_explainer(_items)
                explainer_topic = _e["title"] if _e else None
        except Exception as _exc:  # noqa: BLE001 - never blocks the slot
            print(f"explainer pick skipped: {_exc}", flush=True)
        if explainer_topic:
            print(f"simple explainer: {explainer_topic}", flush=True)
            args.topic, args.auto_topic, args.song_reel = explainer_topic, False, False
        else:
            args.song_reel = True
    elif args.explainer:
        args.auto_topic = False
    if args.song_reel and song_slot_paused(_environ.get("SONG_SLOT_PAUSED_UNTIL")):
        print("song slot paused (24 Dec review): nothing generated or published", flush=True)
        if args.result_file:
            _Path(args.result_file).parent.mkdir(parents=True, exist_ok=True)
            _Path(args.result_file).write_text(json.dumps(
                {"items": [], "skipped": "song slot paused"}) + "\n", encoding="utf-8")
        return

    cfg = load_platform_config()
    topic = args.topic.strip()
    category = args.category
    pillar = args.pillar

    # Per-slot topic offset: parallel standard+song runs read identical
    # registry state, so deterministic candidate[0] collided
    # (CLICKSTREAM x2, 19 Dec). Song takes candidate[1]; sequential
    # runs just swap order, no topic is skipped (see next_topic).
    topic_offset = (args.topic_offset if args.topic_offset is not None
                    else 1 if args.song_reel else 0)
    # Keyword-level guard: topics whose per-reel keyword/PDF was
    # registered within cooldown are excluded even if the content
    # registry entry is missing.
    registry_exclude: list[str] = []
    try:
        import datetime as _dt
        _reg_path = cfg.resolve_path("data_dir") / "lead_magnet" / "registry.json"
        _entries = json.loads(_reg_path.read_text(encoding="utf-8")).get("entries", [])
        _cooldown = int(cfg.strategy.get("deduplication", {}).get("cooldown_days", 30))
        _cutoff = _dt.date.today() - _dt.timedelta(days=_cooldown)
        for _e in _entries:
            try:
                _d = _dt.date.fromisoformat(str(_e.get("date") or ""))
            except ValueError:
                continue
            _title = str(_e.get("title") or "").strip()
            if _d >= _cutoff and _title:
                registry_exclude.append(
                    _title[:-6].strip() if _title.endswith(" Guide") else _title)
    except Exception as _exc:  # noqa: BLE001 - guard must never block the slot
        print(f"lead-magnet registry exclude skipped: {_exc}")

    if args.auto_topic or not topic:
        sm = StateManager(cfg.resolve_path("data_dir"), cfg.resolve_path("schemas_dir"))
        reg = ContentRegistry(sm)
        cooldown = int(cfg.strategy.get("deduplication", {}).get("cooldown_days", 30))
        picked = TopicDiscovery().next_topic(
            reg.list_items(), cooldown_days=cooldown,
            offset=topic_offset, exclude_topics=registry_exclude)
        if not picked:
            raise RuntimeError("The topic bank is empty.")
        topic = picked["topic"]
        category = picked["category"]
        pillar = picked["pillar"]
        # Numbered SQL Trap series (25 Dec): the 08:00 standard slot runs
        # the next unused trap; once all are used it falls back to the
        # topic bank. TRAP_SERIES=off turns it off.
        if not args.song_reel:
            try:
                from content_platform import trap_series
                if trap_series.enabled():
                    trap = trap_series.next_trap(reg.list_items())
                    if trap:
                        topic = trap["title"]
                        category = trap.get("category", "SQL")
                        pillar = ("AI Engineering" if category == "Machine Learning"
                                  else "Data Engineering")
                        print(f"trap series: {topic}", flush=True)
            except Exception as _exc:  # noqa: BLE001 - never blocks the slot
                print(f"trap series skipped: {_exc}", flush=True)

    # Ops self-healing without a new workflow (Muse GitHub App cannot
    # push workflow files): OPS_MONITOR=1 polls recent Actions runs,
    # classifies failures, reruns failed jobs per config/ops_playbooks.json.
    # Warn-not-block: monitor failure never stops content generation.
    import os
    if os.environ.get("OPS_MONITOR", "").strip() == "1":
        try:
            from content_platform.ops.monitor import monitor_from_env
            print("OPS_MONITOR:", monitor_from_env(
                dry_run=os.environ.get("OPS_MONITOR_DRY_RUN") == "1"))
        except Exception as exc:  # noqa: BLE001
            print(f"OPS_MONITOR warning (continuing): {exc}")

    # Self-sustainable loop-until-approved (owner 19 Dec): any stage
    # failure loops back to its department manager with a repair
    # (alternate FREE model / fast renderer / alternate topic /
    # deterministic fallback) instead of exiting with an empty slot.
    # The publish step loops the same way; Instagram-confirmed publish
    # is the only successful exit of the whole workflow. Bounded caps
    # + loud ledger in the result file. LOOP_UNTIL_PUBLISH=0 disables.
    import os as _os
    from content_platform.core.autonomous_loop import (
        LoopExhausted, LoopPolicy, run_until_published)

    _FREE_ROTATION = [
        "openrouter/free",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        "google/gemma-4-31b-it:free",
        "z-ai/glm-5.3:free",
        "nvidia/nemotron-3.5-super-vl:free",
    ]
    _state = {"topic": topic, "category": category, "pillar": pillar}

    def _generate(ctx):
        repair = str(ctx.get("repair") or "")
        if "alternate_free_model" in repair or "shorter_prompt" in repair:
            _os.environ["CONTENT_MODEL"] = _FREE_ROTATION[
                ctx["attempt"] % len(_FREE_ROTATION)]
            print(f"LOOP repair: CONTENT_MODEL={_os.environ['CONTENT_MODEL']}",
                  flush=True)
        if repair in ("fast_renderer", "simplified_spec"):
            _os.environ["RENDER_TIME_BUDGET_SECONDS"] = "1"  # fast Pillow+FFmpeg
            print("LOOP repair: fast open-source renderer forced", flush=True)
        if ctx.get("alternate_topic") and (args.auto_topic or not args.topic.strip()):
            sm = StateManager(cfg.resolve_path("data_dir"),
                              cfg.resolve_path("schemas_dir"))
            reg = ContentRegistry(sm)
            items = reg.list_items() + [
                {"topic": t} for t in ctx.get("tried_topics", [])]
            picked = TopicDiscovery().next_topic(
                items, offset=topic_offset,
                exclude_topics=registry_exclude)
            if picked and picked["topic"] != _state["topic"]:
                print(f"LOOP repair: alternate topic {picked['topic']!r} "
                      f"(tried {ctx.get('tried_topics')})", flush=True)
                _state.update(topic=picked["topic"],
                              category=picked["category"],
                              pillar=picked["pillar"])
        _os.environ["LOOP_REPAIR"] = repair
        _os.environ["LOOP_GUARANTEED_FALLBACK"] = (
            "1" if ctx.get("guaranteed_fallback") else "0")
        pipeline = ContentPipeline(cfg)
        _state["pipeline"] = pipeline
        return pipeline.run_for_topic(
            topic=_state["topic"], category=_state["category"],
            pillar=_state["pillar"], formats=args.formats,
            guide_target_pages=args.target_pages, deep_reel=args.deep_reel, song_reel=args.song_reel)

    pipeline = None
    try:
        if _os.environ.get("LOOP_UNTIL_PUBLISH", "1").strip() == "0":
            pipeline = ContentPipeline(cfg)
            result = pipeline.run_for_topic(
                topic=topic, category=category, pillar=pillar,
                formats=args.formats, guide_target_pages=args.target_pages,
                deep_reel=args.deep_reel, song_reel=args.song_reel)
        else:
            # Generation half of loop-until-publish: loop until a
            # QA-approved item exists; publish step retries to confirm.
            outcome = run_until_published(
                _generate,
                lambda result, ctx: {"status": "ok", "deferred_to_publish_step": True},
                policy=LoopPolicy.from_env())
            result = outcome["result"]
            result["loop_ledger"] = outcome["loop_ledger"]
            result["loop_attempts"] = outcome["attempt"]
            pipeline = _state.get("pipeline")
    except LoopExhausted as exc:
        # Loud failure (never silent empty slot): result file carries the
        # full ledger; ops monitor playbooks rerun the workflow.
        if args.result_file:
            from pathlib import Path
            Path(args.result_file).write_text(json.dumps({
                "error": str(exc), "topic": _state["topic"],
                "loop_ledger": exc.ledger, "items": [],
            }, indent=2) + "\n", encoding="utf-8")
        print(f"::error title=Autonomous loop exhausted::{exc}", flush=True)
        raise
    except Exception as exc:
        # Even on failure, leave a result file naming the resolved/actual
        # model and every fallback event, so a mock run is diagnosable.
        if args.result_file:
            from pathlib import Path
            Path(args.result_file).write_text(json.dumps({
                "error": str(exc),
                "topic": topic,
                "model_info": pipeline.gateway.describe() if pipeline else {},
                "model_warnings": [
                    str(e.get("message")) for e in (pipeline.gateway.events if pipeline else [])],
            }, indent=2) + "\n", encoding="utf-8")
        raise
    rendered_result = json.dumps(result, indent=2)
    if args.result_file:
        from pathlib import Path
        Path(args.result_file).write_text(rendered_result + "\n", encoding="utf-8")
    print(rendered_result)


if __name__ == "__main__":
    main()
