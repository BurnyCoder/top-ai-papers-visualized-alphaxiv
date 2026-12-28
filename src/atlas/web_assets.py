"""Install static viewer assets with LF line endings and content-versioned local references."""
import hashlib

from .io import save_bytes


# Every file the threshold viewer page references, so refreshing an older edition gives the bytes of a full build.
THRESHOLD_VIEWER = ("date-range.js", "paper-hover.js", "atlas.css", "atlas.js", "progress.html", "index.html")


def install_assets(target, sources):
    """Install dependencies first so each importer references the bytes actually served."""
    versions = {}
    for source in sources:
        content = source.read_text(encoding="utf-8")
        for name, version in versions.items():
            ref = f"./{name}" if source.suffix == ".js" else name
            content = content.replace(f'"{ref}"', f'"{ref}?v={version}"')
        data = content.encode()
        save_bytes(target / source.name, data)
        versions[source.name] = hashlib.sha256(data).hexdigest()[:12]
