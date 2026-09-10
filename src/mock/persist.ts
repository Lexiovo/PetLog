/**
 * AsyncStorage 薄封装：只被 store.ts 使用，UI / 屏幕不直接接触。
 * 换真实后端时，本文件与 store.ts 一并删除。
 *
 * - 带 schemaVersion：模型结构变更后旧 blob 直接判为失效 → 重种，避免崩溃。
 * - 防抖持久化：连续编辑合并为一次写盘。
 * - 切后台立即 flush：避免防抖窗口内 App 被杀丢掉最后一次编辑。
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { AppState, Platform } from 'react-native';

const KEY = 'petlog:store';
export const SCHEMA_VERSION = 2; // v2: 新增 materials / 自定义模块 / 饮食状态 / 12 个月体重

interface Envelope<T> {
  v: number;
  data: T;
}

/** 读取持久化数据；无 / 解析失败 / schema 不符都返回 null(交由 store 重种)。 */
export async function load<T>(): Promise<T | null> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    if (!raw) return null;
    const env = JSON.parse(raw) as Envelope<T>;
    if (!env || env.v !== SCHEMA_VERSION) return null;
    return env.data;
  } catch {
    return null;
  }
}

let timer: ReturnType<typeof setTimeout> | null = null;
let pending: unknown = null;

async function flush(): Promise<void> {
  if (pending == null) return;
  const data = pending;
  pending = null;
  if (timer) {
    clearTimeout(timer);
    timer = null;
  }
  try {
    await AsyncStorage.setItem(KEY, JSON.stringify({ v: SCHEMA_VERSION, data }));
  } catch {
    // 持久化失败不致命：内存态仍可用，下次编辑再写。
  }
}

/** 防抖写盘：传入完整 store 快照。 */
export function save(snapshot: unknown, ms = 400): void {
  pending = snapshot;
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => {
    void flush();
  }, ms);
}

/** 立即写盘(切后台 / 测试用)。 */
export function flushNow(): Promise<void> {
  return flush();
}

let installed = false;

/** 注册「切后台立即 flush」——native 用 AppState，web 用 pagehide/visibilitychange。 */
export function installFlushOnBackground(): void {
  if (installed) return;
  installed = true;

  if (Platform.OS === 'web') {
    if (typeof window !== 'undefined') {
      window.addEventListener('pagehide', () => void flush());
    }
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') void flush();
      });
    }
  } else {
    AppState.addEventListener('change', (s) => {
      if (s === 'background' || s === 'inactive') void flush();
    });
  }
}
