# Real-world evidence and annotation handoff

## Final pilot status

The collection notes below document the original November 28 evidence handoff, before independent annotation and detector integration. The final adjudicated labels are in `adjudicated.csv`; six posts were included and R04/R05 were excluded. The final SMOGY image signals are in `signals/` and the runnable pilot is `../real_data.csv`. The final layered classifier agrees with all six in-scope reference labels, but these cases informed rule revisions and are not an independent test. No reference-image hash matching was exercised in the pilot. See `../results/RESULTS.md` and `../README.md` for final results and offline reproduction commands. The original worksheets and collection-stage limitations below are retained as provenance, not as outstanding submission tasks.

## Scope and collection method

This is a small, purposively selected public-post sample for the CS 5342 Group 2 image-only Bluesky moderation prototype. Targeted searches for AI imagery, fact checks, and context changes were followed to public posts and independent fact-check-linked archives. We retain eight references: five candidates with external evidence about their reported image incidents (R01–R03, R07–R08), and three exploratory/boundary leads (R04–R06). This is not a representative sample or prevalence estimate. Five evidence-backed candidates does not mean five proven deceptive posts. The original 45 development and 150 test synthetic fixtures are unchanged.

## Live API capture and verification

On November 28, 2026 (US Pacific; November 29 UTC), Lisa successfully retrieved all eight public post records using `fetch_public_posts.py` with TLS verification enabled and the locally installed certifi CA bundle. The supplied capture ran from 05:48:58 to 05:49:00 UTC. All eight records have an AT URI, CID, createdAt timestamp, and full record text (some displayed link strings are shortened by Bluesky). Six posts contain direct image attachments, totaling seven image URLs. All seven alt fields were captured: six empty and one nonempty (R06). R04 is an external-link embed and R05 is a native quote with available quoted text; neither has a direct image. The remaining seven records contain no native quote reference. This does not establish the absence of separate repost or reply history. Image bytes, visual watermarks, quoted media and hash matches have not been verified. The API fields and exact input text were copied from the successful local capture into the private-team worksheets; the raw capture directory remains ignored.

The API resolves earlier uncertainties about post availability and embed type. It does not independently verify the underlying image or a user's intent. External source claims below are retained from the earlier source audit; the final capture audit checks record fields rather than redoing external fact checks. No detector score, image match, human verdict, or adjudicated ground truth is supplied.

