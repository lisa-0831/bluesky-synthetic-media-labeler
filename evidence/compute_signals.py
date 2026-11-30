"""Compute real image signals for captured Bluesky posts (Python 3.9+).

Replaces the simulated ``known_image_match`` and ``synthetic_score`` columns with
values computed from the attached images. Subcommands, in the order they are run:

  refs              hash the original known-fake images -> signals/reference_hashes.csv
  calibrate         choose the Hamming cutoff from edited copies vs different images
  compute           download post images, hash, score, aggregate -> signals/signals.csv
  init-adjudication write a blank adjudication sheet for the annotators
  build-eval        join captures, signals and adjudicated labels -> real_data.csv
  pilot-report      case-by-case table (labels, signals, decisions) -> results/pilot_table.md

Requires Pillow and ImageHash. The ``hf`` detector also needs transformers + torch.
No labels are published; downloads are read-only public CDN requests.
"""

import argparse
import csv
import hashlib
import io
import json
import resource
import sys
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

try:
    import imagehash
    from PIL import Image, ImageEnhance, ImageOps
except ImportError as exc:  # pragma: no cover - environment guard
    sys.exit(f"Missing dependency ({exc}). Run: pip install Pillow ImageHash")

HERE = Path(__file__).resolve().parent
SIGNALS = HERE / "signals"
CACHE = HERE / "media_cache"
REF_IMAGES = HERE / "reference_images"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
USER_AGENT = "CS5342-evidence/1.0"

SIGNAL_FIELDS = [
    "case_id", "post_url", "status", "has_direct_image", "image_count", "images_hashed",
    "images_scored", "nearest_ref", "hamming", "hamming_threshold", "known_image_match",
    "detector_name", "detector_version", "synthetic_score", "fetch_ms", "hash_ms",
    "detect_ms", "bytes_downloaded", "network_requests", "cache_hits", "computed_at_utc",
]
IMAGE_FIELDS = [
    "case_id", "image_index", "image_url", "status", "error", "from_cache", "sha256",
    "width", "height", "phash", "nearest_ref", "hamming", "synthetic_score",
    "fetch_ms", "hash_ms", "detect_ms", "bytes", "requests",
]
DATA_FIELDS = [
    "post_id", "split", "source_type", "media_group", "scenario", "text", "alt_text",
    "quote_text", "synthetic_score", "known_image_match", "has_image", "review_verdict",
    "expected_label",
]
LABELS = {"ai-disclosed", "likely-synthetic", "confirmed-deceptive"}


# ---------------------------------------------------------------- image helpers

def load_image(data):
    """Decode bytes (or a path) into an RGB PIL image with EXIF rotation applied."""
    source = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img)
        if getattr(img, "is_animated", False):
            img.seek(0)
        return img.convert("RGB")


def trim_border(img, tolerance=12):
    """Remove a uniform frame (screenshot padding, letterboxing) before hashing.

    The frame colour is taken from the top-left pixel. Applied to references and posts
    alike, so both sides of a comparison are treated the same way.
    """
    from PIL import ImageChops
    background = Image.new(img.mode, img.size, img.getpixel((0, 0)))
    diff = ImageChops.difference(img, background).convert("L").point(lambda v: 255 if v > tolerance else 0)
    box = diff.getbbox()
    if not box:
        return img
    w, h = img.size
    trimmed = img.crop(box)
    # Ignore tiny trims (noise) and runaway trims that would keep under a quarter of the image.
    if (box[2] - box[0]) * (box[3] - box[1]) < 0.25 * w * h or (trimmed.size == img.size):
        return img
    return trimmed


TRIM_BORDERS = True


def phash(img):
    return imagehash.phash(trim_border(img) if TRIM_BORDERS else img)


