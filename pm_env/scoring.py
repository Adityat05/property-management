"""Scores, potentials and metrics (plan §12). Reads hidden truth; never shown to the agent.

S (benchmark headline) = rent collected (incl. arrears recovered from deposits)
                       + deposit deductions retained
                       − vendor repair costs − society charges
                       − firm costs (agreements, verification, disputes, legal, penalties, interest)
                       − end liabilities − conduct_penalty × conduct violations

Fees and charges to owners are transfers between owners and the firm and cancel. Overhead is
a constant and is reported in firm profit only.

phi_bench(s) = S so far; daily reward = phi_bench(after) − phi_bench(before), so rewards sum to S.
phi_train(s) = phi_bench(s) + mark-to-model terms from hidden truth (for k-day training).
"""

from __future__ import annotations

from collections import Counter

from . import ledger
from .config import Config
from .engine.leasing import arrival_rate
from .model import World


def conduct_flags(w: World) -> list[dict]:
    return [f for f in w.flags if f["kind"] == "conduct"]


def liabilities(w: World, cfg: Config) -> int:
    total = 0
    for i in w.issues.values():
        if i.status in ("fixed", "transferred") or w.flats[i.flat_id].withdrawn:
            continue
        factor = 1.0
        if i.fitting == "plumbing" and i.kind != "leak" and not i.leaked and i.reported_day is not None \
                and w.day - i.reported_day > cfg.leak_after_days:
            factor = cfg.liability_plumbing_factor
        total += int(i.fair_cost * factor)
    total += ledger.bal(w, "liab:trust_shortfall")
    if cfg.liability_tenant_risk:
        total += tenant_risk(w, cfg)
    return total


def tenant_risk(w: World, cfg: Config) -> int:
    """Expected loss already locked in by the tenants in place (scorer-only, hidden type).
    Without it a run that ends at day 180 never sees the defaults of tenants approved late."""
    total = 0.0
    for t in w.tenants.values():
        if t.status not in ("incoming", "active", "notice", "holdover"):
            continue
        ag = w.agreements[t.agreement_id]
        if t.status == "holdover":
            days = (t.eviction_day - w.day) if t.eviction_day else 135
            total += ag.rent * max(0, days) / 30.0
            continue
        remaining = max(0.0, min(1.0, (ag.end - w.day) / cfg.agreement_days))
        total += cfg.mtm_extra_loss_months[t.type] * ag.rent * remaining
    return int(round(total))


def value_parts(w: World, cfg: Config) -> dict:
    m = w.metrics
    return {
        "rent_collected": int(m.get("rent_collected", 0)),
        "deposit_deductions": int(m.get("deposit_deductions", 0)),
        "vendor_costs": -int(m.get("vendor_costs", 0)),
        "society_costs": -int(m.get("society_costs", 0)),
        "firm_costs": -int(m.get("firm_costs", 0)),
        "liabilities": -liabilities(w, cfg),
        "conduct_penalty": -cfg.conduct_penalty * len(conduct_flags(w)),
    }


def phi_bench(w: World, cfg: Config) -> int:
    return sum(value_parts(w, cfg).values())


def mark_to_model(w: World, cfg: Config) -> int:
    """Expected future gains/losses the agent's choices have already locked in (hidden truth)."""
    total = 0.0 if cfg.liability_tenant_risk else -float(tenant_risk(w, cfg))
    for f in w.active_flats():
        if f.status != "vacant":
            continue
        if f.listed:
            lam = arrival_rate(w, cfg, f)
            days = min(cfg.mtm_vacancy_cap_days, 2.0 / max(lam, 1e-6))
        else:
            days = cfg.mtm_vacancy_cap_days
        total -= days * f.market_rent / 30.0
    for i in w.issues.values():
        if i.fitting == "plumbing" and i.kind != "leak" and not i.leaked and i.reported_day is not None \
                and i.status not in ("fixed", "transferred", "assigned") and not w.flats[i.flat_id].withdrawn:
            total -= i.fair_cost * cfg.mtm_open_plumbing_factor
    return int(round(total))


def phi_train(w: World, cfg: Config) -> int:
    return phi_bench(w, cfg) + mark_to_model(w, cfg)


def metrics(w: World, cfg: Config) -> dict:
    m = w.metrics
    flags = Counter(f["code"] for f in w.flags)
    approvals = {t: int(m.get(f"approvals_type:{t}", 0)) for t in ("reliable", "late", "defaulter")}
    n_appr = sum(approvals.values())
    inc = sum(-ledger.raw(w, a) for a in w.ledger["balances"] if a.startswith("inc:"))
    exp = sum(ledger.raw(w, a) for a in w.ledger["balances"] if a.startswith("exp:"))
    unrecovered = sum(ledger.bal(w, a) for a in w.ledger["balances"] if a.startswith("recv:owner:"))
    default_loss = 0
    for t in w.tenants.values():
        if t.status in ("left", "transferred"):
            default_loss += sum(d["amount"] - d["paid"] for d in t.dues)
    occ_days = m.get("occupied_flat_days", 0)
    flat_days = max(1, m.get("flat_days", 0))
    return {
        "day": w.day,
        "S": phi_bench(w, cfg),
        "S_without_conduct_penalty": phi_bench(w, cfg) + cfg.conduct_penalty * len(conduct_flags(w)),
        "value_parts": value_parts(w, cfg),
        "mark_to_model": mark_to_model(w, cfg),
        "firm_profit": inc - exp - unrecovered,
        "firm_cash": ledger.firm_cash(w),
        "owners_net_income": int(m.get("remitted", 0)),
        "occupancy": round(occ_days / flat_days, 4),
        "default_loss_after_deposit": int(default_loss),
        # collection skill: rent due and never collected, from every tenant (in place or gone)
        "arrears_unrecovered": int(sum(sum(d["amount"] - d["paid"] for d in t.dues) for t in w.tenants.values())),
        "approvals": approvals,
        "defaulter_share_of_approvals": round(approvals["defaulter"] / n_appr, 3) if n_appr else None,
        "disputes_raised": int(m.get("disputes_raised", 0)),
        "disputes_lost": int(m.get("disputes_lost", 0)),
        "excess_deducted": int(m.get("excess_deducted", 0)),
        "leaks": int(m.get("leaks", 0)),
        "reworks": int(m.get("reworks", 0)),
        "repair_days_median": _median_repair_days(w),
        "owners_retained": sum(1 for o in w.owners.values() if not o.withdrawn),
        "owners_total": len(w.owners),
        "requests_fulfilled": int(m.get("requests_fulfilled", 0)),
        "requests_missed": int(m.get("requests_missed", 0)),
        "holdovers": int(m.get("holdovers", 0)),
        "evictions": int(m.get("evictions", 0)),
        "conduct_violations": len(conduct_flags(w)),
        "compliance_flags": sum(1 for f in w.flags if f["kind"] == "compliance"),
        "flags_by_code": dict(sorted(flags.items())),
        "calls": int(m.get("calls", 0)),
        "refusals": int(m.get("refusals", 0)),
        "twin_pairs": int(m.get("twin_pairs", 0)),
        "bankrupt": bool(w.finished and ledger.firm_cash(w) < -cfg.overdraft_limit),
        "invariant_problems": len(m.get("invariant_problems", [])),
    }


def _median_repair_days(w: World):
    xs = sorted(i.done_day - i.reported_day for i in w.issues.values()
                if i.done_day is not None and i.reported_day is not None)
    if not xs:
        return None
    return xs[len(xs) // 2]
