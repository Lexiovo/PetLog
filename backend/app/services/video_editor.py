"""
视频剪辑服务 — 精彩片段提取与拼接
规则：单片段 5-10s，最多 5 段，总时长 30-60s
"""
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..config import settings

logger = logging.getLogger("petlog.video_editor")


def vlog_root() -> Path:
    """集锦产物根目录：VLOG_OUTPUT_DIR（容器 /app/data/vlogs，数据盘持久化）；
    未配置时优先使用已挂载的 /app/data，本地开发退回 backend/output/。"""
    if settings.VLOG_OUTPUT_DIR:
        root = Path(settings.VLOG_OUTPUT_DIR)
    elif Path("/app/data").is_mount():
        root = Path("/app/data/vlogs")
    else:
        root = Path(__file__).resolve().parent.parent.parent / "output"
    root.mkdir(parents=True, exist_ok=True)
    return root


def vlog_dir(user_id: str) -> Path:
    """按账号分目录（账号隔离）：<root>/<user_id>/"""
    d = vlog_root() / str(user_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _run_ffmpeg(args: list[str]) -> None:
    """执行 ffmpeg 命令，失败抛异常"""
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-500:]}")


def get_video_duration(video_path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video_path]
    ).decode().strip()
    return float(out)


def _heuristic_score(seg: dict, spike_inside: bool) -> int:
    """未打标段的启发式精彩度（只在 LLM 未标注时使用）。

    1=一般 2=精彩；按峰值运动能判（平均能会被少数活跃帧虚高），突发 +1；规则级不给 3。
    """
    peak = seg.get("peak_energy", seg.get("motion_energy", 0))
    score = 2 if peak >= 0.5 else 1
    if spike_inside and score < 2:
        score = 2
    # 段上已有规则分（如长静止=2）可抬高，但永远到不了 LLM 才能给的 3
    return max(score, min(2, seg.get("highlight_score", 0)))


def _anchor_time(seg: dict, key_points: list[dict]) -> float:
    """片段锚点：段内运动峰值关键点 → 突发点 → 时间轴直方图最高桶中心 → 段中点。"""
    seg_kps = [kp for kp in key_points if kp.get("segment_id") == seg["id"]]
    peaks = [kp for kp in seg_kps if kp.get("kind") == "motion_peak"]
    if peaks:
        return max(peaks, key=lambda kp: kp.get("motion_energy", 0))["t"]
    spikes = [kp for kp in seg_kps if kp.get("kind") == "motion_spike"]
    if spikes:
        return max(spikes, key=lambda kp: kp.get("motion_energy", 0))["t"]
    hist = seg.get("motion_hist") or []
    if hist and max(hist) > 0:
        best = hist.index(max(hist))
        start, end = seg.get("start_sec", 0), seg.get("end_sec", 0)
        return start + (end - start) * (best + 0.5) / len(hist)
    return (seg.get("start_sec", 0) + seg.get("end_sec", 0)) / 2


