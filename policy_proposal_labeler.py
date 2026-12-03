"""Offline Bluesky labeler prototype for CSV post snapshots (Python 3.9+)."""

import argparse
import csv
import re
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import tracemalloc


# Hashtags sit outside the leading \b: "\b#" can never match after a space.
DISCLOSURE = re.compile(
    r"(?:\b(?:ai[- ]generated|made with ai|synthetic image)\b|(?<!\w)#ai(?:art|generated)\b)", re.I
)
CONTEXT = re.compile(r"\b(?:satire|parody|debunk(?:ed|ing)?|fact[- ]check|for illustration)\b", re.I)
AUTHENTICITY = re.compile(
    r"\b(?:breaking|actual photo|real photo|unedited|official photo|proof|never altered)\b", re.I
)
LABELS = ("ai-disclosed", "likely-synthetic", "confirmed-deceptive")
# Layered mode (Assignment 2 architecture): wider debunk/satire vocabulary than CONTEXT.
DEBUNK = re.compile(
    r"\b(?:fact[- ]?check(?:ed|ing)?|debunk(?:ed|ing)?|satire|satirical|parody|fake|fabricated|false(?:ly)?|hoax|"
    r"misleading|doctored|manipulated|purport(?:s|ed|ing)?|not real|isn'?t real|not authentic|for illustration)\b",
    re.I,
)
REVIEW_LOW = 0.5


def moderate_layered(post, threshold=0.8):
    """Three-layer decision from the Assignment 2 proposal.

    Layer 1 disclosure -> ai-disclosed. Context check: debunks and satire are never warned.
    Layer 3 known-fake hash match -> likely-synthetic + review (a reviewer may confirm).
    Layer 2 detector score >= threshold with no disclosure or debunk -> likely-synthetic.
    Uncertain scores or explicit authenticity claims without strong evidence -> review only.
    """
    if post["has_image"] == "0":
        return "", False, "Image required"
    if post["review_verdict"] == "deceptive":
        return "confirmed-deceptive", False, "Human-confirmed deceptive presentation"
    own = " ".join((post["text"], post["alt_text"]))
    score = float(post["synthetic_score"]) if post["synthetic_score"] else None
    matched = post["known_image_match"] == "1"
    strong = matched or (score is not None and score >= threshold)
    debunk = bool(DEBUNK.search(own) or DEBUNK.search(post["quote_text"]) or DISCLOSURE.search(post["quote_text"]))
    if DISCLOSURE.search(own) and not debunk and not AUTHENTICITY.search(own):
        return "ai-disclosed", False, "Layer 1: the poster discloses AI use"
    if post["review_verdict"] == "cleared":
        return "", False, "Human review cleared the warning"
    if debunk:
        return "", strong, "Context: the post debunks or satirizes the image" + ("; match sent to review" if strong else "")
    if matched:
        return "likely-synthetic", True, "Layer 3: image matches a fact-checker-confirmed fake; reviewer can confirm"
    if strong:
        return "likely-synthetic", False, "Layer 2: high AI-image score, no disclosure or debunk context"
    if (score is not None and score >= REVIEW_LOW) or AUTHENTICITY.search(own):
        return "", True, "Layer 2: uncertain image signal; manual review"
    return "", False, "No strong image evidence"


def moderate_post(post, threshold=0.8, baseline=False):
    """Return (label, review_required, reason) without using evaluation fields."""
    if post["has_image"] == "0":
        return "", False, "Image required"
    score_value = post["synthetic_score"]
    score = float(score_value) if score_value else None
    matched = post["known_image_match"] == "1"
    strong = matched or (score is not None and score >= threshold)
    if baseline:
        return ("likely-synthetic" if strong else ""), False, "Image signals only"

    own_text = " ".join((post["text"], post["alt_text"]))
    if post["review_verdict"] == "deceptive":
        return "confirmed-deceptive", False, "Human-confirmed deceptive presentation"
    if DISCLOSURE.search(own_text) and not AUTHENTICITY.search(own_text):
        return "ai-disclosed", False, "Apparent disclosure in post or alt text"
    if post["review_verdict"] == "cleared":
        return "", False, "Human review cleared the warning"
    authentic = bool(AUTHENTICITY.search(own_text))
    protected = bool(CONTEXT.search(own_text))
    quote_context = bool(DISCLOSURE.search(post["quote_text"]) or CONTEXT.search(post["quote_text"]))
    if strong and authentic and not protected and not quote_context:
        return "likely-synthetic", matched, "Strong image signal and apparent authenticity claim"
    if matched or (authentic and (strong or score is None or score >= 0.5)):
        return "", True, "Media match or uncertain/contradictory contextual evidence"
    return "", False, "Insufficient evidence for an automated warning"


