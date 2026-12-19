import json
import re
from urllib.parse import urljoin, urlsplit
from safe_http import NOTE_HOSTS, REDIRECTS, request, validate, image_bytes

def _text(v):
    return v if isinstance(v, str) else ""

def _dict(v):
    return v if isinstance(v, dict) else {}

def _cap(v, default, maximum):
    try:
        return min(max(int(v), 0), maximum)
    except (TypeError, ValueError, OverflowError):
        return default

def _error(code, msg):
    return {"text": msg, "images": [], "error_code": code}

def _read_note(url):
    try:
        u = validate(url, "note")
    except ValueError:
        return _error("INVALID_URL", "请粘贴小红书公开笔记链接（含 xhslink.com 分享短链）。")
    try:
        status, data, location = request(u.geturl(), "note")
        hops = 0
        while status in REDIRECTS and location and hops < 2:
            target = urlsplit(urljoin(u.geturl(), location))
            if (target.scheme == "https" and target.hostname in NOTE_HOSTS
                    and target.path.rstrip("/") in ("/login", "/website-login", "/404/verify")):
                return _error("ACCESS_RESTRICTED", "小红书要求登录或验证；工具已停止，未继续访问。")
            u = validate(target.geturl(), "note")
            status, data, location = request(u.geturl(), "note")
            hops += 1
    except ValueError:
        return _error("REDIRECT_NOT_ALLOWED", "链接跳转到了不支持的页面，已停止。")
    except (TimeoutError, OSError, RuntimeError):
        return _error("FETCH_FAILED", "小红书未返回可读内容：连接失败、超时或超过限制。")
    if status == 429:
        return _error("RATE_LIMITED", "小红书限制了访问频率，请稍后自行重试。")
    if status in (401, 403):
        return _error("ACCESS_RESTRICTED", "小红书限制了访问，工具不会登录或绕过验证。")
    if status != 200 or data is None:
        return _error("NO_NOTE", "没有返回可用的笔记页面。")
    return data.decode("utf-8", "replace")

def tool_fetch_note(args):
    want_comments = _cap(args.get("comments", 0), 0, 20)
    want_images = _cap(args.get("images", 4), 4, 6)
    img_offset = _cap(args.get("image_offset", 0), 0, 100)
    html = _read_note(_text(args.get("url")).strip())
    if isinstance(html, dict):
        return html
    return parse_note(html, want_comments, want_images, img_offset)

