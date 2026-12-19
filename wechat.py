import json
import re
import urllib.parse
from safe_http import request, validate

WECHAT_HOST = 'mp.weixin.qq.com'

def _wechat_url_ok(url):
    try:
        return validate(url, "article"), None
    except ValueError:
        return None, "只接受 https://mp.weixin.qq.com 的 /s 公开文章链接"

def _wechat_fetch(u):
    status, data, location = request(u.geturl(), "article")
    return status, data.decode("utf-8", "replace") if data is not None else None, location

class _WechatArticleHTML:
    BOUNDARY = frozenset(("br", "p", "section", "div", "li", "blockquote",
                          "h1", "h2", "h3", "h4", "h5", "h6", "tr"))
    VOID = frozenset(("area", "base", "br", "col", "embed", "hr", "img",
                      "input", "link", "meta", "param", "source", "track", "wbr"))
    IGNORE = frozenset(("script", "style", "noscript", "template", "svg"))
    STATUS_CLASS = frozenset(("weui-msg__title", "weui-msg__desc", "page_msg",
                              "msg_title", "msg_desc"))

    def __init__(self):
        from html.parser import HTMLParser
        state = self
        class Parser(HTMLParser):
            def handle_starttag(self, tag, attrs):
                state.start(tag, attrs)
            def handle_endtag(self, tag):
                state.end(tag)
            def handle_startendtag(self, tag, attrs):
                state.start(tag, attrs)
                if tag not in state.VOID:
                    state.end(tag)
            def handle_data(self, data):
                state.text(data)
        self.parser = Parser(convert_charrefs=True)
        self.stack = []
        self.meta = {}
        self.body = {1: [], 2: []}
        self.headings = {"title": [], "headline": [], "account": [], "status": []}
        self.context = (0, frozenset(), False)

    def start(self, tag, attrs):
        at = dict(attrs)
        a_id = at.get("id") or ""
        css = set((at.get("class") or "").split())
        scope, label, skip = self.context
        top = set(label)
        if tag == "meta" and not skip:
            key = (at.get("property") or at.get("name") or "").casefold()
            if key in ("og:title", "article:published_time"):
                self.meta[key] = (at.get("content") or "").strip()
        if not skip and not scope:
            if a_id == "js_content":
                scope = 2
            elif "rich_media_content" in css:
                scope = 1
        if tag == "title":
            top.add("title")
        if tag == "h1" or a_id == "activity-name":
            top.add("headline")
        if a_id == "js_name":
            top.add("account")
        if tag in ("h1", "h2") or css & self.STATUS_CLASS:
            top.add("status")
        if tag in self.IGNORE or "hidden" in at or at.get("aria-hidden") == "true":
            skip = True
        if scope and not skip and tag in self.BOUNDARY:
            self.body[scope].append("\n")
        if tag not in self.VOID:
            self.stack.append((tag, self.context))
            self.context = (scope, frozenset(top), skip)

    def end(self, tag):
        for pos in range(len(self.stack) - 1, -1, -1):
            entry_tag, prev = self.stack[pos]
            if entry_tag != tag:
                continue
            scope, _, skip = self.context
            if scope and not skip and tag in self.BOUNDARY:
                self.body[scope].append("\n")
            self.context = prev
            del self.stack[pos:]
            return

    def text(self, data):
        scope, labels, skip = self.context
        if skip:
            return
        if scope:
            self.body[scope].append(re.sub(r"\s+", " ", data))
        else:
            for label in labels:
                self.headings[label].append(data)

    def feed(self, document):
        self.parser.feed(document)
        self.parser.close()

    def field(self, name):
        return re.sub(r"\s+", " ", "".join(self.headings[name])).strip()

    def content(self):
        for index in (2, 1):
            value = "".join(self.body[index])
            value = re.sub(r"[ \t\u00a0]+", " ", value)
            value = re.sub(r" *\n *", "\n", value)
            value = re.sub(r"\n{3,}", "\n\n", value).strip()
            if value:
                return value
        return ""


def _wechat_parse(html):
    import datetime
    import html as H
    p = _WechatArticleHTML()
    p.feed(html)
    title = p.meta.get("og:title") or p.field("headline")
    author = p.field("account")
    if not author:
        m = re.search(r"""\bvar\s+nickname\s*=\s*(['"])(.*?)\1""", html)
        if m:
            author = H.unescape(m.group(2)).strip()
    tz = datetime.timezone(datetime.timedelta(hours=8))
    published = ""
    canonical = p.meta.get("article:published_time")
    if canonical:
        try:
            d = datetime.datetime.fromisoformat(canonical.replace("Z", "+00:00"))
            published = (d.astimezone(tz) if d.tzinfo else d).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
    if not published:
        m = re.search(r"""\bvar\s+ct\s*=\s*['"]?(\d{9,11})\b|['"]publish_time['"]\s*:\s*['"]?(\d{9,11})\b""", html)
        if m:
            try:
                published = datetime.datetime.fromtimestamp(int(m.group(1) or m.group(2)), tz).strftime("%Y-%m-%d %H:%M")
            except (ValueError, OverflowError, OSError):
                pass
    return title, author, published, p.content(), (p.field("title") + " " + p.field("status"))


