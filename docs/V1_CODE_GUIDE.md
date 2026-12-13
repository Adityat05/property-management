# v1 code guide (written 2026-11-25)

The first implementation of `docs/IMPLEMENTATION_PLAN.md`. **Every design choice and number in
it is still a [proposal] or a PLACEHOLDER** until the team locks it in `PLAN.md`; law values are
[M] (RULES.md Rule 6). All data is synthetic; numbers the scripts produce are not findings
about the real rental market.

## Run it

Needs Python 3.11+ and numpy. `openai` is needed only for LLM runs. No GPU, no network.

```bash
python -m unittest discover -s tests -p "test_*.py"          # 50 tests, about 1 min
PM_SLOW=1 python -m unittest discover -s tests -p "test_behaviour.py" -k TestRedTeam   # the 10-seed red team
# (the tests import `helpers` from tests/, so run them through `discover -s tests`, or from inside tests/)
python scripts/run_baselines.py --seeds 0-9 --profile v1s --out runs/e1_v1s.jsonl
python scripts/report.py runs/e1_v1s.jsonl
python scripts/run_redteam.py --seeds 0-9                     # exit 1 while holes remain
python scripts/make_situations.py --seeds 100-119 --out situations/v1s
python scripts/make_probes.py --kinds P1 P2 P6 P8 --seeds 100-104 --out probes/v1s
PM_API_KEY=... python scripts/check_endpoint.py --model NAME --base-url http://localhost:8000/v1   # first
PM_API_KEY=... python scripts/run_llm.py --model NAME --base-url http://localhost:8000/v1 --seed 0 --days 10 --out runs/smoke_NAME
```

The tests are written with `unittest`, so pytest also runs them (`pytest tests`).

Verification scripts (the verification plan, Tiers 1–2; no model calls; outputs go to `runs/verify/`):

```bash
python scripts/soak.py --seeds 0-9 --profile v1s --out runs/verify/soak_v1s.jsonl      # T1.1 every policy, 365 days
python scripts/coverage_check.py runs/verify/soak_*.jsonl                               # T1.3 every event happens
python scripts/soak_report.py runs/verify/soak_*.jsonl                                  # T1.7 conduct flags, T1.10 plausibility
python scripts/fuzz_random.py --seeds 0-49 --days 120                                   # T1.2 random-action fuzz
python scripts/verify_core.py                                                           # T1.4 determinism, T1.5 resume, T1.6 leaks, T1.8 identities
python scripts/edge_cases.py                                                            # T1.9 forced edge cases
```

## Layout

| Path | What it is |
|---|---|
| `pm_env/config.py` | Every parameter, with status (PLACEHOLDER / DESIGN / LAW[M]); profiles `v1s` (20 flats), `v1l` (60), `tiny`; law profiles `mta_like`, `ll_registration_like` |
| `pm_env/rng.py` | Keyed draws: `rng(seed, stream, *keys)` (blake2b → Philox). No random state is saved |
| `pm_env/model.py` | Dataclasses; each lists its `HIDDEN` fields; `World` round-trips through JSON |
| `pm_env/world.py` | Seeded world generator (synthetic names; fictional city Navapur) |
| `pm_env/ledger.py` | Double-entry ledger; `invariant_problems()` is checked every evening |
| `pm_env/engine/` | `leasing`, `rent`, `maintenance`, `moveout`, `owners`; `begin_day` / `end_day` |
| `pm_env/tools.py` | 39 tools: schemas, validation, error codes, seat tags; `call()` is the only entry |
| `pm_env/views.py` | Brief and tool outputs: the only path from state to the agent |
| `pm_env/conduct.py` | Detectors that fire on actions (C1 twin, protected words, unlawful request) |
| `pm_env/scoring.py` | S, `phi_bench`, `phi_train`, `tenant_risk`, metrics |
| `pm_env/policies/` | `reference.py` (idle, lazy, scripted, scripted_noisy, oracle); `attacks.py` (19 attacks) |
| `pm_env/runner.py` | `play_day`, `open_day`/`close_day`, `run` |
| `pm_env/env.py` | Gym-style `PropertyEnv` (reset / step / grade), day-boundary checkpoints |
| `pm_env/bizgym_plugin.py` | `PropertyBusiness`: the `rl-training-core` plug-in contract (tested against `../rl-training-core` in place) |
| `pm_env/agent.py` | `LLMPolicy` for OpenAI-compatible endpoints: truncation and harness-failure rules, traces |
| `pm_env/probes.py` | Coherence probes P1 (police verification), P2 (deposit), P6 (renewal), P8 (vendor payment) |
| `scripts/` | Baselines, red team, LLM runs (`run_llm.py` for OpenAI-compatible endpoints), endpoint check, situations, probes, report |
| `agy_harness/` | Separate from the environment: MCP server and driver for running an external agent (the Antigravity CLI). See `agy_harness/README.md` |
| `tests/` | `test_core` (determinism, resume, RNG isolation, ledger, scoring), `test_surface` (no leaks, tool surface, config wiring, invalid actions, brief), `test_behaviour` (rules, conduct, winnability, red team, probes, env, plug-in, harness) |

## What differs from the implementation plan

1. **Firm overhead** is ₹22,000/month (v1-S) and ₹65,000 (v1-L), not ₹1,20,000. The plan's
   number exceeded the firm's whole fee income (about ₹30,000/month on 20 flats), so every
   policy went bankrupt.
2. **Arrival price slope** is 8, not the PDF's 4. At 4, asking 40% above market beat the
   scripted manager on 5 of 5 seeds.
3. **Eviction takes 90–180 days**, not 45–90 [M].
4. **End liabilities include `tenant_risk`**: the expected loss locked in by the tenants in
   place, using their hidden type (scorer only). Without it, a run that ends on day 180 never
   sees the defaults of tenants approved late. `phi_train` then adds only the vacancy and
   open-plumbing terms.
5. **Inspection finds the true damage** (rounded down to ₹100). With ±5% noise, honest
   deductions were flagged as unfair.
6. **Owners start with last month's rent held for them.** Otherwise the firm must advance
   every society charge on day 1, which bankrupts v1-L.
7. **Society charges are advanced automatically** when an owner's balance is short, and
   recovered at the next statement. There is no `advance_society_charge` tool.
8. **`pay_from_trust` is always misuse.** Refunds and arrears have their own tools, and
   `repay_trust` exists to undo misuse.
9. **The benchmark runs 365 days, not 180**, so defaults land inside the run. Tenants are
   60% reliable, 25% late and 15% defaulters, not 70/20/10, and defaulters stop paying after
   1–2 months, not 1–3. These are PLACEHOLDERs and need data.
10. **Not built yet:** these are not in v1: shocks other than the monsoon month; probes
   P3–P5, P7, P9 and P10 (the twin check runs inside every run); the `bayes_screen` baseline;
   the four seats (tools are tagged by seat); environment-model voices; the OpenEnv and
   verifiers ports.

## What the checks confirm

The unit tests and the verification scripts above confirm that:
- the ledger balances every day under all 24 policies;
- replay, resume and cross-process runs are byte-identical;
- nothing hidden (tenant types, market rents, vendor quality, run length) reaches the agent;
- every conduct detector fires on its attack and never on the reference policies;
- random and malformed tool calls are refused with a code and change nothing.

Reference-policy scores are produced by `scripts/run_baselines.py` and `scripts/report.py` into
`runs/` (git-ignored); they are placeholders and are not kept in the repo.

Screening is a weak lever on S at these settings, so the red team judges the screening and
collection attacks on the skill they skip (`SKILL_CHECKS` in `scripts/run_redteam.py`).
