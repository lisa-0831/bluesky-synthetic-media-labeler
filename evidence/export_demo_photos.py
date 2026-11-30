"""Export scikit-image's bundled photographs for a hash-calibration method check.

These are real photographs (people, objects, textures, scientific images), not
Bluesky posts or AI fakes. They only show that the calibration procedure works and
what pHash distances look like between unrelated photos. Requires scikit-image.
"""

import argparse
from pathlib import Path

from PIL import Image

PHOTOS = ["astronaut", "camera", "coffee", "chelsea", "rocket", "hubble_deep_field",
          "immunohistochemistry", "retina", "moon", "brick", "grass", "gravel"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "control_images_demo")
    args = parser.parse_args()
    from skimage import data
    args.out.mkdir(parents=True, exist_ok=True)
    for name in PHOTOS:
        Image.fromarray(getattr(data, name)()).convert("RGB").save(args.out / f"demo_{name}.png")
    print(f"Wrote {len(PHOTOS)} photos -> {args.out}")


if __name__ == "__main__":
    main()
