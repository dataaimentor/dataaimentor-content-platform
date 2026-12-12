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
    if not token_path.exists():
        raise FileNotFoundError(f"OAuth token file not found: {token_path}")
    info = json.loads(token_path.read_text(encoding="utf-8"))
    # OAuth Playground names the short-lived access token "access_token";
    # google-auth's authorized-user format expects "token".
    if not info.get("token") and info.get("access_token"):
        info["token"] = info["access_token"]
    if not info.get("scopes") and info.get("scope"):
        info["scopes"] = info["scope"].split()
    info.setdefault("token_uri", "https://oauth2.googleapis.com/token")
    missing = [key for key in ("refresh_token", "client_id", "client_secret") if not info.get(key)]
    if missing:
        raise ValueError(
            "YOUTUBE_OAUTH_TOKEN_JSON is missing required OAuth fields: "
            + ", ".join(missing)
            + ". Include the Web OAuth client ID and client secret."
        )
    creds = Credentials.from_authorized_user_info(info, SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path.write_text(creds.to_json(), encoding="utf-8")
    if not creds.valid:
        raise RuntimeError("YouTube OAuth token is invalid; re-authorize and update YOUTUBE_OAUTH_TOKEN_JSON.")
    return creds


def newest_video(search_root: Path) -> Path:
    candidates = [p for p in search_root.rglob("*.mp4") if p.is_file()]
    if not candidates:
        raise FileNotFoundError(f"No generated MP4 Reel found under {search_root}")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish a generated Reel to YouTube")
    parser.add_argument("--video", default="", help="Optional explicit MP4 path")
    parser.add_argument("--search-root", default="output/storage", help="Generated media directory")
    parser.add_argument("--title", required=True)
    parser.add_argument("--description", default="")
    parser.add_argument("--tags", default="Data AI,Data Engineering,AI Engineering,Technology")
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"], default="unlisted")
    parser.add_argument("--category-id", default="28", help="YouTube category ID; 28 = Science & Technology")
    parser.add_argument("--made-for-kids", action="store_true")
    args = parser.parse_args()

    token_path = Path(os.environ.get("YOUTUBE_TOKEN_FILE", "secrets/youtube-token.json"))
    video = Path(args.video).resolve() if args.video else newest_video((ROOT / args.search_root).resolve())
    if not video.is_file() or video.suffix.lower() != ".mp4":
        raise FileNotFoundError(f"MP4 video does not exist: {video}")

    credentials = load_credentials(token_path)
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    body = {
        "snippet": {
            "title": args.title[:100],
            "description": args.description[:5000],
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
            if exc.resp.status not in (500, 502, 503, 504):
                raise
            time.sleep(2)
    video_id = response["id"]
    print(json.dumps({"video_id": video_id, "url": f"https://www.youtube.com/watch?v={video_id}", "file": str(video), "privacy": args.privacy}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"YouTube upload failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
