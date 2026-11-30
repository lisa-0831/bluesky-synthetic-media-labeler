# Group 2 Bluesky Labeler Prototype

CS 5342 Assignment 3. Anuradha Yeole (asy26), Lisa Wang (pw493), Sahithya Swaminathan (ss4478), and August Wang (zw843).

This local prototype targets deceptive synthetic imagery presented as authentic evidence about real people or events. It models image-bearing Bluesky posts, including original captions, alt text and quoted context. The command runs offline and never publishes labels.

## Run the demo

Requires Python 3.9 or later. The synthetic demo uses the standard library; the real-image pipeline also needs `Pillow` and `ImageHash`. Run from this folder.

```sh
python3 -m unittest -v
python3 policy_proposal_labeler.py --split dev --mode context
python3 policy_proposal_labeler.py --predictions predictions.csv
```

The last command runs the image-signal baseline and contextual labeler on the test split. It writes the contextual decisions. Pass `--threshold` to compare score cutoffs and `--data` to run another dataset with the same schema.

## Files

| File | Contents |
|---|---|
| `policy_proposal_labeler.py` | Classification, review routing and evaluation CLI |
| `data.csv` | 45 development and 150 test fixtures for 15 recurring scenario types |
| `test_labeler.py` | Unit checks for paired context, review, split and missing evidence |
| `results.txt` | Example evaluation output with counts and local performance measurements |
| `predictions.csv` | Per-post contextual decisions and review flags for error analysis |
| `ANNOTATION_AND_HANDOFF.md` | Annotation rubric, limitations and next steps |
| `RUN_REAL_DATA.md` | Step-by-step commands for the real-post pipeline |
| `evidence/compute_signals.py` | Real image signals: reference hashes, threshold calibration, download + pHash + detector, export to `real_data.csv` |
| `evidence/test_compute_signals.py` | 20 offline tests (mocked downloads, cache, aggregation, exclusions, calibration, hashtag fix) |
| `evidence/export_demo_photos.py` | Exports scikit-image's bundled photos for the calibration method check |
| `evidence/reference_fakes.csv` | 23 fact-checker-confirmed AI images: source, detection basis, Bluesky search terms |
| `evidence/new_candidates.csv`, `evidence/COLLECTION_PLAN.md` | 3 seed posts and the plan to reach about 150 real posts |
| `run_pilot.sh` | One command for the demo: tests, synthetic run, real-post pilot, case table |
| `results/` | Pilot finding, calibration method check, synthetic rerun (see `results/RESULTS.md`) |

## Real image signals

The synthetic fixtures above supply `synthetic_score` and `known_image_match` as inputs. `evidence/compute_signals.py` computes them from the real images in captured posts instead: a perceptual-hash match against confirmed fakes, and an optional detector score. It needs `Pillow` and `ImageHash` (`transformers` and `torch` for the Hugging Face detector). For the 8-post pilot run `./run_pilot.sh` (or `DETECTOR_MODEL=Smogy/SMOGY-Ai-images-detector ./run_pilot.sh` for detector scores); `RUN_REAL_DATA.md` explains each step. Results on real posts are reported separately from the synthetic fixtures.

## Results and limitations

The provisional 0.80 cutoff illustrates how context changes outcomes. On 150 synthetic rows, exact-label accuracy rose from 40% to 80%. Warning precision rose from 27.3% to 66.7% and recall went from 75% to 50%. The contextual rules suppressed warnings on the debunking and parody fixtures. They still flagged 10 authentic images with misleading detector scores. They missed 10 implicitly framed claims and 10 cases with weak image evidence. The latter 10 entered the review queue, which contained 50 posts overall.

Development sweep for the contextual warning:

| Score cutoff | Warning precision | Warning recall | Review queue |
|---|---:|---:|---:|
| 0.55 | 75.0% | 75.0% | 12/45 |
| 0.70 | 66.7% | 50.0% | 15/45 |
| 0.80 | 66.7% | 50.0% | 15/45 |
| 0.92 | 100.0% | 50.0% | 18/45 |

Use these numbers for a reproducible prototype demo. All rows are fictional post snapshots. The image scores, hash-match flags and review verdicts are simulated inputs. Cases repeat the same scenario templates across fictional events, so these results do not estimate performance on Bluesky. The confirmation metric checks how the program applies a supplied reviewer decision. The reported timing and traced allocations cover local policy execution and result bookkeeping. A real experiment should also time image acquisition, detector inference and human review.
