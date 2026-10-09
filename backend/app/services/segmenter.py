"""
行为段落切分 — 纯规则、纯 Python（不依赖 OpenCV/numpy I/O，测试可直接注入样本）

输入 vision.FrameSample 序列，输出：
  - segments: 活动段落（含长静止异常段），LLM/规则标注的载体，也是时间线与集锦的素材
  - key_points: 关键点（运动峰值/突发/长静止/段边界），驱动集锦切片边界

实时流留缝：segmentize 输入是「按时间递增的样本序列」，流式源只需持续喂样本。
"""
import itertools

from ..config import settings

# segment["behavior"] 的规则标注取值（LLM 可覆盖为完整行为词表）
RULE_ACTIVE = "playing"
RULE_REST = "resting"
RULE_STATIC = "inactive"

# 段 ID 全局计数（跨视频/跨调用唯一；重号会让预算选段去重、LLM 帧缓存互相覆盖）
_SEG_SEQ = itertools.count(1)


def _next_seg_id() -> str:
    return f"seg_{next(_SEG_SEQ):04d}"


def _norm_energy(samples: list) -> list[float]:
    """运动能归一到 0~1（按批内最大值），消除不同摄像头灵敏度差异。"""
    peak = max((s.motion_ratio for s in samples), default=0.0)
    if peak <= 0:
        return [0.0] * len(samples)
    return [s.motion_ratio / peak for s in samples]


def _merge_runs(
    samples: list, energy: list[float], gap_sec: float
) -> list[list[int]]:
    """把活动采样点合并为连续 run（下标区间），间隔 < gap_sec 的静默并入同一 run。"""
    runs: list[list[int]] = []
    cur: list[int] = []
    last_active_t: float | None = None
    for i, s in enumerate(samples):
        if s.has_motion:
            if cur and last_active_t is not None and s.t - last_active_t > gap_sec:
                runs.append(cur)
                cur = []
            cur.append(i)
            last_active_t = s.t
    if cur:
        runs.append(cur)
    return runs


def _find_peaks(energy: list[float], prominence: float) -> list[int]:
    """运动峰值：严格局部最大且相对两侧谷底显著度 ≥ prominence。"""
    peaks = []
    for i in range(1, len(energy) - 1):
        if energy[i] < energy[i - 1] or energy[i] < energy[i + 1]:
            continue
        left = min(energy[max(0, i - 3) : i + 1])
        right = min(energy[i : min(len(energy), i + 4)])
        if energy[i] - max(left, right) >= prominence or energy[i] >= 0.99:
            peaks.append(i)
    return peaks


def _find_spikes(energy: list[float], ratio: float, window: int = 5) -> list[int]:
    """突发运动：显著高于前序均值的点（摔倒/撞击/突然窜跳）。"""
    spikes = []
    for i in range(window, len(energy)):
        prev_mean = sum(energy[i - window : i]) / window
        if prev_mean <= 0.02 and energy[i] > 0.5:
            spikes.append(i)  # 从近零直接拉高也算突发
        elif prev_mean > 0 and energy[i] > ratio * prev_mean and energy[i] > 0.3:
            spikes.append(i)
    return spikes


def _split_run_at_valleys(run: list[int], energy: list[float], samples: list, max_sec: float) -> list[list[int]]:
    """超长 run 在能量谷底切成 ≤max_sec 的子 run（每子段一次 LLM、一行时间线）。"""
    start_t, end_t = samples[run[0]].t, samples[run[-1]].t
    if end_t - start_t <= max_sec:
        return [run]
    n_parts = int((end_t - start_t) / max_sec) + 1
    target_len = (end_t - start_t) / n_parts
    parts: list[list[int]] = []
    cur: list[int] = []
    cur_start_t = start_t
    for i in run:
        cur.append(i)
        t = samples[i].t
        # 到达目标时长后，找附近能量最低点作为切口
        if t - cur_start_t >= target_len and len(parts) < n_parts - 1:
            window = cur[-3:] + run[run.index(i) + 1 : run.index(i) + 4]
            if window:
                cut = min(window, key=lambda j: energy[j])
                cut_pos = cur.index(cut) if cut in cur else len(cur) - 1
                parts.append(cur[: cut_pos + 1])
                cur = cur[cut_pos + 1 :]
                cur_start_t = samples[cut].t
    if cur:
        parts.append(cur)
    return [p for p in parts if p]


