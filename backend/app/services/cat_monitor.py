"""
猫咪行为识别 — LLM 慢层（语义标注/异常确认/精彩度打分）

快慢分离架构中的慢层：只对 segmenter + llm_budget 选出的候选段调用（每天 ≤100 次），
不再对全量抽帧盲扫。快层（运动检测/猫在场/切段）见 vision.py / segmenter.py。

call_mimo 是 monkeypatch 测试缝（同 ai_tools._chat 口径），测试一律拦截它、不触外网。
"""
import base64
import concurrent.futures
import io
import json
import logging
import re
import time
from typing import Optional

import requests
from PIL import Image

from ..config import settings

logger = logging.getLogger("petlog.cat_monitor")

# ─── 行为分析 Prompt ─────────────────────────────────────────────────────
BEHAVIOR_PROMPT = """你是一个智能宠物监控系统的AI分析模块。任务：识别猫咪行为并判断是否需要告警。

## 行为分类
正常行为（category=normal, alert=false, alert_level=info）：
- eating: 进食或饮水
- resting: 趴卧、睡觉、安静坐着/站着观察
- walking: 有目的的走动
- playing: 跑跳、扑咬玩具
- grooming: 舔毛、洗脸
- exploring: 好奇嗅闻、靠近镜头、探索物体

异常行为（category=abnormal, alert=true）：
- vomiting: 呕吐、干呕 → critical
- limping: 跛行 → critical
- hunched: 母鸡蹲 → critical
- inactive: 异常僵硬不动（非正常睡眠）→ warning
- anxious: 焦躁踱步、反复折返 → warning
- other_abnormal: 其他可疑行为 → warning

## 核心规则
1. 安静坐着/站着观察 = resting，不是 inactive
2. 不确定时 confidence < 0.6，默认归为正常
3. 描述必须基于实际看到的内容

## 精彩度 (highlight_score) — 按「当日集锦代表性」打分，拉开差距，不要都打 1
0=平淡（趴睡、发呆、静止不动）
1=日常（普通走动、普通理毛、喝水）
2=精彩瞬间（玩耍互动、跳上跳下、凑近镜头好奇张望、可爱睡姿、梳理特写、罕见动作）
3=必收录（异常或非常高光，如摔倒、呕吐、双猫打闹高潮）

## 描述 (description)
不超过 8 字的动作概括，例如「凑近镜头张望」「双猫互相理毛」。
不要出现时间、日期、"视频/画面中"等字样。

## 输出
只输出纯JSON，behavior字段必须是上述代号之一：
{"behavior":"代号","category":"normal/abnormal","confidence":0-1,"description":"≤8字概括","alert":bool,"alert_level":"info/warning/critical","highlight_score":0-3}"""

# ─── 远程干预策略 ─────────────────────────────────────────────────────────
INTERVENTION_MAP = {
    "anxious": {"sound": "calm_purring", "duration": 30, "cooldown": 120},
    "inactive": {"sound": "owner_voice", "duration": 15, "cooldown": 180},
}

VALID_BEHAVIORS = {
    "eating", "resting", "walking", "playing", "grooming", "exploring",
    "vomiting", "limping", "hunched", "inactive", "anxious", "other_abnormal",
}


class InterventionManager:
    """干预事件检测器 — 检测到焦虑等状态时产出干预记录（供时间线/告警展示）"""

    def __init__(self):
        self._last_trigger: dict[str, float] = {}
        self.interventions: list[dict] = []

    def check(self, behavior: str, alert_level: str, timestamp: float) -> Optional[dict]:
        config = INTERVENTION_MAP.get(behavior)
        if not config:
            return None
        if alert_level != "warning" and config.get("priority", "warning") != "critical":
            return None
        last = self._last_trigger.get(behavior, -9999)
        if timestamp - last < config["cooldown"]:
            return None
        self._last_trigger[behavior] = timestamp
        instruction = {
            "action": "play_soothing",
            "behavior": behavior,
            "sound": config["sound"],
            "duration_sec": config["duration"],
            "triggered_at": timestamp,
        }
        self.interventions.append(instruction)
        logger.info(f"干预触发: {behavior} → {config['sound']}")
        return instruction


# ─── LLM 调用 ────────────────────────────────────────────────────────────
def _extract_json(text: str) -> Optional[dict]:
    """从 LLM 文本里抠出行为 JSON。

    老实现只用平花括号正则，模型输出一旦带嵌套/前后说明文字就丢（表现为「调了但没标签」）。
    这里改成：优先 code fence，退回平衡括号扫描（可嵌套），最后整段 json.loads。
    """
    if not text:
        return None
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    # 平衡括号扫描：从第一个 { 起配对到对应 }
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start : i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except json.JSONDecodeError:
                        break  # 这个起点不是合法 JSON，找下一个 {
        start = text.find("{", start + 1)
    return None


