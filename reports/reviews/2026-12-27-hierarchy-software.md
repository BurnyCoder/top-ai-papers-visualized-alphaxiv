# Hierarchy software review

27 December 2026 · Post hoc analysis · Before catalog evaluation

I traced the [stage controller](../../src/atlas/hierarchy_stages.py) and [name evaluation](../../src/atlas/hierarchy_eval.py) against the [dated protocol](../posthoc/2026-12-27-hierarchy.md). The checks below use synthetic trees, small text fixtures and simulated responses. They establish no facts about the frozen catalog, local model quality, GPU speed or public deployment.

## What the tests check

* The [selection tests](../../tests/test_hierarchy_eval.py) exercise the four planned cuts in descending order, conditional fallback and the boundary conditions for coverage, matching and relative speed. Enumerating all cuts on a small forest checks that the naming queue includes every active internal node and ancestor through the selected endpoint.
* Pairing follows adjacent branches within each component. The audit exclusion expands every selected branch to all its members, which matters when a coarse selection branch has multiple descendants at the audit cut. The [evidence tests](../../tests/test_hierarchy_naming.py) check removal of held-out texts and exact duplicates. The graph itself uses the full corpus. This design tests whether names distinguish already formed groups.
* Each [TF–IDF vector](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html) uses the vocabulary fitted on the withheld texts. Dot products compare each text with both candidates. Missing own names score zero, ties score half and the two directions contribute equally. The code [resamples](https://numpy.org/doc/stable/reference/random/generated/numpy.random.Generator.choice.html) whole pair scores, preserving the dependence between the two decisions. Percentile intervals describe this sampled lexical task. They cannot establish semantic accuracy or account for choosing among cuts.
* [Export tests](../../tests/test_hierarchy_export.py) exercise a separate reconstruction of the paths and rejection of missing names or citations outside their group. Release still requires equivalent checks on the measured files.

## Risks identified during review

1. **Interrupted timing can change the selected level.** In the initial implementation a synthetic trial with all names cached returned no seconds per accepted name. The selector discarded the trial even when the size and matching gates passed. This can happen after SQLite commits the final response but before the comparison receipt is saved. Reuse completed receipts with their measured timings. For an incomplete comparison obtain a fresh timing sample, including the intermediate timing pass. Keep the separate production cache resumable.
2. **Changed evidence can invalidate completed comparisons.** The initial stage identity covered the tree and runtime settings. Identical paper keys can accompany different titles or abstracts. A receipt can also outlive a change in prompt, evidence or scoring code. Bind the receipt to the paper table and procedure version. Bind the audit to the selection exclusions. The [per-request cache](../../src/atlas/hierarchy_naming.py) alone cannot detect a stale comparison that never reaches inference.
3. **An empty validation sample supplies no check.** Size, duplicate and overlap exclusions can leave zero usable pairs. Preserve those counts and explicitly report an unavailable audit before proceeding to subject diagnostics or publication. Never tune the endpoint on the audit.

## Reproduction

The stage controller now uses a fresh cache namespace for an interrupted timing pass and reuses a complete comparison receipt. It checks the paper table digest, procedure files and pilot digest for the audit. An empty audit records exclusions and stops release. See [the updated tests](../../tests/test_hierarchy_eval.py).

The following synthetic test suites passed in the reviewed checkout. A separate simulated all-cached comparison exposed the timing issue above.

```powershell
uv run --offline --no-sync pytest -q tests/test_hierarchy_eval.py tests/test_hierarchy_naming.py tests/test_hierarchy_export.py
```
