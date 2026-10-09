"""
传统视觉快层 — CPU 轻量运动检测 + 猫在场检测（无深度学习模型）

移植自 hybrid_monitor.py 原型（MOG2 背景差分 + HSV 毛色在场），全部走 settings，
面向长视频批量扫描：ffmpeg 管道低帧率顺序解码（保 MOG2 时序连续），只留指标不留帧。

产出 FrameSample 序列交给 segmenter 纯规则切段；LLM 帧按时间戳回取（extract_frames_at）。
"""
import logging
import subprocess
from dataclasses import dataclass
from typing import Iterator, Optional

import cv2
import numpy as np

from ..config import settings

logger = logging.getLogger("petlog.vision")

# 采集帧尺寸：MOG2 在 320x180 上 ~2ms/帧（原型实测），足够判断活动与在场
FRAME_W, FRAME_H = 320, 180


@dataclass
class FrameSample:
    """单个采样帧的视觉指标（不保留帧本身，长视频下内存可控）"""

    t: float  # 视频内时间（秒）
    motion_ratio: float  # 前景像素占比
    cat_ratio: float  # 猫毛色像素占比
    has_motion: bool
    has_cat: bool


class MotionDetector:
    """MOG2 背景差分运动检测，纯 CPU ~2ms/帧（320x180）"""

    def __init__(self, history: int = 500, var_threshold: float = 25, warmup_frames: int = 30):
        self.bg_subtractor = cv2.createBackgroundSubtractorMOG2(
            history=history, varThreshold=var_threshold, detectShadows=False
        )
        self._frame_count = 0
        # 背景学习预热：短视频（~7s 一天素材片段）采样点不足 30，预热必须自适应
        self._warmup = max(2, warmup_frames)

    def detect(self, frame: np.ndarray) -> tuple[float, bool]:
        """输入 BGR 帧 → (motion_ratio, has_motion)"""
        small = cv2.resize(frame, (FRAME_W, FRAME_H))
        fg_mask = self.bg_subtractor.apply(small)
        self._frame_count += 1

        # 前几帧学习背景，不判定
        if self._frame_count < self._warmup:
            return 0.0, False

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel)
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel)

        motion_pixels = cv2.countNonZero(fg_mask)
        motion_ratio = motion_pixels / (fg_mask.shape[0] * fg_mask.shape[1])

        # 轮廓面积过滤噪声点（相对 320x180 画面 ≈1.4%）
        contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        significant = [c for c in contours if cv2.contourArea(c) > FRAME_W * FRAME_H * 0.014]
        has_motion = bool(significant) and motion_ratio > settings.VISION_MOTION_THRESHOLD
        return float(motion_ratio), has_motion


class CatPresenceDetector:
    """HSV 毛色在场检测 — 不依赖深度学习的轻量方案（原型 hybrid_monitor 同款）"""

    # 猫毛常见颜色范围：橘/狸花、白猫、黑猫
    COLOR_RANGES = [
        ((10, 40, 60), (30, 255, 255)),  # 橘色/棕色系
        ((0, 0, 180), (180, 40, 255)),  # 低饱和高亮度（白）
        ((0, 0, 0), (180, 255, 50)),  # 低亮度（黑）
    ]

    def detect(self, frame: np.ndarray) -> tuple[float, bool]:
        """输入 BGR 帧 → (cat_ratio, has_cat)"""
        hsv = cv2.cvtColor(cv2.resize(frame, (FRAME_W, FRAME_H)), cv2.COLOR_BGR2HSV)
        total = hsv.shape[0] * hsv.shape[1]
        cat_pixels = 0
        for lower, upper in self.COLOR_RANGES:
            mask = cv2.inRange(hsv, np.array(lower), np.array(upper))
            cat_pixels += cv2.countNonZero(mask)
        # 不同色域可能重叠，截断到 1.0
        cat_ratio = min(cat_pixels / total, 1.0)
        has_cat = settings.VISION_CAT_RATIO_MIN < cat_ratio < settings.VISION_CAT_RATIO_MAX
        return float(cat_ratio), has_cat


def iter_sample_frames(video_path: str, sample_fps: float) -> Iterator[tuple[float, np.ndarray]]:
    """按低帧率顺序解码视频，产出 (视频内秒, BGR 帧)。

    ffmpeg 管道 rawvideo 输出：免临时帧文件、保 MOG2 时序连续（背景减除需要连续帧流）。
    """
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", f"fps={sample_fps},scale={FRAME_W}:{FRAME_H}",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    frame_bytes = FRAME_W * FRAME_H * 3
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    idx = 0
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if not buf or len(buf) < frame_bytes:
                break
            frame = np.frombuffer(buf, dtype=np.uint8).reshape((FRAME_H, FRAME_W, 3))
            yield idx / sample_fps, frame
            idx += 1
    finally:
        proc.stdout.close()
        proc.wait()


def scan_video(video_path: str, sample_fps: float | None = None) -> list[FrameSample]:
    """视频全量视觉扫描：逐采样帧出指标（不落帧文件）。

    长视频示例：24h @ 2fps ≈ 17 万帧 × ~2ms ≈ 6 分钟纯 CPU，零 API 成本。
    短视频（一天素材片段 ~7s）自动缩短背景学习预热，否则整段都在「学背景」永远无运动。
    """
    fps = sample_fps or settings.VISION_SAMPLE_FPS
    duration = get_video_duration(video_path)
    expected = max(1, int(duration * fps))
    warmup = min(30, max(2, expected // 5))
    motion_det = MotionDetector(warmup_frames=warmup)
    cat_det = CatPresenceDetector()
    samples: list[FrameSample] = []

    logger.info(f"视觉扫描开始: {video_path} ({duration:.1f}s, 采样 {fps}fps, 预热 {warmup})")
    for t, frame in iter_sample_frames(video_path, fps):
        motion_ratio, has_motion = motion_det.detect(frame)
        cat_ratio, has_cat = cat_det.detect(frame)
        samples.append(
            FrameSample(
                t=t,
                motion_ratio=round(motion_ratio, 5),
                cat_ratio=round(cat_ratio, 5),
                has_motion=has_motion,
                has_cat=has_cat,
            )
        )
    logger.info(f"视觉扫描完成: {len(samples)} 个采样点")
    return samples


def get_video_duration(video_path: str) -> float:
    """视频时长（秒）"""
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video_path]
    ).decode().strip()
    return float(out)


def extract_frames_at(
    video_path: str,
    timestamps: list[float],
    out_dir: Optional[str] = None,
    max_width: int = 1280,
) -> list[tuple[float, str]]:
    """按时间戳精确取帧（给 LLM 用）——只取候选段的少量帧，不做全量抽帧。

    返回 [(timestamp, frame_path), ...]，临时目录由调用方负责清理。
    """
    import tempfile
    from pathlib import Path

    if out_dir is None:
        out_dir = tempfile.mkdtemp(prefix="petlog_frames_")
    out_paths = []
    for i, t in enumerate(sorted(timestamps)):
        out_path = str(Path(out_dir) / f"t{i:04d}.jpg")
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t:.1f}", "-i", video_path,
             "-vf", f"scale={max_width}:-2", "-frames:v", "1", "-q:v", "3", out_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
        out_paths.append((t, out_path))
    return out_paths
