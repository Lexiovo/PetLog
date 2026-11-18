"""MiService 3.0.1 compatibility for Xiaomi device-cloud requests.

Its device UA still advertises MiHome 6.0.103 / iOS 14.4, while its
authentication UA advertises the current client. The old device UA returned
HTTP 429 / -127 in the staging A/B test. Keep signing and authentication in
MiService; use its current client UA for xiaomiio requests only.
"""
from miservice import MiAccount
from miservice.miaccount import UA_LOGIN


class MiAccountWithCurrentDeviceUA(MiAccount):
    async def mi_request(self, sid, url, data, headers, relogin=True):
        if sid == "xiaomiio":
            headers = {**headers, "User-Agent": UA_LOGIN}
        return await super().mi_request(sid, url, data, headers, relogin)
