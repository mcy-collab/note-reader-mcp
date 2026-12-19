Optional dependency and source notices
======================================

This repository's source is distributed under the root MIT LICENSE (mcy-collab).
The original Xiaohongshu and WeChat code and the standalone Douyin reader are
project source. The Douyin reader uses ordinary publicly rendered pages; the
[ShareXtract public metadata discussion](https://github.com/wuaishare/sharextract/blob/main/README.zh-CN.md)
was a research reference, not a runtime dependency; no third-party reader code
from it is bundled.

Dependencies are fetched separately, not distributed in this source archive:
- mcp 1.29.0, MIT: https://github.com/modelcontextprotocol/python-sdk
- Pillow 12.3.0, MIT-CMU: https://github.com/python-pillow/Pillow
- playwright-core 1.58.2, Apache-2.0: https://github.com/microsoft/playwright

Google Chrome is system-provided, optional for Douyin, and is not included.