def _wechat_error(code, message, http_status=None):
    result = {"ok": False, "error": message, "error_code": code}
    if http_status is not None:
        result["http_status"] = http_status
    return json.dumps(result, ensure_ascii=False)


def tool_fetch_wechat(args):
    import socket
    url = args.get("url")
    if not isinstance(url, str) or not url.strip():
        return _wechat_error("INVALID_URL", "url 不能为空")
    try:
        max_chars = int(args.get("max_chars") or 12000)
    except (TypeError, ValueError, OverflowError):
        max_chars = 12000
    max_chars = max(500, min(max_chars, 30000))
    u, err = _wechat_url_ok(url.strip())
    if err:
        return _wechat_error("INVALID_URL", err)
    try:
        status, html, loc = _wechat_fetch(u)
        if status in (301, 302, 303, 307, 308):
            if not loc:
                return _wechat_error("INVALID_REDIRECT", "微信返回跳转，但没有提供跳转地址", status)
            # Standard same-origin relative links only; reject any target outside the existing allowlist.
            target = urllib.parse.urljoin(u.geturl(), loc)
            end = urllib.parse.urlsplit(target)
            if (end.scheme == "https" and end.hostname == WECHAT_HOST
                    and end.username is None and end.password is None and end.port in (None, 443)
                    and re.search(r"^/mp/[^?#]*?(?:captcha|verify)", end.path, re.I)):
                return _wechat_error("VERIFY_REQUIRED", "微信把文章跳转到验证入口，请在微信中打开；未继续请求", status)
            u2, err2 = _wechat_url_ok(target)
            if err2:
                return _wechat_error("REDIRECT_NOT_ALLOWED", "跳转到非白名单地址，未继续请求", status)
            status, html, loc = _wechat_fetch(u2)
            if status in (301, 302, 303, 307, 308):
                return _wechat_error("TOO_MANY_REDIRECTS", "重定向次数过多", status)
    except (socket.timeout, TimeoutError):
        return _wechat_error("UPSTREAM_TIMEOUT", "微信上游响应超时")
    except RuntimeError as e:
        # Only three locally raised guard errors can reach this path.
        allowed = ("DNS 解析失败", "目标落在受限网段，已拒绝", "页面超过 5MB 上限")
        return _wechat_error("FETCH_REJECTED", str(e) if str(e) in allowed else "无法读取上游响应")
    except Exception as e:
        return _wechat_error("FETCH_FAILED", "抓取失败：%s" % type(e).__name__)
    if status == 429:
        return _wechat_error("RATE_LIMITED", "微信上游返回访问频率限制", status)
    if status in (401, 403):
        return _wechat_error("ACCESS_RESTRICTED", "微信上游拒绝访问；工具不会登录或绕过验证", status)
    if status in (404, 410):
        return _wechat_error("ARTICLE_UNAVAILABLE", "微信上游返回文章不可用", status)
    if status != 200:
        return _wechat_error("UPSTREAM_HTTP", "微信上游返回 HTTP %s" % status, status)
    if html is None:
        return _wechat_error("NOT_HTML", "微信上游未返回网页内容", status)
    try:
        title, author, published, body, headings = _wechat_parse(html)
    except Exception:
        return _wechat_error("PARSE_FAILED", "无法解析微信返回的网页", status)
    if not body:
        # Match explicit current page headings only, not the wording of an actual article.
        if re.search(r"环境异常|访问异常|安全验证|验证后继续|请在微信客户端打开|请使用微信打开", headings):
            return _wechat_error("VERIFY_REQUIRED", "微信页面要求验证或在微信内打开；未读取正文", status)
        if re.search(r"访问过于频繁|访问频繁|请求过于频繁", headings):
            return _wechat_error("RATE_LIMITED", "微信页面提示访问频率限制", status)
        if re.search(r"内容已被发布者删除|内容已删除|文章已删除|内容已失效|内容已不可见|此内容无法查看|该内容暂时无法查看", headings):
            return _wechat_error("ARTICLE_UNAVAILABLE", "微信页面明确提示内容不可用", status)
        return _wechat_error("NO_ARTICLE_BODY", "微信返回了网页，但未识别到文章正文；不能判断为验证或删除", status)
    if not title:
        return _wechat_error("MISSING_TITLE", "返回了正文容器，但无法确认文章标题", status)
    total = len(body)
    truncated = total > max_chars
    if truncated:
        body = body[:max_chars] + "\n〔已截断，原文 %d 字，返回 %d 字〕" % (total, max_chars)
    result = {"ok": True, "title": title, "author": author, "published_at": published,
              "word_count": total, "truncated": truncated, "content": body}
    missing = [name for name in ("author", "published_at") if not result[name]]
    if missing:
        result["metadata_missing"] = missing
    return json.dumps(result, ensure_ascii=False)
