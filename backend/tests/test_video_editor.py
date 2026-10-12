"""
video_editor 关键点选片单测（纯逻辑，不跑 ffmpeg）
"""
from app.services.video_editor import _heuristic_score, select_highlight_clips


def seg(i, start, end, score=2, behavior="playing", label="llm", energy=0.5, hist=None):
    return {
        "id": f"seg_{i:04d}",
        "start_sec": start,
        "end_sec": end,
        "duration_sec": end - start,
        "motion_energy": energy,
        "peak_energy": energy,
        "highlight_score": score,
        "behavior": behavior,
        "description": "",
        "label_source": label,
        "motion_hist": hist or [0.0] * 10,
    }


def kp(t, kind="motion_peak", energy=0.8, segment_id=None):
    return {"t": t, "kind": kind, "motion_energy": energy, "segment_id": segment_id}


def test_empty_segments():
    assert select_highlight_clips([], [], 600) == []


def test_clip_centered_on_key_point_not_llm_point():
    # 段 100-200s，峰值关键点在 150 → 片段应围绕 150 而不是段起点
    s = seg(1, 100, 200, score=3)
    kps = [kp(150, segment_id="seg_0001")]
    clips = select_highlight_clips([s], kps, 600, clip_min_sec=6, clip_max_sec=6)
    assert len(clips) == 1
    c = clips[0]
    assert abs((c["start"] + c["end"]) / 2 - 150) <= 2.5  # 锚点居中（±pad 允差）
    assert 5 <= c["end"] - c["start"] <= 10


def test_clip_duration_scales_with_score():
    s_low = seg(1, 0, 100, score=1)
    s_high = seg(2, 200, 300, score=3)
    clips_low = select_highlight_clips([s_low], [], 600, clip_min_sec=5, clip_max_sec=10)
    clips_high = select_highlight_clips([s_high], [], 600, clip_min_sec=5, clip_max_sec=10)
    dur_low = clips_low[0]["end"] - clips_low[0]["start"]
    dur_high = clips_high[0]["end"] - clips_high[0]["start"]
    assert dur_low == 7  # 5 + 5*(1/3) ≈ 6.7 → round 7
    assert dur_high == 10  # 5 + 5*1


def test_total_duration_capped_at_60():
    # 5 个 score=3 段：单段 10s，旧版凑满 30s 即停；验证总长 ≤ 60s
    segs = [seg(i, i * 120, i * 120 + 60, score=3) for i in range(5)]
    clips = select_highlight_clips(segs, [], 2000)
    total = sum(c["end"] - c["start"] for c in clips)
    assert total <= 60
    assert total >= 30 or len(clips) == 5
    assert len(clips) <= 5


def test_min_total_fill():
    # score=1 单段 5s，需多段凑满 30s
    segs = [seg(i, i * 30, i * 30 + 20, score=1) for i in range(10)]
    clips = select_highlight_clips(segs, [], 1000)
    total = sum(c["end"] - c["start"] for c in clips)
    assert total >= 30


def test_no_overlap_with_gap():
    s1 = seg(1, 0, 50, score=3)
    s2 = seg(2, 8, 58, score=3)  # 与 s1 片段几乎重合
    clips = select_highlight_clips([s1, s2], [], 600)
    assert len(clips) == 1  # 重叠被跳过


def test_heuristic_score_for_unlabeled():
    low = seg(1, 0, 60, score=0, label="rule", energy=0.05)
    high = seg(2, 0, 60, score=0, label="rule", energy=0.5)
    assert _heuristic_score(low, False) == 1
    assert _heuristic_score(high, False) == 2
    assert _heuristic_score(low, True) == 2  # 突发 +1
    # 规则级永远拿不到 3
    assert _heuristic_score(high, True) <= 2


def test_unlabeled_with_energy_still_candidates():
    # 未打标但运动能高 → 仍能进集锦
    s = seg(1, 100, 200, score=0, label="rule", energy=0.6)
    clips = select_highlight_clips([s], [kp(140, segment_id="seg_0001")], 600)
    assert len(clips) == 1
    assert clips[0]["score"] >= 1


def test_llm_score_zero_excluded():
    s = seg(1, 0, 100, score=0, label="llm")
    assert select_highlight_clips([s], [], 600) == []


