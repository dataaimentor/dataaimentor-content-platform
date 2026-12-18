"""CLI and lightweight HTTP webhook receiver for Reel-specific PDF Comment-to-DM."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from content_platform.core.state_manager import StateManager
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.lead_magnet.comment_webhook import (
    CommentToDMHandler,
    verify_webhook_challenge,
    verify_webhook_signature,
)
from content_platform.lead_magnet.catalog import LeadMagnetCatalog
from content_platform.lead_magnet.comment_poller import (
    CommentKeywordPoller,
    StateFile,
    default_get_json,
)
from content_platform.lead_magnet.dashboard_api import get_lead_magnet_dashboard_rows
from content_platform.lead_magnet.delivery_history import LeadMagnetDeliveryHistory
from content_platform.lead_magnet.dm_template import DMTemplateRenderer
from content_platform.lead_magnet.meta_messaging_client import MetaMessagingClient
from content_platform.utils.config_loader import load_platform_config


def build_handler_from_config() -> tuple[CommentToDMHandler, ContentRegistry, LeadMagnetDeliveryHistory]:
    cfg = load_platform_config()
    lm_cfg = cfg.settings.get("lead_magnet", {})
    pub_meta = cfg.settings.get("publishing", {}).get("meta", {})
    sm = StateManager(cfg.resolve_path("data_dir"), cfg.resolve_path("schemas_dir"))
    registry = ContentRegistry(sm)
    history = LeadMagnetDeliveryHistory(sm)
    client = MetaMessagingClient(
        login_flow=pub_meta.get("login_flow"),
        api_version=pub_meta.get("api_version"),
        max_retries=int(lm_cfg.get("max_retries", 2)),
    )
    renderer = DMTemplateRenderer(lm_cfg.get("dm_template"))
    # Share the poller's follow-gate state file + state machine: a webhook
    # comment starts pending_access exactly like a polled comment, and
    # message/postback taps advance it here instead of waiting for the
    # 15-minute conversation poll. FOLLOW_GATE=false = direct PDF (both paths).
    state_path = Path(os.environ.get("FOLLOW_GATE_STATE_PATH") or
                      Path(__file__).resolve().parents[1]
                      / "data" / "lead_magnet" / "private_replies.json")
    gate_poller = CommentKeywordPoller(
        catalog=LeadMagnetCatalog.load(),
        state=StateFile(state_path),
        ig_user_id=os.environ.get("META_IG_USER_ID", ""),
        get_json=default_get_json(os.environ.get("META_ACCESS_TOKEN", "")),
        sender=client,
        page_id=os.environ.get("META_PAGE_ID", ""),
        login_flow=pub_meta.get("login_flow") or "",
    )
    handler = CommentToDMHandler(
        gate_poller=gate_poller,
        registry=registry,
        delivery_history=history,
        messaging_client=client,
        template_renderer=renderer,
        comment_automation_enabled=bool(lm_cfg.get("comment_automation_enabled", False)),
        lead_magnet_enabled=bool(lm_cfg.get("lead_magnet_enabled", False)),
    )
    return handler, registry, history


def main() -> None:
    parser = argparse.ArgumentParser(description="Lead Magnet Webhook & Dashboard CLI")
    parser.add_argument("--dashboard-summary", action="store_true", help="Print per-Reel lead magnet summary")
    parser.add_argument("--serve", action="store_true", help="Start local webhook HTTP listener")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()

    handler, registry, history = build_handler_from_config()

    if args.dashboard_summary or not args.serve:
        rows = get_lead_magnet_dashboard_rows(
            registry=registry,
            delivery_history=history,
            comment_automation_enabled=handler.is_comment_automation_enabled(),
        )
        print(json.dumps({"reels": rows}, indent=2))
        return

    class _WebhookHTTPHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            qs = parse_qs(urlparse(self.path).query)
            ok, body = verify_webhook_challenge(
                qs.get("hub.mode", [None])[0],
                qs.get("hub.verify_token", [None])[0],
                qs.get("hub.challenge", [None])[0],
            )
            self.send_response(200 if ok else 403)
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            sig = self.headers.get("X-Hub-Signature-256")
            if not verify_webhook_signature(raw, sig):
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Invalid signature")
                return
            payload = json.loads(raw.decode("utf-8"))
            results = handler.process_webhook(payload)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"results": results}).encode("utf-8"))

    server = HTTPServer((args.host, args.port), _WebhookHTTPHandler)
    print(f"Listening for Meta webhooks on http://{args.host}:{args.port}/webhook")
    server.serve_forever()


if __name__ == "__main__":
    main()
