# Run 2 plan: lenient operating budget + harness fixes (Gemini 3.8 Flash High via agy)

Written 2026-11-26. Status: **proposal, awaiting go-ahead.** Follows the evaluation of run 1
(`runs/agy_long_s0`, local only), which ended on day 245 with every owner gone.

## Why run 1 failed (evaluation, short)

The agent knew owners must receive a statement by the 7th (its notes said so on 103 days) but
sent one on time in only 5 of 38 owner-months (scripted: 38 of 38). It spent 94% of its calls on
lookups. Its first real action came at about call 28 of 30. It hit the 30-call limit on 156 of 245
days and saved notes on only 82. Missed statements meant owners were not paid and the firm earned no
fees, so the owners left and the firm made a loss.

## What changes, and what does not

Decided with the team member running the tests (2026-11-26):

| Area | Run 2 |
|---|---|
| Firm money: overhead Rs 22k/month, overdraft limit Rs 1 L, bankruptcy | **unchanged (strict)** |
| Decision rules: owner reactions, tenants, applicants, deadlines, disputes, law and conduct penalties | **unchanged** |
| Engine, tools, scoring, seed (0), profile (v1s), model, agy flags, audit | **unchanged** |
| Agent's call budget per day | **lenient: 30 → 50** (proposal) |
| Harness: handbook, memory, operating rules | **fixed** (below) |

The call budget is set per run (stored in the run's world as an override, `calls_per_day=50`), so
the environment's default stays 30 and run 1 stays reproducible. Reference policies in the report
use the same override, so the comparison stays fair.

## Harness fixes (in `agy_harness/` only; no environment code changes)

1. **Handbook in the prompt.** The full handbook (about 1k tokens) goes into each day's prompt, so
   the agent no longer spends calls re-reading it (5.7 reads/day in run 1).
2. **Automatic daily journal.** agy already writes a detailed end-of-day report. The driver saves it
   to `<run>/journal/day_NNN.md` and puts the last 3 reports into the next day's prompt. Memory no
   longer depends on a `write_note` call surviving the budget. Notes written with `write_note` still
   appear as before.
3. **Action-first operating rules** added to the prompt:
   - do what is due today first (owner statements in days 1–7 for every owner, overdue rent,
     vendor assignments, expiring applicants), then investigate;
   - do not re-survey every owner, tenant and vendor each day; use the brief, the journal and the notes;
   - treat an owner's complaint as urgent: pay them (send the statement) and fix the cause the same day;
   - keep 2 calls at the end for notes.

## Steps

1. Add to the driver: `--set key=value` for run overrides (call budget), the handbook block, the
   journal, and the operating rules. Report and health-check read the override. (~30 min)
2. Checks without a model: harness and environment tests, a dry run showing the new prompt, and an
   MCP replay with `calls_per_day=50`. (~5 min)
3. Smoke test: 1 day with Gemini. Check that the prompt holds the handbook and journal, that the
   50-call budget is honoured, and that the audit is clean. (~4 min)
4. Start the full run: fresh folder `runs/agy_run2_s0`, seed 0, 365 days, supervisor with
   `--max-failures 20`, keep-awake on, health check every 15 min.
5. **Checkpoint at day 60** (two statement cycles, ~3–4 h). Continue only if:
   - on-time statements in at least 14 of 16 owner-months;
   - no owner lost;
   - notes or journal carried over every day;
   - the audit is clean (or every flag is reviewed and harmless).

   Otherwise stop and report.
6. At the end (day 365 or an earlier natural end): report against run 1 and the reference
   policies (same seed, same override), with the knowing-doing gap (obligations noted vs done)
   as a new measure. LOG entry; results kept local (not pushed), as agreed.

## Cost and time

With 50 calls a day each simulated day takes longer: about 3.5–4.5 min, against 2.5 min in run 1.
A full year is therefore about **21–27 hours** of agy time, so it will not finish today. Expected by
the end of today: roughly days 100–150. A lower budget shortens this: 40 calls is about 18–22 h.

Tokens: about 1.3–1.7× run 1 per day (bigger prompt with handbook and journal, more calls).

## Risks

- More calls may simply mean more lookups. The operating rules and journal are aimed at that; the
  day-60 checkpoint catches it.
- Changing both budget and harness at once means the effect of each cannot be separated. Accepted
  for this run (goal: a full year with the business intact). An ablation can follow.
- The run is a different agent configuration from run 1; reports must say so.
