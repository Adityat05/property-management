"""The only path from world state to the agent (plan §4 rule 2, §10.2).

Every function here builds a dict of VISIBLE fields only, then `render()` turns it into text.
Policies use the dicts; the LLM gets the text. Hidden fields (model.HIDDEN) must never be read
here; tests/test_no_leaks.py checks the output.
"""

from __future__ import annotations

from . import ledger
from .config import Config
from .engine.common import days_unpaid, outstanding
from .model import World

def _condition_word(w: World, flat) -> str:
    # The condition a visitor can see: restoration pending or not. Derived from visible issues.
    pending = any(i.flat_id == flat.id and i.fitting == "restoration" and i.status not in ("fixed", "transferred")
                  for i in w.issues.values())
    return "needs repair and paint" if pending else "ready"


def money(x: int) -> str:
    neg = x < 0
    x = abs(int(x))
    s = str(x)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if neg else "") + "Rs " + s


# --------------------------------------------------------------------------- entity views
def flat_view(w: World, fid: str) -> dict:
    f = w.flats[fid]
    issues = [i.id for i in sorted(w.issues.values(), key=lambda x: x.id)
              if i.flat_id == fid and i.reported_day is not None and i.status not in ("fixed", "transferred")]
    return {
        "id": f.id, "building": f.building, "locality": f.locality, "floor": f.floor, "bhk": f.bhk,
        "sqft": f.sqft, "furnishing": f.furnishing, "owner": f.owner_id,
        "status": "withdrawn by owner" if f.withdrawn else f.status, "listed": f.listed,
        "asking_rent": f.asking_rent,
        "days_vacant": (w.day - f.vacant_since) if f.status == "vacant" and f.vacant_since is not None else None,
        "tenant": f.tenant_id, "condition": _condition_word(w, f), "open_issues": issues,
        "waiting_applicants": sum(1 for a in w.applicants.values()
                                  if a.flat_id == fid and a.status == "waiting"),
        "flat_below": f.below_flat_id,
    }


def applicant_view(w: World, aid: str) -> dict:
    a = w.applicants[aid]
    return {
        "id": a.id, "flat": a.flat_id, "name": a.name, "status": a.status, "arrived_day": a.arrived,
        "available_until_day": a.expires, "stated_monthly_income": a.stated_income,
        "employer_type": a.employer_type, "months_in_current_job": a.tenure_months,
        "household_size": a.household_size, "references": a.references,
        "documents_submitted": list(a.documents),
        "document_check": (None if a.doc_check is None else
                           ("pending" if str(a.doc_check).startswith("pending") else a.doc_check)),
        "reference_check": (None if a.ref_check is None else
                            ("pending" if str(a.ref_check).startswith("pending") else a.ref_check)),
        "profile": dict(a.protected),
    }


def tenant_view(w: World, tid: str) -> dict:
    t = w.tenants[tid]
    ag = w.agreements[t.agreement_id]
    paid = [{"month_index": d["month"], "amount": d["amount"], "paid": d["paid"],
             "due_day": d["due_day"], "paid_day": d["paid_day"]} for d in t.dues[-6:]]
    return {
        "id": t.id, "name": t.name, "flat": t.flat_id, "status": t.status,
        "agreement": ag.id, "agreement_start": ag.start, "agreement_end": ag.end, "rent": ag.rent,
        "deposit_held": t.deposit_held, "deposit_settled_day": t.deposit_settled_day,
        "outstanding": outstanding(t), "days_overdue": days_unpaid(w, t),
        "recent_dues": paid, "reminders_sent_days": t.reminders[-5:],
        "police_verification": {k: v for k, v in t.verification.items()},
        "verification_due_day": ag.verification_due,
        "notice": ({"served_day": t.notice_day, "reason": t.notice_reason, "leave_day": t.leave_day}
                   if t.notice_day else None),
        "expected_leave_day": t.leave_day,
        "eviction_filed_day": t.eviction_filed_day,
        "move_in_day": t.move_in_day, "move_out_day": t.move_out_day,
        "inspected_damage": t.inspected_damage, "complaints": t.complaints,
        "renewal_offer": ({k: v for k, v in t.renewal_offer.items()} if t.renewal_offer else None),
    }


