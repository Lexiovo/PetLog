"""
BGM 合成与选曲单测 — 不触网络、不跑 ffmpeg。
"""
import os
import wave

import numpy as np

from app.services import bgm


def test_render_bgm_produces_audible_wav(tmp_path):
    """合成的 BGM 时长正确且非静音（旧版 sine 被 amix 归一化压到 -30dB＝听不见）。"""
    out = str(tmp_path / "t.wav")
    path = bgm.render_bgm("cheerful", 6.0, out)
    assert path == out
    with wave.open(out, "rb") as w:
        assert w.getnchannels() == 2
        assert w.getframerate() == 44100
        frames = w.readframes(w.getnframes())
    sig = np.frombuffer(frames, dtype=np.int16).astype(np.float64) / 32768
    dur = len(sig) / 2 / 44100
    assert abs(dur - 6.0) < 0.2
    rms = float(np.sqrt(np.mean(sig**2)))
    assert rms > 0.05, f"BGM 响度过低（rms={rms:.4f}），会听不见"
    peak = float(np.max(np.abs(sig)))
    assert peak <= 1.0


def test_render_bgm_all_moods(tmp_path):
    for mood in bgm.MOODS:
        out = str(tmp_path / f"{mood}.wav")
        bgm.render_bgm(mood, 3.0, out)
        assert os.path.getsize(out) > 1000


def test_pick_mood_rules_by_cat_state():
    playing_day = [{"behavior": "playing"}, {"behavior": "playing"}, {"behavior": "exploring"}]
    assert bgm._mood_by_rules(playing_day) in ("cheerful", "playful")

    sleep_day = [{"behavior": "resting"}, {"behavior": "resting"}, {"behavior": "resting"}]
    assert bgm._mood_by_rules(sleep_day) == "gentle"

    alert_day = [{"behavior": "resting", "alert": True}, {"behavior": "walking"}]
    assert bgm._mood_by_rules(alert_day) == "warm"  # 有异常 → 温馨安抚


def test_pick_mood_llm_overrides_then_falls_back(monkeypatch):
    segs = [{"behavior": "resting"}, {"behavior": "resting"}]

    # 模型选曲生效
    monkeypatch.setattr("app.services.cat_monitor.call_mimo_text",
                        lambda p, retries=1: {"mood": "cheerful"})
    assert bgm.pick_mood(segs) == "cheerful"

    # 模型失败/胡说 → 规则兜底
    monkeypatch.setattr("app.services.cat_monitor.call_mimo_text",
                        lambda p, retries=1: {"mood": "重金属摇滚"})
    assert bgm.pick_mood(segs) == "gentle"
    monkeypatch.setattr("app.services.cat_monitor.call_mimo_text",
                        lambda p, retries=1: None)
    assert bgm.pick_mood(segs) == "gentle"
