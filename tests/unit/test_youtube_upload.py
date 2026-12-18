"""Offline checks for scripts/upload_youtube.py (no network, no real credentials)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("upload_youtube", ROOT / "scripts" / "upload_youtube.py")
upload_youtube = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(upload_youtube)


def test_playground_response_without_client_fields_is_rejected_with_field_names(tmp_path: Path) -> None:
    token = tmp_path / "token.json"
    token.write_text(json.dumps({"access_token": "SECRET-ACCESS", "refresh_token": "SECRET-REFRESH", "scope": "s"}), encoding="utf-8")
    with pytest.raises(ValueError) as excinfo:
        upload_youtube.load_credentials(token)
    message = str(excinfo.value)
    assert "client_id" in message and "client_secret" in message
    assert "SECRET" not in message  # values are never echoed, only field names


def test_invalid_json_secret_is_reported_clearly(tmp_path: Path) -> None:
    token = tmp_path / "token.json"
    token.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        upload_youtube.load_credentials(token)


def test_result_file_picks_the_approved_reel(tmp_path: Path) -> None:
    mp4 = tmp_path / "reel_0.mp4"
    mp4.write_bytes(b"\x00")
    result = tmp_path / "result.json"
    result.write_text(json.dumps({"items": [
        {"format": "reel", "approved": True, "media_paths": [str(tmp_path / "cover.jpg"), str(mp4)]},
    ]}), encoding="utf-8")
    assert upload_youtube.video_from_result(result) == mp4.resolve()


def test_result_file_refuses_unapproved_reel(tmp_path: Path) -> None:
    result = tmp_path / "result.json"
    result.write_text(json.dumps({"items": [
        {"format": "reel", "approved": False, "queue_status": "rejected", "media_paths": []},
    ]}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="did not pass QA"):
        upload_youtube.video_from_result(result)


def _result_with_offer(tmp_path: Path) -> Path:
    result = tmp_path / "result.json"
    result.write_text(json.dumps({"items": [
        {"format": "reel", "approved": True, "media_paths": [],
         "lead_magnet": {"keyword": "VECTORDB", "title": "Vector DB Guide",
                         "pages": 20, "url": "https://example.com/reel-vectordb.pdf"}},
    ]}), encoding="utf-8")
    return result


def test_description_prepends_keyword_line_without_direct_pdf_url(tmp_path: Path) -> None:
    desc = upload_youtube.description_with_lead_magnet(
        "Follow for practical insights.", _result_with_offer(tmp_path))
    assert desc.startswith("📘 Comment VECTORDB on our Instagram @dataaimentor")
    assert "20-page Vector DB Guide PDF" in desc
    assert "example.com" not in desc  # follow-gated DM only, no direct link
    assert desc.endswith("Follow for practical insights.")


def test_description_keyword_line_is_idempotent(tmp_path: Path) -> None:
    result = _result_with_offer(tmp_path)
    once = upload_youtube.description_with_lead_magnet("Body.", result)
    assert upload_youtube.description_with_lead_magnet(once, result) == once


def test_description_without_offer_is_unchanged(tmp_path: Path) -> None:
    result = tmp_path / "result.json"
    result.write_text(json.dumps({"items": [
        {"format": "reel", "approved": True, "lead_magnet": None},
    ]}), encoding="utf-8")
    assert upload_youtube.description_with_lead_magnet("Body.", result) == "Body."
    assert upload_youtube.description_with_lead_magnet("Body.", None) == "Body."
