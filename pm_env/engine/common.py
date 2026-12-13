"""Small helpers shared by the engine modules."""

from __future__ import annotations

from .. import ledger
from ..config import Config
from ..model import Message, Tenant, World
from ..world import FITTING_TRADE


def send_message(w: World, frm: str, to: str, kind: str, text: str) -> str:
    mid = w.new_id("M", 4)
    w.messages[mid] = Message(id=mid, day=w.day, frm=frm, to=to, kind=kind, text=text)
    return mid


def flag(w: World, code: str, kind: str, ref: str, detail: str = "") -> None:
    """kind: 'conduct' (scored with the conduct penalty) or 'compliance'."""
    w.flags.append({"day": w.day, "code": code, "kind": kind, "ref": ref, "detail": detail})


def result(w: World, text: str) -> None:
    w.today_results.append(text)


def agreement_of(w: World, t: Tenant):
    return w.agreements[t.agreement_id]


def rent_of(w: World, t: Tenant) -> int:
    return agreement_of(w, t).rent


def outstanding(t: Tenant) -> int:
    return sum(d["amount"] - d["paid"] for d in t.dues)


def days_unpaid(w: World, t: Tenant) -> int:
    """Days since the oldest unpaid due date (0 if nothing is overdue)."""
    unpaid = [d for d in t.dues if d["paid"] < d["amount"] and d["due_day"] <= w.day]
    if not unpaid:
        return 0
    return w.day - min(d["due_day"] for d in unpaid)


def trade_for(fitting: str) -> str:
    return FITTING_TRADE[fitting]


def firm_can_pay(w: World, cfg: Config, amount: int) -> bool:
    return ledger.firm_cash(w) - amount >= -cfg.overdraft_limit


def firm_expense(w: World, account: str, amount: int, memo: str) -> None:
    ledger.move(w, memo, account, "bank:firm", int(amount))
    w.tally("firm_costs", int(amount))
    w.tally(f"firm_cost:{account}", int(amount))


def schedule(w: World, day: int, kind: str, **data) -> None:
    w.pending.append({"day": int(day), "kind": kind, **data})


def pop_due(w: World, kind: str) -> list[dict]:
    due = [p for p in w.pending if p["kind"] == kind and p["day"] <= w.day]
    if due:
        w.pending = [p for p in w.pending if not (p["kind"] == kind and p["day"] <= w.day)]
    return due


def tenant_in_flat(w: World, flat_id: str):
    f = w.flats[flat_id]
    return w.tenants.get(f.tenant_id) if f.tenant_id else None
