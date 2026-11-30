# Running the labeler on real Bluesky posts

**Quick path for the 8-post pilot:** `./run_pilot.sh` runs every step below in order, using August's
`evidence/adjudicated.csv` and no reference images. Add `DETECTOR_MODEL=<model-id>` for detector scores
(for example `Smogy/SMOGY-Ai-images-detector`; needs `transformers` and `torch`).

These steps replace the simulated `synthetic_score` and `known_image_match` with values computed
from real images. Run them from the repository root on a machine with internet access.
The labeler's rules (`moderate_post`) are unchanged, so any change in results comes from real signals.

## 0. Install

```sh
python3 -m pip install Pillow ImageHash
# Only for the Hugging Face detector:
python3 -m pip install transformers torch
```

If Python reports a certificate error, prefix network commands with
`SSL_CERT_FILE="$(python3 -m certifi)"` (see `evidence/README.md`).

## 1. Capture posts

Add candidate posts to `evidence/new_candidates.csv` (same columns as
`real_evidence_candidates.csv`; see `evidence/COLLECTION_PLAN.md`), then:

```sh
python3 evidence/fetch_public_posts.py
```

This writes `evidence/local_capture/<timestamp>/post_snapshots.csv`. Later steps use the newest capture.

## 2. Build the hash database

Save the original image for each row of `evidence/reference_fakes.csv` as
`evidence/reference_images/F01.jpg`, `F02.png`, ... (see the README in that folder), then:

```sh
python3 evidence/compute_signals.py refs
```

## 3. Choose the Hamming threshold

Put authentic photos, including look-alikes, in `evidence/control_images/`, then:

```sh
python3 evidence/compute_signals.py calibrate
```

This writes `evidence/signals/calibration_summary.txt` (distances, match rates per edit type) and
`calibration.json`, which `compute` reads. Do not use test-split posts here.

## 4. Compute signals

Pick one detector:

```sh
# Hash matching only
python3 evidence/compute_signals.py compute

# Hugging Face model (record the model id; check its card for which generators it was trained on)
python3 evidence/compute_signals.py compute --detector hf --hf-model <model-id> [--ai-label <label>]

# Scores obtained elsewhere (e.g. Hive's web demo), one row per image_url or case_id
python3 evidence/compute_signals.py compute --detector scores-csv --scores-csv evidence/detector_scores.csv
```

Outputs in `evidence/signals/`: `signals.csv` (one row per post), `signals_images.csv` (one row per
image) and `compute_summary.txt` (requests, bytes, per-stage time, peak memory). Images are cached in
`evidence/media_cache/` (gitignored), so reruns make no requests. `--offline` forbids network use;
`--refresh` re-downloads.

A blank `known_image_match` means no evidence (download or decode failed); `0` is written only after an
actual comparison. Multi-image posts take the smallest distance and the highest score.

## 5. Annotate and adjudicate

```sh
# The pilot already has evidence/adjudicated.csv. For new posts: python3 evidence/compute_signals.py init-adjudication
```

After blind double annotation (rubric in `ANNOTATION_AND_HANDOFF.md`), fill one adjudicated row per post:
`split` (`dev`/`test`, whole `media_group` in one split), `scope_decision` (`in_scope`/`out_of_scope`/`pending`),
`reference_label` (`none`, `ai-disclosed`, `likely-synthetic`, `confirmed-deceptive` or `pending`).

## 6. Export and evaluate

```sh
python3 evidence/compute_signals.py build-eval            # add --allow-missing-hash without reference images
python3 policy_proposal_labeler.py --data real_data.csv --split dev --threshold 0.6 --signals evidence/signals/signals.csv
# repeat on dev for a few thresholds, pick one, then run test once:
python3 policy_proposal_labeler.py --data real_data.csv --split test --threshold <chosen> \
  --signals evidence/signals/signals.csv --predictions results/real_predictions.csv
```

`build-eval` writes `real_data.csv` and `real_data_exclusions.csv` (posts left out, with reasons:
pending, out of scope, no image signal). It refuses to run if a media group spans dev and test.
Report real and synthetic results separately.

## Tests

```sh
python3 -m unittest -v
python3 -m unittest discover -s evidence -p 'test_*.py' -v
```
