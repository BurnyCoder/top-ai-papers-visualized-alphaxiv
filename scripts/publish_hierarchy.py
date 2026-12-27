"""Publish one verified stage of the dated Paper Atlas extension."""
import argparse
from dotenv import load_dotenv

from atlas.hierarchy import SNAPSHOT
from atlas.hierarchy_release import activate, publish
from atlas.io import RESULTS, ROOT, start_log


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("first", "pilot", "release", "activate"))
    cli.add_argument("--revision", help="Verify an existing immutable commit instead of uploading again")
    args = cli.parse_args()
    load_dotenv(ROOT / ".env", override=False)
    start_log(f"hierarchy-publish-{args.stage}")
    if args.stage == "activate":
        print(activate(RESULTS / SNAPSHOT, ROOT / "docs/all"))
    else:
        print(publish(RESULTS / SNAPSHOT, args.stage, args.revision))
