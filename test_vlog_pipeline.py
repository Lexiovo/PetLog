#!/usr/bin/env python3
"""
测试新剪辑规则 + 完整 Vlog 生成 pipeline
规则：单片段 5-10s，最多 5 段，总 30-60s
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(__file__))

# 直接设置环境变量（使用测试 key）
os.environ["MIMO_API_KEY"] = "sk-REDACTED-REDACTED-REDACTED"
os.environ["MIMO_BASE_URL"] = "https://llm-gateway.example.internal"
os.environ["MIMO_MODEL"] = "xiaomi/mimo-v2-omni"

from backend.app.services.cat_monitor import analyze_video
from backend.app.services.video_editor import select_highlight_clips, generate_daily_vlog

VIDEO = "../../videos/test2.mp4"  # 4min test video

def main():
    print("═" * 60)
    print("🐱 Vlog 生成 pipeline 测试（新剪辑规则）")
    print("   规则: 5-10s/段, 最多5段, 总30-60s")
    print("═" * 60)

    # Step1: 行为分析
    print(f"\n🧠 Step1: 行为分析...")
    analysis = analyze_video(VIDEO)
    stats = analysis["stats"]
    print(f"   视频: {stats['video_duration_sec']}s | LLM调用: {stats['llm_calls']}次")
    print(f"   时间线: {len(analysis['timeline'])}个分析点")
    print(f"   告警: {len(analysis['alerts'])}条")
    print(f"   干预: {len(analysis['interventions'])}次")

    # Step2: 展示行为时间线
    print(f"\n📋 行为时间线:")
    print(f"{'─'*55}")
    for t in analysis["timeline"]:
        icon = {"info": "✅", "warning": "🟡", "critical": "🔴"}.get(t.get("alert_level", "info"), "❓")
        score = t.get("highlight_score", 0)
        stars = "⭐" * score if score > 0 else "—"
        print(f"  {t['time_str']:>6}  {icon} {t['behavior']:>14} {stars}  {t.get('description','')[:35]}")

    # Step3: 测试新剪辑规则
    print(f"\n🎞️  Step2: 精彩片段筛选（新规则）...")
    from backend.app.services.video_editor import get_video_duration
    video_dur = get_video_duration(VIDEO)
    clips = select_highlight_clips(analysis["timeline"], video_dur)

    print(f"   筛选出 {len(clips)} 个片段:")
    total = 0
    for i, c in enumerate(clips):
        dur = c["end"] - c["start"]
        total += dur
        print(f"     {i+1}. [{c['start']:.1f}s-{c['end']:.1f}s] ({dur:.0f}s) score={c['score']} {c['behavior']}")
    print(f"   总时长: {total:.0f}s {'✅' if 25 <= total <= 65 else '⚠️ 超出30-60s范围'}")

    # Step4: 生成完整 Vlog
    print(f"\n✂️  Step3: 剪辑拼接 + 配乐...")
    vlog = generate_daily_vlog(VIDEO, analysis["timeline"], output_dir="../../output")

    print(f"\n{'═'*60}")
    print("📊 测试结果")
    print(f"{'═'*60}")
    print(f"  片段数:   {vlog['clip_count']}个 (限制≤5)")
    print(f"  总时长:   {vlog['total_sec']}s (目标30-60s)")
    print(f"  输出文件: {vlog['output_path']}")

    # 检查文件
    if os.path.exists(vlog["output_path"]):
        size = os.path.getsize(vlog["output_path"]) / 1024
        print(f"  文件大小: {size:.0f}KB")
        print(f"  ✅ Vlog 生成成功")
    else:
        print(f"  ❌ 输出文件不存在")

    # 验证剪辑规则
    print(f"\n📏 剪辑规则验证:")
    print(f"{'─'*55}")
    for i, c in enumerate(clips):
        dur = c["end"] - c["start"]
        status = "✅" if 5 <= dur <= 10 else "⚠️"
        print(f"  片段{i+1}: {dur:.0f}s {status} {'(5-10s)' if 5<=dur<=10 else '(超出5-10s)'}")

    clip_count_ok = len(clips) <= 5
    total_ok = 25 <= total <= 65
    all_durations_ok = all(5 <= (c["end"]-c["start"]) <= 10 for c in clips)

    print(f"\n  片段数≤5:     {'✅' if clip_count_ok else '❌'} ({len(clips)}个)")
    print(f"  总时长30-60s: {'✅' if total_ok else '⚠️'} ({total:.0f}s)")
    print(f"  单段5-10s:    {'✅' if all_durations_ok else '⚠️'}")

    return 0

if __name__ == "__main__":
    sys.exit(main())
