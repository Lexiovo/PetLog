"""
AI 健康分析：mock 规则引擎（移植自前端 src/services/ai/stats.ts + mock.ts）
+ DeepSeek（OpenAI 兼容）真实调用。API key 只存后端，不再进前端 bundle。
"""
import json
import re
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from ..config import settings

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def days_between(a: str, b: str) -> int:
    return round((datetime.fromisoformat(b) - datetime.fromisoformat(a)).days)


@dataclass
class InsightInput:
    pet_name: str
    species: str
    breed: str
    age_years: float
    weight_kg: float
    neutered: bool | None
    today: str
    weight_log: list[dict]  # [{date, kg}]
    records: list[dict]  # 前端 HealthRecord 同构（camelCase keys）


@dataclass
class Stats:
    weight: dict = field(default_factory=dict)
    temp: dict | None = None
    poop: dict | None = None
    due: dict = field(default_factory=dict)
    activity: dict = field(default_factory=dict)


def normal_temp_range(species: str) -> tuple[float, float]:
    return (38.0, 39.2) if species == "cat" else (37.5, 39.0)


def _month_ago(today: str, months: int) -> str:
    d = datetime.fromisoformat(today)
    y, m = d.year, d.month - months
    while m <= 0:
        y -= 1
        m += 12
    return f"{y:04d}-{m:02d}-{d.day:02d}"


def compute_stats(inp: InsightInput) -> Stats:
    s = Stats()

    # 体重
    log = sorted(inp.weight_log, key=lambda e: e["date"])
    if log:
        latest = log[-1]
        ref30 = next((e for e in log if e["date"] >= _month_ago(inp.today, 1)), log[0])
        ref90 = next((e for e in log if e["date"] >= _month_ago(inp.today, 3)), log[0])
        delta30 = round(latest["kg"] - ref30["kg"], 2)
        delta90_pct = (
            round((latest["kg"] - ref90["kg"]) / ref90["kg"] * 1000) / 10 if ref90["kg"] > 0 else None
        )
        trend = "flat"
        if delta90_pct is not None:
            if delta90_pct >= 2:
                trend = "up"
            elif delta90_pct <= -2:
                trend = "down"
        s.weight = {"latest": latest["kg"], "delta30d": delta30, "delta90dPct": delta90_pct, "trend": trend}
    else:
        s.weight = {"trend": "none"}

    # 体温
    temps = sorted(
        [r for r in inp.records if r.get("kind") == "temp" and r.get("tempC") is not None],
        key=lambda r: r["date"],
    )
    if temps:
        last = temps[-1]
        lo, hi = normal_temp_range(inp.species)
        s.temp = {
            "latest": last["tempC"],
            "latestDate": last["date"],
            "outOfRange": last["tempC"] < lo or last["tempC"] > hi,
            "normalRange": [lo, hi],
        }

    # 排便
    poops = [r for r in inp.records if r.get("kind") == "poop" and r.get("stoolScore") is not None]
    if poops:
        cutoff = datetime.fromisoformat(inp.today).toordinal() - 7
        recent = [r for r in poops if datetime.fromisoformat(r["date"]).toordinal() >= cutoff]
        scores = [r["stoolScore"] for r in recent]
        s.poop = {
            "count7d": len(recent),
            "avg7d": round(sum(scores) / len(scores), 1) if scores else None,
            "softCount7d": sum(1 for x in scores if x >= 4),
        }

    # 疫苗 / 驱虫到期
    overdue, due_soon = [], []
    for r in inp.records:
        if r.get("kind") not in ("vaccine", "deworm") or not r.get("nextDueDate"):
            continue
        days_left = days_between(inp.today, r["nextDueDate"])
        item = {
            "kind": r["kind"],
            "title": r["title"],
            "dueDate": r["nextDueDate"],
            "daysLeft": days_left,
        }
        if days_left < 0:
            overdue.append(item)
        elif days_left <= 30:
            due_soon.append(item)

    deworms = sorted(
        [r for r in inp.records if r.get("kind") == "deworm"],
        key=lambda r: r["date"],
        reverse=True,
    )
    last_deworm = None
    if deworms:
        d0 = deworms[0]
        last_deworm = {
            "title": d0["title"],
            "date": d0["date"],
            "daysAgo": days_between(d0["date"], inp.today),
            "scope": d0.get("dewormScope"),
        }
    s.due = {
        "overdue": overdue,
        "dueSoon": due_soon,
        "lastDeworm": last_deworm,
        "dewormStale": last_deworm is None or last_deworm["daysAgo"] > 90,
    }

    # 活跃度
    dates = sorted(r["date"] for r in inp.records)
    s.activity = {
        "daysSinceLastRecord": days_between(dates[-1], inp.today) if dates else None,
        "recordCount": len(inp.records),
    }
    return s


