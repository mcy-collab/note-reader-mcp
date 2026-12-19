"""用正式 MCP SDK 连接同一包的 stdio 或本机 /mcp；默认不访问站点。"""
import argparse
import json
import asyncio
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent, ImageContent

async def exercise(read, write, args):
    async with ClientSession(read, write) as c:
        init = await c.initialize()
        result = await c.list_tools()
        names = {t.name for t in result.tools}
        assert {"fetch_xiaohongshu_note","fetch_wechat_article"} <= names, names
        assert all(t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in result.tools)
        print("MCP",init.protocolVersion,sorted(names))
        for tool, url in [
            ("fetch_xiaohongshu_note",args.xhs or "https://example.org/"),
            ("fetch_wechat_article",args.wechat or "https://example.org/"),
        ]:
            call = await c.call_tool(tool,{"url":url})
            assert not call.isError, call
            text = "\n".join(x.text for x in call.content if isinstance(x,TextContent))
            images = sum(isinstance(x,ImageContent) for x in call.content)
            if url=="https://example.org/":
                assert "INVALID_URL" in text and not images
                print(tool,"INVALID_URL: OK")
            else:
                # Only classify locally; never print actual article text, image bytes, or URL.
                if tool == "fetch_wechat_article":
                    obj = json.loads(text)
                    print(tool, "ok", obj.get("ok"), "words", obj.get("word_count"), "error", obj.get("error_code"))
                else:
                    first = text.split("：", 1)[0]
                    print(tool, "output_chars", len(text), "images", images,
                          "error", first if first.isascii() else "")

async def main(args):
    if args.http:
        async with streamable_http_client(f"http://127.0.0.1:{args.port}/mcp") as (rd,wr,_):
            await exercise(rd,wr,args)
    else:
        server = StdioServerParameters(command=sys.executable,args=[str(Path(__file__).with_name("server.py"))])
        async with stdio_client(server) as (rd,wr):
            await exercise(rd,wr,args)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--http",action="store_true")
    p.add_argument("--port", type=int, default=8787, help="服务端的本机 HTTP 端口")
    p.add_argument("--xhs")
    p.add_argument("--wechat")
    asyncio.run(main(p.parse_args()))
