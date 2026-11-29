import unittest
from unittest.mock import patch
from fetch_public_posts import collect, embed_details

ROW = {'case_id':'TEST', 'post_url':'https://bsky.app/profile/example.test/post/abc', 'actor_did':'did:plc:test'}
URI = 'at://did:plc:test/app.bsky.feed.post/abc'

class CaptureTests(unittest.TestCase):
    def test_direct_image_and_quote(self):
        raw = {'$type':'app.bsky.embed.recordWithMedia','record':{'record':{'uri':'at://quote','cid':'quote-cid'}},'media':{'$type':'app.bsky.embed.images','images':[{'alt':'raw alt'}]}}
        view = {'$type':'app.bsky.embed.recordWithMedia#view','record':{'record':{'uri':'at://quote','value':{'text':'quoted caption'}}},'media':{'$type':'app.bsky.embed.images#view','images':[{'alt':'visible alt','fullsize':'https://cdn.example/image'}]}}
        d = embed_details(view, raw)
        self.assertEqual(d['has_direct_image'], '1')
        self.assertEqual(d['quote_text'], 'quoted caption')
        self.assertEqual(d['quote_status'], 'available')
        self.assertIn('visible alt', d['alt_text_json'])
        self.assertIn('https://cdn.example/image', d['image_fullsize_urls_json'])

    def test_external_preview_is_not_direct_image(self):
        d=embed_details({'$type':'app.bsky.embed.external#view','external':{'thumb':'https://example.org/thumb'}},{'$type':'app.bsky.embed.external'})
        self.assertEqual(d['has_direct_image'],'0')
        self.assertEqual(d['image_fullsize_urls_json'],'[]')

    def test_quote_unavailable_not_no_quote(self):
        d=embed_details({'$type':'app.bsky.embed.record#view','record':{'$type':'app.bsky.embed.record#viewNotFound'}},{'$type':'app.bsky.embed.record','record':{'uri':'at://quote'}})
        self.assertEqual(d['quote_status'],'unavailable')
        self.assertEqual(d['has_direct_image'],'0')

    @patch('fetch_public_posts.api', side_effect=OSError('network unavailable'))
    def test_failed_capture_keeps_unknown(self, mocked):
        d=collect(ROW)
        self.assertEqual(d['status'],'unavailable')
        self.assertNotIn('has_direct_image',d)

    @patch('fetch_public_posts.api', return_value={'posts':[{'uri':URI,'cid':'cid','record':{'text':'caption'}}]})
    def test_text_only_record(self, mocked):
        d=collect(ROW)
        self.assertEqual(d['status'],'record_retrieved')
        self.assertEqual(d['has_direct_image'],'0')
        self.assertEqual(d['text'],'caption')
        self.assertNotIn('expected_label',d)

    @patch('fetch_public_posts.api', return_value={'posts':[]})
    def test_no_matching_post(self, mocked):
        self.assertEqual(collect(ROW)['status'],'unavailable')

if __name__ == '__main__':
    unittest.main()
