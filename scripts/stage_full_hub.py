"""Prepare a local tree for the existing dataset; metadata, numerical milestones and the final release use one snapshot."""
import argparse

from atlas.batch_run import artifacts
from atlas.full_archive import IDENTITY_FILES, METADATA, metadata_path, numerical_files, place, public_traces, split_vectors, stage_release
from atlas.io import GITHUB,PAGES,RESULTS,ROOT,read_json


def stage(folder,stage):
    root=artifacts(folder)
    target=folder/"work"/"hub"/"snapshots"/folder.name
    target.mkdir(parents=True,exist_ok=True)
    if stage=="release":
        report=ROOT/"reports"/"all"
        name=folder.name
        card=(f"# Full alphaXiv paper atlas\n\n{(report/'summary.md').read_text(encoding='utf-8').split(chr(10)+chr(10),2)[2]}\n"
              f"[Interactive atlas]({PAGES}all/) · [Paper](reports/paper.pdf) · "
              f"[Source and reproduction instructions]({GITHUB}/blob/main/docs/full-catalog.md)\n\n"
              "The CSV and Parquet tables contain all paper groups, bibliographic text, votes, display coordinates, topic "
              "assignments and ten original-space neighbors. Row order follows ascending group ID. The embeddings directory "
              "contains the original model-precision matrix in contiguous row ranges. Consult each linked paper for its license.\n")
        (target/"README.md").write_text(card,encoding="utf-8",newline="\n")
        return stage_release(folder,target,report)
    for name in (*METADATA,*IDENTITY_FILES):
        source=metadata_path(folder,name)
        if source.is_file():place(source,target/name)
    for name in numerical_files():
        if (root/name).is_file():place(root/name,target/"numeric"/name)
    if stage=="embeddings":
        split_vectors(root/"embeddings.npy",target/"embeddings",read_json(folder/"embedding-info.json")["vectors_sha256"])
    if stage in ("embeddings","labels","evaluation"):public_traces(folder,target)
    return target


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    parser.add_argument("--stage",choices=("census","embeddings","main","labels","evaluation","release"),default="release")
    args=parser.parse_args()
    print(stage(RESULTS/args.snapshot,args.stage))
