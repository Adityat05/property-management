"""Save and load worlds; run manifests (plan §6). Writes are atomic (temp file + rename)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from .config import Config
from .model import World


def atomic_write(path: Path | str, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def save(w: World, path: Path | str) -> None:
    atomic_write(path, w.to_json())


def load(path: Path | str) -> World:
    return World.from_json(Path(path).read_text(encoding="utf-8"))


def append_jsonl(path: Path | str, record: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True, ensure_ascii=False, default=str) + "\n")


def config_hash(cfg: Config) -> str:
    return hashlib.sha256(json.dumps(cfg.as_dict(), sort_keys=True, default=str).encode()).hexdigest()[:12]


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parent.parent, timeout=10).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def manifest(cfg: Config, seed: int, policy: str, **extra) -> dict:
    return {"seed": seed, "profile": cfg.profile, "law_profile": cfg.law_profile, "policy": policy,
            "config_hash": config_hash(cfg), "git_commit": git_commit(), **extra}
