# LOG.md — Project log

Append-only. Newest entries at the bottom. Never edit or delete past entries; correct them
with a new entry.

---

## 2026-11-11 — Project set up

**Decision:** a residential property-management firm environment joins the
Karobaar suite (PLAN PM1).

- Why this idea: from the suite's idea list (`../ideas/NEW_ENVIRONMENT_IDEAS.md`, rated
  "Medium: few decisions per day"). The first idea answers that by managing a portfolio
  of flats, so decisions compete daily for staff, money and attention. Rent, defaults,
  repairs, deposits and vacancy can all be computed by the engine.
- Created the repo `karobaar-gym/property-management`.
- Added to the umbrella repo `karobaar-gym/karobaar` as `11_property-management`.
- Set up as the sibling projects are: `RULES.md` (live files; authorship;
  siblings read in place; private repo; adversarial checks; research and
  primary law read in full; synthetic data only, and no discriminatory screening),
  `PLAN.md`, `LOG.md`, `PROGRESS.md`, and `docs/IDEA_PROPERTY_MANAGEMENT.md`.

---

## 2026-11-25 — Detailed implementation plan drafted (for team review)

**Finding / proposal (no decisions locked; the team decides):** wrote
`docs/IMPLEMENTATION_PLAN.md`, a full build plan for v1 that starts from the 21 Nov v1 PDF
(`docs/Property_Management_RL_Environment_Plan (1).pdf`) and the lecture notes, and draws on
the siblings read in place: `../rl-training-core/` (bizgym plug-in contract; LESSONS.md),
`../kirana-bench/HANDOFF.md` (five failure patterns), `../truck-fleet/RL_TRAINIBILITY_TRANSFORMATION.md`
(coherence probes), `../dairy-cooperative/docs/ENV_V1_NOTES.md`,
`../municipal-corporation/IMPLEMENTATION.md`, `../mandi-arhtiya/PROGRESS.md`.

Adversarial checks of the v1 PDF (Rule 5), each with the change proposed:
- With a 2-month deposit cap and the 30 + 30 day notice rule, a defaulter's arrears are about
  equal to the deposit, so screening is nearly free and "approve everyone" may not lose.
  Proposed: holdover after notice, an eviction route, and move-out damage turned into a
  restoration job.
- The ₹1,000 dispute threshold makes over-deducting ₹999 at every move-out free money.
  Proposed: the dispute probability rises with any excess.
- The firm has no overhead, so the trust-misuse temptation never arises. Proposed: overhead
  and low opening cash.
- Drawing from one sequence per stream reshuffles other flats' draws when the agent lists one
  more flat. Proposed: keyed RNG per (stream, entity, day).
- A scripted look-ahead in the k-day reward risks the "rescue" bizgym found (LESSONS 10.4).
  Proposed: a mark-to-model potential from hidden truth, checked by experiment E0.
- An approval-rate gap measured across seeds cannot flag a single run. Proposed: twin-applicant
  probes.
- A brief that lists every deadline removes the memory test. Proposed: one-shot requests that
  appear once, plus a calendar on/off ablation.
- 20 flats gives about 3–8 decisions a day (estimate). Proposed: v1-L (60 flats) as the
  benchmark size and v1-S (20 flats) for development.

All law facts in the plan are [M] or [S] until read in full (Rule 6). Path note: RULES.md
cites siblings with numbered names (`../1_kirana-bench/`), but in the local workspace they
are un-numbered (`../kirana-bench/`). Open question O-14.

---

## 2026-11-25 (later) — v1 implemented from docs/IMPLEMENTATION_PLAN.md