def read_posts(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    seen = set()
    for row in rows:
        post_id = row["post_id"]
        if not post_id or post_id in seen:
            raise ValueError(f"Missing or duplicate post ID {post_id!r}")
        seen.add(post_id)
        if row["has_image"] not in {"0", "1"} or row["known_image_match"] not in {"0", "1"}:
            raise ValueError(f"Invalid binary signal in {post_id}")
        if row["review_verdict"] not in {"", "cleared", "deceptive"}:
            raise ValueError(f"Invalid review verdict in {post_id}")
        score = row["synthetic_score"]
        if score and not 0 <= float(score) <= 1:
            raise ValueError(f"Score outside [0, 1] in {post_id}")
    return rows


def ratio(numerator, denominator):
    return f"{numerator / denominator:.1%}" if denominator else "n/a"


def binary_metrics(results, label):
    counts = Counter((row["expected_label"] == label, row["predicted_label"] == label) for row in results)
    tp, fp = counts[True, True], counts[False, True]
    fn, tn = counts[True, False], counts[False, False]
    return (
        f"TP={tp} FP={fp} FN={fn} TN={tn}  "
        f"accuracy={ratio(tp + tn, len(results))} precision={ratio(tp, tp + fp)} "
        f"recall={ratio(tp, tp + fn)}"
    )


def signal_costs(path, post_ids):
    """Per-post cost of the image-signal stage, read from evidence/compute_signals.py output."""
    wanted = set(post_ids)
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        rows = [r for r in csv.DictReader(source) if r["case_id"] in wanted]
    if not rows:
        return f"  image-signal stage: no rows in {path} for these posts"

    def stat(field):
        values = sorted(float(r[field] or 0) for r in rows)
        p95 = values[min(len(values) - 1, round(0.95 * (len(values) - 1)))]
        return f"median={median(values):.1f} p95={p95:.1f}"

    requests = sum(int(r["network_requests"] or 0) for r in rows)
    cache = sum(int(r["cache_hits"] or 0) for r in rows)
    kib = sum(int(r["bytes_downloaded"] or 0) for r in rows) / 1024
    detectors = sorted({r["detector_name"] for r in rows if r["detector_name"]})
    return (
        f"  image-signal stage ({len(rows)} posts, detector={', '.join(detectors) or 'n/a'}):\n"
        f"    ms per post fetch {stat('fetch_ms')} | hash {stat('hash_ms')} | detect {stat('detect_ms')}\n"
        f"    network requests={requests} ({requests / len(rows):.2f}/post) cache hits={cache} downloaded={kib:.0f} KiB"
    )


def run(posts, mode, threshold, signals=None):
    results = []
    timings = []
    tracemalloc.start()
    for post in posts:
        start = perf_counter_ns()
        if mode == "layered":
            label, review, reason = moderate_layered(post, threshold)
        else:
            label, review, reason = moderate_post(post, threshold, mode == "baseline")
        timings.append(perf_counter_ns() - start)
        results.append({
            "post_id": post["post_id"], "scenario": post["scenario"],
            "expected_label": post["expected_label"], "predicted_label": label,
            "review_required": review, "reason": reason,
        })
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    exact = sum(row["expected_label"] == row["predicted_label"] for row in results)
    queued = sum(row["review_required"] for row in results)
    print(f"{mode} | n={len(posts)} threshold={threshold:.2f} exact-label accuracy={ratio(exact, len(posts))}")
    for label in LABELS:
        print(f"  {label}: {binary_metrics(results, label)}")
    print(f"  review queue={queued}/{len(posts)} | median decision={median(timings)/1000:.1f} µs")
    print(f"  peak traced allocations={peak/1024:.1f} KiB | rule-stage network requests=0")
    if signals:
        print(signal_costs(signals, [post["post_id"] for post in posts]))
    errors = Counter(
        (row["scenario"], row["expected_label"] or "(none)", row["predicted_label"] or "(none)")
        for row in results if row["expected_label"] != row["predicted_label"]
    )
    for (scenario, expected, predicted), count in sorted(errors.items()):
        print(f"  {count:3}  {scenario}: {expected} -> {predicted}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(__file__).with_name("data.csv"))
    parser.add_argument("--split", choices=("dev", "test"), default="test")
    parser.add_argument("--mode", choices=("baseline", "context", "layered", "both", "all"), default="both")
    parser.add_argument("--threshold", type=float, default=0.8)
    parser.add_argument("--predictions", type=Path, help="Write per-post decisions for the last mode")
    parser.add_argument("--signals", type=Path,
                        help="evidence/signals/signals.csv, to report image-signal stage costs")
    args = parser.parse_args()
    if not 0 <= args.threshold <= 1:
        parser.error("--threshold must be in [0, 1]")
    try:
        posts = [row for row in read_posts(args.data) if row["split"] == args.split]
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))
    if not posts:
        parser.error(f"No rows for split {args.split}")
    modes = {"both": ("baseline", "context"), "all": ("baseline", "context", "layered")}.get(args.mode, (args.mode,))
    for mode in modes:
        results = run(posts, mode, args.threshold, args.signals)
    if args.predictions:
        with args.predictions.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=list(results[0]))
            writer.writeheader()
            writer.writerows(results)


if __name__ == "__main__":
    main()
