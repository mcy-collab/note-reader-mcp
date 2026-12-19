"""Single-link, credential-free public Douyin reader."""
import http.client
from html.parser import HTMLParser
import ipaddress
import json
import re
import socket
import ssl
from urllib.parse import urljoin, urlsplit

HOSTS = {"v.douyin.com", "www.douyin.com", "douyin.com", "m.douyin.com", "www.iesdouyin.com"}
REDIRECT = {301, 302, 303, 307, 308}
MAX_DOC = 3_000_000
ITEM = r"[0-9]{8,24}"
SEC_ID = r"[A-Za-z0-9_-]{6,160}"

def target(url):
    if not isinstance(url,str) or len(url)>5000 or any(c.isspace() or ord(c)>126 or c=="\\" for c in url):
        raise ValueError
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname not in HOSTS or u.username is not None or u.password is not None or u.port not in (443,None):
        raise ValueError
    path=u.path.rstrip("/")
    if u.hostname=="v.douyin.com" and re.fullmatch(r"/[A-Za-z0-9_-]{3,64}",path):
        return u,"short",None
    m=re.fullmatch(r"/(?:(?:share)/)?(video|note)/("+ITEM+r")",path)
    if m:
        return u,*m.groups()
    m=re.fullmatch(r"/(?:share/)?user/("+SEC_ID+r")",path)
    if m:
        return u,"profile",m[1]
    raise ValueError

def shared(text):
    picks={}
    for url in re.findall(r'https://[^\s<>"“”‘’；，。！、）》】]+',text):
        url=url.rstrip(");,!?]}")
        try:
            _,kind,key=target(url)
        except ValueError:
            continue
        picks.setdefault((kind,key or url),url)
    if len(picks)!=1:
        raise ValueError("请发一条 HTTPS 抖音分享链接、作品链接或主页链接。")
    return next(iter(picks.values()))

def canonical(kind,key):
    part="user" if kind=="profile" else kind
    return f"https://www.douyin.com/{part}/{key}"

def pinned_get(u):
    host=u.hostname
    records=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    ips=list(dict.fromkeys(r[4][0] for r in records))
    if not ips:
        raise OSError("No DNS answer")
    for p in ips:
        addr=ipaddress.ip_address(p)
        addr=getattr(addr,"ipv4_mapped",None) or addr
        if not addr.is_global or addr.is_multicast or addr.is_reserved:
            raise ValueError("地址受限")
    conn=http.client.HTTPSConnection(host,443,timeout=8)
    with socket.create_connection((ips[0],443),timeout=8) as raw:
        try:
            conn.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=host)
            conn.request("GET",u.path+(("?"+u.query) if u.query else ""),headers={
                "Accept":"text/html,application/xhtml+xml","User-Agent":"DouyinReadMCP/0.1",
                "Accept-Language":"zh-CN,zh;q=0.9",
            })
            with conn.getresponse() as res:
                if res.status!=200:
                    return res.status,None,res.getheader("Location") if res.status in REDIRECT else None
                if (res.getheader("Content-Type") or "").split(";")[0].strip().lower() not in ("text/html","application/xhtml+xml"):
                    return 200,None,None
                data=res.read(MAX_DOC+1)
                if len(data)>MAX_DOC:
                    raise ValueError("文档过大")
                return 200,data.decode("utf-8","replace"),None
        finally:
            conn.close()

class PublicHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta={}
        self.title=[]
        self.ld=[]
        self.in_title=False
        self.in_ld=False
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag=="meta":
            k=(d.get("property") or d.get("name") or "").lower()
            if k in {"og:title","og:description","og:image","description","author",
                     "og:type","article:published_time","robots"} and k not in self.meta:
                self.meta[k]=(d.get("content") or "")[:5000]
        elif tag=="title":
            self.in_title=True
        elif tag=="script" and d.get("type","").lower()=="application/ld+json" and len(self.ld)<6:
            self.in_ld=True
            self.ld.append("")
    def handle_endtag(self,tag):
        if tag=="title":
            self.in_title=False
        if tag=="script":
            self.in_ld=False
    def handle_data(self,data):
        if self.in_title and len(self.title)<6:
            self.title.append(data[:500])
        elif self.in_ld and len(self.ld[-1])<120_000:
            self.ld[-1]+=data[:120_000]

def clean(v,n=1000):
    return re.sub(r"\s+"," ",v).strip()[:n] if isinstance(v,str) else ""

def media_url(value):
    if not isinstance(value,str) or len(value)>2500:
        return None
    try:
        u=urlsplit(value)
        if (u.scheme=="https" and u.hostname and u.port in (443,None)
            and u.username is None and u.password is None
            and any(u.hostname.endswith("."+h) for h in ("douyinpic.com","douyin.com","byteimg.com","douyincdn.com","pstatp.com"))):
            return u._replace(query="",fragment="").geturl()
    except ValueError:
        pass
    return None

