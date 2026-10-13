"""
Vlog 管线假件（视觉 / LLM / 剪辑 / 素材发现），供 test_vlog_api 与 test_push 共用。
抽出独立模块避免 test 之间互相导入造成循环。
"""
from types import SimpleNamespace

import pytest

from app.services import behavior_pipeline, cat_monitor, video_editor


def samples_for(duration=600, step=5):
    out = []
    t = 0
    while t < duration:
        active = (100 <= t < 300) or (500 <= t < 600)
        out.append(SimpleNamespace(
            t=float(t),
            motion_ratio=0.3 if active else 0.0,
            cat_ratio=0.2,
            has_motion=active,
            has_cat=True,
        ))
        t += step
    return out


@pytest.fixture()
def fake_pipeline(monkeypatch):
    """拦截视觉/LLM/剪辑/素材发现：管线跑真逻辑，外部依赖全假。"""
    calls = {"llm": 0, "generate": 0}

    # 一天素材发现：两段假视频（08:00 / 12:00 墙钟）
    monkeypatch.setattr(
        "app.routers.vlog._get_source_videos",
        lambda: [{"path": "/tmp/fake_08_00.mp4", "start_sec": 8 * 3600.0},
                 {"path": "/tmp/fake_12_00.mp4", "start_sec": 12 * 3600.0}],
    )
    monkeypatch.setattr(behavior_pipeline.vision, "scan_video",
                        lambda p, sample_fps=None: samples_for())
    monkeypatch.setattr(behavior_pipeline.vision, "extract_frames_at",
                        lambda p, ts, out_dir=None, max_width=1280: [(t, f"/tmp/f{i}.jpg") for i, t in enumerate(ts)])
    monkeypatch.setattr(behavior_pipeline.cat_monitor, "encode_frame",
                        lambda p, max_width=1280: "ZmFrZQ==")

    def fake_mimo(frames_b64, prompt=None, retries=2):
        calls["llm"] += 1
        return {
            "behavior": "playing", "category": "normal", "confidence": 0.9,
            "description": "跑跳玩耍", "alert": False, "alert_level": "info",
            "highlight_score": 2,
        }

    monkeypatch.setattr(behavior_pipeline.cat_monitor, "call_mimo", fake_mimo)

    def fake_generate(segments, key_points, output_dir="output", fallback_video=None, add_bgm=True, output_name=None):
        calls["generate"] += 1
        import os

        os.makedirs(output_dir, exist_ok=True)
        with open(f"{output_dir}/{output_name}", "wb") as f:
            f.write(b"fake-mp4")  # 产出真文件：删除/读取断言可验证
        return {
            "clips": [{"start": 8 * 3600.0 + 10, "end": 8 * 3600.0 + 20, "score": 2,
                       "behavior": "playing", "description": "",
                       "video_path": "/tmp/fake_08_00.mp4", "video_base_sec": 8 * 3600.0}],
            "output_path": f"{output_dir}/{output_name}",
            "total_sec": 10.0,
            "clip_count": 1,
        }

    monkeypatch.setattr(video_editor, "generate_daily_vlog", fake_generate)
    monkeypatch.setattr(behavior_pipeline.segmenter.settings, "LONG_STATIC_MIN_SEC", 100)
    return calls
