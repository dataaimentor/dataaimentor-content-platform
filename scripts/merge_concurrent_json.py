"""Resolve JSON-only conflicts after rebasing concurrent content-generation commits."""

from __future__ import annotations

import sys

from content_platform.utils.concurrent_json_merge import merge_rebase_conflicts


if __name__ == "__main__":
    merge_rebase_conflicts(sys.argv[1:])
