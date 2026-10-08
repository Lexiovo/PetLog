"""
猫咪行为识别服务 — 快慢分离架构
快层：帧间差分运动检测（纯 CPU，~10ms/帧）
慢层：mimo-v2-omni 多模态 LLM 行为分析
"""
import base64
import concurrent.futures
import io
import re
import json
import logging
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

import numpy as np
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

## 精彩度 (highlight_score)
0=无聊(长时间静止) 1=一般(日常) 2=精彩(玩耍/互动) 3=必收录(异常/罕见)

## 输出
只输出纯JSON，behavior字段必须是上述代号之一：
{"behavior":"代号","category":"normal/abnormal","confidence":0-1,"description":"一句话","alert":bool,"alert_level":"info/warning/critical","highlight_score":0-3}"""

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
    """远程干预触发器 — 检测到焦虑等状态时触发安抚音乐/叫声"""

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


# ─── 快层：运动检测 ────────────────────────────────────────────────────────
def frame_diff_ratio(path_a: str, path_b: str, threshold: int = 15) -> float:
    """两帧之间的运动像素占比（纯 numpy，无需 OpenCV）"""
    img_a = np.array(Image.open(path_a).convert("L").resize((160, 90)))
    img_b = np.array(Image.open(path_b).convert("L").resize((160, 90)))
    diff = np.abs(img_a.astype(int) - img_b.astype(int))
    return float(np.sum(diff > threshold) / diff.size)


# ─── LLM 调用 ────────────────────────────────────────────────────────────
def _extract_json(text: str) -> Optional[dict]:
    if not text:
        return None
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    m = re.search(r"(\{[^{}]*\})", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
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
    """调用 mimo-v2-omni 行为分析"""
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

    for attempt in range(retries + 1):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=settings.MIMO_TIMEOUT)
            result = _parse_llm_response(resp.json())
            if result:
                # 校验 behavior 字段
                behavior = result.get("behavior", "")
                if behavior not in VALID_BEHAVIORS:
                    result["behavior"] = "other_abnormal"
                return result
        except Exception as e:
            logger.warning(f"LLM 调用失败 (attempt {attempt+1}): {e}")
    return None


# ─── 主分析流程 ────────────────────────────────────────────────────────────
def extract_frames(video_path: str, interval_sec: float = 2.0) -> tuple[list[tuple[float, str]], str]:
    """按时间间隔抽帧，返回 ([(timestamp, frame_path), ...], 临时目录路径)"""
    out_dir = tempfile.mkdtemp(prefix="petlog_frames_")
    duration = get_video_duration(video_path)
    frames = []

    t = 1.0
    idx = 0
    while t < duration:
        out_path = str(Path(out_dir) / f"f{idx:04d}.jpg")
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t:.1f}", "-i", video_path,
             "-vf", "scale=1280:-2", "-frames:v", "1", "-q:v", "3", out_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        frames.append((t, out_path))
        t += interval_sec
        idx += 1

    return frames, out_dir


def get_video_duration(video_path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video_path]
    ).decode().strip()
    return float(out)


def analyze_video(
    video_path: str,
    interval_sec: float = 10.0,
    llm_min_interval: float = 30.0,
    frames_for_llm: int = 4,
    motion_threshold: float = 0.02,
) -> dict:
    """
    完整行为分析 pipeline：抽帧 → 运动检测 → LLM 分析 → 干预触发

    返回:
        {
            "timeline": [...],       # 行为时间线
            "alerts": [...],         # 告警列表
            "interventions": [...],  # 干预指令
            "stats": {...},          # 性能统计
        }
    """
    t_start = time.perf_counter()
    duration = get_video_duration(video_path)

    # Step1: 抽帧
    logger.info(f"抽帧: {video_path} ({duration:.0f}s)")
    frames, frames_dir = extract_frames(video_path, interval_sec)
    t_extract = time.perf_counter() - t_start

    try:
        # Step2: 运动检测
        logger.info(f"运动检测: {len(frames)}帧")
        motion_results = []  # (timestamp, path, ratio, has_motion)
        for i in range(1, len(frames)):
            t_prev, p_prev = frames[i - 1]
            t_curr, p_curr = frames[i]
            ratio = frame_diff_ratio(p_prev, p_curr)
            motion_results.append((t_curr, p_curr, ratio, ratio > motion_threshold))
        t_motion = time.perf_counter() - t_start - t_extract

        motion_frames = [m for m in motion_results if m[3]]

        # Step3: LLM 分析（并行调用）
        logger.info(f"LLM分析: {len(motion_frames)}运动帧")
        intervention_mgr = InterventionManager()
        timeline = []
        alerts = []
        llm_calls = 0

        # 收集需要分析的批次
        batches = []
        frame_buffer: list[tuple[float, str, float]] = []  # (time, path, motion_ratio)
        last_llm_time = -999.0
        for t_curr, p_curr, ratio, has_motion in motion_results:
            if not has_motion:
                continue
            frame_buffer.append((t_curr, p_curr, ratio))
            if len(frame_buffer) > frames_for_llm:
                frame_buffer.pop(0)
            if len(frame_buffer) < frames_for_llm:
                continue
            if t_curr - last_llm_time < llm_min_interval:
                continue
            last_llm_time = t_curr
            batches.append(list(frame_buffer))

        # 并行调用（同时 3 个）
        def _analyze_batch(batch):
            frames_b64 = [encode_frame(p) for _, p, _ in batch]
            return call_mimo(frames_b64)

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(_analyze_batch, b) for b in batches]
            for future, batch in zip(futures, batches):
                result = future.result()
                llm_calls += 1
                if result:
                    t_curr = batch[-1][0]
                    motion_ratio = batch[-1][2]
                    result["timestamp"] = t_curr
                    result["time_str"] = f"{int(t_curr) // 60}:{int(t_curr) % 60:02d}"
                    result["motion_ratio"] = round(motion_ratio, 4)
                    timeline.append(result)
                    if result.get("alert"):
                        alerts.append(result)
                    intervention = intervention_mgr.check(
                        result.get("behavior", ""),
                        result.get("alert_level", "info"),
                        t_curr,
                    )
                    if intervention:
                        result["intervention"] = intervention

        timeline.sort(key=lambda x: x.get("timestamp", 0))
    finally:
        # 清理临时帧文件
        shutil.rmtree(frames_dir, ignore_errors=True)

    t_llm = time.perf_counter() - t_start - t_extract - t_motion

    stats = {
        "video_duration_sec": round(duration, 1),
        "total_frames": len(frames),
        "motion_frames": len(motion_frames),
        "motion_pct": round(len(motion_frames) / max(len(motion_results), 1) * 100, 1),
        "llm_calls": llm_calls,
        "extract_sec": round(t_extract, 1),
        "motion_sec": round(t_motion, 1),
        "llm_sec": round(t_llm, 1),
        "total_sec": round(time.perf_counter() - t_start, 1),
    }

    return {
        "timeline": timeline,
        "alerts": alerts,
        "interventions": intervention_mgr.interventions,
        "stats": stats,
    }
