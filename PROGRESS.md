# PROGRESS — dashboard

## Now (26 Nov 2026)

- Repo: github.com/Adityat05/property-management.
- **v1 environment pushed** (code only; run results kept local, LOG 2026-11-26). Code: `pm_env/`,
  `scripts/`, `tests/`. Guide: `docs/V1_CODE_GUIDE.md`. Plan: `docs/IMPLEMENTATION_PLAN.md`.
- **External-agent harness** in its own folder, `agy_harness/` (MCP server and driver for the
  Antigravity CLI; README and `AGY_PLAN.md` there). The environment does not depend on it.
- Tests: `python -m unittest discover -s tests` (47, 1 slow test skipped) and
  `python -m unittest discover -s agy_harness/tests` (3). The verification scripts (soak, fuzz,
  coverage, core checks, edge cases) all pass. The ledger balances every day under all 24 policies,
  replay and resume are exact, and nothing hidden leaks into the agent's view.

## Next

1. Team: confirm the calibration changes (horizon 365, type mix 60/25/15, owner self-use weight
   0.06), the withdrawal deposit fix and the agy audit allowlist (LOG).
2. Team: decide the red-team judging rule (`overprice` trips the win-count rule while scoring well
   below scripted on average): paired mean test vs win count.
3. Team: consider charging lost management value when an owner withdraws (LOG scoring note).
4. The team reviews `docs/IMPLEMENTATION_PLAN.md` §24 (O-1…O-14).
5. Law pass (PM-T02) and novelty scan (PM-T03). All law values in `config.py` are still [M].
6. Agent runs: more seeds, and probes with a model (verification T3.8, not built).

## Open

1. **Screening is a weak lever on S** at these settings; screening and collection attacks are
   judged on the skill they skip (`SKILL_CHECKS`). Options not yet tried:
   - (c) Late payers who cost something (partial payments, months skipped).
   - (d) Compare the `ll_registration_like` law profile (no 2-month deposit cap) as an ablation.
   - Replace the type mix with data if any exists.
2. Overhead and fee levels decide whether the firm is solvent; they need sources (Rule 6).
3. Fictional locality and building names need a real-place collision check (Rule 7).
4. How to cite sibling paths: numbered or un-numbered (O-14).
5. Agent isolation under `--dangerously-skip-permissions` is detection by audit, not prevention.
