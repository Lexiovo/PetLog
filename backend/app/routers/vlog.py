"""
Vlog API — 猫咪行为分析 + 精彩片段生成 + 远程干预
"""
import logging
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel

from ..config import settings
from ..services import cat_monitor, video_editor

logger = logging.getLogger("petlog.vlog")
router = APIRouter()


# ─── 请求/响应模型 ─────────────────────────────────────────────────────────
class AnalyzeResponse(BaseModel):
    timeline: list[dict]
    alerts: list[dict]
    interventions: list[dict]
    stats: dict


class VlogGenerateResponse(BaseModel):
    clips: list[dict]
    output_path: str
    total_sec: float
    clip_count: int
    timeline: list[dict]
    alerts: list[dict]
    interventions: list[dict]


class InterventionInstruction(BaseModel):
    action: str
    behavior: str
    sound: str
    duration_sec: float
    triggered_at: float


# ─── API 路由 ─────────────────────────────────────────────────────────────
@router.post("/vlog/analyze", response_model=AnalyzeResponse)
async def analyze_video(file: UploadFile = File(...)):
    """
    上传视频，执行行为分析

    返回行为时间线、告警列表、干预指令
    """
    if not settings.MIMO_API_KEY:
        raise HTTPException(status_code=500, detail="MIMO_API_KEY 未配置")

    # 保存上传文件
    suffix = Path(file.filename or "video.mp4").suffix or ".mp4"
    tmp_path = os.path.join(tempfile.gettempdir(), f"petlog_upload_{os.getpid()}{suffix}")
    try:
        content = await file.read()
        with open(tmp_path, "wb") as f:
            f.write(content)

        result = cat_monitor.analyze_video(tmp_path)
        return AnalyzeResponse(**result)
    except Exception as e:
        logger.exception(f"分析失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@router.post("/vlog/generate", response_model=VlogGenerateResponse)
async def generate_vlog(file: UploadFile = File(...), add_bgm: bool = True):
    """
    上传视频，生成每日 Vlog 集锦

    流程：行为分析 → 精彩片段筛选(5-10s×最多5段) → 剪辑拼接(30-60s) → 配乐
    """
    if not settings.MIMO_API_KEY:
        raise HTTPException(status_code=500, detail="MIMO_API_KEY 未配置")

    suffix = Path(file.filename or "video.mp4").suffix or ".mp4"
    tmp_path = os.path.join(tempfile.gettempdir(), f"petlog_upload_{os.getpid()}{suffix}")
    output_dir = os.path.join(tempfile.gettempdir(), "petlog_vlog")

    try:
        content = await file.read()
        with open(tmp_path, "wb") as f:
            f.write(content)

        # 行为分析
        analysis = cat_monitor.analyze_video(tmp_path)

        # 生成 Vlog
        vlog = video_editor.generate_daily_vlog(
            tmp_path, analysis["timeline"], output_dir, add_bgm=add_bgm
        )

        return VlogGenerateResponse(
            clips=vlog["clips"],
            output_path=vlog["output_path"],
            total_sec=vlog["total_sec"],
            clip_count=vlog["clip_count"],
            timeline=analysis["timeline"],
            alerts=analysis["alerts"],
            interventions=analysis["interventions"],
        )
    except Exception as e:
        logger.exception(f"Vlog 生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@router.get("/vlog/intervention/{behavior}")
async def get_intervention_config(behavior: str):
    """查询指定行为的干预策略配置"""
    config = cat_monitor.INTERVENTION_MAP.get(behavior)
    if not config:
        raise HTTPException(status_code=404, detail=f"行为 {behavior} 无干预策略")
    return {"behavior": behavior, **config}


@router.post("/vlog/intervention/play")
async def trigger_intervention(instruction: InterventionInstruction):
    """
    手动触发远程干预（APP 端调用）

    实际播放由 APP/音箱执行，此处仅记录和转发指令
    """
    logger.info(f"干预指令: {instruction.model_dump()}")
    # TODO: 对接 APP 推送 / MQTT / 飞书机器人
    return {
        "status": "dispatched",
        "instruction": instruction.model_dump(),
        "note": "干预指令已发送，等待 APP 端执行",
    }
