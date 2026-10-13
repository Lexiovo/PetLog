"""
消息推送测试：按用户飞书 webhook + 三重门禁（webhook/总开关/免打扰）+ 三个触发点。

⚠️ 全程拦截 httpx 外发，**绝不真发到飞书群**。
"""
import asyncio

import pytest

from tests.conftest import TestingSession
# fake_pipeline：拦掉 ffmpeg/LLM 的 Vlog 管线假件（与 test_vlog_api 共用）
from tests.vlog_fixtures import fake_pipeline  # noqa: F401


class FakeHttpx:
    """拦截 httpx.AsyncClient，记录外发的 webhook 与 payload。"""

    def __init__(self):
        self.sent: list[dict] = []   # {url, payload}
        self.fail = False

    def _client(self, *a, **kw):
        outer = self

        class _Resp:
            status_code = 200

            def raise_for_status(self):
                if outer.fail:
                    raise RuntimeError("boom")

        class _Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *e):
                return False

            async def post(self, url, json=None, **kw):
                outer.sent.append({"url": url, "payload": json})
                return _Resp()

        return _Client()


@pytest.fixture()
def fake_feishu(monkeypatch):
    """把 httpx.AsyncClient 换成假的，捕获所有飞书外发。"""
    from app.services import notify

    fake = FakeHttpx()
    monkeypatch.setattr(notify.httpx, "AsyncClient", fake._client)
    return fake


