/**
 * Vlog 集锦生成 — 调后端 API
 * 后端执行：LLM 行为分析 + ffmpeg 剪辑拼接(5-10s×最多5段) → 返回真实集锦视频
 */
import { VlogClip } from '../mock/types';
import { API_BASE_URL, http } from '../api/client';

/**
 * 后端行为分析时间线条目（cat_monitor.analyze_video 输出，snake_case）。
 * 与 mock/types 的 BehaviorEntry（camelCase）不同构，勿混用。
 */
export interface VlogTimelineEntry {
  timestamp: number;
  time_str: string;
  behavior: string;
  category: string;
  confidence: number;
  description: string;
  alert: boolean;
  alert_level: string;
  highlight_score: number;
  motion_ratio?: number;
  intervention?: Record<string, unknown>;
}

export interface VlogResult {
  clips: VlogClip[];
  timeline: VlogTimelineEntry[];
  totalSec: number;
  desc: string;
  videoUrl: string; // 完整 URL，直接用于播放
}

interface VlogGeneratePayload {
  clips?: VlogClip[];
  timeline?: VlogTimelineEntry[];
  total_sec?: number;
  video_url?: string;
  vlog?: { desc?: string };
}

/**
 * 生成每日精彩集锦（调后端）
 * 后端流程：抽帧 → LLM 分析 → 筛选片段 → ffmpeg 剪辑拼接 → 配乐
 * 返回真实剪辑好的集锦视频 URL
 * 走 client.http：自动带登录 Bearer token（后端 /api/vlog/* 要求登录）
 */
export async function generateVlog(): Promise<VlogResult> {
  const data = await http<VlogGeneratePayload>('/api/vlog/generate', {
    method: 'POST',
    signal: AbortSignal.timeout(300000), // 5分钟超时
  });

  return {
    clips: data.clips ?? [],
    timeline: data.timeline ?? [],
    totalSec: data.total_sec ?? 0,
    desc: data.vlog?.desc ?? '',
    videoUrl: `${API_BASE_URL}${data.video_url ?? ''}`,
  };
}