# ---------------------------------------------------------------- mock 规则
def mock_insight(inp: InsightInput) -> dict:
    s = compute_stats(inp)
    signals: list[dict] = []

    # 体重
    w = s.weight
    if w.get("trend") == "up":
        pct = w.get("delta90dPct") or 0
        signals.append({
            "id": "weight-trend",
            "level": "warn" if pct >= 5 else "ok",
            "text": f"体重近90天 +{pct}%，上升趋势{'偏快，建议关注饮食与运动' if pct >= 5 else '正常'}",
        })
    elif w.get("trend") == "down":
        pct = w.get("delta90dPct") or 0
        signals.append({
            "id": "weight-trend",
            "level": "warn" if pct <= -5 else "ok",
            "text": f"体重近90天 {pct}%，{'下降明显，建议排查食欲与健康' if pct <= -5 else '轻微回落'}",
        })
    elif w.get("trend") == "flat":
        signals.append({"id": "weight-trend", "level": "ok", "text": "体重平稳，保持现有喂养节奏"})
    else:
        signals.append({"id": "weight-no-data", "level": "warn", "text": "还没有体重记录，建议先记录一次基线体重"})

    # 体温
    if s.temp:
        lo, hi = s.temp["normalRange"]
        if s.temp["outOfRange"]:
            signals.append({
                "id": "temp-out-of-range",
                "level": "danger",
                "text": f"最近一次体温 {s.temp['latest']}℃（{s.temp['latestDate']}），超出正常范围 {lo}–{hi}℃，建议复测或就医",
            })
        else:
            signals.append({"id": "temp-ok", "level": "ok", "text": f"最近体温 {s.temp['latest']}℃，处于正常范围"})

    # 排便
    if s.poop:
        avg, soft = s.poop.get("avg7d"), s.poop.get("softCount7d", 0)
        if soft > 0 or (avg is not None and avg >= 4):
            signals.append({"id": "poop-soft", "level": "warn", "text": f"近7天有 {soft} 次软便（均分 {avg}），注意饮食过渡与饮水"})
        elif avg is not None and avg <= 2:
            signals.append({"id": "poop-hard", "level": "warn", "text": f"近7天排便偏硬（均分 {avg}），建议增加饮水与纤维摄入"})
        else:
            signals.append({"id": "poop-ok", "level": "ok", "text": "近期排便性状正常"})

    # 疫苗 / 驱虫
    for o in s.due.get("overdue", []):
        signals.append({
            "id": f"{o['kind']}-overdue",
            "level": "danger",
            "text": f"「{o['title']}」已过期 {abs(o['daysLeft'])} 天（原定 {o['dueDate']}），请尽快补种/补驱",
        })
    for d in s.due.get("dueSoon", []):
        signals.append({
            "id": f"{d['kind']}-due-soon",
            "level": "warn",
            "text": f"「{d['title']}」还有 {d['daysLeft']} 天到期（{d['dueDate']}），记得提前预约",
        })
    if s.due.get("dewormStale") and all(o["kind"] != "deworm" for o in s.due.get("overdue", [])):
        last = s.due.get("lastDeworm")
        signals.append({
            "id": "deworm-stale",
            "level": "warn",
            "text": f"距上次驱虫已 {last['daysAgo']} 天，建议安排一次驱虫" if last else "还没有驱虫记录，建议尽快安排",
        })

    # 活跃度
    days = s.activity.get("daysSinceLastRecord")
    if days is not None and days > 60:
        signals.append({"id": "stale-profile", "level": "warn", "text": f"已 {days} 天没有新健康记录，建议更新档案"})

    order = {"danger": 0, "warn": 1, "ok": 2}
    signals.sort(key=lambda x: order[x["level"]])

    score = 10.0
    for sig in signals:
        if sig["level"] == "warn":
            score -= 2
        elif sig["level"] == "danger":
            score -= 3.5
    score = max(0.0, min(10.0, round(score, 1)))

    any_danger = any(sig["level"] == "danger" for sig in signals)
    top = signals[0] if signals else None
    if top and top["level"] != "ok":
        summary = top["text"]
    elif signals:
        summary = "各项指标平稳，继续保持~"
    else:
        summary = "健康数据还很少，多记录一些档案后我会更懂 TA~"

    return {
        "summary": summary,
        "score": score,
        "priority": "P0" if any_danger else "P1",
        "signals": signals[:3],
        "generatedAt": datetime.now().isoformat(),
        "source": "mock",
    }


