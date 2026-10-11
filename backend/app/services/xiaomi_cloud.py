"""
米家云设备操作（纯函数：接收调用方传入的 MiIOService，不再持有全局客户端）。

按用户隔离由 `mi_client.py` 负责（每用户独立 ClientSession / MiAccount / token）。
本模块只做「读传感器 / 读空气质量 / 开关空调 / 开关净化器」这些业务操作，
siid/piid 映射也在这里（不同机型环境服务位置不同，按 model 自动映射）。

`backend/scripts/xiaomi_probe.py` 另有基于 env 凭据的独立登录（仅探针用，不进运行时）。
"""
import logging

logger = logging.getLogger(__name__)

# miot 标准模式映射（lumi.acpartner.mcn02 实测：0=Auto,1=Cool,2=Dry,3=Heat,4=Fan）
AC_MODES = {"auto": 0, "cool": 1, "dry": 2, "heat": 3, "fan": 4}

# 传感器属性映射：model → (温度 siid,piid, 湿度 siid,piid)。
# 不同设备的环境服务位置不同（按 miot-spec 实测）；未收录机型回退到默认配置。
SENSOR_PROPS_BY_MODEL: dict[str, tuple[int, int, int, int]] = {
    # 米家全效空气净化器 Ultra 增强版：环境服务 siid=3，温度 piid=7、湿度 piid=1
    "xiaomi.airp.ua3": (3, 7, 3, 1),
}

# 未收录机型的默认传感器属性（温湿度计常见：siid=2，温度 piid=1、湿度 piid=2）
DEFAULT_SENSOR_PROPS = (2, 1, 2, 2)

# 空调 miot-spec 属性（lumi.acpartner.mcn02 实测：siid=2 开关 piid=1、目标温度 piid=3）
AC_POWER_PROP = (2, 1)
AC_TEMP_PROP = (2, 3)
AC_MODE_PROP = (2, 2)

# 空气净化器开关（siid=2 piid=1，与空调同约定）
PURIFIER_POWER_PROP = (2, 1)

# 空气质量读数（米家空气净化器 siid=3 环境服务 + siid=4 滤芯）
AIR_PROPS = [(3, 4), (3, 8), (3, 9), (3, 10), (4, 1)]  # pm2.5, co2, tvoc, hcho, filterLife


def classify_model(model: str) -> str | None:
    """米家 model → Device.device_type；无法识别返回 None（不入库）。"""
    m = (model or "").lower()
    if any(k in m for k in ("acpartner", "lumi.ac", "xiaomi.ac", "aircondition")):
        return "ac_partner"
    if "airp." in m or "airpurifier" in m or "purifier" in m:
        return "purifier"
    if any(k in m for k in ("sensor_ht", "mijia.sensor", "mija.sensor", "weather")):
        return "sensor"
    if "camera" in m:
        return "camera"
    return None


async def read_sensor(service, did: str, model: str = "") -> tuple[float | None, float | None] | None:
    """读温湿度 → (温度℃, 湿度%)。属性按 model 自动映射，未收录机型用默认。"""
    if not did:
        return None
    t_sid, t_pid, h_sid, h_pid = SENSOR_PROPS_BY_MODEL.get(model, DEFAULT_SENSOR_PROPS)
    try:
        temp = await service.miot_get_prop(did, (t_sid, t_pid))
        hum = await service.miot_get_prop(did, (h_sid, h_pid))
    except Exception as e:  # noqa: BLE001 — 读数失败不阻断主流程
        logger.warning("read_sensor 失败 did=%s: %s", did, e)
        return None
    return (
        float(temp) if temp is not None else None,
        float(hum) if hum is not None else None,
    )


async def read_air(service, did: str, model: str = "") -> dict | None:
    """读空气质量（PM2.5/CO₂/TVOC/甲醛/滤芯）。非净化器或读失败返回 None。"""
    if not did:
        return None
    if model and not model.startswith(("xiaomi.airp", "zhimi.airp", "airp.")):
        return None
    try:
        pm25, co2, tvoc, hcho, filter_life = await service.miot_get_props(did, AIR_PROPS)
        return {
            "pm25": float(pm25) if pm25 is not None else None,
            "co2": float(co2) if co2 is not None else None,
            "tvoc": float(tvoc) if tvoc is not None else None,
            "hcho": float(hcho) if hcho is not None else None,
            "filterLife": int(filter_life) if filter_life is not None else None,
        }
    except Exception as e:  # noqa: BLE001
        logger.warning("read_air 失败 did=%s: %s", did, e)
        return None


async def get_power(service, did: str) -> bool | None:
    """读设备开关状态（空调/净化器共用 siid=2 piid=1）。"""
    if not did:
        return None
    try:
        v = await service.miot_get_prop(did, AC_POWER_PROP)
        return bool(v) if v is not None else None
    except Exception as e:  # noqa: BLE001
        logger.warning("get_power 失败 did=%s: %s", did, e)
        return None


async def set_ac_power(service, did: str, on: bool, target_temp: int | None = None,
                       mode: str | None = None) -> list:
    """开/关空调（miot-spec prop/set）；开启时设目标温度 + 模式。"""
    if not did:
        raise ValueError("未配置空调 did")
    results = [await service.miot_set_prop(did, AC_POWER_PROP, bool(on))]
    if on:
        mode_val = AC_MODES.get((mode or "cool").lower())
        if mode_val is not None:
            results.append(await service.miot_set_prop(did, AC_MODE_PROP, mode_val))
        if target_temp is not None:
            results.append(await service.miot_set_prop(did, AC_TEMP_PROP, int(target_temp)))
    return results


async def set_purifier_power(service, did: str, on: bool) -> list:
    """开/关空气净化器。"""
    if not did:
        raise ValueError("未配置空气净化器 did")
    return [await service.miot_set_prop(did, PURIFIER_POWER_PROP, bool(on))]
