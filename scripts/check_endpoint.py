"""Check an LLM endpoint before an E3 run: it answers, it does tool calling with our real tool
list, and the day-1 prompt fits. Takes a few seconds and one or two model calls.

    python scripts/check_endpoint.py --model NAME --base-url http://localhost:8000/v1
    PM_API_KEY=... python scripts/check_endpoint.py --model NAME --base-url https://...

Any OpenAI-compatible server works (vLLM, Ollama's /v1, LM Studio, llama.cpp server, hosted APIs).
For Ollama, give the model a large context (e.g. PARAMETER num_ctx 32768) or prompts are cut silently.
"""
import argparse
import json
import os
import sys
import time

import _common  # noqa: F401
from pm_env import tools
from pm_env.agent import SYSTEM_PROMPT
from pm_env.config import get_config
from pm_env.runner import open_day
from pm_env.world import new_world


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--base-url", default=None)
    ap.add_argument("--profile", default="v1s")
    a = ap.parse_args()
    try:
        from openai import OpenAI
    except ImportError:
        sys.exit("pip install openai")
    client = OpenAI(base_url=a.base_url, api_key=os.environ.get("PM_API_KEY") or "not-needed", timeout=300)

    cfg = get_config(a.profile)
    w = new_world(0, cfg)
    s = open_day(w, cfg)
    schema = tools.schemas()
    user = f"YOUR NOTES:\n(none yet)\n\n{s.brief}\n\nStart by calling list_flats with filter 'vacant'."
    approx = (len(SYSTEM_PROMPT) + len(user) + len(json.dumps(schema))) // 4
    print(f"prompt size on day 1: about {approx:,} tokens (system + brief + {len(schema)} tool schemas);"
          f" a busy day adds tool results. 16k context is the minimum, 32k is comfortable.")

    try:
        names = [m.id for m in client.models.list().data]
        print(f"models served: {', '.join(names[:10])}{' ...' if len(names) > 10 else ''}")
        if a.model not in names:
            print(f"WARNING: {a.model!r} is not in the served list (some servers do not list models)")
    except Exception as e:  # listing is optional on some servers
        print(f"could not list models ({type(e).__name__}); continuing")

    t0 = time.time()
    try:
        resp = client.chat.completions.create(
            model=a.model, temperature=0, tools=schema, tool_choice="auto",
            messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}])
    except Exception as e:
        sys.exit(f"FAIL: the request with tools was refused: {e}")
    dt = time.time() - t0
    ch = resp.choices[0]
    calls = ch.message.tool_calls or []
    usage = getattr(resp, "usage", None)
    print(f"reply in {dt:.1f}s, finish_reason={ch.finish_reason}, "
          f"prompt tokens={getattr(usage, 'prompt_tokens', '?')}, completion tokens={getattr(usage, 'completion_tokens', '?')}")
    if ch.finish_reason == "length":
        print("FAIL: the reply was cut off (raise max tokens / context on the server)")
    if not calls:
        print("FAIL: no tool call. The model or server does not do OpenAI tool calling "
              "(for vLLM add --enable-auto-tool-choice --tool-call-parser <family>).")
        print("text reply:", (ch.message.content or "")[:300])
        sys.exit(1)
    bad = 0
    for c in calls:
        try:
            args = json.loads(c.function.arguments or "{}")
        except json.JSONDecodeError:
            bad += 1
            args = c.function.arguments
        known = c.function.name in tools.TOOLS
        print(f"tool call: {c.function.name}({args})  {'ok' if known else 'UNKNOWN TOOL'}")
    if bad:
        print(f"WARNING: {bad} call(s) had invalid JSON arguments; the harness will count them as refusals")
    est_day = dt * 12
    print(f"\nOK. Rough cost: about {est_day / 60:.0f} min per simulated day at ~12 calls/day "
          f"-> 10 days ~{est_day * 10 / 60:.0f} min, 90 days ~{est_day * 90 / 3600:.1f} h.")
    print(f"Next: python scripts/run_llm.py --model {a.model} "
          f"{'--base-url ' + a.base_url + ' ' if a.base_url else ''}--seed 0 --days 10 --out runs/smoke_{a.model.replace('/', '_')}")


if __name__ == "__main__":
    main()
