import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../mock/api';
import { LoginInput, RegisterInput, UserProfile } from '../mock/types';

interface AuthContextValue {
  /** null = 未登录。 */
  user: UserProfile | null;
  /** 首次水合完成前为 false，Me 页据此显示骨架屏。 */
  ready: boolean;
  /** 失败时 throw Error（message 已是可直接展示的中文文案）。 */
  login: (input: LoginInput) => Promise<void>;
  register: (input: RegisterInput) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/** 全局登录态：邮箱登录 / 注册 / 退出。只经 api.*，换后端只改 api.ts。 */
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [ready, setReady] = useState(false);

  // 挂载时水合一次：恢复持久化的 token 并校验（getUser 内部处理失效自愈）
  useEffect(() => {
    let alive = true;
    api
      .getUser()
      .then((u) => {
        if (alive) setUser(u);
      })
      .finally(() => {
        if (alive) setReady(true);
      });
    return () => {
      alive = false;
    };
  }, []);

  const login = useCallback(async (input: LoginInput) => {
    const s = await api.login(input);
    setUser(s.user);
  }, []);

  const register = useCallback(async (input: RegisterInput) => {
    const s = await api.register(input);
    setUser(s.user);
  }, []);

  const logout = useCallback(async () => {
    await api.logout();
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, ready, login, register, logout }),
    [user, ready, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth 必须在 AuthProvider 内使用');
  return ctx;
}
