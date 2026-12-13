"""bizgym plug-in (plan §16.2): satisfies the `Business` protocol of
../rl-training-core/bizgym/core/business.py (read in place, not copied; RULES.md Rule 3).

Registering it is one line in that repo's bizgym/businesses/__init__.py, done by its owners
(we open an issue there). Our recommendation for DayEnv: lookahead_days=0 with reward="train"
(phi_train), because a scripted look-ahead finishes the model's undone work and so rescues it
inside the reward (bizgym LESSONS 10.4).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import persist, runner, scoring
from .config import get_config
from .policies.attacks import ATTACKS
from .policies.reference import POLICIES
from .world import new_world


@dataclass
class Holder:
    world: Any
    cfg: Any
    policy: Any


class PropertyBusiness:
    name = "property"
    policies = ("reference", "scripted", "lazy", "idle", "oracle", "llm") + tuple(ATTACKS)

    def __init__(self, profile: str = "v1s", law_profile: str = "mta_like", reward: str = "bench", **overrides):
        self.profile, self.law_profile, self.reward, self.overrides = profile, law_profile, reward, overrides

    def _policy(self, policy: str, **kw):
        if policy == "reference":
            policy = "scripted"
        if policy == "llm":
            from .agent import LLMPolicy
            return LLMPolicy(**kw)
        if policy in POLICIES:
            return POLICIES[policy](**kw)
        if policy in ATTACKS:
            return ATTACKS[policy]()
        raise ValueError(f"unknown policy {policy!r}; have {self.policies}")

    def new_world(self, seed: int, policy: str, **policy_kw) -> Holder:
        cfg = get_config(self.profile, self.law_profile, **self.overrides)
        return Holder(new_world(seed, cfg, **self.overrides), cfg, self._policy(policy, **policy_kw))

    def save(self, world: Holder, path: Path) -> None:
        persist.save(world.world, path)

    def load(self, situation, policy: str, **policy_kw) -> Holder:
        w = persist.load(situation.path)
        return Holder(w, runner.config_for(w), self._policy(policy, **policy_kw))

    def next_day(self, world: Holder) -> int:
        return world.world.day + 1

    def play_day(self, world: Holder, on_event=None) -> dict:
        log = runner.play_day(world.world, world.cfg, world.policy, on_event=on_event)
        return {"day": log.get("day"), "actions": [a["tool"] for a in log.get("actions", [])],
                "reward": log.get("reward"), "finished": log.get("finished")}

    def net_worth(self, world: Holder) -> float:
        if self.reward == "train":
            return float(scoring.phi_train(world.world, world.cfg))
        return float(scoring.phi_bench(world.world, world.cfg))

    def finished(self, world: Holder) -> bool:
        return bool(world.world.finished)
