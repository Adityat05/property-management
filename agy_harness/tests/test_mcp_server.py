"""The MCP server plays days exactly like the in-process runner (agy_harness/AGY_PLAN.md step 1).

    python -m unittest discover -s agy_harness/tests
"""
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # the repository root
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agy_harness.mcp_server import DayServer  # noqa: E402
from pm_env import persist  # noqa: E402
from pm_env.config import get_config  # noqa: E402
from pm_env.runner import close_day, open_day  # noqa: E402
from pm_env.world import new_world  # noqa: E402


def fresh(seed=0, profile="tiny"):
    cfg = get_config(profile)
    return new_world(seed, cfg), cfg

try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False

DAYS = [
    [("list_flats", {"filter": "vacant"}), ("send_statement", {"owner_id": "O-01"}),
     ("set_asking_rent", {"flat_id": "nope", "rent": 5}), ("end_day", {})],
    [("read_notes", {}), ("write_note", {"text": "remember O-01"}), ("end_day", {})],
    [("handbook", {"section": "rent"})],            # never calls end_day: closed on exit
]


def in_process(seed):
    w, cfg = fresh(seed, "v1s")
    for calls in DAYS:
        s = open_day(w, cfg)
        for name, args in calls:
            s.call(name, **args)
        close_day(w, cfg, s)
    return w


def new_run_dir(d, seed):
    w, _ = fresh(seed, "v1s")
    persist.save(w, Path(d) / "state" / "day_000.json")
    return Path(d)


class TestDayServer(unittest.TestCase):
    def test_matches_runner(self):
        with tempfile.TemporaryDirectory() as d:
            run = new_run_dir(d, 3)
            for calls in DAYS:
                srv = DayServer(run)
                for name, args in calls:
                    srv.call(name, args)
                srv.close(forced=True)
            w = persist.load(sorted((run / "state").glob("day_*.json"))[-1])
            ref = in_process(3)
            ref.tally("days_not_ended_by_agent")  # the server counts the forced close
            self.assertEqual(w.to_json(), ref.to_json())

    def test_second_session_refused(self):
        with tempfile.TemporaryDirectory() as d:
            run = new_run_dir(d, 1)
            a = DayServer(run)
            b = DayServer(run)
            self.assertIn("another session", b.call("read_notes", {}))
            a.close(forced=True)
            self.assertFalse((run / "state" / "day.lock").exists())


@unittest.skipUnless(HAVE_MCP, "pip install mcp")
class TestStdioProtocol(unittest.TestCase):
    def test_real_stdio_round_trip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def play_day(run, calls):
            params = StdioServerParameters(
                command=sys.executable, args=["-m", "agy_harness.mcp_server", "--run-dir", str(run)],
                env=dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8"), cwd=str(ROOT))
            async with stdio_client(params) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    listed = await s.list_tools()
                    names = {t.name for t in listed.tools}
                    texts = []
                    for name, args in calls:
                        res = await s.call_tool(name, args)
                        texts.append(res.content[0].text)
                    return names, texts

        with tempfile.TemporaryDirectory() as d:
            run = new_run_dir(d, 3)
            for i, calls in enumerate(DAYS):
                names, texts = asyncio.run(play_day(run, calls))
                if i == 0:
                    self.assertEqual(len(names), 39)
                    self.assertIn("REFUSED", texts[2])
            w = persist.load(sorted((run / "state").glob("day_*.json"))[-1])
            ref = in_process(3)
            ref.tally("days_not_ended_by_agent")
            self.assertEqual(w.day, 3)
            self.assertEqual(w.to_json(), ref.to_json())


if __name__ == "__main__":
    unittest.main()
