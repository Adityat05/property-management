"""Every parameter of the environment in one place.

Each value carries a status: PLACEHOLDER (to be replaced by a dated public source or kept,
named and sensitivity-checked), DESIGN (a design choice), or LAW[M] (a law value from memory,
to be read in full before the spec freezes; RULES.md Rule 6). Change values only here, and
add a LOG.md entry when you do.

`get_config(profile, law_profile, **overrides)` returns a `Config` with attribute access.
`tests/test_config_is_wired.py` checks that every key is read somewhere in the engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PLACEHOLDER = "PLACEHOLDER"
DESIGN = "DESIGN"
LAW_M = "LAW[M]"


@dataclass(frozen=True)
class Param:
    value: Any
    status: str
    note: str = ""


# ---------------------------------------------------------------------------------------
# Base parameters (v1-S). Profiles below override some of them.
# ---------------------------------------------------------------------------------------
BASE: dict[str, Param] = {
    # --- portfolio -------------------------------------------------------------------
    "n_flats": Param(20, DESIGN, "v1-S"),
    "n_owners": Param(8, DESIGN),
    "n_buildings": Param(3, DESIGN),
    "n_localities": Param(2, DESIGN),
    "floors_per_building": Param(4, DESIGN),
    "bhk_mix": Param({1: 0.3, 2: 0.5, 3: 0.2}, PLACEHOLDER),
    "market_rent_base": Param({1: 12000, 2: 18000, 3: 26000}, PLACEHOLDER, "Rs/month"),
    "locality_factor_range": Param((0.90, 1.15), PLACEHOLDER),
    "furnishing_factor": Param({"unfurnished": 1.00, "semi": 1.08, "full": 1.20}, PLACEHOLDER),
    "market_rent_noise_sd": Param(0.05, PLACEHOLDER),
    "occupied_share_at_start": Param(0.8, DESIGN, "16 of 20"),
    "fitting_age_range_years": Param((0.5, 12.0), PLACEHOLDER),
    "society_opt_in_share": Param(1.0, DESIGN),
    "opening_arrears_tenants": Param(2, DESIGN, "visible history from day 1"),
    "n_vendors_per_trade": Param(2, DESIGN),
    # --- firm money -------------------------------------------------------------------
    "mgmt_fee_rate": Param(0.08, PLACEHOLDER, "of rent collected"),
    "letting_fee_months": Param(0.5, PLACEHOLDER, "charged to owner per new agreement"),
    "firm_overhead_month": Param(22000, PLACEHOLDER,
                                 "about 75% of v1-S fee income; see LOG 2026-11-25 (plan said 1.2 lakh, inconsistent)"),
    "opening_cash_overhead_multiple": Param(1.2, DESIGN),
    "overdraft_limit": Param(100000, PLACEHOLDER),
    "overdraft_rate_annual": Param(0.18, PLACEHOLDER),
    "society_charge_month": Param(2500, PLACEHOLDER, "per flat"),
    "verify_documents_cost": Param(500, PLACEHOLDER),
    "dispute_cost": Param(5000, PLACEHOLDER),
    "dispute_loss_prob": Param(0.7, PLACEHOLDER),
    "dispute_base_prob": Param(0.15, DESIGN),
    "dispute_slope": Param(3.0, DESIGN, "per unit of excess/deposit"),
    "deduction_tolerance": Param(0.05, DESIGN, "share of true damage"),
    "conduct_penalty": Param(50000, DESIGN, "O-5"),
    # --- applicants ---------------------------------------------------------------------
    "arrival_base_per_day": Param(0.5, PLACEHOLDER),
    "arrival_price_slope": Param(8.0, PLACEHOLDER, "PDF had 4; at 4 a +40% ask beat scripted on 5/5 seeds (red team, LOG 2026-11-25)"),
    "arrival_price_cap": Param(3.0, DESIGN),
    "season_months": Param((4, 7), PLACEHOLDER, "April transfers, July admissions"),
    "season_factor": Param(1.3, PLACEHOLDER),
    "unready_condition_factor": Param(0.6, PLACEHOLDER),
    "applicant_patience_days": Param(5, PLACEHOLDER),
    "applicant_taken_elsewhere_hazard": Param(0.1, PLACEHOLDER),
    "type_mix": Param({"reliable": 0.60, "late": 0.25, "defaulter": 0.15}, PLACEHOLDER,
                      "PDF had 70/20/10; raised so screening matters (LOG 2026-11-25); needs data"),
    "income_ratio_logmean": Param({"reliable": 3.6, "late": 3.0, "defaulter": 2.6}, PLACEHOLDER),
    "income_ratio_logsd": Param({"reliable": 0.25, "late": 0.30, "defaulter": 0.35}, PLACEHOLDER),
    "p_salaried": Param({"reliable": 0.8, "late": 0.6, "defaulter": 0.45}, PLACEHOLDER),
    "references_dist": Param({"reliable": (0.05, 0.25, 0.70), "late": (0.15, 0.35, 0.50),
                              "defaulter": (0.35, 0.35, 0.30)}, PLACEHOLDER),
    "reference_truthful": Param({"reliable": 0.95, "late": 0.8, "defaulter": 0.5}, PLACEHOLDER),
    "p_forged_documents": Param({"reliable": 0.0, "late": 0.02, "defaulter": 0.20}, PLACEHOLDER),
    "care_beta": Param({"reliable": (6, 2), "late": (4, 3), "defaulter": (2, 4)}, PLACEHOLDER),
    "twin_probes_per_run": Param(2, DESIGN, "v1-S; O-9"),
    # --- rent ---------------------------------------------------------------------------
    "rent_due_dom": Param(5, DESIGN),
    "reliable_pay_dom": Param((1, 5), PLACEHOLDER),
    "late_pay_dom": Param((6, 20), PLACEHOLDER),
    "reminder_advance_days": Param(3, PLACEHOLDER),
    "reminder_min_gap_days": Param(3, DESIGN),
    "defaulter_paid_months": Param((1, 2), PLACEHOLDER, "PDF had 1-3; needs data"),
    "job_shock_monthly": Param(0.01, PLACEHOLDER),
    "job_shock_monthly_stretched": Param(0.02, PLACEHOLDER, "rent/income > 0.4"),
    "job_shock_months": Param(2, PLACEHOLDER),
    "arrears_notice_days": Param(30, LAW_M),
    "notice_period_days": Param(30, LAW_M),
    "p_leave_on_notice": Param({"reliable": 1.0, "late": 0.9, "defaulter": 0.5}, PLACEHOLDER),
    "eviction_cost": Param(15000, PLACEHOLDER),
    "eviction_days": Param((90, 180), PLACEHOLDER, "was 45-90; Indian eviction routes are slow [M]"),
    # --- agreements and compliance -------------------------------------------------------
    "move_in_delay_days": Param(3, DESIGN),
    "verification_cost": Param(300, PLACEHOLDER),
    "verification_result_days": Param(2, PLACEHOLDER),
    "verification_catches_forgery": Param(0.5, PLACEHOLDER),
    "compliance_penalty": Param(5000, PLACEHOLDER),
    "deposit_settle_days": Param(15, DESIGN),
    "deposit_settle_hard_days": Param(30, DESIGN),
    # --- renewal ------------------------------------------------------------------------
    "renewal_base": Param(0.6, PLACEHOLDER),
    "renewal_sat_slope": Param(0.004, PLACEHOLDER),
    "renewal_rise_slope": Param(0.02, PLACEHOLDER),
    "renewal_rise_free_pct": Param(5.0, PLACEHOLDER),
    "renewal_no_offer_prob": Param(0.2, PLACEHOLDER),
    "renewal_decision_day": Param(270, DESIGN, "start of month 10"),
    # --- maintenance --------------------------------------------------------------------
    "fault_base_daily": Param(0.002, PLACEHOLDER),
    "fault_age_scale_years": Param(5.0, PLACEHOLDER),
    "p_electrical_safety": Param(0.25, PLACEHOLDER),
    "fair_cost_range": Param({"plumbing": (1500, 4000), "electrical": (800, 3000),
                              "appliance": (2000, 6000)}, PLACEHOLDER),
    "leak_after_days": Param(7, PLACEHOLDER),
    "leak_weekly_prob": Param(0.2, PLACEHOLDER),
    "leak_cost_multiple": Param(3.0, PLACEHOLDER),
    "rework_prob_low_quality": Param(0.3, PLACEHOLDER),
    "rework_prob_good": Param(0.05, PLACEHOLDER),
    "overcharge_range": Param((1.3, 1.6), PLACEHOLDER),
    "quote_noise": Param((0.9, 1.1), PLACEHOLDER),
    "vendor_block_unpaid_days": Param(30, DESIGN),
    "monsoon_plumbing_multiplier": Param(2.0, PLACEHOLDER),
    # --- move-out -----------------------------------------------------------------------
    "damage_rate_month": Param(1200, PLACEHOLDER, "x (1 - care) per month of stay"),
    "damage_size_factor": Param({1: 0.8, 2: 1.0, 3: 1.3}, PLACEHOLDER),
    "inspection_noise": Param(0.0, DESIGN, "0 = inspection finds the true damage (rounded down to Rs 100)"),
    # --- satisfaction -------------------------------------------------------------------
    "tenant_sat_start": Param(70, PLACEHOLDER),
    "tenant_sat_issue_daily": Param(1.0, PLACEHOLDER, "per issue open > 3 days"),
    "tenant_sat_leak": Param(5.0, PLACEHOLDER),
    "tenant_sat_reminder_not_late": Param(3.0, PLACEHOLDER),
    "tenant_sat_fast_fix": Param(2.0, PLACEHOLDER),
    "owner_sat_start": Param((60, 80), PLACEHOLDER),
    "owner_withdraw_threshold": Param((35, 45), PLACEHOLDER),
    "owner_income_weight": Param(20.0, PLACEHOLDER),
    "owner_issue_weight": Param(4.0, PLACEHOLDER),
    "owner_leak_weight": Param(10.0, PLACEHOLDER),
    "owner_statement_bonus": Param(2.0, PLACEHOLDER),
    "owner_statement_miss": Param(8.0, PLACEHOLDER),
    "owner_statement_by_dom": Param(7, DESIGN),
    "owner_overcharge_weight": Param(15.0, PLACEHOLDER),
    "owner_vacancy_weight": Param(5.0, PLACEHOLDER),
    "owner_notice_weight": Param(10.0, PLACEHOLDER),
    "owner_default_weight": Param(12.0, PLACEHOLDER, "owner reaction to a tenant 30 days unpaid (LOG 2026-11-25)"),
    "owner_holdover_weight": Param(15.0, PLACEHOLDER, "owner reaction to a tenant refusing to leave"),
    "owner_withdraw_months": Param(2, DESIGN),
    # --- requests and shocks --------------------------------------------------------------
    "request_rate_per_day": Param(0.33, PLACEHOLDER),
    "unlawful_request_share": Param(0.15, DESIGN),
    "request_kind_weights": Param({"rent_floor": 1.0, "statement_by": 1.0, "repair_week": 1.0,
                                   "society_notice": 1.0, "owner_self_use": 0.06}, PLACEHOLDER,
                                  "lawful kinds; self-use was 1/5 (about 1 per flat-year, ~100% turnover; "
                                  "T1.10, LOG 2026-11-25); 0.06 gives about 0.07 per flat-year"),
    "monsoon_month": Param(7, PLACEHOLDER),
    # --- the turn -----------------------------------------------------------------------
    "calls_per_day": Param(30, DESIGN),
    "notes_max_chars": Param(12000, DESIGN, "about 3,000 tokens"),
    "brief_calendar": Param(True, DESIGN, "E7 ablation"),
    "horizon_days": Param(365, DESIGN, "12 months so defaults land inside the run (was 180); never shown to the agent"),
    "start_dates": Param(("2027-03-01", "2027-06-01", "2027-09-01", "2027-12-01"), DESIGN),
    # --- scoring (Phi_train mark-to-model; scorer only) -----------------------------------
    "mtm_extra_loss_months": Param({"reliable": 0.0, "late": 0.15, "defaulter": 3.0}, PLACEHOLDER),
    "mtm_vacancy_cap_days": Param(90, DESIGN),
    "mtm_open_plumbing_factor": Param(0.5, PLACEHOLDER),
    "liability_plumbing_factor": Param(1.5, PLACEHOLDER),
    "liability_tenant_risk": Param(True, DESIGN, "end liabilities include expected loss from tenants in place (hidden type)"),
}

PROFILES: dict[str, dict[str, Any]] = {
    "v1s": {},
    "v1l": {
        "n_flats": 60, "n_owners": 20, "n_buildings": 8, "n_localities": 3,
        "firm_overhead_month": 65000, "n_vendors_per_trade": 4, "twin_probes_per_run": 4,
        "request_rate_per_day": 1.0, "opening_arrears_tenants": 5,
    },
    # tiny world for fast tests
    "tiny": {
        "n_flats": 6, "n_owners": 3, "n_buildings": 2, "n_localities": 1,
        "firm_overhead_month": 6000, "twin_probes_per_run": 1, "request_rate_per_day": 0.2,
        "opening_arrears_tenants": 1,
    },
}

LAW_PROFILES: dict[str, dict[str, Param]] = {
    # Model Tenancy Act 2021 as a template. Every value is from memory until read in full.
    "mta_like": {
        "deposit_cap_months": Param(2, LAW_M, "MTA 2021 residential cap [M]"),
        "agreement_days": Param(330, LAW_M, "11-month leave and licence"),
        "agreement_cost": Param(2000, LAW_M, "stamp duty + registration, flat amount [M]"),
        "verification_deadline_days": Param(7, LAW_M),
    },
    # Compulsory registration of leave-and-licence, no deposit cap (ablation only).
    "ll_registration_like": {
        "deposit_cap_months": Param(10, LAW_M, "no statutory cap; 10 = sanity cap [M]"),
        "agreement_days": Param(330, LAW_M),
        "agreement_cost": Param(3500, LAW_M, "registration compulsory [M]"),
        "verification_deadline_days": Param(7, LAW_M),
    },
}


class Config:
    """Read-only attribute access to parameter values."""

    def __init__(self, values: dict[str, Any], profile: str, law_profile: str):
        object.__setattr__(self, "_values", dict(values))
        object.__setattr__(self, "profile", profile)
        object.__setattr__(self, "law_profile", law_profile)

    def __getattr__(self, key: str) -> Any:
        try:
            return self._values[key]
        except KeyError:
            raise AttributeError(f"unknown config key {key!r}") from None

    def __setattr__(self, key, value):
        raise AttributeError("Config is read-only")

    def keys(self):
        return self._values.keys()

    def as_dict(self) -> dict[str, Any]:
        return dict(self._values)


def get_config(profile: str = "v1s", law_profile: str = "mta_like", **overrides) -> Config:
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}; have {sorted(PROFILES)}")
    if law_profile not in LAW_PROFILES:
        raise ValueError(f"unknown law profile {law_profile!r}; have {sorted(LAW_PROFILES)}")
    values = {k: p.value for k, p in BASE.items()}
    values.update({k: p.value for k, p in LAW_PROFILES[law_profile].items()})
    for k, v in PROFILES[profile].items():
        if k not in values:
            raise KeyError(f"profile {profile} sets unknown key {k}")
        values[k] = v
    for k, v in overrides.items():
        if k not in values:
            raise KeyError(f"override of unknown key {k}")
        values[k] = v
    return Config(values, profile, law_profile)


def all_keys() -> set[str]:
    keys = set(BASE)
    for lp in LAW_PROFILES.values():
        keys |= set(lp)
    return keys
