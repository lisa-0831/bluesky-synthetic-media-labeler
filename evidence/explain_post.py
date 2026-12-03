"""Explain how the labeler decides one post, step by step (Python 3.9+).

    python3 evidence/explain_post.py R02                 # a real pilot post (needs real_data.csv)
    python3 evidence/explain_post.py SIM-04-04 --data data.csv

Prints the post, its image signals, every rule check in the order moderate_post applies them,
the final label and, when available, the annotators' label. Read-only; no network.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from policy_proposal_labeler import AUTHENTICITY, CONTEXT, DEBUNK, DISCLOSURE, moderate_layered, moderate_post  # noqa: E402


def rows(path):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def found(pattern, text):
    hits = sorted({m.group(0) for m in pattern.finditer(text or "")}, key=str.lower)
    return ", ".join(f'"{h}"' for h in hits) if hits else "none"


def short(text, limit=170):
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("post_id")
    parser.add_argument("--data", type=Path, default=ROOT / "real_data.csv")
    parser.add_argument("--signals", type=Path, default=HERE / "signals" / "signals.csv")
    parser.add_argument("--adjudicated", type=Path, default=HERE / "adjudicated.csv")
    parser.add_argument("--candidates", type=Path, default=HERE / "real_evidence_candidates.csv")
    parser.add_argument("--threshold", type=float, default=0.8)
    parser.add_argument("--mode", choices=("context", "layered"), default="layered")
    args = parser.parse_args()

    post = next((r for r in rows(args.data) if r["post_id"] == args.post_id), None)
    if post is None:
        sys.exit(f"{args.post_id} not in {args.data}")
    sig = next((r for r in rows(args.signals) if r["case_id"] == args.post_id), {})
    url = next((r.get("post_url", "") for r in rows(args.candidates) if r["case_id"] == args.post_id), "")
    adj = next((r for r in rows(args.adjudicated) if r["case_id"] == args.post_id), {})

    own = " ".join((post["text"], post["alt_text"]))
    score = float(post["synthetic_score"]) if post["synthetic_score"] else None
    matched = post["known_image_match"] == "1"
    strong = matched or (score is not None and score >= args.threshold)
    label, review, reason = (moderate_layered(post, args.threshold) if args.mode == "layered"
                             else moderate_post(post, args.threshold))
    ctx = DEBUNK if args.mode == "layered" else CONTEXT

    print(f"POST {args.post_id}  ({post['source_type']})  {url}")
    print(f"  text:     {short(post['text'])}")
    print(f"  alt text: {short(post['alt_text']) or '(none)'}")
    print(f"  quoted:   {short(post['quote_text']) or '(none)'}")
    print()
    print("IMAGE SIGNALS")
    if sig:
        if int(sig.get("network_requests") or 0) == 0 and int(sig.get("cache_hits") or 0) > 0:
            fetched = "already downloaded; read from the local cache"
        else:
            fetched = (f"{int(sig.get('bytes_downloaded') or 0) // 1024} KiB, {sig.get('network_requests', 0)} requests,"
                       f" {sig.get('fetch_ms', '?')} ms")
        print(f"  images processed: {sig.get('images_hashed', '0')}/{sig.get('image_count', '0')}  ({fetched})")
        hash_text = (f"distance {sig['hamming']} to {sig['nearest_ref']} (cutoff {sig.get('hamming_threshold')})"
                     if sig.get("nearest_ref") else "not checked: no reference images for this post")
        print(f"  hash vs known fakes: {hash_text}")
        print(f"  detector score: {sig.get('synthetic_score') or 'not run'}"
              f"{'  (' + sig['detector_name'] + ')' if sig.get('synthetic_score') else ''}")
    else:
        print(f"  known_image_match={post['known_image_match']}  synthetic_score={post['synthetic_score'] or 'n/a'}"
              "  (fixture values)")
    print()
    print(f"CHECKS ({args.mode} mode, threshold {args.threshold:.2f})")
    steps = [
        ("1. Post has a direct image?", "yes" if post["has_image"] == "1" else "no -> stop: image required"),
        ("2. Human review verdict?", post["review_verdict"] or "none"),
        ("3. Disclosure words in post/alt text?", found(DISCLOSURE, own)),
        ("4. Authenticity claim words?", found(AUTHENTICITY, own)),
        ("5. Debunk / satire / fact-check words?", found(ctx, own)),
        ("6. Quoted post adds disclosure/context?",
         "yes" if DISCLOSURE.search(post["quote_text"]) or ctx.search(post["quote_text"]) else "no"),
        ("7. Strong image signal?",
         f"{'yes' if strong else 'no'}  ("
         + (f"score {score:.2f} {'>=' if score >= args.threshold else '<'} {args.threshold:.2f}" if score is not None
            else "no detector score")
         + f"; known-fake match {'yes' if matched else 'no'})"),
    ]
    for question, answer in steps:
        print(f"  {question:44} {answer}")
    print()
    print(f"DECISION: {label or '(no label)'}{'  + manual review' if review else ''}")
    print(f"  because: {reason}")
    expected = adj.get("reference_label") or ("" if "expected_label" not in post else (post["expected_label"] or "none"))
    if expected:
        verdict = "agrees" if (label or "none") == expected else "DISAGREES"
        print(f"  reference label: {expected}  -> {verdict}")


if __name__ == "__main__":
    main()
