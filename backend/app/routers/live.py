"""HLS 流代理：前端跨域拉 SRS 的 HLS 时，经后端转发（后端已配 CORS）。

SRS 的 http_server 未配 CORS，浏览器端 hls.js 直接跨域拉流会被拦；
由后端代拉 SRS 的 m3u8/ts 并流式透传，前端只需访问同源后端地址。
"""
import httpx
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter()

# SRS 的 http_server（云服务器，注意 IP 可能变化）
SRS_HTTP = "http://" + "192.168.1.100" + ":8080"


@router.get("/live/{path:path}")
async def live_proxy(path: str):
    url = f"{SRS_HTTP}/live/{path}"
    client = httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0))
    req = client.build_request("GET", url)
    resp = await client.send(req, stream=True)
    content_type = resp.headers.get("content-type", "application/octet-stream")

    async def iter_bytes():
        try:
            async for chunk in resp.aiter_bytes():
                yield chunk
        finally:
            await resp.aclose()
            await client.aclose()

    return StreamingResponse(
        iter_bytes(),
        status_code=resp.status_code,
        media_type=content_type,
    )
