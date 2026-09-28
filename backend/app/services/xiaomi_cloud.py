"""
米家云对接（方案 C）：通过非官方 MIoT 云接口控制真实米家设备。
- 依赖 miservice（MiAccount + MiIOService），sid=xiaomiio，凭证只存后端 env
- 未配置（无账号/无 did）时 is_configured()=False，调用方回退本地状态（mock 演示）
- 米家 App 能同步显示的原因：控制指令与米家 App 走同一小米云端设备状态
⚠️ 非官方接口：账号风控/接口变动可能导致失败；请用专用演示账号，勿用主人号。
"""
import asyncio

from ..config import settings

_lock = asyncio.Lock()
_cached = None  # (aiohttp_session, account, service)


def is_configured() -> bool:
    return bool(settings.XIAOMI_USER and settings.XIAOMI_PASS and settings.XIAOMI_AC_DID)


async def _ensure_client():
    """登录小米云并缓存客户端（token 落盘，重启免重复登录）。"""
    global _cached
    if _cached is not None:
        return _cached
    async with _lock:
        if _cached is not None:
            return _cached
        from aiohttp import ClientSession, TCPConnector
        from miservice import MiAccount, MiIOService

        # ssl=False：小米云证书链在部分环境(Python 3.14)校验失败，测试环境禁用证书验证
        session = ClientSession(connector=TCPConnector(ssl=False))
        account = MiAccount(
            session,
            settings.XIAOMI_USER,
            settings.XIAOMI_PASS,
            token_store=settings.XIAOMI_TOKEN_STORE,
        )
        ok = await account.login("xiaomiio")
        if not ok:
            await session.close()
            raise RuntimeError("小米云登录失败（检查账号密码 / 是否需要短信验证码）")
        service = MiIOService(account, settings.XIAOMI_SERVER)
        _cached = (session, account, service)
        return _cached


async def list_devices() -> list[dict]:
    """账号下全部米家设备：[{name, model, did, token}]，探针脚本用来找空调伴侣 did。"""
    _, _, service = await _ensure_client()
    return await service.device_list("full")


async def set_ac_power(on: bool, target_temp: int | None = None) -> list:
    """开/关空调（miot-spec prop/set）；开启时可顺带设定目标温度。"""
    _, _, service = await _ensure_client()
    did = settings.XIAOMI_AC_DID
    results = [
        await service.miot_set_prop(
            did, (settings.XIAOMI_AC_POWER_SIID, settings.XIAOMI_AC_POWER_PIID), bool(on)
        )
    ]
    if on and target_temp is not None:
        results.append(
            await service.miot_set_prop(
                did, (settings.XIAOMI_AC_TEMP_SIID, settings.XIAOMI_AC_TEMP_PIID), int(target_temp)
            )
        )
    return results


async def set_purifier_power(on: bool) -> list:
    """开/关空气净化器（miot-spec prop/set）。"""
    _, _, service = await _ensure_client()
    did = settings.XIAOMI_PURIFIER_DID
    return [
        await service.miot_set_prop(
            did, (settings.XIAOMI_PURIFIER_POWER_SIID, settings.XIAOMI_PURIFIER_POWER_PIID), bool(on)
        )
    ]


async def read_sensor(did: str | None = None) -> tuple[float | None, float | None] | None:
    """读温湿度计 → (温度℃, 湿度%)；did 可传（用户绑定的传感器），缺省用全局配置。"""
    did = did or settings.XIAOMI_SENSOR_DID
    if not did:
        return None
    _, _, service = await _ensure_client()
    temp = await service.miot_get_prop(
        did, (settings.XIAOMI_SENSOR_TEMP_SIID, settings.XIAOMI_SENSOR_TEMP_PIID)
    )
    hum = await service.miot_get_prop(
        did, (settings.XIAOMI_SENSOR_HUM_SIID, settings.XIAOMI_SENSOR_HUM_PIID)
    )
    return (
        float(temp) if temp is not None else None,
        float(hum) if hum is not None else None,
    )


async def shutdown() -> None:
    global _cached
    if _cached is not None:
        session, _, _ = _cached
        await session.close()
        _cached = None
