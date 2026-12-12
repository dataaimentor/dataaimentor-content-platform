"""One-time interactive OAuth authorization for the YouTube upload workflow."""
from __future__ import annotations

import argparse
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Authorize a YouTube channel for uploads")
    parser.add_argument("--client-secrets", default="client_secrets.json")
    parser.add_argument("--output", default="secrets/youtube-token.json")
    args = parser.parse_args()

    client_file = Path(args.client_secrets).resolve()
    if not client_file.is_file():
        raise FileNotFoundError(f"Download the OAuth Desktop client JSON from Google Cloud Console: {client_file}")

    flow = InstalledAppFlow.from_client_secrets_file(str(client_file), SCOPES)
    credentials = flow.run_local_server(
        host="localhost",
        port=0,
        authorization_prompt_message="Open this URL to authorize YouTube uploads: {url}",
        success_message="YouTube authorization complete. You may close this browser tab.",
        access_type="offline",
        prompt="consent",
    )
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(credentials.to_json(), encoding="utf-8")
    output.chmod(0o600)
    print(f"OAuth token saved to {output}. Add its complete JSON content as GitHub Actions secret YOUTUBE_OAUTH_TOKEN_JSON.")


if __name__ == "__main__":
    main()
