#!/usr/bin/env bash
# Build in the Linux filesystem, outside the checkout and all Paper Atlas data directories.
set -euo pipefail
src=$(cd -- "$(dirname -- "$0")" && pwd)
root=${ATLAS_PARHAC_HOME:-"$HOME/projects/top-ai-papers-visualized-alphaxiv"}
project="$root/build/graph-mining"
revision=dca52ed1c35ca530d11ea7f76b0bf74634cdeb5c
mkdir -p "$root/bin" "$root/build"
if [[ ! -d "$project/.git" ]]; then
    git init -q "$project"
    git -C "$project" fetch --depth 1 https://github.com/google/graph-mining.git "$revision"
    git -C "$project" checkout -q --detach FETCH_HEAD
fi
cd "$project"
if [[ $(git rev-parse HEAD) != "$revision" ]]; then
    echo "Expected graph-mining $revision in $project. Choose another ATLAS_PARHAC_HOME." >&2
    exit 1
fi

# Verify pinned executables before use, including on warm builds.
fetch_build_tool() {
    local path=$1 url=$2 sha=$3
    if [[ ! -f "$path" ]]; then
        curl --fail --location --retry 2 "$url" -o "$path.part"
        echo "$sha  $path.part" | sha256sum -c -
        mv "$path.part" "$path"
    fi
    echo "$sha  $path" | sha256sum -c -
    chmod +x "$path"
}
bazel="$root/bin/bazel-8.4.2"
fetch_build_tool "$bazel" \
    https://releases.bazel.build/8.4.2/release/bazel-8.4.2-linux-x86_64 \
    4dc8e99dfa802e252dac176d08201fd15c542ae78c448c8a89974b6f387c282c
fetch_build_tool "$root/bin/protoc-4.30.1" \
    https://repo.maven.apache.org/maven2/com/google/protobuf/protoc/4.30.1/protoc-4.30.1-linux-x86_64.exe \
    875446540504dc2f7c06def807b05740f8d619b623346a2f037bc5b202868225

# See https://github.com/google/graph-mining/tree/main/examples for the native build layout.
mkdir -p atlas
cp "$src/BUILD.bazel" "$src/atlas_parhac.cc" atlas/
cp "$root/bin/protoc-4.30.1" atlas/protoc
"$bazel" --host_jvm_args=-Xmx1700m build -c opt --jobs="${ATLAS_BUILD_JOBS:-5}" \
    --local_resources=memory=6800 --extra_toolchains=//atlas:atlas_protoc_toolchain //atlas:atlas-parhac
python3 "$src/test_cli.py" "$PWD/bazel-bin/atlas/atlas-parhac"
install -m 755 bazel-bin/atlas/atlas-parhac "$root/bin/atlas-parhac"
sha256sum "$root/bin/atlas-parhac"
