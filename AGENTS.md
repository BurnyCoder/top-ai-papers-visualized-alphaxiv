# Paper Atlas research workflow

For CPU-only verification use the [replay commands](docs/reproduce.md#independent-cpu-verification).
The [seed-42 restore instructions](docs/full-catalog.md) pin the published display revision.
Do not treat the display map as a completed cross-seed study. Preserve the archived
[original paper](reports/over-100/original.pdf) when rebuilding corrected reports.

The local project data directory is `D:\AI\top-ai-papers-visualized-alphaxiv`.

The working copy of the frozen results is `D:\AI\top-ai-papers-visualized-alphaxiv\results`. The [results path resolver](src/atlas/io.py) checks the exported `ATLAS_RESULTS` first, then the ignored `.env` and finally `./results`. Commands with explicit file arguments and downloads need the matching destination. The full-catalog numerical archive `D:\AI\top-ai-papers-visualized-alphaxiv\alphaxiv-atlas-all-20261130` is linked as `results/2026-11-30-all/work` inside that folder.

GitHub keeps the tracked evidence files under `results/`, and README links depend on them, so their absence from this checkout must never be committed. Stage explicit paths only, never `git add -A` or `git commit -a`. After a run writes a new small evidence file to `ATLAS_RESULTS`, copy it to `results/<snapshot>/` in the checkout before committing it. Large arrays stay on the data disk and in the [Hugging Face dataset](https://huggingface.co/datasets/BurnyCoder/alphaxiv-paper-atlas).

Work in this checkout using uv and a local virtual environment. Read the [preregistration](reports/preregistration.md) and [run matrix](reports/planned-runs.md) before changing any analysis choice. Distinguish preregistered results from exploratory amendments. Add an exploratory analysis as a dated plan under `reports/posthoc/`, implement it in `atlas posthoc`, and merge the plan, code and tests before running it; label its results post hoc wherever they appear. Use the existing modular collector, inference, geometry, export and reporting stages. Add a regression test when fixing an incorrect result. Store observations under results, full local logs under logs, and scientific reviews under reports. Preserve historical snapshots. Never commit credentials or release request headers. Regenerate numbers and figures with the offline atlas build. Publish the evidence, code and tests before inference, then version each measured release in the GitHub project and the Hugging Face collection.
