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
    """未打标段的启发式精彩度：运动能越高越精彩；含突发 +1；规则级不给 3（3=LLM 确认异常）。"""
    energy = min(1.0, seg.get("motion_energy", 0) * 3)  # 0.33 运动能即满档
    score = min(2, 1 + round(2 * energy))
    if spike_inside and score < 2:
        score = 2
    return max(score, seg.get("highlight_score", 0) if seg.get("highlight_score", 0) < 3 else 2)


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

    # 两轮选片：① score≥1 按分排序；② 不足 30s 时用其余关键点补足（分数只定优先级，关键点才是提取依据）
    scored = sorted((c for c in candidates if c[1] >= 1), key=lambda x: (-x[1], x[2]))
    unscored = sorted(
        (c for c in candidates if c[1] < 1),
        key=lambda x: (-x[0].get("peak_energy", 0), x[2]),
    )

    selected: list[dict] = []
    total_duration = 0.0

    def _pick(cands: list, fill: bool = False) -> None:
        nonlocal total_duration
        for seg, score, anchor in cands:
            if len(selected) >= max_clips:
                return
            if total_duration >= total_target:
                return

            # 片段时长：score 越高取越长，5-10s；补位片取最长档以凑满 30s 下限
            if fill:
                clip_dur = clip_max
            else:
                clip_dur = round(clip_min + (clip_max - clip_min) * min(score / 3.0, 1.0))

            # 关键点锚点居中；外扩 CLIP_PAD_SEC 避开段落无聊边缘，锚点夹回段内
            seg_start = seg.get("start_sec", anchor - clip_dur)
            seg_end = seg.get("end_sec", anchor + clip_dur)
            lo = seg_start + settings.CLIP_PAD_SEC
            hi = seg_end - settings.CLIP_PAD_SEC
            if hi > lo:
                anchor = min(max(anchor, lo), hi)

            start = max(0, anchor - clip_dur / 2)
            end = min(video_duration, start + clip_dur)
            start = max(0, end - clip_dur)  # 边界修正

            # 总时长上限 60s（旧版只凑下限从未截断上限）
            if total_duration + (end - start) > total_max and total_duration >= total_min:
                continue

            # 检查与已选片段是否重叠
            overlap = False
            for sel in selected:
                if start < sel["end"] + 1 and end > sel["start"] - 1:  # 间隔1s
                    overlap = True
                    break
            if overlap:
                continue

            selected.append({
                "start": round(start, 1),
                "end": round(end, 1),
                "score": score,
                "behavior": seg.get("behavior", ""),
                "description": seg.get("description", ""),
            })
            total_duration += end - start

    _pick(scored)
    if total_duration < total_min:
        _pick(unscored, fill=True)

    # 按时间顺序排列
    selected.sort(key=lambda x: x["start"])
    return selected


def clip_and_concat(
    video_path: str,
    clips: list[dict],
    output_path: str,
    add_bgm: bool = True,
    width: int = 1280,
) -> str:
    """
    提取精彩片段并拼接成集锦视频

    Args:
        video_path: 源视频路径
        clips: 片段列表 [{"start": float, "end": float}, ...]
        output_path: 输出路径
        add_bgm: 是否添加背景音乐
        width: 输出宽度（高度自适应）

    Returns:
        输出文件路径
    """
    if not clips:
        raise ValueError("没有可剪辑的片段")

    tmp_dir = tempfile.mkdtemp(prefix="petlog_clips_")
    clip_files = []

    try:
        # 逐段剪辑
        for i, clip in enumerate(clips):
            clip_path = os.path.join(tmp_dir, f"clip_{i:03d}.mp4")
            dur = clip["end"] - clip["start"]
            _run_ffmpeg([
                "ffmpeg", "-y",
                "-ss", str(clip["start"]),
                "-i", video_path,
                "-t", str(dur),
                "-vf", f"scale={width}:-2",
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k",
                clip_path,
            ])
            clip_files.append(clip_path)
            logger.info(f"剪辑{i+1}: {dur:.0f}s → {os.path.getsize(clip_path)/1024:.0f}KB")

        # 拼接
        concat_list = os.path.join(tmp_dir, "concat.txt")
        with open(concat_list, "w") as f:
            for cf in clip_files:
                f.write(f"file '{cf}'\n")

        if not add_bgm:
            _run_ffmpeg([
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k",
                output_path,
            ])
        else:
            no_bgm_path = os.path.join(tmp_dir, "no_bgm.mp4")
            _run_ffmpeg([
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k",
                no_bgm_path,
            ])

            hl_duration = get_video_duration(no_bgm_path)
            bgm_path = os.path.join(tmp_dir, "bgm.mp3")
            _run_ffmpeg([
                "ffmpeg", "-y",
                "-f", "lavfi", "-i",
                f"sine=frequency=523:duration={hl_duration},volume=0.12[c];"
                f"sine=frequency=659:duration={hl_duration},volume=0.08[e];"
                f"sine=frequency=784:duration={hl_duration},volume=0.08[g];"
                f"[c][e]amix=inputs=2[ce];[ce][g]amix=inputs=2",
                "-t", str(hl_duration),
                "-c:a", "libmp3lame", "-b:a", "128k",
                bgm_path,
            ])

            _run_ffmpeg([
                "ffmpeg", "-y",
                "-i", no_bgm_path, "-i", bgm_path,
                "-filter_complex",
                "[0:a]volume=0.3[orig];[1:a]volume=0.7[bgm];[orig][bgm]amix=inputs=2:duration=first[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                output_path,
            ])
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    file_size = os.path.getsize(output_path)
    logger.info(f"集锦完成: {output_path} ({file_size/1024:.0f}KB)")
    return output_path


def generate_daily_vlog(
    video_path: str,
    segments: list[dict],
    key_points: list[dict],
    output_dir: str = "output",
    add_bgm: bool = True,
    output_name: str | None = None,
) -> dict:
    """
    生成每日 Vlog 集锦（只读分析快照的段落/关键点，不触发 LLM）

    Args:
        video_path: 源视频
        segments: analysis_runs.segments 快照
        key_points: analysis_runs.key_points 快照
        output_dir: 输出目录
        add_bgm: 是否加 BGM
        output_name: 输出文件名（不指定则自动生成唯一名）

    Returns:
        {"clips": [...], "output_path": str, "total_sec": float, "clip_count": int}
    """
    os.makedirs(output_dir, exist_ok=True)
    video_duration = get_video_duration(video_path)

    # 按视觉关键点选取精彩片段
    clips = select_highlight_clips(segments, key_points, video_duration)
    if not clips:
        clips = [{"start": 0, "end": min(30, video_duration), "score": 1,
                  "behavior": "daily", "description": "日常片段"}]

    # 输出文件名（唯一）
    if not output_name:
        import uuid
        output_name = f"vlog_{uuid.uuid4().hex[:8]}.mp4"
    output_path = os.path.join(output_dir, output_name)

    # 剪辑拼接
    clip_and_concat(video_path, clips, output_path, add_bgm=add_bgm)

    total_sec = sum(c["end"] - c["start"] for c in clips)
    return {
        "clips": clips,
        "output_path": output_path,
        "total_sec": round(total_sec, 1),
        "clip_count": len(clips),
    }
