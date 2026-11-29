# Real-world evidence handoff — first pass (2026-11-28)

## Scope and sampling
Purposive public web searches for Bluesky posts discussing AI-generated images, fact checks, and quote-posts. Followed AFP's archived Bluesky link and Full Fact's independent reporting. Six public post URLs are recorded: three stronger candidates and three leads. This is not a random sample or prevalence estimate. Context summaries are paraphrases, not classifier inputs.

## Key case: Iran football backpack image
R01 and R02 concern the same reported fabricated World Cup tribute image. AFP explicitly links an archive of R01 and reports image verification and inconsistencies with the real team and kit. R01 appears to present the tribute without disclosure in the retrieved caption; R02 explicitly debunks it. This is an observed contrast in presentation, not a verified direct quote/repost chain or a verified identical image hash. R03 provides independent evidence of watermark cropping on other platforms, not on Bluesky. R05 is an observed quote-post with skeptical context but uncertain image provenance. A verified native repost that removes an original disclosure remains missing.

## Review and integration
The CSV is an evidence worksheet, not the evaluator's `data.csv` schema. The candidate labels are provisional hypotheses, not adjudicated ground truth; give independent reviewers a copy without `suggested_label` or rationale that reveals the proposed label. Ask reviewers to retrieve the full post, alt text, quoted record, and actual image where available. Record the exact visible text and media presence; record detector outputs only after actual inference. Do not treat external fact checks as a supplied human `review_verdict` before routing. Use blank score when unavailable; do not claim image matches without comparison. Keep related media in one split. Keep real, controlled and synthetic test results separate. Exclude unresolved leads from scored evaluation. No raw media or private account data is included. Keep repository private and limit access to the team.

## Controlled follow-up
Use the existing synthetic same-image triplet (`context_lost`, `same_image_debunk`, `quoted_disclosure`) to demonstrate context sensitivity without falsely presenting a fictional repost as observed. If additional controlled cases are made, label them as such and retain separate metrics. The existing prototype's 195 fixtures are untouched.

## Next steps
August/Sahithya: blinded annotation and adjudication. Anuradha: retrieve image inputs from verified records, attach detector and observed match signals. Lisa/team: verify full embeds, confirm a direct disclosure-loss example if available, and finalize evaluator rows after annotation. No labels are published.
