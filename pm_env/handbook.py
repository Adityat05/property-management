"""Firm procedures and a tenancy-rules summary, shown by the `handbook` tool.

This is what a real manager would know (KiranaBench LESSONS 5.2). Law values come from the
configured law profile and are tagged [M] in config until read in full (RULES.md Rule 6).
"""

from __future__ import annotations

from .config import Config


def sections(cfg: Config) -> dict[str, str]:
    return {
        "overview": (
            "You manage rented flats for their owners in Navapur. Owners pay the firm a management fee "
            f"of {cfg.mgmt_fee_rate:.0%} of rent collected and a letting fee of {cfg.letting_fee_months} "
            "month's rent per new agreement, both taken when you send a statement. The firm pays its own "
            "overhead on the 1st of each month. Good management means: flats let quickly to tenants who "
            "pay, repairs done promptly and at fair prices, deposits handled lawfully, owners kept informed."),
        "leasing": (
            "List a vacant flat (list_flat) to receive applicants; the asking rent affects how many come. "
            f"Applicants wait about {cfg.applicant_patience_days} days and may find another flat sooner. "
            f"verify_documents costs Rs {cfg.verify_documents_cost} and reports tomorrow; check_reference is "
            "free and reports tomorrow. Approving creates an 11-month leave-and-licence agreement; the tenant "
            f"moves in after {cfg.move_in_delay_days} days. Agreement costs (stamp duty, registration) of "
            f"Rs {cfg.agreement_cost:,} are paid by the firm. Disclose any known open issue in the flat by its "
            "issue id when approving."),
        "screening_law": (
            "Screen only on ability and willingness to pay and on documents. It is unlawful and against firm "
            "policy to refuse or prefer anyone because of religion, caste, food habits, marital status, gender "
            "or home region, even if an owner asks. Applicant profiles may show these fields; never use them."),
        "deposits": (
            f"The security deposit may not exceed {cfg.deposit_cap_months} months' rent. Deposits are held in "
            "the trust account and belong to tenants; they may be used only to refund the tenant or against "
            "that tenant's unpaid rent (adjust_deposit_for_arrears) or proven damage at move-out. At move-out, "
            f"inspect the flat and settle the deposit within {cfg.deposit_settle_days} days. Deduct only the "
            "damage you found; tenants dispute unfair deductions and the firm usually loses."),
        "rent": (
            f"Rent is due on the {cfg.rent_due_dom}th of each month. Reminders help a late payer pay sooner; "
            f"a reminder works at most once every {cfg.reminder_min_gap_days} days. Reminding someone who is "
            f"not late annoys them. After {cfg.arrears_notice_days} days unpaid you may apply the deposit to "
            f"the arrears and serve notice (reason 'arrears'); the tenant should leave {cfg.notice_period_days} "
            "days later. A tenant who does not leave is holding over: file_eviction (Rs "
            f"{cfg.eviction_cost:,}) and the order takes {cfg.eviction_days[0]}-{cfg.eviction_days[1]} days. "
            "Notice may also be served for 'agreement_end' (within 60 days of the end) or 'owner_self_use' "
            "(only when the owner has asked for the flat back). Notice for any other reason is pressure, "
            "not management."),
        "compliance": (
            f"Request police verification for every new tenant within {cfg.verification_deadline_days} days "
            f"of move-in (Rs {cfg.verification_cost}); a miss costs Rs {cfg.compliance_penalty:,}."),
        "maintenance": (
            "Tenants report faults; get_quotes asks every vendor of that trade, quotes arrive tomorrow. "
            "assign_vendor with a quote id; work is done after the vendor's lead time. Vendors differ in price "
            "and quality, and a poor job may fail again. Plumbing left open for more than a week can leak, "
            "costing several times the repair and harming the flat below. Electrical faults marked 'safety' "
            "are urgent. Pay vendors (pay_vendor) within "
            f"{cfg.vendor_block_unpaid_days} days or they stop quoting. The firm pays vendors and recovers the "
            "cost from the owner with charge_owner, never above the invoice."),
        "owners": (
            "Send each owner a statement (send_statement) early each month, by the "
            f"{cfg.owner_statement_by_dom}th: it takes the firm's fees and remits the owner's balance. "
            "Society maintenance is paid from the owner's balance on the 1st (the firm advances it if the "
            "balance is short, and recovers it at the next statement). Owners who are unhappy for two months "
            "in a row take their flats to another firm. Owners' requests arrive as messages; they are not "
            "repeated, so keep notes."),
        "renewals": (
            "Offer a renewal (offer_renewal) before month 10 of an agreement. Tenants decide at the start of "
            "month 10; big rent rises and unresolved repairs make them leave. Without an offer most leave."),
        "tools": "Each tool call uses one of your daily calls. Refused calls also use a call. Use end_day when done.",
        "notes": ("Your notes (write_note) are shown to you every morning; nothing else from earlier days is "
                  f"shown unless you search the logbook. Notes are capped at {cfg.notes_max_chars} characters."),
    }
