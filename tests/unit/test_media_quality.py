from __future__ import annotations

from pathlib import Path

from pypdf import PdfWriter

from content_platform.quality import media_checks


def test_pdf_checker_enforces_minimum_page_count(tmp_path: Path) -> None:
    pdf = tmp_path / "one-page.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with pdf.open("wb") as handle:
        writer.write(handle)

    blockers = media_checks.check_pdf_media(
        pdf,
        {"media_checks": {"guide": {"min_bytes": 1, "min_pages": 2}}},
    )
    assert any("page count 1" in blocker for blocker in blockers)


def test_reel_checker_enforces_audio_volume_and_black_frame_ratio(tmp_path: Path, monkeypatch) -> None:
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"test")
    monkeypatch.setattr(media_checks.imageio_ffmpeg, "get_ffmpeg_exe", lambda: "ffmpeg")

    def fake_ffmpeg(_exe: str, args: list[str]) -> str:
        if "-i" in args and "-af" not in args and "-vf" not in args:
            return "Duration: 00:00:10.00, start: 0.0\nVideo: h264, 1080x1920, 24 fps\nAudio: aac"
        if "-af" in args:
            return "mean_volume: -40.0 dB"
        if "-vf" in args:
            return "black_start:0.000 black_end:5.000 black_duration:5.000"
        return ""

    monkeypatch.setattr(media_checks, "_run_ffmpeg", fake_ffmpeg)
    blockers = media_checks.check_reel_media(
        video,
        {
            "media_checks": {
                "reel": {
                    "required_width": 1080,
                    "required_height": 1920,
                    "allowed_fps": [24],
                    "min_duration_seconds": 5,
                    "max_duration_seconds": 20,
                    "require_audio_stream": True,
                    "min_mean_volume_db": -30,
                    "max_empty_frame_ratio": 0.2,
                }
            }
        },
    )
    assert any("mean audio volume" in blocker for blocker in blockers)
    assert any("black/empty frame ratio" in blocker for blocker in blockers)


def test_reel_checker_accepts_audio_and_visual_metrics_within_thresholds(tmp_path: Path, monkeypatch) -> None:
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"test")
    monkeypatch.setattr(media_checks.imageio_ffmpeg, "get_ffmpeg_exe", lambda: "ffmpeg")

    def fake_ffmpeg(_exe: str, args: list[str]) -> str:
        if "-af" in args:
            return "mean_volume: -12.0 dB"
        if "-vf" in args:
            return "black_start:0.000 black_end:0.100 black_duration:0.100"
        return "Duration: 00:00:10.00, start: 0.0\nVideo: h264, 1080x1920, 24 fps\nAudio: aac"

    monkeypatch.setattr(media_checks, "_run_ffmpeg", fake_ffmpeg)
    blockers = media_checks.check_reel_media(
        video,
        {
            "media_checks": {
                "reel": {
                    "required_width": 1080,
                    "required_height": 1920,
                    "allowed_fps": [24],
                    "min_duration_seconds": 5,
                    "max_duration_seconds": 20,
                    "require_audio_stream": True,
                    "min_mean_volume_db": -30,
                    "max_empty_frame_ratio": 0.2,
                }
            }
        },
    )
    assert blockers == []
