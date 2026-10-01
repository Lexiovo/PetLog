/**
 * Vlog 集锦生成 — 调后端 API
 * 后端执行：LLM 行为分析 + ffmpeg 剪辑拼接(5-10s×最多5段) → 返回真实集锦视频
 */
import { VlogClip, BehaviorEntry } from '../mock/types';

const API_BASE = process.env.EXPO_PUBLIC_API_BASE_URL || 'http://192.168.1.100:8000';

export interface VlogResult {
  clips: VlogClip[];
  timeline: BehaviorEntry[];
  totalSec: number;
  desc: string;
  videoUrl: string; // 完整 URL，直接用于播放
}

/**
 * 生成每日精彩集锦（调后端）
 * 后端流程：抽帧 → LLM 分析 → 筛选片段 → ffmpeg 剪辑拼接 → 配乐
 * 返回真实剪辑好的集锦视频 URL
 */
export async function generateVlog(): Promise<VlogResult> {
  const resp = await fetch(`${API_BASE}/api/vlog/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    signal: AbortSignal.timeout(300000), // 5分钟超时
  });

  if (!resp.ok) {
    const body = await resp.text().catch(() => '');
    throw new Error(`后端请求失败 ${resp.status}: ${body.slice(0, 200)}`);
  }

  const data = await resp.json();

  return {
    clips: data.clips ?? [],
    timeline: data.timeline ?? [],
    totalSec: data.total_sec ?? 0,
    desc: data.vlog?.desc ?? '',
    videoUrl: `${API_BASE}${data.video_url}`,
  };
}
