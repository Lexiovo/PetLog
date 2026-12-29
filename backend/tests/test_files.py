"""头像上传 / 文件取流：文件本体进 Vercel Blob，数据库只存路径。

重点验三件事：
1. 上传入口的校验（鉴权 / 类型 / 大小）
2. 取流入口的隔离（只给自己的、拦路径穿越）
3. avatar 字段的读写往返（读出来是取流地址，回传保存存库仍是干净路径）
"""
import pytest

from app.services import blob as blob_service
from tests.conftest import login_headers

# 图片内容随便给点字节：测试不验图片格式，只验存储链路
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture()
def fake_blob(monkeypatch):
    """把 Blob 换成内存假实现：不碰真存储、不需要 BLOB_READ_WRITE_TOKEN。"""
    store: dict[str, tuple[bytes, str]] = {}
    deleted: list[str] = []

    def _put(pathname, data, content_type):
        store[pathname] = (bytes(data), content_type)
        return pathname

    def _get(pathname):
        if pathname not in store:
            raise FileNotFoundError(pathname)
        return store[pathname]

    def _delete(pathname):
        deleted.append(pathname)
        store.pop(pathname, None)
        return True

    monkeypatch.setattr(blob_service, "put", _put)
    monkeypatch.setattr(blob_service, "get", _get)
    monkeypatch.setattr(blob_service, "delete", _delete)
    monkeypatch.setattr(blob_service, "is_configured", lambda: True)
    return store, deleted


def _upload(client, headers, data=PNG_BYTES, filename="a.png", content_type="image/png"):
    return client.post(
        "/api/avatars",
        headers=headers,
        files={"file": (filename, data, content_type)},
    )


# ---------------------------------------------------------------- 上传入口
def test_upload_requires_login(client, fake_blob):
    res = _upload(client, None)
    assert res.status_code == 401
    assert res.json()["detail"] == "请先登录"


def test_upload_rejects_non_image(client, fake_blob):
    h = login_headers(client, "demo@petlog.app")
    res = _upload(client, h, data=b"hello", filename="a.txt", content_type="text/plain")
    assert res.status_code == 422
    assert "只支持" in res.json()["detail"]


def test_upload_rejects_oversized(client, fake_blob, monkeypatch):
    monkeypatch.setattr("app.routers.files.MAX_UPLOAD_BYTES", 10)
    h = login_headers(client, "demo@petlog.app")
    res = _upload(client, h, data=b"x" * 32)
    assert res.status_code == 422
    assert "太大" in res.json()["detail"]


def test_upload_stores_and_returns_file_url(client, fake_blob):
    store, _ = fake_blob
    h = login_headers(client, "demo@petlog.app")
    res = _upload(client, h)
    assert res.status_code == 200

    avatar = res.json()["avatar"]
    # 返回的是取流地址，前端可直接放进 avatar 字段
    assert avatar.startswith("/api/files/avatars/")
    # 文件本体真进了 Blob，路径落在该账号目录下
    pathname = avatar[len("/api/files/"):]
    assert pathname.startswith("avatars/usr_demo/")
    assert store[pathname][0] == PNG_BYTES
    assert store[pathname][1] == "image/png"


def test_upload_503_when_storage_unconfigured(client, monkeypatch):
    """没配 BLOB_READ_WRITE_TOKEN：给可操作的提示，不是 500。"""
    monkeypatch.setattr(blob_service, "is_configured", lambda: False)
    h = login_headers(client, "demo@petlog.app")
    res = _upload(client, h)
    assert res.status_code == 503
    assert "BLOB_READ_WRITE_TOKEN" in res.json()["detail"]


# ---------------------------------------------------------------- 取流入口
def test_get_file_requires_login(client, fake_blob):
    res = client.get("/api/files/avatars/usr_demo/a.png")
    assert res.status_code == 401


