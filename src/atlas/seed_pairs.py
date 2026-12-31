"""Post hoc paired differences from the previously frozen runs, with no new fits."""
from statistics import mean

from .io import read_json


def contrasts(data, registered):
    """Keep the original sampling unit and reject reordered or incomplete source vectors."""
    spec = data["parameters"]
    seeds, sizes = spec["seeds"], spec["sizes"]
    epoch = data["epoch_control"]
    baseline = [registered[s] for s in seeds]
    if (seeds != [42, 43, 44] or sizes != sorted(set(sizes)) or len(sizes) < 2 or not spec["nested"]
            or spec["n_epochs"] != 200 or baseline != epoch["registered_500_epochs"]["q_nx"]):
        raise ValueError("Check seed order, nested design and archived epoch comparison")

    def row(label, a, b):
        if len(a) != len(seeds) or len(b) != len(seeds):
            raise ValueError("Incomplete paired data")
        points = [100 * (x - y) for x, y in zip(a, b, strict=True)]
        return dict(label=label, points=points, mean=mean(points))

    scores = [data["sizes"][str(n)]["q_nx"] for n in sizes]
    rows = [row(f"{n:,} minus {sizes[i+1]:,} papers", scores[i], scores[i+1])
            for i, n in enumerate(sizes[:-1])]
    decreasing = all(min(r["points"]) > 0 for r in rows)
    refit = epoch["at_200_epochs"]["q_nx"]
    rows.extend([row("200 minus 500 epochs", refit, baseline),
                 row("Over 100 likes minus equal-size subset", refit, scores[0])])
    return dict(status="exploratory post hoc", seeds=seeds, all_steps_decreased=decreasing,
                contrasts=rows, plan="reports/posthoc/2026-12-31-seed-pairs.md")


def run(folder):
    data = read_json(folder / "posthoc-subsample.json")
    registered = read_json(folder.parent / data["epoch_control"]["snapshot"] / "evaluation.json")
    return contrasts(data, {r["seed"]: r["umap_recall"] for r in registered["seeds"]})
