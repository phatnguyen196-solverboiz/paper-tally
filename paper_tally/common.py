"""Import the exact same extraction code distributed to skill users."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/paper-tally/scripts"))
from receipt import LABELS, assemble, local_role, ocr, prompt, rule  # noqa: F401
from validate import checked  # noqa: F401
