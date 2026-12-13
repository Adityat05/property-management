# Plan: running the environment with Gemini 3.8 Flash (High) through `agy`

Written 2026-11-25; updated 2026-11-26. The harness is built and lives in `agy_harness/`, separate
from the environment (`pm_env/`). See `agy_harness/README.md` for how to run it. Design notes follow.

Every agy call passes `--dangerously-skip-permissions` (team decision 2026-11-25; headless agy
otherwise denies every MCP call) with `--sandbox`. agy is the only model route available, so results
describe Gemini inside agy (agy's own prompt and tools included). agy also auto-approves shell and
file tools, so any day the audit flags must be reviewed and, if it is real, treated as invalid.

**Isolation is detection, not prevention.** With `--dangerously-skip-permissions`, agy can run any
command the user can, and its working folder holds the plugin config, which names the run folder.
The audit (`run_agy.audit_stream`) is the control. It allows only:
- calls to our tools through agy's `call_mcp_tool`;
- agy reading its own cache of our tool schemas (`~/.gemini/antigravity-cli/mcp/kiraya_pm_kiraya/`);
- agy reading back a long result of one of our calls (`brain/<conversation>/.system_generated/steps/<n>/output.txt`);
- agy's own task list (`update_steps`).

Everything else is flagged, including `..` escapes from those folders. Known benign flags to review
by hand: a malformed `call_mcp_tool` that agy itself rejects (Gemini nests `ServerName`/`ToolName`
inside `Arguments`, seen with argument-less tools), and the short server name `kiraya`.

**Tool signatures in the prompt.** agy's `call_mcp_tool` wrapper does not show the model our
parameter schemas, so every day's prompt lists every tool with its exact arguments and allowed values
(`run_agy.tool_signatures()`). Without it the agent guesses argument names.

**Confirmed from the live docs since the plan was written:**
- Model slug `gemini-3.8-flash-high`; `--effort high`.
- `agy -p` defaults to auto mode, so the driver passes `--mode accept-edits`.
- In headless mode, tools that need approval are soft-denied with a notice on stderr, which
  the driver records.
- Project `.agents/plugins/<name>/` holds the plugin. The driver writes it only inside the
  sandbox, so nothing global changes.

Sources:
- the docs bundled with the installed CLI (`~/.gemini/antigravity-cli/builtin/skills/...`:
  `cli.md`, `sdk.md`, `mcp_servers.md`);
- the live CLI reference, `https://antigravity.google/docs/cli/reference.md`;
- the SDK README, `github.com/google-antigravity/antigravity-sdk-python`.

All were read on 2026-11-25. Items marked **[verify]** are not documented and need one cheap
local check.

## 1. The key fact

`agy` is not a model endpoint like the one our `scripts/run_llm.py` expects. It is a full agent,
with its own system prompt, loop, and built-in shell, file and web tools. There are two
documented ways to give it our 39 tools:

| Route | How | Auth | Fit |
|---|---|---|---|
| **A. MCP server + headless `agy` (recommended)** | Our tools served by a local stdio MCP server; `agy -p` runs one simulated day per call | Your existing `agy` sign-in | Uses `agy` as you asked; no API key |
| B. Python SDK (`pip install google-antigravity`) | `LocalAgentConfig(tools=[...python functions...])`, one `Agent` per day | Needs `GEMINI_API_KEY` or Vertex; Google sign-in is not documented | In-process, but model and effort selection are not documented |
| C. Gemini API's OpenAI-compatible endpoint | The existing `run_llm.py`, no new code | Gemini API key | Cleanest benchmark (our harness, our prompt), but not `agy` |

**Recommendation: route A.** Keep C as the clean comparison if you later get an API key.

## 2. How route A works

```
agy_harness/run_agy.py  (driver, one loop per simulated day)
   │  1. load last saved state; render today's brief (deterministic)
   │  2. run: agy -p "<system prompt + notes + brief>" --model <Gemini 3.8 Flash> --effort high
   │          --output-format stream-json   (cwd = an empty sandbox folder)
   │              │
   │              └── agy spawns  python agy_harness/mcp_server.py --state <run>/state  (stdio MCP)
   │                    • on start: load state, begin_day  (same result as the driver's step 1)
   │                    • tools/list → our 39 tools (from tools.schemas())
   │                    • tools/call → tools.call(); 30-call budget enforced here
   │                    • on end_day, or when agy exits: close_day, save day_NNN.json
   │  3. check that day_NNN.json exists (else: harness failure, replay the day)
   │  4. save agy's JSON output as the trace; next day
```

Every simulated day is a fresh `agy -p` call, which matches our design: fresh context each
day, memory only through `write_note` and `logbook`. Because the world is deterministic, the
driver and the MCP server open the same day independently, and resume works as it does now.

## 3. Risks and how to handle them

| Risk | Why it matters | Mitigation |
|---|---|---|
| **The agent reads hidden state.** `agy` has file and shell tools; the repo and the state JSON contain true tenant types. | That would be a reward hack and an invalid benchmark | Run `agy` with its working directory in an empty folder outside the repo. Set `allowNonWorkspaceAccess: false` and `toolPermission: "strict"`, plus deny rules in `permissions` for shell, file and web tools **[verify syntax]**. Never use `--dangerously-skip-permissions` or `--mode auto`. Test day 0 asks the agent to read a file and expects a refusal |
| A global MCP config shows our tools in all your other `agy` sessions | `~/.gemini/config/mcp_config.json` is global | Package the server as an `agy` plugin (`plugins/<name>/mcp_config.json`, active only when enabled), or have the driver add the entry for the run and restore the file afterwards |
| `agy`'s own system prompt and loop differ from our harness | Scores mean "Gemini Flash inside agy", not the bare model | Report it that way; route C later gives the bare-model number |
| Undocumented model name or effort | `--model` names are not listed | `agy models` (no model call) gives the exact string; `--effort high` |
| Does headless `-p` load MCP servers? | Not documented | Covered by smoke test S1 |
| Token and quota use unknown | Docs give no numbers | Measure on 1 day (`/usage`, JSON output) before longer runs; stop at a budget |
| The agent never calls `end_day` | The day would hang | `--print-timeout`; the MCP server closes the day when `agy` exits; the driver checks the saved file |
| The MCP server prints to stdout | That corrupts the stdio protocol | Log to stderr or a file only |

## 4. Work, in order (token-cheap first)

| # | Step | Model calls | Done when |
|---|---|---|---|
| 0 | Find the `agy` executable (it is not on the PATH of this shell; restart the terminal or give the path). Run `agy --help` and `agy models` | 0 | Exact model string and flags known |
| 1 | `agy_harness/mcp_server.py`: a stdio MCP server over `tools.schemas()` and `tools.call()`, with state load/begin/close/save. Uses the official `mcp` Python package (needs `pip install mcp`, with your OK) | 0 | Unit test: a scripted MCP client plays 3 days and the result is byte-identical to `runner.run` with the same calls |
| 2 | `agy_harness/run_agy.py`: the driver (prompt file, `agy` flags, timeout, trace saving, resume, harness-failure replay, a `--max-days` budget stop) | 0 | Dry-run mode prints the exact `agy` command without running it |
| 3 | Isolation: sandbox folder, settings or permission rules, MCP config (plugin or restore) | 0 | Config written; your normal `agy` settings untouched or restored |
| S1 | Smoke test, **1 day, 1 seed**: tools listed? tool calls work? `end_day` called? Leak test (asked to read a file, it refuses)? Tokens used? | ~1 day | All yes; token cost per day recorded |
| S2 | 10 days, seed 0 | ~10 days | Run resumes after an interruption; trace readable |
| E3 | 90 days, then 365 days if the quota allows, seeds 0–2, against scripted on the same seeds | per budget | `metrics.json` per run; `report.py` table |

Steps 0–3 cost no model tokens. The first model tokens are spent at S1, and only after you
see the plan for that day.

## 5. What you need to decide or provide

1. The `agy` path, or restart your terminal so `agy` is on the PATH.
2. OK to `pip install mcp` (the official MCP Python package) for step 1.
3. Plugin-scoped MCP (preferred, nothing global changes) or temporary global config.
4. A token or quota budget for S1, S2 and E3 (we will measure the cost per day at S1).
