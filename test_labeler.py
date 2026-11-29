import unittest
from pathlib import Path

from policy_proposal_labeler import moderate_post, read_posts


class LabelerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = read_posts(Path(__file__).with_name("data.csv"))
        cls.examples = {r["scenario"]: r for r in cls.rows if r["post_id"].startswith("SIM-04-")}

    def test_test_split_holds_out_media_groups(self):
        dev = {r["media_group"] for r in self.rows if r["split"] == "dev" and r["media_group"]}
        test = {r["media_group"] for r in self.rows if r["split"] == "test" and r["media_group"]}
        self.assertEqual(sum(r["split"] == "test" for r in self.rows), 150)
        self.assertTrue(dev.isdisjoint(test))

    def test_same_image_different_context(self):
        claim = self.examples["context_lost"]
        debunk = self.examples["same_image_debunk"]
        quote = self.examples["quoted_disclosure"]
        self.assertEqual(claim["media_group"], debunk["media_group"])
        self.assertEqual(claim["media_group"], quote["media_group"])
        self.assertEqual(moderate_post(claim)[:2], ("likely-synthetic", True))
        for post in (debunk, quote):
            self.assertEqual(moderate_post(post)[:2], ("", True))

    def test_confirmation_requires_reviewer_input(self):
        post = self.examples["review_confirmed"]
        self.assertEqual(moderate_post(post)[0], "confirmed-deceptive")
        self.assertNotEqual(moderate_post(dict(post, review_verdict=""))[0], "confirmed-deceptive")
        self.assertEqual(moderate_post(self.examples["review_cleared"])[:2], ("", False))

    def test_ground_truth_does_not_drive_decision(self):
        post = self.examples["clear_claim"]
        scrubbed = {k: v for k, v in post.items() if k not in {"expected_label", "scenario"}}
        self.assertEqual(moderate_post(post), moderate_post(scrubbed))

    def test_no_image_missing_score_and_alt_disclosure(self):
        self.assertEqual(moderate_post(self.examples["text_only"])[:2], ("", False))
        self.assertEqual(moderate_post(self.examples["missing_score"])[:2], ("", True))
        self.assertEqual(moderate_post(self.examples["alt_disclosure"])[:2], ("ai-disclosed", False))


if __name__ == "__main__":
    unittest.main()
