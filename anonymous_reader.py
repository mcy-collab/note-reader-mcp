"""Anonymous rendered-page fallback for genuinely public Douyin works."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from douyin import read_share, target, canonical, clean, out_error
from snapshots import normalize_metrics

HERE = Path(__file__).resolve().parent
def run_renderer(url):
    if os.environ.get("DOUYIN_DISABLE_BROWSER")=="1":
        return {"status":"RENDERER_DISABLED"}
    configured=os.environ.get("DOUYIN_NODE_PATH")
    if configured:
        node=configured if Path(configured).is_absolute() and os.access(configured,os.X_OK) else None
    else:
        node=shutil.which("node")
    if not node:
        return {"status":"RENDERER_UNAVAILABLE"}
    try:
        # Never pass pasted share text or frontend query parameters to Chrome.
        p=subprocess.run([node,str(HERE/'public_chrome.cjs'),url],cwd=HERE,timeout=37,capture_output=True,check=True)
        if len(p.stdout)>32_000:
            return {"status":"RENDERER_UNAVAILABLE"}
        r=json.loads(p.stdout)
        return r if isinstance(r,dict) else {"status":"RENDERER_UNAVAILABLE"}
    except (OSError,ValueError,subprocess.SubprocessError):
        return {"status":"RENDERER_UNAVAILABLE"}

def read_anonymous_share(share, static=read_share, renderer=run_renderer):
    raw=static(share)
    # Explicit access restrictions/rate limits/errors are terminal, never rerouted.
    if raw.get("ok") or raw.get("code")!="NO_CONTENT" or not raw.get("url"):
        return raw
    try:
        _,kind,key=target(raw["url"])
    except (ValueError,TypeError):
        return raw
    if kind not in ("video","note","profile") or not key:
        return raw
    u=canonical(kind,key)
    r=renderer(u)
    status=r.get("status")
    if status in ("ACCESS_REQUIRED","RATE_LIMITED"):
        return out_error(status,kind,key)
    title=clean(r.get("title"),300)
    if status!="OK" or not title:
        if status=="RENDERER_DISABLED":
            return {**raw,"renderer":"disabled","message":"公开网页没有静态正文，已按设置关闭匿名浏览器回退。"}
        if status=="RENDERER_UNAVAILABLE":
            return {**raw,"renderer":"unavailable","message":"公开网页没有静态正文，且匿名 Chrome 读取器当前不可用。可按 README 安装 Node 依赖及普通 Chrome。"}
        return raw
    cap=clean(r.get("caption"),1800)
    missing=["comments","work_list","spoken_audio","frame_analysis","private_metrics"]
    pics=r.get("visible_picture_count")
    if not isinstance(pics,int) or isinstance(pics,bool) or pics<1 or kind!="note":
        pics=None
    if pics is None:
        missing.append("gallery")
    else:
        missing.append("gallery_full")
    return {"ok":True,"kind":kind,"url":u,"source":"anonymous_chrome_visible",
            "title":title,"caption":cap,"caption_source":r.get("caption_source"),
            "author":clean(r.get("author"),120),"published_at":clean(r.get("published_at"),80),
            "metrics":normalize_metrics(r.get("metrics")),
            "visible_picture_count":pics,"missing":missing}
