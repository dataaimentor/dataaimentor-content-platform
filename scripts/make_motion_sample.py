"""Render minimalist-format samples THROUGH the platform (not by hand).

Three different formats (trap table / 3-tools list / system_vs split),
each: ReelGenerator -> MotionStudio agents (incl. ClutterCritic) ->
ReelRenderer (voice + Remotion). Usage:
    PYTHONPATH=src python scripts/make_motion_sample.py [output_dir]
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from content_platform.agents.motion_studio import MotionStudio  # noqa: E402
from content_platform.core.state_manager import StateManager  # noqa: E402
from content_platform.generators.reel_generator import ReelGenerator  # noqa: E402
from content_platform.renderers.reel_renderer import ReelRenderer  # noqa: E402

SAMPLES = [
    ("trap", "interview_trap", "TRUNCATE", {
        "topic": "SQL TRUNCATE rollback trap",
        "difficulty": "intermediate",
        "learning_objective": "TRUNCATE is transactional in Postgres, not MySQL.",
        "technical_explanation": "In Postgres, TRUNCATE inside a transaction rolls back.",
        "key_concepts": ["Keep the table", "Rollback must work", "DROP deletes structure"],
        "common_mistakes": ["Assuming TRUNCATE can never roll back."],
        "practical_example": {
            "explanation": "Rows return after rollback in Postgres.",
            "code": "BEGIN;\nTRUNCATE employees;\nROLLBACK;",
            "language": "sql", "expected_output": "all rows restored"},
        "official_references": [{"url": "https://www.postgresql.org/docs/"}],
    }, {"hook": "TRUNCATE cannot roll back. Right?"}),
    ("list", "oss_tool_showcase", "FREETOOLS", {
        "topic": "3 free open-source data tools",
        "difficulty": "beginner",
        "learning_objective": "DuckDB, Polars and Iceberg replace heavy stacks.",
        "technical_explanation": "Small open tools now do warehouse-scale work.",
        "key_concepts": ["DuckDB", "Polars", "Apache Iceberg"],
        "common_mistakes": ["Paying for a warehouse to query CSV files."],
        "practical_example": {
            "explanation": "Query Parquet directly, no server.",
            "code": "duckdb -c \"SELECT * FROM 'data.parquet'\"",
            "language": "sql", "expected_output": "answer in milliseconds"},
        "official_references": [{"url": "https://duckdb.org/"}],
    }, {"hook": "Skip the warehouse. 3 free tools."}),
    ("split", "system_vs", "SYSTEM", {
        "topic": "ChatGPT alone vs ChatGPT with MCP",
        "difficulty": "intermediate",
        "learning_objective": "MCP gives the model your real data and tools.",
        "technical_explanation": "Same model, same topic. Only the system changes.",
        "key_concepts": ["Same task", "Same model", "Receipts"],
        "common_mistakes": ["Pasting data into chat by hand."],
        "practical_example": {
            "explanation": "MCP queries Postgres directly.",
            "code": "mcp: postgres.query(...)",
            "language": "python", "expected_output": "live answer, no paste"},
        "official_references": [{"url": "https://modelcontextprotocol.io/"}],
    }, {"hook": "Same model. One has your data.",
        "vs_left": "ChatGPT alone", "vs_right": "With MCP"}),
]


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output" / "motion-sample-v5"
    only = sys.argv[2] if len(sys.argv) > 2 else ""
    for name, archetype, keyword, brief, strategy in SAMPLES:
        if only and name != only:
            continue
        dest = out / name
        dest.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            state = StateManager(data_dir=Path(tmp) / "data", schemas_dir=ROOT / "schemas")
            spec = ReelGenerator(state).generate(
                f"cnt-sample-{name}", brief,
                {**strategy, "archetype": archetype},
                keyword=keyword, motion_mode=True)
        spec = MotionStudio().run(spec, brief)
        (dest / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
        print(name, "format:", spec.get("format"),
              "blockers:", spec["motion_studio"]["blockers"])
        renderer = ReelRenderer(ROOT / "templates" / "reels" / "reel_template.html")
        renderer.tts_retry_delays = ()
        rendered = renderer.render(spec, dest)
        print(name, "rendered:", {k: str(v) for k, v in rendered.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
