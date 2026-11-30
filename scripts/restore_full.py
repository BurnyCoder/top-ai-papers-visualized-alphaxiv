"""Fetch a tagged numerical release or restore a local download and verify every offline build input."""
import argparse
from pathlib import Path
import subprocess

from atlas.full_archive import METADATA,restore_source
from atlas.io import RESULTS


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    cli.add_argument("--source",type=Path,help="Local snapshots/<id> from an existing Hub download")
    cli.add_argument("--without-vectors",action="store_true",help="Restore every input needed by atlas build, omitting the optional large embedding matrix")
    args=cli.parse_args()
    if Path(args.snapshot).name!=args.snapshot or args.snapshot in (".",".."):cli.error("Invalid snapshot name")
    dest=RESULTS/args.snapshot
    source=args.source
    if source is None:
        cache=dest/"work"/"hub-download"
        prefix=f"snapshots/{args.snapshot}"
        names=[*METADATA,"checksums.json","numeric/*"]
        if not args.without_vectors:names.append("embeddings/*")
        command=["hf","download","BurnyCoder/alphaxiv-paper-atlas","--type","dataset","--revision","atlas-"+args.snapshot,
                 "--local-dir",str(cache)]
        for name in names:command+=["--include",prefix+"/"+name]
        subprocess.run(command,check=True)
        source=cache/prefix
    restore_source(source,dest,with_vectors=not args.without_vectors)
    print(f"Verified {args.snapshot}. Rebuild with uv run atlas build --snapshot {args.snapshot}")


if __name__=="__main__":main()
