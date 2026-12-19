"""合成回归，不访问站点，不使用私人链接。"""
import io
import json
import unittest
from unittest.mock import patch
from PIL import Image
from safe_http import validate, request
from wechat import tool_fetch_wechat
from xiaohongshu import parse_note, tool_fetch_note

WX = "https://mp.weixin.qq.com/s/Example"
NOTE = "https://www.xiaohongshu.com/explore/mocknote"
CDN = "https://pics.xhscdn.com/"

def page(note):
    envelope = {"noteData":{"data":{"noteData":note,"commentData":{"comments":[{"content":"样例评论"}]}}}}
    return "<script>window.__INITIAL_STATE__ = " + json.dumps(envelope) + ";</script>"

class Readers(unittest.TestCase):
    def test_site_whitelist(self):
        self.assertEqual(validate("https://xhslink.com/o/mocklink", "note").hostname, "xhslink.com")
        self.assertEqual(validate(WX, "article").hostname, "mp.weixin.qq.com")
        for url, lane in [
            ("http://www.xiaohongshu.com/explore/mock", "note"),
            ("https://www.xiaohongshu.com:1443/explore/mock", "note"),
            ("https://a@www.xiaohongshu.com/explore/mock", "note"),
            ("https://www.xiaohongshu.com.example.org/explore/mock", "note"),
            ("https://127.0.0.1/explore/mock", "note"),
            ("https://www.xiaohongshu.com/user/profile/mock", "note"),
            ("https://mp.weixin.qq.com/mp/verify", "article"),
            ("https://xhscdn.com.example.org/photo", "image"),
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate(url, lane)

    def test_local_network_blocked_before_connect(self):
        for addr in ["127.0.0.1", "10.1.2.3", "::ffff:127.0.0.1", "100.64.0.1", "224.0.0.1"]:
            with self.subTest(addr=addr), patch("socket.getaddrinfo", return_value=[(0,0,0,"",(addr,443))]), \
                 patch("socket.create_connection") as connect:
                with self.assertRaises(RuntimeError):
                    request(WX,"article")
                connect.assert_not_called()

    def test_xhs_redirect_checked(self):
        with patch("xiaohongshu.request", return_value=(302, None, "https://example.org/")) as get:
            self.assertEqual(tool_fetch_note({"url": NOTE})["error_code"], "REDIRECT_NOT_ALLOWED")
            get.assert_called_once()

    def test_xhs_does_not_visit_login(self):
        with patch("xiaohongshu.request", return_value=(302, None, "/login")) as get:
            self.assertEqual(tool_fetch_note({"url": NOTE})["error_code"], "ACCESS_RESTRICTED")
            get.assert_called_once()

    def test_xhs_denial_not_retried_or_parsed(self):
        with patch("xiaohongshu.request", return_value=(403, None, None)) as get:
            self.assertEqual(tool_fetch_note({"url": NOTE})["error_code"], "ACCESS_RESTRICTED")
            get.assert_called_once()

    def test_note_text_and_optional_comments(self):
        raw = page({"title":"样例小红书","desc":"undefined - 测试正文"})
        self.assertIn("undefined - 测试正文", parse_note(raw, 0, 0, 0)["text"])
        self.assertNotIn("样例评论", parse_note(raw, 0, 0, 0)["text"])
        self.assertIn("样例评论", parse_note(raw, 1, 0, 0)["text"])

    def test_video_cover_is_not_a_photo(self):
        with patch("xiaohongshu.image_bytes") as get:
            result = parse_note(page({"type":"video","imageList":[{"url":CDN+"a"}]}),0,6,0)
            self.assertEqual(result["images"], [])
            self.assertIn("不把封面", result["text"])
            get.assert_not_called()

    def test_photos_are_paged_and_deduplicated(self):
        def png(url):
            buf = io.BytesIO()
            Image.new("RGB",(6,8),("red" if url.endswith("a") else "blue")).save(buf,format="PNG")
            return buf.getvalue()
        raw = page({"imageList":[{"url":CDN+"a","fileId":"id1"},{"url":CDN+"a2","fileId":"id1"},{"url":CDN+"b"}]})
        with patch("xiaohongshu.image_bytes",side_effect=png) as get:
            a = parse_note(raw,0,1,0)
            b = parse_note(raw,0,1,1)
        self.assertEqual([x.args[0] for x in get.call_args_list],[CDN+"a",CDN+"b"])
        self.assertEqual(len(a["images"]),1)
        self.assertIn("image_offset=1",a["text"])
        self.assertNotEqual(a["images"][0]["data"],b["images"][0]["data"])

    def test_wechat_nested_body_no_scripts(self):
        html = '<meta property="og:title" content="样例标题"><div id="js_content"><section><p>第一段</p><section><p>第二段</p></section><script>不要读取</script></section></div>'
        with patch("wechat._wechat_fetch",return_value=(200,html,None)):
            result=json.loads(tool_fetch_wechat({"url":WX}))
        self.assertTrue(result["ok"])
        self.assertEqual(result["content"].split(),["第一段","第二段"])

    def test_wechat_distinguishes_no_content_and_verification(self):
        for html,code in [("<h1>样例标题</h1>","NO_ARTICLE_BODY"),("<h1>安全验证</h1>","VERIFY_REQUIRED")]:
            with patch("wechat._wechat_fetch",return_value=(200,html,None)):
                self.assertEqual(json.loads(tool_fetch_wechat({"url":WX}))["error_code"],code)

    def test_wechat_does_not_follow_verification(self):
        with patch("wechat._wechat_fetch",return_value=(302,None,"/mp/verify")) as get:
            self.assertEqual(json.loads(tool_fetch_wechat({"url":WX}))["error_code"], "VERIFY_REQUIRED")
            get.assert_called_once()

if __name__ == "__main__":
    unittest.main()
