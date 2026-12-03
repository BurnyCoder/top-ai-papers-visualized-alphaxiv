"""Persist the owner's scheduling choice separately from the registered seed analysis."""
from .io import now, read_json, save_json

SEEDS = tuple(range(42, 52))
DISPLAY_SEED = SEEDS[0]
DEFERRED_STAGE = "Display map published with sensitivity seeds deferred"


def sensitivity_deferred(folder):
    path = folder / "seed-schedule.json"
    if not path.is_file():
        return False
    plan = read_json(path)
    if (plan["snapshot"] != folder.name or plan["display_seed"] != DISPLAY_SEED
            or plan["sensitivity_seeds"] != list(SEEDS[1:]) or plan["status"] not in ("deferred", "enabled")):
        raise ValueError("Invalid sensitivity schedule for this snapshot")
    return plan["status"] == "deferred"


def schedule_sensitivity(folder, *, defer):
    if read_json(folder/"manifest.json").get("population") != "all paper groups":
        raise ValueError("The sensitivity schedule applies to a frozen full-catalog snapshot")
    path = folder/"seed-schedule.json"
    if path.exists() and sensitivity_deferred(folder) == defer:
        return read_json(path)
    plan = dict(snapshot=folder.name, display_seed=DISPLAY_SEED, sensitivity_seeds=list(SEEDS[1:]),
                status="deferred" if defer else "enabled", updated_at=now())
    save_json(path, plan)
    return plan
