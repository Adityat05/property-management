"""Gym-style wrapper (plan §16.1).

    env = PropertyEnv("v1s")
    obs = env.reset(seed=3)                     # or env.reset(situation="path/to/state.json")
    obs, reward, terminated, truncated, info = env.step({"tool": "list_flat", "args": {"flat_id": "F-A101"}})

One step is one tool call. The reward is 0 until `end_day`, then the change in the potential
(`phi_bench` by default, `phi_train` with reward="train"). `info` never carries hidden state.
`grade()` returns the scorer's metrics (scorer only; never give it to the policy).
"""

from __future__ import annotations

from . import persist, runner, scoring
from .agent import SYSTEM_PROMPT
from .config import get_config
from .world import new_world


class PropertyEnv:
    def __init__(self, profile: str = "v1s", law_profile: str = "mta_like", reward: str = "bench",
                 horizon: int | None = None, checkpoint_dir: str | None = None, **overrides):
        self.profile, self.law_profile, self.overrides = profile, law_profile, overrides
        self.reward_kind = reward
        self.cfg = get_config(profile, law_profile, **overrides)
        self.horizon = horizon or self.cfg.horizon_days
        self.checkpoint_dir = checkpoint_dir
        self.w = None
        self.session = None

    def _phi(self) -> int:
        return scoring.phi_train(self.w, self.cfg) if self.reward_kind == "train" else scoring.phi_bench(self.w, self.cfg)

    def _observation(self) -> str:
        notes = self.w.notes or "(none yet)"
        return f"YOUR NOTES:\n{notes}\n\n{self.session.brief}"

    def reset(self, seed: int | None = None, situation: str | None = None) -> str:
        if situation:
            self.w = persist.load(situation)
            self.cfg = runner.config_for(self.w)
        else:
            self.w = new_world(int(seed or 0), self.cfg, **self.overrides)
        self.start_day = self.w.day
        self._phi_before = self._phi()
        self.session = runner.open_day(self.w, self.cfg)
        return self._observation()

    @property
    def system_prompt(self) -> str:
        return SYSTEM_PROMPT

    def step(self, action: dict):
        name = action.get("tool")
        args = action.get("args") or {}
        ok, text = self.session.call(name, **args)
        reward, terminated, truncated = 0.0, False, False
        info = {"ok": ok, "calls_left": self.w.calls_left, "day": self.w.day}
        if self.session.ended:
            runner.close_day(self.w, self.cfg, self.session)
            if self.checkpoint_dir:   # saved at the day boundary, so a resume replays exactly
                persist.save(self.w, f"{self.checkpoint_dir}/day_{self.w.day:03d}.json")
            after = self._phi()
            reward = float(after - self._phi_before)
            self._phi_before = after
            terminated = bool(self.w.finished)
            truncated = self.w.day >= self.horizon
            if not (terminated or truncated):
                self.session = runner.open_day(self.w, self.cfg)
                return self._observation(), reward, terminated, truncated, dict(info, receipt=text, new_day=True)
        return text, reward, terminated, truncated, dict(info, receipt=text)

    def grade(self) -> dict:
        return scoring.metrics(self.w, self.cfg)
