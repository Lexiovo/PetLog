/**
 * 后端 API 客户端：base URL 来自 EXPO_PUBLIC_API_BASE_URL。
 * 未配置时 api.ts 回退本地 mock（演示不依赖后端）。
 * 字段命名与后端 schemas 一致（camelCase）。
 */
import { getAuthToken } from './authToken';

export const API_BASE_URL: string = process.env.EXPO_PUBLIC_API_BASE_URL || '';
// fetch 用的前缀：支持完整地址（http://host:8000）或 "/"（同源部署，如 Vercel）
export const API_FETCH_BASE: string = API_BASE_URL.replace(/\/+$/, '');

/** 是否走真实后端。 */
export function isRemote(): boolean {
  return API_BASE_URL.length > 0;
}

export async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAuthToken();
  const res = await fetch(`${API_FETCH_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      // 登录态由 api.ts 写入 authToken；未登录则不带（公开接口仍可用）
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    // FastAPI 的 HTTPException(detail=...) 是中文 UI 文案，直接当 Error.message 用
    let msg = `API ${res.status} ${path}: ${body.slice(0, 200)}`;
    try {
      const d = JSON.parse(body) as { detail?: unknown };
      if (d && typeof d.detail === 'string') msg = d.detail;
    } catch {
      // 非 JSON 错误体（如网关 502）保留原始格式
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export function httpJson<T>(path: string, method: 'POST' | 'PATCH' | 'DELETE', body?: unknown): Promise<T> {
  return http<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
}

/** 媒体取流地址（带登录凭据）：<Image>/<video> 带不了请求头，只能把 token 拼进查询串。 */
export function authedMediaUri(url: string): string {
  if (!url.startsWith('/api/')) return url; // data: / file: / emoji 等原样
  const abs = `${API_FETCH_BASE}${url}`;
  const token = getAuthToken();
  if (!token) return abs;
  return `${abs}${abs.includes('?') ? '&' : '?'}token=${encodeURIComponent(token)}`;
}

/** multipart 上传（文件），与 http() 同一套鉴权与错误处理。 */
export async function httpForm<T>(path: string, form: FormData): Promise<T> {
  const token = getAuthToken();
  const res = await fetch(`${API_FETCH_BASE}${path}`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    body: form,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    let msg = `API ${res.status} ${path}: ${body.slice(0, 200)}`;
    try {
      const d = JSON.parse(body) as { detail?: unknown };
      if (d && typeof d.detail === 'string') msg = d.detail;
    } catch {
      // 非 JSON 错误体保留原始格式
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}
