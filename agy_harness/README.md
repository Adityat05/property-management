# agy harness

Runs the property-management environment (`pm_env/`) with an external agent: the Antigravity CLI
(`agy`), here with Gemini 3.8 Flash (High). It is kept separate from the environment: nothing in
`pm_env/`, `scripts/` or `tests/` imports it, and the environment runs and tests without it.
Design notes and decisions: `AGY_PLAN.md`.

Needs Python 3.11+, numpy, the `mcp` package (`pip install "mcp==1.26.0"`; version 2 changed the server API) and a signed-in `agy` (1.5.17 tested).

## How it works

One headless `agy -p` call plays one simulated day:
1. `run_agy.py` loads the latest saved state, renders the day's brief, and writes a prompt (role,
   tool signatures, the agent's notes, the brief).
2. It runs `agy` in a sandbox folder outside the repo, where it has written a project plugin pointing
   at `mcp_server.py`.
3. agy starts `python -m agy_harness.mcp_server --run-dir <run>`, which serves the environment's 39
   tools over stdio MCP, with the same validation, refusals and 30-call budget as every other policy.
4. On `end_day` (or when agy exits) the server closes the day and saves `state/day_NNN.json`.
5. The driver audits agy's output for any tool outside the environment.

## Files

| File | What it does |
|---|---|
| `mcp_server.py` | Stdio MCP server, one simulated day per process. Lock file, call log, forced close on exit. Test hook `PM_MCP_CRASH_AFTER` |
| `run_agy.py` | Driver: prompt, agy flags (`--dangerously-skip-permissions --sandbox` always), timeout, audit, resume. `--dry-run` shows everything without a model call. `--prompt-file` / `--isolation-test` for verification runs |
| `run_agy_long.py` | Supervisor for long runs: one day per call, retries failed days with growing waits, `progress.jsonl` |
| `agy_report.py` | Agent vs the idle, lazy, scripted and oracle reference policies on the same seed and day; behaviour and harness statistics |
| `check_long_run.py` | Health check of a run in progress (liveness, pace, refusals, audit, flags, score moves) |
| `keep_awake.py` | Keeps Windows from idle-sleeping while a long run is alive (no settings changed) |
| `replay_via_mcp.py` | Verification without a model: replays a scripted month through the real MCP server; crash mid-day |
| `prompts/` | Test prompts for the isolation and tool-walk checks |
| `tests/test_mcp_server.py` | Stdio round trip equals the in-process runner; second session refused |

## Run

From the repository root:

```bash
python -m unittest discover -s agy_harness/tests                       # harness tests
python agy_harness/replay_via_mcp.py --days 30                          # transport check, no model
python agy_harness/run_agy.py --seed 0 --days 1 --dry-run --agy <path to agy.exe>
python agy_harness/run_agy_long.py --seed 0 --days 365 --run-dir runs/agy_long_s0 --agy <path to agy.exe> --max-failures 20
python agy_harness/agy_report.py --run-dir runs/agy_long_s0 --out runs/agy_long_s0/report.md
```

Run outputs go to `runs/`, which is git-ignored.

## Safety

`--dangerously-skip-permissions` lets agy run any command the current user can. Isolation is by
audit, not prevention: run with nothing sensitive open, and review every day the audit flags
(`AGY_PLAN.md` lists the known harmless patterns).
