"""Validate config/publish_cadence.json against the cadence rules in CADENCE.md.

Plan-only config: nothing publishes from it yet. These tests keep the plan
honest -- no slot may collide with (or crowd) the guides repo lessons at
14:30/19:30 IST, and every slot must gate a real asset behind a keyword.
"""

from __future__ import annotations

import json
import re
from itertools import combinations
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((REPO_ROOT / "config" / "publish_cadence.json").read_text())
CADENCE_MD = (REPO_ROOT / "CADENCE.md").read_text()

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
# Cron day-of-week numbers (0/7 = Sunday) for each day name.
CRON_DOW = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}
IST_OFFSET_MINUTES = 5 * 60 + 30
EXPECTED_FORMATS = {
    "motion_reel",
    "opportunity_card",
    "handbook_carousel",
    "free_list",
    "community_prompt",
    "song_reel",
}
GUIDES_TIMES = {"14:30", "19:30"}


def _minutes(time_ist: str) -> int:
    assert re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time_ist), time_ist
    hours, minutes = time_ist.split(":")
    return int(hours) * 60 + int(minutes)


def test_plan_metadata() -> None:
    assert CONFIG["status"] == "plan_only_not_wired"
    assert CONFIG["timezone"] == "Asia/Kolkata"
    assert CONFIG["language"] == "en"
    assert CONFIG["account"] == "@dataaimentor"
    assert "2027-01-01" in CONFIG["goal"]


def test_guides_slots_are_the_fixed_points() -> None:
    guides = CONFIG["external_slots_do_not_touch"]
    assert {slot["time_ist"] for slot in guides} == GUIDES_TIMES
    assert all(slot["owner_repo"] == "guides" for slot in guides)
    assert all(slot["days_of_week"] == DAYS for slot in guides)


def test_every_format_has_exactly_one_slot() -> None:
    slots = CONFIG["slots"]
    assert {slot["format"] for slot in slots} == EXPECTED_FORMATS
    assert len(slots) == len(EXPECTED_FORMATS)
    assert len({slot["id"] for slot in slots}) == len(slots)
    for slot in slots:
        assert slot["days_of_week"], slot["id"]
        assert set(slot["days_of_week"]) <= set(DAYS), slot["id"]
        assert len(slot["days_of_week"]) == len(set(slot["days_of_week"])), slot["id"]
        _minutes(slot["time_ist"])


def test_no_slot_collides_with_or_crowds_guides() -> None:
    min_gap = CONFIG["min_gap_minutes_from_guides"]
    assert min_gap >= 90
    for slot in CONFIG["slots"]:
        assert slot["time_ist"] not in GUIDES_TIMES, slot["id"]
        for guides_time in GUIDES_TIMES:
            gap = abs(_minutes(slot["time_ist"]) - _minutes(guides_time))
            assert gap >= min_gap, (slot["id"], slot["time_ist"], guides_time, gap)


def test_slots_do_not_stack_on_each_other() -> None:
    min_gap = CONFIG["min_gap_minutes_between_slots"]
    assert min_gap >= 120
    for first, second in combinations(CONFIG["slots"], 2):
        shared_days = set(first["days_of_week"]) & set(second["days_of_week"])
        if not shared_days:
            continue
        gap = abs(_minutes(first["time_ist"]) - _minutes(second["time_ist"]))
        assert gap >= min_gap, (first["id"], second["id"], sorted(shared_days), gap)


def test_every_slot_has_a_required_asset_and_keyword() -> None:
    for slot in CONFIG["slots"]:
        asset = slot["asset"]
        assert asset["required"] is True, slot["id"]
        assert asset["type"] and asset["description"], slot["id"]

        keyword = slot["keyword"]
        assert keyword["required"] is True, slot["id"]
        assert keyword["mode"] == "per_post_specific", slot["id"]
        assert keyword["cta_first_line"] is True, slot["id"]
        # Example keywords are single uppercase tokens a commenter can type.
        assert re.fullmatch(r"[A-Z][A-Z0-9]{2,14}", keyword["example"]), slot["id"]


