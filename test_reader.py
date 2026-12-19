import json
import unittest
from unittest.mock import patch
from douyin import read_share, public_fields, pinned_get, target, shared
from snapshots import parse_snapshot, compare, count_value
NOTE="https://www.douyin.com/note/123456789012"
SHORT="https://v.douyin.com/Abc_012/"
PROFILE="https://www.douyin.com/user/NA123456789"
def snapshot(**fields):
    return json.dumps({"schema":"douyin-visible-v1","url":PROFILE,**fields})
class Reader(unittest.TestCase):
    def test_short_share(self):
        self.assertEqual(shared("复制打开抖音，看这一条！ "+SHORT+" 09/10"),SHORT)
        with self.assertRaises(ValueError):
            shared(SHORT+" "+NOTE)
    def test_host_port_scope(self):
        for u in ["https://a@www.douyin.com/note/123456789012",
                  "https://www.douyin.com.example.com/note/123456789012",
                  "https://www.douyin.com:1443/note/123456789012","https://www.douyin.com/search/x",
                  "http://www.douyin.com/note/123456789012","https://www.douyin.com\\\\@evil.test/note/123456789012"]:
            with self.subTest(u=u),self.assertRaises(ValueError):target(u)
    def test_short_route_returns_own_note(self):
        st=iter([(302,None,"https://www.iesdouyin.com/share/note/123456789012/"),
                 (200,'<meta property="og:title" content="湖边散步"><meta property="og:description" content="在公园里 #徒步">',None)])
        x=read_share(SHORT,lambda _:next(st))
        self.assertTrue(x["ok"]);self.assertEqual(x["url"],NOTE)
        self.assertEqual(x["tags"],["徒步"])
    def test_login_not_fetched(self):
        calls=[]
        def upstream(u):
            calls.append(u.geturl()); return 302,None,"https://www.douyin.com/login"
        self.assertEqual(read_share(SHORT,upstream)["code"],"ACCESS_REQUIRED");self.assertEqual(len(calls),1)
    def test_rate_limit_not_retried(self):
        self.assertEqual(read_share(NOTE,lambda _:(429,None,None))["code"],"RATE_LIMITED")
    def test_redirect_does_not_substitute_work(self):
        self.assertEqual(read_share(NOTE,lambda _:(302,None,"https://www.douyin.com/note/5678901234"))["code"],"REDIRECT_NOT_ALLOWED")
        self.assertEqual(read_share(SHORT,lambda _:(302,None,"https://127.0.0.1/"))["code"],"REDIRECT_NOT_ALLOWED")
    def test_private_ip_never_connected(self):
        for ip in ["127.0.0.1","10.0.0.1","::ffff:10.0.0.1","224.0.0.1"]:
            with patch("socket.getaddrinfo",return_value=[(0,0,0,"",(ip,443))]),patch("socket.create_connection") as connect:
                with self.assertRaises(ValueError):pinned_get(target(NOTE)[0])
                connect.assert_not_called()
    def test_metadata_keeps_cover_separate(self):
        html='<title>周末跑步</title><meta property="og:image" content="https://pic.douyinpic.com/c.png?tracking=hidden">'
        x=public_fields(html,"video","123456789012")
        self.assertTrue(x["cover_is_not_gallery"]);self.assertNotIn("?",x["cover_url"]);self.assertIn("gallery",x["missing"])
    def test_old_and_empty_pages(self):
        self.assertEqual(public_fields("<title>安全验证</title>","note","123456789012")["code"],"ACCESS_REQUIRED")
        self.assertEqual(public_fields("<title>抖音</title>","note","123456789012")["code"],"NO_CONTENT")
    def test_snapshot_avoids_hidden_values_and_non_douyin(self):
        x=parse_snapshot(snapshot(works=[{"url":NOTE,"title":"样例","metrics":{"点赞":"12","views":None}},
                                         {"url":NOTE,"title":"重复"},
                                         {"url":"https://example.org/note/123456789012"}],
                                  metrics={"粉丝":"1.2万","获赞":"13","其他":99},
                                  cookies="dummy",comments=["同一条","同一条"]))
        self.assertEqual(len(x["works_visible"]),1)
        self.assertEqual(x["metrics"]["followers"],{"display":"1.2万","value":12000,"approximate":True})
        self.assertNotIn("views",x["works_visible"][0]["metrics"]);self.assertNotIn("cookies",x)
        self.assertEqual(x["comments_visible"],["同一条"])
    def test_video_snapshot_ignores_gallery(self):
        x=parse_snapshot(snapshot(url=NOTE.replace("/note/","/video/"),gallery=["https://pic.douyinpic.com/f.png"]))
        self.assertEqual(x["gallery_visible"],[])
    def test_compare_only_known_counts(self):
        data=snapshot(works=[{"url":NOTE,"metrics":{"likes":"20"}},
                             {"url":NOTE.replace("012","013"),"metrics":{"likes":"40"}},
                             {"url":NOTE.replace("012","014"),"metrics":{}}])
        x=compare([data])["sources"][0]
        self.assertEqual(x["works_n"],3);self.assertEqual(x["sample_metrics"]["likes"]["median"],30)
        self.assertEqual(x["sample_metrics"]["likes"]["known_n"],2)
        self.assertIsNone(count_value("未知"))
    def test_malformed_snapshot(self):
        for raw in ["[]","{}",snapshot(url=SHORT),snapshot(url=PROFILE.replace("douyin.com","example.com"))]:
            self.assertFalse(parse_snapshot(raw)["ok"])
if __name__=="__main__":
    unittest.main()
