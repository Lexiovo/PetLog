/**
 * Vlog 集锦生成 — 调后端 API
 * 后端执行：读行为分析快照 → 视觉关键点选片 → ffmpeg 剪辑拼接(5-10s×最多5段) → 返回真实集锦视频
 * 不重跑 LLM、不限生成次数；未分析时后端 409（UI toast 提示先做 AI 分析）。
 */
import { BehaviorAnalysis, BehaviorEntry, VlogClip } from '../mock/types';
import { API_BASE_URL, httpJson } from '../api/client';
import { getAuthToken } from '../api/authToken';
import { Platform } from 'react-native';

/**
 * 播放器取流源（带登录凭据）。
 * /vlog/video/{user_id}/{file} 有账号隔离鉴权，两个通道都要带：
 * - ?token= 查询串：web 端唯一通道（expo-video web 只 setAttribute('src')，发不了自定义头）
 * - Authorization 头：原生端（android/ios VideoSource.headers）
 * 不带凭据会 401（表现为播放 00:00/黑屏）。三处播放点都走它：
 * hero 封面预览 / 生成后自动播放 / 点击播放。
 */
export function authedVideoSource(url: string): { uri: string; headers?: Record<string, string> } {
  const token = getAuthToken();
  if (!token) return { uri: url };
  const sep = url.includes('?') ? '&' : '?';
  return {
    uri: `${url}${sep}token=${encodeURIComponent(token)}`,
    headers: { Authorization: `Bearer ${token}` },
  };
}

/** Web 的 <video> 不支持自定义请求头；先鉴权下载，再播放浏览器本地 blob URL。 */
export async function prepareVlogVideo(url: string): Promise<{
  source: { uri: string; headers?: Record<string, string> };
  dispose: () => void;
}> {
  if (Platform.OS !== 'web') {
    return { source: authedVideoSource(url), dispose: () => {} };
  }

  const token = getAuthToken();
  if (!token) throw new Error('登录已失效，请重新登录');
  const response = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
  if (!response.ok) {
    throw new Error(response.status === 401 ? '登录已失效，请重新登录' : `视频加载失败（${response.status}）`);
  }
  const blobUrl = URL.createObjectURL(await response.blob());
  return { source: { uri: blobUrl }, dispose: () => URL.revokeObjectURL(blobUrl) };
}

/** 取集锦第 0.5 秒画面作为静态封面；视频接口需要登录凭据。 */
export async function prepareVlogCover(url: string): Promise<string> {
  if (Platform.OS !== 'web') {
    const { getThumbnailAsync } = await import('expo-video-thumbnails');
    const thumbnail = await getThumbnailAsync(authedVideoSource(url).uri, { time: 500 });
    return thumbnail.uri;
  }

  const token = getAuthToken();
  if (!token) throw new Error('登录已失效，请重新登录');
  const response = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
  if (!response.ok) throw new Error(`封面加载失败（${response.status}）`);
  const objectUrl = URL.createObjectURL(await response.blob());
  try {
    const video = document.createElement('video');
    video.preload = 'auto';
    video.muted = true;
    await new Promise<void>((resolve, reject) => {
      const timeout = window.setTimeout(() => reject(new Error('读取集锦封面帧超时')), 10000);
      const done = () => { window.clearTimeout(timeout); resolve(); };
      const failed = () => { window.clearTimeout(timeout); reject(new Error('无法读取集锦封面帧')); };
      video.onloadedmetadata = () => {
        const coverTime = Math.min(0.5, Math.max(0, video.duration - 0.1));
        if (coverTime < 0.01) video.onloadeddata = done;
        else video.currentTime = coverTime;
      };
      video.onseeked = done;
      video.onerror = failed;
      video.src = objectUrl;
    });
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('无法创建集锦封面');
    context.drawImage(video, 0, 0);
    video.removeAttribute('src');
    video.load();
    return canvas.toDataURL('image/jpeg', 0.85);
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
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
