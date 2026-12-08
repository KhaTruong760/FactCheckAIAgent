"""SciFact claims as Critic inputs: each claim, the abstracts it cites, and a gold label.

    python -m evals.scifact            # writes evals/datasets/claims/scifact_dev.jsonl

Building downloads the SciFact release (Wadden et al., 2020, CC BY-NC 2.0), takes a
seeded, class-balanced sample of the labelled dev split and writes it as one
self-contained JSONL file, abstracts included. Evals only call load_examples(),
so they never touch the network and always see the same claims.

SciFact labels map onto the Critic's labels like this:
    SUPPORT    -> SUPPORTED
    CONTRADICT -> CONTRADICTED
    NOINFO     -> UNSUPPORTED   (the cited abstracts don't settle the claim)
There is no gold PARTIAL; the Critic may still predict it, and the metrics in
run_eval decide how to count it.

FEVER is left out for now: its evidence is Wikipedia sentences, so it needs a
Wikipedia dump to build the same claim + full-page inputs.
"""
import argparse
import io
import json
import random
import tarfile
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from schemas import Claim, Evidence

URL = "https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz"
OUT = Path(__file__).parent / "datasets" / "claims" / "scifact_dev.jsonl"

GoldLabel = Literal["SUPPORTED", "UNSUPPORTED", "CONTRADICTED"]
LABEL_MAP: dict[str, GoldLabel] = {
    "SUPPORT": "SUPPORTED",
    "CONTRADICT": "CONTRADICTED",
    "NOINFO": "UNSUPPORTED",
}

# Evidence needs a retrieval time; a constant keeps loaded examples identical between runs.
RETRIEVED_AT = datetime(2020, 5, 1, tzinfo=timezone.utc)


@dataclass
class ClaimExample:
    """One Critic input with its answer: pass claim + evidence to judge_claims, compare with gold."""
    claim: Claim
    evidence: dict[str, Evidence]
    gold: GoldLabel


def scifact_label(raw_claim: dict) -> str:
    """SUPPORT / CONTRADICT / NOINFO for a SciFact claim. No evidence at all means NOINFO."""
    labels = {e["label"] for sets in raw_claim["evidence"].values() for e in sets}
    if not labels:
        return "NOINFO"
    if len(labels) > 1:
        raise ValueError(f"SciFact claim {raw_claim['id']} has mixed labels {sorted(labels)}")
    return labels.pop()


def to_record(raw_claim: dict, corpus: dict[int, dict]) -> dict:
    """A self-contained row: the claim, its gold label and the full text of each cited abstract."""
    return {
        "id": f"scifact-{raw_claim['id']}",
        "claim": raw_claim["claim"],
        "label": LABEL_MAP[scifact_label(raw_claim)],
        "docs": [{"id": f"doc-{doc_id}", "title": corpus[doc_id]["title"],
                  "text": " ".join(corpus[doc_id]["abstract"])}
                 for doc_id in raw_claim["cited_doc_ids"]],
    }


def balanced_sample(records: list[dict], n: int, seed: int) -> list[dict]:
    """n records split evenly across gold labels, chosen with a fixed seed."""
    by_label: dict[str, list[dict]] = {}
    for r in records:
        by_label.setdefault(r["label"], []).append(r)
    per_label = n // len(by_label)
    short = {label: len(rs) for label, rs in by_label.items() if len(rs) < per_label}
    if short:
        raise ValueError(f"Not enough claims for {per_label} per label: {short}")
    rng = random.Random(seed)
    picked = [r for label in sorted(by_label) for r in rng.sample(by_label[label], per_label)]
    return sorted(picked, key=lambda r: int(r["id"].removeprefix("scifact-")))


def to_example(record: dict) -> ClaimExample:
    evidence = {d["id"]: Evidence(id=d["id"], url=f"scifact://corpus/{d['id'].removeprefix('doc-')}",
                                  title=d["title"], published_at=None, retrieved_at=RETRIEVED_AT,
                                  text=f"{d['title']}\n\n{d['text']}", domain_score=1.0)
                for d in record["docs"]}
    # Its own sub-question per claim: judge_claims batches by sub-question, and claims
    # that share an abstract must not see each other.
    claim = Claim(id=record["id"], text=record["claim"], evidence_ids=list(evidence),
                  sub_question_id=record["id"])
    return ClaimExample(claim=claim, evidence=evidence, gold=record["label"])


def load_examples(path: Path = OUT, limit: int | None = None) -> list[ClaimExample]:
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    return [to_example(json.loads(line)) for line in lines[:limit]]


def download() -> tuple[list[dict], dict[int, dict]]:
    """Dev claims and corpus, read straight from the release tarball without extracting it."""
    with urllib.request.urlopen(URL, timeout=60) as resp:
        blob = resp.read()
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        def read(name: str) -> list[dict]:
            f = tar.extractfile(f"data/{name}")
            return [json.loads(line) for line in f.read().decode().splitlines() if line.strip()]
        claims, corpus = read("claims_dev.jsonl"), read("corpus.jsonl")
    return claims, {d["doc_id"]: d for d in corpus}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--n", type=int, default=99, help="claims to keep, split evenly across labels")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args(argv)

    claims, corpus = download()
    records = balanced_sample([to_record(c, corpus) for c in claims], args.n, args.seed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(r) + "\n" for r in records))

    counts: dict[str, int] = {}
    for r in records:
        counts[r["label"]] = counts.get(r["label"], 0) + 1
    print(f"Wrote {len(records)} claims to {args.out}: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
