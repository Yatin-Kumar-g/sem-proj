"""Train and evaluate an inspectable multinomial Naive Bayes baseline."""

import csv
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent
VERSION = "nb-source-1"
TOKEN = re.compile(r"[a-zA-Z_$][\w$]*|==|=>|[.+()=\[\]]")


def tokens(code):
    return [x.lower() for x in TOKEN.findall(code)]


def train(rows):
    counts = {"review": Counter(), "routine": Counter()}
    docs = Counter()
    for row in rows:
        counts[row["label"]].update(tokens(row["code"]))
        docs[row["label"]] += 1
    return {"version": VERSION, "counts": counts, "docs": docs}


def predict(model, code):
    vocabulary = set().union(*model["counts"].values())
    features = [t for t in tokens(code) if t in vocabulary]
    likelihood = {}
    for label, counts in model["counts"].items():
        denominator = sum(counts.values()) + len(vocabulary)
        likelihood[label] = math.log(model["docs"][label]) + sum(
            math.log((counts.get(t, 0) + 1) / denominator) for t in features
        )
    odds = max(-60, min(60, likelihood["routine"] - likelihood["review"]))
    return round(1 / (1 + math.exp(odds)), 4)


def main():
    with (ROOT / "corpus.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    model = train([r for r in rows if r["split"] == "train"])
    test = [r for r in rows if r["split"] == "holdout"]
    matrix = Counter()
    for row in test:
        actual = row["label"] == "review"
        flagged = predict(model, row["code"]) >= 0.5
        matrix[("t" if actual == flagged else "f") + ("p" if flagged else "n")] += 1
    tp, fp, fn = (matrix[k] for k in ("tp", "fp", "fn"))
    model["evaluation"] = {
        "train": len(rows) - len(test),
        "holdout": len(test),
        "confusion": {k: matrix[k] for k in ("tp", "fp", "tn", "fn")},
        "precision": round(tp / max(1, tp + fp), 3),
        "recall": round(tp / max(1, tp + fn), 3),
        "f1": round(2 * tp / max(1, 2 * tp + fp + fn), 3),
    }
    (ROOT / "model.json").write_text(json.dumps(model, indent=2, sort_keys=True) + "\n")
    print(model["evaluation"])


if __name__ == "__main__":
    main()
