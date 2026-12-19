"""User-supplied viewport snapshots; never fetched or sent onward here."""
import json
import math
import re
from statistics import median
from douyin import canonical, clean, media_url, target

LABELS = {"followers","following","works","total_likes","likes","comments","shares","favorites","views"}
LABEL_ALIAS = {"粉丝":"followers","关注":"following","作品":"works","获赞":"total_likes",
               "点赞":"likes","评论":"comments","分享":"shares","收藏":"favorites","播放":"views"}

def count_value(v):
    raw=clean(str(v),30)
    m=re.fullmatch(r"(\d{1,12}(?:[.]\d{1,3})?)\s*([万亿wW]?)",raw.replace(",",""))
    if not m:
        return None
    factor={"":1,"w":10_000,"万":10_000,"亿":100_000_000}[m[2].lower()]
    ans=float(m[1])*factor
    if ans>1e14 or not math.isfinite(ans) or (not m[2] and ans%1):
        return None
    return {"display":raw,"value":int(round(ans)),"approximate":bool(m[2])}

def normalize_metrics(obj):
    if not isinstance(obj,dict):
        return {}
    out={}
    for k,v in obj.items():
        k=LABEL_ALIAS.get(k,k)
        parsed=count_value(v)
        if k in LABELS and parsed is not None:
            out[k]=parsed
    return out

def parsed_link(value):
    try:
        _,k,key=target(value)
    except (ValueError,TypeError):
        return None
    return (k,key) if key else None

def as_list(v):
    return v if isinstance(v,list) else []

def parse_snapshot(raw):
    try:
        if len(raw.encode("utf-8"))>180_000:
            raise ValueError
        x=json.loads(raw)
        if not isinstance(x,dict) or x.get("schema")!="douyin-visible-v1":
            raise ValueError
        link=parsed_link(x.get("url"))
        if not link:
            raise ValueError
    except (AttributeError,ValueError,TypeError,RecursionError):
        return {"ok":False,"code":"INVALID_SNAPSHOT","message":"请提供本工具导出的抖音可见快照 JSON。"}
    kind,key=link
    work=[]
    seen=set()
    for row in as_list(x.get("works"))[:50]:
        if not isinstance(row,dict):
            continue
        here=parsed_link(row.get("url"))
        if not here or here[0] not in ("note","video") or here in seen:
            continue
        seen.add(here)
        work.append({"url":canonical(*here),"title":clean(row.get("title"),200),
                     "metrics":normalize_metrics(row.get("metrics"))})
    # 评论不保留账号名，只处理自己勾选导出的当前可见文本。
    comments=list(dict.fromkeys(filter(None,(clean(v,420) for v in as_list(x.get("comments"))[:16]))))
    gallery=list(dict.fromkeys(filter(None,(media_url(v) for v in as_list(x.get("gallery"))[:12]))))
    caption=clean(x.get("caption"),5000)
    title=clean(x.get("title"),300)
    return {"ok":True,"source":"user_selected_visible_snapshot","kind":kind,"url":canonical(kind,key),
            "title":title,"caption":caption,"about":clean(x.get("about"),1000),
            "subtitles_visible":clean(x.get("subtitles_visible"),1800),
            "tags":list(dict.fromkeys(re.findall(r"#([\w\u4e00-\u9fff]{1,32})",caption)))[:12],
            "observed_at":clean(x.get("observed_at"),40),
            "metrics":normalize_metrics(x.get("metrics")),"works_visible":work,
            "gallery_visible":gallery if kind=="note" else [],"comments_visible":comments,
            "limits":"仅当前视口，未滚动或翻页；缺数不当作零。字幕仅为当时屏幕可见，不是完整转写。"}

def compare(pages):
    out=[]
    for raw in pages:
        x=parse_snapshot(raw)
        if not x["ok"]:
            return x
        rows=x["works_visible"]
        if x["kind"]!="profile":
            rows=[{"url":x["url"],"metrics":x["metrics"],"title":x["title"]}]
        metrics={}
        for k in ("likes","comments","shares","favorites","views"):
            v=[row["metrics"][k] for row in rows if k in row["metrics"]]
            if v:
                metrics[k]={"known_n":len(v),"median":median(kv["value"] for kv in v),
                            "includes_rounded_counts":any(a["approximate"] for a in v)}
        out.append({"url":x["url"],"title":x["title"],"about":x["about"],"observed_at":x["observed_at"],
                    "works_n":len(rows),"sample_metrics":metrics,"title_examples":[q["title"] for q in rows[:5] if q["title"]]})
    return {"ok":True,"sources":out,"limits":"非随机小样本，不推断全账号或收入；不同口径不要直接横比。",
            "analysis_guide":"引用样本链接，分开写观察、假设和待补证据；给两三个可以试验的内容方向，别编造播放、收入、粉丝画像、完整评论或广告转化。"}
