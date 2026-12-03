# Image-signal integration and real-post pilot

Scope agreed by the team: the 150 synthetic test fixtures plus the 8 real Bluesky posts (R01–R08) as a
small pilot. August's adjudicated labels (`evidence/adjudicated.csv`) mark R04 and R05 out of scope (no
direct image), so the pilot evaluates 6 image posts: 3 `likely-synthetic`, 3 no label.

Reproduce the reported classifier results offline from the repository root:

```sh
python3 policy_proposal_labeler.py --mode all --threshold 0.80
python3 policy_proposal_labeler.py --data real_data.csv --split test --mode all --threshold 0.80 --signals evidence/signals/signals.csv
```

For a fresh online run, use a separate working copy and `DETECTOR_MODEL=Smogy/SMOGY-Ai-images-detector bash run_pilot.sh`. It requires the dependencies in `RUN_REAL_DATA.md` and may overwrite saved outputs.

## 1. Labeler modes

| Mode | What decides | Source |
|---|---|---|
| `baseline` | Image signals only (detector score or known-fake match) | August's prototype |
| `context` | Image signal **and** explicit authenticity wording ("breaking", "actual photo") | August's prototype |
| `layered` | Assignment 2 design: context-aware disclosure and debunk checks, followed by known-fake match or detector evidence; uncertain cases may enter review | Added 30 Nov |

`layered` differs from `context` in two ways: it treats "AI-generated" as a creator disclosure only when no
debunk wording ("fake", "fact-check", "purporting", "hoax", …) is present, and it warns on a strong image
signal whenever the post neither discloses nor debunks, instead of requiring authenticity keywords.
The default CLI mode is `both` (baseline and initial context). Use `--mode all` for all three modes. The initial context results remain available for comparison with August's recorded slides.

## 2. Results

| | baseline | context | **layered** |
|---|---:|---:|---:|
| 150 synthetic tests: exact-label accuracy | 40.0% | 80.0% | **86.7%** |
| Synthetic: warning precision / recall | 27.3% / 75% | 66.7% / 50% | **75.0% / 75%** |
| Synthetic: review queue | 0 | 50 | 70 |
| 6 real pilot posts labeled correctly | 5 | 0 | **6** |

Real pilot, layered mode with SMOGY detector scores (`results/pilot_table.md`):

| Case | Annotators | Detector | Layered decision |
|---|---|---:|---|
| R01 footballer tribute presented as real | likely-synthetic | 0.99 | likely-synthetic |
| R02 AFP journalist debunks the image | none | 0.79 | none (debunk context) |
| R03 debunk of a circulating image | none | 1.00 | none + review (debunk, strong signal) |
| R06 journalistic context | none | 0.00 | none |
| R07 image presented as real | likely-synthetic | 1.00 | likely-synthetic |
| R08 image presented as real | likely-synthetic | 0.92 | likely-synthetic |

The baseline warned the R03 debunk too; only the layered design separates presentation from content.

Caveats for the report: six posts is a small pilot, so it is reported case by case. The layered rules were
written after the first pilot run showed the keyword rules failing, so these six posts are not a fully
independent test; a fresh set of posts is the next step. No reference images were collected for these
posts, so hash matching was not exercised in the pilot.

## 3. Cost (real, from `pilot_cold_fetch/` and `pilot_with_detector/`)

| Stage | Cost |
|---|---|
| Post capture | about 2 API requests per post |
| Image download | 1.17 requests per post; median 875 ms per image cold (0.1 s when CDN-cached); 492 KiB total |
| pHash | about 6 ms per image |
| SMOGY detector (CPU) | median 197 ms per image after loading; first image includes model load (3.3 s) |
| Rule decision | 10–20 µs per post, no network |
| Peak memory | 105 MiB without detector, 1.4 GiB with the detector model loaded |

## 4. Hash-threshold calibration (method check on 12 real photographs, not Bluesky)

| Edit | v1 matched at cutoff 19 | v2 (trim borders) |
|---|---:|---:|
| Resize 50% / JPEG q40 / brightness +20% | 12/12 each | 12/12 each |
| Screenshot-style border | 8/12 | **12/12** |
| Crop 5% each side | 10/12 | 10/12 |
| Crop bottom 12% | 8/12 | 9/12 |
| Mirror (known blind spot) | 0/12 | 0/12 |

Among the 7 real pilot images the closest different pair is distance 26, above the cutoff of 18: no false
matches.

## Code changes

- `evidence/compute_signals.py` (new): refs, calibrate, compute, build-eval (`--allow-missing-hash`), pilot-report.
- `evidence/explain_post.py` (new): step-by-step trace of one decision (layered mode by default).
- `policy_proposal_labeler.py`: `layered` mode (`--mode layered` or `all`); `#aiart`/`#aigenerated` fix;
  `--signals` cost report. Default `context` results unchanged.
- `run_pilot.sh` (new), `evidence/fetch_public_posts.py` (`--candidates`).
- Tests: 35 offline (9 labeler incl. 4 layered, 6 fetch, 20 image-signal).

## Archived output file map

The files below retain their original measured data and predictions. The distinction between earlier experiments and the submitted final result is intentional.

| File (relative to repository root) | Meaning |
|---|---|
| `results.txt`, `predictions.csv`, `results/synthetic_results.txt` | Initial synthetic baseline/context experiment (40% and 80% accuracy). |
| `results/synthetic_results_layered.txt`, `results/synthetic_predictions_layered.csv` | Final layered synthetic result (86.7% accuracy, 70/150 review queue). |
| `results/pilot_predictions_layered.csv` | Earlier layered pilot with no strong detector evidence for the three warning cases (3/6 agreement); not the final predictions. Retained for iteration history. |
| `results/pilot_results_all_modes.txt`, `results/pilot_predictions.csv`, `results/pilot_table.csv`, `results/pilot_table.md` | Final SMOGY-based pilot. Layered predictions agree with all six in-scope reference labels. |
| `real_data.csv`, `evidence/signals/signals.csv`, `evidence/signals/signals_images.csv` | Saved inputs and image-stage records used to reproduce the final pilot without rerunning the detector. |
| `results/pilot_cold_fetch/`, `results/pilot_with_detector/` | Recorded acquisition and detector-stage measurements. |
| `results/hash_calibration_demo_v1_no_trim/`, `results/hash_calibration_demo/` | Separate before/after border-trimming calibration method checks; not a reference hash bank for the pilot. |
| `results/trace_R01.txt`, `results/trace_R02.txt` | Archived decision explanations for the paired real-post example. |

The 6/6 agreement refers to label decisions, not review-flag agreement or a held-out accuracy estimate. Warning precision and recall in the synthetic table refer to `likely-synthetic`. The real-pilot hash field is untested, not a verified negative match.
