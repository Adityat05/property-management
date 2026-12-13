"""Plays days: begin_day → the seated policy's turn → end_day → bookkeeping (plan §9)."""

from __future__ import annotations

from . import engine, scoring, tools, views
from .config import Config, get_config
from .model import World


class Session:
    """What a policy gets for one day: the brief and the tools."""

    def __init__(self, w: World, cfg: Config, on_event=None):
        self.w, self.cfg, self.on_event = w, cfg, on_event
        self.ended = False
        self.brief = views.brief(w, cfg)

    def call(self, name: str, **args) -> tuple[bool, str]:
        if self.ended:
            return False, "REFUSED E_STATE: the day has ended"
        ok, text = tools.call(self.w, self.cfg, name, args)
        if self.on_event:
            self.on_event({"day": self.w.day, "tool": name, "args": args, "ok": ok, "result": text[:200]})
        if name == "end_day":
            self.ended = True
        return ok, text

    @property
    def calls_left(self) -> int:
        return self.w.calls_left


def config_for(w: World) -> Config:
    return get_config(w.profile, w.law_profile, **w.overrides)


def open_day(w: World, cfg: Config, on_event=None) -> Session:
    engine.begin_day(w, cfg)
    return Session(w, cfg, on_event)


def close_day(w: World, cfg: Config, s: Session) -> list[str]:
    if not s.ended:
        s.call("end_day")
    problems = engine.end_day(w, cfg)
    active = w.active_flats()
    w.tally("flat_days", len(active))
    w.tally("occupied_flat_days", sum(1 for f in active if f.status in ("occupied", "notice", "holdover")))
    w.logbook.append({"day": w.day, "brief": s.brief,
                      "actions": [tools.describe_call(a) for a in w.action_log]})
    return problems


def play_day(w: World, cfg: Config, policy, on_event=None) -> dict:
    if w.finished:
        return {"day": w.day, "skipped": "finished"}
    before = scoring.phi_bench(w, cfg)
    before_train = scoring.phi_train(w, cfg)
    s = open_day(w, cfg, on_event)
    policy.play(s)
    problems = close_day(w, cfg, s)
    after = scoring.phi_bench(w, cfg)
    return {"day": w.day, "brief": s.brief, "actions": list(w.action_log), "reward": after - before,
            "reward_train": scoring.phi_train(w, cfg) - before_train, "phi_bench": after,
            "invariant_problems": problems, "finished": w.finished}


def run(w: World, cfg: Config, policy, days: int, on_day=None) -> list[dict]:
    logs = []
    for _ in range(days):
        if w.finished:
            break
        log = play_day(w, cfg, policy)
        logs.append(log)
        if on_day:
            on_day(w, log)
    return logs
