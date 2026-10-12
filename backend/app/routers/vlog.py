"""
Vlog API — 行为分析（长视频批处理）+ 关键点集锦生成

架构：POST /analyze 起后台任务（analysis_runs 状态行），GET /analysis 轮询取结果；
POST /generate 只读分析快照剪辑（不重跑 LLM，也不限次数——成本由 LLM 全局日预算硬顶）。
"""
import logging
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import settings
from ..db import get_db
from ..models import User
from ..schemas import AnalyzeIn, AnalysisJobOut, BehaviorAnalysisOut, VlogGenerateOut
from ..services import behavior_pipeline, cat_monitor, notify, video_editor
from ..services.ownership import get_owned_pet

logger = logging.getLogger("petlog.vlog")
router = APIRouter()

# 生成的视频存放目录（容器部署时挂载持久化卷 /app/output）
OUTPUT_DIR = Path(__file__).resolve().parent.parent.parent / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _get_source_videos() -> list[dict]:
    """一天素材源：目录下按文件名 HH_MM.mp4 命名的短视频（18_34 = 18:34 发生）。

    解析顺序：TEST_VIDEO_DIR → 内置 videos/day/ →（legacy）TEST_VIDEO_PATH 单文件。
    返回 [{"path", "start_sec", "clip_mode"}]，按墙钟排序；目录素材为离散片段模式。
    """
    candidates: list[Path] = []
    clip_mode = True  # 目录素材 = 离散片段；legacy 单文件 = 连续录像

    def _collect(d: Path) -> list[Path]:
        if not d.is_dir():
            return []
        return sorted(
            f for f in d.iterdir()
            if f.suffix.lower() in (".mp4", ".mov", ".m4v", ".avi", ".mkv")
        )

    if settings.TEST_VIDEO_DIR:
        d = Path(settings.TEST_VIDEO_DIR)
        candidates = _collect(d)
        if not candidates:
            raise HTTPException(status_code=503, detail=f"配置的视频目录为空或不存在: {d}")
    else:
        bundled = Path(__file__).resolve().parent.parent.parent / "videos" / "day"
        candidates = _collect(bundled)

    if not candidates and settings.TEST_VIDEO_PATH:
        # legacy 单文件模式（旧测试视频）
        p = Path(settings.TEST_VIDEO_PATH)
        if not p.exists():
            raise HTTPException(status_code=503, detail=f"配置的测试视频不存在: {p}")
        candidates = [p]
        clip_mode = False

    if not candidates:
        raise HTTPException(status_code=503, detail="未找到一天素材（videos/day/ 或 TEST_VIDEO_DIR）")

    return behavior_pipeline.discover_sources([str(p) for p in candidates], clip_mode=clip_mode)


class InterventionInstruction(BaseModel):
    action: str
    behavior: str
    sound: str
    duration_sec: float
    triggered_at: float