def _set_user_push(client, headers, **kwargs):
    """改当前用户的推送偏好。"""
    res = client.patch("/api/settings/push", json=kwargs, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


# ---------------------------------------------------------------- webhook 校验
def test_webhook_validation(client, demo_headers):
    """非法 webhook 地址 → 422；合法飞书地址通过；空串表示清空。"""
    res = client.patch("/api/settings/push",
                       json={"feishuWebhook": "https://evil.example.com/hook"}, headers=demo_headers)
    assert res.status_code == 422
    assert "格式不正确" in res.json()["detail"]

    ok = "https://open.feishu.cn/open-apis/bot/v2/hook/abc-123"
    res = client.patch("/api/settings/push", json={"feishuWebhook": ok}, headers=demo_headers)
    assert res.status_code == 200
    assert res.json()["feishuWebhook"] == ok

    res = client.patch("/api/settings/push", json={"feishuWebhook": ""}, headers=demo_headers)
    assert res.status_code == 200
    assert res.json()["feishuWebhook"] == ""


# ---------------------------------------------------------------- 三重门禁
def test_no_webhook_means_no_feishu_but_inbox_still_writes(client, demo_headers, fake_feishu):
    """未配 webhook → 不外发，但 App 内消息中心仍然写。"""
    _set_user_push(client, demo_headers, enabled=True, feishuWebhook="")

    res = client.post("/api/notifications",
                      json={"title": "T", "desc": "D"}, headers=demo_headers)
    assert res.status_code == 200
    assert fake_feishu.sent == []      # 没外发

    inbox = client.get("/api/notifications", headers=demo_headers).json()
    assert any(n["title"] == "T" for n in inbox)   # App 内有


def test_webhook_enabled_not_dnd_sends(client, demo_headers, fake_feishu):
    """配了 webhook + 总开关开 + 不在免打扰 → 外发到该用户自己的群。"""
    url = "https://open.feishu.cn/open-apis/bot/v2/hook/my-own-bot"
    _set_user_push(client, demo_headers,
                   enabled=True, feishuWebhook=url, dndStart="00:00", dndEnd="00:00")

    client.post("/api/notifications", json={"title": "告警", "desc": "D"}, headers=demo_headers)

    assert len(fake_feishu.sent) == 1
    assert fake_feishu.sent[0]["url"] == url          # 推到自己配的群
    card = fake_feishu.sent[0]["payload"]["card"]
    assert card["header"]["title"]["content"] == "告警"


def test_push_disabled_blocks_feishu(client, demo_headers, fake_feishu):
    """总开关关掉 → 不外发，App 内消息仍写。"""
    url = "https://open.feishu.cn/open-apis/bot/v2/hook/b"
    _set_user_push(client, demo_headers,
                   enabled=False, feishuWebhook=url, dndStart="00:00", dndEnd="00:00")

    client.post("/api/notifications", json={"title": "X", "desc": "D"}, headers=demo_headers)
    assert fake_feishu.sent == []
    assert any(n["title"] == "X" for n in client.get("/api/notifications", headers=demo_headers).json())


def test_dnd_blocks_feishu(client, demo_headers, fake_feishu):
    """免打扰时段内 → 不外发（App 内消息仍写，用户随时可看历史）。"""
    from datetime import datetime

    now = datetime.now()
    hh = f"{now.hour:02d}:{now.minute:02d}"   # 时段覆盖当前时刻
    _set_user_push(client, demo_headers,
                   enabled=True,
                   feishuWebhook="https://open.feishu.cn/open-apis/bot/v2/hook/b",
                   dndStart=hh, dndEnd=hh)

    # start==end 是「不启用免打扰」的约定，换成覆盖当前分钟的窗口
    h, m = now.hour, now.minute
    start = f"{h:02d}:{m:02d}"
    end_h, end_m = (h + 1) % 24, m
    _set_user_push(client, demo_headers,
                   dndStart=start, dndEnd=f"{end_h:02d}:{end_m:02d}")

    client.post("/api/notifications", json={"title": "Y", "desc": "D"}, headers=demo_headers)
    assert fake_feishu.sent == []


# ---------------------------------------------------------------- 测试推送接口
def test_test_push_requires_webhook(client, demo_headers):
    """没配 webhook 时点「发送测试推送」→ 422，给出可操作提示。"""
    _set_user_push(client, demo_headers, feishuWebhook="")
    res = client.post("/api/notifications/test", headers=demo_headers)
    assert res.status_code == 422
    assert "飞书" in res.json()["detail"]


def test_test_push_sends(client, demo_headers, fake_feishu):
    """配好后点测试 → 立刻外发到飞书群（演示兜底路径）。"""
    url = "https://open.feishu.cn/open-apis/bot/v2/hook/demo"
    _set_user_push(client, demo_headers,
                   enabled=True, feishuWebhook=url, dndStart="00:00", dndEnd="00:00")

    res = client.post("/api/notifications/test", headers=demo_headers)
    assert res.status_code == 200 and res.json()["ok"] is True
    assert len(fake_feishu.sent) == 1
    assert "测试推送" in fake_feishu.sent[0]["payload"]["card"]["header"]["title"]["content"]


# ---------------------------------------------------------------- 按用户隔离
def test_users_have_separate_webhooks(client, fake_feishu):
    """A/B 各配各的群 → 各推各的，互不串。"""
    from tests.conftest import login_headers

    def _reg(email):
        r = client.post("/api/auth/register", json={"email": email, "password": "petlog123"})
        return login_headers(client, email)

    ha = _reg("push-a@petlog.com")
    hb = _reg("push-b@petlog.com")
    url_a = "https://open.feishu.cn/open-apis/bot/v2/hook/group-a"
    url_b = "https://open.feishu.cn/open-apis/bot/v2/hook/group-b"
    _set_user_push(client, ha, enabled=True, feishuWebhook=url_a, dndStart="00:00", dndEnd="00:00")
    _set_user_push(client, hb, enabled=True, feishuWebhook=url_b, dndStart="00:00", dndEnd="00:00")

    client.post("/api/notifications", json={"title": "来自A", "desc": "D"}, headers=ha)
    client.post("/api/notifications", json={"title": "来自B", "desc": "D"}, headers=hb)

    by_url = {s["url"]: s["payload"]["card"]["header"]["title"]["content"] for s in fake_feishu.sent}
    assert by_url.get(url_a) == "来自A"
    assert by_url.get(url_b) == "来自B"


# ---------------------------------------------------------------- 自动触发点
def _has_ffmpeg() -> bool:
    import shutil
    return shutil.which("ffmpeg") is not None


def test_vlog_generate_auto_pushes(client, demo_headers, fake_feishu, fake_pipeline):
    """Vlog 生成完成 → 自动推一条到 App 内 + 条件外发飞书。

    用 fake_pipeline 拦掉 ffmpeg/LLM，不需要本机装 ffmpeg。
    """
    _set_user_push(client, demo_headers,
                   enabled=True,
                   feishuWebhook="https://open.feishu.cn/open-apis/bot/v2/hook/vlog",
                   dndStart="00:00", dndEnd="00:00")

    # 先跑分析产生快照
    r = client.post("/api/vlog/analyze", json={"petId": "cola"}, headers=demo_headers)
    assert r.status_code == 200, r.text
    import time
    for _ in range(40):
        s = client.get("/api/vlog/analysis", params={"petId": "cola"}, headers=demo_headers).json()
        if s.get("status") in ("done", "failed"):
            break
        time.sleep(0.2)
    assert s.get("status") == "done", s

    fake_feishu.sent.clear()
    r = client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
    assert r.status_code == 200, r.text

    # 1) 飞书外发了一条 Vlog 卡片
    titles = [s["payload"]["card"]["header"]["title"]["content"] for s in fake_feishu.sent]
    assert any("Vlog" in t for t in titles), f"未见 Vlog 自动推送: {titles}"

    # 2) App 内消息中心也有
    inbox = client.get("/api/notifications", headers=demo_headers).json()
    assert any("Vlog" in n["title"] for n in inbox)


def test_vlog_auto_push_respects_gates(client, demo_headers, fake_feishu, fake_pipeline):
    """生成 Vlog 时若门禁不过（如没配 webhook）→ App 内有记录，飞书不发。"""
    _set_user_push(client, demo_headers, feishuWebhook="", enabled=True,
                   dndStart="00:00", dndEnd="00:00")

    r = client.post("/api/vlog/analyze", json={"petId": "cola"}, headers=demo_headers)
    assert r.status_code == 200
    import time
    for _ in range(40):
        s = client.get("/api/vlog/analysis", params={"petId": "cola"}, headers=demo_headers).json()
        if s.get("status") in ("done", "failed"):
            break
        time.sleep(0.2)

    fake_feishu.sent.clear()
    r = client.post("/api/vlog/generate", json={"petId": "cola"}, headers=demo_headers)
    assert r.status_code == 200
    assert fake_feishu.sent == [], "没配 webhook 不该外发"
    inbox = client.get("/api/notifications", headers=demo_headers).json()
    assert any("Vlog" in n["title"] for n in inbox), "App 内消息应仍记录"


# ---------------------------------------------------------------- 告警汇总推送
def test_alert_digest_push(client, demo_headers, fake_feishu):
    """告警汇总：一次分析多条告警 → **只推一条**，不逐条刷屏。"""
    from app.services import behavior_pipeline, notify
    from app.services import notify as notify_mod

    _set_user_push(client, demo_headers,
                   enabled=True,
                   feishuWebhook="https://open.feishu.cn/open-apis/bot/v2/hook/digest",
                   dndStart="00:00", dndEnd="00:00")

    db = TestingSession()
    try:
        segments = [
            {"behavior": "anxious", "alert": True, "alert_level": "critical", "description": "持续吠叫"},
            {"behavior": "inactive", "alert": True, "alert_level": "warning", "description": "长时间未进食"},
            {"behavior": "resting", "alert": False},
        ]
        behavior_pipeline._push_alert_digest(db, "cola", segments, count=2)
        db.commit()
    finally:
        db.close()

    assert len(fake_feishu.sent) == 1, f"应只推一条汇总，实际 {len(fake_feishu.sent)} 条"
    card = fake_feishu.sent[0]["payload"]["card"]
    title = card["header"]["title"]["content"]
    assert "2 条异常告警" in title
    # 卡片带「打开 App 查看」按钮（自定义机器人发不了视频，只能引导进 App）
    actions = [e for e in card["elements"] if e.get("tag") == "action"]
    assert actions, "卡片应带操作按钮"


# ---------------------------------------------------------------- 如实上报
def test_test_push_reports_actual_send_not_switch_state(client, demo_headers, fake_feishu):
    """sentToFeishu 必须反映「真的尝试外发了」，不能拿开关状态冒充。

    实测踩到过：免打扰时段内接口返回 sentToFeishu=true，但飞书其实被拦住了 ——
    前端会提示「已发送到飞书群」而群里没有，比报错更难查。
    """
    url = "https://open.feishu.cn/open-apis/bot/v2/hook/honest"

    # 开关开着 + 配了 webhook，但落在免打扰 → 应 sentToFeishu=False + 给出原因
    from datetime import datetime

    now = datetime.now()
    _set_user_push(client, demo_headers,
                   enabled=True, feishuWebhook=url,
                   dndStart=f"{now.hour:02d}:{now.minute:02d}",
                   dndEnd=f"{(now.hour + 1) % 24:02d}:{now.minute:02d}")
    r = client.post("/api/notifications/test", headers=demo_headers).json()
    assert r["sentToFeishu"] is False
    assert r["skippedReason"] == "当前处于免打扰时段"
    assert fake_feishu.sent == []

    # 关掉总开关 → 同样如实上报
    _set_user_push(client, demo_headers,
                   enabled=False, feishuWebhook=url, dndStart="00:00", dndEnd="00:00")
    r = client.post("/api/notifications/test", headers=demo_headers).json()
    assert r["sentToFeishu"] is False
    assert r["skippedReason"] == "推送总开关已关闭"

    # 三门禁全过 → 才是真的外发
    _set_user_push(client, demo_headers,
                   enabled=True, feishuWebhook=url, dndStart="00:00", dndEnd="00:00")
    r = client.post("/api/notifications/test", headers=demo_headers).json()
    assert r["sentToFeishu"] is True
    assert r["skippedReason"] is None
    assert len(fake_feishu.sent) == 1
