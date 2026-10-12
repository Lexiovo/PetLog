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

from ..auth import get_current_user, get_current_user_media
from ..config import settings
from ..db import get_db
from ..models import User, VlogRecord
from ..schemas import AnalyzeIn, AnalysisJobOut, BehaviorAnalysisOut, VlogGenerateOut, VlogRecordOut
from ..services import behavior_pipeline, bgm, cat_monitor, notify, video_editor
from ..services.ownership import get_owned_pet
from ..services.video_editor import vlog_dir as _vlog_dir  # 账号目录（与 seed 共用）
from ..services.video_editor import vlog_root as _vlog_root

logger = logging.getLogger("petlog.vlog")
router = APIRouter()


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


class VlogPatch(BaseModel):
    """往期回放改名/推送切换（可选字段）"""

    title: str | None = None
    pushed: bool | None = None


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
        raise HTTPException(
            status_code=500,
            detail="AI 行为分析未配置：请在后端环境变量设置 DEEPSEEK_API_KEY"
                    "（或单独配 MIMO_API_KEY；见 backend/.env.example，配好后重启服务）",
        )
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
        user_dir = _vlog_dir(str(user.id))  # 账号隔离：<root>/<user_id>/
        vlog_result = video_editor.generate_daily_vlog(
            segments, run.key_points or [], str(user_dir),
            add_bgm=add_bgm, output_name=output_name,
        )

        video_url = f"/api/vlog/video/{user.id}/{output_name}"
        total_sec = vlog_result["total_sec"]
        clips = vlog_result["clips"]
        bgm_mood = vlog_result.get("bgm_mood", "none")
        bgm_label = bgm.MOODS.get(bgm_mood, "")
        desc = _generate_desc(clips)
        if add_bgm and bgm_label:
            desc = f"{desc} 配乐：{bgm_label}"

        vlog_meta = {
            "title": f"今日精彩集锦 · {len(clips)} 个片段",
            "date": _date_label(run.day),
            "durationSec": total_sec,
            "desc": desc,
            "cover": "🎬",
            "clips": clips,
            "bgmMood": bgm_mood,
        }

        # 持久化往期回放记录（账号归属）
        record = VlogRecord(
            user_id=str(user.id),
            pet_id=pet_id,
            date=run.day or behavior_pipeline.behavior_store.today(),
            title=vlog_meta["title"],
            desc=vlog_meta["desc"],
            duration_sec=total_sec,
            clip_count=len(clips),
            clips=clips,
            video_name=output_name,
            created_at=behavior_pipeline.behavior_store.now_iso(),
        )
        db.add(record)
        db.commit()

        result = behavior_pipeline.build_analysis_result(run)
        logger.info(
            f"Vlog 生成完成: {user.id}/{output_name}, {total_sec:.0f}s, {len(clips)}片段, "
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


@router.get("/vlogs", response_model=list[VlogRecordOut])
def list_vlogs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """往期回放列表（按账号隔离，新的在前）。"""
    rows = (
        db.query(VlogRecord)
        .filter(VlogRecord.user_id == str(user.id))
        .order_by(VlogRecord.date.desc(), VlogRecord.created_at.desc())
        .all()
    )
    # 数据库可能留有旧 Pod 临时盘上的记录；文件不存在时不展示失效播放项。
    user_dir = _vlog_dir(str(user.id))
    available = [r for r in rows if r.video_name and (user_dir / r.video_name).is_file()]
    return [_record_out(r, is_featured=(i == 0)) for i, r in enumerate(available)]


@router.patch("/vlogs/{vlog_id}", response_model=VlogRecordOut)
def update_vlog(
    vlog_id: str,
    body: VlogPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """往期回放改名 / 推送开关（仅本人）"""
    rec = (
        db.query(VlogRecord)
        .filter(VlogRecord.id == vlog_id, VlogRecord.user_id == str(user.id))
        .first()
    )
    if rec is None:
        raise HTTPException(status_code=404, detail="记录不存在")
    if body.title is not None:
        rec.title = body.title.strip()[:120] or rec.title
    if body.pushed is not None:
        rec.pushed = body.pushed
    db.commit()
    return _record_out(rec)


@router.delete("/vlogs/{vlog_id}")
def delete_vlog(
    vlog_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """删除往期回放（仅本人；连带删除视频文件）"""
    rec = (
        db.query(VlogRecord)
        .filter(VlogRecord.id == vlog_id, VlogRecord.user_id == str(user.id))
        .first()
    )
    if rec is None:
        raise HTTPException(status_code=404, detail="记录不存在")
    if rec.video_name:
        f = _vlog_dir(str(user.id)) / rec.video_name
        if f.is_file():
            f.unlink()
    db.delete(rec)
    db.commit()
    return {"ok": True}


@router.get("/vlog/video/{user_id}/{filename}")
async def get_video(user_id: str, filename: str, user: User = Depends(get_current_user_media)):
    """服务生成的集锦视频文件（账号隔离：只能取自己的）。

    鉴权兼容两种通道：Bearer 头（原生播放器）/ ?token= 查询串（web <video> 带不了头）。
    """
    if str(user.id) != user_id:
        raise HTTPException(status_code=404, detail="视频不存在")  # 不泄露他人资源是否存在
    # resolve 后限定在该账号目录内：拦截 ".." 与任何穿越拼接
    user_dir = _vlog_dir(user_id)
    file_path = (user_dir / filename).resolve()
    if not file_path.is_file() or not file_path.is_relative_to(user_dir.resolve()):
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


def _date_label(date_str: str) -> str:
    """YYYY-MM-DD → 「10月9日」展示文案。"""
    try:
        y, m, d = date_str.split("-")
        return f"{int(m)}月{int(d)}日"
    except (ValueError, AttributeError):
        return date_str or ""


def _record_out(r: VlogRecord, is_featured: bool = False) -> VlogRecordOut:
    return VlogRecordOut(
        id=r.id,
        title=r.title,
        date=r.date,
        date_label=_date_label(r.date),
        duration_sec=r.duration_sec,
        desc=r.desc,
        cover=r.cover or "🎬",
        pushed=r.pushed,
        featured=is_featured or r.featured,
        video_url=f"/api/vlog/video/{r.user_id}/{r.video_name}",
        clip_count=r.clip_count,
        clips=r.clips or [],
    )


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
