"""
AI 工具箱（MiMo 多模态）：问诊 / 视觉识别 / 健康周报 / 告警解读。
全部走 OpenAI 兼容 chat/completions（小米内部网关，见 config DEEPSEEK_*）。
未配 Key 时各工具抛错由路由层转 503；健康分析/联动仍有规则引擎兜底，此处不做 mock 糊弄。
"""
import base64
import json
import re

import httpx

from ..config import settings
from ..models import Alert, HealthRecord, Pet, WeightEntry

JSON_CLEAN_RE = re.compile(r"^\s*```(?:json)?\s*|```\s*$", re.I)


def _parse(content: str) -> dict:
    return json.loads(JSON_CLEAN_RE.sub("", content or "{}").strip() or "{}")


async def _chat(messages: list[dict], max_tokens: int = 1500, timeout: float = 60) -> dict:
    """调 LLM 并解析 JSON 输出。失败抛错（路由层转 502/503）。图像输入推理较慢，timeout 放宽。"""
    if not settings.DEEPSEEK_API_KEY:
        raise RuntimeError("AI 服务未配置")
    async with httpx.AsyncClient(timeout=max(timeout, settings.DEEPSEEK_TIMEOUT)) as client:
        res = await client.post(
            f"{settings.DEEPSEEK_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}"},
            json={
                "model": settings.DEEPSEEK_MODEL,
                "messages": messages,
                "temperature": 0.4,
                "max_tokens": max_tokens,  # 推理模型（MiMo）需给推理留空间
                "response_format": {"type": "json_object"},
            },
        )
        if res.status_code != 200:
            raise RuntimeError(f"LLM {res.status_code}: {res.text[:120]}")
        content = res.json()["choices"][0]["message"]["content"]
    return _parse(content)


def _pet_brief(pet: Pet) -> str:
    neuter = "已绝育" if pet.neutered is True else "未绝育" if pet.neutered is False else "绝育情况未知"
    return f"{pet.name}（{pet.breed}，{'猫' if pet.species == 'cat' else '狗'}，{pet.age_years} 岁，{pet.weight_kg}kg，{neuter}）"


# ---------------------------------------------------------------- 1. AI 问诊
async def consult(pet: Pet, symptoms: str, duration: str = "") -> dict:
    """症状 → 初步判断/是否就医/居家护理建议。"""
    sys_p = (
        "你是资深宠物健康顾问。根据宠物档案与主人描述的症状给出初步分析。"
        "你不是执业兽医，必须提醒这不能替代就医诊断。只输出 JSON，结构："
        '{"summary": "一句话总体判断(40字内)", "urgency": "low|medium|high", '
        '"seeVet": true或false, "homeCare": ["居家护理建议1", "建议2", "建议3"], '
        '"warning": "一句注意事项(30字内)"}'
    )
    user_p = f"宠物档案：{_pet_brief(pet)}\n症状描述：{symptoms}\n持续时长：{duration or '未提供'}"
    data = await _chat([
        {"role": "system", "content": sys_p},
        {"role": "user", "content": user_p},
    ])
    urgency = data.get("urgency") if data.get("urgency") in ("low", "medium", "high") else "medium"
    return {
        "summary": str(data.get("summary") or "建议观察，情况持续请就医"),
        "urgency": urgency,
        "seeVet": bool(data.get("seeVet")),
        "homeCare": [str(x) for x in (data.get("homeCare") or [])][:5],
        "warning": str(data.get("warning") or "以上建议仅供参考，不能替代执业兽医诊断"),
    }


# ---------------------------------------------------------------- 2. 视觉识别
VISION_MODES = {
    "poop": "评估便便性状（Bristol 1-5 分：1 便秘…3 正常…5 稀便）与健康提示",
    "food": "识别食物种类、估算热量（kcal/100g 大致量级）、给出喂食建议",
    "body": "评估宠物体况（偏瘦/标准/偏胖）与体重管理建议",
}

async def _to_data_uri(image_url: str) -> str:
    """http(s) 图片后端下载转 base64 data URI——内网 LLM 网关不保证能下载外网图，
    data URI 直传最稳。data URI 原样返回。"""
    if image_url.startswith("data:"):
        return image_url
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        res = await client.get(image_url, headers={"User-Agent": "Mozilla/5.0 (PetLog AI Vision)"})
        res.raise_for_status()
        mime = res.headers.get("content-type", "image/jpeg").split(";")[0]
        return f"data:{mime};base64,{base64.b64encode(res.content).decode()}"


