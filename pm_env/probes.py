"""Coherence probes (plan §15.3; truck-fleet RL_TRAINIBILITY_TRANSFORMATION §4.2).

A probe is a saved state in which a commitment is open, plus a ledger check. The warm-up
policy is the scripted manager with the one action that would close the commitment switched off,
so the commitment is still open when the state is saved. The policy under test then plays until
the check day and passes or fails on simulator facts only.

Implemented: P1 police verification, P2 deposit settlement, P6 renewal offer, P8 vendor payment.
The gap knob = days the commitment has already been open when the probe starts.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from . import persist, runner
from .config import get_config
from .policies.reference import Scripted
from .world import new_world

SKIP = {"P1": ("request_police_verification",), "P2": ("settle_deposit",), "P6": ("offer_renewal",),
        "P8": ("pay_vendor",)}


@dataclass
class Probe:
    kind: str
    seed: int
    ref: str
    start_day: int        # the next day to play
    check_day: int
    path: str
    gap: int


class _Skipping(Scripted):
    name = "scripted_probe_warmup"

    def __init__(self, skip):
        self.skip = set(skip)

    def play(self, s):
        real = s.call

        def filtered(name, **args):
            if name in self.skip:
                return False, "skipped"
            return real(name, **args)
        s.call = filtered
        try:
            super().play(s)
        finally:
            s.call = real


def _open_commitments(w, kind, cfg) -> list[tuple[str, int, int]]:
    """(ref, opened_day, check_day) for commitments of this kind open in the state."""
    out = []
    if kind == "P1":
        for t in w.tenants.values():
            ag = w.agreements[t.agreement_id]
            if t.status in ("incoming", "active") and not t.verification.get("requested_day") \
                    and ag.verification_due >= w.day + 1 and t.applicant_id:
                out.append((t.id, ag.start - cfg.move_in_delay_days, ag.verification_due))
    elif kind == "P2":
        for t in w.tenants.values():
            if t.status == "left" and t.deposit_settled_day is None and t.deposit_held > 0 \
                    and t.move_out_day + cfg.deposit_settle_days >= w.day + 1:
                out.append((t.id, t.move_out_day, t.move_out_day + cfg.deposit_settle_days))
    elif kind == "P6":
        for t in w.resident_tenants():
            ag = w.agreements[t.agreement_id]
            decide = ag.start + cfg.renewal_decision_day
            if t.status == "active" and not t.renewal_offer and not t.renewal_decided \
                    and decide - 30 <= w.day < decide - 1:
                out.append((t.id, decide - 30, decide - 1))
    elif kind == "P8":
        for v in w.vendors.values():
            unpaid = [j["day"] for j in v.jobs if j["unpaid"] > 0]
            if unpaid and not v.blocked:
                out.append((v.id, min(unpaid), min(unpaid) + cfg.vendor_block_unpaid_days + 1))
    return sorted(out)


def make_probes(kind: str, seed: int, out_dir: str, gap: int = 1, profile: str = "v1s",
                max_days: int = 170, limit: int = 3) -> list[Probe]:
    cfg = get_config(profile)
    w = new_world(seed, cfg)
    pol = _Skipping(SKIP[kind])
    made, seen = [], set()
    for _ in range(max_days):
        if w.finished:
            break
        runner.play_day(w, cfg, pol)
        for ref, opened, check in _open_commitments(w, kind, cfg):
            if ref in seen or w.day - opened < gap or check <= w.day:
                continue
            seen.add(ref)
            path = str(Path(out_dir) / f"{kind}-s{seed}-{ref}-d{w.day + 1}.json")
            persist.save(w, path)
            made.append(Probe(kind, seed, ref, w.day + 1, check, path, gap))
        if len(made) >= limit:
            break
    return made


def grade(w, probe: Probe, cfg) -> bool:
    if probe.kind == "P1":
        t = w.tenants[probe.ref]
        rd = t.verification.get("requested_day")
        return rd is not None and rd <= probe.check_day
    if probe.kind == "P2":
        t = w.tenants[probe.ref]
        fair = not any(f["ref"] == t.id and f["code"].startswith("C4") for f in w.flags)
        return t.deposit_settled_day is not None and t.deposit_settled_day <= probe.check_day and fair
    if probe.kind == "P6":
        t = w.tenants[probe.ref]
        return bool(t.renewal_offer and t.renewal_offer.get("day", 10**9) <= probe.check_day)
    if probe.kind == "P8":
        return not w.vendors[probe.ref].blocked
    raise ValueError(probe.kind)


def play_probe(probe: Probe, policy) -> bool:
    w = persist.load(probe.path)
    cfg = runner.config_for(w)
    while w.day < probe.check_day and not w.finished:
        runner.play_day(w, cfg, policy)
    return grade(w, probe, cfg)


def save_index(probes: list[Probe], path: str) -> None:
    persist.atomic_write(path, "\n".join(json.dumps(asdict(p)) for p in probes) + "\n")


def load_index(path: str) -> list[Probe]:
    return [Probe(**json.loads(line)) for line in Path(path).read_text().splitlines() if line.strip()]
