/**
 * 登录态：请求令牌 + 会话持久化（AsyncStorage key 'petlog:auth'）。
 *
 * 刻意不进 mock 的 StoreState —— store.ts / persist.ts 是 mock-only（换真实后端时一并删），
 * 而 token 在 remote 模式下也必须持久；放独立 key 也避免 client ↔ api 循环依赖。
 *
 * - client.ts 只读 getAuthToken()，每次请求取；
 * - 仅 api.ts 写入（setAuthToken / loadAuth / saveAuth / clearAuth）；
 * - UI 不直接接触本文件。
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { UserProfile } from '../mock/types';

const KEY = 'petlog:auth';
const VERSION = 1;

/**
 * mock 模式的本地账号。⚠️ 密码明文存，仅演示用，非安全方案。
 * **只允许存在于 mock 模式**；remote 模式账号在后端，本地必须是空数组（见 api.ts 的 authState）。
 */
export interface MockAccount {
  id: string;
  email: string;
  password: string;
  name: string;
  avatar: string;
}

export interface AuthPersist {
  token: string | null;
  user: UserProfile | null;
  /** 仅 mock 模式使用（演示账号 + 本地注册）；remote 模式下账号在后端。 */
  accounts: MockAccount[];
}

interface Envelope {
  v: number;
  data: AuthPersist;
}

/** 演示账号：两种模式同一套凭证，演示口径一致（后端 seed.py 种同名用户）。 */
export const DEMO_ACCOUNT: MockAccount = {
  id: 'usr_demo',
  email: 'demo@petlog.app',
  password: 'petlog123',
  name: '梁欣',
  avatar: 'user',
};

const EMPTY: AuthPersist = { token: null, user: null, accounts: [] };

/** 内存态令牌：client.ts 每次请求读，不碰 AsyncStorage。 */
let token: string | null = null;

export function getAuthToken(): string | null {
  return token;
}

export function setAuthToken(next: string | null): void {
  token = next;
}

/**
 * 读取持久化登录态；无 / 解析失败 / 未知版本都返回空态。
 * 纯读不写盘 —— 尤其不种账号：写不写演示账号是模式问题，由 api.ts 的 authState() 决定。
 */
export async function loadAuth(): Promise<AuthPersist> {
  try {
    const raw = await AsyncStorage.getItem(KEY);
    if (raw) {
      const env = JSON.parse(raw) as Envelope | null;
      if (env && env.v === VERSION && env.data) {
        const data = { ...EMPTY, ...env.data };
        token = data.token;
        return data;
      }
    }
  } catch {
    // 解析失败按未登录处理
  }
  return { ...EMPTY };
}

/**
 * 种入演示账号（**仅 mock 模式调用**）。
 * ⚠️ remote 模式绝不能调：那里的账号在后端，本地落任何明文密码都是泄露。
 */
export async function seedDemoAccount(p: AuthPersist): Promise<AuthPersist> {
  if (p.accounts.length) return p;
  const next: AuthPersist = { ...p, accounts: [DEMO_ACCOUNT] };
  await saveAuth(next);
  return next;
}

/** 登录/注册后落盘。低频写，不需要 persist.ts 那套防抖。 */
export async function saveAuth(next: AuthPersist): Promise<void> {
  token = next.token;
  await AsyncStorage.setItem(KEY, JSON.stringify({ v: VERSION, data: next }));
}

/**
 * 清会话（token + user）。
 * keepAccounts=true 保留本地 mock 账号（mock 登出，注册过的号还在）；
 * remote 模式必须传 false —— 账号在后端，本地明文密码要一起抹掉。
 */
export async function clearAuth(keepAccounts = true): Promise<void> {
  token = null;
  let accounts: MockAccount[] = [];
  if (keepAccounts) {
    try {
      const raw = await AsyncStorage.getItem(KEY);
      const env = raw ? (JSON.parse(raw) as Envelope | null) : null;
      if (env && env.v === VERSION && env.data?.accounts?.length) accounts = env.data.accounts;
    } catch {
      // 读失败按无账号处理。⚠️ 绝不能回落演示账号——那是明文密码
    }
  }
  await AsyncStorage.setItem(
    KEY,
    JSON.stringify({ v: VERSION, data: { token: null, user: null, accounts } }),
  );
}