def _segmentize_clip(
    samples: list, energy: list[float], prominence: float, spike_r: float
) -> tuple[list[dict], list[dict]]:
    """离散短视频片段：整段即一个事件（趴着不动也是一行「休息」），关键点照常提取。"""
    start_t, end_t = samples[0].t, samples[-1].t
    duration = max(end_t - start_t, 0.1)
    motion_energy = round(sum(energy) / len(energy), 4)
    peak_energy = round(max(energy), 4)
    cat_presence = round(sum(s.cat_ratio for s in samples) / len(samples), 4)
    active_frac = sum(1 for s in samples if s.has_motion) / len(samples)

    key_points: list[dict] = []
    for i in _find_peaks(energy, prominence):
        key_points.append({"t": samples[i].t, "kind": "motion_peak", "motion_energy": energy[i]})
    for i in _find_spikes(energy, spike_r):
        key_points.append({"t": samples[i].t, "kind": "motion_spike", "motion_energy": energy[i]})
    if not key_points:
        # 无峰值也留一个锚点（集锦以片段最高能处为中心）
        best = max(range(len(energy)), key=lambda i: energy[i])
        key_points.append({"t": samples[best].t, "kind": "motion_peak", "motion_energy": energy[best]})

    hist = [0.0] * 10
    counts = [0] * 10
    for i, s in enumerate(samples):
        b = min(9, int((s.t - start_t) / duration * 10)) if duration > 0 else 0
        hist[b] += energy[i]
        counts[b] += 1
    hist = [round(hist[b] / counts[b], 3) if counts[b] else 0.0 for b in range(10)]

    seg = {
        "id": _next_seg_id(),
        "start_sec": round(start_t, 1),
        "end_sec": round(end_t, 1),
        "duration_sec": round(duration, 1),
        "motion_energy": motion_energy,
        "peak_energy": peak_energy,
        "cat_presence": cat_presence,
        "motion_hist": hist,
        "behavior": RULE_ACTIVE if active_frac >= 0.35 else RULE_REST,
        "label_source": "rule",
        "alert": False,
        "alert_level": "info",
        "highlight_score": 0,
    }
    for kp in key_points:
        kp["segment_id"] = seg["id"]
    key_points.insert(0, {
        "t": start_t, "kind": "segment_boundary", "motion_energy": energy[0],
        "segment_id": seg["id"],
    })
    return [seg], key_points