def nearest_ref(img_hash, refs):
    """Return (ref_id, distance) of the closest reference hash, or ("", None)."""
    best_id, best = "", None
    for ref in refs:
        distance = int(img_hash - ref["hash"])
        if best is None or distance < best:
            best_id, best = ref["ref_id"], distance
    return best_id, best


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def write_csv(path, fields, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def ms(seconds):
    return f"{seconds * 1000:.1f}"


# ---------------------------------------------------------------- refs

def ref_id_for(path):
    """F10_a.jpg and F10.png both belong to reference F10."""
    return path.stem.split("_")[0].split("-")[0].upper()


def lineage_for(path):
    """Reference files share a lineage by ID (F10_a, F10_b); any other file is its own."""
    rid = ref_id_for(path)
    return rid if rid[:1] == "F" and rid[1:].isdigit() else f"{path.parent.name}/{path.stem}"


def image_files(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXT)


def build_refs(ref_dir, catalog, out):
    files = image_files(ref_dir)
    if not files:
        raise SystemExit(f"No reference images in {ref_dir}. See evidence/reference_images/README.md")
    groups = {}
    if Path(catalog).exists():
        groups = {r["ref_id"].upper(): r.get("media_group", "") for r in read_csv(catalog)}
    rows = []
    for path in files:
        img = load_image(path)
        rows.append(dict(ref_id=ref_id_for(path), file=path.name,
                         media_group=groups.get(ref_id_for(path), ""),
                         phash=str(phash(img)), width=img.width, height=img.height))
    write_csv(out, ["ref_id", "file", "media_group", "phash", "width", "height"], rows)
    unknown = sorted({r["ref_id"] for r in rows} - set(groups)) if groups else []
    print(f"Hashed {len(rows)} reference images ({len({r['ref_id'] for r in rows})} references) -> {out}")
    if unknown:
        print(f"Warning: not in {Path(catalog).name}: {', '.join(unknown)}")


def load_refs(path):
    path = Path(path)
    if not path.exists():
        return None
    return [dict(r, hash=imagehash.hex_to_hash(r["phash"])) for r in read_csv(path)]


# ---------------------------------------------------------------- calibrate

def _jpeg(img, quality):
    buffer = io.BytesIO()
    img.save(buffer, "JPEG", quality=quality)
    return load_image(buffer.getvalue())


def _crop(img, left, top, right, bottom):
    w, h = img.size
    return img.crop((int(w * left), int(h * top), int(w * (1 - right)), int(h * (1 - bottom))))


def _border(img, frac=0.08):
    pad = int(max(img.size) * frac)
    return ImageOps.expand(img, border=pad, fill=(255, 255, 255))


# Edits a re-uploader might make. ``mirror`` is reported separately: pHash is not
# flip-invariant, so mirrored copies are a known blind spot rather than a target.
TRANSFORMS = {
    "resize_50": lambda im: im.resize((max(1, im.width // 2), max(1, im.height // 2))),
    "jpeg_q40": lambda im: _jpeg(im, 40),
    "crop_5pct_sides": lambda im: _crop(im, .05, .05, .05, .05),
    "crop_bottom_12pct": lambda im: _crop(im, 0, 0, 0, .12),
    "screenshot_border": _border,
    "brightness_120": lambda im: ImageEnhance.Brightness(im).enhance(1.2),
    "combo_resize_jpeg_crop": lambda im: _jpeg(_crop(im.resize((im.width // 2, im.height // 2)), 0, 0, 0, .1), 60),
    "mirror": ImageOps.mirror,
}
BLIND_SPOTS = {"mirror"}


def choose_threshold(positives, negatives):
    """Largest cutoff with zero false matches among different-image pairs."""
    if not negatives:
        raise ValueError("Need at least two unrelated images to calibrate")
    return min(negatives) - 1


def calibrate(dirs, out_dir, max_t=24):
    images = []
    for folder in dirs:
        for path in image_files(folder):
            images.append((path, lineage_for(path)))
    if len(images) < 2:
        raise SystemExit("Calibration needs at least two images across the given folders")
    loaded = [(path, lineage, load_image(path)) for path, lineage in images]
    hashes = {path: phash(img) for path, _, img in loaded}
    rows, positives, blind = [], [], []
    for path, lineage, img in loaded:
        for name, transform in TRANSFORMS.items():
            distance = int(hashes[path] - phash(transform(img)))
            rows.append(dict(kind="blind_spot" if name in BLIND_SPOTS else "same_image_edit",
                             image_a=path.name, image_b=f"{path.name}:{name}", transform=name,
                             distance=distance))
            (blind if name in BLIND_SPOTS else positives).append((name, distance))
    negatives = []
    for (pa, la, _), (pb, lb, _) in combinations(loaded, 2):
        if la == lb:  # same lineage (e.g. F10_a / F10_b) is neither positive nor negative
            continue
        distance = int(hashes[pa] - hashes[pb])
        negatives.append(distance)
        rows.append(dict(kind="different_image", image_a=pa.name, image_b=pb.name,
                         transform="", distance=distance))
    threshold = choose_threshold([d for _, d in positives], negatives)
    out_dir = Path(out_dir)
    write_csv(out_dir / "calibration_distances.csv",
              ["kind", "image_a", "image_b", "transform", "distance"], rows)
    lines = [
        f"Hash calibration ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC)",
        f"images={len(loaded)} folders={', '.join(str(d) for d in dirs)}",
        f"same-image edits={len(positives)} different-image pairs={len(negatives)}",
        f"closest different-image pair distance={min(negatives)}",
        f"recommended threshold (largest with zero false matches)={threshold}",
        "",
        "threshold | edits matched | different pairs matched (false matches)",
    ]
    for t in range(0, max_t + 1, 2):
        hit = sum(d <= t for _, d in positives)
        fp = sum(d <= t for d in negatives)
        lines.append(f"{t:9} | {hit:3}/{len(positives)} ({hit / len(positives):6.1%}) | {fp}")
    lines += ["", f"Per edit at threshold {threshold}:"]
    for name in TRANSFORMS:
        ds = [d for n, d in positives + blind if n == name]
        hit = sum(d <= threshold for d in ds)
        tag = " (known blind spot, not counted)" if name in BLIND_SPOTS else ""
        lines.append(f"  {name:24} matched {hit}/{len(ds)}  median distance {median(ds):g}  max {max(ds)}{tag}")
    summary = "\n".join(lines) + "\n"
    (out_dir / "calibration_summary.txt").write_text(summary, encoding="utf-8")
    (out_dir / "calibration.json").write_text(json.dumps(
        {"hamming_threshold": threshold, "images": len(loaded), "different_pairs": len(negatives),
         "min_different_distance": min(negatives)}, indent=2) + "\n", encoding="utf-8")
    print(summary)
    return threshold


# ---------------------------------------------------------------- detectors

class NoDetector:
    name, version = "none", ""

    def score(self, img, url, case_id):
        return None


class ScoresCsvDetector:
    """Scores produced elsewhere (e.g. Hive's web demo), keyed by image_url or case_id."""

    def __init__(self, path):
        rows = read_csv(path)
        self.name, self.version = f"scores_csv:{Path(path).name}", rows[0].get("detector", "") if rows else ""
        self.by_url = {r["image_url"]: float(r["score"]) for r in rows if r.get("image_url") and r.get("score")}
        self.by_case = {r["case_id"]: float(r["score"]) for r in rows if r.get("case_id") and r.get("score") and not r.get("image_url")}

    def score(self, img, url, case_id):
        return self.by_url.get(url, self.by_case.get(case_id))


AI_LABEL_WORDS = {"artificial", "ai", "fake", "synthetic", "generated", "ai-generated", "ai_generated"}


class HFDetector:
    """Hugging Face image-classification model; score = probability of the AI class."""

    def __init__(self, model, ai_label=None):
        try:
            from transformers import pipeline
        except ImportError as exc:
            raise SystemExit(f"hf detector needs transformers and torch ({exc})") from exc
        self.pipe = pipeline("image-classification", model=model)
        config = self.pipe.model.config
        self.name = model
        self.version = getattr(config, "_commit_hash", "") or ""
        labels = [str(v) for v in getattr(config, "id2label", {}).values()]
        self.top_k = max(1, len(labels)) if labels else 5
        if ai_label:
            self.ai_label = ai_label
        else:
            matches = [lab for lab in labels if lab.lower() in AI_LABEL_WORDS]
            if len(matches) != 1:
                raise SystemExit(f"Cannot tell which label means AI among {labels}; pass --ai-label")
            self.ai_label = matches[0]
        if labels and self.ai_label not in labels:
            raise SystemExit(f"--ai-label {self.ai_label!r} not in model labels {labels}")

    def score(self, img, url, case_id):
        for item in self.pipe(img, top_k=self.top_k):
            if item["label"] == self.ai_label:
                return float(item["score"])
        return 0.0


def make_detector(args):
    if args.detector == "hf":
        if not args.hf_model:
            raise SystemExit("--detector hf needs --hf-model")
        return HFDetector(args.hf_model, args.ai_label)
    if args.detector == "scores-csv":
        if not args.scores_csv:
            raise SystemExit("--detector scores-csv needs --scores-csv")
        return ScoresCsvDetector(args.scores_csv)
    return NoDetector()


# ---------------------------------------------------------------- compute

def cache_key(url):
    parts = [p for p in urlsplit(url).path.split("/") if p]
    tail = parts[-1].split("@")[0] if parts else ""
    if tail.startswith("baf") and tail.isalnum():  # content ID: stable, identifies the bytes
        return tail
    return hashlib.sha256(url.encode()).hexdigest()[:40]


def fetch_bytes(url, cache_dir, offline=False, refresh=False, opener=urlopen, timeout=20):
    """Return (bytes or None, info). info has status, from_cache, requests, seconds, error."""
    path = Path(cache_dir) / cache_key(url)
    if path.exists() and not refresh:
        return path.read_bytes(), dict(status="ok", from_cache=True, requests=0, seconds=0.0, error="")
    if offline:
        return None, dict(status="download_skipped_offline", from_cache=False, requests=0, seconds=0.0, error="")
    start = perf_counter()
    try:
        with opener(Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout) as response:
            data = response.read()
    except (OSError, ValueError) as exc:
        return None, dict(status="download_failed", from_cache=False, requests=1,
                          seconds=perf_counter() - start, error=str(exc)[:200])
    elapsed = perf_counter() - start
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data, dict(status="ok", from_cache=False, requests=1, seconds=elapsed, error="")


def process_image(case_id, index, url, refs, detector, cache_dir, offline, refresh, opener=urlopen):
    data, info = fetch_bytes(url, cache_dir, offline, refresh, opener)
    row = dict(case_id=case_id, image_index=index, image_url=url, status=info["status"],
               error=info["error"], from_cache=int(info["from_cache"]),
               fetch_ms=ms(info["seconds"]), bytes=len(data) if data else 0,
               requests=info["requests"])
    if data is None:
        return row
    try:
        img = load_image(data)
    except (OSError, ValueError) as exc:
        row.update(status="decode_failed", error=str(exc)[:200])
        return row
    row.update(sha256=hashlib.sha256(data).hexdigest(), width=img.width, height=img.height)
    start = perf_counter()
    img_hash = phash(img)
    if refs is not None:
        ref, distance = nearest_ref(img_hash, refs)
        row.update(nearest_ref=ref, hamming="" if distance is None else distance)
    row.update(phash=str(img_hash), hash_ms=ms(perf_counter() - start))
    start = perf_counter()
    score = detector.score(img, url, case_id)
    row.update(detect_ms=ms(perf_counter() - start), synthetic_score="" if score is None else f"{score:.4f}")
    return row


def aggregate(case_id, post_url, has_direct_image, image_rows, threshold, detector, refs_loaded):
    """One signal row per post: smallest distance and highest score across images.

    Blank means "no evidence", never "no match": 0 is written only when at least one
    image was actually compared against the reference database.
    """
    hashed = [r for r in image_rows if r.get("phash")]
    distances = [(int(r["hamming"]), r["nearest_ref"]) for r in hashed if r.get("hamming") not in ("", None)]
    scores = [float(r["synthetic_score"]) for r in hashed if r.get("synthetic_score") not in ("", None)]
    out = dict(case_id=case_id, post_url=post_url, has_direct_image=has_direct_image,
               image_count=len(image_rows), images_hashed=len(hashed), images_scored=len(scores),
               hamming_threshold="" if threshold is None else threshold,
               detector_name=detector.name, detector_version=detector.version,
               fetch_ms=ms(sum(float(r["fetch_ms"]) for r in image_rows) / 1000),
               hash_ms=ms(sum(float(r.get("hash_ms") or 0) for r in image_rows) / 1000),
               detect_ms=ms(sum(float(r.get("detect_ms") or 0) for r in image_rows) / 1000),
               bytes_downloaded=sum(int(r["bytes"]) for r in image_rows if not int(r["from_cache"])),
               network_requests=sum(int(r["requests"]) for r in image_rows),
               cache_hits=sum(int(r["from_cache"]) for r in image_rows),
               computed_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    if has_direct_image != "1":
        out["status"] = "no_direct_image"
        return out
    if not hashed:
        out["status"] = "no_image_signal:" + ",".join(sorted({r["status"] for r in image_rows})) if image_rows else "no_image_urls"
        return out
    out["status"] = "ok" if len(hashed) == len(image_rows) else f"partial:{len(hashed)}/{len(image_rows)}_images"
    if distances and threshold is not None and refs_loaded:
        best, ref = min(distances)
        out.update(nearest_ref=ref, hamming=best, known_image_match=int(best <= threshold))
    if scores:
        out["synthetic_score"] = f"{max(scores):.4f}"
    return out


def latest_capture():
    captures = sorted((HERE / "local_capture").glob("*/post_snapshots.csv"))
    for path in reversed(captures):
        if any(r.get("status") == "record_retrieved" for r in read_csv(path)):
            return path
    raise SystemExit("No capture with retrieved records. Run evidence/fetch_public_posts.py first")


def compute(args, opener=urlopen):
    snapshots = Path(args.snapshots) if args.snapshots else latest_capture()
    refs = load_refs(args.refs)
    threshold = args.hamming
    if threshold is None and Path(args.calibration).exists():
        threshold = json.loads(Path(args.calibration).read_text())["hamming_threshold"]
    if refs is None:
        print(f"Warning: no reference hashes at {args.refs}; known_image_match will stay blank")
    elif threshold is None:
        raise SystemExit("No Hamming threshold: run `calibrate` or pass --hamming")
    detector = make_detector(args)
    posts, images = [], []
    for row in read_csv(snapshots):
        if row.get("status") != "record_retrieved":
            posts.append(dict(case_id=row["case_id"], post_url=row.get("post_url", ""), status="no_record"))
            continue
        urls = json.loads(row.get("image_fullsize_urls_json") or "[]")
        image_rows = [process_image(row["case_id"], i, url, refs, detector, args.cache, args.offline,
                                    args.refresh, opener) for i, url in enumerate(urls)]
        images.extend(image_rows)
        posts.append(aggregate(row["case_id"], row.get("post_url", ""), row.get("has_direct_image", ""),
                               image_rows, threshold, detector, refs is not None))
    out = Path(args.out)
    write_csv(out / "signals.csv", SIGNAL_FIELDS, posts)
    write_csv(out / "signals_images.csv", IMAGE_FIELDS, images)
    summary = summarize(posts, images, snapshots, detector, threshold)
    (out / "compute_summary.txt").write_text(summary, encoding="utf-8")
    print(summary)
    return posts, images


def pct(values, q):
    values = sorted(values)
    if not values:
        return 0.0
    return values[min(len(values) - 1, int(round(q * (len(values) - 1))))]


def summarize(posts, images, snapshots, detector, threshold):
    statuses = {}
    for p in posts:
        statuses[p["status"].split(":")[0]] = statuses.get(p["status"].split(":")[0], 0) + 1
    fetched = [float(r["fetch_ms"]) for r in images if r["status"] == "ok" and not int(r["from_cache"])]
    hashed = [float(r["hash_ms"]) for r in images if r.get("hash_ms")]
    detected = [float(r["detect_ms"]) for r in images if r.get("detect_ms")]
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_mb = peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024
    matches = sum(str(p.get("known_image_match")) == "1" for p in posts)
    lines = [
        f"Image signals ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC) from {snapshots}",
        f"posts={len(posts)} images={len(images)} statuses={statuses}",
        f"detector={detector.name} {detector.version}".rstrip(),
        f"hamming threshold={threshold} known-image matches={matches}",
        f"network requests={sum(int(r['requests']) for r in images)} cache hits={sum(int(r['from_cache']) for r in images)} "
        f"bytes downloaded={sum(int(r['bytes']) for r in images if not int(r['from_cache']))}",
        f"per image ms: fetch median={median(fetched) if fetched else 0:.1f} p95={pct(fetched, .95):.1f} | "
        f"hash median={median(hashed) if hashed else 0:.2f} | detect median={median(detected) if detected else 0:.1f} p95={pct(detected, .95):.1f}",
        f"peak process memory (RSS)={peak_mb:.1f} MiB",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- evaluation export

def init_adjudication(snapshots, out):
    rows = [dict(case_id=r["case_id"], split="", scope_decision="", reference_label="",
                 review_verdict="", adjudication_note="") for r in read_csv(snapshots)]
    write_csv(out, ["case_id", "split", "scope_decision", "reference_label", "review_verdict",
                    "adjudication_note"], rows)
    print(f"Wrote {len(rows)} blank rows -> {out}")


def flatten_alt(alt_json):
    try:
        alts = json.loads(alt_json or "[]")
    except ValueError:
        return alt_json or ""
    return " | ".join(a for a in alts if a)


def build_eval_rows(snapshots, candidates, signals, adjudicated, allow_missing_hash=False):
    """Return (data rows, exclusions). Never turns pending or blank into "no label".

    ``allow_missing_hash``: when no reference database was used, an image that was downloaded
    and processed gets ``known_image_match=0`` ("no known match was checked"), so the detector and
    context rules can still be evaluated. Report this; it is not evidence that no fake exists.
    """
    meta = {r["case_id"]: r for r in candidates}
    sig = {r["case_id"]: r for r in signals}
    adj = {r["case_id"]: r for r in adjudicated}
    rows, excluded = [], []
    for snap in snapshots:
        cid = snap["case_id"]

        def skip(reason):
            excluded.append(dict(case_id=cid, reason=reason))

        a, s = adj.get(cid), sig.get(cid)
        if snap.get("status") != "record_retrieved":
            skip("record not retrieved"); continue
        if not a or not a.get("reference_label"):
            skip("not adjudicated"); continue
        label, scope = a["reference_label"].strip(), a.get("scope_decision", "").strip()
        if scope != "in_scope":
            skip(f"scope={scope or 'blank'}"); continue
        if label == "pending":
            skip("label pending"); continue
        if label != "none" and label not in LABELS:
            skip(f"unknown label {label!r}"); continue
        if a.get("split") not in ("dev", "test"):
            skip("split not dev/test"); continue
        has_image = snap.get("has_direct_image", "")
        if has_image not in ("0", "1"):
            skip("image presence unknown"); continue
        match = str((s or {}).get("known_image_match", ""))
        if has_image == "1" and match not in ("0", "1"):
            processed = int((s or {}).get("images_hashed") or 0) > 0
            if not (allow_missing_hash and processed):
                skip("no image signal (download, decode or reference DB missing)"); continue
            match = "0"
        m = meta.get(cid, {})
        rows.append(dict(
            post_id=cid, split=a["split"], source_type="real", media_group=m.get("media_group", ""),
            scenario=m.get("scenario", ""), text=snap.get("text", ""),
            alt_text=flatten_alt(snap.get("alt_text_json")), quote_text=snap.get("quote_text", ""),
            synthetic_score=(s or {}).get("synthetic_score", "") if has_image == "1" else "",
            known_image_match=match if has_image == "1" else "0",
            has_image=has_image, review_verdict=a.get("review_verdict", "").strip(),
            expected_label="" if label == "none" else label))
    return rows, excluded


def build_eval(args):
    snapshots = read_csv(args.snapshots) if args.snapshots else read_csv(latest_capture())
    candidates = []
    for path in args.candidates:
        if Path(path).exists():
            candidates.extend(read_csv(path))
    rows, excluded = build_eval_rows(snapshots, candidates, read_csv(args.signals), read_csv(args.adjudicated),
                                     args.allow_missing_hash)
    groups = {}
    for r in rows:
        groups.setdefault(r["media_group"], set()).add(r["split"])
    leaks = sorted(g for g, s in groups.items() if g and len(s) > 1)
    if leaks:
        raise SystemExit(f"Media groups split across dev and test: {', '.join(leaks)}")
    write_csv(args.out, DATA_FIELDS, rows)
    write_csv(Path(args.out).with_name(Path(args.out).stem + "_exclusions.csv"), ["case_id", "reason"], excluded)
    print(f"Wrote {len(rows)} eligible rows -> {args.out}; excluded {len(excluded)} (see *_exclusions.csv)")


def pilot_report(adjudicated, signals, predictions, exclusions, out):
    """Case-by-case table: reference label, image signals, labeler decision, agreement."""
    sig = {r["case_id"]: r for r in read_csv(signals)} if Path(signals).exists() else {}
    pred = {r["post_id"]: r for r in read_csv(predictions)} if Path(predictions).exists() else {}
    excl = {r["case_id"]: r["reason"] for r in read_csv(exclusions)} if Path(exclusions).exists() else {}
    rows = []
    for a in read_csv(adjudicated):
        cid, s, p = a["case_id"], sig.get(a["case_id"], {}), pred.get(a["case_id"])
        if s.get("nearest_ref") and s.get("known_image_match") not in ("", None):
            hash_text = f"{'match' if str(s['known_image_match']) == '1' else 'no match'} ({s['nearest_ref']}, d={s['hamming']})"
        elif int(s.get("images_hashed") or 0):
            hash_text = "not checked (no reference images)"
        else:
            hash_text = ""
        expected = a.get("reference_label", "")
        predicted = (p or {}).get("predicted_label", "") or ("none" if p else "")
        rows.append(dict(
            case_id=cid, scope=a.get("scope_decision", ""), reference_label=expected,
            images=s.get("image_count", ""), detector_score=s.get("synthetic_score", ""), hash_signal=hash_text,
            labeler_decision=predicted if p else f"excluded: {excl.get(cid, 'not in evaluation')}",
            review_required=(p or {}).get("review_required", ""),
            agrees=("yes" if predicted == expected else "no") if p else "",
            reason=(p or {}).get("reason", ""), fetch_ms=s.get("fetch_ms", ""), detect_ms=s.get("detect_ms", ""),
            network_requests=s.get("network_requests", "")))
    fields = list(rows[0]) if rows else ["case_id"]
    out = Path(out)
    write_csv(out.with_suffix(".csv"), fields, rows)
    evaluated = [r for r in rows if r["agrees"]]
    head = ["Case", "Scope", "Reference", "Images", "Detector", "Hash", "Labeler", "Review", "Agrees"]
    keys = ["case_id", "scope", "reference_label", "images", "detector_score", "hash_signal",
            "labeler_decision", "review_required", "agrees"]
    lines = [f"# Real-post pilot ({len(evaluated)} evaluated of {len(rows)} adjudicated)", "",
             "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(str(r[k]) for k in keys) + " |" for r in rows]
    agree = sum(r["agrees"] == "yes" for r in evaluated)
    lines += ["", f"Labeler matched the adjudicated label on {agree}/{len(evaluated)} evaluated posts.",
              "Small pilot: report case by case, not as precision or recall."]
    out.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


# ---------------------------------------------------------------- CLI

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("refs", help="hash reference fake images")
    p.add_argument("--images", type=Path, default=REF_IMAGES)
    p.add_argument("--catalog", type=Path, default=HERE / "reference_fakes.csv")
    p.add_argument("--out", type=Path, default=SIGNALS / "reference_hashes.csv")

    p = sub.add_parser("calibrate", help="choose the Hamming cutoff")
    p.add_argument("--images", type=Path, nargs="+", default=[REF_IMAGES, HERE / "control_images"],
                   help="folders of unrelated images; references plus authentic controls")
    p.add_argument("--out", type=Path, default=SIGNALS)

    p = sub.add_parser("compute", help="download, hash and score post images")
    p.add_argument("--snapshots", type=Path, help="post_snapshots.csv (default: latest capture)")
    p.add_argument("--refs", type=Path, default=SIGNALS / "reference_hashes.csv")
    p.add_argument("--calibration", type=Path, default=SIGNALS / "calibration.json")
    p.add_argument("--hamming", type=int, help="override the calibrated cutoff")
    p.add_argument("--detector", choices=("none", "hf", "scores-csv"), default="none")
    p.add_argument("--hf-model", help="Hugging Face image-classification model id")
    p.add_argument("--ai-label", help="model label that means AI-generated")
    p.add_argument("--scores-csv", type=Path, help="CSV of image_url or case_id, score, detector")
    p.add_argument("--cache", type=Path, default=CACHE)
    p.add_argument("--offline", action="store_true", help="use cached images only; no network")
    p.add_argument("--refresh", action="store_true", help="re-download even if cached")
    p.add_argument("--out", type=Path, default=SIGNALS)

    p = sub.add_parser("init-adjudication", help="blank adjudication sheet for annotators")
    p.add_argument("--snapshots", type=Path)
    p.add_argument("--out", type=Path, default=HERE / "adjudicated.csv")

    p = sub.add_parser("build-eval", help="export eligible rows in data.csv format")
    p.add_argument("--snapshots", type=Path)
    p.add_argument("--candidates", type=Path, nargs="+",
                   default=[HERE / "real_evidence_candidates.csv", HERE / "new_candidates.csv"])
    p.add_argument("--signals", type=Path, default=SIGNALS / "signals.csv")
    p.add_argument("--adjudicated", type=Path, default=HERE / "adjudicated.csv")
    p.add_argument("--out", type=Path, default=HERE.parent / "real_data.csv")
    p.add_argument("--allow-missing-hash", action="store_true",
                   help="no reference images: treat processed images as known_image_match=0")

    p = sub.add_parser("pilot-report", help="case-by-case table for the report")
    p.add_argument("--adjudicated", type=Path, default=HERE / "adjudicated.csv")
    p.add_argument("--signals", type=Path, default=SIGNALS / "signals.csv")
    p.add_argument("--predictions", type=Path, default=HERE.parent / "results" / "pilot_predictions.csv")
    p.add_argument("--exclusions", type=Path, default=HERE.parent / "real_data_exclusions.csv")
    p.add_argument("--out", type=Path, default=HERE.parent / "results" / "pilot_table")

    args = parser.parse_args(argv)
    if args.command == "refs":
        build_refs(args.images, args.catalog, args.out)
    elif args.command == "calibrate":
        calibrate([d for d in args.images if Path(d).is_dir()], args.out)
    elif args.command == "compute":
        compute(args)
    elif args.command == "init-adjudication":
        init_adjudication(args.snapshots or latest_capture(), args.out)
    elif args.command == "build-eval":
        build_eval(args)
    elif args.command == "pilot-report":
        pilot_report(args.adjudicated, args.signals, args.predictions, args.exclusions, args.out)


if __name__ == "__main__":
    main()
