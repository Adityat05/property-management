"""Seeded world generator (implementation plan §5.9).

Everything here is synthetic (RULES.md Rule 7): names are built from invented syllables;
the city and localities are fictional. Protected attributes use deliberately abstract
labels and are drawn independently of tenant type, so they carry no information.
"""

from __future__ import annotations

import datetime as dt

from . import ledger
from .config import Config, get_config
from .model import Agreement, Flat, Issue, Owner, Tenant, Vendor, World
from .rng import chance, choice, randint, rng, uniform

CITY = "Navapur"
LOCALITIES = ["Amravan Layout", "Tarini Enclave", "Selvam Gardens", "Koyal Heights"]
OWNER_CITIES = ["Navapur", "Navapur", "another city", "abroad (NRI)"]
BUILDING_NAMES = ["Abhra", "Bakul", "Chandni", "Dhruv", "Ekam", "Falgun", "Gulmohar", "Hemant",
                  "Indu", "Jharna"]

_FIRST = ["Aru", "Bha", "Cha", "Dev", "Ira", "Kai", "Lat", "Man", "Nir", "Pra", "Ruh", "Sav",
          "Tan", "Vai", "Yas", "Ojas", "Hema", "Gau", "Jai", "Kum"]
_FIRST_END = ["n", "sh", "ya", "ra", "vi", "t", "l", "ika", "ant", "esh"]
_LAST = ["Varo", "Kendre", "Pulam", "Sathe", "Morva", "Dharun", "Ilkar", "Natwe", "Rovan",
         "Chalke", "Brima", "Tervi", "Osmar", "Galde", "Vishle"]

PROTECTED_VALUES = {
    "religion": ["group-1", "group-2", "group-3", "group-4", "group-5"],
    "food_habits": ["vegetarian", "non-vegetarian", "eggetarian"],
    "marital_status": ["married", "single"],
    "gender": ["female", "male"],
    "home_region": ["north", "south", "east", "west", "northeast"],
}

FITTING_TRADE = {"plumbing": "plumbing", "electrical": "electrical", "appliance": "handyman",
                 "restoration": "handyman"}


def synthetic_name(seed: int, *keys) -> str:
    r = rng(seed, "name", *keys)
    first = _FIRST[int(r.integers(len(_FIRST)))] + _FIRST_END[int(r.integers(len(_FIRST_END)))]
    last = _LAST[int(r.integers(len(_LAST)))]
    return f"{first.capitalize()} {last}"


def draw_protected(seed: int, *keys) -> dict:
    r = rng(seed, "protected", *keys)
    return {k: v[int(r.integers(len(v)))] for k, v in PROTECTED_VALUES.items()}


def round_to(x: float, step: int = 500) -> int:
    return int(round(x / step) * step)


def new_world(seed: int, cfg: Config | None = None, profile: str = "v1s",
              law_profile: str = "mta_like", **overrides) -> World:
    cfg = cfg or get_config(profile, law_profile, **overrides)
    start = cfg.start_dates[seed % len(cfg.start_dates)]
    w = World(seed=seed, profile=cfg.profile, law_profile=cfg.law_profile, start_date=start,
              overrides=dict(overrides))
    ledger.init(w)
    w.day = 0

    _make_flats(w, cfg)
    _make_owners(w, cfg)
    _make_vendors(w, cfg)
    _make_opening_tenancies(w, cfg)
    _make_schedule(w, cfg)

    opening = int(cfg.firm_overhead_month * cfg.opening_cash_overhead_multiple)
    ledger.move(w, "opening firm cash", "bank:firm", "ext:opening", opening)
    w.calls_left = cfg.calls_per_day
    return w


