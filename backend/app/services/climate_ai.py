"""
AI 联动判断：室温/湿度 → 是否开空调。
- rule（默认）：阈值规则，确定性、零成本、演示稳定
- deepseek：LLM 判断（prompt 里带上宠物信息，考虑「有猫在场」的温度偏好）；
  失败自动回退 rule，联动永不因 AI 不可用而中断。
"""
from ..config import settings

RULE_DETAIL = f"规则：室温 ≥ {settings.CLIMATE_ON_THRESHOLD}℃ 开空调，设定 {settings.CLIMATE_TARGET_TEMP}℃"

DEEPSEEK_SYSTEM = (
    "你是智能家居助手，家里有一只宠物。根据室温与湿度判断是否需要开空调。"
    "只输出 JSON：{\"on\": true或false, \"targetTemp\": 16-30的整数, \"reason\": \"中文一句话(30字内)\"}。"
    "原则：猫舒适区 20-28℃；温度≥28 或湿度>70 建议开；温度≤26 建议关。"
)


async def should_ac_be_on(
    temp_c: float, humidity: float | None, pet_name: str = "宠物"
) -> tuple[bool, int, str]:
    """返回 (是否开空调, 目标温度, 判断依据说明)。"""
    if settings.CLIMATE_AI != "deepseek" or not settings.DEEPSEEK_API_KEY:
        on = temp_c >= settings.CLIMATE_ON_THRESHOLD
        return on, settings.CLIMATE_TARGET_TEMP, RULE_DETAIL

    try:
        import httpx

        res = await httpx.AsyncClient(timeout=15).post(
            f"{settings.DEEPSEEK_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}"},
            json={
                "model": settings.DEEPSEEK_MODEL,
                "messages": [
                    {"role": "system", "content": DEEPSEEK_SYSTEM},
                    {
                        "role": "user",
                        "content": f"宠物名：{pet_name}；室温：{temp_c}℃；湿度：{humidity if humidity is not None else '未知'}%",
                    },
                ],
                "temperature": 0.2,
                "max_tokens": 1000,  # 推理模型需给推理留空间
                "response_format": {"type": "json_object"},
            },
        )
        res.raise_for_status()
        import json
        import re

        content = res.json()["choices"][0]["message"]["content"]
        data = json.loads(re.sub(r"^\s*```(?:json)?\s*|```\s*$", "", content, flags=re.I))
        on = bool(data.get("on"))
        target = int(data.get("targetTemp") or settings.CLIMATE_TARGET_TEMP)
        target = max(16, min(30, target))
        reason = str(data.get("reason") or "AI 判断")
        return on, target, f"DeepSeek：{reason}"
    except Exception:
        # AI 不可用时回退规则，保证联动可用
        on = temp_c >= settings.CLIMATE_ON_THRESHOLD
        return on, settings.CLIMATE_TARGET_TEMP, RULE_DETAIL + "（AI 不可用，已回退）"
