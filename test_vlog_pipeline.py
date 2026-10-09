#!/usr/bin/env python3
"""
Vlog 全链路烟测（手动跑，不在 CI）：视觉扫描 → 切段 → LLM 打标 → 落库形态 → 集锦剪辑

用法：
    cd PetLog
    python3 test_vlog_pipeline.py [视频路径]

依赖环境变量 MIMO_API_KEY（或 backend/.env）；LLM 预算内选段调用。
输出与 backend/tests 的契约一致；断言只打印，异常退出非 0。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))
os.chdir(os.path.dirname(__file__))

from backend.app.config import settings  # noqa: E402
from backend.app.services import video_editor  # noqa: E402
from backend.app.services import llm_budget, segmenter, vision  # noqa: E402
from backend.app.services.behavior_pipeline import build_analysis_result  # noqa: E402
from backend.app.services.cat_monitor import encode_frame, label_segments  # noqa: E402

VIDEO = sys.argv[1] if len(sys.argv) > 1 else "backend/videos/test2.mp4"
OUTPUT_DIR = "backend/output"


def main() -> int:
    print("═" * 60)
    print("🐱 Vlog 全链路烟测（快慢分离：视觉 → 规则切段 → LLM 打标 → 集锦）")
    print(f"   视频: {VIDEO}")
    print("═" * 60)

    # Step1: 视觉快层（纯 CPU）
    print("\n🔍 Step1: 视觉扫描...")
    samples = vision.scan_video(VIDEO)
    motion_pct = sum(1 for s in samples if s.has_motion) / max(len(samples), 1) * 100
    print(f"   采样 {len(samples)} 帧 | 运动占比 {motion_pct:.1f}%")

    # Step2: 规则切段 + 关键点
    print("\n✂️  Step2: 切段 + 关键点...")
    segments, key_points = segmenter.segmentize(samples)
    print(f"   段落 {len(segments)} | 关键点 {len(key_points)}")
    for seg in segments:
        print(f"   [{seg['start_sec']:7.1f}s - {seg['end_sec']:7.1f}s] "
              f"{seg['behavior']:>8} 能量{seg['motion_energy']:.2f} "
              f"{'⚠️alert' if seg['alert'] else ''}")

    # Step3: 预算选段 + LLM 打标（模拟 DB 计数：本地计数器）
    print("\n🧠 Step3: LLM 打标（预算内选段）...")
    selected = llm_budget.select_segments_for_llm(segments, key_points)
    print(f"   选中 {len(selected)} 段（预算 {settings.LLM_DAILY_BUDGET} 次/天）")

    frames_by_seg = {}
    import shutil
    import tempfile

    tmp = tempfile.mkdtemp(prefix="petlog_smoke_")
    try:
        for seg, bucket in selected:
            start, end = seg["start_sec"], seg["end_sec"]
            n = settings.LLM_FRAMES_PER_CALL
            stamps = [start + (end - start) * (i + 1) / (n + 1) for i in range(n)] if end > start else [start]
            paths = vision.extract_frames_at(VIDEO, stamps, out_dir=tmp)
            frames_by_seg[seg["id"]] = [encode_frame(p) for _, p in paths]

        llm_calls, interventions = label_segments(segments, selected, frames_by_seg)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"   LLM 实际调用 {llm_calls} 次 | 干预 {len(interventions)} 次")

    # Step4: 时间线 / 告警（落库形态预览）
    fake_run = type("R", (), {
        "segments": segments, "key_points": key_points,
        "interventions": interventions,
        "stats": {"video_duration_sec": samples[-1].t, "llm_calls": llm_calls,
                  "motion_pct": round(motion_pct, 1), "total_sec": 0,
                  "segment_count": len(segments), "key_point_count": len(key_points)},
        "video_start_hhmm": settings.ANALYSIS_DAY_START,
    })()
    result = build_analysis_result(fake_run)
    print(f"\n📋 Step4: 行为时间线 ({len(result['timeline'])} 条)")
    for e in result["timeline"]:
        icon = "🔴" if e["alert_level"] == "critical" else "🟡" if e["alert"] else "✅"
        stars = "⭐" * e["highlight_score"] if e["highlight_score"] else "—"
        print(f"   {e['time_str']} {icon} {e['behavior']:>14} {stars} {e['description'][:36]}")
    print(f"\n🚨 告警 ({len(result['alerts'])} 条)")
    for a in result["alerts"]:
        print(f"   [{a['time']}] {a['level']}: {a['title']} — {a['desc'][:36]}")

    # Step5: 关键点选片 + ffmpeg 集锦
    print("\n🎬 Step5: 集锦剪辑...")
    vlog = video_editor.generate_daily_vlog(VIDEO, segments, key_points, OUTPUT_DIR)
    total = sum(c["end"] - c["start"] for c in vlog["clips"])
    print(f"   片段 {vlog['clip_count']} 个 | 总时长 {total:.0f}s | 输出 {vlog['output_path']}")
    for c in vlog["clips"]:
        print(f"   {c['start']:7.1f}-{c['end']:7.1f}s score={c['score']} {c['behavior']}")

    # 校验（只打印）：剪辑规则
    ok = True
    if not (30 <= total <= 60):
        print(f"   ⚠️ 总时长 {total:.0f}s 不在 30-60s"); ok = False
    for c in vlog["clips"]:
        if not (5 <= c["end"] - c["start"] <= 10):
            print(f"   ⚠️ 片段时长越界: {c}"); ok = False
    if llm_calls > settings.LLM_DAILY_BUDGET:
        print(f"   ⚠️ LLM 调用超预算"); ok = False

    print("\n" + "═" * 60)
    print("✅ 烟测完成" if ok else "❌ 烟测有问题（见上方 ⚠️）")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
