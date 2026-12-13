"""Shared helpers for the agy harness: put the repo root on sys.path; parse seed ranges."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def seeds_arg(s: str) -> list[int]:
    """'0-9' or '1,2,5'."""
    if "-" in s:
        a, b = s.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in s.split(",")]