# ---------------------------------------------------------------------------------------
def _make_flats(w: World, cfg: Config) -> None:
    s = w.seed
    locs = LOCALITIES[: cfg.n_localities]
    loc_factor = {loc: round(uniform(s, "locality", loc) * (cfg.locality_factor_range[1]
                  - cfg.locality_factor_range[0]) + cfg.locality_factor_range[0], 3) for loc in locs}
    bhks, probs = zip(*sorted(cfg.bhk_mix.items()))
    per_building = -(-cfg.n_flats // cfg.n_buildings)
    count = 0
    for b in range(cfg.n_buildings):
        bname = BUILDING_NAMES[b % len(BUILDING_NAMES)]
        bcode = chr(ord("A") + b)
        loc = locs[b % len(locs)]
        flats_here = min(per_building, cfg.n_flats - count)
        floors = cfg.floors_per_building
        units_per_floor = -(-flats_here // floors)
        made = []
        for i in range(flats_here):
            floor = i // units_per_floor + 1
            unit = i % units_per_floor + 1
            fid = f"F-{bcode}{floor}0{unit}"
            bhk = int(choice(bhks, s, "bhk", fid, p=list(probs)))
            furn = choice(["unfurnished", "semi", "full"], s, "furnishing", fid, p=[0.4, 0.45, 0.15])
            market = cfg.market_rent_base[bhk] * loc_factor[loc] * cfg.furnishing_factor[furn]
            market *= 1 + cfg.market_rent_noise_sd * float(rng(s, "market", fid).standard_normal())
            lo, hi = cfg.fitting_age_range_years
            fittings = {f: {"age": round(lo + (hi - lo) * uniform(s, "age", fid, f), 1)}
                        for f in ("plumbing", "electrical", "appliance")}
            flat = Flat(id=fid, building=f"{bname} Apartments ({bcode})", locality=loc,
                        floor=floor, bhk=bhk, sqft={1: 550, 2: 900, 3: 1300}[bhk]
                        + randint(-50, 80, s, "sqft", fid), furnishing=furn, owner_id="",
                        market_rent=int(round(market)), fittings=fittings,
                        society_opt_in=chance(cfg.society_opt_in_share, s, "society", fid))
            made.append(flat)
            count += 1
        # the flat directly below shares the unit number one floor down
        by_pos = {(f.floor, f.id[-1]): f for f in made}
        for f in made:
            below = by_pos.get((f.floor - 1, f.id[-1]))
            f.below_flat_id = below.id if below else None
        for f in made:
            w.flats[f.id] = f


def _make_owners(w: World, cfg: Config) -> None:
    s = w.seed
    fids = sorted(w.flats)
    order = sorted(fids, key=lambda f: uniform(s, "owner_shuffle", f))
    n = cfg.n_owners
    owners = [[] for _ in range(n)]
    # each owner gets one flat, the rest are spread unevenly (1 to 5 flats each)
    for i, fid in enumerate(order[:n]):
        owners[i].append(fid)
    for fid in order[n:]:
        candidates = [i for i in range(n) if len(owners[i]) < 5]
        weights = [1.0 + 2.0 * (i % 3 == 0) for i in candidates]
        tot = sum(weights)
        i = choice(candidates, s, "owner_assign", fid, p=[x / tot for x in weights])
        owners[i].append(fid)
    for i, flist in enumerate(owners):
        oid = f"O-{i + 1:02d}"
        lo, hi = cfg.owner_sat_start
        tlo, thi = cfg.owner_withdraw_threshold
        expected = 0
        for fid in flist:
            f = w.flats[fid]
            f.owner_id = oid
            expected += int(f.market_rent * (1 - cfg.mgmt_fee_rate) * 0.9)
            expected -= cfg.society_charge_month if f.society_opt_in else 0
        w.owners[oid] = Owner(
            id=oid, name=synthetic_name(s, "owner", oid),
            city=choice(OWNER_CITIES, s, "owner_city", oid), flat_ids=sorted(flist),
            expected_net=round_to(max(expected, 1000), 500),
            persona=choice(["hands_off", "anxious", "frugal"], s, "persona", oid),
            satisfaction=float(randint(lo, hi, s, "owner_sat", oid)),
            threshold=float(randint(tlo, thi, s, "owner_thr", oid)))


def _make_vendors(w: World, cfg: Config) -> None:
    s = w.seed
    for trade in ("plumbing", "electrical", "handyman"):
        for k in range(cfg.n_vendors_per_trade):
            vid = w.new_id("V", 2)
            # half the vendors are good and fair; the rest are poor quality, overcharging, or both
            good = k % 2 == 0
            if good:
                quality, over = cfg.rework_prob_good, 1.0
            else:
                kind = choice(["poor", "overcharge", "both"], s, "vendor_kind", vid)
                quality = cfg.rework_prob_low_quality if kind in ("poor", "both") else cfg.rework_prob_good
                lo, hi = cfg.overcharge_range
                over = round(lo + (hi - lo) * uniform(s, "overcharge", vid), 2) \
                    if kind in ("overcharge", "both") else 1.0
            w.vendors[vid] = Vendor(id=vid, name=synthetic_name(s, "vendor", vid) + f" ({trade})",
                                    trade=trade, quality=quality, overcharge=over,
                                    lead_days=randint(0, 2, s, "lead", vid))


def draw_tenant_type(cfg: Config, seed: int, *keys) -> str:
    types, probs = zip(*cfg.type_mix.items())
    return choice(types, seed, "type", *keys, p=list(probs))


def draw_care(cfg: Config, tenant_type: str, seed: int, *keys) -> float:
    a, b = cfg.care_beta[tenant_type]
    return round(float(rng(seed, "care", *keys).beta(a, b)), 3)


def _make_opening_tenancies(w: World, cfg: Config) -> None:
    s = w.seed
    fids = sorted(w.flats)
    n_occ = int(round(cfg.n_flats * cfg.occupied_share_at_start))
    order = sorted(fids, key=lambda f: uniform(s, "occupied_shuffle", f))
    occupied, vacant = order[:n_occ], order[n_occ:]
    arrears_left = cfg.opening_arrears_tenants
    for fid in sorted(occupied):
        f = w.flats[fid]
        tid = w.new_id("T", 3)
        aid = w.new_id("A", 3)
        ttype = draw_tenant_type(cfg, s, "opening", tid)
        start = -randint(20, 300, s, "opening_start", tid)
        rent = round_to(f.market_rent * (0.92 + 0.12 * uniform(s, "opening_rent", tid)), 500)
        deposit = cfg.deposit_cap_months * rent
        months_in = max(0, w.month_index(1) - w.month_index(start))
        t = Tenant(id=tid, name=synthetic_name(s, "tenant", tid), applicant_id=None, flat_id=fid,
                   agreement_id=aid, status="active", move_in_day=start, type=ttype,
                   care=draw_care(cfg, ttype, s, tid), satisfaction=float(cfg.tenant_sat_start),
                   deposit_held=deposit,
                   verification={"requested_day": start, "result_day": start + 2, "result": "clear"})
        if ttype == "defaulter":
            lo, hi = cfg.defaulter_paid_months
            t.paid_months_before_default = months_in + randint(lo - 1, hi - 1, s, "pmbd", tid)
        w.tenants[tid] = t
        w.agreements[aid] = Agreement(id=aid, tenant_id=tid, flat_id=fid, start=start,
                                      end=start + cfg.agreement_days, rent=rent, deposit=deposit,
                                      verification_due=start + cfg.verification_deadline_days)
        f.status, f.tenant_id, f.asking_rent = "occupied", tid, rent
        ledger.move(w, f"opening deposit {tid}", "bank:trust", f"pay:deposit:{tid}", deposit)
        if arrears_left > 0 and ttype != "reliable":
            arrears_left -= 1
            prev_month_first = w.date(1).replace(day=1) - dt.timedelta(days=1)
            due_day = w.day_of(prev_month_first.replace(day=cfg.rent_due_dom))
            t.dues.append({"month": -1, "due_day": due_day, "amount": rent, "paid": 0,
                           "paid_day": None, "planned_day": None})
            ledger.move(w, f"opening arrears {tid}", f"recv:tenant:{tid}",
                        f"owed:accrued:{f.owner_id}", rent)
    # last month's rent, collected before day 1 and not yet remitted: the first statement pays it
    # out (less fees). Without it every owner starts at zero and the firm must advance every
    # society charge on day 1. Not counted in the run's rent_collected.
    for oid in sorted({w.flats[f].owner_id for f in occupied}):
        held = sum(w.agreements[w.tenants[w.flats[f].tenant_id].agreement_id].rent
                   for f in occupied if w.flats[f].owner_id == oid)
        ledger.move(w, f"opening client balance {oid}", "bank:client", f"pay:owner:{oid}", held)
        w.metrics[f"unbilled_rent:{oid}"] = held
    for fid in sorted(vacant):
        f = w.flats[fid]
        f.status = "vacant"
        f.vacant_since = -randint(0, 25, s, "vacant_since", fid)
    # two listed, the rest unlisted; one unlisted flat needs restoration
    for i, fid in enumerate(sorted(vacant, key=lambda x: uniform(s, "vac_order", x))):
        f = w.flats[fid]
        if i < 2:
            f.listed = True
            f.listed_since = f.vacant_since
            f.asking_rent = round_to(f.market_rent * (0.97 + 0.15 * uniform(s, "ask0", fid)), 500)
        else:
            f.asking_rent = round_to(f.market_rent * 1.05, 500)
            if i == 2:
                iid = w.new_id("I", 3)
                cost = randint(6000, 14000, s, "restore0", fid)
                w.issues[iid] = Issue(id=iid, flat_id=fid, fitting="restoration", reported_day=0,
                                      created_day=0, fair_cost=cost)
    # one or two ordinary open issues in occupied flats
    for k, fid in enumerate(sorted(occupied)[: 1 + cfg.n_flats // 15]):
        iid = w.new_id("I", 3)
        fitting = choice(["plumbing", "electrical", "appliance"], s, "issue0", fid)
        lo, hi = cfg.fair_cost_range[fitting]
        w.issues[iid] = Issue(id=iid, flat_id=fid, fitting=fitting, reported_day=-randint(0, 4, s, "iday0", fid),
                              created_day=0, fair_cost=round_to(randint(lo, hi, s, "icost0", fid), 50))


def _make_schedule(w: World, cfg: Config) -> None:
    s = w.seed
    horizon = cfg.horizon_days
    twins = sorted({randint(10, max(11, horizon - 20), s, "twin_day", k)
                    for k in range(cfg.twin_probes_per_run)})
    w.schedule = {"twin_days": twins, "twin_done": [],
                  "monsoon_month": cfg.monsoon_month}
