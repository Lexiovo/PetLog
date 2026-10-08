"""
Vlog API — 猫咪行为分析 + 精彩片段生成 + 远程干预
生产环境：摄像头视频流 → 分析 → 剪辑集锦
Demo 环境：本地测试视频
"""
import logging
import os
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import settings
from ..db import get_db
from ..models import User
from ..services import cat_monitor, video_editor

logger = logging.getLogger("petlog.vlog")
router = APIRouter()

# 生成的视频存放目录（容器部署时挂载持久化卷 /app/output）
# 固定取代码根目录下的 output/，与 docker-compose 的 api-output 卷对齐；
# 不跟随 TEST_VIDEO_PATH 走，否则视频放 /app/videos 时输出会落到卷外
OUTPUT_DIR = Path(__file__).resolve().parent.parent.parent / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _get_test_video() -> Path:
    """获取测试视频路径（配置优先；后续接摄像头视频流时在此替换来源）"""
    if settings.TEST_VIDEO_PATH:
        p = Path(settings.TEST_VIDEO_PATH)
        if p.exists():
            return p
        raise HTTPException(status_code=503, detail=f"配置的测试视频不存在: {p}")
    # 镜像内置测试视频：backend/videos/test2.mp4（容器内为 /app/videos/test2.mp4）
    bundled = Path(__file__).resolve().parent.parent.parent / "videos" / "test2.mp4"
    if bundled.exists():
        return bundled
    # 兼容本地开发：向上查找 videos/test2.mp4（例如仓库外的测试视频目录）
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "videos" / "test2.mp4"
        if candidate.exists():
            return candidate
    raise HTTPException(status_code=503, detail="测试视频未配置，且默认路径不存在")


# ─── 请求/响应模型 ─────────────────────────────────────────────────────────
class AnalyzeResponse(BaseModel):
    timeline: list[dict]
    alerts: list[dict]
    interventions: list[dict]
    stats: dict


class VlogGenerateResponse(BaseModel):
    clips: list[dict]
    video_url: str
    total_sec: float
    clip_count: int
    timeline: list[dict]
    alerts: list[dict]
    interventions: list[dict]
    vlog: dict


class InterventionInstruction(BaseModel):
    action: str
    behavior: str
    sound: str
    duration_sec: float
    triggered_at: float


# ─── API 路由 ─────────────────────────────────────────────────────────────
# 同步 def：分析/剪辑是 CPU+子进程阻塞调用，交给 FastAPI 线程池执行。
# 若写成 async def 会卡住事件循环，容器健康检查 /api/health 超时 → 生成中途被重启
@router.post("/vlog/analyze", response_model=AnalyzeResponse)
def analyze_video(
    user: User = Depends(get_current_user),
):
    """
    分析视频行为（测试视频/摄像头视频）

    返回行为时间线、告警列表、干预指令
    """
    if not settings.MIMO_API_KEY:
        raise HTTPException(status_code=500, detail="MIMO_API_KEY 未配置")

    test_video = _get_test_video()

    try:
        logger.info(f"开始分析: {test_video}")
        result = cat_monitor.analyze_video(str(test_video))
        logger.info(f"分析完成: {len(result['timeline'])}个分析点, {len(result['alerts'])}个告警")
        return AnalyzeResponse(**result)
    except Exception as e:
        logger.exception(f"分析失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/vlog/generate", response_model=VlogGenerateResponse)
