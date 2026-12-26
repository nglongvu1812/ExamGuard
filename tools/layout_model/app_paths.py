"""Where the training tools find the app and keep their working files."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).parent)]
MODEL = ROOT / "backend" / "app" / "assets" / "models" / "layout.npz"
CACHE = Path(tempfile.gettempdir()) / "examguard-layout-training.npz"