# ---------------------------------------------------------------- DeepSeek
SYSTEM_PROMPT = (
    "你是一位资深宠物健康顾问，擅长从体重、体温、排便、疫苗与驱虫记录中发现风险并给出可执行建议。\n"
    "只输出 JSON 对象，不要输出任何其他文字或代码块标记，结构必须是：\n"
    '{"summary": "一句话总体评价(中文,60字内)", "score": 0到10的数字(一位小数), "priority": "P0或P1", '
    '"signals": [{"id": "英文短横线id", "level": "ok|warn|danger", "text": "一句话信号(中文,40字内)"}]}\n'
    "规则：signals 最多 3 条，按严重程度降序；存在 danger 信号时 priority 必须是 P0，否则 P1；score 越高越健康。"
)


def _build_user_message(inp: InsightInput) -> str:
    s = compute_stats(inp)
    recent = sorted(inp.records, key=lambda r: r["date"], reverse=True)[:20]
    payload = {
        "pet": {
            "name": inp.pet_name,
            "species": inp.species,
            "breed": inp.breed,
            "ageYears": inp.age_years,
            "weightKg": inp.weight_kg,
            "neutered": inp.neutered,
        },
        "today": inp.today,
        "stats": {
            "weight": s.weight,
            "temp": s.temp,
            "poop": s.poop,
            "due": s.due,
            "activity": s.activity,
        },
        "recentRecords": recent,
    }
    return json.dumps(payload, ensure_ascii=False)


def _normalize_deepseek_content(content: str) -> dict:
    stripped = re.sub(r"^\s*```(?:json)?\s*|```\s*$", "", content, flags=re.I)
    data = json.loads(stripped)
    level_ok = {"ok", "warn", "danger"}
    signals = []
    for i, sig in enumerate((data.get("signals") or [])[:3]):
        level = sig.get("level") if sig.get("level") in level_ok else "ok"
        signals.append({"id": sig.get("id") or f"signal-{i}", "level": level, "text": str(sig.get("text", ""))})
    try:
        score = float(data.get("score", 7))
    except (TypeError, ValueError):
        score = 7.0
    score = max(0.0, min(10.0, round(score, 1)))
    return {
        "summary": data.get("summary") or "分析完成",
        "score": score,
        "priority": "P0" if data.get("priority") == "P0" else "P1",
        "signals": signals,
        "generatedAt": datetime.now().isoformat(),
        "source": "deepseek",
    }


def deepseek_insight(inp: InsightInput) -> dict:
    url = f"{settings.DEEPSEEK_BASE_URL.rstrip('/')}/chat/completions"
    res = httpx.post(
        url,
        headers={
            "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": settings.DEEPSEEK_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_message(inp)},
            ],
            "temperature": 0.4,
            "max_tokens": 2000,  # 推理模型需给推理留空间
            "response_format": {"type": "json_object"},
        },
        timeout=settings.DEEPSEEK_TIMEOUT,
    )
    res.raise_for_status()
    content = res.json()["choices"][0]["message"]["content"]
    return _normalize_deepseek_content(content)


def generate_insight(inp: InsightInput) -> dict:
    """provider=deepseek 且有 key 时走真实调用，否则回退 mock（永不因缺 key 失败）。"""
    if settings.AI_PROVIDER == "deepseek" and settings.DEEPSEEK_API_KEY:
        try:
            return deepseek_insight(inp)
        except Exception:
            # 真实调用失败时回退 mock，保证卡片有内容；前端想看错误可改为抛出
            return mock_insight(inp)
    return mock_insight(inp)