def generate_vlog(
    add_bgm: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    生成每日 Vlog 集锦（每次调用重新分析 + 剪辑）

    流程：行为分析 → 精彩片段筛选(5-10s×最多5段) → ffmpeg 剪辑拼接 → 配乐
    返回片段元数据 + 生成的视频 URL
    配额：每人每天限 QUOTA_VLOG_PER_DAY 次
    """
    if not settings.MIMO_API_KEY:
        raise HTTPException(status_code=500, detail="MIMO_API_KEY 未配置")

    # 配额检查
    from ..services.quota import ensure_available, record_usage, quota_of
    _, is_test = quota_of(user)
    ensure_available(db, str(user.id), "vlog", is_test)

    test_video = _get_test_video()

    try:
        t0 = time.time()
        logger.info(f"开始生成 Vlog: {test_video}")

        # Step1: 行为分析（LLM 识别行为 + 精彩度评分）
        analysis = cat_monitor.analyze_video(str(test_video))
        logger.info(f"分析完成: {len(analysis['timeline'])}个分析点")

        # Step2: 生成集锦视频（ffmpeg 剪辑 + 拼接 + 配乐）
        output_name = f"vlog_{uuid.uuid4().hex[:8]}.mp4"

        vlog_result = video_editor.generate_daily_vlog(
            str(test_video), analysis["timeline"], str(OUTPUT_DIR), add_bgm=add_bgm
        )
        # 重命名为唯一文件名
        final_path = OUTPUT_DIR / output_name
        os.rename(vlog_result["output_path"], str(final_path))

        # Step3: 构造响应
        video_url = f"/api/vlog/video/{output_name}"
        total_sec = vlog_result["total_sec"]
        clips = vlog_result["clips"]

        vlog_meta = {
            "title": f"今日精彩集锦 · {len(clips)} 个片段",
            "date": f"{time.localtime().tm_mon}月{time.localtime().tm_mday}日",
            "durationSec": total_sec,
            "desc": _generate_desc(clips),
            "cover": "🎬",
            "clips": clips,
        }

        elapsed = time.time() - t0
        logger.info(f"Vlog 生成完成: {output_name}, {total_sec:.0f}s, {len(clips)}片段, 耗时{elapsed:.0f}s")

        # 生成成功才扣配额
        record_usage(db, str(user.id), "vlog")
        db.commit()

        return VlogGenerateResponse(
            clips=clips,
            video_url=video_url,
            total_sec=total_sec,
            clip_count=len(clips),
            timeline=analysis["timeline"],
            alerts=analysis["alerts"],
            interventions=analysis["interventions"],
            vlog=vlog_meta,
        )
    except Exception as e:
        logger.exception(f"Vlog 生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/vlog/video/{filename}")
async def get_video(filename: str):
    """服务生成的集锦视频文件"""
    # resolve 后限定在 OUTPUT_DIR 内：拦截 ".."（→ 目录，exists 为真会 500）与任何穿越拼接
    file_path = (OUTPUT_DIR / filename).resolve()
    if not file_path.is_file() or not file_path.is_relative_to(OUTPUT_DIR.resolve()):
        raise HTTPException(status_code=404, detail="视频不存在")
    return FileResponse(str(file_path), media_type="video/mp4")


@router.get("/vlog/intervention/{behavior}")
async def get_intervention_config(behavior: str):
    """查询指定行为的干预策略配置"""
    config = cat_monitor.INTERVENTION_MAP.get(behavior)
    if not config:
        raise HTTPException(status_code=404, detail=f"行为 {behavior} 无干预策略")
    return {"behavior": behavior, **config}


@router.post("/vlog/intervention/play")
async def trigger_intervention(instruction: InterventionInstruction):
    """手动触发远程干预（APP 端调用）"""
    logger.info(f"干预指令: {instruction.model_dump()}")
    return {
        "status": "dispatched",
        "instruction": instruction.model_dump(),
        "note": "干预指令已发送，等待 APP 端执行",
    }


def _generate_desc(clips: list[dict]) -> str:
    """根据片段生成每日描述"""
    if not clips:
        return "今天平静度过~"
    behaviors = list({c.get("behavior", "") for c in clips if c.get("behavior")})
    behavior_map = {
        "playing": "玩耍", "eating": "进食", "resting": "休息",
        "walking": "散步", "grooming": "梳毛", "exploring": "探索",
        "other_abnormal": "小意外",
    }
    text = "、".join(behavior_map.get(b, b) for b in behaviors)
    total = sum(c["end"] - c["start"] for c in clips)
    return f"精彩片段 {len(clips)} 个，共 {total:.0f}s，包含{text}~"