| Case | Source and use | Remaining checks |
|---|---|---|
| R01 | [AFP](https://factcheck.afp.com/doc.afp.com.B7F23NT), [archive](https://perma.cc/T2XJ-3R6B). Direct image; possible misleading football tribute framing. | Inspect image and visible context; adjudicate. |
| R02 | [AFP](https://factcheck.afp.com/doc.afp.com.B7F23NT). Two direct images and explicit debunking. | Identify relevant attachment(s); compare R01/R02. |
| R03 | [Full Fact](https://fullfact.org/online/picture-assad-tucker-carlson-moscow-ai/). Direct image and explicit debunking. | Inspect attachment; cropped watermark variants documented outside Bluesky, not a verified native repost. |
| R04 | [Cited X source](https://x.com/TimeGlitchPro/status/2091732823539367993). External link only. | Source relationship unverified; not a direct-image case. |
| R05 | Native quote confirmed by AT URI and quoted text in worksheets. Skeptical discussion of reportedly AI-generated band. | Inspect quoted media if policy includes it; no established disclosure loss or deception. |
| R06 | [Platformer](https://www.platformer.news/fake-uber-eats-whisleblower-hoax-debunked/). Direct image and alt text about a reported watermark check on a fabricated badge. | Alt text is not proof the attached image is the badge; inspect actual media and scope. |
| R07 | [AFP](https://factcheck.afp.com/doc.afp.com.A8WU9CQ), [archive](https://perma.cc/J6PW-MTK6), [source video archive](https://perma.cc/875B-SEZF). Reported AI-assisted parody derivative framed as a news photo. | Check attachment and whether AI-assisted edits are in scope. Cross-platform context shift, not a native repost or proven removal of explicit disclosure. |
| R08 | [AFP](https://factcheck.afp.com/doc.afp.com.84RQ8ZQ), [archive](https://perma.cc/BN4F-R9ME). Direct image, ambiguous caption. | Inspect actual image and visible watermark; adjudicate presentation. |

R01/R02 share a reported media lineage, not an established identical-image hash; keep them in the same split if used. A verified native repost that loses an original explicit AI disclosure remains missing. The sample also lacks a verified authentic-image control and creator self-disclosure case. Use existing synthetic controls separately; do not present them as observed real posts.

## Files and handoff

- `real_evidence_candidates.csv`: source-of-record worksheet with external evidence, provisional hypotheses, record identity and retrieval status. **Do not show proposed labels or scenario names to blinded reviewers.** `none` is provisional no warning; `pending` is unresolved. `caption_excerpt` now contains the full API record text, as identified by `caption_status` (legacy field name retained).
- `annotation_template.csv`: neutral source inputs, including captured text, alt arrays, direct image URLs, quoted text, source references and empty reviewer fields. August and Sahithya should make separate copies, inspect actual media and evidence, and annotate without seeing one another's answers or model scores/predictions. Record scope (`in_scope`, `out_of_scope`, `pending`), provenance, presentation, reference label (`none` for explicit no label; `pending` for unresolved), separate review decision, evidence and rationale. Record initial agreement and adjudicate differences. Eight references alone are not the suggested 20–30 post pilot; supplement with separately identified synthetic fixtures if appropriate. Source evidence may be consulted for provenance, but do not consult the candidate hypotheses.
- `integration_template.csv`: populated staging data with exact caption and quote text, flattened alt text plus original alt arrays, direct image URLs and record identity. `has_image=1` indicates own-image attachment presence, not verified scope or synthetic origin. R04/R05 have no direct image; `has_image` is intentionally blank pending final policy/scope handling. All `split`, `known_image_match`, `synthetic_score`, `review_verdict` and `expected_label` fields remain blank. Every row is marked `evaluation_eligible=no`. This worksheet is intentionally not runnable and must not be appended to `data.csv`.
- `fetch_public_posts.py`: read-only public API helper (Python 3.9+, standard library, no credentials). Retrieves record text, identifiers, own-image URLs and alt text, quote reference/text. Does not download image bytes or inspect quoted media. No labels are published.
- `test_fetch_public_posts.py`: six offline mocked-response tests. Lisa's local run passed these and the original five labeler unit tests; the successful live capture is separate evidence.

From the repository root:

```sh
python3 -m unittest -v
python3 -m unittest discover -s evidence -p 'test_fetch_public_posts.py' -v
python3 evidence/fetch_public_posts.py
```

If Python encounters a CA verification error and `certifi` is installed, the following command resolved it on Lisa's Mac without disabling verification:

```sh
SSL_CERT_FILE="$(python3 -m certifi)" python3 evidence/fetch_public_posts.py
```

The helper writes a new `evidence/local_capture/<UTC timestamp>/post_snapshots.csv`. It exits nonzero if zero records are retrieved, preserving failure statuses. No retrieved record means unknown, not a negative case. Official API reference: https://endpoints.bsky.app/.

## Integration and scoring gate

Anuradha: inspect the actual target images at the supplied URLs, retain detector name/version and input identity, and document multi-image aggregation. Do not substitute fact-check screenshots or link previews for original media; exclude unsuitable attachments or explain how they are handled. Record observed hash comparisons; `0` means comparison found no match, not unattempted. Do not assume the seven URLs are seven synthetic images. August and Sahithya: independently annotate and adjudicate; exclude unresolved or out-of-scope cases from scored evaluation and report exclusions. Translate an adjudicated `none` to an empty evaluator label only at export; never treat `pending` or an unfilled field as no warning. Keep pre-review `review_verdict` blank. Group related media before splitting and avoid tuning on held-out test data. Export eligible rows into a separate real-world CSV after completing required fields. Report real and synthetic results separately; do not claim real-world accuracy from this evidence sample alone. R01/R07 are useful implicit-authenticity stress cases, while R02/R03 are debunking-context controls, but these are hypotheses, not final labels.

## Suggested report text

We purposively collected eight public Bluesky post references using targeted searches and fact-check-linked archives. Public API retrieval recovered all eight records, including six posts with direct images (seven image URLs) and one native quote-post. Five references had external evidence about their reported image incidents, while three were retained as exploratory or boundary cases. The sample includes possible misleading presentation, debunking, ambiguous framing and cross-platform context change. Related records were grouped by reported media lineage and kept separate from synthetic fixtures. Image-level verification, independent annotation and detector-based evaluation are subsequent steps. This sample does not estimate platform prevalence or population-level accuracy.

## Privacy

Use these worksheets only in a confirmed private team repository or equivalent approved private team storage. They include public post text, stable record identifiers, and media URLs for annotation and integration. Do not publish raw captures, image bytes, reviewer sheets, or user-level accusations. Open CSVs as text when importing into spreadsheets. Public availability is not blanket permission to republish. If the repository must become public, review and minimize these materials first. No live moderation action is taken.
