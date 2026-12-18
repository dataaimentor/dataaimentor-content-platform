"""Upload the newest generated Reel to YouTube using a stored OAuth refresh token."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
ROOT = Path(__file__).resolve().parents[1]


def load_credentials(token_path: Path) -> Credentials:
    """Load the authorized-user JSON and always exchange the refresh token for a fresh access token.

    The access token stored in the secret is short-lived (about an hour) and usually has no
    expiry recorded, so google-auth cannot tell it is stale. Refreshing up front makes the
    refresh token the only long-lived credential that matters.
    """
    if not token_path.exists():
        raise FileNotFoundError(f"OAuth token file not found: {token_path}")
    try:
        info = json.loads(token_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"YOUTUBE_OAUTH_TOKEN_JSON is not valid JSON (line {exc.lineno}, column {exc.colno})."
        ) from None
    if not isinstance(info, dict):
        raise ValueError("YOUTUBE_OAUTH_TOKEN_JSON must be a JSON object, not a list or string.")
    # Accept a client-secrets style wrapper: {"installed": {...}} or {"web": {...}} merged with tokens.
    for wrapper in ("installed", "web"):
        if isinstance(info.get(wrapper), dict):
            nested = info.pop(wrapper)
            info.setdefault("client_id", nested.get("client_id"))
            info.setdefault("client_secret", nested.get("client_secret"))
    # OAuth Playground names the short-lived access token "access_token";
    # google-auth's authorized-user format expects "token".
    if not info.get("token") and info.get("access_token"):
        info["token"] = info["access_token"]
    if not info.get("scopes") and info.get("scope"):
        info["scopes"] = info["scope"].split()
    info.setdefault("token_uri", "https://oauth2.googleapis.com/token")
    missing = [key for key in ("refresh_token", "client_id", "client_secret") if not info.get(key)]
    if missing:
        present = sorted(k for k, v in info.items() if v)
        raise ValueError(
            "YOUTUBE_OAUTH_TOKEN_JSON is missing required OAuth fields: "
            + ", ".join(missing)
            + ". Fields present: "
            + ", ".join(present)
            + ". Add the OAuth client ID and client secret used to get the refresh token."
        )
    creds = Credentials.from_authorized_user_info(info, SCOPES)
    creds.refresh(Request())
    token_path.write_text(creds.to_json(), encoding="utf-8")
    if not creds.valid:
        raise RuntimeError("YouTube OAuth token is invalid; re-authorize and update YOUTUBE_OAUTH_TOKEN_JSON.")
    return creds


def video_from_result(result_file: Path) -> Path:
    """Return the MP4 of the QA-approved reel recorded in run_pipeline's --result-file output."""
    result = json.loads(result_file.read_text(encoding="utf-8"))
    reels = [item for item in result.get("items", []) if item.get("format") == "reel"]
    if not reels:
        raise RuntimeError(f"No reel was produced in {result_file}")
    approved = [item for item in reels if item.get("approved")]
    if not approved:
        statuses = ", ".join(str(item.get("queue_status")) for item in reels)
        raise RuntimeError(f"The generated reel did not pass QA (status: {statuses}); nothing uploaded.")
    for path in approved[0].get("media_paths", []):
        if str(path).lower().endswith(".mp4") and Path(path).is_file():
            return Path(path).resolve()
    raise FileNotFoundError(f"The approved reel in {result_file} has no MP4 file on disk")


