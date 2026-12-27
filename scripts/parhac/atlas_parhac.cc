// Paper Atlas post hoc hierarchy. Use Google's graph-mining implementation directly.
// Upstream reference: https://github.com/google/graph-mining/tree/dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c/in_memory/clustering
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <utility>
#include <vector>

#include "in_memory/clustering/config.pb.h"
#include "in_memory/clustering/dendrogram.h"
#include "in_memory/clustering/hac/parhac.h"
#include "in_memory/clustering/in_memory_clusterer.h"

namespace fs = std::filesystem;
namespace gm = graph_mining::in_memory;
static_assert(std::endian::native == std::endian::little);
static_assert(sizeof(double) == 8 && sizeof(float) == 4);

// Throw on partial reads. A trailing byte would otherwise be mistaken for an intact array.
template <typename T>
std::vector<T> Read(const fs::path& path) {
  const auto bytes = fs::file_size(path);
  if (bytes % sizeof(T)) throw std::runtime_error("Partial element in " + path.string());
  std::vector<T> data(bytes / sizeof(T));
  std::ifstream input(path, std::ios::binary);
  if (!input || (bytes && !input.read(reinterpret_cast<char*>(data.data()), bytes))) {
    throw std::runtime_error("Cannot read " + path.string());
  }
  return data;
}

// GetMergeSequence reports original leaf representatives. Track live components even if
// tied merges from one multiway node reference a leaf already merged by an earlier record.
class Components {
 public:
  explicit Components(int n) : roots(n), count(n) {
    std::iota(roots.begin(), roots.end(), 0);
  }
  int Find(int i) {
    while (roots[i] != i) {
      roots[i] = roots[roots[i]];
      i = roots[i];
    }
    return i;
  }
  void Join(int a, int b) {
    a = Find(a);
    b = Find(b);
    if (a == b) return;
    roots[b] = a;
    --count;
  }
  std::vector<int> roots;
  int count;
};

// GBBS stores outgoing edges directly. Never materialize a second hash graph or a
// dense distance matrix. Release the input arrays before ParHAC allocates working tables.
Components Import(const fs::path& dir, gm::InMemoryClusterer::Graph* graph) {
  const auto ptr = Read<int64_t>(dir / "indptr.i64");
  const auto ids = Read<int32_t>(dir / "indices.i32");
  const auto weights = Read<float>(dir / "weights.f32");
  if (ptr.size() < 2 || ptr.size() - 1 > INT32_MAX / 2 || ptr.front() != 0 ||
      !std::is_sorted(ptr.begin(), ptr.end()) || ptr.back() != int64_t(ids.size()) ||
      ids.size() != weights.size()) {
    throw std::runtime_error("Invalid CSR shape or offsets");
  }
  const int n = ptr.size() - 1;
  Components connected(n);
  std::cerr << "Importing " << n << " leaves and " << ids.size() << " directed entries\n";
  auto check = [](const auto& status) {
    if (!status.ok()) throw std::runtime_error(status.ToString());
  };
  check(graph->PrepareImport(n));
  for (int i = 0; i < n; ++i) {
    gm::InMemoryClusterer::AdjacencyList row;
    row.id = i;
    row.outgoing_edges.reserve(ptr[i + 1] - ptr[i]);
    int last = -1;
    for (auto k = ptr[i]; k < ptr[i + 1]; ++k) {
      const auto j = ids[k];
      if (j <= last || j == i || j >= n || !std::isfinite(weights[k]) || weights[k] <= 0) {
        throw std::runtime_error("Expected positive, sorted unique edges without self-loops");
      }
      row.outgoing_edges.emplace_back(j, weights[k]);
      last = j;
    }
    check(graph->Import(std::move(row)));
  }
  // Check both directions after verifying that all row indices are sorted and in range.
  for (int i = 0; i < n; ++i) {
    for (auto k = ptr[i]; k < ptr[i + 1]; ++k) {
      const auto j = ids[k];
      const auto end = ids.begin() + ptr[j + 1];
      const auto rev = std::lower_bound(ids.begin() + ptr[j], end, i);
      if (rev == end || *rev != i || weights[rev - ids.begin()] != weights[k]) {
        throw std::runtime_error("CSR graph must be symmetric, including weights");
      }
      if (i < j) connected.Join(i, j);
    }
  }
  check(graph->FinishImport());
  return connected;
}

// Preserve the upstream topological order, including inversions in approximate scores.
// A row at zero-based index t creates node n+t. Each component remains its own tree.
void Export(Components& expected, const std::vector<gm::DendrogramMerge>& merges,
            const fs::path& output) {
  const int n = expected.roots.size();
  if (merges.size() != size_t(n - expected.count)) throw std::runtime_error("Incomplete forest");
  Components live(n);
  std::vector<int> nodes(n);
  std::iota(nodes.begin(), nodes.end(), 0);
  std::ofstream out;
  out.exceptions(std::ios::failbit | std::ios::badbit);
  out.open(output, std::ios::binary);
  for (const auto& merge : merges) {
    const auto a = merge.node_a;
    const auto b = merge.node_b;
    if (a < 0 || b < 0 || a >= n || b >= n || !std::isfinite(merge.merge_similarity) ||
        merge.merge_similarity <= 0 || expected.Find(a) != expected.Find(b)) {
      throw std::runtime_error("Invalid endpoint or similarity in merge");
    }
    const int left = live.Find(a);
    const int right = live.Find(b);
    if (left == right) throw std::runtime_error("Repeated merge");
    const std::array<double, 3> row{
        double(nodes[left]), double(nodes[right]), merge.merge_similarity};
    out.write(reinterpret_cast<const char*>(row.data()), sizeof(row));
    nodes[left] = n + (n - live.count);
    live.Join(left, right);
  }
  out.close();
  std::cerr << "Saved " << merges.size() << " merges, " << live.count << " roots\n";
}

int main(int argc, char** argv) try {
  if (argc != 3) throw std::runtime_error("Usage: atlas-parhac INPUT_DIRECTORY OUTPUT_FILE");
  gm::ParHacClusterer clusterer;
  auto expected = Import(argv[1], clusterer.MutableGraph());
  // Upstream allocates through the largest internal ID. No such ID exists for all isolates.
  if (size_t(expected.count) == expected.roots.size()) {
    Export(expected, {}, argv[2]);
    return 0;
  }
  gm::ClustererConfig config;
  auto* params = config.mutable_parhac_clusterer_config();
  params->set_epsilon(0.1);
  params->set_weight_threshold(0);
  const auto result = clusterer.HierarchicalCluster(config);
  if (!result.ok()) throw std::runtime_error(result.status().ToString());
  Export(expected, result->GetMergeSequence(), argv[2]);
  return 0;
} catch (const std::exception& e) {
  std::cerr << "atlas-parhac: " << e.what() << '\n';
  return 1;
}
