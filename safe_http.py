"""Bounded, credential-free HTTPS requests to publication hosts only."""
import http.client
import ipaddress
import socket
import ssl
from urllib.parse import urlsplit

NOTE_HOSTS = frozenset({"xhslink.com", "www.xiaohongshu.com", "m.xiaohongshu.com", "xiaohongshu.com"})
WX_HOST = "mp.weixin.qq.com"
REDIRECTS = frozenset({301, 302, 303, 307, 308})
PAGE_LIMIT = 5 * 1024 * 1024
IMAGE_LIMIT = 5 * 1024 * 1024

def validate(url, lane):
    if (not isinstance(url, str) or len(url) > 4096 or
            any(ord(c) <= 32 or ord(c) >= 127 or c == "\\" for c in url)):
        raise ValueError("链接格式无效")
    u = urlsplit(url)
    h = u.hostname or ""
    if u.scheme != "https" or u.port not in (None, 443) or u.username is not None or u.password is not None:
        raise ValueError("只接受无凭据的 HTTPS 链接")
    if lane == "article":
        allowed = h == WX_HOST and (u.path == "/s" or u.path.startswith("/s/"))
    elif lane == "note":
        parts = u.path.rstrip("/").split("/")
        allowed = h in NOTE_HOSTS and (
            h == "xhslink.com" and len(parts) == 3 and parts[1] in ("a", "o", "m") and parts[2].isalnum()
            or h != "xhslink.com" and (
                len(parts) == 3 and parts[1] == "explore" and parts[2].isalnum()
                or len(parts) == 4 and parts[1:3] == ["discovery", "item"] and parts[3].isalnum()
            )
        )
    elif lane == "image":
        allowed = h.endswith(".xhscdn.com")
    else:
        allowed = False
    if not allowed:
        raise ValueError("不是支持的公开链接")
    return u

def request(url, lane):
    u = validate(url, lane)
    h = u.hostname
    resolved = socket.getaddrinfo(h, 443, type=socket.SOCK_STREAM)
    if not resolved:
        raise RuntimeError("DNS 解析失败")
    addresses = tuple(dict.fromkeys(x[4][0] for x in resolved))
    for raw in addresses:
        addr = ipaddress.ip_address(raw)
        addr = getattr(addr, "ipv4_mapped", None) or addr
        if not addr.is_global or addr.is_multicast or addr.is_reserved:
            raise RuntimeError("目标落在受限网段，已拒绝")
    conn = http.client.HTTPSConnection(h, 443, timeout=10)
    with socket.create_connection((addresses[0], 443), timeout=10) as raw:
        try:
            conn.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=h)
            path = (u.path or "/") + (("?" + u.query) if u.query else "")
            accepts = "image/png,image/jpeg,image/webp" if lane == "image" else "text/html,application/xhtml+xml"
            conn.request("GET", path, headers={"Accept": accepts, "Accept-Language": "zh-CN,zh;q=0.9",
                                                 "User-Agent": "NoteReaderMCP/0.1"})
            with conn.getresponse() as res:
                status = res.status
                kind = (res.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
                if status != 200:
                    return status, None, res.getheader("Location") if status in REDIRECTS else None
                mime = ("image/jpeg", "image/png", "image/webp") if lane == "image" else ("text/html", "application/xhtml+xml")
                if kind not in mime:
                    return status, None, None
                limit = IMAGE_LIMIT if lane == "image" else PAGE_LIMIT
                data = res.read(limit + 1)
                if len(data) > limit:
                    raise RuntimeError("页面超过 5MB 上限")
                return status, data, None
        finally:
            conn.close()

def image_bytes(url):
    status, data, _ = request(url, "image")  # 不跟随 CDN 跳转
    if status != 200 or data is None:
        raise ValueError("未返回可用图片")
    return data
