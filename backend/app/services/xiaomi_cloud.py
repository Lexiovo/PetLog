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


# miot 标准模式映射（lumi.acpartner.mcn02 实测：0=Auto,1=Cool,2=Dry,3=Heat,4=Fan）
AC_MODES = {"auto": 0, "cool": 1, "dry": 2, "heat": 3, "fan": 4}


async def set_ac_power(on: bool, target_temp: int | None = None, mode: str | None = None) -> list:
    """开/关空调（miot-spec prop/set）；开启时设目标温度 + 模式（默认制冷，可配）。"""
    _, _, service = await _ensure_client()
    did = settings.XIAOMI_AC_DID
    results = [
        await service.miot_set_prop(
            did, (settings.XIAOMI_AC_POWER_SIID, settings.XIAOMI_AC_POWER_PIID), bool(on)
        )
    ]
    if on:
        mode_val = AC_MODES.get((mode or settings.XIAOMI_AC_MODE).lower())
        if mode_val is not None:
            results.append(await service.miot_set_prop(did, (2, 2), mode_val))
        if target_temp is not None:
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


# 传感器属性映射：model → (温度 siid,piid, 湿度 siid,piid)。
# 不同设备的环境服务位置不同（按 miot-spec 实测）；未收录机型回退到 env 配置（温湿度计默认 2/1、2/2）。
SENSOR_PROPS_BY_MODEL: dict[str, tuple[int, int, int, int]] = {
    # 米家全效空气净化器 Ultra 增强版：环境服务 siid=3，温度 piid=7、湿度 piid=1
    "xiaomi.airp.ua3": (3, 7, 3, 1),
}

_model_cache: dict[str, str] = {}


async def _model_of(service, did: str) -> str:
    """按 did 查设备 model（一次 device_list 全量缓存）。"""
    if did not in _model_cache:
        for d in await service.device_list("full"):
            _model_cache[str(d.get("did", ""))] = str(d.get("model", ""))
    return _model_cache.get(did, "")


async def read_sensor(did: str | None = None) -> tuple[float | None, float | None] | None:
    """读温湿度传感器 → (温度℃, 湿度%)。
    did 可传（用户绑定的传感器，如空气净化器/温湿度计），缺省用全局配置；
    属性 siid/piid 按设备 model 自动映射，未收录机型回退 env 配置。"""
    did = did or settings.XIAOMI_SENSOR_DID
    if not did:
        return None
    _, _, service = await _ensure_client()
    model = await _model_of(service, did)
    t_sid, t_pid, h_sid, h_pid = SENSOR_PROPS_BY_MODEL.get(
        model,
        (settings.XIAOMI_SENSOR_TEMP_SIID, settings.XIAOMI_SENSOR_TEMP_PIID,
         settings.XIAOMI_SENSOR_HUM_SIID, settings.XIAOMI_SENSOR_HUM_PIID),
    )
    temp = await service.miot_get_prop(did, (t_sid, t_pid))
    hum = await service.miot_get_prop(did, (h_sid, h_pid))
    return (
        float(temp) if temp is not None else None,
        float(hum) if hum is not None else None,
    )


async def read_air(did: str | None = None) -> dict | None:
    """读空气质量（米家空气净化器 siid=3 环境服务 + siid=4 滤芯）。
    非净化器/未配置返回 None。字段缺省为 None。"""
    did = did or settings.XIAOMI_SENSOR_DID
    if not did:
        return None
    _, _, service = await _ensure_client()
    model = await _model_of(service, did)
    if not model.startswith(("xiaomi.airp", "zhimi.airp")):  # 目前仅净化器系列有空气读数
        return None
    try:
        pm25, co2, tvoc, hcho, filter_life = await service.miot_get_props(
            did, [(3, 4), (3, 8), (3, 9), (3, 10), (4, 1)]
        )
        return {
            "pm25": float(pm25) if pm25 is not None else None,
            "co2": float(co2) if co2 is not None else None,
            "tvoc": float(tvoc) if tvoc is not None else None,
            "hcho": float(hcho) if hcho is not None else None,
            "filterLife": int(filter_life) if filter_life is not None else None,
        }
    except Exception:
        return None


async def shutdown() -> None:
    global _cached
    if _cached is not None:
        session, _, _ = _cached
        await session.close()
        _cached = None