def test_fill_pass_uses_keypoints_when_scored_too_short():
    """LLM 打 0 分但有关键点：不足 30s 时补位片（最长档）仍按关键点提取。"""
    s1 = seg(1, 0, 100, score=0, label="llm", energy=0.5)
    kps = [kp(20, segment_id="seg_0001"), kp(60, segment_id="seg_0001"), kp(90, segment_id="seg_0001")]
    clips = select_highlight_clips([s1], kps, 600, clip_min_sec=5, clip_max_sec=10)
    total = sum(c["end"] - c["start"] for c in clips)
    assert clips, "有关键点就应出片"
    assert total >= 30  # 补位片取最长档凑满下限
    assert total <= 60
    # 片段应围绕关键点
    centers = sorted((c["start"] + c["end"]) / 2 for c in clips)
    assert any(abs(c - 20) <= 3 for c in centers) or any(abs(c - 60) <= 3 for c in centers)


def test_anchor_prefers_peak_keypoint():
    hist = [0.0] * 9 + [1.0]  # 直方图说末尾最精彩
    s = seg(1, 0, 100, score=3, hist=hist)
    # 但峰值关键点在 30s
    clips = select_highlight_clips([s], [kp(30, segment_id="seg_0001")], 600,
                                   clip_min_sec=6, clip_max_sec=6)
    c = clips[0]
    assert abs((c["start"] + c["end"]) / 2 - 30) <= 2.5


def test_clip_clamped_to_video_bounds():
    s = seg(1, 0, 30, score=3)
    clips = select_highlight_clips([s], [kp(1, segment_id="seg_0001")], 25)
    c = clips[0]
    assert c["start"] >= 0
    assert c["end"] <= 25


# ─── 多源（一天素材）───
def test_clip_carries_source_video_and_cuts_within_short_clip():
    """7.5s 短素材片段：切片不超过源长度，且带源视频信息。"""
    s = seg(1, 100, 107.5, score=3, label="llm")
    s.update(video_path="/x/18_34.mp4", video_base_sec=100.0, video_duration_sec=7.5)
    clips = select_highlight_clips([s], [kp(103, segment_id="seg_0001")], 200.0)
    assert len(clips) == 1
    c = clips[0]
    assert c["video_path"] == "/x/18_34.mp4"
    assert c["video_base_sec"] == 100.0
    assert c["end"] - c["start"] <= 7.5  # 不超源片段长度
    assert 100.0 <= c["start"] and c["end"] <= 107.5


def test_cross_video_clips_do_not_collide():
    """不同源视频的同相对时刻不算重叠（绝对时间天然区分）。"""
    s1 = seg(1, 100, 107, score=3)
    s1.update(video_path="/x/a.mp4", video_base_sec=100.0, video_duration_sec=7.0)
    s2 = seg(2, 500, 507, score=3)
    s2.update(video_path="/x/b.mp4", video_base_sec=500.0, video_duration_sec=7.0)
    clips = select_highlight_clips(
        [s1, s2], [kp(103, segment_id="seg_0001"), kp(503, segment_id="seg_0002")], 2000.0
    )
    assert len(clips) == 2
    assert clips[0]["video_path"] != clips[1]["video_path"]


# ─── 集锦代表性（多样性 / 时段分散）───
def test_selection_prefers_behavior_diversity():
    """用户反馈：3 个相似早晨片段占坑、动作明显的没进——同类行为应让位给其他行为。"""
    segs = [
        seg(1, 0, 60, score=1, behavior="walking"),      # 0:00 走动
        seg(2, 120, 180, score=1, behavior="walking"),   # 0:02 走动（同类第2个）
        seg(3, 3600, 3660, score=1, behavior="walking"), # 1:00 走动（同类第3个，应让位）
        seg(4, 7200, 7260, score=1, behavior="grooming"),# 2:00 理毛
        seg(5, 10800, 10860, score=1, behavior="playing"), # 3:00 玩耍
    ]
    # 目标 21s = 3 片：多样性应让 grooming/playing 顶掉第 3 个 walking
    clips = select_highlight_clips(segs, [], 20000, total_target_sec=21)
    behaviors = sorted(c["behavior"] for c in clips)
    assert "grooming" in behaviors and "playing" in behaviors
    assert behaviors.count("walking") <= 2


