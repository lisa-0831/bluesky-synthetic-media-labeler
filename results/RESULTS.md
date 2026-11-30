# Image-signal integration and real-post pilot

Scope agreed by the team: the 150 synthetic test fixtures plus the 8 real Bluesky posts (R01–R08) as a
small pilot. August's adjudicated labels (`evidence/adjudicated.csv`) mark R04 and R05 out of scope (no
direct image), so the pilot evaluates 6 image posts: 3 `likely-synthetic`, 3 no label.

Run everything with `./run_pilot.sh` (add `DETECTOR_MODEL=<model-id>` for detector scores). It writes
`results/pilot_table.md` and `results/pilot_predictions.csv`. Detector scores and real fetch timings
need a machine that can reach Bluesky's image CDN and Hugging Face.

## 1. Pilot run on the real posts (2026-11-30)

Captured R01–R08 from the Bluesky API (8/8 retrieved), downloaded the 7 attached images and hashed
them (`results/pilot_cold_fetch/`, `results/pilot_table.md`). Detector scores are not included yet:
the model download was blocked in the environment that produced these files.

| Cost (real, cold cache) | Value |
|---|---|
| Post capture | about 2 API requests per post (handle lookup + `getPosts`) |
| Image download | 7 requests for 6 image posts (1.17/post), 492 KiB total |
| Download time per image | median 875 ms, p95 1,101 ms (per post: median 924 ms, p95 1,573 ms) |
| pHash per image | median 6.4 ms (first image 177 ms, library warm-up) |
| Rule decision per post | about 1 µs (baseline), 19 µs (context); no network |
| Peak process memory | 105 MiB |

Among the 7 real images, the closest pair of different images is distance 26, above the cutoff of 18,
so hashing produced no false matches between pilot posts.

### Context rules on real post text

The context labeler's decisions on these 6 posts depend only on their text, so they are known before the
image signals are computed: no detector score or hash result can change them (R01, R07 and R08 could at
most be routed to review by a hash match).

| Case | Adjudicated | Context labeler | Why |
|---|---|---|---|
| R01 | likely-synthetic | no label | No explicit authenticity wording; the warning rule requires it |
| R02 | none (debunk) | ai-disclosed | Says "AI-generated"; no debunk/fact-check/satire wording |
| R03 | none (debunk) | ai-disclosed | Same |
| R06 | none (journalistic context) | ai-disclosed | Same |
| R07 | likely-synthetic | no label | No explicit authenticity wording |
| R08 | likely-synthetic | no label | No explicit authenticity wording |

Agreement: 0/6 (confirmed by the real run). The keyword rules that separated framing on the synthetic fixtures did not transfer:

- Real misleading posts imply authenticity rather than state it (0/3 use "breaking", "actual photo",
  "proof" and similar). August's synthetic error analysis already found 10 missed implicit claims; the
  pilot shows implicit framing is the norm, not an edge case.
- Real debunks use the same words as creator disclosures ("AI-generated") and none of the rule's
  context words, so they receive the informational `ai-disclosed` label instead of no label. This is the
  mildest label, but it is not what annotators chose.

These rules were not tuned on the pilot. Changing them after seeing these test outcomes would overfit
eight posts; the report should present this as an error analysis and next step (for example, a classifier
for implicit authenticity claims, and treating "AI-generated" near "fake"/"not real" as debunking).

The baseline (image signals only) does depend on the detector and is reported by `run_pilot.sh` next
to the context results. Because debunk posts attach the fake image too, a good detector should warn on
both the misleading posts and the debunks: the same trade-off the synthetic test showed.

## 2. Hash-threshold calibration: method check on real photographs

`hash_calibration_demo/` (current) and `hash_calibration_demo_v1_no_trim/` (before border trimming).
Input: 12 real photographs bundled with scikit-image, each edited 8 ways (66 different-photo pairs).
Not Bluesky data.

| Edit | v1 matched at cutoff 19 | v2 (trim borders) |
|---|---:|---:|
| Resize to 50% | 12/12 | 12/12 |
| JPEG quality 40 | 12/12 | 12/12 |
| Brightness +20% | 12/12 | 12/12 |
| Screenshot-style border | 8/12 | **12/12** |
| Crop 5% each side | 10/12 | 10/12 |
| Crop bottom 12% (watermark strip) | 8/12 | 9/12 |
| Resize + crop + JPEG | 9/12 | 10/12 |
| Mirror (known blind spot) | 0/12 | 0/12 |

pHash survives resizing, recompression and brightness (distance 0–6) but crops and screenshot borders
push distances to 13–34, overlapping different photos (closest pair: 20). Trimming uniform borders fixed
screenshots with no added false matches. With only 12 unrelated photos the cutoff is optimistic; real
look-alikes would need a lower one. The pilot has no reference images, so hash matching is reported as
"not checked" there (`build-eval --allow-missing-hash`).

## 3. Synthetic fixtures

`synthetic_results.txt`: every count, precision and recall matches the original `results.txt` and
August's recorded slides; only timings differ by machine. The `#aiart` fix does not affect the fixtures.

## Code changes

- `evidence/compute_signals.py` (new): refs, calibrate, compute, build-eval (`--allow-missing-hash`),
  pilot-report.
- `run_pilot.sh` (new): tests → synthetic run → capture → signals → join → labeler → table.
- `policy_proposal_labeler.py`: `#aiart` / `#aigenerated` now match; `--signals` reports image-stage costs.
- `evidence/fetch_public_posts.py`: `--candidates` option.
- Tests: 20 new offline tests; the original 5 labeler and 6 fetch tests still pass.
