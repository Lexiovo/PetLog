#!/usr/bin/env python3
"""
Vlog 全链路烟测（手动跑，不在 CI）：一天素材 → 视觉扫描 → 切段 → LLM 打标 → 时间线 → 集锦剪辑

用法：
    cd PetLog
    python3 test_vlog_pipeline.py [素材目录，默认 backend/videos/day]

素材：目录下按文件名 HH_MM.mp4 命名的短视频（18_34.mp4 = 18:34 发生），模拟一天监控。
依赖环境变量 MIMO_API_KEY（或 backend/.env）；LLM 按预算选段调用。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))
os.chdir(os.path.dirname(__file__))

from pathlib import Path  # noqa: E402

from backend.app.config import settings  # noqa: E402
from backend.app.services import llm_budget, segmenter, video_editor, vision  # noqa: E402
from backend.app.services.behavior_pipeline import (  # noqa: E402
    _enrich_key_point, _enrich_segment, build_analysis_result, discover_sources,
)
from backend.app.services.cat_monitor import encode_frame, label_segments  # noqa: E402

DAY_DIR = sys.argv[1] if len(sys.argv) > 1 else "backend/videos/day"
OUTPUT_DIR = "backend/output"


def main() -> int:
    print("═" * 60)
    print("🐱 Vlog 全链路烟测（快慢分离：视觉 → 规则切段 → LLM 打标 → 集锦）")
    print(f"   素材: {DAY_DIR}")
    print("═" * 60)

    paths = sorted(
        str(p) for p in Path(DAY_DIR).iterdir()
        if p.suffix.lower() in (".mp4", ".mov", ".m4v", ".avi", ".mkv")
    ) if Path(DAY_DIR).is_dir() else [DAY_DIR]
    sources = discover_sources(paths)
    print(f"   视频 {len(sources)} 段 | {sources[0]['start_sec']/3600:.2f}h - {sources[-1]['start_sec']/3600:.2f}h")

    # Step1+2: 逐源视觉扫描 + 切段
    print("\n🔍 Step1-2: 视觉扫描 + 切段...")
    segments, key_points = [], []
    for source in sources:
        samples = vision.scan_video(source["path"])
        if not samples:
            continue
        segs, kps = segmenter.segmentize(samples, clip_mode=source.get("clip_mode"))
        for seg in segs:
            _enrich_segment(seg, source, samples[-1].t)
        for kp in kps:
            _enrich_key_point(kp, source)
        segments.extend(segs)
        key_points.extend(kps)
    segments.sort(key=lambda s: s["start_sec"])
    key_points.sort(key=lambda k: k["t"])
    print(f"   段落 {len(segments)} | 关键点 {len(key_points)}")
    for seg in segments:
        print(f"   [{seg['start_hhmm']}] {seg['behavior']:>8} e={seg['motion_energy']:.2f} "
              f"{os.path.basename(seg['video_path'])}")

    # Step3: 预算选段 + LLM 打标
    print("\n🧠 Step3: LLM 打标（预算内选段）...")
    selected = llm_budget.select_segments_for_llm(segments, key_points)
    print(f"   选中 {len(selected)} 段（预算 {settings.LLM_DAILY_BUDGET} 次/天）")

    frames_by_seg = {}
    import shutil
    import tempfile

    tmp = tempfile.mkdtemp(prefix="petlog_smoke_")
    try:
        for seg, bucket in selected:
            v_base = seg.get("video_base_sec", 0)
            start = seg["start_sec"] - v_base
            end = seg["end_sec"] - v_base
            n = settings.LLM_FRAMES_PER_CALL
            stamps = [start + (end - start) * (i + 1) / (n + 1) for i in range(n)] if end > start else [start]
            paths_t = vision.extract_frames_at(seg["video_path"], stamps, out_dir=tmp)
            frames_by_seg[seg["id"]] = [encode_frame(p) for _, p in paths_t]
        llm_calls, interventions = label_segments(segments, selected, frames_by_seg)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"   LLM 实际调用 {llm_calls} 次 | 干预 {len(interventions)} 次")

    # Step4: 时间线 / 告警（落库形态预览）
    fake_run = type("R", (), {
        "segments": segments, "key_points": key_points,
        "interventions": interventions,
        "stats": {"video_duration_sec": 0, "llm_calls": llm_calls,
                  "motion_pct": 0, "total_sec": 0,
                  "segment_count": len(segments), "key_point_count": len(key_points)},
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

    # Step5: 关键点选片 + 多源 ffmpeg 集锦
    print("\n🎬 Step5: 集锦剪辑（多源切片）...")
    vlog = video_editor.generate_daily_vlog(segments, key_points, OUTPUT_DIR)
    total = sum(c["end"] - c["start"] for c in vlog["clips"])
    print(f"   片段 {vlog['clip_count']} 个 | 总时长 {total:.0f}s | 输出 {vlog['output_path']}")
    for c in vlog["clips"]:
        hh = int(c["start"]) // 3600
        mm = int(c["start"]) % 3600 // 60
        print(f"   [{hh:02d}:{mm:02d}] {os.path.basename(c.get('video_path', '')):>12} "
              f"score={c['score']} {c['behavior']}")

    # 校验（只打印）
    ok = True
    if not (30 <= total <= 60):
        print(f"   ⚠️ 总时长 {total:.0f}s 不在 30-60s"); ok = False
    for c in vlog["clips"]:
        if not (1 <= c["end"] - c["start"] <= 10):
            print(f"   ⚠️ 片段时长越界: {c}"); ok = False
    if llm_calls > settings.LLM_DAILY_BUDGET:
        print("   ⚠️ LLM 调用超预算"); ok = False
    times = [e["time_str"] for e in result["timeline"]]
    if times != sorted(times):
        print("   ⚠️ 时间线未按时间排序"); ok = False

    print("\n" + "═" * 60)
    print("✅ 烟测完成" if ok else "❌ 烟测有问题（见上方 ⚠️）")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
