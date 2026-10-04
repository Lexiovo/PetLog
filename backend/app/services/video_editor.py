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


def select_highlight_clips(
    timeline: list[dict],
    video_duration: float,
    max_clips: int | None = None,
    clip_min_sec: int | None = None,
    clip_max_sec: int | None = None,
    total_target_sec: int | None = None,
) -> list[dict]:
    """
    从行为时间线中选取精彩片段

    规则：
    1. 按 highlight_score 降序排列
    2. 单片段 5-10s（居中取帧时间点）
    3. 最多 max_clips 段
    4. 总时长 30-60s
    5. 片段之间不重叠

    返回: [{"start": float, "end": float, "score": int, "behavior": str, "description": str}, ...]
    """
    max_clips = max_clips or settings.VLOG_MAX_CLIPS
    clip_min = clip_min_sec or settings.VLOG_CLIP_MIN_SEC
    clip_max = clip_max_sec or settings.VLOG_CLIP_MAX_SEC
    total_min = settings.VLOG_TOTAL_MIN_SEC
    total_max = settings.VLOG_TOTAL_MAX_SEC
    total_target = total_target_sec or total_min  # 默认取下限30s

    # 筛选有精彩度的片段
    candidates = [t for t in timeline if t.get("highlight_score", 0) >= 1]
    if not candidates:
        return []

    # 按精彩度降序，同分按时间排序
    candidates.sort(key=lambda x: (-x.get("highlight_score", 0), x.get("timestamp", 0)))

    selected: list[dict] = []
    total_duration = 0.0

    for candidate in candidates:
        if len(selected) >= max_clips:
            break
        if total_duration >= total_target:
            break

        t = candidate.get("timestamp", 0)
        score = candidate.get("highlight_score", 1)

        # 片段时长：score越高取越长，5-10s
        clip_dur = clip_min + (clip_max - clip_min) * min(score / 3.0, 1.0)
        clip_dur = round(clip_dur)

        # 以时间点为中心，前后扩展
        start = max(0, t - clip_dur / 2)
        end = min(video_duration, start + clip_dur)
        start = max(0, end - clip_dur)  # 边界修正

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
            "behavior": candidate.get("behavior", ""),
            "description": candidate.get("description", ""),
        })
        total_duration += end - start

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
    timeline: list[dict],
    output_dir: str = "output",
    add_bgm: bool = True,
    output_name: str | None = None,
) -> dict:
    """
    生成每日 Vlog 集锦

    Args:
        video_path: 源视频
        timeline: 行为分析时间线（来自 cat_monitor.analyze_video）
        output_dir: 输出目录
        add_bgm: 是否加 BGM
        output_name: 输出文件名（不指定则自动生成唯一名）

    Returns:
        {"clips": [...], "output_path": str, "total_sec": float, "clip_count": int}
    """
    os.makedirs(output_dir, exist_ok=True)
    video_duration = get_video_duration(video_path)

    # 选取精彩片段
    clips = select_highlight_clips(timeline, video_duration)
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
