"""Offline tests for compute_signals.py. No network: every download is mocked."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import compute_signals as cs  # noqa: E402
from policy_proposal_labeler import moderate_post, signal_costs  # noqa: E402


def scene(seed, size=(320, 240)):
    """Deterministic structured image (gradient + shapes) that behaves like a photo for pHash."""
    img = Image.new("RGB", size)
    draw = ImageDraw.Draw(img)
    w, h = size
    for y in range(h):
        draw.line([(0, y), (w, y)], fill=((y * 3 + seed * 40) % 256, (seed * 70) % 256, (255 - y) % 256))
    for i in range(4):
        x0 = (seed * 53 + i * 71) % (w - 60)
        y0 = (seed * 29 + i * 43) % (h - 60)
        color = ((seed * 90 + i * 60) % 256, (i * 80) % 256, (seed * 30) % 256)
        (draw.ellipse if (seed + i) % 2 else draw.rectangle)([x0, y0, x0 + 50 + i * 10, y0 + 40 + i * 8], fill=color)
    return img


def jpeg_bytes(img, quality=90):
    buffer = io.BytesIO()
    img.save(buffer, "JPEG", quality=quality)
    return buffer.getvalue()


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def opener_for(mapping):
    calls = []

    def opener(request, timeout=None):
        calls.append(request.full_url)
        if request.full_url not in mapping:
            raise OSError("HTTP Error 404")
        return FakeResponse(mapping[request.full_url])
    return opener, calls


def no_network(request, timeout=None):
    raise AssertionError("network used")


class FixedDetector:
    name, version = "fixed", "1"

    def __init__(self, scores):
        self.scores = scores

    def score(self, img, url, case_id):
        return self.scores.get(url)


URL = "https://cdn.bsky.app/img/feed_fullsize/plain/did:plc:x/bafkreiaaaa{}"


class HashingTests(unittest.TestCase):
    def setUp(self):
        self.ref = cs.phash(scene(1))
        self.refs = [dict(ref_id="F01", hash=self.ref), dict(ref_id="F02", hash=cs.phash(scene(7)))]

    def test_edited_copy_matches_and_different_image_does_not(self):
        edited = cs.load_image(jpeg_bytes(scene(1).resize((160, 120)), quality=40))
        ref, distance = cs.nearest_ref(cs.phash(edited), self.refs)
        self.assertEqual(ref, "F01")
        self.assertLessEqual(distance, 8)
        _, other = cs.nearest_ref(cs.phash(scene(4)), self.refs[:1])
        self.assertGreater(other, 8)

    def test_choose_threshold_is_below_closest_different_pair(self):
        self.assertEqual(cs.choose_threshold([0, 2, 6], [30, 12, 25]), 11)
        with self.assertRaises(ValueError):
            cs.choose_threshold([1], [])

    def test_cache_key_uses_content_id(self):
        self.assertEqual(cs.cache_key(URL.format("1") + "@jpeg"), "bafkreiaaaa1")
        self.assertEqual(len(cs.cache_key("https://example.org/a.png")), 40)


class ComputeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "cache"
        self.refs = [dict(ref_id="F01", hash=cs.phash(scene(1)))]
        self.none = cs.NoDetector()

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, urls, detector, opener=no_network, offline=False, threshold=8):
        rows = [cs.process_image("R1", i, u, self.refs, detector, self.cache, offline, False, opener)
                for i, u in enumerate(urls)]
        return cs.aggregate("R1", "", "1", rows, threshold, detector, True), rows

    def test_failed_download_leaves_signals_blank_not_zero(self):
        opener, calls = opener_for({})
        post, rows = self.post([URL.format("1")], self.none, opener)
        self.assertEqual(calls, [URL.format("1")])
        self.assertEqual(rows[0]["status"], "download_failed")
        self.assertNotIn("known_image_match", post)
        self.assertTrue(post["status"].startswith("no_image_signal"))
        self.assertEqual(post["network_requests"], 1)

    def test_multi_image_takes_highest_score_and_smallest_distance(self):
        a, b = URL.format("a"), URL.format("b")
        opener, _ = opener_for({a: jpeg_bytes(scene(5)), b: jpeg_bytes(scene(1).resize((200, 150)))})
        post, _ = self.post([a, b], FixedDetector({a: 0.2, b: 0.9}), opener)
        self.assertEqual(post["status"], "ok")
        self.assertEqual(post["synthetic_score"], "0.9000")
        self.assertEqual(post["nearest_ref"], "F01")
        self.assertEqual(post["known_image_match"], 1)
        self.assertEqual(post["network_requests"], 2)

    def test_no_match_written_as_zero_only_after_comparison(self):
        a = URL.format("c")
        opener, _ = opener_for({a: jpeg_bytes(scene(9))})
        post, _ = self.post([a], self.none, opener)
        self.assertEqual(post["known_image_match"], 0)
        self.assertNotIn("synthetic_score", post)

    def test_partial_download_is_flagged(self):
        a, b = URL.format("d"), URL.format("e")
        opener, _ = opener_for({a: jpeg_bytes(scene(2))})
        post, _ = self.post([a, b], self.none, opener)
        self.assertEqual(post["status"], "partial:1/2_images")

    def test_offline_mode_never_touches_network(self):
        post, rows = self.post([URL.format("f")], self.none, no_network, offline=True)
        self.assertEqual(rows[0]["status"], "download_skipped_offline")
        self.assertNotIn("known_image_match", post)

    def test_cache_hit_needs_no_network(self):
        url = URL.format("g")
        self.cache.mkdir(parents=True)
        (self.cache / cs.cache_key(url)).write_bytes(jpeg_bytes(scene(1)))
        post, rows = self.post([url], self.none, no_network)
        self.assertEqual(rows[0]["from_cache"], 1)
        self.assertEqual(post["network_requests"], 0)
        self.assertEqual(post["known_image_match"], 1)

    def test_undecodable_bytes_are_reported(self):
        url = URL.format("h")
        opener, _ = opener_for({url: b"<html>not an image</html>"})
        _, rows = self.post([url], self.none, opener)
        self.assertEqual(rows[0]["status"], "decode_failed")

    def test_post_without_direct_image(self):
        post = cs.aggregate("R2", "", "0", [], 8, self.none, True)
        self.assertEqual(post["status"], "no_direct_image")

    def test_compute_end_to_end_writes_signal_files(self):
        snap = Path(self.tmp.name) / "post_snapshots.csv"
        url = URL.format("i")
        cs.write_csv(snap, ["case_id", "post_url", "status", "has_direct_image", "image_fullsize_urls_json"], [
            dict(case_id="R1", post_url="u1", status="record_retrieved", has_direct_image="1",
                 image_fullsize_urls_json=json.dumps([url])),
            dict(case_id="R2", post_url="u2", status="unavailable", has_direct_image="",
                 image_fullsize_urls_json=""),
        ])
        refs = Path(self.tmp.name) / "refs.csv"
        cs.write_csv(refs, ["ref_id", "file", "media_group", "phash", "width", "height"],
                     [dict(ref_id="F01", file="F01.jpg", media_group="g", phash=str(cs.phash(scene(1))),
                           width=320, height=240)])
        opener, _ = opener_for({url: jpeg_bytes(scene(1))})
        args = SimpleNamespace(snapshots=snap, refs=refs, calibration=Path(self.tmp.name) / "none.json",
                               hamming=8, detector="none", hf_model=None, ai_label=None, scores_csv=None,
                               cache=self.cache, offline=False, refresh=False, out=Path(self.tmp.name) / "out")
        posts, images = cs.compute(args, opener)
        self.assertEqual([p["status"] for p in posts], ["ok", "no_record"])
        self.assertTrue((args.out / "signals.csv").exists())
        self.assertIn("network requests=1", (args.out / "compute_summary.txt").read_text())
        cost = signal_costs(args.out / "signals.csv", ["R1"])
        self.assertIn("network requests=1", cost)


class BuildEvalTests(unittest.TestCase):
    def rows(self, label, scope="in_scope", split="dev", match="1", has_image="1"):
        snaps = [dict(case_id="R1", status="record_retrieved", has_direct_image=has_image, text="t",
                      alt_text_json='["", "alt"]', quote_text="")]
        signals = [dict(case_id="R1", known_image_match=match, synthetic_score="0.7")]
        adj = [dict(case_id="R1", split=split, scope_decision=scope, reference_label=label, review_verdict="")]
        return cs.build_eval_rows(snaps, [dict(case_id="R1", media_group="g", scenario="s")], signals, adj)

    def test_none_becomes_empty_label(self):
        rows, excluded = self.rows("none")
        self.assertEqual((rows[0]["expected_label"], rows[0]["alt_text"]), ("", "alt"))
        self.assertEqual(excluded, [])

    def test_pending_out_of_scope_and_missing_signal_are_excluded(self):
        for kwargs, reason in [(dict(label="pending"), "label pending"),
                               (dict(label="ai-disclosed", scope="out_of_scope"), "scope=out_of_scope"),
                               (dict(label="ai-disclosed", match=""), "no image signal"),
                               (dict(label="ai-disclosed", split=""), "split not dev/test"),
                               (dict(label="fake-news"), "unknown label")]:
            rows, excluded = self.rows(**kwargs)
            self.assertEqual(rows, [])
            self.assertTrue(excluded[0]["reason"].startswith(reason), excluded)

    def test_missing_hash_allowed_only_for_processed_images(self):
        snaps = [dict(case_id="R1", status="record_retrieved", has_direct_image="1", text="t",
                      alt_text_json="[]", quote_text="")]
        adj = [dict(case_id="R1", split="test", scope_decision="in_scope", reference_label="none")]
        processed = [dict(case_id="R1", known_image_match="", images_hashed="1", synthetic_score="0.4")]
        failed = [dict(case_id="R1", known_image_match="", images_hashed="0", synthetic_score="")]
        rows, _ = cs.build_eval_rows(snaps, [], processed, adj, allow_missing_hash=True)
        self.assertEqual(rows[0]["known_image_match"], "0")
        rows, excluded = cs.build_eval_rows(snaps, [], failed, adj, allow_missing_hash=True)
        self.assertEqual(rows, [])
        rows, excluded = cs.build_eval_rows(snaps, [], processed, adj)
        self.assertEqual(rows, [])

    def test_pilot_report_marks_agreement_and_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cs.write_csv(t / "adj.csv", ["case_id", "scope_decision", "reference_label"], [
                dict(case_id="R1", scope_decision="in_scope", reference_label="likely-synthetic"),
                dict(case_id="R2", scope_decision="in_scope", reference_label="none"),
                dict(case_id="R4", scope_decision="out_of_scope", reference_label="none")])
            cs.write_csv(t / "sig.csv", ["case_id", "image_count", "images_hashed", "synthetic_score",
                                         "known_image_match", "nearest_ref"], [
                dict(case_id="R1", image_count=1, images_hashed=1, synthetic_score="0.91"),
                dict(case_id="R2", image_count=1, images_hashed=1, synthetic_score="0.88")])
            cs.write_csv(t / "pred.csv", ["post_id", "predicted_label", "review_required", "reason"], [
                dict(post_id="R1", predicted_label="likely-synthetic", review_required="False"),
                dict(post_id="R2", predicted_label="likely-synthetic", review_required="False")])
            cs.write_csv(t / "excl.csv", ["case_id", "reason"], [dict(case_id="R4", reason="scope=out_of_scope")])
            cs.pilot_report(t / "adj.csv", t / "sig.csv", t / "pred.csv", t / "excl.csv", t / "pilot")
            table = {r["case_id"]: r for r in cs.read_csv(t / "pilot.csv")}
            self.assertEqual([table[c]["agrees"] for c in ("R1", "R2", "R4")], ["yes", "no", ""])
            self.assertIn("excluded: scope=out_of_scope", table["R4"]["labeler_decision"])
            self.assertEqual(table["R1"]["hash_signal"], "not checked (no reference images)")
            self.assertIn("1/2 evaluated", (t / "pilot.md").read_text())

    def test_exported_row_is_accepted_by_labeler(self):
        rows, _ = self.rows("likely-synthetic")
        label, _, _ = moderate_post(rows[0])
        self.assertIn(label, ("", "likely-synthetic", "ai-disclosed", "confirmed-deceptive"))


class CalibrationTests(unittest.TestCase):
    def test_calibrate_writes_threshold_with_no_false_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            refs, controls, out = Path(tmp) / "refs", Path(tmp) / "controls", Path(tmp) / "out"
            refs.mkdir()
            controls.mkdir()
            for i in range(3):
                scene(i + 1).save(refs / f"F0{i + 1}.png")
                scene(i + 10).save(controls / f"photo_{i}.png")
            threshold = cs.calibrate([refs, controls], out)
            saved = json.loads((out / "calibration.json").read_text())
            self.assertEqual(saved["hamming_threshold"], threshold)
            self.assertLess(threshold, saved["min_different_distance"])
            self.assertIn("recommended threshold", (out / "calibration_summary.txt").read_text())

    def test_lineage_groups_reference_variants_only(self):
        self.assertEqual(cs.lineage_for(Path("r/F10_a.jpg")), cs.lineage_for(Path("r/F10_b.png")))
        self.assertNotEqual(cs.lineage_for(Path("c/photo_1.jpg")), cs.lineage_for(Path("c/photo_2.jpg")))


class DisclosureRegexTests(unittest.TestCase):
    def test_hashtag_disclosure_now_matches(self):
        base = dict(has_image="1", synthetic_score="0.95", known_image_match="0", alt_text="",
                    quote_text="", review_verdict="")
        for text in ("Sunset over the city #AIart", "Portrait #AIgenerated"):
            self.assertEqual(moderate_post(dict(base, text=text))[0], "ai-disclosed")


if __name__ == "__main__":
    unittest.main()