# ─── API 路由 ─────────────────────────────────────────────────────────────
# 同步 def：分析/剪辑是 CPU+子进程阻塞调用，交给 FastAPI 线程池执行。
# 若写成 async def 会卡住事件循环，容器健康检查 /api/health 超时 → 生成中途被重启
@router.post("/vlog/analyze", response_model=AnalysisJobOut)
def analyze_video(
    background: BackgroundTasks,
    wait: bool = Query(default=False, description="true=同步等结果（测试/短视频）；默认后台任务"),
    body: AnalyzeIn = Body(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    启动行为分析（长视频批处理：视觉快层扫描 + LLM ≤100 次/天打标）

    默认后台任务立即返回任务状态（前端轮询 GET /vlog/analysis）；wait=true 同步返回完整分析。
    同 (pet, day) 单飞：已有存活任务则复用，僵尸任务（超时未更新）标失败后重启。
    """
    if not settings.MIMO_API_KEY:
        raise HTTPException(status_code=500, detail="MIMO_API_KEY 未配置")
    pet_id = body.pet_id if body else None
    if not pet_id:
        raise HTTPException(status_code=400, detail="缺少 petId")
    get_owned_pet(db, user, pet_id)  # 归属校验，无权/不存在统一 404

    sources = _get_source_videos()
    day = behavior_pipeline.behavior_store.today()

    run = behavior_pipeline.get_run(db, pet_id, day)
    if run is not None and run.status == "running":
        if not behavior_pipeline.is_stale(run):
            return AnalysisJobOut(
                job_id=run.id, status="running", pet_id=pet_id, day=day, error=""
            )
        behavior_pipeline.behavior_store.fail_run(db, run, "任务超时（进程可能重启）")
        db.commit()

    if wait:
        # 同步路径：测试/短视频用
        result = behavior_pipeline.run_analysis(db, pet_id, sources, day)
        run = behavior_pipeline.get_run(db, pet_id, day)
        return AnalysisJobOut(
            job_id=run.id if run else "",
            status="done",
            pet_id=pet_id,
            day=day,
            analysis=BehaviorAnalysisOut(**result),
        )

    # 后台任务：先置 running 状态行再返回；run_job 自开 session（请求 session 不跨线程复用）
    run = behavior_pipeline.behavior_store.upsert_run(
        db, pet_id, day, sources[0]["path"],
        status="running",
        video_start_hhmm=behavior_pipeline.behavior_store.sec_to_hhmm(sources[0]["start_sec"]),
    )
    db.commit()
    background.add_task(behavior_pipeline.run_job, pet_id, sources, day)
    return AnalysisJobOut(job_id=run.id, status="running", pet_id=pet_id, day=day, error="")


@router.get("/vlog/analysis", response_model=AnalysisJobOut)
def get_analysis(
    petId: str = Query(default=""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """轮询分析任务状态；done 时带完整分析结果（timeline/alerts/stats）。"""
    if not petId:
        raise HTTPException(status_code=400, detail="缺少 petId")
    get_owned_pet(db, user, petId)

    run = behavior_pipeline.get_run(db, petId)
    if run is None:
        return AnalysisJobOut(
            job_id="", status="pending", pet_id=petId,
            day=behavior_pipeline.behavior_store.today(), error="",
        )
    if run.status == "running" and behavior_pipeline.is_stale(run):
        behavior_pipeline.behavior_store.fail_run(db, run, "任务超时（进程可能重启）")
        db.commit()
    analysis = None
    if run.status == "done":
        analysis = BehaviorAnalysisOut(**behavior_pipeline.build_analysis_result(run))
    return AnalysisJobOut(
        job_id=run.id,
        status=run.status,
        pet_id=petId,
        day=run.day,
        error=run.error or "",
        analysis=analysis,
    )


@router.post("/vlog/generate", response_model=VlogGenerateOut)
def generate_vlog(
    add_bgm: bool = True,
    body: AnalyzeIn = Body(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    生成每日 Vlog 集锦 — 只读分析快照（不重跑 LLM，不限生成次数）

    流程：读 analysis_runs 段落/关键点 → 关键点选片(5-10s×最多5段, 总30-60s) → ffmpeg 剪辑拼接
    未分析 / 分析未完成 → 409（前端 toast 提示先做 AI 分析）
    """
    pet_id = body.pet_id if body else None
    if not pet_id:
        raise HTTPException(status_code=400, detail="缺少 petId")
    get_owned_pet(db, user, pet_id)

    run = behavior_pipeline.get_run(db, pet_id)
    if run is None or run.status != "done":
        raise HTTPException(status_code=409, detail="请先进行 AI 行为分析")

    # 快照里的源视频路径可能随部署环境变化（本地/容器）：文件不在时按文件名回查素材目录
    segments = run.segments or []
    for seg in segments:
        p = Path(seg.get("video_path", ""))
        if not p.is_file():
            name = p.name
            for source in _get_source_videos():
                if Path(source["path"]).name == name:
                    seg["video_path"] = source["path"]
                    break

    try:
        t0 = time.time()
        output_name = f"vlog_{uuid.uuid4().hex[:8]}.mp4"
        vlog_result = video_editor.generate_daily_vlog(
            segments, run.key_points or [], str(OUTPUT_DIR),
            add_bgm=add_bgm, output_name=output_name,
        )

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

        result = behavior_pipeline.build_analysis_result(run)
        logger.info(
            f"Vlog 生成完成: {output_name}, {total_sec:.0f}s, {len(clips)}片段, "
            f"耗时{time.time() - t0:.0f}s"
        )
        # 生成完成自动推送（App 内消息 + 条件外发飞书；受开关/webhook/免打扰统一门禁）
        notify.send_push_sync(
            db, user,
            title="🎬 今日 Vlog 已生成",
            desc=(f"「{vlog_meta['title']}」精彩集锦 · {len(clips)} 个片段 · "
                  f"{int(total_sec)}s，快打开 PetLog 看看吧～"),
            tone="brand", icon="film",
        )
        return VlogGenerateOut(
            clips=clips,
            video_url=video_url,
            total_sec=total_sec,
            clip_count=len(clips),
            timeline=result["timeline"],
            alerts=result["alerts"],
            interventions=result["interventions"],
            vlog=vlog_meta,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Vlog 生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/vlog/video/{filename}")
async def get_video(filename: str):
    """服务生成的集锦视频文件"""
    # resolve 后限定在 OUTPUT_DIR 内：拦截 ".." 与任何穿越拼接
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
        "walking": "散步", "grooming": "梳理", "exploring": "探索",
        "other_abnormal": "小意外",
    }
    text = "、".join(behavior_map.get(b, b) for b in behaviors)
    total = sum(c["end"] - c["start"] for c in clips)
    return f"精彩片段 {len(clips)} 个，共 {total:.0f}s，包含{text}~"
