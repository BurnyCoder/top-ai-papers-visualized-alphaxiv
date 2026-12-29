"""Install static viewer assets with LF line endings and content-versioned local references."""
import hashlib
from html import escape

from .io import save_bytes


# Every file the threshold viewer page references, so refreshing an older edition gives the bytes of a full build.
THRESHOLD_VIEWER = ("date-range.js", "paper-hover.js", "atlas.css", "atlas.js", "progress.html", "index.html")


def install_assets(target, sources, *, entries=(), paper_href="paper.pdf"):
    """Install dependencies first so each importer references the bytes actually served."""
    versions = {}
    for source in sources:
        content = source.read_text(encoding="utf-8")
        if source.name == "index.html":
            # The edition's paper and the projection report can have different destinations.
            content = content.replace("{{research_paper}}", paper_href)
            # The multiscale poster lives next to the primary paper, including for exported viewers.
            content = content.replace("{{research_poster}}", paper_href.removesuffix("paper.pdf")+"poster.pdf")
            if "{{research_image_alt}}" in content:
                # The shared description includes model-generated names inside quoted HTML attributes.
                alt = source.with_name("multiscale-alt.txt").read_text(encoding="utf-8").strip()
                content = content.replace("{{research_image_alt}}", escape(alt))
        for name, version in versions.items():
            ref = f"./{name}" if source.suffix == ".js" else name
            content = content.replace(f'"{ref}"', f'"{ref}?v={version}"')
        if source.name == "index.html" and entries:
            # Keep one set of versioned assets and data even when the map has two entry URLs.
            # https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/base
            for entry in entries:
                relative = target.relative_to(entry, walk_up=True)
                base = f'<base href="{relative.as_posix()}/">' if relative.parts else ""
                page = content.replace("<head>", "<head>" + base, 1)
                save_bytes(entry / source.name, page.encode())
            continue
        data = content.encode()
        save_bytes(target / source.name, data)
        versions[source.name] = hashlib.sha256(data).hexdigest()[:12]
