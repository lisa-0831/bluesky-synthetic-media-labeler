#!/usr/bin/env bash
# End-to-end demo: tests, synthetic evaluation, then the real-post pilot.
# Usage:  DETECTOR_MODEL=Smogy/SMOGY-Ai-images-detector ./run_pilot.sh   (recommended)
#         bash run_pilot.sh                  (no detector; not the reported final pilot)
# Fresh runs may overwrite saved outputs. Use a separate copy; see README for offline reproduction.
# Recording:  PAUSE=1 SKIP_FETCH=1 DETECTOR_MODEL=... ./run_pilot.sh
# Optional: AI_LABEL=<label> if the model's AI class is not named artificial/ai/fake/synthetic.
#           THRESHOLD=0.80 (score cutoff for the warning; same as the synthetic run).
set -euo pipefail
cd "$(dirname "$0")"
THRESHOLD="${THRESHOLD:-0.80}"
mkdir -p results

# PAUSE=1 waits for Enter before each step (for narrating a recording).
step() {
  if [ "${PAUSE:-0}" = "1" ]; then read -r -p "[Enter] $1 " _; fi
  printf '\n==== %s ====\n' "$1"
}

step "1. Unit tests"
python3 -m unittest
python3 -m unittest discover -s evidence -p 'test_*.py'

step "2. Synthetic evaluation (150 test fixtures)"
python3 policy_proposal_labeler.py --mode all --threshold "$THRESHOLD"

step "3. Capture the real posts (skip with SKIP_FETCH=1 to reuse the latest capture)"
if [ "${SKIP_FETCH:-0}" != "1" ]; then
  python3 evidence/fetch_public_posts.py --candidates evidence/real_evidence_candidates.csv
fi

step "4. Image signals: download, hash, detect"
DETECTOR_ARGS=()
if [ -n "${DETECTOR_MODEL:-}" ]; then
  DETECTOR_ARGS=(--detector hf --hf-model "$DETECTOR_MODEL")
  [ -n "${AI_LABEL:-}" ] && DETECTOR_ARGS+=(--ai-label "$AI_LABEL")
fi
HASH_ARGS=()
[ -f evidence/signals/calibration.json ] || HASH_ARGS=(--hamming 18)
python3 evidence/compute_signals.py compute "${DETECTOR_ARGS[@]+"${DETECTOR_ARGS[@]}"}" "${HASH_ARGS[@]+"${HASH_ARGS[@]}"}"

step "5. Join with the adjudicated labels"
python3 evidence/compute_signals.py build-eval --allow-missing-hash

step "6. Labeler on the pilot"
# Baseline (image signals only), original context rules, then the layered Assignment 2 design;
# predictions are written for the layered mode.
python3 policy_proposal_labeler.py --data real_data.csv --split test --mode all \
  --threshold "$THRESHOLD" --signals evidence/signals/signals.csv \
  --predictions results/pilot_predictions.csv

step "7. Case-by-case table"
python3 evidence/compute_signals.py pilot-report
