"""文件上传 / 取流：头像等用户上传的文件。

- `POST /api/avatars`  上传图片 → 存 Vercel Blob → 返回可渲染的取流地址
- `GET  /api/files/{path}`  鉴权后把文件本体转发给前端

为什么不让前端直连 Blob？私有 store 的文件不公开，且**谁能看**这道闸必须在我们
自己的接口上（账号数据互不可见）。前端拿不到、也不该拿到 Blob 的读写凭据。
"""
import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response

from .. import auth, models
from ..observability import record_business_event, span
from ..schemas import AvatarUploadOut
from ..services import blob

logger = logging.getLogger("petlog.files")

router = APIRouter()

# 只收这几种位图：HEIC 由前端 picker 统一转码标 image/jpeg（见 Avatar.tsx）
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}
# 请求体上限：Vercel Functions 的请求体总上限约 4.5MB，留点余量
MAX_UPLOAD_BYTES = 4 * 1024 * 1024


def avatar_url(pathname: str) -> str:
    """存储路径 → 前端可渲染的取流地址（相对路径，前端拼上 API 地址与凭据）。

    前端 <Image> 带不了自定义请求头，取流接口接受 ?token= 查询串鉴权
    （与 vlog 视频同一套规则，见 services/vlogAnalyzer.ts）。
    """
    return blob.avatar_url(pathname)


@router.post("/avatars", response_model=AvatarUploadOut)
async def upload_avatar(
    file: UploadFile = File(...),
    user: models.User = Depends(auth.get_current_user),
):
    """上传宠物头像。返回的 avatar 可直接放进 Pet 的 avatar 字段。

    文件本体进 Blob，数据库只存路径——两者的分工见 services/blob.py。
    """
    # 业务链路 trace：校验 → 对象存储写入 → 落库路径
    with span(
        "avatar.upload",
        {"user.id": str(user.id), "http.request.content_type": file.content_type or ""},
    ):
        with span("avatar.validate"):
            content_type = (file.content_type or "").lower()
            ext = ALLOWED_IMAGE_TYPES.get(content_type)
            if ext is None:
                raise HTTPException(422, "只支持 JPG / PNG / WebP / GIF 图片")

            data = await file.read()
            if not data:
                raise HTTPException(422, "图片内容为空")
            if len(data) > MAX_UPLOAD_BYTES:
                raise HTTPException(422, "图片太大，请压缩到 4MB 以内")

        pathname = blob.avatar_pathname(user.id, ext)
        with span(
            "storage.put_object",
            {"storage.system": "vercel-blob", "storage.key": pathname},
        ):
            try:
                stored = blob.put(pathname, data, content_type)
            except RuntimeError as e:
                # 本地没配 BLOB_READ_WRITE_TOKEN：给出可操作的提示而不是 500
                raise HTTPException(503, str(e)) from e
            except Exception as e:  # noqa: BLE001 - 存储侧错误统一转成接口错误
                logger.error("头像上传失败 %s: %s", pathname, e)
                raise HTTPException(502, "图片保存失败，请稍后重试") from e

        record_business_event("avatar.uploaded", bytes=len(data), content_type=content_type)
        return AvatarUploadOut(avatar=avatar_url(stored))


@router.get("/files/{path:path}")
def get_file(
    path: str,
    user: models.User = Depends(auth.get_current_user_media),
):
    """把私有 store 里的文件转发给已登录的用户（只给自己的）。"""
    with span("file.fetch", {"storage.key": path, "user.id": str(user.id)}):
        with span("authz.check_ownership"):
            if not blob.is_safe_pathname(path):
                raise HTTPException(404, "文件不存在")
            if not blob.is_owned_pathname(path, user.id):
                # 无权与不存在统一 404，不泄露他人资源是否存在
                raise HTTPException(404, "文件不存在")

        with span(
            "storage.get_object",
            {"storage.system": "vercel-blob", "storage.key": path},
        ):
            try:
                body, content_type = blob.get(path)
            except Exception:  # noqa: BLE001 - 文件丢失 / 存储侧故障都归到 404/502
                logger.warning("取流失败 %s", path, exc_info=True)
                raise HTTPException(404, "文件不存在") from None

    # 私有文件不给浏览器缓存：换头像后要立刻看到新的
    return Response(
        body,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=0, must-revalidate"},
    )
