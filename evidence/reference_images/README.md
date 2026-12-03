# Reference images (known fakes)

Put the original image for each row of `../reference_fakes.csv` here, named by its `ref_id`:
`F01.jpg`, `F02.png`, ... Use `F10_a.jpg`, `F10_b.jpg` when one reference has several images.

- Use the original as it circulated (from an archived post), not the fact-check's screenshot.
  Screenshots carry "FAKE" stamps, blur and crops that change the hash.
- Mark `original_image_status` in `reference_fakes.csv` as `collected` or `not_found`.
- Image files here are gitignored. Keep them in private team storage only.

Then run `python3 evidence/compute_signals.py refs`.