def _parse_llm_response(data: dict) -> Optional[dict]:
    for block in data.get("content", []):
        if block.get("type") == "text" and block.get("text", "").strip():
            result = _extract_json(block["text"])
            if result:
                return result
    for block in data.get("content", []):
        if block.get("type") == "thinking":
            result = _extract_json(block.get("thinking", ""))
            if result:
                return result
    return None


def encode_frame(frame_path: str, max_width: int = 1280) -> str:
    """图片 → base64 JPEG（自动缩放）"""
    img = Image.open(frame_path)
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return base64.standard_b64encode(buf.getvalue()).decode()


def call_mimo(frames_b64: list[str], prompt: str = BEHAVIOR_PROMPT, retries: int = 2) -> Optional[dict]:
    """调用 mimo-v2-omni 行为分析（monkeypatch 测试缝）。

    返回解析出的行为 JSON；请求发出后失败不退预算（llm_budget.release 只在调用前异常时用）。
    """
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}
        for b64 in frames_b64
    ]
    content.append({"type": "text", "text": prompt})

    payload = {
        "model": settings.MIMO_MODEL,
        "max_tokens": 1000,
        "messages": [{"role": "user", "content": content}],
    }
    headers = {
        "x-api-key": settings.MIMO_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    url = f"{settings.MIMO_BASE_URL}/anthropic/v1/messages"

    last_error: Exception | None = None
    for attempt in range(retries + 1):
        if attempt:
            time.sleep(1.5 * attempt)  # 退避：并发 3 路时容易撞限流
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=settings.MIMO_TIMEOUT)
            data = resp.json()
            result = _parse_llm_response(data)
            if result:
                behavior = result.get("behavior", "")
                if behavior not in VALID_BEHAVIORS:
                    result["behavior"] = "other_abnormal"
                return result
            logger.warning(f"LLM 返回无法解析 (attempt {attempt+1}): {str(data)[:200]}")
        except Exception as e:
            last_error = e
            logger.warning(f"LLM 调用失败 (attempt {attempt+1}): {e}")
    if last_error:
        logger.warning(f"LLM 调用最终失败: {last_error}")
    return None


def call_mimo_text(prompt: str, retries: int = 1) -> Optional[dict]:
    """轻量纯文本 LLM 调用（BGM 选曲等），返回解析出的 JSON。monkeypatch 测试缝同 call_mimo。"""
    payload = {
        "model": settings.MIMO_MODEL,
        "max_tokens": 200,
        "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}]}],
    }
    headers = {
        "x-api-key": settings.MIMO_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    url = f"{settings.MIMO_BASE_URL}/anthropic/v1/messages"
    for attempt in range(retries + 1):
        if attempt:
            time.sleep(1.0)
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=settings.MIMO_TIMEOUT)
            result = _parse_llm_response(resp.json())
            if result:
                return result
        except Exception as e:
            logger.warning(f"文本 LLM 调用失败 (attempt {attempt+1}): {e}")
    return None


def label_segments(
    segments: list[dict],
    selected: list[tuple[dict, str]],
    frames_by_seg: dict[str, list[str]],
    acquire=None,
    release=None,
) -> tuple[int, list[dict]]:
    """对选中段并行 LLM 打标，写回 segment 字段。返回 (实际调用次数, 干预列表)。

    acquire(seg, bucket) -> bool：预算占用（False 则跳过该段，保持规则标注）。
    release(bucket)：调用发出前失败时退回。
    """
    intervention_mgr = InterventionManager()

    # 预算占用在主线程做（DB session 非线程安全），线程池里只跑网络调用
    tasks: list[tuple[dict, str, list[str]]] = []
    for seg, bucket in selected:
        frames = frames_by_seg.get(seg["id"], [])
        if not frames:
            continue
        if acquire and not acquire(seg, bucket):
            continue  # 预算不足：该段保持规则标注
        tasks.append((seg, bucket, frames))

    def _call(seg: dict, bucket: str, frames: list[str]):
        return seg, bucket, call_mimo(frames)

    llm_calls = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(_call, *task) for task in tasks]
        for future, (seg, bucket, _frames) in zip(futures, tasks):
            try:
                _seg, _bucket, result = future.result()
            except Exception as e:
                logger.warning(f"段标注失败: {e}")
                if release:
                    release(bucket)  # 调用未完成退回
                continue
            llm_calls += 1
            if not result:
                continue  # LLM 返回空：保持规则标注
            # LLM 结果覆盖段落字段（行为语义/异常判定/精彩度）
            seg["behavior"] = result.get("behavior", seg["behavior"])
            seg["category"] = result.get("category", "normal")
            seg["confidence"] = result.get("confidence", 0.5)
            seg["description"] = result.get("description", "")
            seg["alert"] = bool(result.get("alert", False))
            seg["alert_level"] = result.get("alert_level", "info")
            seg["highlight_score"] = int(result.get("highlight_score", 0))
            seg["label_source"] = "llm"
            if seg["alert"]:
                intervention_mgr.check(
                    seg["behavior"], seg["alert_level"], seg.get("start_sec", 0)
                )

    return llm_calls, intervention_mgr.interventions
