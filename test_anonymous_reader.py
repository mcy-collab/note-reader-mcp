from unittest import TestCase
from unittest.mock import Mock
from anonymous_reader import read_anonymous_share
URL="https://www.douyin.com/note/7710000000000"
def empty(code="NO_CONTENT",url=URL):
    return {"ok":False,"code":code,"url":url}
class AnonymousTest(TestCase):
    def test_only_empty_public_document_falls_back(self):
        for code in ("ACCESS_REQUIRED","RATE_LIMITED","INVALID_URL","UPSTREAM_FAILED"):
            render=Mock()
            self.assertEqual(read_anonymous_share("x",lambda _:empty(code),render)["code"],code)
            render.assert_not_called()
    def test_rendered_same_path_and_reduced_metadata(self):
        render=Mock(return_value={"status":"OK","title":"图文","caption":"正文","author":"作者",
                                  "metrics":{"likes":"9","comments":"2"},"visible_picture_count":1,"private":"not returned"})
        v=read_anonymous_share("short",lambda _:empty(),render)
        render.assert_called_once_with(URL)
        self.assertEqual((v["source"],v["author"],v["visible_picture_count"]),("anonymous_chrome_visible","作者",1))
        self.assertNotIn("private",v)
        self.assertIn("comments",v["missing"])
    def test_renderer_restriction_stops(self):
        v=read_anonymous_share("x",lambda _:empty(),lambda _:{"status":"ACCESS_REQUIRED"})
        self.assertEqual(v["code"],"ACCESS_REQUIRED")
    def test_invalid_fallback_host_is_never_opened(self):
        render=Mock()
        read_anonymous_share("x",lambda _:empty(url="https://example.com/note/7710000000000"),render)
        render.assert_not_called()
