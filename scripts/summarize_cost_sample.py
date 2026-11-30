"""Reproduce the pre-census cost projection from the frozen page sample, without an API request."""
import argparse
from collections import defaultdict
import gzip
import json
from math import sqrt
from statistics import mean, variance

from scipy.stats import t

from atlas.io import RESULTS, read_json, save_json


def summarize(folder):
    with gzip.open(folder/"planning-sample.json.gz","rt",encoding="utf-8") as stream:
        sample=json.load(stream)
    population=sample["rank_probes"]["count"]
    width=sample["width"]
    prior=RESULTS/sample["previous"]
    old=read_json(prior/"manifest.json")["count"]
    prior_labels=read_json(prior/"budget.json")["estimated_by_phase_usd"]["labels"]
    strata=defaultdict(list)
    for page in sample["pages"]:
        rows=page["records"]
        if len(rows)!=width:
            raise ValueError("The sampling design requires complete pages")
        eligible=[p for p in rows if not p["external"]]
        new=[p for p in eligible if not p["cached"]]
        strata[page["stratum"]].append((len(eligible)/width,len(new)/width,sum(p["tokens"] for p in new)/width))
    groups=uncached=tokens=0.
    sizes={}
    for h,pages in strata.items():
        positions=sizes[h]=min(sample["stratum_positions"],population-h*sample["stratum_positions"])
        groups+=positions*mean(v[0] for v in pages)
        uncached+=positions*mean(v[1] for v in pages)
        tokens+=positions*mean(v[2] for v in pages)
    mean_tokens=tokens/uncached
    new_inputs=groups-old
    billed_tokens=new_inputs*mean_tokens
    # Pages are the sampling units. Linearize the ratio, apply the finite population correction and
    # adjust the t critical value for unequal contributions from independently sampled strata.
    components=[]
    for h,pages in strata.items():
        positions=sizes[h]
        resid=[p[2]-mean_tokens*p[1] for p in pages]
        v=positions**2*(1-len(pages)/(positions//width))*variance(resid)/len(pages)
        components.append((v,len(pages)-1))
    total_var=sum(v for v,_ in components)
    degrees=total_var**2/sum(v*v/df for v,df in components)
    radius=float(t.ppf(.975,degrees))*sqrt(total_var)/uncached*new_inputs
    rate=float(sample["batch_embedding_usd_per_million"])
    unit=rate/1_000_000
    labeling=prior_labels*groups/old*sample["batch_price_fraction"]
    total=billed_tokens*unit+labeling
    return dict(snapshot=folder.name,measured_at=sample["measured_at"],sample_pages=len(sample["pages"]),
                sample_observations=sum(len(p["records"]) for p in sample["pages"]),feed_positions=population,
                projected_paper_groups=groups,old_paper_groups=old,projected_uncached_inputs=new_inputs,
                tokens_per_uncached_input=mean_tokens,projected_uncached_tokens=billed_tokens,
                embedding_model=sample["paper_model"],batch_embedding_usd_per_million=rate,
                label_model=sample["label_model"],projected_batch_usd=dict(embeddings=billed_tokens*unit,
                    labels=labeling,total=total),conditional_95pct_total_usd=[total-unit*radius,total+unit*radius],
                degrees_of_freedom=degrees,prior_label_receipts_usd=prior_labels,
                assumptions="Distinct paper groups per eligible rank and continued coverage of prior cached groups. "
                "The interval measures page sampling variation, conditional on the previous edition's label cost per "
                "paper repriced at the Batch rate. Actual labels, feed changes and retries affect final charges.",
                pricing="https://developers.openai.com/api/docs/models/text-embedding-3-large",
                batch="https://developers.openai.com/api/docs/guides/batch")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot")
    folder=RESULTS/cli.parse_args().snapshot
    receipt=summarize(folder)
    save_json(folder/"planning-cost.json",receipt)
    print(json.dumps(receipt["projected_batch_usd"]))