def segmentize(
    samples: list,
    gap_sec: float | None = None,
    min_sec: float | None = None,
    long_static_sec: float | None = None,
    peak_prominence: float | None = None,
    spike_ratio: float | None = None,
    label_max_sec: float | None = None,
    clip_mode: bool | None = None,
) -> tuple[list[dict], list[dict]]:
    """视觉样本 → (segments, key_points)。

    clip_mode=True  —— 离散短视频片段（一天素材，文件名=墙钟）：整段即事件，出一行时间线。
    clip_mode=False —— 连续录像：run 切段 + 最短段过滤 + 长静止异常检测。
    clip_mode=None  —— 自动：整体时长 < SEGMENT_MIN_SEC 视为离散片段。

    规则（连续模式）：
      1. has_motion 采样点合并为活动段，间隔 < SEGMENT_GAP_SEC 并段
      2. 超长段在能量谷底切成 ≤SEGMENT_LABEL_MAX_SEC 子段（细粒度时间线/标注）
      3. 短于 SEGMENT_MIN_SEC 的 run 降级为 motion_peak 关键点（不进时间线）
      4. 猫在场 + 时长 ≥ LONG_STATIC_MIN_SEC 的低活动区间 → inactive 段（告警候选）
      5. 段内运动峰值/突发 → 关键点（集锦切片锚点）
    """
    gap = settings.SEGMENT_GAP_SEC if gap_sec is None else gap_sec
    min_len = settings.SEGMENT_MIN_SEC if min_sec is None else min_sec
    static_min = settings.LONG_STATIC_MIN_SEC if long_static_sec is None else long_static_sec
    prominence = settings.PEAK_PROMINENCE if peak_prominence is None else peak_prominence
    spike_r = settings.SPIKE_RATIO if spike_ratio is None else spike_ratio
    label_max = settings.SEGMENT_LABEL_MAX_SEC if label_max_sec is None else label_max_sec

    if not samples:
        return [], []

    energy = _norm_energy(samples)
    span = samples[-1].t - samples[0].t
    if clip_mode is None:
        clip_mode = span < min_len
    if clip_mode:
        return _segmentize_clip(samples, energy, prominence, spike_r)
    segments: list[dict] = []
    key_points: list[dict] = []

    def _new_id() -> str:
        return _next_seg_id()

    # ── 活动段（高密度活动的超长 run 谷底切分，一段 = 一次 LLM = 一行时间线）──
    all_peaks = _find_peaks(energy, prominence)
    all_spikes = _find_spikes(energy, spike_r)
    for run in _merge_runs(samples, energy, gap):
        # 低密度活动（长休息/偶有挪动）整段一行；只有忙碌行为才切细
        run_start_t, run_end_t = samples[run[0]].t, samples[run[-1]].t
        run_span = [s for s in samples if run_start_t <= s.t <= run_end_t] or [samples[run[0]]]
        run_active_frac = sum(1 for s in run_span if s.has_motion) / len(run_span)
        max_sec = label_max if run_active_frac >= 0.35 else float("inf")
        for sub in _split_run_at_valleys(run, energy, samples, max_sec):
            start_idx, end_idx = sub[0], sub[-1]
            start_t, end_t = samples[start_idx].t, samples[end_idx].t
            duration = end_t - start_t
            run_energy = [energy[i] for i in sub]
            motion_energy = round(sum(run_energy) / len(run_energy), 4)
            peak_energy = round(max(run_energy), 4)
            cat_presence = round(
                sum(samples[i].cat_ratio for i in sub) / len(sub), 4
            )
            # 规则标签按「时间跨度内活动占比」定（run 只收活动点，点内占比恒 1 无意义）
            span = [s for s in samples if start_t <= s.t <= end_t] or [samples[start_idx]]
            active_frac = sum(1 for s in span if s.has_motion) / len(span)

            # 运动峰值 / 突发关键点（用全序列能量定位后归属段）
            run_peaks = [i for i in all_peaks if start_idx <= i <= end_idx]
            run_spikes = [i for i in all_spikes if start_idx <= i <= end_idx]
            for i in run_peaks:
                key_points.append({
                    "t": samples[i].t,
                    "kind": "motion_peak",
                    "motion_energy": energy[i],
                })
            for i in run_spikes:
                key_points.append({
                    "t": samples[i].t,
                    "kind": "motion_spike",
                    "motion_energy": energy[i],
                })

            if duration < min_len:
                # 过短活动：只留关键点，不进时间线（避免碎片噪声）
                if not run_peaks and not run_spikes:
                    key_points.append({
                        "t": samples[end_idx].t,
                        "kind": "motion_peak",
                        "motion_energy": peak_energy,
                    })
                continue

            # 时间轴运动直方图（10 桶，桶值=该时间片平均运动能）：集锦选片定位段内最高能子窗
            hist = [0.0] * 10
            counts = [0] * 10
            for i in sub:
                frac = (samples[i].t - start_t) / duration if duration > 0 else 0
                b = min(9, int(frac * 10))
                hist[b] += energy[i]
                counts[b] += 1
            hist = [round(hist[b] / counts[b], 3) if counts[b] else 0.0 for b in range(10)]

            seg = {
                "id": _new_id(),
                "start_sec": round(start_t, 1),
                "end_sec": round(end_t, 1),
                "duration_sec": round(duration, 1),
                "motion_energy": motion_energy,
                "peak_energy": peak_energy,
                "cat_presence": cat_presence,
                "motion_hist": hist,
                # 规则初标；LLM 标注覆盖 behavior/category 等字段（label_source 变 llm）
                "behavior": RULE_ACTIVE if active_frac >= 0.35 else RULE_REST,
                "label_source": "rule",
                "alert": False,
                "alert_level": "info",
                "highlight_score": 0,
            }
            for kp in key_points:
                if "segment_id" not in kp and start_t <= kp["t"] <= end_t:
                    kp["segment_id"] = seg["id"]
            segments.append(seg)
            key_points.append({
                "t": start_t, "kind": "segment_boundary", "motion_energy": energy[start_idx],
                "segment_id": seg["id"],
            })

    # ── 长静止异常（猫在场但几乎无活动）──
    # 逐点扫描低活动且在场的连续区间
    static_start: int | None = None
    for i, s in enumerate(samples):
        low = not s.has_motion
        if low and s.has_cat:
            if static_start is None:
                static_start = i
        else:
            if static_start is not None:
                _maybe_static_segment(
                    samples, energy, static_start, i - 1, static_min,
                    segments, key_points, _new_id,
                )
                static_start = None
    if static_start is not None:
        _maybe_static_segment(
            samples, energy, static_start, len(samples) - 1, static_min,
            segments, key_points, _new_id,
        )

    segments.sort(key=lambda x: x["start_sec"])
    key_points.sort(key=lambda x: x["t"])
    return segments, key_points


def _maybe_static_segment(
    samples, energy, start_idx, end_idx, static_min,
    segments, key_points, new_id,
) -> None:
    """在场长静止 → inactive 段（告警候选）；短静默忽略。"""
    start_t, end_t = samples[start_idx].t, samples[end_idx].t
    if end_t - start_t < static_min:
        return
    # 与活动段重叠则跳过（极端参数下 gap-merge 可能跨越静默区）
    for seg in segments:
        if start_t < seg["end_sec"] and end_t > seg["start_sec"]:
            return
    cat_presence = round(
        sum(s.cat_ratio for s in samples[start_idx : end_idx + 1]) / (end_idx - start_idx + 1), 4
    )
    seg = {
        "id": new_id(),
        "start_sec": round(start_t, 1),
        "end_sec": round(end_t, 1),
        "duration_sec": round(end_t - start_t, 1),
        "motion_energy": 0.0,
        "peak_energy": 0.0,
        "cat_presence": cat_presence,
        "motion_hist": [1.0] + [0] * 9,
        "behavior": RULE_STATIC,
        "label_source": "rule",
        "alert": True,
        "alert_level": "warning",
        # 规则级不给「必收录 3 分」（3 只在 LLM 确认异常后出现）；告警走 alerts 通道
        "highlight_score": 2,
    }
    segments.append(seg)
    key_points.append({
        "t": start_t, "kind": "long_static", "motion_energy": 0.0, "segment_id": seg["id"],
    })