def test_get_file_returns_own_bytes(client, fake_blob):
    store, _ = fake_blob
    h = login_headers(client, "demo@petlog.app")
    pathname = "avatars/usr_demo/xyz.png"
    store[pathname] = (PNG_BYTES, "image/png")

    res = client.get(f"/api/files/{pathname}", headers=h)
    assert res.status_code == 200
    assert res.content == PNG_BYTES
    assert res.headers["content-type"] == "image/png"
    assert "no-store" not in res.headers.get("cache-control", "")


def test_get_file_hides_other_accounts_file(client, fake_blob):
    store, _ = fake_blob
    h = login_headers(client, "demo@petlog.app")
    store["avatars/usr_someone_else/secret.png"] = (PNG_BYTES, "image/png")
    # 别人的文件：无权与不存在统一 404
    assert client.get("/api/files/avatars/usr_someone_else/secret.png", headers=h).status_code == 404


def test_get_file_blocks_path_traversal(client, fake_blob):
    h = login_headers(client, "demo@petlog.app")
    for bad in ("avatars/../../etc/passwd", "avatars/usr_demo/../../x.png", "/etc/passwd"):
        assert client.get(f"/api/files/{bad}", headers=h).status_code == 404


def test_get_file_404_when_missing(client, fake_blob):
    h = login_headers(client, "demo@petlog.app")
    assert client.get("/api/files/avatars/usr_demo/nope.png", headers=h).status_code == 404


# ---------------------------------------------------------------- avatar 字段读写往返
def _new_pet(avatar: str) -> dict:
    return {
        "name": "头像猫", "species": "cat", "breed": "狸花", "sex": "female",
        "ageYears": 1, "weightKg": 3.5, "avatar": avatar,
    }


def test_pet_avatar_roundtrip_keeps_blob_path(client, fake_blob):
    """读出取流地址 → 原样回传保存 → 库里存的仍是干净的存储路径。"""
    store, _ = fake_blob
    h = login_headers(client, "demo@petlog.app")

    up = _upload(client, h).json()["avatar"]  # /api/files/avatars/usr_demo/xxx.png
    res = client.post("/api/pets", json=_new_pet(up), headers=h)
    assert res.status_code == 200
    pet_id = res.json()["id"]
    assert res.json()["avatar"] == up  # 读出来还是取流地址

    # 前端把读出来的地址原样 PATCH 回来（PetForm 的保存流程）
    got = client.get(f"/api/pets/{pet_id}", headers=h).json()
    patch = {**got, "name": "头像猫改名"}
    res = client.patch(f"/api/pets/{pet_id}", json=patch, headers=h)
    assert res.status_code == 200
    assert res.json()["avatar"] == up  # 地址没被写坏

    # 库里存的是存储路径：换一次头像后能取到新图
    up2 = _upload(client, h, data=b"\x89PNG\r\n\x1a\n" + b"\x01" * 8).json()["avatar"]
    res = client.patch(f"/api/pets/{pet_id}", json={**patch, "avatar": up2}, headers=h)
    assert res.json()["avatar"] == up2
    pathname = up2[len("/api/files/"):]
    assert pathname in store


def test_pet_avatar_accepts_emoji_and_icon(client, fake_blob):
    """历史值（emoji / 图标名）原样存原样出，不受上传功能影响。"""
    h = login_headers(client, "demo@petlog.app")
    for legacy in ("🐾", "paw"):
        res = client.post("/api/pets", json=_new_pet(legacy), headers=h)
        assert res.status_code == 200
        assert res.json()["avatar"] == legacy


def test_delete_pet_removes_blob_file(client, fake_blob):
    _, deleted = fake_blob
    h = login_headers(client, "demo@petlog.app")
    up = _upload(client, h).json()["avatar"]
    pet_id = client.post("/api/pets", json=_new_pet(up), headers=h).json()["id"]

    assert client.delete(f"/api/pets/{pet_id}", headers=h).status_code == 200
    assert deleted == [up[len("/api/files/"):]]

    # 删掉后取流 404
    assert client.get(up, headers=h).status_code == 404
