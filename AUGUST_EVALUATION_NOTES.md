# Synthetic evaluation and annotation notes

Prepared by August Wang for Assignment 3, report sections 2.1, 2.2, 2.4 and 2.5 and presentation slides 3–4.

## Test design

The initial evaluation used 45 synthetic development posts and 150 synthetic test posts across 15 recurring scenarios. Related media groups stayed within each split. At the provisional cutoff of 0.80, we compared an image-signal baseline with the context-aware labeler. Fixtures SIM-04-04 and SIM-04-05 hold the simulated image match constant. The post presenting the image as real received a warning, while the debunking post received no warning. Both entered manual review.

## Results and error analysis

| Metric on the 150 test posts | Image-signal baseline | Context-aware labeler |
| --- | ---: | ---: |
| Exact-label accuracy | 40.0% | 80.0% |
| Warning precision | 27.3% | 66.7% |
| Warning recall | 75.0% | 50.0% |
| False warnings | 80 | 10 |

The context-aware version missed 10 implicit authenticity claims and 10 weak-signal cases. The weak-signal cases entered the review queue, which contained 50 posts overall. Its remaining false warnings came from authentic-image fixtures with high simulated scores. Image scores, match flags and reviewer verdicts were simulated. These results measure the prototype on the controlled fixtures.

Run from the repository root with `python3 policy_proposal_labeler.py`. See [results.txt](results.txt) and [predictions.csv](predictions.csv) for the initial run.

## Real-post annotation pilot

The rubric asks reviewers to record scope, media provenance, presentation, reference label and review need. Each reviewer independently assesses the eight candidates using the caption, attachment, visible quote context and linked evidence. Posts without a direct image are outside the prototype's scope. Record unresolved judgments as pending. Once both passes are complete, compare by case ID, report the numerator and denominator of initial agreement before discussing disagreements, then record resolved labels and exclusions. Real-post model metrics require a separate evaluation of eligible cases with adjudicated labels.