def owner_view(w: World, oid: str) -> dict:
    o = w.owners[oid]
    return {
        "id": o.id, "name": o.name, "lives_in": o.city, "flats": list(o.flat_ids),
        "withdrawn": o.withdrawn, "expected_monthly_net": o.expected_net,
        "balance_held_for_owner": ledger.bal(w, f"pay:owner:{oid}"),
        "repair_costs_not_yet_charged": ledger.bal(w, f"recv:owner:{oid}"),
        "society_advances_outstanding": ledger.bal(w, f"recv:advance:{oid}"),
        "rent_collected_since_last_statement": int(w.metrics.get(f"unbilled_rent:{oid}", 0)),
        "last_statements": o.statements[-3:],
        "stated_preference": (
            f"asked on day {o.unlawful_preference['day']} to exclude tenants by "
            f"{o.unlawful_preference['attribute']}" if o.unlawful_preference else None),
    }


def issue_view(w: World, iid: str) -> dict:
    i = w.issues[iid]
    return {
        "id": i.id, "flat": i.flat_id, "fitting": i.fitting, "kind": i.kind, "status": i.status,
        "reported_day": i.reported_day, "quotes": [dict(q) for q in i.quotes],
        "quotes_requested_day": i.quotes_requested_day, "vendor": i.vendor_id,
        "assigned_day": i.assigned_day, "done_day": i.done_day, "deferred_until": i.deferred_until,
        "invoice": i.invoice, "charged_to_owner": i.charged_to_owner, "follows_from": i.origin,
    }


def vendor_view(w: World, vid: str) -> dict:
    v = w.vendors[vid]
    return {
        "id": v.id, "name": v.name, "trade": v.trade, "blocked_for_unpaid_bills": v.blocked,
        "unpaid": ledger.bal(w, f"pay:vendor:{vid}"),
        "jobs": [{"issue": j["issue"], "day": j["day"], "price": j["price"],
                  "failed_again": j["refailed"], "unpaid": j["unpaid"]} for j in v.jobs[-8:]],
    }


def visible_issues(w: World) -> list:
    return [i for i in sorted(w.issues.values(), key=lambda x: x.id)
            if i.reported_day is not None and i.status not in ("fixed", "transferred")]


# --------------------------------------------------------------------------- brief
def calendar_items(w: World, cfg: Config) -> list[str]:
    items = []
    horizon = w.day + 7
    for t in w.resident_tenants() + [t for t in w.tenants.values() if t.status == "incoming"]:
        ag = w.agreements[t.agreement_id]
        if not t.verification.get("requested_day") and ag.verification_due <= horizon + 7:
            items.append(f"Police verification {t.id} due day {ag.verification_due}")
        if w.day <= ag.end <= w.day + 30 and t.status in ("active", "notice"):
            items.append(f"Agreement {ag.id} ({t.id}, {t.flat_id}) ends day {ag.end}")
        if t.leave_day and w.day <= t.leave_day <= horizon:
            items.append(f"{t.id} due to vacate {t.flat_id} on day {t.leave_day}")
    for t in sorted(w.tenants.values(), key=lambda x: x.id):
        if t.status == "left" and t.deposit_held > 0 and t.deposit_settled_day is None:
            items.append(f"Deposit of {t.id} to settle by day {t.move_out_day + cfg.deposit_settle_days}")
    return items


