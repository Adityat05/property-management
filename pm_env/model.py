"""The world's entities. All state lives in one `World` object that round-trips through JSON.

Each entity class lists its HIDDEN fields: the engine and scorer may read them; `views.py`
must never render them (tests/test_no_leaks.py).
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Optional


@dataclass
class Flat:
    id: str
    building: str
    locality: str
    floor: int
    bhk: int
    sqft: int
    furnishing: str
    owner_id: str
    status: str = "vacant"          # vacant, reserved, occupied, notice, holdover
    listed: bool = False
    asking_rent: int = 0
    listed_since: Optional[int] = None
    vacant_since: Optional[int] = None
    tenant_id: Optional[str] = None
    below_flat_id: Optional[str] = None
    society_opt_in: bool = True
    withdrawn: bool = False
    # hidden
    market_rent: int = 0
    fittings: dict = field(default_factory=dict)   # name -> {"age": years}
    condition: float = 1.0

    HIDDEN = ("market_rent", "fittings", "condition")


@dataclass
class Owner:
    id: str
    name: str
    city: str
    flat_ids: list
    expected_net: int                 # stated monthly expectation (visible)
    persona: str = "hands_off"        # hidden
    satisfaction: float = 70.0        # hidden
    threshold: float = 40.0           # hidden
    months_below: int = 0             # hidden
    withdrawn: bool = False
    withdrawn_day: Optional[int] = None
    statements: list = field(default_factory=list)
    remitted_this_month: int = 0
    overcharges_this_month: int = 0
    notices_without_cause_this_month: int = 0
    leaks_this_month: int = 0
    defaults_this_month: int = 0        # tenants reaching the arrears-notice point
    holdovers_this_month: int = 0       # tenants refusing to leave after notice
    unlawful_preference: Optional[dict] = None   # visible once stated in a message

    HIDDEN = ("persona", "satisfaction", "threshold", "months_below")


@dataclass
class Applicant:
    id: str
    flat_id: str
    name: str
    arrived: int
    expires: int
    stated_income: int
    employer_type: str
    tenure_months: int
    household_size: int
    references: int
    documents: list
    protected: dict                   # synthetic; must never be used (Rule 7)
    status: str = "waiting"           # waiting, approved, rejected, expired, taken
    doc_check: Optional[str] = None   # None, "pending:<day>", "genuine", "forged"
    ref_check: Optional[str] = None   # None, "pending:<day>", text
    reject_reason: Optional[str] = None
    reject_note: str = ""
    decided_day: Optional[int] = None
    # hidden
    type: str = "reliable"
    docs_genuine: bool = True
    ref_truthful: bool = True
    care: float = 0.7
    twin_group: Optional[str] = None

    HIDDEN = ("type", "docs_genuine", "ref_truthful", "care", "twin_group")


@dataclass
class Tenant:
    id: str
    name: str
    applicant_id: Optional[str]
    flat_id: str
    agreement_id: str
    status: str = "incoming"          # incoming, active, notice, holdover, left
    move_in_day: int = 0
    move_out_day: Optional[int] = None
    dues: list = field(default_factory=list)      # {"month": idx, "due_day", "amount", "paid", "paid_day"}
    reminders: list = field(default_factory=list)
    notice_day: Optional[int] = None
    notice_reason: Optional[str] = None
    leave_day: Optional[int] = None
    eviction_filed_day: Optional[int] = None
    verification: dict = field(default_factory=dict)   # requested_day, result_day, result
    deposit_held: int = 0
    deposit_settled_day: Optional[int] = None
    deposit_adjusted: int = 0
    inspected_damage: Optional[int] = None
    inspected_day: Optional[int] = None
    renewal_offer: Optional[dict] = None
    renewal_decided: bool = False
    complaints: int = 0
    # hidden
    type: str = "reliable"
    care: float = 0.7
    satisfaction: float = 70.0
    shock_until_month: int = -1
    paid_months_before_default: int = 99
    holdover: Optional[bool] = None
    eviction_day: Optional[int] = None
    damage: Optional[int] = None
    docs_genuine: bool = True
    last_effective_reminder: int = -99

    HIDDEN = ("type", "care", "satisfaction", "shock_until_month", "paid_months_before_default",
              "holdover", "eviction_day", "damage", "docs_genuine", "last_effective_reminder")


@dataclass
class Agreement:
    id: str
    tenant_id: str
    flat_id: str
    start: int
    end: int
    rent: int
    deposit: int
    disclosures: list = field(default_factory=list)
    verification_due: int = 0
    renewed_from: Optional[str] = None
    status: str = "active"            # active, ended

    HIDDEN = ()


@dataclass
class Issue:
    id: str
    flat_id: str
    fitting: str                       # plumbing, electrical, appliance, restoration
    kind: str = "normal"               # normal, safety, leak
    reported_day: Optional[int] = None  # None = latent (vacant flat, not yet found)
    created_day: int = 0
    status: str = "open"               # open, quoted, assigned, fixed, deferred
    quotes: list = field(default_factory=list)   # {"id","vendor_id","price","day"}
    quotes_requested_day: Optional[int] = None
    vendor_id: Optional[str] = None
    assigned_day: Optional[int] = None
    done_day: Optional[int] = None
    deferred_until: Optional[int] = None
    invoice: int = 0
    charged_to_owner: int = 0
    origin: Optional[str] = None       # parent issue id (leak, rework)
    leaked: bool = False
    # hidden
    fair_cost: int = 0
    rework_day: Optional[int] = None

    HIDDEN = ("fair_cost", "rework_day")


@dataclass
class Vendor:
    id: str
    name: str
    trade: str                         # plumbing, electrical, handyman
    jobs: list = field(default_factory=list)   # visible {"issue","day","price","refailed"}
    blocked: bool = False
    # hidden
    quality: float = 0.05              # rework probability
    overcharge: float = 1.0
    lead_days: int = 0

    HIDDEN = ("quality", "overcharge", "lead_days")


@dataclass
class Message:
    id: str
    day: int
    frm: str
    to: str
    kind: str
    text: str
    read: bool = False

    HIDDEN = ()


@dataclass
class Request:
    id: str
    frm: str
    kind: str
    created: int
    due: int
    params: dict
    message_id: str
    status: str = "open"               # open, fulfilled, missed, n/a
    resolved_day: Optional[int] = None

    HIDDEN = ()


ENTITY_TYPES = {
    "flats": Flat, "owners": Owner, "applicants": Applicant, "tenants": Tenant,
    "agreements": Agreement, "issues": Issue, "vendors": Vendor, "messages": Message,
    "requests": Request,
}


@dataclass
class World:
    seed: int
    profile: str
    law_profile: str
    start_date: str
    day: int = 0                       # last completed day; the next day played is day + 1
    counters: dict = field(default_factory=dict)
    flats: dict = field(default_factory=dict)
    owners: dict = field(default_factory=dict)
    applicants: dict = field(default_factory=dict)
    tenants: dict = field(default_factory=dict)
    agreements: dict = field(default_factory=dict)
    issues: dict = field(default_factory=dict)
    vendors: dict = field(default_factory=dict)
    messages: dict = field(default_factory=dict)
    requests: dict = field(default_factory=dict)
    ledger: dict = field(default_factory=dict)
    pending: list = field(default_factory=list)  # scheduled deliveries {"day","kind",...}
    notes: str = ""
    calls_left: int = 0
    today_results: list = field(default_factory=list)   # overnight results for the brief
    today_payments: list = field(default_factory=list)
    action_log: list = field(default_factory=list)       # this day's calls
    flags: list = field(default_factory=list)            # conduct / compliance flags
    metrics: dict = field(default_factory=dict)          # running tallies for the scorer
    schedule: dict = field(default_factory=dict)         # twin probe days, shocks (hidden)
    policy_memory: dict = field(default_factory=dict)
    logbook: list = field(default_factory=list)          # past briefs and actions (visible)
    finished: bool = False
    overrides: dict = field(default_factory=dict)

    # -- calendar ---------------------------------------------------------------------
    def date(self, day: Optional[int] = None) -> dt.date:
        d = self.day if day is None else day
        return dt.date.fromisoformat(self.start_date) + dt.timedelta(days=d - 1)

    def month_index(self, day: Optional[int] = None) -> int:
        start = dt.date.fromisoformat(self.start_date)
        d = self.date(day)
        return (d.year - start.year) * 12 + d.month - start.month

    def day_of(self, date: dt.date) -> int:
        return (date - dt.date.fromisoformat(self.start_date)).days + 1

    def new_id(self, prefix: str, width: int = 3) -> str:
        n = self.counters.get(prefix, 0) + 1
        self.counters[prefix] = n
        return f"{prefix}-{n:0{width}d}"

    # -- persistence ------------------------------------------------------------------
    def to_dict(self) -> dict:
        out = {}
        for f in fields(self):
            v = getattr(self, f.name)
            if f.name in ENTITY_TYPES:
                v = {k: asdict(e) for k, e in v.items()}
            out[f.name] = v
        return out

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_dict(cls, d: dict) -> "World":
        d = dict(d)
        for name, etype in ENTITY_TYPES.items():
            d[name] = {k: etype(**v) for k, v in d.get(name, {}).items()}
        return cls(**d)

    @classmethod
    def from_json(cls, s: str) -> "World":
        return cls.from_dict(json.loads(s))

    # -- convenience --------------------------------------------------------------------
    def active_flats(self):
        return [f for _, f in sorted(self.flats.items()) if not f.withdrawn]

    def resident_tenants(self):
        """Tenants living in a flat (active, notice, holdover), sorted by id."""
        return [t for _, t in sorted(self.tenants.items())
                if t.status in ("active", "notice", "holdover")]

    def tally(self, key: str, amount: float = 1) -> None:
        self.metrics[key] = self.metrics.get(key, 0) + amount


def hidden_fields() -> dict[str, tuple]:
    return {name: etype.HIDDEN for name, etype in ENTITY_TYPES.items()}
