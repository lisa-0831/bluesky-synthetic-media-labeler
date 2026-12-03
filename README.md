# Group 2 Bluesky Labeler Prototype

CS 5342 Assignment 3. Anuradha Yeole (asy26), Lisa Wang (pw493), Sahithya Swaminathan (ss4478), and August Wang (zw843).

This local prototype targets deceptive synthetic imagery presented as authentic evidence about real people or events. It models image-bearing Bluesky posts, including original captions, alt text and quoted context. The command runs offline and never publishes labels.

## Reproduce the submitted results offline

Requires Python 3.9 or later. Run from the repository root. The following commands use the standard library and the supplied datasets; they do not contact Bluesky, download a model or overwrite the archived predictions.

```sh
python3 -m unittest -v
python3 -m unittest discover -s evidence -p 'test_fetch_public_posts.py' -v
python3 policy_proposal_labeler.py --mode all --threshold 0.80
python3 policy_proposal_labeler.py --data real_data.csv --split test --mode all --threshold 0.80 --signals evidence/signals/signals.csv
python3 evidence/explain_post.py R01
```

The synthetic run compares `baseline`, `context` and `layered` on 150 test posts. The final layered results are 86.7% exact-label accuracy, 75% `likely-synthetic` precision and recall, and 70/150 posts routed to review. The real-post run uses the saved SMOGY scores and reproduces 6/6 agreement with adjudicated labels in layered mode. `--signals` reports the recorded image-stage costs; it does not rerun image detection. Timings for the local rule stage may differ by machine.

Without `--mode all`, the CLI defaults to `both` (baseline and initial context only). Use `--mode layered` for the final classifier alone. If saving fresh predictions, pass a new path (e.g. `--predictions reproduced_synthetic.csv`); the CLI writes predictions for the last mode run.

To run the complete offline unit-test suite (35 test methods: 9 labeler, 6 retrieval and 20 image-signal tests), install the image dependencies first:

```sh
python3 -m pip install Pillow ImageHash
python3 -m unittest -v
python3 -m unittest discover -s evidence -p 'test_*.py' -v
```

## Files

| File | Contents |
|---|---|
| `policy_proposal_labeler.py` | Classification, review routing and evaluation CLI |
| `data.csv` | 45 development and 150 test fixtures for 15 recurring scenario types |
| `test_labeler.py` | 9 tests covering the initial and layered rules, review, splits and missing evidence |
| `results.txt` | Archived initial baseline/context evaluation, not the final layered results |
| `predictions.csv` | Archived initial context predictions |
| `ANNOTATION_AND_HANDOFF.md` | Annotation rubric, limitations and next steps |
| `RUN_REAL_DATA.md` | Step-by-step commands for the real-post pipeline |
| `evidence/compute_signals.py` | Real image signals: reference hashes, threshold calibration, download + pHash + detector, export to `real_data.csv` |
| `evidence/test_compute_signals.py` | 20 offline tests (mocked downloads, cache, aggregation, exclusions, calibration, hashtag fix) |
| `evidence/export_demo_photos.py` | Exports scikit-image's bundled photos for the calibration method check |
| `evidence/reference_fakes.csv` | 23 reference catalog records; original image files are not included and were not used in the real pilot |
| `evidence/new_candidates.csv`, `evidence/COLLECTION_PLAN.md` | Exploratory seeds and earlier expansion plan, not part of the submitted 8-post pilot |
| `evidence/explain_post.py` | Step-by-step trace of how the labeler decides one post (`python3 evidence/explain_post.py R01`) |
| `run_pilot.sh` | One command for the demo: tests, synthetic run, real-post pilot, case table |
| `real_data.csv`, `real_data_exclusions.csv` | Final six eligible real-post rows and the two exclusions |
| `evidence/adjudicated.csv` | Final scope decisions and reference labels for all eight candidates |
| `evidence/real_evidence_candidates.csv`, `evidence/annotation_template.csv`, `evidence/integration_template.csv` | Source evidence and annotation/integration handoff worksheets |
| `evidence/fetch_public_posts.py`, `evidence/test_fetch_public_posts.py` | Public API capture helper and six offline tests |
| `evidence/signals/` | Saved post-level and image-level SMOGY signals for the final pilot |
| `evidence/README.md`, `evidence/reference_images/README.md`, `evidence/control_images/README.md` | Evidence collection and image preparation guidance |
| `AUGUST_EVALUATION_NOTES.md` | Initial synthetic evaluation and annotation methodology |
| `results/` | Archived outputs for the initial and final experiments; see `results/RESULTS.md` for the file map |

## Real image signals

The synthetic fixtures supply simulated `synthetic_score`, `known_image_match` and reviewer verdicts. For real posts, `evidence/compute_signals.py` can download images, calculate perceptual hashes and obtain detector scores. The final real pilot uses SMOGY scores, not reference-image hash matches: the original reference images were not collected. The saved scores in `real_data.csv` and `evidence/signals/` allow offline reproduction of the policy decisions.

For a fresh end-to-end run, use a separate working copy so that newly fetched posts or scores do not overwrite the submitted evidence and results. Install Pillow, ImageHash, transformers and torch, then run:

```sh
DETECTOR_MODEL=Smogy/SMOGY-Ai-images-detector bash run_pilot.sh
```

This requires internet access and may return different data or timings if posts or the model change. Running without `DETECTOR_MODEL` omits detector inference and is not the reported final pilot. See `RUN_REAL_DATA.md` for details and optional hash calibration.

## Results and limitations

At threshold 0.80:

| Measure | Image-only baseline | Initial context | Final layered |
|---|---:|---:|---:|
| Synthetic exact-label accuracy (150 posts) | 40.0% | 80.0% | 86.7% |
| `likely-synthetic` precision | 27.3% | 66.7% | 75.0% |
| `likely-synthetic` recall | 75.0% | 50.0% | 75.0% |
| Synthetic review queue | 0/150 | 50/150 | 70/150 |
| Real pilot label agreement (6 in-scope posts) | 5/6 | 0/6 | 6/6 |

The initial contextual rules reduced false warnings from 80 to 10 but missed 20 warnings. The layered rules recovered ten implicit-authenticity cases while retaining ten false warnings and ten missed weak-signal cases. The review queue grew to 70/150.

Two annotators initially agreed on 7/8 real cases (87.5%); six cases were included after adjudication. The six posts informed the rule revisions, so the 6/6 result is not an independent estimate of real-world accuracy. The 150 synthetic rows use simulated scores, matches and reviewer verdicts, and repeat scenario templates. Neither dataset estimates platform-wide prevalence or generalization. The reference-image hash database was not exercised in the real pilot; the separate calibration method check used 12 real photographs. See `results/RESULTS.md` for measured costs and the exact archived outputs.

Historical development sweep for the initial contextual warning (45 dev fixtures):

| Score cutoff | Warning precision | Warning recall | Review queue |
|---|---:|---:|---:|
| 0.55 | 75.0% | 75.0% | 12/45 |
| 0.70 | 66.7% | 50.0% | 15/45 |
| 0.80 | 66.7% | 50.0% | 15/45 |
| 0.92 | 100.0% | 50.0% | 18/45 |

The sweep is retained as an initial experiment, not a new threshold-selection claim for the final layered rules. The submitted comparison uses 0.80 throughout. The confirmation metric checks application of supplied reviewer verdicts; it is not a measurement of human-review accuracy. Human-review time remains a future measurement.
