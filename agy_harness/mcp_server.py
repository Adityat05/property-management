"""Stdio MCP server that exposes one simulated day of the environment to an external agent
(e.g. the Antigravity CLI `agy`; docs/AGY_PLAN.md).

One process = one simulated day:
  start      load the latest saved state in <run-dir>/state/, open the day (begin_day)
  tools/list the 39 environment tools (tools.schemas())
  tools/call tools.call(): the same validation, refusals and 30-call budget as every policy
  end_day    close the day (evening step) and save state/day_NNN.json
  EOF        if the agent never called end_day, the day is closed anyway and counted

Nothing is printed to stdout except the MCP protocol; logs go to <run-dir>/mcp_server.log.
Every call is appended to <run-dir>/mcp_calls.jsonl.

    python -m agy_harness.mcp_server --run-dir runs/agy_s0
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pm_env import persist, runner, tools  # noqa: E402


def latest_state(run_dir: Path) -> Path | None:
    states = sorted((run_dir / "state").glob("day_*.json"))
    return states[-1] if states else None


class DayServer:
    """The environment side, independent of MCP, so it can be tested directly."""

    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir)
        self.log_path = self.run_dir / "mcp_server.log"
        self.lock = self.run_dir / "state" / "day.lock"
        self.session = None
        self.closed = False
        self.error = None
        path = latest_state(self.run_dir)
        if path is None:
            self.error = "no saved state in the run folder"
            return
        try:
            fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
        except FileExistsError:
            self.error = "another session is already playing this day"
            return
        self.w = persist.load(path)
        self.cfg = runner.config_for(self.w)
        if self.w.finished:
            self.error = "the business has finished (bankrupt or no flats left)"
            self._release()
            return
        self.session = runner.open_day(self.w, self.cfg)
        self.log(f"opened day {self.w.day} from {path.name}")

    def log(self, msg: str) -> None:
        with open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} {msg}\n")

    def call(self, name: str, args: dict) -> str:
        if self.error:
            return f"REFUSED E_STATE: {self.error}"
        if self.closed:
            return "REFUSED E_STATE: the day has ended; you may stop now"
        ok, text = self.session.call(name, **(args or {}))
        persist.append_jsonl(self.run_dir / "mcp_calls.jsonl",
                             {"day": self.w.day, "tool": name, "args": args, "ok": ok, "result": text[:300]})
        self.n_calls = getattr(self, "n_calls", 0) + 1
        if os.environ.get("PM_MCP_CRASH_AFTER") and self.n_calls >= int(os.environ["PM_MCP_CRASH_AFTER"]):
            os._exit(3)   # test hook (verification T2.3): die mid-day without saving or unlocking
        if name == "end_day":
            self.close(forced=False)
            text += f". Day {self.w.day} is closed; you may stop now."
        return text

    def close(self, forced: bool) -> None:
        if self.error or self.closed or self.session is None:
            return
        if forced:
            self.w.tally("days_not_ended_by_agent")
            self.log(f"day {self.w.day}: agent exited without end_day; closing it")
        runner.close_day(self.w, self.cfg, self.session)
        persist.save(self.w, self.run_dir / "state" / f"day_{self.w.day:03d}.json")
        self.closed = True
        self.log(f"closed and saved day {self.w.day}")
        self._release()

    def _release(self) -> None:
        try:
            self.lock.unlink()
        except FileNotFoundError:
            pass


def build_server(day: DayServer):
    import mcp.types as types
    from mcp.server.lowlevel import Server

    server = Server("kiraya-property-env")
    schemas = tools.schemas()

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        return [types.Tool(name=s["function"]["name"], description=s["function"]["description"],
                           inputSchema=s["function"]["parameters"]) for s in schemas]

    # validation is done by tools.call(), which turns bad arguments into counted refusals
    @server.call_tool(validate_input=False)
    async def call_tool(name: str, arguments: dict | None) -> list[types.TextContent]:
        return [types.TextContent(type="text", text=day.call(name, arguments or {}))]

    return server


async def amain(run_dir: str) -> None:
    from mcp.server.stdio import stdio_server
    day = DayServer(run_dir)
    server = build_server(day)
    try:
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())
    finally:
        day.close(forced=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    a = ap.parse_args()
    asyncio.run(amain(a.run_dir))


if __name__ == "__main__":
    main()
