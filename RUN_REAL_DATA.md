# Running the labeler on real Bluesky posts

## Reproduce the submitted pilot offline (recommended for grading)

The submission includes `real_data.csv` and saved SMOGY signals. The following standard-library commands reproduce the policy decisions without fetching posts or rerunning the detector:

```sh
python3 policy_proposal_labeler.py --mode all --threshold 0.80
python3 policy_proposal_labeler.py --data real_data.csv --split test --mode all --threshold 0.80 --signals evidence/signals/signals.csv
python3 evidence/explain_post.py R01
```

Expected final layered results: 86.7% exact-label accuracy on 150 synthetic tests, 75% warning precision and recall, 70/150 in review, and 6/6 real-pilot label agreement. The real pilot has eight captured candidates, of which six have directly attached images and were evaluated. The pilot informed rule development and is not independent. Saved image-stage costs are reported by `--signals`; new rule-stage timings can vary.

## Fresh end-to-end run (optional)

Use a separate working copy: the following pipeline can overwrite the saved signals and evaluation outputs. The final detector-based run uses `DETECTOR_MODEL=Smogy/SMOGY-Ai-images-detector bash run_pilot.sh` with the dependencies below. The script captures the original eight candidates and uses the adjudicated labels. No reference images were available in the submitted pilot. Running without a detector model does not reproduce the final detector-based result. Public posts and model outputs may change over time.

The CLI preserves the initial `context` rules and adds `layered` rules that prioritize debunking context over disclosure and allow strong image evidence without explicit authenticity wording. `--mode all` compares baseline, context and layered; the default `both` runs only baseline and context.

## 0. Install

```sh
python3 -m pip install Pillow ImageHash
# Only for the Hugging Face detector:
python3 -m pip install transformers torch
```

If Python reports a certificate error, install `certifi` if needed (`python3 -m pip install certifi`) and prefix network commands with
`SSL_CERT_FILE="$(python3 -m certifi)"` (see `evidence/README.md`). Keep TLS verification enabled.

## 1. Capture posts

For the submitted eight-post scope, explicitly select the original candidate file. The separate `new_candidates.csv` contains exploratory seeds for future expansion. Do not mix them into the reported pilot.

```sh
python3 evidence/fetch_public_posts.py --candidates evidence/real_evidence_candidates.csv
```

This writes `evidence/local_capture/<timestamp>/post_snapshots.csv`. Later steps use the newest capture.

## 2. Build the hash database (optional; not used in the submitted pilot)

Save the original image for each row of `evidence/reference_fakes.csv` as
`evidence/reference_images/F01.jpg`, `F02.png`, ... (see the README in that folder), then:

```sh
python3 evidence/compute_signals.py refs
```

## 3. Choose the Hamming threshold (optional calibration)

Put authentic photos, including look-alikes, in `evidence/control_images/`, then:

```sh
python3 evidence/compute_signals.py calibrate
```

This writes `evidence/signals/calibration_summary.txt` (distances, match rates per edit type) and
`calibration.json`, which `compute` reads. Do not use test-split posts here.

## 4. Compute signals

For the submitted pilot configuration, use the saved model ID and the original fallback Hamming cutoff (18). The cutoff does not produce matches without a reference-image database. Other detector modes are available for future experiments:

```sh
# Hash matching only
python3 evidence/compute_signals.py compute

# Model used for the reported pilot (optional --ai-label if needed)
python3 evidence/compute_signals.py compute --hamming 18 --detector hf --hf-model Smogy/SMOGY-Ai-images-detector

# Scores obtained elsewhere (e.g. Hive's web demo), one row per image_url or case_id
python3 evidence/compute_signals.py compute --detector scores-csv --scores-csv evidence/detector_scores.csv
```

Outputs in `evidence/signals/`: `signals.csv` (one row per post), `signals_images.csv` (one row per
image) and `compute_summary.txt` (requests, bytes, per-stage time, peak memory). Images are cached in
`evidence/media_cache/` (gitignored), so reruns make no requests. `--offline` forbids network use;
`--refresh` re-downloads.

A blank `known_image_match` in the signals CSV means no comparison evidence, including when no reference database is available. `0` in the signals CSV means a comparison found no match. With `build-eval --allow-missing-hash`, successfully processed images may be exported with `known_image_match=0` as a compatibility placeholder, not evidence of a negative match. Multi-image posts take the smallest distance and highest score.

## 5. Annotate and adjudicate

```sh
# The pilot already has evidence/adjudicated.csv. For new posts: python3 evidence/compute_signals.py init-adjudication
```

After blind double annotation (rubric in `ANNOTATION_AND_HANDOFF.md`), fill one adjudicated row per post:
`split` (`dev`/`test`, whole `media_group` in one split), `scope_decision` (`in_scope`/`out_of_scope`/`pending`),
`reference_label` (`none`, `ai-disclosed`, `likely-synthetic`, `confirmed-deceptive` or `pending`).

## 6. Export and evaluate

For the reported pilot (all eligible rows are in the `test` split, with no reference images):

```sh
python3 evidence/compute_signals.py build-eval --allow-missing-hash
python3 policy_proposal_labeler.py --data real_data.csv --split test --mode all --threshold 0.80 \
  --signals evidence/signals/signals.csv --predictions results/pilot_predictions.csv
python3 evidence/compute_signals.py pilot-report
```

The predictions file contains decisions from the final layered mode. A future independent experiment should use separate development and held-out test media groups for threshold selection, not tune on these six pilot cases.

`build-eval` writes `real_data.csv` and `real_data_exclusions.csv` (posts left out, with reasons:
pending, out of scope, no image signal). It refuses to run if a media group spans dev and test.
Report real and synthetic results separately.

## Tests

```sh
python3 -m unittest -v
python3 -m unittest discover -s evidence -p 'test_*.py' -v
```
