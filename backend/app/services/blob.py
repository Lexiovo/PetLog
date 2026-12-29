"""Vercel Blob 文件存储（私有 store）。

分工：Neon 存「文件的档案信息」（谁的、哪天、pathname），Blob 存「文件本体」。
私有 store 的文件**不能**公网直连——必须由后端持 `BLOB_READ_WRITE_TOKEN` 读出再转发，
这样鉴权（谁能看）永远由我们自己的接口把关。

SDK 用同步 API（`vercel.blob.sync`），与本项目同步风格的路由一致：
同步 API 不能在活跃的 asyncio 事件循环里调用，FastAPI 的 `def` 端点跑在线程池里，正好合适。

延迟 import：`vercel-blob` 只在真用到文件功能时才需要，本地 mock 模式不装也能跑。
"""
import logging
import os
import uuid
from pathlib import PurePosixPath

logger = logging.getLogger("petlog.blob")

# 与创建 store 时的 access 一致；SDK 要求两者匹配，传错会直接报错
BLOB_ACCESS = "private"

# 头像目录前缀：pathname 统一长成 avatars/<user_id>/<uuid>.<ext>
AVATAR_PREFIX = "avatars"

# 取流接口的 URL 前缀（见 routers/files.py 的 GET /api/files/{path}）
AVATAR_URL_PREFIX = "/api/files/"


def is_configured() -> bool:
    """是否配了 Blob 凭据（本地 mock 模式通常没配）。"""
    return bool(os.getenv("BLOB_READ_WRITE_TOKEN"))


def _client():
    if not is_configured():
        raise RuntimeError(
            "文件存储未配置：请在 backend/.env 设置 BLOB_READ_WRITE_TOKEN"
            "（Vercel 上由 Blob 存储自动注入）"
        )
    from vercel.blob import sync as blob  # 延迟 import，见模块 docstring

    return blob


def avatar_pathname(user_id: str, ext: str) -> str:
    """生成头像的存储路径：按账号分目录，文件名随机（上传新头像不覆盖旧的）。"""
    return str(PurePosixPath(AVATAR_PREFIX, user_id, f"{uuid.uuid4().hex}.{ext}"))


def is_avatar_pathname(pathname: str) -> bool:
    """判断一个值是不是「已上传头像的存储路径」（而非 emoji / 图标名 / data URI）。"""
    return pathname.startswith(f"{AVATAR_PREFIX}/")


def is_owned_pathname(pathname: str, user_id: str) -> bool:
    """只能取自己账号目录下的文件（账号数据互不可见）。"""
    return is_avatar_pathname(pathname) and pathname.startswith(f"{AVATAR_PREFIX}/{user_id}/")


def is_safe_pathname(pathname: str) -> bool:
    """拦截 `..` 等路径穿越：只允许干净的相对路径。"""
    if not pathname or pathname.startswith("/") or "\\" in pathname:
        return False
    return all(part not in ("", ".", "..") for part in pathname.split("/"))


def avatar_url(pathname: str) -> str:
    """存储路径 → 前端可渲染的取流地址（相对路径，前端拼上 API 地址与凭据）。"""
    return f"{AVATAR_URL_PREFIX}{pathname}"


def pathname_from_avatar_url(value: str) -> str:
    """取流地址 → 存储路径；不是取流地址就原样返回（emoji / 图标名 / data URI）。

    写入时做这层归一化，是为了让「读出来的地址」能安全地回传保存：
    客户端把 avatar 地址原样 PATCH 回来时，存进库的仍是干净的存储路径。
    """
    if value.startswith(AVATAR_URL_PREFIX):
        return value[len(AVATAR_URL_PREFIX):]
    return value


def avatar_out(value: str) -> str:
    """读出时的映射：库里的存储路径 → 前端可渲染的取流地址；其余原样。"""
    return avatar_url(value) if is_avatar_pathname(value) else value


def put(pathname: str, data: bytes, content_type: str) -> str:
    """上传文件本体到 Blob，返回存储路径（写进数据库的那个值）。"""
    res = _client().put_blob(
        pathname,
        data,
        access=BLOB_ACCESS,
        content_type=content_type,
    )
    # SDK 会返回带随机后缀的最终 pathname；以它为准
    return res.pathname


def head(pathname: str):
    """取文件元信息（content_type / size），不下载本体。"""
    return _client().head_blob(pathname)


def get(pathname: str) -> tuple[bytes, str]:
    """读出文件本体，返回 (bytes, content_type)。

    头像这类小文件整块读进内存最简单可靠。若以后要服务视频等大文件，
    换成 `stream_blob()` 流式转发（注意：上下文要活到响应发完，别在路由里
    提前退出 `with`）。
    """
    res = _client().get_blob(pathname, access=BLOB_ACCESS)
    meta = res.metadata
    content_type = (meta.content_type if meta else None) or "application/octet-stream"
    return res.body, content_type


def delete(pathname: str) -> bool:
    """删除文件；文件不存在不报错（删除宠物时的清理动作，失败不影响主流程）。"""
    try:
        _client().delete_blob(pathname)
        return True
    except Exception as e:  # noqa: BLE001 - 清理动作，失败只记日志
        logger.warning("删除 Blob 文件失败（忽略）%s: %s", pathname, e)
        return False