def test_cron_utc_matches_ist_time_and_days() -> None:
    for slot in CONFIG["slots"]:
        fields = slot["cron_utc"].split()
        assert len(fields) == 5, (slot["id"], slot["cron_utc"])
        minute, hour, dom, month, dow = fields
        assert (dom, month) == ("*", "*"), slot["id"]
        utc_minutes = int(hour) * 60 + int(minute)
        assert utc_minutes == _minutes(slot["time_ist"]) - IST_OFFSET_MINUTES, slot["id"]
        if dow == "*":
            assert set(slot["days_of_week"]) == set(DAYS), slot["id"]
        else:
            assert {int(day) for day in dow.split(",")} == {
                CRON_DOW[day] for day in slot["days_of_week"]
            }, slot["id"]


def test_only_the_live_morning_reel_is_enabled_by_default() -> None:
    for slot in CONFIG["slots"]:
        if slot["live_today"]:
            assert slot["id"] == "motion_reel_morning"
            assert slot["time_ist"] == "08:00"
            assert slot["enabled_by_default"] is True
            assert slot["env_default"] == "true"
        else:
            # Cadence without an asset dilutes: new slots ship off.
            assert slot["enabled_by_default"] is False, slot["id"]
            assert slot["env_default"] == "false", slot["id"]


def test_env_vars_cover_every_slot_and_existing_switches() -> None:
    env_vars = {entry["name"]: entry for entry in CONFIG["env_vars"]}
    slot_envs = [slot["env_var"] for slot in CONFIG["slots"]]
    assert len(slot_envs) == len(set(slot_envs))
    for slot in CONFIG["slots"]:
        assert slot["env_var"].startswith("CADENCE_"), slot["id"]
        assert slot["env_var"].endswith("_ENABLED"), slot["id"]
        entry = env_vars[slot["env_var"]]
        assert entry["default"] == slot["env_default"], slot["id"]
        assert entry["status"] == "proposed_not_read_yet", slot["id"]
    # Existing switches the plan depends on must stay documented.
    for name in ("AUTO_PUBLISH", "COMMENT_DM_ENABLED", "MOTION_TUTORIAL"):
        assert env_vars[name]["status"] == "existing", name


def test_workflow_actions_are_explicit_and_nothing_claims_to_be_edited() -> None:
    for slot in CONFIG["slots"]:
        workflow = slot["workflow"]
        assert workflow["file"].startswith(".github/workflows/"), slot["id"]
        assert workflow["action"] in {"none_required", "edit_existing", "create_new"}
        assert workflow["detail"], slot["id"]
        if workflow["action"] in {"none_required", "edit_existing"}:
            assert (REPO_ROOT / workflow["file"]).exists(), slot["id"]
    # The paused 19:00 deep-reel slot must stay paused (30 min before guides).
    not_revived = {entry["file"] for entry in CONFIG["workflows_not_to_revive"]}
    assert ".github/workflows/daily_deep_reels.yml" in not_revived
    assert all(
        slot["workflow"]["file"] != ".github/workflows/daily_deep_reels.yml"
        for slot in CONFIG["slots"]
    )
    assert CONFIG["comment_poller"]["cron_utc"] == "*/15 * * * *"


def test_rollout_covers_every_slot_once_in_phase_order() -> None:
    phases = CONFIG["rollout_phases"]
    assert [phase["phase"] for phase in phases] == sorted(p["phase"] for p in phases)
    phased = [slot_id for phase in phases for slot_id in phase["slots"]]
    assert sorted(phased) == sorted(slot["id"] for slot in CONFIG["slots"])
    assert phases[0]["slots"] == ["motion_reel_morning"]


def test_cadence_doc_matches_config() -> None:
    for slot in CONFIG["slots"]:
        assert slot["id"] in CADENCE_MD, slot["id"]
        assert slot["time_ist"] in CADENCE_MD, slot["id"]
        assert slot["env_var"] in CADENCE_MD, slot["id"]
        assert slot["workflow"]["file"] in CADENCE_MD, slot["id"]
    for guides_time in GUIDES_TIMES:
        assert guides_time in CADENCE_MD
    assert "workflows` permission" in CADENCE_MD
    assert "plan only, not wired" in CADENCE_MD
