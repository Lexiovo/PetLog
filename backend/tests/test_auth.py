"""邮箱密码登录：注册 / 登录 / me / 重复邮箱 / 鉴权失败 / 演示用户种子。"""


def _register(client, email="a@petlog.app", password="secret1", name=None):
    body = {"email": email, "password": password}
    if name is not None:
        body["name"] = name
    return client.post("/api/auth/register", json=body)


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_register_and_me(client):
    res = _register(client, email="a@petlog.app", password="secret1", name="阿一")
    assert res.status_code == 200
    body = res.json()
    assert body["token"]
    assert body["user"]["email"] == "a@petlog.app"
    assert body["user"]["name"] == "阿一"
    assert body["user"]["avatar"]

    me = client.get("/api/auth/me", headers=_auth(body["token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "a@petlog.app"
    assert me.json()["id"] == body["user"]["id"]


def test_register_default_name_from_email(client):
    res = _register(client, email="bob@petlog.app", password="secret1")
    assert res.status_code == 200
    assert res.json()["user"]["name"] == "bob"


def test_login_ok(client):
    assert _register(client, email="a@petlog.app", password="secret1").status_code == 200
    res = client.post("/api/auth/login", json={"email": "a@petlog.app", "password": "secret1"})
    assert res.status_code == 200
    token = res.json()["token"]
    me = client.get("/api/auth/me", headers=_auth(token))
    assert me.status_code == 200
    assert me.json()["email"] == "a@petlog.app"


def test_login_wrong_password(client):
    assert _register(client, email="a@petlog.app", password="secret1").status_code == 200
    res = client.post("/api/auth/login", json={"email": "a@petlog.app", "password": "wrong99"})
    assert res.status_code == 401
    # 账号不存在与密码错误统一文案
    assert res.json()["detail"] == "邮箱或密码错误"


def test_login_unknown_email(client):
    res = client.post("/api/auth/login", json={"email": "nobody@petlog.app", "password": "secret1"})
    assert res.status_code == 401
    assert res.json()["detail"] == "邮箱或密码错误"


def test_register_duplicate_email(client):
    assert _register(client, email="a@petlog.app", password="secret1").status_code == 200
    res = _register(client, email="a@petlog.app", password="other99")
    assert res.status_code == 409
    assert res.json()["detail"] == "该邮箱已注册"


def test_register_bad_email(client):
    res = _register(client, email="not-an-email", password="secret1")
    assert res.status_code == 400
    assert res.json()["detail"] == "邮箱格式不正确"


def test_register_short_password(client):
    res = _register(client, email="a@petlog.app", password="123")
    assert res.status_code == 422


def test_me_without_token(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 401
    assert res.json()["detail"] == "请先登录"


def test_me_garbage_token(client):
    res = client.get("/api/auth/me", headers=_auth("not-a-jwt"))
    assert res.status_code == 401
    assert res.json()["detail"] == "请先登录"


def test_logout(client):
    res = client.post("/api/auth/logout")
    assert res.status_code == 200
    assert res.json() == {"ok": True}


def test_demo_user_seeded(client):
    """演示账号在种子后即可登录，与前端 DEMO_ACCOUNT 对齐。"""
    res = client.post("/api/auth/login", json={"email": "demo@petlog.app", "password": "petlog123"})
    assert res.status_code == 200
    assert res.json()["user"]["name"] == "梁欣"


def test_pets_require_auth(client):
    """数据隔离后 pets 已收归鉴权：未登录 401（原「暂不鉴权」口径已废弃，见表结构文档）。"""
    res = client.get("/api/pets")
    assert res.status_code == 401
