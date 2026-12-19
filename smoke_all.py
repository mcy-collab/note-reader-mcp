"""Exercise SDK discovery and tool calls through one fresh MCP session."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

NOTE=["fetch_xiaohongshu_note","fetch_wechat_article"]
DOUYIN=["read_douyin_share","read_douyin_snapshot","compare_douyin_snapshots"]

async def use(r,w,a):
    async with ClientSession(r,w) as c:
        ack=await c.initialize()
        tools=(await c.list_tools()).tools
        assert {t.name for t in tools}==set(NOTE+DOUYIN)
        assert all(t.annotations.readOnlyHint and not t.annotations.destructiveHint for t in tools)
        async def call(name,args):
            r=await c.call_tool(name,args)
            assert not r.isError,(name,r)
            return r
        def data(res):
            return res.structuredContent or json.loads(res.content[0].text)
        for name in NOTE:
            res=await call(name,{"url":"https://example.org/"})
            assert "INVALID_URL" in res.content[0].text
        s=json.dumps({"schema":"douyin-visible-v1","url":"https://www.douyin.com/user/Test1234",
                      "works":[{"url":"https://www.douyin.com/note/1234567890","metrics":{"likes":"30"}}]})
        assert data(await call("read_douyin_snapshot",{"snapshot":s}))["ok"]
        assert data(await call("compare_douyin_snapshots",{"snapshots":[s]}))["ok"]
        if a.share:
            d=data(await call("read_douyin_share",{"share":a.share}))
            assert d.get("ok") and d.get("title"), d
            assert d["source"] in ("anonymous_chrome_visible","public_http")
            print("真实抖音成功：",d["source"],d["kind"],"正文",bool(d.get("caption")),"作者",bool(d.get("author")))
        else:
            assert data(await call("read_douyin_share",{"share":"https://example.org/"}))["code"]=="INVALID_URL"
        # Ensure a real third source operation doesn't alter the earlier source's local guards.
        assert "INVALID_URL" in (await call(NOTE[0],{"url":"https://example.net/"})).content[0].text
        print(ack.protocolVersion,",".join(sorted(t.name for t in tools)),"五工具通过")

async def main(a):
    if a.http:
        async with streamable_http_client(f"http://127.0.0.1:{a.port}/mcp") as (r,w,_):
            await use(r,w,a)
    else:
        p=StdioServerParameters(command=sys.executable,args=[str(Path(__file__).with_name("server.py"))])
        async with stdio_client(p) as (r,w):
            await use(r,w,a)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--http",action="store_true"); p.add_argument("--port",default=8787,type=int)
    p.add_argument("--share")
    asyncio.run(main(p.parse_args()))
