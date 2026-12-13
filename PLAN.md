# PLAN.md — Execution plan

**Project:** long-term coherence of multi-agent LLM systems in an Indian setting.
**Scenario:** an Indian **residential property-management firm** (one of the Karobaar
environments).
**Status (2026-11-26):** v1 code is in the repo (`pm_env/`, `docs/V1_CODE_GUIDE.md`), not yet
reviewed by the team; the external-agent harness is in `agy_harness/`. Everything below except PM1 is a **[proposal]** or **[open]** until the team decides;
the code implements the proposals so they can be tested, it does not lock them.

**What this file is.** The authority on what has been decided. `LOG.md` holds the history
and the reasons; `PROGRESS.md` holds the current state.

**Tags.**
- **[locked]** — the team decided it.
- **[proposal]** — a working proposal, not yet confirmed by the team.
- **[open]** — needs a team decision or a source.
- **[S]** / **[M]** — fact from a search snippet / from memory, not yet read in full.

**Sources.** `docs/IDEA_PROPERTY_MANAGEMENT.md`: the first idea (11 Nov 2026).
`docs/Property_Management_RL_Environment_Plan (1).pdf`: the v1 spec for review (21 Nov 2026).
`docs/IMPLEMENTATION_PLAN.md`: the detailed build plan (25 Nov 2026). It is a **[proposal]**
throughout; §24 lists the open questions O-1…O-14 with recommendations.

---

## 1. Decisions

| # | Decision | Status |
|---|---|---|
| PM1 | The scenario is a residential property-management firm in an Indian city, for the Karobaar suite (11 Nov 2026). | **[locked]** |

## 2. The proposal (from `docs/IDEA_PROPERTY_MANAGEMENT.md`)

- [proposal] A portfolio of 40–100 flats, not one flat, so that there are many decisions
  a day (the suite's idea list rated property management "Medium: few decisions per day").
- [proposal] Seats: manager, leasing agent, maintenance supervisor, accountant. Owners,
  tenants and vendors are voiced by an environment model; the engine decides payments,
  defaults, breakdowns and vacancy (KiranaBench's pattern, `../1_kirana-bench/`).
- [proposal] Build in stages: v1 rent and tenancy; v2 maintenance; v3 owners and the
  market.
- [proposal] Score: owners' net income, occupancy, money lost to defaults, deposit
  disputes, owners retained, the firm's profit; baseline: a scripted reference manager.
- [proposal] It must pass the five-question test: the model runs the business; its
  decisions have consequences; the run is long; a simulator knows the true outcome (no
  LLM judge); the business is Indian in how it works.

## 3. Open questions

1. [open] Novelty scan: LLM agents in real estate and property management; rental-market
   simulators; tenant-default models.
2. [open] Which city and state (which tenancy law applies: the Model Tenancy Act 2021 as
   adopted, or an older Rent Control Act)?
3. [open] Portfolio size, horizon (one 11-month cycle or longer) and the unit of a
   decision (an event, a day)?
4. [open] Engine models: tenant reliability and default, vacancy and seasonal demand,
   ageing of fittings and repair costs (which published models and data)?
5. [open] Overlap with the municipal corporation (property tax, civic complaints) and the
   staffing agency (maintenance staff): keep separate, or link later?
6. [open] Plug into the shared core (`../0_rl-training-core/`, `bizgym`) for RL training?
7. [open] Decide the questions in `docs/IMPLEMENTATION_PLAN.md` §24 (O-1…O-14), including
   these proposals: holdover and eviction in v1 (without them screening costs almost
   nothing, §2.1); keyed RNG; double-entry ledger; overhead; twin probes; one-shot requests;
   v1-S (20 flats) and v1-L (60 flats).
8. [proposal] Benchmark horizon 365 days; tenant mix 60/25/15; defaulters stop after 1–2 months
   (applied 2026-11-25 evening, LOG). Still [open]: calibration of tenant default. Screening is a
   weak lever on S at these settings; screening and collection attacks are judged on the skill
   they skip (`SKILL_CHECKS`). Options are in `PROGRESS.md`.
9. [proposal] Calibration changes already made in code, each forced by a failed check (LOG
   2026-11-25): overhead Rs 22,000/month (v1-S); arrival price slope 8; eviction 90–180 days;
   end liabilities include tenant risk by hidden type; exact inspection; opening owner balances.
   Owner self-use requests weighted 0.06 against 1.0 for each other lawful kind (was about one per
   flat-year, an implausible turnover). The owner takes over a departed tenant's unsettled deposit
   on withdrawal (bug fix).
