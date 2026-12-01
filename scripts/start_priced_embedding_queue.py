"""Submit the initial OpenAI embedding batches after the complete independent price audit has been published."""
import argparse
import json
from pathlib import Path

from dotenv import load_dotenv
from filelock import FileLock

from atlas.batch_start import start_priced_queue
from atlas.io import CACHE, RESULTS, ROOT, Progress, start_log


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    args = cli.parse_args()
    if Path(args.snapshot).name != args.snapshot or args.snapshot in (".", ".."):
        cli.error("Supply a snapshot ID in this project's results directory")
    folder = RESULTS / args.snapshot
    with FileLock(str(CACHE / "pipeline.lock"), timeout=0):
        load_dotenv(ROOT / ".env", override=True)
        start_log(folder.name)
        print(json.dumps(start_priced_queue(folder, Progress(folder.name))))