def _d(obj):
    return obj if isinstance(obj,dict) else {}

def out_error(code,kind=None,key=None):
    messages={
        "INVALID_URL":"请发一条公开作品、主页或抖音分享短链。",
        "ACCESS_REQUIRED":"站点要求登录或验证，已停止；可在正常打开的页面手动导出可见快照。",
        "RATE_LIMITED":"站点限制访问频率，已停止。",
        "REDIRECT_NOT_ALLOWED":"跳转目标不是已支持的抖音公开页面，已停止。",
        "NO_CONTENT":"站点没有返回可用的公开作品内容；不能当成作品已删除。",
        "UPSTREAM_FAILED":"上游连接失败、返回错误或超出大小限制。",
    }
    out={"ok":False,"code":code,"message":messages[code],"source":"public_web"}
    if kind and key:
        out.update(kind=kind,url=canonical(kind,key))
    return out

def public_fields(html,kind,key):
    p=PublicHTML()
    p.feed(html); p.close()
    m=p.meta
    title=clean(m.get("og:title") or "".join(p.title),300)
    if re.fullmatch(r"(?:安全验证|登录抖音|请登录|访问验证|访问受限|验证码)(?:\s*[-–—|]\s*抖音)?",title,re.I):
        return out_error("ACCESS_REQUIRED",kind,key)
    cap=clean(m.get("og:description"),3000)
    rec={}
    for chunk in p.ld:
        try:
            val=json.loads(chunk)
        except (ValueError,RecursionError):
            continue
        nodes=val if isinstance(val,list) else _d(val).get("@graph",[val])
        if isinstance(nodes,list):
            rec=next((n for n in nodes if isinstance(n,dict) and n.get("@type") in
                      ("VideoObject","ImageGallery","SocialMediaPosting","ProfilePage")),{})
            if rec:
                ref=rec.get("url")
                if isinstance(ref,str):
                    try:
                        _,k,rkey=target(ref)
                    except ValueError:
                        rec={};continue
                    if (k,rkey)!=(kind,key):
                        rec={};continue
                break
    generic=r"(?:抖音|抖音短视频|抖音网页版|抖音官方网站|抖音-记录美好生活)(?:\s*[|–—-].*)?"
    if re.fullmatch(generic,title,re.I):
        title=""
    if not title and not rec:
        return out_error("NO_CONTENT",kind,key)
    if cap and any(t in cap for t in ("记录美好生活","抖音是一个帮助用户","打开抖音发现更多")):
        cap=""
    author=clean(_d(rec.get("author")).get("name") or m.get("author"),120)
    caption=clean(rec.get("description") or cap,3000)
    cover=media_url(m.get("og:image"))
    return {"ok":True,"kind":kind,"url":canonical(kind,key),"source":"public_web",
            "title":clean(rec.get("name"),300) or title,"caption":caption,"author":author,
            "published_at":clean(rec.get("uploadDate") or m.get("article:published_time"),80),
            "cover_url":cover,"cover_is_not_gallery":True,
            "tags":list(dict.fromkeys(re.findall(r"#([\w\u4e00-\u9fff]{1,32})",caption)))[:12],
            "missing":["gallery","comments","work_list","spoken_audio","frame_analysis","private_metrics"]}

def read_share(text,fetch=pinned_get):
    try:
        u,kind,key=target(shared(text))
    except (ValueError,TypeError):
        return out_error("INVALID_URL")
    try:
        for _ in range(4):
            st,data,loc=fetch(u)
            if st in (401,403):
                return out_error("ACCESS_REQUIRED",kind,key)
            if st==429:
                return out_error("RATE_LIMITED",kind,key)
            if st in REDIRECT and loc:
                n=urlsplit(urljoin(u.geturl(),loc))
                if n.hostname in HOSTS and re.search(r"/(?:login|sso|captcha|verify)(?:/|$)",n.path,re.I):
                    return out_error("ACCESS_REQUIRED",kind,key)
                try:
                    nxt,nk,nid=target(n.geturl())
                except ValueError:
                    return out_error("REDIRECT_NOT_ALLOWED",kind,key)
                if key is not None and (nk,nid)!=(kind,key):
                    return out_error("REDIRECT_NOT_ALLOWED",kind,key)
                u,kind,key=nxt,nk,nid
                continue
            if st==200:
                return public_fields(data,kind,key) if data and key else out_error("NO_CONTENT",kind,key)
            return out_error("NO_CONTENT" if st in (404,410) else "UPSTREAM_FAILED",kind,key)
        return out_error("REDIRECT_NOT_ALLOWED",kind,key)
    except (OSError,ValueError,http.client.HTTPException):
        return out_error("UPSTREAM_FAILED",kind,key)