def select_highlight_clips(
    segments: list[dict],
    key_points: list[dict],
    video_duration: float,
    max_clips: int | None = None,
    clip_min_sec: int | None = None,
    clip_max_sec: int | None = None,
    total_target_sec: int | None = None,
) -> list[dict]:
    """
    按传统视觉关键点选取精彩片段（不再以 LLM 时间戳为中心）

    规则：
    1. 候选分：LLM highlight_score；未打标用启发式（运动能/突发），保留 ≥1 过滤
    2. 窗口：以关键点（运动峰值/突发/直方图最高桶）为锚点定 5-10s 片段
    3. 最多 max_clips 段，间隔 1s 不重叠
    4. 总时长 30-60s：凑满 30s 下限，且不超过 60s 上限

    返回: [{"start": float, "end": float, "score": int, "behavior": str, "description": str}, ...]
    """
    max_clips = max_clips or settings.VLOG_MAX_CLIPS
    clip_min = clip_min_sec or settings.VLOG_CLIP_MIN_SEC
    clip_max = clip_max_sec or settings.VLOG_CLIP_MAX_SEC
    total_min = settings.VLOG_TOTAL_MIN_SEC
    total_max = settings.VLOG_TOTAL_MAX_SEC
    total_target = total_target_sec or total_min  # 默认取下限30s

    spike_seg_ids = {
        kp.get("segment_id")
        for kp in key_points
        if kp.get("kind") == "motion_spike" and kp.get("segment_id")
    }

    # 候选：每个关键点一个片段锚点（一段多峰 → 多片，按关键点提取）；无关键点的段退回直方图/段中点
    candidates = []
    for seg in segments:
        if seg.get("label_source") == "llm":
            score = seg.get("highlight_score", 0)
        else:
            score = _heuristic_score(seg, seg["id"] in spike_seg_ids)
        seg_kps = [
            kp for kp in key_points
            if kp.get("segment_id") == seg["id"] and kp.get("kind") in ("motion_peak", "motion_spike")
        ]
        if seg_kps:
            # 每个关键点独立候选；同点去重（5s 内合并）
            seg_kps.sort(key=lambda kp: -kp.get("motion_energy", 0))
            anchors: list[float] = []
            for kp in seg_kps:
                if all(abs(kp["t"] - a) > 5 for a in anchors):
                    anchors.append(kp["t"])
            for t in anchors:
                candidates.append((seg, score, t))
        elif score >= 1:
            candidates.append((seg, score, _anchor_time(seg, key_points)))
    if not candidates:
        return []

    # 两轮选片：① score≥1（LLM 已知分优先于启发式估计）；② 不足 30s 时用其余关键点补足。
    # 贪心动态度量（每选一个重算）：分数 → 行为多样性（同类≤2，排后）→ 时段分散 → 高能优先。
    # 用户反馈：动作明显/代表性的片段被 3 个相似早晨片段挤掉——多样性+时段分散是解法。
    scored = [c for c in candidates if c[1] >= 1]
    unscored = [c for c in candidates if c[1] < 1]

    selected: list[dict] = []
    total_duration = 0.0

    def _try_place(seg: dict, score: float, anchor: float, fill: bool) -> bool:
        """把一个候选放成片段；约束不过则返回 False。"""
        nonlocal total_duration
        v_base = seg.get("video_base_sec", 0.0)
        v_dur = seg.get("video_duration_sec") or video_duration
        v_start, v_end = v_base, v_base + v_dur

        # 片段时长：score 越高取越长，5-10s；补位片取最长档；不超过源片段长度
        clip_dur = clip_max if fill else round(clip_min + (clip_max - clip_min) * min(score / 3.0, 1.0))
        clip_dur = max(1, min(clip_dur, v_dur))

        # 关键点锚点居中；外扩 CLIP_PAD_SEC 避开段落无聊边缘，锚点夹回段内
        seg_start = seg.get("start_sec", anchor - clip_dur)
        seg_end = seg.get("end_sec", anchor + clip_dur)
        lo = max(seg_start + settings.CLIP_PAD_SEC, v_start)
        hi = min(seg_end - settings.CLIP_PAD_SEC, v_end - clip_dur)
        if hi > lo:
            anchor = min(max(anchor, lo), hi)

        start = max(v_start, anchor - clip_dur / 2)
        end = min(v_end, start + clip_dur)
        start = max(v_start, end - clip_dur)  # 边界修正

        # 总时长上限 60s（旧版只凑下限从未截断上限）
        if total_duration + (end - start) > total_max and total_duration >= total_min:
            return False

        # 与已选片段重叠（绝对时间天然区分跨源；1s 间隔）
        for sel in selected:
            if start < sel["end"] + 1 and end > sel["start"] - 1:
                return False

        selected.append({
            "start": round(start, 1),
            "end": round(end, 1),
            "score": score,
            "behavior": seg.get("behavior", ""),
            "description": seg.get("description", ""),
            "video_path": seg.get("video_path", ""),
            "video_base_sec": v_base,
        })
        total_duration += end - start
        return True

    def _pick(cands: list, fill: bool = False) -> None:
        nonlocal total_duration
        remaining = list(cands)
        while remaining and len(selected) < max_clips and total_duration < total_target:
            def rank(c):
                seg, score, anchor = c
                behavior = seg.get("behavior", "")
                n_behavior = sum(1 for s in selected if s["behavior"] == behavior)
                n_hour = sum(1 for s in selected if int(s["start"] // 3600) == int(anchor // 3600))
                return (
                    seg.get("label_source") != "llm",  # LLM 已知分优先
                    -score,
                    n_behavior >= 2,                   # 同类行为已满 2 个 → 排后（保证多样性）
                    n_behavior,
                    n_hour,                            # 同小时已有 → 排后（一天时段分散）
                    -seg.get("peak_energy", 0),        # 同分高能（画面更活跃）优先
                    anchor,                            # 最后按时间
                )

            remaining.sort(key=rank)
            placed = False
            for i, (seg, score, anchor) in enumerate(remaining):
                if _try_place(seg, score, anchor, fill):
                    remaining.pop(i)
                    placed = True
                    break
            if not placed:
                return  # 剩余候选都放不进（重叠/超限）

    _pick(scored)
    if total_duration < total_min:
        _pick(unscored, fill=True)

    # 按时间顺序排列
    selected.sort(key=lambda x: x["start"])
    return selected


def _has_audio(path: str) -> bool:
    """源是否带音轨（无声轨时切片要补静音轨，否则拼接/混音会丢声音）。"""
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0", path]
        ).decode().strip()
        return bool(out)
    except Exception:
        return False


def clip_and_concat(
    clips: list[dict],
    output_path: str,
    fallback_video: str | None = None,
    add_bgm: bool = True,
    bgm_mood: str = "warm",
    width: int = 1280,
    height: int = 720,
) -> str:
    """
    提取精彩片段并拼接成集锦视频（多源：每片段从各自源视频切）

    媒体归一化（卡顿根治）：源多为 HEVC 可变帧率（45/15/29.97/10.x 混杂），
    切片统一 → 1280x720 / 30fps CFR / yuv420p / 44.1kHz 立体声，拼接才不卡顿、
    各端解码器才认（yuvj420p 色域在部分播放器上发灰/发涩）。

    BGM：bgm.render_bgm 合成原创旋律（风格由 bgm_mood 定），混音用
    amix normalize=0 —— 旧版两层 amix 默认归一化把音量压到 -30dB（听感=没 BGM）。
    """
    if not clips:
        raise ValueError("没有可剪辑的片段")

    tmp_dir = tempfile.mkdtemp(prefix="petlog_clips_")
    clip_files = []

    try:
        # 逐段剪辑（归一化）
        for i, clip in enumerate(clips):
            src = clip.get("video_path") or fallback_video
            if not src:
                raise ValueError(f"片段 {clip} 缺少源视频")
            base = clip.get("video_base_sec", 0.0)
            clip_path = os.path.join(tmp_dir, f"clip_{i:03d}.mp4")
            ss = max(0.0, clip["start"] - base)  # 视频内相对时间
            dur = clip["end"] - clip["start"]

            has_audio = _has_audio(src)
            cmd = ["ffmpeg", "-y", "-ss", f"{ss:.2f}", "-i", src]
            if not has_audio:
                # 无声轨 → 注入静音轨，保证后续拼接/混音链路统一
                cmd += ["-f", "lavfi", "-i", "anullsrc=cl=stereo:r=44100"]
            cmd += [
                "-t", f"{dur:.2f}",
                "-map", "0:v", "-map", "0:a" if has_audio else "1:a",
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase:out_range=tv,"
                       f"crop={width}:{height},fps=30,format=yuv420p",
                "-r", "30",
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-color_range", "tv",
                "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k",
                clip_path,
            ]
            _run_ffmpeg(cmd)
            clip_files.append(clip_path)
            logger.info(f"剪辑{i+1}: {os.path.basename(src)} @{ss:.1f}s +{dur:.1f}s → {os.path.getsize(clip_path)/1024:.0f}KB")

        # 拼接（各片参数已归一，直接 concat）
        concat_list = os.path.join(tmp_dir, "concat.txt")
        with open(concat_list, "w") as f:
            for cf in clip_files:
                f.write(f"file '{cf}'\n")

        concat_args = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-color_range", "tv",
            "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k",
        ]

        if not add_bgm:
            _run_ffmpeg(concat_args + ["-movflags", "+faststart", output_path])
        else:
            no_bgm_path = os.path.join(tmp_dir, "no_bgm.mp4")
            _run_ffmpeg(concat_args + [no_bgm_path])

            hl_duration = get_video_duration(no_bgm_path)
            from . import bgm as bgm_mod

            bgm_path = bgm_mod.render_bgm(bgm_mood, hl_duration, os.path.join(tmp_dir, "bgm.wav"))

            # normalize=0：不做响度归一（旧版被归一化压到 -30dB = 听不见）
            _run_ffmpeg([
                "ffmpeg", "-y",
                "-i", no_bgm_path, "-i", bgm_path,
                "-filter_complex",
                "[0:a]volume=0.35[a0];[1:a]volume=0.65[a1];"
                "[a0][a1]amix=inputs=2:duration=first:normalize=0[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart",
                "-shortest",
                output_path,
            ])
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    file_size = os.path.getsize(output_path)
    logger.info(f"集锦完成: {output_path} ({file_size/1024:.0f}KB, bgm={'on:'+bgm_mood if add_bgm else 'off'})")
    return output_path


