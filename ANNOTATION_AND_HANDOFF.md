# Annotation and Handoff

## Human annotation

Read the post as a viewer would see it, including its own caption, alt text, quoted post and visible media. Record a short rationale and the source of any corroborating evidence. Annotate without seeing the prototype's prediction, detector score or the other reviewer’s answer.

1. Record media provenance as supported synthetic, supported authentic or unknown. A fact-check or traceable original can corroborate provenance. An unexplained model score or a missing credential is weak evidence.
2. Record presentation as a claim of authenticity, explicit disclosure, contextualized use, or unclear. Check what information survived the repost. A disclosure in an unavailable original does not inform someone seeing the new post. Document whether the surrounding context materially changes the meaning.
3. Assign the reference label using the rules below. Independently mark whether context or provenance is uncertain enough to warrant manual review. Keep evidence and annotator rationales in a private worksheet if the source contains identifying information.

| Reference label | Annotation rule |
|---|---|
| `ai-disclosed` | The author clearly discloses synthetic imagery in the visible post or alt text, without contradicting the disclosure. |
| `likely-synthetic` | The post presents the image as authentic evidence and independent evidence supports a synthetic-media warning. No human confirmation outcome is supplied at this stage. |
| `confirmed-deceptive` | A human reviewer corroborates both synthetic origin and materially misleading presentation. Evaluate routing from a separate pre-review snapshot with the verdict field blank. |
| Empty | Includes authentic imagery, clear parody or debunking, no image and cases with insufficient warning evidence. Still record whether to review. |

Start with two independent reviewers on 20–30 varied posts. Compare decisions and resolve disagreements together or with a third reviewer. Record the initial agreement, any rubric changes and the adjudication rule. Keep candidates from the same media lineage in the same split. Group clips, crops and context-changing reposts with their source media. For final evaluation, vary both the images and captions across cases.

## CSV interface

`post_id` is unique. `split` is `dev` or `test`. `source_type` records provenance and `media_group` groups related images. `scenario` is reserved for error slices. `text`, `alt_text` and `quote_text` capture the visible text.

`has_image` and `known_image_match` are 0 or 1. `synthetic_score` is an upstream score in [0, 1] or blank. `review_verdict` is blank until the review stage, then `cleared` or `deceptive`. Where pre-review examples are evaluated, keep `review_verdict` blank and score warning and queue behavior against their corresponding references. `expected_label` is the adjudicated reference label, or blank. The classifier never reads `expected_label`, `scenario` or `media_group`.

## Suggested team handoff

- **August — annotation and policy testing.** Start with the rubric above. Review the known error slices and the matched-image triplets in the fixtures. Coordinate the blinded pilot once someone else is available to annotate.
- **Lisa — evidence and test data.** Gather traceable public examples, including a repost or quote-post where context changes. Supplement with diverse controlled examples if real cases are scarce. Record source, sampling method and independent evidence. Keep synthetic and real results visible as distinct test slices.
- **Anuradha — integration and metrics.** Attach a real image-signal provider and validate it. Replace simulated hash matches with observed matches and record how the distance cutoff was selected. Report per-label mistakes, review queue load and runtime for the full pipeline. Keep the final test set out of threshold selection.
- **Sahithya — review and appeals.** Use `review_required` to identify queued cases. Record evidence, final reviewer verdict and how a wrong warning could be corrected. Compare how often journalists, artists and satirists receive incorrect warnings. A live system should explain the warning and make correction possible.

For the report and video, use a real case or a clearly identified controlled example to motivate the policy. Demo the same-image triplet, run the evaluator live and show one false positive and one false negative. Explain the precision/recall trade-off and the workload the queue creates. All four members need to speak in the recording. The two-page report, slides and recording remain team deliverables.
