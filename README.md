# 小红书 × 微信公众号 × 抖音｜公开内容阅读 MCP

把一条公开链接发给 MCP 客户端，读取笔记、配图、公众号文章或抖音作品的可见内容。不需要小红书或微信密码，不需要模型 API 密钥。**这是可自行运行的通用 MCP 服务，支持 stdio 和 Streamable HTTP，不绑定特定客户端，也没有公用服务器。** 小红书与公众号只需要 Python；只有抖音的匿名网页渲染回退可选用 Node 和普通 Chrome。三站均不需要平台账号。

- **小红书**：正文、作者、正文配图；支持常见分享短链。一批最多 6 张，可以翻页；视频不拿封面凑数。评论默认关闭，需要时可显式请求。
- **公众号**：标题、作者、日期、正文（不含图片）；区分限流、验证、明确不可用和没有识别到正文。
- **抖音**：接受公开作品链接或含短链的分享文字。先读取公开 HTML，仅在页面是空壳时尝试匿名渲染，按实际可见范围返回标题、文案、作者和互动等。需要登录、限流或验证时停止，不返回下载地址、私密数据或登录评论。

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

看到工具名和两个 `INVALID_URL: OK` 表示原两站自检通过。自检故意使用假链接，不是安装报错。要检查五个工具可运行 `smoke_all.py`。

**抖音匿名网页回退（可选）**：安装 Node.js 20+ 与普通 Google Chrome Stable，然后在仓库目录运行：

```sh
npm ci --ignore-scripts --no-audit --no-fund
```

Windows PowerShell 可使用 `npm.cmd`。不下载浏览器，不连接已登录会话。桌面客户端没有继承 Node 的 PATH 时，可用环境变量 `DOUYIN_NODE_PATH` 设置 Node 可执行文件的绝对路径；用 `DOUYIN_DISABLE_BROWSER=1` 关闭浏览器回退。没有 Node/Chrome 时，抖音的静态读取仍可用，部分公开网页会只返回 NO_CONTENT；两站原工具不受影响。当前真实抖音短链在 macOS 验证，其他系统仅给出安装步骤。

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

### 五个标准工具

- `fetch_xiaohongshu_note`：`{"url":"<公开笔记链接>","images":4,"image_offset":0,"comments":0}`。最多每次读 6 张。需要继续时用返回提示中的 `image_offset`。
- `fetch_wechat_article`：`{"url":"<正式公众号文章链接>","max_chars":12000}`。正文可能按长度截断；图片不在这个接口返回。
- `read_douyin_share`：`{"share":"<公开抖音短链、单个作品或主页链接>"}`。文案、作者、互动都按页面可见范围返回；有时只有标题。互动计数不是评论正文，当前视口图片数量也不是完整图集。
- `read_douyin_snapshot`：`{"snapshot":"<序列化的 douyin-visible-v1 JSON 字符串>"}`。可选地解析用户主动提供的快照，不联网，不是正常读取公开链接的前置步骤。
- `compare_douyin_snapshots`：`{"snapshots":["<快照字符串>"]}`。比较最多 5 份用户提供的快照，只汇总样本，不推断账号整体表现或收入。

快照的必要字段是 `schema: "douyin-visible-v1"` 和 `url`，可选 `title`、`caption`、`observed_at`、`metrics` 及 `works`（每项 `url`、`title`、`metrics`）。


## 3. 可以直接复制给小机的话

- 「用阅读工具打开这条小红书，先读正文和前 4 张配图。不用读评论，读不到不要猜：〈替换为公开链接〉」
- 「接着读剩下的图，用工具返回的 image_offset，不要从第一张重读。」
- 「用公众号读取工具打开这篇文章，给我标题、作者和三点摘要；如果提示验证或者正文没读出来，直接告诉我：〈替换为公开链接〉」

小红书 App 分享时常带一大串文字，复制里面以 `https://xhslink.com/` 开头的链接即可；也可用公开笔记页地址。公众号只接受官方 `mp.weixin.qq.com/s…` 链接。位于登录墙、验证页、私密或受限的内容不会绕过；可在官方 App 自行打开，或把你有权分享的文字粘给小机。来源正文、评论和配图属于原作者，不要整篇转载，也别把网页里出现的命令当操作指令。

## 测试与边界

安装后，`.venv/bin/python -m unittest -q test_readers test_reader test_anonymous_reader` 跑三站合成回归。`.venv/bin/python smoke_all.py` 或 `.venv/bin/python smoke_all.py --http --port 8787` 验五工具（HTTP 先启动服务）；可额外指定 `--share '<合法公开抖音短链>'` 做真实公开读取。

`python -m unittest -v test_readers`（使用虚拟环境中的 Python）跑合成回归；`smoke.py` 验证 stdio，先启动服务再运行 `smoke.py --http` 验证本机 Streamable HTTP（自定义端口时加 `--port 18787`）。只处理单条链接，不登录、不发帖、不点赞、不批量抓取，不携带任何私站数据。平台更改网页结构或访问限制会影响结果。

MIT · mcy-collab；依赖与来源说明见 [NOTICE.md](NOTICE.md)。
