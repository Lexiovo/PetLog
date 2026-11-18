"""Exercise inherited request delegation without accessing Xiaomi."""
import asyncio
import pytest
from miservice import MiAccount
from miservice.miaccount import UA_LOGIN
from app.services.mi_account_compat import MiAccountWithCurrentDeviceUA


@pytest.mark.parametrize("sid", ["xiaomiio", "micoapi"])
def test_only_device_cloud_ua_changes(monkeypatch, sid):
    seen = {}
    payload = object()
    original = {"User-Agent": "old-client", "x-xiaomi-protocal-flag-cli": "PROTOCAL-HTTP2"}

    async def request(self, service, url, data, headers, relogin=True):
        seen.update(service=service, url=url, data=data, headers=headers, relogin=relogin)
        return {"code": 0, "result": {"list": []}}

    monkeypatch.setattr(MiAccount, "mi_request", request)
    account = MiAccountWithCurrentDeviceUA(object(), "fake", "", token_store=None)
    result = asyncio.run(account.mi_request(sid, "https://api.io.mi.com/app/home/device_list",
                                             payload, original, False))
    assert result == {"code": 0, "result": {"list": []}}
    assert seen["headers"]["User-Agent"] == (UA_LOGIN if sid == "xiaomiio" else "old-client")
    assert seen["headers"]["x-xiaomi-protocal-flag-cli"] == "PROTOCAL-HTTP2"
    assert seen["data"] is payload
    assert seen["service"] == sid
    assert seen["relogin"] is False
    assert original["User-Agent"] == "old-client"
