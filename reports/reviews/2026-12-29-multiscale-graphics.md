# Multiscale poster and X image review

29 December 2026 · [Research paper](../paper.pdf) · [Study protocol](../posthoc/2026-12-27-hierarchy.md)

This is a new presentation of the published post hoc study. No model run, new analysis or change to the cluster selection rule is needed.

## Checks specified before drawing

- Verify the compressed [browser tree](../../results/2026-11-30-all/upper.bin.gz) against the [release record](../../results/2026-11-30-all/posthoc-hierarchy-release.json). Replay its splits to the Topics preset. Compare plotted node pairs to the merge table. Verify the opening color groups and the example against the browser records.
- Separate tips in the illustration from papers, automatic levels from manual levels and cluster names from unique node identities. Keep the matched subject comparison and the control scores visible. Identify the study as post hoc.
- Rebuild from a clean source archive. Check the print page, embedded fonts, links, QR target, image dimensions, file sizes and legibility. Check that the README keeps the original study graphics and that both website entry points use the new share image.
- Compare public files with the verified local outputs. Preserve the seed report, study data, map screenshots and original PDFs.

## Findings

**The tree is a partial view of a complete hierarchy.** I verified the downloaded merges, paper paths, upper tree and names against the [published hashes](../../results/2026-11-30-all/posthoc-hierarchy-release.json). Every drawn fork matched the corresponding two child IDs in the Parquet merge table. For each paper I looked up its Topics node and followed the illustrated ancestry. Its Fields ancestor agreed with the independent Fields column. All terminal angles were distinct. The blue branch and its children matched the name index, the merge sizes and the [browser example](../../results/2026-11-30-all/public-multiscale-home-verification.json).

**Visual interpretation.** The [renderer](../../src/atlas/multiscale_tree.py) spaces terminal topics uniformly within each colored sector. Their count determines the angular width, so it would be misleading to read the figure as a distribution of papers across fields. The early layout allowed a late sibling to cross a neighboring subtree. Both sides of a fork now finish turning before the first child can split. A leader connects the highlighted sector to the worked example. Color does not carry the numerical comparisons.

**Evaluation.** The [poster](../poster.pdf) reports every [pilot time](../../results/2026-11-30-all/posthoc-hierarchy-pilot.json), distinguishes manual from automatic resolution and shows the unfavorable matched-subset comparison alongside full coverage. The [audit](../../results/2026-11-30-all/posthoc-hierarchy-audit.json) uses pair-level resampling for lexical matching. The intervals for the individual methods are not a paired test of differences. Reader preference was not measured. The [short image](../social.png) describes navigation and identifies the displayed cut. It makes no claim of greater topic accuracy.

**Print and publication.** A clean archive of the code and tracked inputs reproduced both PNGs and the PDF byte for byte. I inspected the rendered page, checked embedded fonts and link rectangles, and decoded the QR code to the homepage from the PDF rendering and the [preview](../poster.png). The [earlier poster](../experiments/2026-11-30-all/seed-42/poster.pdf) and [earlier image](../experiments/2026-11-30-all/seed-42/social.png) retain their original bytes. GitHub rendered both new previews ahead of those originals while keeping the map screenshot first.

[Graphics tests](../../tests/test_multiscale_graphics.py) · [Map entry checks](../../tests/test_hierarchy_browser.py) · [Offline command and interpretation](../../docs/reproduce.md#rebuild-the-multiscale-graphics)

## Review of the labeled circle

**Identity and counts.** I checked the [frozen inputs](../../results/2026-11-30-all/posthoc-hierarchy.json) and [release hashes](../../results/2026-11-30-all/posthoc-hierarchy-release.json) before comparing the paper table with the downloaded paths in row order. Every paper ID matched. Grouping by the Fields node, summing likes and counting papers reproduced each entry in the [clockwise key](../../README.md#broad-clusters-on-the-circular-tree). I matched names by node in the released names table and reconstructed the order from the left and right merge columns. Every field's descendant tips matched its distinct Topics nodes. This checks the transcription and the grouping. The Qwen names remain summaries of samples and can describe only part of a field.

**Legibility.** The field named *Jacob's ladders* has a single tip at the displayed cut. Its rim marker gives the connector a visible endpoint. Each horizontal label points to the middle of its own arc. I checked the PDF rendering, the PNGs at README width and a smaller share preview. Tests measure the text bounds, including the space between the names and the branches. For a narrow screen, the README table supplies the names as selectable text. The PDF has embedded fonts and a working map QR code.

**Reproduction.** A clean archive of the source and tracked inputs reproduced the print and web files, the ordered table, both PNGs and the packaged image description byte for byte. The text in the two map previews comes from this same description. The positions are specific to this release. A new tree or naming run would require another layout check.