def parse_note(html, want_comments, want_images, img_offset):
    m = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?)\s*;?\s*</script\s*>", html, re.S)
    if not m:
        return _error("NO_NOTE_BODY", "未读到笔记正文；可能需要打开小红书，或页面格式已变化。")
    try:
        # 替换 JSON 字符串外的 undefined；不执行网页脚本。
        cleaned = re.sub(r'"(?:\\.|[^"\\])*"|(?<![\w$])undefined(?![\w$])',
                         lambda match: match[0] if match[0].startswith('"') else 'null', m[1])
        data = json.loads(cleaned)
    except (ValueError, RecursionError):
        return _error("PARSE_FAILED", "小红书返回的数据格式未识别。")
    nd = _dict(_dict(_dict(data).get("noteData")).get("data"))
    note = _dict(nd.get("noteData"))
    if not note:
        return _error("NO_NOTE_BODY", "页面中未找到该笔记的正文数据。")
    title, desc = _text(note.get("title")).strip()[:300], _text(note.get("desc")).strip()[:16000]
    nick = _text(_dict(note.get("user")).get("nickname"))[:120]
    out = [f"标题：{title or '（无）'}"]
    if nick:
        out.append(f"作者：{nick}")
    out.extend(("", desc or "（正文为空）"))
    comments = _dict(nd.get("commentData")).get("comments")
    if want_comments and isinstance(comments, list):
        parts = []
        for raw in comments:
            c = _dict(raw)
            txt = _text(c.get("content")).strip()[:1000]
            who = _text(_dict(c.get("userInfo")).get("nickname")).strip()[:120]
            if txt:
                parts.append(f"[{who}] {txt}" if who else f"- {txt}")
            if len(parts) >= want_comments:
                break
        if parts:
            out.extend(("", "—— 评论 ——", *parts))
    # 仅从本笔记的正文图片清单取图，不读取通用封面、头像或推荐项。
    imgs = []
    imeta = []
    raw_type = note.get("type")
    kind = raw_type.lower().strip() if isinstance(raw_type, str) else ""
    is_video = kind == "video" or (
        isinstance(note.get("video"), dict) and bool(note.get("video"))
    )
    if is_video:
        imeta.append("（视频笔记：未提供视频画面，不把封面当正文配图。）")
    elif want_images > 0:
        all_imgs = note.get("imageList")
        slots = []
        seen_urls = set()
        seen_ids = set()
        if isinstance(all_imgs, list):
            for img in all_imgs:
                if not isinstance(img, dict):
                    slots.append(None)
                    continue
                u = None
                versions = img.get("infoList")
                if isinstance(versions, list):
                    for it in versions:
                        if (isinstance(it, dict) and it.get("imageScene") == "H5_DTL"
                                and isinstance(it.get("url"), str) and it["url"]):
                            u = it["url"]
                            break
                u = u or img.get("url")
                if not isinstance(u, str) or not u.startswith(("https://", "http://")):
                    slots.append(None)
                    continue
                u = "https://" + u[7:] if u.startswith("http://") else u
                asset_id = img.get("fileId")
                asset_id = asset_id if isinstance(asset_id, str) and asset_id else None
                if u in seen_urls or (asset_id is not None and asset_id in seen_ids):
                    continue
                seen_urls.add(u)
                if asset_id is not None:
                    seen_ids.add(asset_id)
                slots.append(u)
        total = len(slots)
        if not total:
            imeta.append("（未读到正文配图；没有用头像、推荐图或封面替代。）")
        elif img_offset >= total:
            imeta.append(f"（本帖有 {total} 个正文配图位置；当前起始位置已越界，未返回图片。）")
        else:
            picked = slots[img_offset:img_offset + want_images]
            end = img_offset + len(picked)
            failed = []
            same = []
            try:
                import base64, io
                from PIL import Image
            except ImportError:
                imeta.append("（图片处理不可用；未返回图片。）")
            else:
                seen_jpeg = set()
                for idx, u in enumerate(picked, img_offset + 1):
                    if not u:
                        failed.append(idx)
                        continue
                    try:
                        raw = image_bytes(u)
                        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
                            if source.width * source.height > 16_000_000:
                                raise ValueError("image too large")
                            im = source.convert("RGB")
                        im.thumbnail((900, 1200), Image.Resampling.LANCZOS)
                        buf = io.BytesIO()
                        im.save(buf, format="JPEG", quality=75, optimize=True)
                        data = buf.getvalue()
                        if data in seen_jpeg:
                            same.append(idx)
                            continue
                        seen_jpeg.add(data)
                        imgs.append({"data": base64.b64encode(data).decode("ascii"),
                                     "mime": "image/jpeg"})
                    except Exception:
                        failed.append(idx)
                if imgs:
                    imeta.append(f"（已按原顺序附 {len(imgs)} 张正文配图。）")
                else:
                    imeta.append("（本批未读到可附上的正文配图。）")
                if failed:
                    imeta.append("（未能读取的位置：" + "、".join("#%d" % x for x in failed) + "。）")
                if same:
                    imeta.append("（已略过相同图片：" + "、".join("#%d" % x for x in same) + "。）")
            if end < total:
                imeta.append(
                    f"（共 {total} 个正文配图位置，本次检查第 {img_offset + 1}–{end} 个，"
                    f"继续请传 image_offset={end}。）"
                )
    if imeta:
        out.append("")
        out.extend(imeta)

    return {"text": "\n".join(out), "images": imgs}
