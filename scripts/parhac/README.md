# Build the Paper Atlas ParHAC adapter

This CPU program turns a sparse similarity graph into the merge forest for the
exploratory all-papers hierarchy. It calls
[Google's pinned ParHAC implementation](https://github.com/google/graph-mining/blob/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering/hac/parhac.cc).
It takes no text, category labels, projection coordinates or credentials.

## Setup

Use Ubuntu 24.04 on x86-64 Linux, including WSL2. The build needs Bash, Git,
curl, CA certificates, Python 3, a C++20 compiler and standard Linux build tools
(`build-essential`). It downloads a SHA-256 checked
[Bazel 8.4.2](https://releases.bazel.build/8.4.2/release/) binary,
[protoc 30.1](https://repo.maven.apache.org/maven2/com/google/protobuf/protoc/4.30.1/), a pinned
checkout of graph-mining and its Bazel dependencies. The build places the
adapter in a new Bazel package inside that Linux build tree. It leaves the
upstream clustering code unchanged.

From the project directory in PowerShell, run

```powershell
wsl.exe -d Ubuntu -- bash scripts/parhac/build.sh
```

In Linux, run `bash scripts/parhac/build.sh`. The default working directory
is `~/projects/top-ai-papers-visualized-alphaxiv` on the Linux filesystem.
Override it with an absolute path in `ATLAS_PARHAC_HOME`. Set
`ATLAS_BUILD_JOBS` to reduce concurrent compiler work on a smaller machine.
These settings affect the build only. A successful build runs
[synthetic checks](test_cli.py) before installing the binary and printing its
SHA-256 digest.

## Command and binary format

In a Linux shell use Linux paths, including `/mnt/d/...` for a Windows D: drive.
The following command reruns the synthetic checks without reading the catalog.

```bash
binary="$HOME/projects/top-ai-papers-visualized-alphaxiv/bin/atlas-parhac"
python3 scripts/parhac/test_cli.py "$binary"
```

The interface is `atlas-parhac INPUT_DIRECTORY OUTPUT_FILE`. Pass an unused
output path and consume it only after a zero exit status. Capture stderr for the
import and merge progress. The three input files form one compressed sparse
row (CSR) matrix. All arrays are little endian, contiguous and headerless.

| File | Elements | Meaning |
| --- | --- | --- |
| `indptr.i64` | `n+1` signed 64-bit integers | Nondecreasing offsets from zero through the directed edge count. Include a row for each isolated paper. |
| `indices.i32` | One signed 32-bit integer per directed edge | Strictly increasing neighbor IDs within each row, from zero through `n-1`. Omit self edges. |
| `weights.f32` | One 32-bit float per directed edge | Positive, finite similarities, with an identical reverse entry for every edge. |

The adapter checks the graph, imports rows into
[GBBS](https://github.com/google/graph-mining/blob/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering/gbbs_graph.h)
and releases the input arrays before clustering. It sets epsilon to 0.1 and
the stopping threshold to zero. [ParHAC](https://arxiv.org/abs/2206.11654)
approximates average linkage on this graph. The similarity between groups
uses the sum of their connecting edge weights divided by the product of their
sizes. Pairs absent from the graph contribute zero.

Each output row contains **left child ID, right child ID, raw merge similarity**
as three little-endian 64-bit floats. IDs below `n` index papers. Row `i` creates
node `n+i` in the order returned by
[`GetMergeSequence`](https://github.com/google/graph-mining/blob/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering/dendrogram.cc#L340).
This order keeps children before parents. Similarities can increase between
rows, so preserve the order when extracting cuts. An input with `C` connected
components yields `n-C` records. An isolated leaf remains a root, and an
edgeless graph produces an empty output file.

The parallel merge routine is randomized. Save the original records and
input order with each release so that others can replay the published cuts
even when another fit produces a different tree.
