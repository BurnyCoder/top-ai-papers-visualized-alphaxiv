"""Rebuild the main research paper and summary offline from the published study."""
from io import BytesIO

from reportlab.lib.pagesizes import A4

from . import multiscale_pages as pages
from .hierarchy import SNAPSHOT
from .hierarchy_report import REPORT, _match
from .io import LOG, PAGES, save_bytes
from .multiscale_evidence import read_study
from .multiscale_figures import Manuscript, fonts
from .paper import AUTHOR


def summary(s):
    """Keep the short reader's guide distinct from the exhaustive experimental record."""
    h, base = s.matched["hierarchy"], s.matched["hdbscan"]
    support = s.diagnostic["support"]
    m = s.display["metrics"]
    return f"""# {pages.title(s)}

{AUTHOR} · {pages.DATE} · [Research paper](paper.pdf) · [Interactive map]({PAGES}) · [Download the tree]({s.release['download']})

Can a reader zoom from a field to a paper without losing the path back? This **post hoc** extension of the [full-catalog projection study](experiments/{SNAPSHOT}/seed-42/paper.pdf) builds one hierarchy on the archived text-similarity graph. Every paper has a cluster at every resolution. The map uses the original coordinates and colors papers by the current cut.

## Choosing the resolution

The first partition has **{s.tree['first']['groups']:,} clusters**. All candidate cuts passed the size and name-matching criteria. The two finest exceeded the pilot's time limit per accepted name, so automatic zoom stops at **{s.k:,} clusters**. The manual slider continues to individual papers.

Local Qwen3.5 generated {s.names['count']:,} names that passed format and citation checks across the automatic range. The table compares each withheld paper with its own label and the neighboring label in {s.audit['pairs']:,} fresh pairs. A tie earns half credit. A missing own label scores zero. A missing alternative has zero similarity. The intervals resample whole pairs with a fixed vocabulary, tree and predictions. [Replay the calculations](../docs/reproduce.md#independent-cpu-verification)

| Label source | Lexical matching score (95% interval) |
|---|---:|
| Qwen3.5 | {_match(s.audit['qwen'])} |
| Extracted terms | {_match(s.audit['keywords'])} |
| Permuted names | {_match(s.audit['permuted'])} |

Extracted terms scored slightly higher than Qwen. This diagnostic rewards word overlap. We did not measure reader preference or evaluate every production label. The extra retries that recovered {s.names['recovered']:,} production names stayed outside all comparisons.

The final evaluation used different groups from the selection trials. Each trial withheld its test papers from its own naming inputs. Some final test papers had contributed to [background term weights in earlier trials](../docs/hierarchy-naming.md#what-the-naming-check-holds-out). The graph already included all papers.

## Coverage and subject agreement

The original HDBSCAN partition left {m['unassigned']:,} papers unassigned. On its {base['papers']:,} assigned papers, both methods represented {base['groups']:,} groups. The hierarchy reached **{h['tag_agreement']['fraction']:.2%}** shared-subject agreement against **{base['tag_agreement']['fraction']:.2%}** for HDBSCAN. These are pair-weighted comparisons with different cluster sizes and different pairs.

At the automatic limit, an average of {support['mean_fraction']:.2%} of each paper's {support['neighbors']} nearest embedding neighbors shared its cluster. For {support['histogram'][0]:,} papers none did. This check reuses the fitted graph. The original multi-seed projection comparison remains deferred.

[All pilot and audit results](../{REPORT}) · [Study protocol](posthoc/2026-12-27-hierarchy.md) · [Rebuild the paper](../docs/reproduce.md#rebuild-the-multiscale-paper) · [Earlier over-100 summary](over-100/summary.md) · [Earlier over-100 paper](over-100/paper.pdf)
"""


def render(study, image):
    """Build every page in memory before replacing a public file."""
    fonts()
    stream = BytesIO()
    p = Manuscript(stream, pagesize=A4, invariant=1, pageCompression=1)
    p.map_image = str(image)
    # Use the manuscript revision date in metadata as well as running heads. Invariant
    # ReportLab documents otherwise use a synthetic date at the start of the year 2000.
    p.setDateFormatter(lambda *_: pages.REVISION.strftime("D:%Y%m%d"))
    p.setCreator("Paper Atlas")
    p.setAuthor(AUTHOR)
    p.setTitle(pages.title(study))
    p.setSubject("Nested paper clusters, resolution selection and held-out topic names")
    p.setKeywords("alphaXiv, multiscale clustering, hierarchical clustering, ParHAC, Qwen3.5")
    sections = [
        ("Research paper", pages.title(study), pages.opening),
        ("Methods", "1    Building the graph from paper text", pages.graph),
        ("Hierarchy", "2    One tree at every resolution", pages.cuts),
        ("Resolution", "3    Choosing the automatic zoom limit", pages.resolution),
        ("Naming", "4    Can a name identify its cluster?", pages.naming),
        ("Evaluation", "5    Coverage and subject agreement", pages.subjects),
        ("Robustness", "6    Repeatability and map fidelity", pages.robustness),
        ("Discussion", "7    Interpreting the hierarchy", pages.discussion),
        ("Sources", "8    Data and references", pages.references),
    ]
    for topic, title, draw in sections:
        p.begin(topic, title, len(sections), pages.DATE)
        draw(p, study)
    p.save()
    return stream.getvalue()


def build(folder, repo):
    """Update just the two primary PDFs and their summary, preserving all dated releases."""
    study = read_study(folder)
    document = render(study, repo / "docs/images/hierarchy-zoom.png")
    overview = summary(study).encode("utf-8")
    for directory in ("reports", "docs"):
        save_bytes(repo / directory / "paper.pdf", document)
    save_bytes(repo / "reports/summary.md", overview)
    LOG.info("Published the multiscale manuscript for %d papers from %s", study.n, folder)
