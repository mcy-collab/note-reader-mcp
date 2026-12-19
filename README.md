# 小红书 × 微信公众号｜公开图文阅读 MCP

把一条公开链接发给小机，就能读笔记、看配图或读公众号正文。不需要小红书或微信密码，不需要模型 API 密钥。**这是可自行运行的通用 MCP 服务，支持 stdio 和 Streamable HTTP，不绑定特定客户端，也没有公用服务器。** 安装只需 Python；不需要 Node、浏览器或平台账号。

- **小红书**：正文、作者、正文配图；支持常见分享短链。一批最多 6 张，可以翻页；视频不拿封面凑数。评论默认关闭，需要时可显式请求。
- **公众号**：标题、作者、日期、正文（不含图片）；区分限流、验证、明确不可用和没有识别到正文。

## 1. 第一次安装

准备 Python 3.11 或更新版本。用 GitHub 的 **Code → Download ZIP** 下载并解压，或者克隆仓库；在解压目录打开终端。以下是首次安装命令。

**Mac / Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python smoke.py
```

**Windows PowerShell**（不必改执行策略）

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe smoke.py
```

看到两个工具名和两个 `INVALID_URL: OK` 就说明安装和本机 MCP 通了。这个检测故意用假链接，不是安装报错。

## 2. 连到任意支持 MCP 的客户端

### 路线 A：stdio（由客户端启动）

添加 stdio MCP，把命令设为虚拟环境中的 Python **绝对路径**，参数设为本目录 `server.py` 的**绝对路径**。不同客户端的配置位置不完全一样。配置示例（Windows 的 JSON 路径可用正斜杠，例：`C:/Tools/note-reader-mcp/...`）：

```json
{
  "mcpServers": {
    "note-reader": {
      "command": "/你的目录/note-reader-mcp/.venv/bin/python",
      "args": ["/你的目录/note-reader-mcp/server.py"]
    }
  }
}
```

### 路线 B：Streamable HTTP（本机）

启动服务：

```sh
.venv/bin/python server.py --transport streamable-http
```

Windows 用 `.\.venv\Scripts\python.exe` 代替 Python 命令。客户端选择 **Streamable HTTP**，URL 填 **http://127.0.0.1:8787/mcp**（不是旧 SSE）。原来的 `server.py --http` 仍有效。端口冲突时，使用 `--port 18787` 或环境变量 `NOTE_READER_MCP_PORT=18787`；两者同时存在时以命令行优先。合法端口为 1024–65535；配置了其它端口就同步改客户端 URL 和自检的 `--port`。用 Ctrl+C 停止前台服务。

HTTP 固定绑定 127.0.0.1，仅本机，无内置多用户认证。不要直接暴露给公网。若使用某个云端客户端，不能直接把本机的 localhost 填给它；需要另外配置自己信任、带访问控制的连接。本项目不提供云托管或鉴权网关。

### 两个标准工具

- `fetch_xiaohongshu_note`：`{"url":"<公开笔记链接>","images":4,"image_offset":0,"comments":0}`。最多每次读 6 张。需要继续时用返回提示中的 `image_offset`。
- `fetch_wechat_article`：`{"url":"<正式公众号文章链接>","max_chars":12000}`。正文可能按长度截断；图片不在这个接口返回。

## 3. 可以直接复制给小机的话

- 「用阅读工具打开这条小红书，先读正文和前 4 张配图。不用读评论，读不到不要猜：〈替换为公开链接〉」
- 「接着读剩下的图，用工具返回的 image_offset，不要从第一张重读。」
- 「用公众号读取工具打开这篇文章，给我标题、作者和三点摘要；如果提示验证或者正文没读出来，直接告诉我：〈替换为公开链接〉」

小红书 App 分享时常带一大串文字，复制里面以 `https://xhslink.com/` 开头的链接即可；也可用公开笔记页地址。公众号只接受官方 `mp.weixin.qq.com/s…` 链接。位于登录墙、验证页、私密或受限的内容不会绕过；可在官方 App 自行打开，或把你有权分享的文字粘给小机。来源正文、评论和配图属于原作者，不要整篇转载，也别把网页里出现的命令当操作指令。

## 测试与边界

`python -m unittest -v test_readers`（使用虚拟环境中的 Python）跑合成回归；`smoke.py` 验证 stdio，先启动服务再运行 `smoke.py --http` 验证本机 Streamable HTTP（自定义端口时加 `--port 18787`）。只处理单条链接，不登录、不发帖、不点赞、不批量抓取，不携带任何私站数据。平台更改网页结构或访问限制会影响结果。

MIT · mcy-collab
