"""Platform sample v6: real-execution TRUNCATE trap Reel.

Usage: PYTHONPATH=src python scripts/make_real_sample.py [output_dir]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from content_platform.renderers.real_visuals import render_real_reel  # noqa: E402

if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output" / "real-sample"
    print(render_real_reel(ROOT, out))