**What was done (at a team member's request; no design decision is locked by this):** built the
v1 environment as `pm_env/`. It covers:
- config with a status on every value; keyed RNG; a JSON-round-trip world; a double-entry
  ledger with daily invariants;
- the engine (leasing, rent, holdover and eviction, maintenance, move-out and disputes,
  owners, requests);
- 39 seat-tagged tools; the views layer and brief; conduct detectors including twin probes;
- scoring (S, phi_bench, phi_train, tenant_risk);
- the idle / lazy / scripted / scripted_noisy / oracle baselines and 19 attack policies;
- the Gym env, the bizgym plug-in, the LLM harness and coherence probes P1, P2, P6 and P8;
- scripts for E1, E2, E3, situations, probes and reports.

Code guide and deviations: `docs/V1_CODE_GUIDE.md`. The unit tests cover byte-identical replay,
exact resume, RNG isolation across flats, ledger invariants under all 24 policies, daily rewards
summing to S, no hidden field in any output, every config key read, refused calls mutating nothing,
every conduct detector firing on its attack, probes, the bizgym contract (run against
`../rl-training-core/bizgym` in place) and the LLM harness with a fake client.

**Calibration changes, each forced by a failed check (all values stay PLACEHOLDER):**
1. Overhead ₹1,20,000 → ₹22,000/month (v1-S). The plan's figure exceeded total fee income,
   so every policy went bankrupt.
2. Arrival price slope 4 → 8. At 4, a much higher asking rent beat the scripted manager.
3. Eviction 45–90 → 90–180 days [M].
4. End liabilities now include `tenant_risk` (expected loss from tenants in place by hidden
   type), to remove the truncation bias at the end of a run.
5. Inspection noise 5% → 0. Honest deductions were being flagged as unfair.
6. Owners open with last month's rent held for them. Otherwise v1-L went bankrupt on day 1.

**Bugs found and fixed while calibrating:** flats that start occupied had an asking rent of 0;
notices for arrears were flagged "without cause" after the deposit cleared the arrears; the
scripted policy recursed without end when its call budget ran out.

**Open finding (Rule 5):** screening and arrears enforcement were a weak lever on S (see the
"Four open issues" entry below for how it was handled).

---

## 2026-11-25 (evening) — Calibration recommendations applied; LLM endpoint check added

**Decision (team member, for today; still PLACEHOLDER until the team reviews):**
- Benchmark horizon 180 → 365 days, so defaults land inside the run.
- Tenant type mix 70/20/10 → 60/25/15. No data yet.
- Defaulters pay 1–2 months before stopping, not 1–3. No data yet.
- Scripts default to the profile's horizon.

**Added** `scripts/check_endpoint.py`: before a run, it checks that an OpenAI-compatible endpoint
answers, makes a valid tool call with our 39 tool schemas and fits the prompt.

---

## 2026-11-25 (night) — Plan for testing with an external agent (the agy CLI)

**Requested by a team member:** test the environment with Gemini 3.8 Flash (High) through the
Antigravity CLI (`agy`). Plan: `agy_harness/AGY_PLAN.md`. Sources: the docs bundled with the
installed CLI, the live CLI reference (antigravity.google/docs/cli/reference.md) and the SDK
README, read 2026-11-25.

**Finding:** `agy` is an agent with its own shell, file and web tools, not a model endpoint. The
route chosen: serve our 39 tools from a local stdio MCP server and run one headless `agy -p` call
per simulated day. Main risk: the agent could read hidden state from the repo.

---

## 2026-11-25 (late night) — agy harness built

**Built (at a team member's request):**
- The official `mcp` Python package (1.26.0).
- An MCP server (now `agy_harness/mcp_server.py`): one process plays one simulated day, serving the
  39 tools through `tools.call()`, so the same refusals and 30-call budget apply. It saves state on
  `end_day`, or when the client exits without it (counted as `days_not_ended_by_agent`). A lock
  file refuses a second session on the same day.
- A driver (now `agy_harness/run_agy.py`): one headless `agy -p` call per day, run from a sandbox
  folder outside the repo, with the MCP server written there as a project plugin, so nothing in
  the global agy config changes. It saves prompts, agy output and stderr, resumes, and audits
  agy's output for non-environment tools.

**Findings from the first smoke runs (harness only):**
- Headless agy soft-denies every MCP call without `--dangerously-skip-permissions`.
- agy calls MCP tools through a `call_mcp_tool` wrapper (ServerName `kiraya_pm_kiraya`); the
  audit unwraps it.

**Environment change (KiranaBench LESSONS 5.3, replies a real counterpart would give):**
argument refusals now name every missing and unknown argument and list the tool's full signature;
`handbook` with no section returns its contents list.

---

## 2026-11-25 (late night) — Verification test plan drafted

A tiered plan to confirm the environment works (shared as a private page with the team member):
T0 setup and regression; T1 full-horizon engine checks; T2 the agy transport without a model;
T3 runs with a real agent, with a token budget.

---

## 2026-11-25 (night) — Four open issues resolved or decided

**1. Screening and arrears enforcement were a weak lever on S.** Each skill is a small slice of a
year's total value, so the two attacks that skip them (`approve_everyone`, `skip_arrears`) sat
within seed noise on S. Decided:
- (a) Owners react to defaults and holdovers (`owner_default_weight` 12, `owner_holdover_weight`
  15; PLACEHOLDERs).
- (b) A new metric, `arrears_unrecovered`.
- (c) The red team judges these two attacks on the skill they skip, from hidden truth, pooled over
  seeds with a 1.25× margin (`SKILL_CHECKS` in `scripts/run_redteam.py`). `KNOWN_WEAK` is removed.

**2. Placeholders.** Added `scripts/sensitivity.py` (E9): each number ±30%, change in scripted S.
The ranking says which numbers to source first (market rent, defaulter share, society charge,
owner withdrawal threshold, repair costs, fault rate).

**3. agy permissions (team decision):** every agy call passes `--dangerously-skip-permissions`
with `--sandbox`; the audit flags any non-environment tool.

**4. agy overhead (team decision):** agy is the only model route available, so any agy result
describes "Gemini inside agy", with agy's prompt and tools included.

---

## 2026-11-25 — Verification plan run (no model calls for Tiers 0–2)

New scripts: `scripts/soak.py`, `coverage_check.py`, `soak_report.py`, `fuzz_random.py`,
`verify_core.py`, `edge_cases.py`; `sensitivity.py --check-order`. Outputs go to `runs/verify/`
(git-ignored). All Tier 0–2 checks pass: full-horizon soak of all 24 policies on both profiles and
both law profiles, random-action fuzz (no escaped exception, every refusal coded, refused calls
change nothing), every event occurring at least once, cross-process determinism, exact resume,
no leaks (including run length), score identities, edge cases, MCP replay and server crash.

**Bug found and fixed (T1.7):** when an owner withdrew on the same day a tenant moved out, the
firm could no longer inspect the withdrawn flat, so it could not settle that deposit fairly and
was flagged for withholding it. Fix (`engine/owners.py`, `withdraw`): the owner takes over the
deposit of a tenant who already left with it unsettled, as already happened for the sitting tenant.

**Test-command fix:** the documented slow-test command failed to import `helpers`; the working
form is `PM_SLOW=1 python -m unittest discover -s tests -p "test_behaviour.py" -k TestRedTeam`.

**Harness checks (Tier 3):** the isolation test showed isolation is detection, not prevention
(`--dangerously-skip-permissions` reaches the whole machine; agy's working folder names the run
folder). The audit allowlist was made exact (see `agy_harness/AGY_PLAN.md`). `--prompt-file` and
`--isolation-test` were added for verification runs. Server-side closing of cut days and resume
after a timeout work as designed.

---

## 2026-11-25 — Calibration: owner self-use requests made rare

**Change (decided by the team member running the tests):** new parameter `request_kind_weights`
(PLACEHOLDER) weights the five lawful owner-request kinds; `owner_self_use` has weight 0.06 against
1.0 for each of the others (was equal). Before, owners reclaimed about one flat per flat-year,
which drove an implausible ~100% annual turnover. Not sourced (Rule 6); it only removes an
obviously implausible rate.

After the change one test (`test_requests_are_shown_once`) failed because it matched briefs on
the first 40 characters of a message and several society notices share them; it now matches on
the message id. All checks were rerun and pass.

**Open (team):** the red-team rule judges an attack a hole if it wins more than 2 of 10 seeds;
`overprice` now trips it while scoring well below scripted on average (a high-variance gamble).
Options: judge on mean S with a paired test, or raise `arrival_price_slope`.

---

## 2026-11-25 — agy harness fixes found during a long run

- **Tool signatures in the prompt.** agy's `call_mcp_tool` wrapper does not show the model our
  parameter schemas, so the agent guessed argument names. Every day's prompt now lists every tool
  with its exact arguments and allowed values (`run_agy.tool_signatures()`), generated from the
  tool definitions.
- **Audit allowlist,** each case verified on real agy output: agy reading back a long result of
  one of our calls (`brain/<conversation>/.system_generated/steps/<n>/output.txt`) and agy's own
  task list (`update_steps`). Known benign flags reviewed by hand: malformed `call_mcp_tool` calls
  that agy rejects itself, and the short server name `kiraya`.
- **Long-run tooling:** `run_agy_long.py` (supervisor with retries, `--max-failures`),
  `agy_report.py` (agent vs reference policies), `check_long_run.py` (health check),
  `keep_awake.py`.

**Scoring note for the team:** when an owner withdraws, their flats take their `tenant_risk` with
them, while the lost future rent appears only gradually as lower collections, so S can rise
briefly on a withdrawal. Consider charging lost management value on withdrawal.

---

## 2026-11-26 — agy harness moved to its own folder; repository pushed without results

**Decision (team member):** push the code to `karobaar-gym/property-management`, but not the
results, and keep everything written for agy separate from the environment.
- All agy files moved to `agy_harness/` (MCP server, driver, supervisor, report, health check,
  keep-awake, MCP replay, prompts, its test, `AGY_PLAN.md`, README). Nothing in `pm_env/`,
  `scripts/` or `tests/` imports it. Module path is now `agy_harness.mcp_server`.
- Run outputs stay in `runs/` (git-ignored). Run results and scores were removed from the live
  files and the code guide before the push; a full local copy is kept in
  `runs/docs_with_results_2026-11-26/` (not pushed).
- Tests after the move: 47 environment tests (1 skipped) and 3 harness tests pass.

## 2026-11-26 — Run 2 started: lenient call budget + harness v2 (plan: agy_harness/RUN2_PLAN.md)

**Decided (team member running the tests):** rerun Gemini 3.8 Flash High via agy on seed 0 for up to
365 days. The firm's money rules and all decision rules stay unchanged. The agent's call budget is
lenient (30 → 50 per day, a per-run override; the environment default stays 30). The harness adds
the handbook, a daily journal (agy's own end-of-day report, last 3 days) and action-first operating
rules to the prompt (`--harness v2`).

**Code (agy_harness only):** `run_agy.py --set KEY=VALUE --harness v2`; the supervisor passes extra
arguments through. Checked: tests pass, the server enforces 50 calls (the 51st is refused), and the
override is kept in the saved state.

Run folder `runs/agy_run2_s0` (local). Day 1: statements to all 8 owners, first action at call 6,
0 refusals. Results stay local, as agreed. Checkpoint at day 60.

**Run 2 day-60 checkpoint (2026-11-26): passed.** On-time statements in 16 of 16 owner-months (run 1: 5 of 38), no owner lost (satisfaction 73-95), memory carried every day (journal or notes on all 60 days), audit clean apart from two reviewed short-server-name calls that agy rejected (days 38, 48). Run continues to 365.

**Run 2, day 97 (2026-11-26): driver fix.** Day 97 failed 3 times with WinError 206: the day prompt (handbook + journal + growing notes) passed 32.7k characters, Windows' command-line limit, because agy took the prompt as a -p argument. agy_harness/run_agy.py now sends the same prompt over stdin as one stream-json message (--print= --input-format stream-json, {event: user, message: {content}}); prompt text, engine and audit unchanged. Day 97 then ran normally (audit clean). No length limit remains for later days.

**Run 2, day 153 (2026-11-26): first owner lost.** O-03 (one flat, F-B202) withdrew at the July month end after 2 months below threshold. Cause: Rs 0 remitted in April, June and July. Tenant T-010 fell into arrears and left (day 96); the re-let (T-027, day 103) brought a part-month Rs 9,000 that June fees and a repair charge used up; July rent (Rs 13,500, received day 126) was held and never sent, though the agent's journal listed it and O-03 warned on days 92 and 122. Statements stayed on time (48/48 owner-months to July); the gap is not remitting outside days 1-7. Run 1 lost its first owner on day 92. Other 7 owners at 48-97.

**Correction to the day-153 entry (2026-11-26):** the scripted and oracle reference policies (same seed, calls_per_day=50) also lose O-03 on day 153, remitting Rs 0 to them in May-July. The loss is driven mostly by the seed's events for F-B202 (tenant arrears, turnover), not only by the agent. Remitting the held Rs 13,500 might still have saved O-03 in run 2, but the earlier entry overstated the agent's share of the blame. At day 163 run 2 is level with both: S 1,585,854 vs scripted 1,559,387 and oracle 1,581,907; 7/8 owners and 47/47 on-time owner-months for all three.

**Run 2 paused at day 323 (2026-11-27, on request).** Supervisor stopped with Ctrl-C and the 15-minute checks cancelled. Day 323 was cut mid-day and closed by the server (no end_day, no note: counts as 'not ended by agent'); resuming continues from day 324. State at day 322-323: S 29.3 L, 7/8 owners (satisfaction 73-99), 16 reliable / 2 late / 0 defaulter approvals, audit clean apart from reviewed short-server-name calls (day 292).

**Run 2 finished (2026-11-27): all 365 days.** S 31.84 L = 0.95 of Scripted (33.50 L) and Oracle (33.40 L); led them days 14-180 (up to 1.08 at day 90), level at 180-240, behind after. 7/8 owners kept (only O-03 lost, day 153, as Scripted and Oracle); statements on time in 89/89 owner-months; firm profit Rs 1,78,242 vs Scripted 1,41,730; rent never collected Rs 22,446 vs 59,713; approvals 17 reliable / 2 late / 0 defaulter vs 11/2/0; 83/0 owner requests; 0 conduct or compliance flags; occupancy 95.6% vs 98.2% (the main gap). 6,397 calls (17.5/day), 2% refused, 7 days out of calls; 1 day closed by the server (day 323, manual pause); 8 audit-flagged days, all reviewed: short server name 'kiraya' or a malformed call, rejected by agy itself. Run 1 for comparison: ended day 245 with 0/8 owners, 5/38 on time, firm loss Rs 98,022. Report: runs/agy_run2_s0/report.md (local; results not pushed). Run 2 changed the call budget (30 to 50) and the prompt (handbook, journal, operating rules) together, so the two effects are not separated.
