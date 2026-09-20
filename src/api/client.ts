/**
 * 后端 API 客户端：base URL 来自 EXPO_PUBLIC_API_BASE_URL。
 * 未配置时 api.ts 回退本地 mock（演示不依赖后端）。
 * 字段命名与后端 schemas 一致（camelCase）。
 */
export const API_BASE_URL: string = process.env.EXPO_PUBLIC_API_BASE_URL || '';

/** 是否走真实后端。 */
export function isRemote(): boolean {
  return API_BASE_URL.length > 0;
}

export async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    throw new Error(`API ${res.status} ${path}: ${body.slice(0, 200)}`);
  }
  return (await res.json()) as T;
}

export function httpJson<T>(path: string, method: 'POST' | 'PATCH' | 'DELETE', body?: unknown): Promise<T> {
  return http<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
}
