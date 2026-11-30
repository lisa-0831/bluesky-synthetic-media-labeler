# Real-post collection plan

Goal: about 150 real Bluesky posts with images, balanced so the evaluation can show false positives as well as misses. Lisa's 8 records (R01–R08) count toward it.

## Files

| File | What it is | How to use it |
|---|---|---|
| `reference_fakes.csv` | 23 AI images confirmed by fact-checkers (22 media groups), each with the fact-check link, how it was detected and where it spread | Hash database plus search terms. Get the **original** image from an archived post, not the fact-check's screenshot (those carry stamps and crops). Mark `original_image_status` as you go |
| `new_candidates.csv` | 3 seed Bluesky posts (R09–R11), same columns as `real_evidence_candidates.csv` | Append the rows, then run `evidence/fetch_public_posts.py` as usual |

## Target mix (about 150 posts)

| Slice | Target | Why it matters |
|---|---:|---|
| Authentic photos (controls) | 40 | The main test of detector false positives |
| Disclosed AI imagery | 30 | Tests the `ai-disclosed` path and the hashtag rules |
| Undisclosed AI presented as real | 30 | The harm itself; search for each `reference_fakes.csv` item on Bluesky |
| Debunks and fact-check context | 25 | Same images as above, different framing; must not get a warning |
| Satire and parody | 15 | Out of scope per Section 1.2 |
| Edge cases | 10 | AI-edited real photo (F03), cropped watermark (F06, F18), quote-post that changes context |

Keep every post of one image lineage in the same `media_group` and split. Choose thresholds on dev only.

## Where to find posts

Pull recent posts in bulk with `app.bsky.feed.getAuthorFeed` (public, no login), then keep posts with image embeds:

| Slice | Account | Checked |
|---|---|---|
| Debunks | `leadstories.com` | Handle confirmed on Lead Stories' site |
| Debunks | `mschenk.bsky.social` | Bio: Lead Stories co-founder |
| Disclosed AI | `airealitypics.bsky.social` | Bio says images are AI |
| Disclosed AI | `nocontextai.art` | Bio says it uses AI tools |
| Authentic controls | `omarhavana.bsky.social` | Stringer for AP, Reuters and Getty; posts own credited photos |

Excluded: `aiartsynther.bsky.social` posts adult content.

For the undisclosed and satire slices, use `app.bsky.feed.searchPosts` with the `bluesky_search_terms` column and phrases like "AI-generated fake", "SynthID", "#parody". Search may require logging in with an app password; `getPosts` and `getAuthorFeed` do not.

## Rules

- No sexual content and no images of children. The two Epstein-related items (F08, F13) are non-sexual fabricated scenes.
- F11 fabricates a private person's identity. Annotate it, but don't repost or circulate it.
- Annotate blind with the existing rubric in `ANNOTATION_AND_HANDOFF.md`; record initial agreement.
- Report real and synthetic-fixture results separately.

## Possible comparison baseline

The AI Imagery Labeler (`labeler.pds.witchcraft.systems`) labels images that carry a SynthID watermark. Many items in `reference_fakes.csv` were caught by SynthID, so comparing your labels with its labels on the same posts would show what your context rules add.
