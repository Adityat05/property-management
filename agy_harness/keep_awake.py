"""Keep Windows from idle-sleeping while the long agy run is alive (no settings are changed).

Uses SetThreadExecutionState, the same request media players use. It checks every minute whether a
`run_agy_long` Python process exists; once none has existed for 30 minutes in a row it exits and
the normal sleep policy returns. A closed lid or a manual Sleep still sleeps.

    python agy_harness/keep_awake.py
"""
import ctypes
import subprocess
import time

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def run_alive() -> bool:
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                          "Where-Object { $_.CommandLine -match 'run_agy_long' }).ProcessId"],
                         capture_output=True, text=True, timeout=60).stdout
    return bool(out.strip())


def main():
    gone = 0
    while gone < 30:
        alive = run_alive()
        gone = 0 if alive else gone + 1
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        print(f"{time.strftime('%H:%M')} run {'alive' if alive else f'not seen for {gone} min'}; keeping awake",
              flush=True)
        time.sleep(60)
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    print("run gone for 30 min; released, normal sleep policy restored", flush=True)


if __name__ == "__main__":
    main()
