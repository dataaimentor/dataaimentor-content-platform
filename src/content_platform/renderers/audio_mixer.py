"""Mix voiceover with timed SFX cues (and an optional music bed) via FFmpeg.

Stdlib only. Design rule: audio polish must never block publishing, so
:func:`mix_audio` falls back to the untouched voice file on any failure.
:func:`build_mix_command` is a pure function (no subprocess) so the filter
graph can be unit-tested without running FFmpeg.

SFX files live in ``assets/sfx/<name>.mp3`` (see ``assets/sfx/LICENSES.md``).
No music bed is bundled; pass ``bed_path`` to :func:`build_mix_command` /
:func:`mix_audio` to mix one in at ``bed_gain_db`` (default -24 dB).
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

logger = logging.getLogger(__name__)

__all__ = ["SfxCue", "build_mix_command", "mix_audio", "concat_voice_segments", "ensure_sfx"]

# Procedural fallbacks (lavfi) so renders work even where the bundled CC0
# MP3s are absent (e.g. text-only snapshot pushes cannot carry binaries).
_SYNTH = {
    "whoosh": "anoisesrc=d=0.6:c=pink,bandpass=f=900:w=500,afade=t=in:st=0:d=0.25,afade=t=out:st=0.3:d=0.3,volume=0.6",
    "ding": "sine=frequency=1568:d=1.2,afade=t=out:st=0:d=1.1:curve=exp,volume=0.35",
    "pop": "sine=frequency=540:d=0.2,afade=t=out:st=0:d=0.18:curve=exp,volume=0.5",
    "click": "sine=frequency=2100:d=0.07,afade=t=out:st=0:d=0.06:curve=exp,volume=0.4",
    "riser": "aevalsrc=exprs='sin(2*PI*t*(180+320*t))':d=2.0,afade=t=in:st=0:d=0.4,afade=t=out:st=1.6:d=0.4,volume=0.3",
}


def ensure_sfx(ffmpeg_exe: str, sfx_dir: str | Path, names: Sequence[str]) -> None:
    """Generate any missing known SFX into ``sfx_dir`` as WAV (best effort)."""
    sfx_dir = Path(sfx_dir)
    for name in names:
        if name not in _SYNTH or _resolve_sfx(sfx_dir, name) is not None:
            continue
        try:
            sfx_dir.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [str(ffmpeg_exe), "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
                 "-f", "lavfi", "-i", _SYNTH[name], "-ar", "44100", "-ac", "1",
                 str(sfx_dir / f"{name}.wav")],
                check=True, capture_output=True, text=True, timeout=60,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("SFX synth for %r failed (%s); cue will be skipped.", name, exc)

# Unify every input before amix/concat so mono TTS, stereo SFX and beds at
# arbitrary sample rates negotiate cleanly.
_FORMAT = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
_LOUDNORM = "loudnorm=I=-14:TP=-1.5:LRA=11"
_SFX_SUFFIXES = (".mp3", ".wav", ".m4a", ".aac", ".ogg")


@dataclass
class SfxCue:
    """One sound effect placed on the voice timeline."""

    time_sec: float
    name: str
    gain_db: float = -12.0


def _resolve_sfx(sfx_dir: Path, name: str) -> Path | None:
    """Return the file for cue ``name`` under ``sfx_dir``, or None if absent."""
    candidate = Path(name)
    if candidate.suffix.lower() in _SFX_SUFFIXES:
        path = candidate if candidate.is_absolute() else sfx_dir / candidate
        return path if path.is_file() else None
    for suffix in _SFX_SUFFIXES:
        path = sfx_dir / f"{name}{suffix}"
        if path.is_file():
            return path
    return None


def _fmt_db(gain_db: float) -> str:
    return f"{gain_db:g}dB"


def build_mix_command(
    ffmpeg_exe: str,
    voice_path: str | Path,
    cues: Sequence[SfxCue],
    sfx_dir: str | Path,
    output_path: str | Path,
    total_duration: float,
    bed_path: str | Path | None = None,
    bed_gain_db: float = -24.0,
) -> list[str]:
    """Build the FFmpeg command mixing voice + SFX cues (+ optional bed).

    Voice is input 0; each cue whose file exists in ``sfx_dir`` becomes an
    extra input delayed to ``cue.time_sec`` at ``cue.gain_db`` (missing SFX
    files are skipped, so a bad cue name never breaks a render). The bed, if
    given and present, is looped and trimmed to ``total_duration``. Streams
    are combined with ``amix`` (``normalize=0`` so the voice level does not
    depend on cue count), loudness-normalized to -14 LUFS, then padded /
    trimmed to exactly ``total_duration`` and encoded as AAC 128k.
    """
    if total_duration <= 0:
        raise ValueError(f"total_duration must be positive, got {total_duration}")
    sfx_dir = Path(sfx_dir)

    cmd: list[str] = [str(ffmpeg_exe), "-y", "-nostdin", "-hide_banner", "-loglevel", "error"]
    cmd += ["-i", str(voice_path)]

    filters: list[str] = [f"[0:a]{_FORMAT}[v]"]
    labels: list[str] = ["[v]"]
    input_idx = 1

    for cue in cues or []:
        sfx_path = _resolve_sfx(sfx_dir, cue.name)
        if sfx_path is None:
            logger.warning("SFX %r not found in %s; skipping cue.", cue.name, sfx_dir)
            continue
        cmd += ["-i", str(sfx_path)]
        delay_ms = max(0, int(round(cue.time_sec * 1000)))
        label = f"s{input_idx}"
        filters.append(
            f"[{input_idx}:a]{_FORMAT},volume={_fmt_db(cue.gain_db)},"
            f"adelay={delay_ms}:all=1[{label}]"
        )
        labels.append(f"[{label}]")
        input_idx += 1

    if bed_path is not None and Path(bed_path).is_file():
        cmd += ["-stream_loop", "-1", "-i", str(bed_path)]
        filters.append(
            f"[{input_idx}:a]{_FORMAT},volume={_fmt_db(bed_gain_db)},"
            f"atrim=0:{total_duration:.3f},asetpts=PTS-STARTPTS[bed]"
        )
        labels.append("[bed]")
        input_idx += 1
    elif bed_path is not None:
        logger.warning("Music bed %s not found; mixing without it.", bed_path)

    filters.append(
        f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:"
        f"dropout_transition=0:normalize=0,{_LOUDNORM},aresample=44100,"
        f"apad,atrim=0:{total_duration:.3f},asetpts=PTS-STARTPTS[out]"
    )

    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[out]",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-ac", "2",
        str(output_path),
    ]
    return cmd


def mix_audio(
    ffmpeg_exe: str,
    voice_path: str | Path,
    cues: Sequence[SfxCue],
    sfx_dir: str | Path,
    output_path: str | Path,
    total_duration: float,
    bed_path: str | Path | None = None,
    bed_gain_db: float = -24.0,
) -> Path:
    """Run :func:`build_mix_command`; return ``output_path`` on success.

    On any failure (FFmpeg error, timeout, empty output) log a warning and
    return ``voice_path`` unchanged so publishing is never blocked.
    """
    voice_path = Path(voice_path)
    output_path = Path(output_path)
    # FFmpeg cannot safely read and write the same file; stage via a sibling.
    same_file = output_path.resolve() == voice_path.resolve() if voice_path.exists() else False
    target = output_path.with_name(f"{output_path.stem}.mixed{output_path.suffix}") if same_file else output_path
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        ensure_sfx(ffmpeg_exe, sfx_dir, [c.name for c in cues or []])
        cmd = build_mix_command(
            ffmpeg_exe, voice_path, cues, sfx_dir, target, total_duration,
            bed_path=bed_path, bed_gain_db=bed_gain_db,
        )
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
        if not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError(f"FFmpeg produced no output at {target}")
        if same_file:
            target.replace(output_path)
        return output_path
    except Exception as exc:  # noqa: BLE001 - never block publish on SFX polish
        detail = getattr(exc, "stderr", "") or ""
        logger.warning(
            "Audio mix failed (%s)%s; publishing with unmixed voice %s.",
            exc, f": {detail.strip()[-500:]}" if detail.strip() else "", voice_path,
        )
        if same_file and target.exists():
            target.unlink(missing_ok=True)
        return voice_path


def _codec_args(output_path: Path) -> list[str]:
    suffix = output_path.suffix.lower()
    if suffix == ".mp3":
        return ["-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", "-ac", "2"]
    if suffix == ".wav":
        return ["-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2"]
    return ["-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]


def concat_voice_segments(
    ffmpeg_exe: str,
    segment_paths: Sequence[str | Path],
    durations: Sequence[float],
    output_path: str | Path,
) -> Path:
    """Concatenate per-scene voice files, each padded/trimmed to its duration.

    Primary path is a ``filter_complex`` graph (``apad`` + ``atrim`` per
    segment, then ``concat``) so scene timing stays exact even when TTS
    audio is shorter or longer than the scene. A missing segment file is
    replaced with silence of the scene duration. If the filter graph fails,
    falls back to the simple concat demuxer (no per-scene padding).
    Raises ``RuntimeError`` only if both paths fail.
    """
    if not segment_paths:
        raise ValueError("segment_paths must not be empty")
    if len(segment_paths) != len(durations):
        raise ValueError(
            f"segment_paths ({len(segment_paths)}) and durations ({len(durations)}) differ in length"
        )
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    durations = [max(0.05, float(d)) for d in durations]

    cmd: list[str] = [str(ffmpeg_exe), "-y", "-nostdin", "-hide_banner", "-loglevel", "error"]
    filters: list[str] = []
    for idx, (segment, duration) in enumerate(zip(segment_paths, durations)):
        segment = Path(segment)
        if segment.is_file():
            cmd += ["-i", str(segment)]
        else:
            logger.warning("Voice segment %s missing; using silence.", segment)
            cmd += [
                "-f", "lavfi", "-t", f"{duration:.3f}",
                "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            ]
        filters.append(
            f"[{idx}:a]{_FORMAT},apad,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS[seg{idx}]"
        )
    filters.append(
        f"{''.join(f'[seg{i}]' for i in range(len(durations)))}"
        f"concat=n={len(durations)}:v=0:a=1[out]"
    )
    cmd += ["-filter_complex", ";".join(filters), "-map", "[out]", *_codec_args(output_path), str(output_path)]

    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
        if output_path.is_file() and output_path.stat().st_size > 0:
            return output_path
        raise RuntimeError(f"FFmpeg produced no output at {output_path}")
    except Exception as exc:  # noqa: BLE001 - fall through to demuxer fallback
        detail = getattr(exc, "stderr", "") or ""
        logger.warning(
            "Padded voice concat failed (%s)%s; falling back to concat demuxer.",
            exc, f": {detail.strip()[-500:]}" if detail.strip() else "",
        )

    existing = [Path(p) for p in segment_paths if Path(p).is_file()]
    if not existing:
        raise RuntimeError("concat_voice_segments: no voice segment files exist")
    with tempfile.NamedTemporaryFile(
        "w", suffix=".txt", prefix="voice_concat_", delete=False, encoding="utf-8"
    ) as list_file:
        for segment in existing:
            escaped = str(segment.resolve()).replace("'", "'\\''")
            list_file.write(f"file '{escaped}'\n")
        list_path = Path(list_file.name)
    try:
        subprocess.run(
            [
                str(ffmpeg_exe), "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(list_path),
                *_codec_args(output_path), str(output_path),
            ],
            check=True, capture_output=True, text=True, timeout=300,
        )
    except Exception as exc:
        detail = getattr(exc, "stderr", "") or ""
        raise RuntimeError(
            f"concat_voice_segments failed via filter graph and concat demuxer: {exc}"
            f"{f': {detail.strip()[-500:]}' if detail.strip() else ''}"
        ) from exc
    finally:
        list_path.unlink(missing_ok=True)
    return output_path
