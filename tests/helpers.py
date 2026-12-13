import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pm_env.config import get_config  # noqa: E402
from pm_env.runner import run  # noqa: E402
from pm_env.world import new_world  # noqa: E402


def fresh(seed=0, profile="tiny", **ov):
    cfg = get_config(profile, **ov)
    return new_world(seed, cfg, **ov), cfg


def played(policy, seed=0, days=40, profile="tiny", **ov):
    w, cfg = fresh(seed, profile, **ov)
    run(w, cfg, policy, days)
    return w, cfg