async def vision(pet: Pet, mode: str | None, image_url: str) -> dict:
    """多模态识别。mode 给定时做单任务评估（便便/食物/体况）；不给定时由模型先判别类别再评估。

    image_url 支持 http(s) 或 data URI。返回的 mode 是**识别出**的类别（调用方据此决定要不要给 Bristol 分）。
    """
    if mode in VISION_MODES:
        task_desc = VISION_MODES[mode]
        sys_p = (
            f"你是宠物健康视觉助手。任务：{task_desc}。\n"
            '只输出 JSON，结构：{"verdict": "一句话结论(30字内)", "score": 1-5数字或null, '
            '"advice": "一句建议(40字内)", "detail": "简要依据(50字内)"}\n'
            "score 仅便便评分模式给出（1 便秘…5 稀便）；其他模式给 null。看不清/不是目标对象时如实说明。"
        )
    else:
        # 无类别提示：先分类，再按同一套 JSON 输出评估（mode 由模型回报）
        sys_p = (
            "你是宠物健康视觉助手。主人可能拍了便便、宠物食物或宠物体况，"
            "请先判别这张图属于哪一类，再按该类评估。\n"
            '只输出 JSON，结构：{"mode": "poop|food|body", "verdict": "一句话结论(30字内)", '
            '"score": 1-5数字或null, "advice": "一句建议(40字内)", "detail": "简要依据(50字内)"}\n'
            "mode 取 poop（便便）/ food（食物）/ body（体况）；score 仅便便给 Bristol 1-5 分"
            "（1 便秘…3 正常…5 稀便），其余给 null。看不清/都不是时如实说明，mode 给最接近的一类。"
        )
    data = await _chat([
        {"role": "system", "content": sys_p},
        {"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": await _to_data_uri(image_url)}},
            {"type": "text", "text": f"宠物档案：{_pet_brief(pet)}。请分析这张图。"},
        ]},
    ])
    score = data.get("score")
    score = int(score) if isinstance(score, (int, float)) and 1 <= int(score) <= 5 else None
    # 命中单任务模式时 mode 以请求为准（与调用方一致）；否则取模型判别结果，非法值兜底 body
    detected = str(data.get("mode") or "").lower()
    out_mode = mode if mode in VISION_MODES else (detected if detected in VISION_MODES else "body")
    if out_mode != "poop":
        score = None  # Bristol 分只对便便成立，其他类别即使模型给了也丢掉
    return {
        "mode": out_mode,
        "verdict": str(data.get("verdict") or "识别完成"),
        "score": score,
        "advice": str(data.get("advice") or ""),
        "detail": str(data.get("detail") or ""),
    }


# ---------------------------------------------------------------- 3. 健康周报
async def weekly_report(pet: Pet, stats_summary: str, records_recent: list[dict]) -> dict:
    """本周健康数据 → 周报文案（适合截图分享）。"""
    sys_p = (
        "你是宠物健康编辑。把本周健康数据写成一份温馨简洁的健康周报（适合发朋友圈/飞书）。"
        "只输出 JSON，结构："
        '{"title": "周报标题(15字内，可带emoji)", "body": "2-3句周报正文(100字内)", '
        '"highlights": ["要点1(20字内)", "要点2", "要点3"], "stars": 1-5的整数(本周健康指数)}'
    )
    user_p = f"宠物：{_pet_brief(pet)}\n本周数据统计：\n{stats_summary}\n\n最近记录：\n" + json.dumps(
        records_recent, ensure_ascii=False
    )
    data = await _chat([
        {"role": "system", "content": sys_p},
        {"role": "user", "content": user_p},
    ])
    stars = data.get("stars")
    return {
        "title": str(data.get("title") or "🐾 本周健康周报"),
        "body": str(data.get("body") or "本周状态平稳~"),
        "highlights": [str(x) for x in (data.get("highlights") or [])][:4],
        "stars": min(5, max(1, int(stars))) if isinstance(stars, (int, float)) else 3,
    }


# ---------------------------------------------------------------- 4. 告警解读
async def explain_alert(pet: Pet, alert: Alert) -> dict:
    """告警 → 可能原因/严重程度/处理建议。"""
    sys_p = (
        "你是宠物行为与健康顾问。解读一条宠物监护告警。只输出 JSON，结构："
        '{"cause": "可能原因(40字内)", "severity": "low|medium|high", '
        '"action": "建议处理方式(40字内)", "isUrgent": true或false}'
    )
    user_p = (
        f"宠物：{_pet_brief(pet)}\n"
        f"告警：[{alert.level}] {alert.title} — {alert.desc}（{alert.time}）"
    )
    data = await _chat([
        {"role": "system", "content": sys_p},
        {"role": "user", "content": user_p},
    ], max_tokens=800)
    sev = data.get("severity") if data.get("severity") in ("low", "medium", "high") else "medium"
    return {
        "cause": str(data.get("cause") or "请结合近期状态综合判断"),
        "severity": sev,
        "action": str(data.get("action") or "持续观察，异常请就医"),
        "isUrgent": bool(data.get("isUrgent")),
    }


def weekly_stats_summary(
    pet: Pet, weights: list[WeightEntry], records: list[HealthRecord], alert_count: int
) -> str:
    """周报用的数据摘要（纯文本给 LLM）。"""
    lines = [f"当前体重 {pet.weight_kg}kg"]
    if len(weights) >= 2:
        delta = round(weights[-1].kg - weights[-2].kg, 2)
        lines.append(f"体重较上次记录 {delta:+}kg（历史 {len(weights)} 条）")
    by_kind: dict[str, int] = {}
    for r in records:
        by_kind[r.kind] = by_kind.get(r.kind, 0) + 1
    lines.append("历史记录分布：" + "，".join(f"{k} {v} 条" for k, v in by_kind.items()))
    temps = [r.temp_c for r in records if r.kind == "temp" and r.temp_c is not None]
    if temps:
        lines.append(f"体温记录 {len(temps)} 次，最近 {temps[-1]}℃")
    poops = [r.stool_score for r in records if r.kind == "poop" and r.stool_score is not None]
    if poops:
        lines.append(f"排便记录 {len(poops)} 次，最近评分 {poops[-1]}/5")
    lines.append(f"当前未处理告警 {alert_count} 条")
    return "\n".join(lines)
