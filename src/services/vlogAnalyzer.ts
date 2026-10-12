/**
 * Vlog 集锦生成 — 调后端 API
 * 后端执行：读行为分析快照 → 视觉关键点选片 → ffmpeg 剪辑拼接(5-10s×最多5段) → 返回真实集锦视频
 * 不重跑 LLM、不限生成次数；未分析时后端 409（UI toast 提示先做 AI 分析）。
 */
import { BehaviorAnalysis, BehaviorEntry, VlogClip } from '../mock/types';
import { API_BASE_URL, httpJson } from '../api/client';
import { getAuthToken } from '../api/authToken';

/**
 * 播放器取流源（带登录头）。
 * /vlog/video/{user_id}/{file} 有账号隔离鉴权——原生视频加载不经过 http 客户端，
 * 不带 Authorization 会被 401（表现为播放 00:00/黑屏），必须随 VideoSource 带头。
 * 三处播放点都要走它：hero 封面预览 / 生成后自动播放 / 点击播放。
 */
export function authedVideoSource(url: string): { uri: string; headers?: Record<string, string> } {
  const token = getAuthToken();
  return token ? { uri: url, headers: { Authorization: `Bearer ${token}` } } : { uri: url };
}

export interface VlogResult {
  clips: VlogClip[];
  timeline: BehaviorEntry[];
  totalSec: number;
  desc: string;
  videoUrl: string; // 完整 URL，直接用于播放
}

/** 后端 VlogGenerateOut（camelCase 契约，见 backend/app/schemas.py） */
interface VlogGeneratePayload {
  clips?: VlogClip[];
  timeline?: BehaviorEntry[];
  totalSec?: number;
  videoUrl?: string;
  vlog?: { desc?: string };
}

/**
 * 生成每日精彩集锦（调后端，读分析快照）
 * 走 client.httpJson：自动带登录 Bearer token（后端 /api/vlog/* 要求登录）
 */
export async function generateVlog(petId: string): Promise<VlogResult> {
  const data = await httpJson<VlogGeneratePayload>('/api/vlog/generate', 'POST', { petId });

  return {
    clips: data.clips ?? [],
    timeline: data.timeline ?? [],
    totalSec: data.totalSec ?? 0,
    desc: data.vlog?.desc ?? '',
    videoUrl: `${API_BASE_URL}${data.videoUrl ?? ''}`,
  };
}

export type { BehaviorAnalysis };
