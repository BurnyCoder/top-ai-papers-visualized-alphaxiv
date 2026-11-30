"""Install the small Pages application separately from its immutable data release."""
from pathlib import Path
from shutil import copyfile

from .io import HUB, PACKAGE, save_json


def install_site(target: Path, snapshot: str, *, base=None):
    """A relative base supports a fully offline HTTP server; deployed Pages uses a versioned Hub tag."""
    target.mkdir(parents=True,exist_ok=True)
    version=f"atlas-{snapshot}"
    for source in (PACKAGE/"full_web").iterdir():
        if source.is_file():
            copyfile(source,target/source.name)
    copyfile(PACKAGE/"web"/"atlas.css",target/"atlas.css")
    progress=(PACKAGE/"web"/"progress.html").read_text(encoding="utf-8")
    progress=progress.replace("'progress.json'",repr(HUB+"/resolve/main/studies/all/progress.json")).replace("3500)","60000)")
    (target/"progress.html").write_text(progress,encoding="utf-8",newline="\n")
    save_json(target/"edition.json",dict(snapshot=snapshot,base=base or
              f"{HUB}/resolve/{version}/snapshots/{snapshot}/web/",
              dataset=f"{HUB}/tree/{version}/snapshots/{snapshot}"))
