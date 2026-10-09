"""
segmenter 切段规则单测 — 纯 Python 合成样本，不依赖 OpenCV/ffmpeg/网络。
"""
from types import SimpleNamespace

from app.services.segmenter import segmentize


def sample(t, motion=0.0, cat=0.0, has_motion=None, has_cat=None):
    return SimpleNamespace(
        t=t,
        motion_ratio=motion,
        cat_ratio=cat,
        has_motion=(motion > 0.02) if has_motion is None else has_motion,
        has_cat=(0.03 < cat < 0.7) if has_cat is None else has_cat,
    )


def run_of(start, dur, step=1.0, motion=0.2, cat=0.2):
    """一段持续活动采样序列"""
    return [sample(t, motion=motion, cat=cat) for t in _frange(start, start + dur, step)]


def _frange(start, stop, step):
    t = start
    while t < stop:
        yield round(t, 2)
        t += step


def test_empty_input():
    segs, kps = segmentize([])
    assert segs == [] and kps == []


def test_single_activity_segment_with_peak():
    samples = run_of(0, 60)  # 60s 活动
    segs, kps = segmentize(samples, gap_sec=60, min_sec=30)
    assert len(segs) == 1
    seg = segs[0]
    assert seg["behavior"] in ("playing", "resting")
    assert seg["label_source"] == "rule"
    assert seg["start_sec"] == 0 and seg["end_sec"] == 59
    assert any(kp["kind"] == "motion_peak" for kp in kps)
    assert any(kp["kind"] == "segment_boundary" for kp in kps)


def test_gap_merges_runs():
    # 两次活动相隔 50s（< gap 60）→ 并成一段
    samples = run_of(0, 20) + run_of(70, 20)
    segs, _ = segmentize(samples, gap_sec=60, min_sec=15)
    assert len(segs) == 1
    assert segs[0]["start_sec"] == 0 and segs[0]["end_sec"] == 89


def test_gap_splits_runs():
    # 相隔 120s（> gap 60）→ 两段
    samples = run_of(0, 20) + run_of(140, 20)
    segs, _ = segmentize(samples, gap_sec=60, min_sec=15)
    assert len(segs) == 2


def test_short_run_in_long_video_downgraded_to_keypoint():
    # 长视频里 10s 一闪而过的抖动：降级为关键点，不进时间线
    samples = run_of(0, 10) + [sample(t, motion=0.0, cat=0.2) for t in _frange(10, 200, 1)]
    segs, kps = segmentize(samples, gap_sec=60, min_sec=30)
    assert segs == []
    assert any(kp["kind"] == "motion_peak" for kp in kps)


def test_short_clip_whole_is_segment():
    # 一天素材的短视频片段（~7.5s）：整段就是事件单元，不能被 30s 门槛吃掉
    samples = run_of(0, 7.5, step=0.5)
    segs, kps = segmentize(samples, gap_sec=60, min_sec=30)
    assert len(segs) == 1
    assert segs[0]["duration_sec"] >= 5


def test_long_static_with_cat_becomes_inactive_alert():
    # 猫在场、无活动、持续 25 分钟 → inactive 段
    samples = [sample(t, motion=0.0, cat=0.2) for t in _frange(0, 1500, 30)]
    segs, kps = segmentize(samples, gap_sec=60, min_sec=30, long_static_sec=1200)
    assert len(segs) == 1
    seg = segs[0]
    assert seg["behavior"] == "inactive"
    assert seg["alert"] is True
    assert seg["alert_level"] == "warning"
    assert seg["highlight_score"] == 2  # 规则级不给 3
    assert any(kp["kind"] == "long_static" for kp in kps)


def test_short_static_ignored():
    samples = [sample(t, motion=0.0, cat=0.2) for t in _frange(0, 300, 30)]
    segs, _ = segmentize(samples, long_static_sec=1200)
    assert segs == []


def test_static_without_cat_not_alert():
    # 猫不在场的静止 = 猫不在画面，不是异常
    samples = [sample(t, motion=0.0, cat=0.9) for t in _frange(0, 1500, 30)]
    segs, _ = segmentize(samples, long_static_sec=1200)
    assert segs == []


def test_motion_spike_detected():
    # 平缓活动中间突然爆发
    samples = [sample(t, motion=0.05, cat=0.2) for t in _frange(0, 40, 1)]
    samples += [sample(t, motion=0.9, cat=0.2) for t in _frange(40, 43, 1)]
    samples += [sample(t, motion=0.05, cat=0.2) for t in _frange(43, 80, 1)]
    segs, kps = segmentize(samples, gap_sec=60, min_sec=30)
    assert any(kp["kind"] == "motion_spike" for kp in kps)


def test_key_points_bound_to_segment():
    samples = run_of(0, 90)
    segs, kps = segmentize(samples, min_sec=30)
    seg_id = segs[0]["id"]
    bound = [kp for kp in kps if kp.get("segment_id") == seg_id]
    assert bound  # 峰值/边界关键点带归属


def test_rule_labels_never_claim_confirmed_anomaly():
    # 规则标注只出 playing/resting/inactive，且 label_source=rule
    samples = run_of(0, 60, motion=0.5)
    segs, _ = segmentize(samples, min_sec=30)
    assert segs[0]["behavior"] in ("playing", "resting", "inactive")
    assert segs[0]["label_source"] == "rule"
    assert segs[0]["highlight_score"] <= 2