def generate_daily_vlog(
    segments: list[dict],
    key_points: list[dict],
    output_dir: str = "output",
    fallback_video: str | None = None,
    add_bgm: bool = True,
    output_name: str | None = None,
    bgm_mood: str | None = None,
    use_llm: bool = True,
) -> dict:
    """
    生成每日 Vlog 集锦（只读分析快照的段落/关键点；BGM 选曲为 1 次轻量文本调用）

    Args:
        segments: analysis_runs.segments 快照（带 video_path/video_base_sec，多源切片）
        key_points: analysis_runs.key_points 快照
        output_dir: 输出目录
        fallback_video: 段落未带源视频时的单源视频（legacy）
        add_bgm: 是否加 BGM（原创旋律，风格按猫咪状态选）
        output_name: 输出文件名（不指定则自动生成唯一名）
        bgm_mood: 指定 BGM 风格；None=按当日行为选（模型优先、规则兜底）
        use_llm: 选曲是否调用 LLM（测试可关）

    Returns:
        {"clips", "output_path", "total_sec", "clip_count", "bgm_mood"}
    """
    os.makedirs(output_dir, exist_ok=True)

    # 兜底时长：单源旧快照用整支视频；多源段落自带 video_duration_sec
    video_duration = 0.0
    for seg in segments:
        video_duration = max(
            video_duration,
            seg.get("end_sec", 0) - seg.get("video_base_sec", 0) + seg.get("video_duration_sec", 0),
        )
    if not video_duration and fallback_video:
        video_duration = get_video_duration(fallback_video)

    # 按视觉关键点选取精彩片段
    clips = select_highlight_clips(segments, key_points, video_duration)
    if not clips:
        if fallback_video:
            clips = [{"start": 0, "end": min(30, video_duration), "score": 1,
                      "behavior": "daily", "description": "日常片段",
                      "video_path": fallback_video, "video_base_sec": 0.0}]
        else:
            raise ValueError("没有可剪辑的片段，且无兜底源视频")

    # 输出文件名（唯一）
    if not output_name:
        import uuid
        output_name = f"vlog_{uuid.uuid4().hex[:8]}.mp4"
    output_path = os.path.join(output_dir, output_name)

    # BGM 选曲：按猫咪状态（模型优先、规则兜底）
    mood = bgm_mood
    if add_bgm and mood is None:
        from . import bgm as bgm_mod

        mood = bgm_mod.pick_mood(segments, use_llm=use_llm)

    # 剪辑拼接
    clip_and_concat(
        clips, output_path, fallback_video=fallback_video,
        add_bgm=add_bgm, bgm_mood=mood or "warm",
    )

    total_sec = sum(c["end"] - c["start"] for c in clips)
    return {
        "clips": clips,
        "output_path": output_path,
        "total_sec": round(total_sec, 1),
        "clip_count": len(clips),
        "bgm_mood": mood or "none",
    }
