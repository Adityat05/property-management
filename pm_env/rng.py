"""Keyed random draws (implementation plan §6).

Every draw is a pure function of (world seed, stream name, keys). Nothing is drawn from a
shared sequence, so:
- there is no random state to save (resume needs only the world JSON);
- what happens to one flat or person never changes the draws for another;
- two policies on the same seed face the same luck (common random numbers).

Never use Python's `hash()` (salted per process) or the `random` module here.
"""

from __future__ import annotations

import hashlib

import numpy as np


def _key(seed: int, stream: str, keys: tuple) -> int:
    raw = repr((int(seed), str(stream), tuple(keys))).encode()
    return int.from_bytes(hashlib.blake2b(raw, digest_size=16).digest(), "little")


def rng(seed: int, stream: str, *keys) -> np.random.Generator:
    return np.random.Generator(np.random.Philox(key=_key(seed, stream, keys)))


def uniform(seed: int, stream: str, *keys) -> float:
    return float(rng(seed, stream, *keys).random())


def chance(p: float, seed: int, stream: str, *keys) -> bool:
    return uniform(seed, stream, *keys) < p


def randint(lo: int, hi: int, seed: int, stream: str, *keys) -> int:
    """Inclusive on both ends."""
    return int(rng(seed, stream, *keys).integers(lo, hi + 1))


def choice(options, seed: int, stream: str, *keys, p=None):
    options = list(options)
    idx = int(rng(seed, stream, *keys).choice(len(options), p=p))
    return options[idx]
