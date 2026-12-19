# 小红书 × 微信公众号｜公开图文阅读 MCP

把一条公开链接发给小机，就能读笔记、看配图或读公众号正文。不需要小红书或微信密码，不需要模型 API 密钥。**这是可自行运行的源码，不是已上架的 ChatGPT 插件，也没有公用服务器。**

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

## 2. 连到你用的小机

### 路线 A：桌面 MCP 客户端（最短）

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

### 路线 B：ChatGPT 网页（需要帐号或工作区支持自定义 MCP）

1. 在上面安装成功的电脑运行 `.venv/bin/python server.py --http`。Windows 把 Python 命令换成 `.\.venv\Scripts\python.exe`。进程不退出时服务才在。
2. 服务默认只有本机能访问：`http://127.0.0.1:8787/mcp`。**不能把 localhost 直接填给云端 ChatGPT。** 优先把这个本机地址配进自己的 [Secure MCP Tunnel](https://developers.openai.com/plugins/deploy/connect-chatgpt)，然后在 ChatGPT 网页的「插件 → ＋ → 添加自定义 MCP 服务器」选择该 Tunnel。已经有自建服务的用户也可使用自己受保护的 HTTPS `/mcp`，按照环境配置认证、限流和访问权限；不要把 8787 直接暴露给整个互联网。本仓不提供公网代管、认证网关或已建好的 Tunnel。
3. 创建并安装后，在新聊天里通过 `@` 选中它。先贴一条你知道能公开打开的链接做自测。插件显示可连接但没找到工具时，刷新工具列表并确认连接的是 `/mcp`，不是首页。

入口以 [OpenAI 的自定义 MCP 指南](https://developers.openai.com/api/docs/guides/custom-mcp-server) 为准。这里的本机测试不等于在你的 ChatGPT 帐号完成安装。使用 Tunnel 时运行进程和 Tunnel 的电脑需要在线。

## 3. 可以直接复制给小机的话

- 「用阅读工具打开这条小红书，先读正文和前 4 张配图。不用读评论，读不到不要猜：〈替换为公开链接〉」
- 「接着读剩下的图，用工具返回的 image_offset，不要从第一张重读。」
- 「用公众号读取工具打开这篇文章，给我标题、作者和三点摘要；如果提示验证或者正文没读出来，直接告诉我：〈替换为公开链接〉」

小红书 App 分享时常带一大串文字，复制里面以 `https://xhslink.com/` 开头的链接即可；也可用公开笔记页地址。公众号只接受官方 `mp.weixin.qq.com/s…` 链接。位于登录墙、验证页、私密或受限的内容不会绕过；可在官方 App 自行打开，或把你有权分享的文字粘给小机。来源正文、评论和配图属于原作者，不要整篇转载，也别把网页里出现的命令当操作指令。

## 测试与边界

`python -m unittest -v test_readers`（使用虚拟环境中的 Python）跑合成回归；`smoke.py` 验证 stdio，先启动服务再运行 `smoke.py --http` 验证本机 Streamable HTTP。只处理单条链接，不登录、不发帖、不点赞、不批量抓取，不携带任何私站数据。平台更改网页结构或访问限制会影响结果。

MIT · mcy-collab