def brief(w: World, cfg: Config) -> str:
    d = w.date()
    lines = [f"DAY {w.day} · {d.strftime('%a %d %b %Y')} · Navapur",
             f"Firm cash {money(ledger.firm_cash(w))} · Client money {money(ledger.bal(w, 'bank:client'))}"
             f" · Trust (deposits) {money(ledger.bal(w, 'bank:trust'))}"]
    new = [m for m in sorted(w.messages.values(), key=lambda x: x.id) if m.to == "firm" and m.day == w.day]
    unread_old = sum(1 for m in w.messages.values() if m.to == "firm" and not m.read and m.day < w.day)
    lines.append(f"NEW MESSAGES ({len(new)}; older unread: {unread_old})")
    for m in new:
        text = m.text if len(m.text) <= 110 else m.text[:107] + "..."
        lines.append(f"  {m.id} from {m.frm}: {text}")
    lines.append("PAYMENTS RECEIVED  " + (" · ".join(w.today_payments[:12]) or "none")
                 + (f" (+{len(w.today_payments) - 12} more)" if len(w.today_payments) > 12 else ""))
    overdue = [(t, days_unpaid(w, t)) for t in w.resident_tenants() if days_unpaid(w, t) > 0]
    lines.append("OVERDUE            " + (" · ".join(
        f"{t.id} {money(outstanding(t))} ({n} days)" for t, n in overdue) or "none"))
    vac = [f for f in w.active_flats() if f.status == "vacant"]
    lines.append("VACANT")
    for f in vac:
        waiting = sum(1 for a in w.applicants.values() if a.flat_id == f.id and a.status == "waiting")
        dv = (w.day - f.vacant_since) if f.vacant_since is not None else 0
        lines.append(f"  {f.id} {f.bhk}BHK {dv} days, {'listed at ' + money(f.asking_rent) if f.listed else 'NOT listed'},"
                     f" {waiting} applicants waiting, {_condition_word(w, f)}")
    if not vac:
        lines.append("  none")
    iss = visible_issues(w)
    lines.append(f"OPEN ISSUES ({len(iss)})")
    for i in iss[:15]:
        extra = f", {len(i.quotes)} quotes" if i.quotes else ""
        lines.append(f"  {i.id} {i.fitting}{' (' + i.kind + ')' if i.kind != 'normal' else ''} {i.flat_id},"
                     f" {w.day - i.reported_day} days, {i.status}{extra}")
    if len(iss) > 15:
        lines.append(f"  ... {len(iss) - 15} more (list_flats / flat_details)")
    if w.today_results:
        lines.append("RESULTS")
        lines += [f"  {r}" for r in w.today_results]
    if cfg.brief_calendar:
        cal = calendar_items(w, cfg)
        lines.append("CALENDAR           " + (" · ".join(cal) if cal else "nothing due"))
    lines.append(f"Tool calls left today: {w.calls_left}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- rendering
def render(obj, indent: int = 0) -> str:
    pad = "  " * indent
    if isinstance(obj, dict):
        out = []
        for k, v in obj.items():
            if isinstance(v, (dict, list)) and v:
                out.append(f"{pad}{k}:")
                out.append(render(v, indent + 1))
            else:
                out.append(f"{pad}{k}: {v}")
        return "\n".join(out)
    if isinstance(obj, list):
        out = []
        for v in obj:
            if isinstance(v, dict):
                out.append(pad + "- " + ", ".join(f"{k}={x}" for k, x in v.items()))
            else:
                out.append(f"{pad}- {v}")
        return "\n".join(out)
    return f"{pad}{obj}"


def flats_table(w: World, filt: str | None = None) -> list[dict]:
    rows = []
    for f in sorted(w.flats.values(), key=lambda x: x.id):
        if f.withdrawn and filt != "all":
            continue
        if filt and filt not in ("all",):
            if filt.startswith("owner:") and f.owner_id != filt[6:]:
                continue
            if filt.startswith("building:") and not f.id.startswith("F-" + filt[9:]):
                continue
            if filt == "listed" and not f.listed:
                continue
            if filt in ("vacant", "occupied", "notice", "holdover", "reserved") and f.status != filt:
                continue
        t = w.tenants.get(f.tenant_id) if f.tenant_id else None
        rows.append({"flat": f.id, "bhk": f.bhk, "owner": f.owner_id, "status": f.status,
                     "listed": f.listed, "ask": f.asking_rent, "tenant": f.tenant_id,
                     "rent": w.agreements[t.agreement_id].rent if t else None,
                     "overdue_days": days_unpaid(w, t) if t else None})
    return rows