def description_with_lead_magnet(description: str, result_file: Path | None) -> str:
    """Prepend the per-Reel keyword/PDF line from the pipeline result, if present.

    The keyword is dynamic per Reel and registered for follow-gated DM delivery
    on Instagram; YouTube viewers are pointed there (no DM automation on YT).
    Idempotent: a description already carrying the keyword is left unchanged.
    """
    if not result_file:
        return description
    try:
        result = json.loads(Path(result_file).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return description
    offer = next((i.get("lead_magnet") or {} for i in result.get("items", [])
                  if i.get("format") == "reel" and i.get("approved")), {})
    kw = str(offer.get("keyword") or "").upper()
    if not kw or kw in description.upper():
        return description
    pages = f"{offer['pages']}-page " if offer.get("pages") else ""
    title = offer.get("title") or "Data & AI Guide"
    # No direct PDF URL here: delivery is follow-gated via Instagram DM, and
    # this workflow does not commit the registry/PDF, so a raw URL would both
    # bypass the gate and 404.
    line = (f"📘 Comment {kw} on our Instagram @dataaimentor and we'll DM you "
            f"the free {pages}{title} PDF.")
    return f"{line}\n\n{description}".strip()


def newest_video(search_root: Path) -> Path:
    candidates = [p for p in search_root.rglob("*.mp4") if p.is_file()]
    if not candidates:
        raise FileNotFoundError(f"No generated MP4 Reel found under {search_root}")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish a generated Reel to YouTube")
    parser.add_argument("--video", default="", help="Optional explicit MP4 path")
    parser.add_argument("--search-root", default="output/storage", help="Generated media directory")
    parser.add_argument("--result-file", default="", help="run_pipeline.py --result-file output; uploads its approved reel")
    parser.add_argument("--check-credentials-only", action="store_true", help="Validate and refresh the OAuth token, then exit")
    parser.add_argument("--title", default="")
    parser.add_argument("--description", default="")
    parser.add_argument("--tags", default="Data AI,Data Engineering,AI Engineering,Technology")
    parser.add_argument("--privacy", choices=["public", "unlisted", "private"], default="public")
    parser.add_argument("--category-id", default="28", help="YouTube category ID; 28 = Science & Technology")
    parser.add_argument("--made-for-kids", action="store_true")
    args = parser.parse_args()

    token_path = Path(os.environ.get("YOUTUBE_TOKEN_FILE", "secrets/youtube-token.json"))
    if args.check_credentials_only:
        load_credentials(token_path)
        print("YouTube OAuth credentials validated and refreshed; values were not displayed.")
        return 0
    if not args.title.strip():
        parser.error("--title is required when uploading")

    if args.video:
        video = Path(args.video).resolve()
    elif args.result_file:
        video = video_from_result(Path(args.result_file))
    else:
        video = newest_video((ROOT / args.search_root).resolve())
    if not video.is_file() or video.suffix.lower() != ".mp4":
        raise FileNotFoundError(f"MP4 video does not exist: {video}")

    description = description_with_lead_magnet(
        args.description, Path(args.result_file) if args.result_file else None)
    credentials = load_credentials(token_path)
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    body = {
        "snippet": {
            "title": args.title[:100],
            "description": description[:5000],
            "tags": [tag.strip() for tag in args.tags.split(",") if tag.strip()][:500],
            "categoryId": args.category_id,
        },
        "status": {"privacyStatus": args.privacy, "selfDeclaredMadeForKids": args.made_for_kids},
    }
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True),
        notifySubscribers=False,
    )
    response = None
    while response is None:
        try:
            _, response = request.next_chunk()
        except HttpError as exc:
            if exc.resp.status in (500, 502, 503, 504):
                time.sleep(2)
                continue
            # Surface status + API reason (never credentials) so a failed
            # upload is diagnosable from the workflow log alone: e.g. 403
            # quotaExceeded / uploadLimitExceeded, 401 invalid credentials,
            # or an unaudited API project restriction.
            raise RuntimeError(
                f"YouTube upload rejected: HTTP {exc.resp.status} "
                f"{exc.resp.reason}: {exc.content.decode('utf-8', 'replace')[:500]}"
            ) from None
    video_id = response["id"]
    print(json.dumps({"video_id": video_id, "url": f"https://www.youtube.com/watch?v={video_id}", "file": str(video), "privacy": args.privacy}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"YouTube upload failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