def test_selection_spreads_across_hours():
    """同时段多候选时优先覆盖不同时段（一天时间线代表性）。"""
    segs = [
        seg(1, 8 * 3600, 8 * 3600 + 60, score=1),        # 8 点
        seg(2, 8 * 3600 + 300, 8 * 3600 + 360, score=1), # 8 点
        seg(3, 13 * 3600, 13 * 3600 + 60, score=1),      # 13 点
        seg(4, 20 * 3600, 20 * 3600 + 60, score=1),      # 20 点
    ]
    for i, s in enumerate(segs):
        s["id"] = f"seg_{i+1:04d}"
    kps = [kp(s["start_sec"] + 30, segment_id=s["id"]) for s in segs]
    clips = select_highlight_clips(segs, kps, 90000, clip_min_sec=5, clip_max_sec=5)
    hours = {int(c["start"] // 3600) for c in clips}
    assert len(hours) >= 3  # 至少覆盖 3 个小时段


def test_selection_prefers_higher_energy_at_same_score():
    s_low = seg(1, 0, 60, score=1, energy=0.1)
    s_high = seg(2, 3600, 3660, score=1, energy=0.9)
    clips = select_highlight_clips([s_low, s_high], [], 20000, clip_min_sec=5, clip_max_sec=5,
                                   total_target_sec=5)
    assert len(clips) == 1
    assert clips[0]["start"] >= 3600  # 高能段（1 点钟那个）优先


# ─── 媒体归一化 + BGM 混音指令（卡顿/听不见 BGM 的回归）───
def test_clip_and_concat_normalizes_media(monkeypatch, tmp_path):
    """切片必须统一 30fps CFR / yuv420p / 44.1k 立体声（源是 HEVC VFR 混拼会卡顿）。"""
    from app.services import video_editor as ve

    cmds = []

    def fake_ffmpeg(args):
        cmds.append(args)
        open(args[-1], "wb").write(b"x")  # 产出假文件，getsize 日志不炸

    monkeypatch.setattr(ve, "_run_ffmpeg", fake_ffmpeg)
    monkeypatch.setattr(ve, "_has_audio", lambda p: True)
    monkeypatch.setattr(ve, "get_video_duration", lambda p: 10.0)
    monkeypatch.setattr("app.services.bgm.render_bgm", lambda mood, dur, out=None: "/tmp/fake_bgm.wav")

    clips = [{"start": 0.0, "end": 6.0, "video_path": "x.mp4", "video_base_sec": 0.0}]
    ve.clip_and_concat(clips, str(tmp_path / "o.mp4"), add_bgm=True, bgm_mood="cheerful")

    cut = " ".join(cmds[0])
    assert "fps=30" in cut and "format=yuv420p" in cut      # VFR→CFR + 正确色域
    assert "-ar 44100" in cut and "-ac 2" in cut            # 音频归一
    mix = " ".join(cmds[-1])
    assert "normalize=0" in mix                              # 不做响度归一（旧版压到 -30dB）
    assert "+faststart" in mix                               # 首帧快起


def test_clip_and_concat_injects_silence_for_audioless_source(monkeypatch, tmp_path):
    """无声轨源必须补静音轨，否则拼接/混音链路断。"""
    from app.services import video_editor as ve

    cmds = []

    def fake_ffmpeg(args):
        cmds.append(args)
        open(args[-1], "wb").write(b"x")

    monkeypatch.setattr(ve, "_run_ffmpeg", fake_ffmpeg)
    monkeypatch.setattr(ve, "_has_audio", lambda p: False)
    monkeypatch.setattr(ve, "get_video_duration", lambda p: 6.0)
    monkeypatch.setattr("app.services.bgm.render_bgm", lambda mood, dur, out=None: "/tmp/fake_bgm.wav")

    clips = [{"start": 0.0, "end": 6.0, "video_path": "y.mp4", "video_base_sec": 0.0}]
    ve.clip_and_concat(clips, str(tmp_path / "o.mp4"), add_bgm=True, bgm_mood="warm")
    cut = " ".join(cmds[0])
    assert "anullsrc" in cut and "1:a" in cut
