"""AI 工具箱接口测试（monkeypatch LLM，不真实调用外网）。"""
import pytest

from app.services import ai_tools
from tests.conftest import login_headers

CONSULT_RESULT = {
    "summary": "疑似肠胃不适", "urgency": "medium", "seeVet": False,
    "homeCare": ["清淡饮食", "观察精神状态", "保证饮水"], "warning": "仅供参考",
}


@pytest.fixture()
def fake_llm(monkeypatch):
    """拦截 _chat，返回可控 JSON。"""
    calls = []

    async def fake(messages, max_tokens=1500):
        calls.append({"messages": messages, "max_tokens": max_tokens})
        # 按 system prompt 特征分流返回
        sys_p = messages[0]["content"]
        if "视觉助手" in sys_p:
            return {"verdict": "便便偏软", "score": 4, "advice": "注意饮食", "detail": "性状较稀"}
        if "周报" in sys_p:
            return {"title": "🐾 本周健康周报", "body": "整体平稳", "highlights": ["体重稳定"], "stars": 4}
        if "告警" in sys_p:
            return {"cause": "可能口渴", "severity": "low", "action": "补水观察", "isUrgent": False}
        return CONSULT_RESULT

    monkeypatch.setattr(ai_tools, "_chat", fake)

    async def fake_download(image_url: str) -> str:
        return image_url  # 测试不真实下载图片

    monkeypatch.setattr(ai_tools, "_to_data_uri", fake_download)
    return calls


def test_consult_flow(client, fake_llm):
    headers, pet_id = _user_and_pet(client)
    res = client.post(
        f"/api/pets/{pet_id}/ai/consult",
        json={"symptoms": "两天没吃饭，精神差", "duration": "2天"},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["summary"] == CONSULT_RESULT["summary"]
    assert d["urgency"] == "medium" and d["seeVet"] is False
    assert len(d["homeCare"]) == 3
    # 未登录 401
    assert client.post(f"/api/pets/{pet_id}/ai/consult", json={"symptoms": "x"}).status_code == 401
    # 空症状 422
    assert client.post(
        f"/api/pets/{pet_id}/ai/consult", json={"symptoms": "  "}, headers=headers
    ).status_code == 422


def test_vision_flow(client, fake_llm):
    headers, pet_id = _user_and_pet(client)
    res = client.post(
        f"/api/pets/{pet_id}/ai/vision",
        json={"mode": "poop", "imageUrl": "https://example.com/a.jpg"},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["score"] == 4 and d["mode"] == "poop"


def test_weekly_report_flow(client, fake_llm):
    headers, pet_id = _user_and_pet(client)
    res = client.post(f"/api/pets/{pet_id}/ai/weekly-report", headers=headers)
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["stars"] == 4 and d["title"]
    assert d["highlights"] == ["体重稳定"]


def test_alert_explain_flow_and_isolation(client, fake_llm):
    a = login_headers(client, "demo@petlog.app")
    b_headers = login_headers(client, "test1@petlog.com") if _can_login_test(client) else None
    # demo 的告警 a1 可解读
    res = client.post("/api/alerts/a1/ai/explain", headers=a)
    assert res.status_code == 200, res.text
    assert res.json()["severity"] == "low"
    if b_headers:
        # 越权解读他人告警 → 404
        assert client.post("/api/alerts/a1/ai/explain", headers=b_headers).status_code == 404


def test_quota_on_ai_tools(client, monkeypatch, fake_llm):
    from app.config import settings

    monkeypatch.setattr(settings, "QUOTA_AI_EXTRA_PER_DAY", 1)
    headers, pet_id = _user_and_pet(client, "qa-quota@petlog.com")
    assert client.post(
        f"/api/pets/{pet_id}/ai/consult", json={"symptoms": "x"}, headers=headers
    ).status_code == 200
    res = client.post(f"/api/pets/{pet_id}/ai/consult", json={"symptoms": "x"}, headers=headers)
    assert res.status_code == 429
    assert "AI 问诊" in res.json()["detail"]


def test_llm_failure_not_charged(client, monkeypatch):
    """LLM 失败 → 502 且不扣配额。"""
    from app.config import settings

    async def boom(messages, max_tokens=1500):
        raise RuntimeError("llm down")

    monkeypatch.setattr(ai_tools, "_chat", boom)
    monkeypatch.setattr(settings, "QUOTA_AI_EXTRA_PER_DAY", 2)
    headers, pet_id = _user_and_pet(client, "qa-fail@petlog.com")
    assert client.post(
        f"/api/pets/{pet_id}/ai/consult", json={"symptoms": "x"}, headers=headers
    ).status_code == 502
    # 失败不扣次：连试两次都应是 502 而不是 429
    assert client.post(
        f"/api/pets/{pet_id}/ai/consult", json={"symptoms": "x"}, headers=headers
    ).status_code == 502


# ---------------------------------------------------------------- helpers
def _can_login_test(client) -> bool:
    return client.post(
        "/api/auth/login", json={"email": "test1@petlog.com", "password": "petlog123"}
    ).status_code == 200


def _user_and_pet(client, email: str = "ai-user@petlog.com"):
    res = client.post("/api/auth/register", json={"email": email, "password": "petlog123"})
    assert res.status_code == 200, res.text
    h = {"Authorization": f"Bearer {res.json()['token']}"}
    pet = client.post(
        "/api/pets",
        json={"name": "AI测试猫", "species": "cat", "breed": "狸花", "sex": "female",
              "ageYears": 1, "weightKg": 3.5, "avatar": "🐱"},
        headers=h,
    ).json()
    return h, pet["id"]
